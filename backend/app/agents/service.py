from __future__ import annotations

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.schemas.agent import AgentCreate, AgentResponse, AgentUpdate


class AgentNotFoundError(LookupError):
    """Raised when an agent cannot be located."""


class AgentConflictError(ValueError):
    """Raised when registering an agent with a duplicate name."""


class AgentDisabledError(ValueError):
    """Raised when attempting to select a disabled agent."""


def to_agent_response(agent: Agent) -> AgentResponse:
    """Convert an Agent ORM row to AgentResponse with computed selectability."""
    return AgentResponse(
        id=agent.id,
        name=agent.name,
        owner=agent.owner,
        description=agent.description,
        version=agent.version,
        status=agent.status,
        scopes=list(agent.scopes or []),
        workflow_type=agent.workflow_type,
        workflow_id=agent.workflow_id,
        selectable=agent.status == "active",
        created_at=agent.created_at,
        updated_at=agent.updated_at,
    )


def list_agents(
    db: Session,
    search: str | None = None,
    status: str | None = None,
    owner: str | None = None,
    workflow_type: str | None = None,
    selectable_only: bool = False,
) -> list[Agent]:
    """List and filter agents by search term, status, owner, or workflow type."""
    query = db.query(Agent)

    if status:
        query = query.filter(Agent.status == status.strip().lower())
    if selectable_only:
        query = query.filter(Agent.status == "active")
    if owner:
        query = query.filter(Agent.owner.ilike(f"%{owner.strip()}%"))
    if workflow_type:
        query = query.filter(Agent.workflow_type == workflow_type.strip().lower())

    agents = query.order_by(Agent.id.asc()).all()

    if search and search.strip():
        needle = search.strip().lower()
        agents = [
            agent
            for agent in agents
            if needle in agent.name.lower()
            or needle in agent.owner.lower()
            or needle in agent.description.lower()
            or needle in agent.workflow_type.lower()
            or needle in agent.workflow_id.lower()
            or any(needle in scope.lower() for scope in (agent.scopes or []))
        ]

    return agents


def get_agent_by_id(db: Session, agent_id: int) -> Agent:
    """Retrieve a single agent by primary key."""
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if agent is None:
        raise AgentNotFoundError(f"Agent with id={agent_id} not found")
    return agent


def get_agent_by_name(db: Session, name: str) -> Agent | None:
    """Retrieve an agent by exact name."""
    return db.query(Agent).filter(Agent.name == name).first()


def register_agent(db: Session, payload: AgentCreate) -> Agent:
    """Register a new agent in the directory."""
    existing = get_agent_by_name(db, payload.name.strip())
    if existing is not None:
        raise AgentConflictError(f"Agent '{payload.name}' is already registered")

    agent = Agent(
        name=payload.name.strip(),
        owner=payload.owner.strip(),
        description=payload.description.strip(),
        version=payload.version.strip(),
        status=payload.status,
        scopes=[s.strip() for s in payload.scopes if s.strip()],
        workflow_type=payload.workflow_type.strip().lower(),
        workflow_id=payload.workflow_id.strip(),
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def update_agent(db: Session, agent_id: int, payload: AgentUpdate) -> Agent:
    """Update editable agent fields."""
    agent = get_agent_by_id(db, agent_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        if field == "scopes" and value is not None:
            setattr(agent, field, [s.strip() for s in value if s.strip()])
        elif isinstance(value, str):
            setattr(agent, field, value.strip())
        else:
            setattr(agent, field, value)
    db.commit()
    db.refresh(agent)
    return agent


def disable_agent(db: Session, agent_id: int) -> Agent:
    """Mark an agent disabled so it cannot be selected for execution."""
    agent = get_agent_by_id(db, agent_id)
    agent.status = "disabled"
    db.commit()
    db.refresh(agent)
    return agent


def enable_agent(db: Session, agent_id: int) -> Agent:
    """Re-enable a previously disabled agent."""
    agent = get_agent_by_id(db, agent_id)
    agent.status = "active"
    db.commit()
    db.refresh(agent)
    return agent


def select_agent(db: Session, agent_id: int) -> Agent:
    """Validate and return an active agent for workflow selection; reject disabled agents."""
    agent = get_agent_by_id(db, agent_id)
    if agent.status != "active":
        raise AgentDisabledError(
            f"Agent '{agent.name}' is disabled and cannot be selected."
        )
    return agent
