from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.agents.service import (
    AgentConflictError,
    AgentDisabledError,
    AgentNotFoundError,
    disable_agent,
    enable_agent,
    get_agent_by_id,
    list_agents,
    register_agent,
    select_agent,
    to_agent_response,
    update_agent,
)
from app.database.session import get_db
from app.schemas.agent import (
    AgentCreate,
    AgentListResponse,
    AgentResponse,
    AgentSelectResponse,
    AgentUpdate,
)

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("", response_model=AgentListResponse)
def get_agents(
    q: str | None = Query(default=None, description="Search by name, owner, description, scope, or workflow"),
    agent_status: str | None = Query(default=None, alias="status", description="Filter by active or disabled"),
    owner: str | None = Query(default=None, description="Filter by owning team"),
    workflow_type: str | None = Query(default=None, description="Filter by workflow type"),
    selectable_only: bool = Query(default=False, description="Only return selectable (active) agents"),
    db: Session = Depends(get_db),
) -> AgentListResponse:
    agents = list_agents(
        db=db,
        search=q,
        status=agent_status,
        owner=owner,
        workflow_type=workflow_type,
        selectable_only=selectable_only,
    )
    items = [to_agent_response(agent) for agent in agents]
    return AgentListResponse(items=items, total=len(items))


@router.post("", response_model=AgentResponse, status_code=status.HTTP_201_CREATED)
def create_agent(
    payload: AgentCreate,
    db: Session = Depends(get_db),
) -> AgentResponse:
    try:
        agent = register_agent(db, payload)
        return to_agent_response(agent)
    except AgentConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("/{agent_id}", response_model=AgentResponse)
def retrieve_agent(
    agent_id: int,
    db: Session = Depends(get_db),
) -> AgentResponse:
    try:
        agent = get_agent_by_id(db, agent_id)
        return to_agent_response(agent)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{agent_id}", response_model=AgentResponse)
def patch_agent(
    agent_id: int,
    payload: AgentUpdate,
    db: Session = Depends(get_db),
) -> AgentResponse:
    try:
        agent = update_agent(db, agent_id, payload)
        return to_agent_response(agent)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{agent_id}/disable", response_model=AgentResponse)
def disable_agent_endpoint(
    agent_id: int,
    db: Session = Depends(get_db),
) -> AgentResponse:
    try:
        agent = disable_agent(db, agent_id)
        return to_agent_response(agent)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.patch("/{agent_id}/enable", response_model=AgentResponse)
def enable_agent_endpoint(
    agent_id: int,
    db: Session = Depends(get_db),
) -> AgentResponse:
    try:
        agent = enable_agent(db, agent_id)
        return to_agent_response(agent)
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{agent_id}/select", response_model=AgentSelectResponse)
def select_agent_endpoint(
    agent_id: int,
    db: Session = Depends(get_db),
) -> AgentSelectResponse:
    try:
        agent = select_agent(db, agent_id)
        return AgentSelectResponse(
            selected=True,
            agent=to_agent_response(agent),
            message=f"Selected '{agent.name}' for workflow '{agent.workflow_id}'.",
        )
    except AgentNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except AgentDisabledError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
