import { AlertCircle, ShieldAlert } from "lucide-react";
import { useState } from "react";
import { ApiError } from "../../shared/apiClient";
import { SlackBindingCard } from "./SlackBindingCard";
import { SlackDeliveryAuditTable } from "./SlackDeliveryAuditTable";
import { SlackRulesPanel } from "./SlackRulesPanel";
import {
  useSlackBindings,
  useSlackDeliveries,
  useSlackMutations,
  useSlackProjectOverview,
  useSlackRules,
} from "./useSlackSettings";

interface ProjectSlackSettingsPageProps {
  projectKey: string;
  onNavigate: (path: string) => void;
}

export function ProjectSlackSettingsPage({ projectKey, onNavigate }: ProjectSlackSettingsPageProps) {
  const [statusFilter, setStatusFilter] = useState("");
  const [eventTypeFilter, setEventTypeFilter] = useState("");

  const overviewQuery = useSlackProjectOverview(projectKey);
  const overview = overviewQuery.data ?? null;
  const canConfigure = Boolean(overview?.permissions.can_update_settings);

  const bindingsQuery = useSlackBindings(projectKey, Boolean(overview));
  const bindings = bindingsQuery.data?.items ?? [];
  const activeBinding = bindings.find((b) => b.status !== "DISABLED") ?? null;

  const rulesQuery = useSlackRules(projectKey, activeBinding?.id ?? null, Boolean(activeBinding));
  const deliveriesQuery = useSlackDeliveries(
    projectKey,
    { status: statusFilter || undefined, eventType: eventTypeFilter || undefined, limit: 50 },
    Boolean(overview) && !bindingsQuery.isError
  );

  const mutations = useSlackMutations(projectKey);

  if (overviewQuery.isLoading) {
    return <div aria-busy="true" className="h-48 rounded bg-surface-2 animate-pulse max-w-5xl mx-auto" />;
  }

  if (overviewQuery.isError || !overview) {
    const err = overviewQuery.error;
    return (
      <div role="alert" className="p-4 rounded bg-signal-danger-bg text-signal-danger text-sm flex items-center gap-2 max-w-5xl mx-auto">
        <AlertCircle className="w-4 h-4" strokeWidth={1.75} aria-hidden="true" />
        <span>{err instanceof ApiError ? err.detail : "Failed to load project."}</span>
      </div>
    );
  }

  const forbidden = bindingsQuery.error instanceof ApiError && bindingsQuery.error.status === 403;
  const isBusy =
    mutations.createBinding.isPending ||
    mutations.updateBinding.isPending ||
    mutations.disableBinding.isPending ||
    mutations.testBinding.isPending;

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Slack Integrations — {overview.project.key}</h1>
          <p className="text-xs text-ink-secondary mt-0.5">
            Outbound-only private channel isolation, curated event rules, and delivery audit log.
          </p>
        </div>
        <div className="flex items-center gap-1.5 border border-border-hairline rounded p-1 bg-surface-1">
          <button
            type="button"
            onClick={() => onNavigate(`/p/${overview.project.key}/settings/general`)}
            className="h-7 px-2.5 rounded text-xs text-ink-secondary hover:bg-surface-2"
          >
            General
          </button>
          <button
            type="button"
            onClick={() => onNavigate(`/p/${overview.project.key}/settings/members`)}
            className="h-7 px-2.5 rounded text-xs text-ink-secondary hover:bg-surface-2"
          >
            Members & Roles
          </button>
          <button
            type="button"
            aria-current="page"
            className="h-7 px-2.5 rounded text-xs font-medium bg-surface-2 text-ink-primary"
          >
            Slack Integrations
          </button>
        </div>
      </div>

      {forbidden ? (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-6 space-y-2 max-w-xl mx-auto">
          <div className="flex items-center gap-2 font-semibold text-sm text-ink-primary">
            <ShieldAlert className="w-4 h-4 text-signal-blocked" strokeWidth={1.75} aria-hidden="true" />
            <span>Project Admin or Lead Role Required</span>
          </div>
          <p className="text-xs text-ink-secondary">
            You do not have permission to view or configure Slack bindings for {overview.project.key}.
          </p>
        </div>
      ) : (
        <>
          <SlackBindingCard
            activeBinding={activeBinding}
            canConfigure={canConfigure}
            isBusy={isBusy}
            onCreate={(payload) => mutations.createBinding.mutateAsync(payload)}
            onUpdate={(bindingId, payload) => mutations.updateBinding.mutateAsync({ bindingId, payload })}
            onDisable={(bindingId) => mutations.disableBinding.mutateAsync(bindingId)}
            onTest={(payload) => mutations.testBinding.mutateAsync(payload)}
          />

          {activeBinding && rulesQuery.data && (
            <SlackRulesPanel
              bindingId={activeBinding.id}
              rules={rulesQuery.data.items}
              canConfigure={canConfigure}
              isSaving={mutations.updateRules.isPending}
              onSave={(bindingId, rules) => mutations.updateRules.mutateAsync({ bindingId, rules })}
            />
          )}

          <SlackDeliveryAuditTable
            deliveries={deliveriesQuery.data?.items ?? []}
            totalCount={deliveriesQuery.data?.total_count ?? 0}
            statusFilter={statusFilter}
            eventTypeFilter={eventTypeFilter}
            canConfigure={canConfigure}
            isLoading={deliveriesQuery.isLoading}
            onStatusFilterChange={setStatusFilter}
            onEventTypeFilterChange={setEventTypeFilter}
            onRefresh={() => void deliveriesQuery.refetch()}
            onRetry={(outboxId) => mutations.retryOutbox.mutateAsync(outboxId)}
          />
        </>
      )}
    </div>
  );
}
