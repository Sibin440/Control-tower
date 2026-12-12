import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bot,
  Database,
  LayoutGrid,
  List,
  Plus,
  Search,
  XCircle,
} from "lucide-react";
import { agentService } from "../api/agentService";
import { AgentCard } from "../components/AgentCard";
import { AgentDetails } from "../components/AgentDetails";
import { AgentTable } from "../components/AgentTable";
import type {
  Agent,
  AgentCreateInput,
  SyntheticSummary,
} from "../types/agent";

export function AgentDirectory() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [summary, setSummary] = useState<SyntheticSummary | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [actionLoading, setActionLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [search, setSearch] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [workflowFilter, setWorkflowFilter] = useState<string>("all");
  const [ownerFilter, setOwnerFilter] = useState<string>("all");
  const [viewMode, setViewMode] = useState<"cards" | "table">("cards");

  const [inspectedAgent, setInspectedAgent] = useState<Agent | null>(null);
  const [selectedAgentId, setSelectedAgentId] = useState<number | null>(null);

  const [showRegister, setShowRegister] = useState<boolean>(false);
  const [formState, setFormState] = useState<AgentCreateInput>({
    name: "",
    owner: "",
    description: "",
    version: "1.0.0",
    scopes: [],
    workflow_type: "claims",
    workflow_id: "",
  });
  const [scopesText, setScopesText] = useState<string>("claims:read");

  const loadDirectory = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [agentRes, summaryRes] = await Promise.all([
        agentService.listAgents({
          q: search,
          status: statusFilter,
          workflow_type: workflowFilter,
          owner: ownerFilter,
        }),
        agentService.getSyntheticSummary(),
      ]);
      setAgents(agentRes.items);
      setSummary(summaryRes);
      if (inspectedAgent) {
        const refreshed = agentRes.items.find((a) => a.id === inspectedAgent.id);
        setInspectedAgent(refreshed ?? null);
      }
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to load Agent Directory";
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [search, statusFilter, workflowFilter, ownerFilter, inspectedAgent]);

  useEffect(() => {
    void loadDirectory();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search, statusFilter, workflowFilter, ownerFilter]);

  const ownerOptions = useMemo(() => {
    const owners = new Set(agents.map((a) => a.owner));
    return Array.from(owners);
  }, [agents]);

  const handleSelectAgent = async (agent: Agent) => {
    setActionLoading(true);
    setError(null);
    setFeedback(null);
    try {
      const result = await agentService.selectAgent(agent.id);
      setSelectedAgentId(result.agent.id);
      setInspectedAgent(result.agent);
      setFeedback(result.message);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Unable to select disabled agent";
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleToggleStatus = async (agent: Agent) => {
    setActionLoading(true);
    setError(null);
    setFeedback(null);
    try {
      const updated =
        agent.status === "active"
          ? await agentService.disableAgent(agent.id)
          : await agentService.enableAgent(agent.id);

      setAgents((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
      setInspectedAgent(updated);
      if (updated.status !== "active" && selectedAgentId === updated.id) {
        setSelectedAgentId(null);
      }
      setFeedback(
        `${updated.name} is now ${updated.status}.`
      );
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to update agent status";
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  const handleRegisterSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setActionLoading(true);
    setError(null);
    setFeedback(null);
    try {
      const scopes = scopesText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await agentService.registerAgent({
        ...formState,
        scopes,
      });
      setShowRegister(false);
      setFormState({
        name: "",
        owner: "",
        description: "",
        version: "1.0.0",
        scopes: [],
        workflow_type: "claims",
        workflow_id: "",
      });
      setFeedback(`Registered agent '${created.name}'.`);
      await loadDirectory();
      setInspectedAgent(created);
    } catch (err) {
      const msg =
        err instanceof Error ? err.message : "Failed to register agent";
      setError(msg);
    } finally {
      setActionLoading(false);
    }
  };

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      {/* Header & Synthetic Data Summary */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 text-xl font-bold text-white">
            <Bot className="h-5 w-5 text-emerald-400" />
            Governed Agent Directory
          </h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Least-privilege agent identities, scopes, and LangGraph workflow bindings
          </p>
        </div>

        <button
          type="button"
          onClick={() => setShowRegister((prev) => !prev)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-emerald-400"
        >
          <Plus className="h-4 w-4" />
          {showRegister ? "Close Form" : "Register Agent"}
        </button>
      </div>

      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {[
            { label: "Registered Agents", value: summary.agents },
            { label: "Synthetic Customers", value: summary.customers },
            { label: "Synthetic Policies", value: summary.policies },
            { label: "Synthetic Claims", value: summary.claims },
            { label: "Watchlist Records", value: summary.watchlist_records },
          ].map((stat) => (
            <div
              key={stat.label}
              className="flex items-center justify-between rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3"
            >
              <div>
                <p className="text-[11px] text-slate-400">{stat.label}</p>
                <p className="mt-0.5 text-lg font-bold text-slate-100">
                  {stat.value}
                </p>
              </div>
              <Database className="h-4 w-4 text-sky-400" />
            </div>
          ))}
        </div>
      )}

      {/* Optional Registration Form */}
      {showRegister && (
        <form
          onSubmit={handleRegisterSubmit}
          className="grid gap-4 rounded-xl border border-slate-800 bg-slate-900/80 p-5 sm:grid-cols-2"
        >
          <h3 className="text-sm font-semibold text-white sm:col-span-2">
            Register New Governed Agent
          </h3>
          <input
            required
            placeholder="Agent Name"
            value={formState.name}
            onChange={(e) => setFormState({ ...formState, name: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            required
            placeholder="Owning Team"
            value={formState.owner}
            onChange={(e) => setFormState({ ...formState, owner: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            required
            placeholder="Workflow Type (e.g. claims, kyc, fraud)"
            value={formState.workflow_type}
            onChange={(e) =>
              setFormState({ ...formState, workflow_type: e.target.value })
            }
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            required
            placeholder="LangGraph Workflow ID (e.g. claims_workflow_v1)"
            value={formState.workflow_id}
            onChange={(e) =>
              setFormState({ ...formState, workflow_id: e.target.value })
            }
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            required
            placeholder="Version (e.g. 1.0.0)"
            value={formState.version}
            onChange={(e) =>
              setFormState({ ...formState, version: e.target.value })
            }
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <input
            required
            placeholder="Scopes (comma-separated, e.g. claims:read, policy:read)"
            value={scopesText}
            onChange={(e) => setScopesText(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          />
          <textarea
            required
            placeholder="Agent purpose and description"
            value={formState.description}
            onChange={(e) =>
              setFormState({ ...formState, description: e.target.value })
            }
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100 sm:col-span-2"
            rows={2}
          />
          <div className="flex justify-end gap-2 sm:col-span-2">
            <button
              type="button"
              onClick={() => setShowRegister(false)}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-300"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={actionLoading}
              className="rounded-lg bg-emerald-500 px-4 py-1.5 text-xs font-semibold text-slate-950 hover:bg-emerald-400"
            >
              Create Agent
            </button>
          </div>
        </form>
      )}

      {/* Search & Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3.5">
        <div className="flex flex-1 flex-wrap items-center gap-2.5">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute top-2.5 left-3 h-4 w-4 text-slate-400" />
            <input
              type="search"
              aria-label="Search agents"
              placeholder="Search by agent name, owner, scope, or purpose..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pr-3 pl-9 text-xs text-slate-100 placeholder:text-slate-500 focus:border-emerald-500 focus:outline-none"
            />
          </div>

          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Statuses</option>
            <option value="active">Active</option>
            <option value="disabled">Disabled</option>
          </select>

          <select
            aria-label="Filter by workflow type"
            value={workflowFilter}
            onChange={(e) => setWorkflowFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Workflows</option>
            <option value="claims">Claims</option>
            <option value="kyc">KYC</option>
            <option value="fraud">Fraud</option>
          </select>

          <select
            aria-label="Filter by owner"
            value={ownerFilter}
            onChange={(e) => setOwnerFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-200"
          >
            <option value="all">All Owners</option>
            {ownerOptions.map((owner) => (
              <option key={owner} value={owner}>
                {owner}
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center rounded-lg border border-slate-700 bg-slate-950 p-0.5">
          <button
            type="button"
            aria-label="Card view"
            onClick={() => setViewMode("cards")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs ${
              viewMode === "cards"
                ? "bg-slate-800 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <LayoutGrid className="h-3.5 w-3.5" />
            Cards
          </button>
          <button
            type="button"
            aria-label="Table view"
            onClick={() => setViewMode("table")}
            className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 text-xs ${
              viewMode === "table"
                ? "bg-slate-800 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <List className="h-3.5 w-3.5" />
            Table
          </button>
        </div>
      </div>

      {/* Feedback & Errors */}
      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200"
        >
          <XCircle className="h-4 w-4 shrink-0 text-rose-400" />
          {error}
        </div>
      )}

      {feedback && (
        <div
          role="status"
          className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-xs text-emerald-200"
        >
          {feedback}
        </div>
      )}

      {/* Main Directory (3x3 Card Grid / Table) */}
      <div>
        {loading ? (
          <div
            role="status"
            className="rounded-xl border border-slate-800 bg-slate-900/50 p-8 text-center text-sm text-slate-400"
          >
            Loading registered agents...
          </div>
        ) : agents.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-800 bg-slate-900/40 p-8 text-center text-sm text-slate-400">
            No agents matched your current search or filter criteria.
          </div>
        ) : viewMode === "cards" ? (
          <div
            data-testid="agent-cards-grid"
            className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
          >
            {agents.map((agent) => (
              <AgentCard
                key={agent.id}
                agent={agent}
                isSelected={selectedAgentId === agent.id}
                onInspect={setInspectedAgent}
                onSelect={handleSelectAgent}
              />
            ))}
          </div>
        ) : (
          <AgentTable
            agents={agents}
            selectedAgentId={selectedAgentId}
            onInspect={setInspectedAgent}
            onSelect={handleSelectAgent}
          />
        )}
      </div>

      {/* Detail Inspector (shown only when an agent is selected/inspected) */}
      {inspectedAgent && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
          onClick={() => setInspectedAgent(null)}
        >
          <div
            className="w-full max-w-xl"
            onClick={(e) => e.stopPropagation()}
          >
            <AgentDetails
              agent={inspectedAgent}
              isSelected={selectedAgentId === inspectedAgent.id}
              actionLoading={actionLoading}
              onClose={() => setInspectedAgent(null)}
              onSelect={handleSelectAgent}
              onToggleStatus={handleToggleStatus}
            />
          </div>
        </div>
      )}
    </div>
  );
}
