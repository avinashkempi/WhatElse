import { useState } from "react";
import { ChevronDown, ChevronRight, Cpu, Wrench } from "lucide-react";
import { AgentStepEvent } from "../api/client";

interface AgentTracePanelProps {
  steps: AgentStepEvent[];
  isStreaming: boolean;
  routeReasoning?: string;
}

export function AgentTracePanel({
  steps,
  isStreaming,
  routeReasoning,
}: AgentTracePanelProps) {
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const toggleExpand = (key: string) => {
    setExpandedIds((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <aside className="panel flex flex-col">
      <div className="border-b border-[var(--border-subtle)] px-4 py-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="font-mono text-[11px] uppercase tracking-widest text-[var(--text-muted)]">
            Agent Execution Trace
          </h2>
          <span className="font-mono text-[11px] text-[var(--text-muted)]">
            {isStreaming ? "Live" : `${steps.length} step${steps.length === 1 ? "" : "s"}`}
          </span>
        </div>
        {isStreaming && (
          <div className="relative mt-2.5 h-0.5 overflow-hidden bg-[var(--border-subtle)]">
            <div className="api-beam h-full w-1/3 bg-[var(--accent)]" />
          </div>
        )}
      </div>

      <div className="divide-y divide-[var(--border-subtle)]">
        {steps.length === 0 ? (
          <div className="p-4 text-xs text-[var(--text-muted)]">
            {isStreaming
              ? "Waiting for orchestrator handoff..."
              : "Run a voice note or demo sample to inspect each agent's reasoning, tools, and critic checks."}
          </div>
        ) : (
          steps.map((step, idx) => {
            const key = step.event_id || `${step.agent}-${idx}`;
            const isExpanded = Boolean(expandedIds[key]);
            const hasDetails = Boolean(step.details && Object.keys(step.details).length > 0);

            return (
              <div key={key} className="p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--text-muted)]">
                        0{idx + 1}
                      </span>
                      <span className="text-xs font-semibold text-[var(--text-primary)]">
                        {step.role || step.label}
                      </span>
                    </div>
                    <p className="mt-0.5 font-mono text-[11px] text-[var(--text-muted)]">
                      {step.label}
                    </p>
                  </div>

                  <div className="flex shrink-0 items-center gap-1.5 font-mono text-[10px] text-[var(--text-muted)]">
                    {typeof step.duration_ms === "number" && (
                      <span className="rounded-sm border border-[var(--border-subtle)] px-1.5 py-0.5">
                        {step.duration_ms}ms
                      </span>
                    )}
                    {hasDetails && (
                      <button
                        type="button"
                        onClick={() => toggleExpand(key)}
                        aria-expanded={isExpanded}
                        aria-label={`Inspect ${step.role || step.label} details`}
                        className="rounded-sm border border-[var(--border-subtle)] p-1 text-[var(--text-primary)] hover:border-[var(--border-strong)]"
                      >
                        {isExpanded ? (
                          <ChevronDown className="h-3 w-3" aria-hidden="true" />
                        ) : (
                          <ChevronRight className="h-3 w-3" aria-hidden="true" />
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {step.summary && (
                  <p className="mt-2 text-xs leading-relaxed text-[var(--text-primary)]">
                    {step.summary}
                  </p>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  {step.provider && (
                    <span className="inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]">
                      <Cpu className="h-2.5 w-2.5" aria-hidden="true" />
                      <span>
                        {step.provider}
                        {step.model ? ` · ${step.model}` : ""}
                      </span>
                    </span>
                  )}
                  {(step.tools_used || []).map((tool) => (
                    <span
                      key={tool}
                      className="inline-flex items-center gap-1 rounded-sm border border-[var(--border-subtle)] px-1.5 py-0.5 font-mono text-[10px] text-[var(--text-muted)]"
                    >
                      <Wrench className="h-2.5 w-2.5" aria-hidden="true" />
                      <span>{tool}</span>
                    </span>
                  ))}
                </div>

                {isExpanded && step.details && (
                  <pre className="mt-2.5 max-h-52 overflow-auto rounded-sm border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2.5 font-mono text-[11px] leading-relaxed text-[var(--text-primary)]">
                    {JSON.stringify(step.details, null, 2)}
                  </pre>
                )}
              </div>
            );
          })
        )}
      </div>

      {routeReasoning && (
        <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 font-mono text-[11px] text-[var(--text-muted)]">
          Router rationale: {routeReasoning}
        </div>
      )}
    </aside>
  );
}
