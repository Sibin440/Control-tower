from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable
from uuid import uuid4
from langgraph.types import Command
from sqlalchemy.orm import Session, sessionmaker

from app.audit.recorder import audit_recorder
from app.checkpoint.langgraph_checkpointer import create_checkpointer
from app.checkpoint.operator_auth import AuthenticatedOfficer
from app.database.session import get_session_factory
from app.graphs.claims_graph import ClaimState, build_claims_graph
from app.models.agent import Agent
from app.models.domain import Claim
from app.models.user import User
from app.models.workflow import Approval, ApprovalHistory, Task
from app.runner.gateway import ClaimsWorkflowGateway


class ApprovalAlreadyResolvedError(ValueError):
    """Raised when attempting to re-decide an already resolved approval."""


class TaskNotFoundError(LookupError):
    """Raised when a task cannot be found."""


def _make_gateway(
    session_factory: Callable[[], Session] | None = None,
    checkpoint_db_path: str | None = None,
) -> ClaimsWorkflowGateway:
    factory = session_factory or get_session_factory()
    return ClaimsWorkflowGateway(factory, checkpoint_db_path=checkpoint_db_path)


def _sync_task_snapshot(
    db: Session,
    task: Task,
    graph_state: dict[str, Any],
    is_interrupted: bool,
) -> None:
    """Persist latest graph state onto the SQLite Task row."""
    if is_interrupted:
        task.status = "waiting_approval"
        task.current_node = "approval_interrupt"
    else:
        task.current_node = str(graph_state.get("current_stage") or task.current_node or "complete_task")
        exec_status = graph_state.get("execution_status")
        if exec_status in {"completed", "cancelled", "quarantined", "failed", "waiting_approval", "running"}:
            task.status = str(exec_status)

    existing_claim_status = (task.result or {}).get("claim_status")
    task.result = {
        "extracted_claim_data": graph_state.get("extracted_claim_data"),
        "policy_result": graph_state.get("policy_result"),
        "kyc_result": graph_state.get("kyc_result"),
        "fraud_result": graph_state.get("fraud_result"),
        "shield_result": graph_state.get("shield_result"),
        "decision_draft": graph_state.get("decision_draft"),
        "payment_request": graph_state.get("payment_request"),
        "approval_status": graph_state.get("approval_status"),
        "execution_status": graph_state.get("execution_status"),
        "claim_status": graph_state.get("claim_status") or existing_claim_status,
        "errors": graph_state.get("errors", []),
        "audit_event_ids": graph_state.get("audit_event_ids", []),
    }
    task.updated_at = datetime.now(timezone.utc)
    db.commit()


def create_claims_task(
    db: Session,
    claim_id: int | None = None,
    officer_id: str = "claims.analyst",
    document_reference: str | None = None,
    document_text: str = "",
) -> Task:
    """Create a persistent Task record with a stable LangGraph thread_id."""
    claims_agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
    customer_id: int | None = None
    if claim_id is not None:
        claim = db.query(Claim).filter(Claim.id == claim_id).first()
        if claim is not None:
            customer_id = claim.customer_id

    task_code = f"TSK-{uuid4().hex[:10].upper()}"
    thread_id = f"clm-thread-{task_code.lower()}"
    task = Task(
        task_code=task_code,
        thread_id=thread_id,
        workflow_type="claims",
        agent_id=claims_agent.id if claims_agent else None,
        claim_id=claim_id,
        customer_id=customer_id,
        status="running",
        current_node="receive_claim",
        payload={
            "claim_id": claim_id,
            "officer_id": officer_id,
            "document_reference": document_reference,
            "document_text": document_text,
        },
        created_by=officer_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    audit_recorder.record(
        db=db,
        actor_type="runner",
        actor_id=officer_id,
        action="task.create",
        resource_type="task",
        resource_id=str(task.id),
        decision="ALLOW",
        task_id=task.id,
        thread_id=task.thread_id,
        agent_id="Claims Agent",
        node_name="runner",
        event_type="task_created",
        reason="Persistent workflow task created",
        input_summary={"claim_id": claim_id, "officer_id": officer_id},
        output_summary={"task_code": task.task_code, "thread_id": task.thread_id},
    )
    return task


def execute_claims_task(
    task_id: int,
    session_factory: sessionmaker[Session] | None = None,
    checkpoint_db_path: str | None = None,
) -> Task:
    """Run the Claims StateGraph for a created task and persist checkpoint + Task state."""
    factory = session_factory or get_session_factory()
    gateway = _make_gateway(factory, checkpoint_db_path=checkpoint_db_path)

    with factory() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task is None:
            raise TaskNotFoundError(f"Task id={task_id} not found")
        payload = task.payload or {}
        audit_recorder.record(
            db=db,
            actor_type="runner",
            actor_id=str(payload.get("officer_id") or task.created_by),
            action="graph.start",
            resource_type="task",
            resource_id=str(task.id),
            decision="ALLOW",
            task_id=task.id,
            thread_id=task.thread_id,
            agent_id="Claims Agent",
            node_name="START",
            event_type="graph_start",
            reason="Claims StateGraph execution started",
            input_summary={"claim_id": task.claim_id},
        )
        initial_state: ClaimState = {
            "task_id": task.id,
            "thread_id": task.thread_id,
            "officer_id": str(payload.get("officer_id") or task.created_by),
            "claim_id": task.claim_id,
            "document_reference": payload.get("document_reference"),
            "document_text": str(payload.get("document_text") or ""),
            "errors": [],
            "audit_event_ids": [],
        }

    saver, conn = create_checkpointer(checkpoint_db_path)
    try:
        graph = build_claims_graph(saver, gateway)
        config = {"configurable": {"thread_id": initial_state["thread_id"]}}
        output = graph.invoke(initial_state, config=config)
        snapshot = graph.get_state(config)
        is_interrupted = bool(output.get("__interrupt__")) or bool(
            snapshot and snapshot.next
        )
        state_values = dict(snapshot.values) if snapshot and snapshot.values else dict(output)
    except Exception as exc:
        with factory() as db:
            failed_task = db.query(Task).filter(Task.id == task_id).first()
            if failed_task is not None:
                failed_task.status = "failed"
                failed_task.result = {"errors": [str(exc)]}
                db.commit()
                db.refresh(failed_task)
                audit_recorder.record(
                    db=db,
                    actor_type="runner",
                    actor_id="claims_runner",
                    action="graph.failure",
                    resource_type="task",
                    resource_id=str(task_id),
                    decision="FAILED",
                    task_id=task_id,
                    thread_id=failed_task.thread_id,
                    node_name=failed_task.current_node,
                    event_type="failure_recovery",
                    reason=str(exc),
                )
                return failed_task
        raise
    finally:
        conn.close()

    with factory() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        assert task is not None
        _sync_task_snapshot(db, task, state_values, is_interrupted)
        db.refresh(task)
        return task


def _resume_graph_by_thread(
    thread_id: str,
    decision: str,
    reviewer_id: int | None,
    officer_id: str,
    note: str,
    factory: sessionmaker[Session],
    checkpoint_db_path: str | None,
) -> tuple[dict[str, Any], bool]:
    gateway = _make_gateway(factory, checkpoint_db_path=checkpoint_db_path)
    saver, conn = create_checkpointer(checkpoint_db_path)
    try:
        graph = build_claims_graph(saver, gateway)
        config = {"configurable": {"thread_id": thread_id}}
        snapshot_before = graph.get_state(config)
        if snapshot_before and snapshot_before.next:
            output = graph.invoke(
                Command(
                    resume={
                        "decision": decision,
                        "reviewer_id": reviewer_id,
                        "officer_id": officer_id,
                        "note": note,
                    }
                ),
                config=config,
            )
            snapshot_after = graph.get_state(config)
            is_interrupted = bool(output.get("__interrupt__")) or bool(
                snapshot_after and snapshot_after.next
            )
            state_values = (
                dict(snapshot_after.values)
                if snapshot_after and snapshot_after.values
                else dict(output)
            )
            return state_values, is_interrupted
        state_values = dict(snapshot_before.values) if snapshot_before and snapshot_before.values else {}
        return state_values, False
    finally:
        conn.close()


def resume_claims_approval(
    approval_id: int,
    decision: str,
    reviewer_username: str = "control.admin",
    note: str = "",
    officer: AuthenticatedOfficer | None = None,
    session_factory: sessionmaker[Session] | None = None,
    checkpoint_db_path: str | None = None,
) -> tuple[Approval, Task]:
    """
    Approve, reject, or cancel a paused LangGraph approval interrupt and resume by thread_id.
    Stores durable ApprovalHistory and prevents duplicate approvals or duplicate payments.
    """
    factory = session_factory or get_session_factory()

    with factory() as db:
        approval = db.query(Approval).filter(Approval.id == approval_id).first()
        if approval is None:
            raise LookupError(f"Approval id={approval_id} not found")
        task = db.query(Task).filter(Task.id == approval.task_id).first()
        if task is None:
            raise TaskNotFoundError(f"Task id={approval.task_id} not found")

        if approval.status != "pending":
            raise ApprovalAlreadyResolvedError(
                f"Approval id={approval_id} is already '{approval.status}'."
            )

        if officer is not None:
            reviewer_id = officer.user_id
            officer_id = officer.username
            officer_role = officer.role
        else:
            reviewer = db.query(User).filter(User.username == reviewer_username).first()
            reviewer_id = reviewer.id if reviewer else None
            officer_id = reviewer_username
            officer_role = reviewer.role if reviewer else "unknown"

        raw_dec = decision.lower()
        normalized = (
            "approved"
            if raw_dec == "approved"
            else ("cancelled" if raw_dec == "cancelled" else "rejected")
        )
        now = datetime.now(timezone.utc)
        approval.status = normalized
        approval.officer_id = officer_id
        approval.reviewer_id = reviewer_id
        approval.reviewer_note = note
        approval.decided_at = now

        db.add(
            ApprovalHistory(
                approval_id=approval.id,
                task_id=task.id,
                thread_id=approval.thread_id,
                officer_id=officer_id,
                officer_role=officer_role,
                decision=normalized,
                reason=approval.reason,
                note=note or f"Officer {normalized} request",
                created_at=now,
            )
        )
        db.commit()
        thread_id = approval.thread_id
        task_id = task.id

    workflow_type = "claims"
    with factory() as db:
        t_row = db.query(Task).filter(Task.id == task_id).first()
        if t_row is not None:
            workflow_type = t_row.workflow_type

    if workflow_type == "loan_approval":
        from app.runner.loans_runner import resume_loan_graph_by_thread

        state_values, is_interrupted = resume_loan_graph_by_thread(
            thread_id=thread_id,
            decision=normalized,
            reviewer_id=reviewer_id,
            officer_id=officer_id,
            note=note,
            factory=factory,
            checkpoint_db_path=checkpoint_db_path,
        )
    else:
        state_values, is_interrupted = _resume_graph_by_thread(
            thread_id=thread_id,
            decision=normalized,
            reviewer_id=reviewer_id,
            officer_id=officer_id,
            note=note,
            factory=factory,
            checkpoint_db_path=checkpoint_db_path,
        )

    with factory() as db:
        approval_refreshed = db.query(Approval).filter(Approval.id == approval_id).first()
        task_refreshed = db.query(Task).filter(Task.id == task_id).first()
        assert approval_refreshed is not None and task_refreshed is not None
        if state_values and workflow_type != "loan_approval":
            _sync_task_snapshot(db, task_refreshed, state_values, is_interrupted)
        db.refresh(approval_refreshed)
        db.refresh(task_refreshed)
        return approval_refreshed, task_refreshed


def recover_pending_tasks(
    session_factory: sessionmaker[Session] | None = None,
    checkpoint_db_path: str | None = None,
) -> dict[str, int]:
    """
    Recover tasks after backend restart:
    1. Preserve 'waiting_approval' tasks whose Approval is still 'pending'.
    2. Resume any 'waiting_approval' task whose Approval was decided before a crash.
    3. Reconcile any 'running' tasks with LangGraph SqliteSaver checkpoint state.
    """
    factory = session_factory or get_session_factory()
    preserved_waiting = 0
    resumed_decided = 0
    reconciled_running = 0

    with factory() as db:
        waiting_tasks = db.query(Task).filter(Task.status == "waiting_approval").all()
        decided_to_resume: list[tuple[int, str, str, int | None, str, str]] = []
        for t in waiting_tasks:
            appr = db.query(Approval).filter(Approval.task_id == t.id).order_by(Approval.id.desc()).first()
            if appr is not None and appr.status in {"approved", "rejected", "cancelled"}:
                decided_to_resume.append(
                    (
                        t.id,
                        t.thread_id,
                        appr.status,
                        appr.reviewer_id,
                        appr.officer_id or "recovery",
                        appr.reviewer_note or "Recovered after restart",
                    )
                )
            else:
                preserved_waiting += 1

        running_tasks = db.query(Task).filter(Task.status == "running").all()
        running_ids = [(t.id, t.thread_id) for t in running_tasks]

    for t_id, thread_id, dec, rev_id, off_id, note in decided_to_resume:
        state_values, is_interrupted = _resume_graph_by_thread(
            thread_id=thread_id,
            decision=dec,
            reviewer_id=rev_id,
            officer_id=off_id,
            note=note,
            factory=factory,
            checkpoint_db_path=checkpoint_db_path,
        )
        if state_values:
            with factory() as db:
                t = db.query(Task).filter(Task.id == t_id).first()
                if t is not None:
                    _sync_task_snapshot(db, t, state_values, is_interrupted)
                    resumed_decided += 1

    if running_ids:
        gateway = _make_gateway(factory)
        saver, conn = create_checkpointer(checkpoint_db_path)
        try:
            graph = build_claims_graph(saver, gateway)
            for t_id, thread_id in running_ids:
                snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
                if snapshot and snapshot.values:
                    with factory() as db:
                        t = db.query(Task).filter(Task.id == t_id).first()
                        if t is not None:
                            _sync_task_snapshot(
                                db,
                                t,
                                dict(snapshot.values),
                                bool(snapshot.next),
                            )
                            reconciled_running += 1
        finally:
            conn.close()

    return {
        "waiting_approval_preserved": preserved_waiting,
        "decided_resumed": resumed_decided,
        "running_reconciled": reconciled_running,
    }
