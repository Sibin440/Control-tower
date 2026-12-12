from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4
from langgraph.types import Command
from sqlalchemy.orm import Session, sessionmaker

from app.audit.recorder import audit_recorder
from app.checkpoint.langgraph_checkpointer import create_checkpointer
from app.database.session import get_session_factory
from app.graphs.loan_graph import LoanState, build_loan_graph
from app.models.agent import Agent
from app.models.loan import LoanApplication
from app.models.workflow import Task


def create_loan_task(
    db: Session,
    application: LoanApplication,
    officer_id: str,
    document_text: str = "",
    submitted_pan_valid: bool | None = None,
    submitted_aadhaar_valid: bool | None = None,
) -> Task:
    agent = db.query(Agent).filter(Agent.name == "Claims Agent").first()
    task_code = f"TSK-LN-{uuid4().hex[:8].upper()}"
    thread_id = f"loan-thread-{task_code.lower()}"

    task = Task(
        task_code=task_code,
        thread_id=thread_id,
        workflow_type="loan_approval",
        agent_id=agent.id if agent else None,
        claim_id=None,
        customer_id=application.customer_id,
        status="running",
        current_node="receive_application",
        payload={
            "application_id": application.id,
            "application_number": application.application_number,
            "officer_id": officer_id,
            "workflow_mode": application.workflow_mode,
            "document_reference": application.document_reference,
            "document_files": application.document_files or [],
            "document_text": document_text,
            "submitted_pan_valid": submitted_pan_valid,
            "submitted_aadhaar_valid": submitted_aadhaar_valid,
        },
        created_by=officer_id,
    )
    db.add(task)
    db.flush()
    application.task_id = task.id
    application.thread_id = thread_id
    db.commit()
    db.refresh(task)
    return task


def execute_loan_task(
    task_id: int,
    session_factory: sessionmaker[Session] | None = None,
    checkpoint_db_path: str | None = None,
) -> Task:
    factory = session_factory or get_session_factory()
    with factory() as db:
        task = db.query(Task).filter(Task.id == task_id).first()
        if task is None:
            raise LookupError(f"Loan task id={task_id} not found.")
        payload = dict(task.payload or {})
        app_id = int(payload["application_id"])
        audit_recorder.record(
            db=db,
            actor_type="runner",
            actor_id="loans_runner",
            action="graph.start",
            resource_type="loan_application",
            resource_id=str(app_id),
            decision="ALLOW",
            task_id=task.id,
            thread_id=task.thread_id,
            agent_id="Claims Agent",
            node_name="START",
            event_type="graph_start",
            reason="LoanGuard multi-agent StateGraph execution started",
            input_summary={"application_id": app_id},
        )
        initial_state: LoanState = {
            "task_id": task.id,
            "thread_id": task.thread_id,
            "application_id": app_id,
            "officer_id": str(payload.get("officer_id") or task.created_by),
            "workflow_mode": str(payload.get("workflow_mode") or "legacy_auto"),
            "document_reference": payload.get("document_reference"),
            "document_files": list(payload.get("document_files") or []),
            "document_text": str(payload.get("document_text") or ""),
            "submitted_pan_valid": payload.get("submitted_pan_valid"),
            "submitted_aadhaar_valid": payload.get("submitted_aadhaar_valid"),
            "errors": [],
            "audit_event_ids": [],
        }

    saver, conn = create_checkpointer(checkpoint_db_path)
    try:
        graph = build_loan_graph(saver, factory)
        cfg = {"configurable": {"thread_id": initial_state["thread_id"]}}
        output = graph.invoke(initial_state, config=cfg)
        snap = graph.get_state(cfg)
        is_interrupted = bool(output.get("__interrupt__")) or bool(snap and snap.next)
        state_vals = dict(snap.values) if snap and snap.values else dict(output)
    except Exception as exc:
        with factory() as db:
            failed = db.query(Task).filter(Task.id == task_id).first()
            if failed is not None:
                failed.status = "failed"
                failed.result = {"errors": [str(exc)]}
                db.commit()
                db.refresh(failed)
                return failed
        raise
    finally:
        conn.close()

    with factory() as db:
        refreshed = db.query(Task).filter(Task.id == task_id).first()
        assert refreshed is not None
        if is_interrupted:
            refreshed.status = "waiting_approval"
            refreshed.current_node = "loan_officer_interrupt"
            refreshed.result = {
                "application_status": "waiting_approval",
                "document_verification_result": state_vals.get("document_verification_result"),
                "kyc_result": state_vals.get("kyc_result"),
                "financial_result": state_vals.get("financial_result"),
                "fraud_result": state_vals.get("fraud_result"),
                "eligibility_result": state_vals.get("eligibility_result"),
                "decision_result": state_vals.get("decision_result"),
                "errors": state_vals.get("errors", []),
                "audit_event_ids": state_vals.get("audit_event_ids", []),
            }
            refreshed.updated_at = datetime.now(timezone.utc)
            db.commit()
        db.refresh(refreshed)
        return refreshed


def resume_loan_graph_by_thread(
    thread_id: str,
    decision: str,
    reviewer_id: int | None,
    officer_id: str,
    note: str,
    factory: sessionmaker[Session],
    checkpoint_db_path: str | None = None,
) -> tuple[dict[str, Any], bool]:
    saver, conn = create_checkpointer(checkpoint_db_path)
    try:
        graph = build_loan_graph(saver, factory)
        cfg = {"configurable": {"thread_id": thread_id}}
        snap_before = graph.get_state(cfg)
        if snap_before and snap_before.next:
            out = graph.invoke(
                Command(
                    resume={
                        "decision": decision,
                        "reviewer_id": reviewer_id,
                        "officer_id": officer_id,
                        "note": note,
                    }
                ),
                config=cfg,
            )
            snap_after = graph.get_state(cfg)
            is_interrupted = bool(out.get("__interrupt__")) or bool(
                snap_after and snap_after.next
            )
            vals = dict(snap_after.values) if snap_after and snap_after.values else dict(out)
            return vals, is_interrupted
        vals = dict(snap_before.values) if snap_before and snap_before.values else {}
        return vals, False
    finally:
        conn.close()
