import { useQuery } from "@tanstack/react-query";
import { Filter, Search, X } from "lucide-react";
import { FormEvent, ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { components } from "../../api/generated";
import { ApiError, apiFetch } from "../../shared/apiClient";
import type { NavProject } from "../../shared/AppShell";
import { isEditableTarget, queryKeys } from "../../shared/queryKeys";

type SearchResponse = components["schemas"]["SearchResponse"];

export interface GlobalSearchPageProps {
  searchQueryString: string;
  projects: NavProject[];
  onNavigate: (path: string) => void;
}

interface SearchState {
  q: string;
  projectKey: string | null;
  statuses: string[];
  priorities: string[];
  cursor: string | null;
}

export function renderHighlightedSnippet(snippet: string): ReactNode[] {
  return snippet.split(/(<b>[\s\S]*?<\/b>)/gi).map((part, idx) => {
    const match = part.match(/^<b>([\s\S]*?)<\/b>$/i);
    if (!match) return part;
    return (
      <mark key={idx} className="bg-accent-primary-soft text-accent-primary font-medium px-0.5 rounded">
        {match[1]}
      </mark>
    );
  });
}

function buildSearchUrl(params: SearchState): string {
  const sp = new URLSearchParams();
  if (params.q.trim()) sp.set("q", params.q.trim());
  if (params.projectKey) sp.set("project_key", params.projectKey);
  for (const s of params.statuses) sp.append("status", s);
  for (const p of params.priorities) sp.append("priority", p);
  if (params.cursor) sp.set("cursor", params.cursor);
  const qs = sp.toString();
  return qs ? `/search?${qs}` : "/search";
}

export function GlobalSearchPage({ searchQueryString, onNavigate }: GlobalSearchPageProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);

  const parsed = useMemo<SearchState>(() => {
    const sp = new URLSearchParams(searchQueryString);
    return {
      q: sp.get("q") ?? "",
      projectKey: sp.get("project_key"),
      statuses: sp.getAll("status"),
      priorities: sp.getAll("priority"),
      cursor: sp.get("cursor"),
    };
  }, [searchQueryString]);

  const [draftQuery, setDraftQuery] = useState(parsed.q);
  useEffect(() => setDraftQuery(parsed.q), [parsed.q]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!isEditableTarget(e.target) && !e.metaKey && !e.ctrlKey && !e.altKey && e.key === "/") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const updateUrl = (patch: Partial<SearchState>) =>
    onNavigate(buildSearchUrl({ ...parsed, cursor: null, ...patch }));

  const trimmedQ = parsed.q.trim();
  const searchResult = useQuery({
    queryKey: queryKeys.search.query({
      q: trimmedQ,
      project_key: parsed.projectKey ?? undefined,
      status: parsed.statuses,
      priority: parsed.priorities,
      cursor: parsed.cursor ?? undefined,
      limit: 20,
    }),
    queryFn: () => {
      const sp = new URLSearchParams({ q: trimmedQ, limit: "20" });
      if (parsed.projectKey) sp.set("project_key", parsed.projectKey);
      for (const s of parsed.statuses) sp.append("status", s);
      for (const p of parsed.priorities) sp.append("priority", p);
      if (parsed.cursor) sp.set("cursor", parsed.cursor);
      return apiFetch<SearchResponse>(`/api/v1/search?${sp.toString()}`);
    },
    enabled: trimmedQ.length > 0,
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    updateUrl({ q: draftQuery });
  };

  const toggleList = (kind: "statuses" | "priorities", value: string) => {
    const cur = parsed[kind];
    const next = cur.includes(value) ? cur.filter((v) => v !== value) : [...cur, value];
    updateUrl({ [kind]: next });
  };

  const hasFilters = Boolean(parsed.projectKey || parsed.statuses.length > 0 || parsed.priorities.length > 0);
  const data = searchResult.data;
  const errorMsg =
    searchResult.error instanceof ApiError
      ? searchResult.error.detail
      : searchResult.error instanceof Error
        ? searchResult.error.message
        : null;

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="space-y-1">
        <h1 className="text-xl font-semibold text-ink-primary">Global Search</h1>
        <p className="text-xs text-ink-secondary">Full-text and ticket key search scoped to your authorized projects.</p>
      </div>

      <form onSubmit={handleSubmit} className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-ink-muted absolute left-3 top-1/2 -translate-y-1/2" strokeWidth={1.75} aria-hidden="true" />
          <input
            ref={inputRef}
            type="search"
            aria-label="Search tickets"
            value={draftQuery}
            onChange={(e) => setDraftQuery(e.target.value)}
            placeholder="Search tickets by key, title, or description (press / to focus)..."
            className="w-full h-9 pl-9 pr-3 text-sm rounded bg-surface-1 border border-border-strong text-ink-primary focus:outline-none focus:border-border-focus"
          />
        </div>
        <button type="submit" className="h-9 px-4 text-xs font-medium rounded bg-accent-primary text-ink-inverse hover:bg-accent-primary-hover">
          Search
        </button>
      </form>

      {!trimmedQ ? (
        <div className="bg-surface-1 border border-border-hairline rounded-md p-6 text-sm text-ink-secondary">
          Enter a ticket key (such as <span className="font-mono text-ink-primary">CORE-12</span>) or keyword to search
          across your projects.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
          <aside aria-label="Search facets" className="space-y-4">
            <div className="bg-surface-1 border border-border-hairline rounded-md p-3 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink-muted">
                  <Filter className="w-3.5 h-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>Facets</span>
                </div>
                {hasFilters && (
                  <button
                    type="button"
                    onClick={() => updateUrl({ projectKey: null, statuses: [], priorities: [] })}
                    className="flex items-center gap-1 text-xs text-accent-primary hover:underline"
                  >
                    <X className="w-3 h-3" aria-hidden="true" />
                    <span>Clear</span>
                  </button>
                )}
              </div>

              <FacetGroup
                title="Project"
                entries={Object.entries(data?.facets.by_project ?? {})}
                isSelected={(k) => parsed.projectKey === k}
                onToggle={(k) => updateUrl({ projectKey: parsed.projectKey === k ? null : k })}
              />
              <FacetGroup
                title="Status"
                entries={Object.entries(data?.facets.by_status ?? {})}
                isSelected={(k) => parsed.statuses.includes(k)}
                onToggle={(k) => toggleList("statuses", k)}
              />
              <FacetGroup
                title="Priority"
                entries={Object.entries(data?.facets.by_priority ?? {})}
                isSelected={(k) => parsed.priorities.includes(k)}
                onToggle={(k) => toggleList("priorities", k)}
              />
            </div>
          </aside>

          <section className="lg:col-span-3 space-y-3">
            {searchResult.isLoading && (
              <div className="bg-surface-1 border border-border-hairline rounded-md p-6 text-sm text-ink-muted">Searching authorized projects...</div>
            )}
            {errorMsg && (
              <div role="alert" className="bg-signal-danger-bg border border-border-hairline rounded-md p-4 text-xs text-signal-danger">{errorMsg}</div>
            )}
            {data && (
              <>
                <div className="text-xs text-ink-secondary">
                  {data.total_count} {data.total_count === 1 ? "result" : "results"} for{" "}
                  <span className="font-medium text-ink-primary">"{data.query}"</span>
                </div>
                {data.items.length === 0 ? (
                  <div className="bg-surface-1 border border-border-hairline rounded-md p-6 text-sm text-ink-secondary">
                    No matching tickets found in your authorized projects.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {data.items.map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => onNavigate(`/p/${item.project_key}/tickets/${item.key}`)}
                        className="w-full text-left bg-surface-1 border border-border-hairline hover:border-border-strong rounded-md p-3.5 space-y-1.5 transition-colors"
                      >
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className="font-mono font-semibold text-accent-primary">{item.key}</span>
                          <span className="px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary font-mono">{item.project_key}</span>
                          <span className="px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary">{item.status_key}</span>
                          <span className="px-1.5 py-0.5 rounded bg-surface-2 text-ink-muted">{item.priority}</span>
                          <span className="text-ink-muted">{item.type}</span>
                        </div>
                        <div className="text-sm font-medium text-ink-primary">{item.title}</div>
                        {item.snippet && (
                          <p className="text-xs text-ink-secondary leading-relaxed">
                            {renderHighlightedSnippet(item.snippet)}
                          </p>
                        )}
                      </button>
                    ))}
                  </div>
                )}

                {(data.next_cursor || parsed.cursor) && (
                  <div className="flex items-center justify-between pt-2">
                    <button
                      type="button"
                      disabled={!parsed.cursor}
                      onClick={() => updateUrl({ cursor: null })}
                      className="h-8 px-3 text-xs rounded border border-border-strong text-ink-secondary hover:bg-surface-2 disabled:opacity-40"
                    >
                      First page
                    </button>
                    {data.next_cursor && (
                      <button
                        type="button"
                        onClick={() => updateUrl({ cursor: data.next_cursor ?? null })}
                        className="h-8 px-3 text-xs rounded border border-border-strong text-ink-primary hover:bg-surface-2"
                      >
                        Next page
                      </button>
                    )}
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

interface FacetGroupProps {
  title: string;
  entries: Array<[string, number]>;
  isSelected: (key: string) => boolean;
  onToggle: (key: string) => void;
}

function FacetGroup({ title, entries, isSelected, onToggle }: FacetGroupProps) {
  if (entries.length === 0) return null;
  return (
    <div className="space-y-1.5">
      <div className="text-xs font-medium text-ink-secondary">{title}</div>
      <div className="space-y-1">
        {entries.map(([key, count]) => {
          const active = isSelected(key);
          return (
            <button
              key={key}
              type="button"
              onClick={() => onToggle(key)}
              aria-pressed={active}
              className={`w-full flex items-center justify-between px-2 py-1 rounded text-xs transition-colors ${
                active ? "bg-accent-primary-soft text-accent-primary font-medium" : "text-ink-secondary hover:bg-surface-2 hover:text-ink-primary"
              }`}
            >
              <span className="font-mono truncate">{key}</span>
              <span className="tabular-nums text-ink-muted">{count}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
}
