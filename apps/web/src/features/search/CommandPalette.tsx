import { useQuery } from "@tanstack/react-query";
import { CornerDownLeft, FolderKanban, Home, Moon, Plus, Search, Sun, Ticket } from "lucide-react";
import { KeyboardEvent, ReactNode, useEffect, useMemo, useRef, useState } from "react";
import type { components } from "../../api/generated";
import { apiFetch } from "../../shared/apiClient";
import type { NavProject } from "../../shared/AppShell";
import { queryKeys } from "../../shared/queryKeys";
import type { ThemeMode } from "../../shared/theme";

type SearchResponse = components["schemas"]["SearchResponse"];
const TICKET_KEY_RE = /^([A-Z][A-Z0-9]{1,15})-(\d+)$/i;

export interface CommandPaletteProps {
  open: boolean;
  projects: NavProject[];
  activeProjectKey: string | null;
  theme: ThemeMode;
  onClose: () => void;
  onNavigate: (path: string) => void;
  onOpenQuickCreate: () => void;
  onToggleTheme: () => void;
}

interface PaletteItem {
  id: string;
  section: string;
  label: string;
  subtitle?: string;
  shortcut?: string;
  icon: ReactNode;
  onSelect: () => void;
}

export function CommandPalette({
  open,
  projects,
  theme,
  onClose,
  onNavigate,
  onOpenQuickCreate,
  onToggleTheme,
}: CommandPaletteProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setDebouncedQuery("");
      setActiveIndex(0);
      return;
    }
    const id = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => window.clearTimeout(id);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const timer = window.setTimeout(() => setDebouncedQuery(query.trim()), 150);
    return () => window.clearTimeout(timer);
  }, [open, query]);

  const searchQuery = useQuery({
    queryKey: queryKeys.search.query({ q: debouncedQuery, limit: 8 }),
    queryFn: () =>
      apiFetch<SearchResponse>(`/api/v1/search?q=${encodeURIComponent(debouncedQuery)}&limit=8`),
    enabled: open && debouncedQuery.length >= 2,
  });

  const items = useMemo<PaletteItem[]>(() => {
    const trimmed = query.trim();
    const lower = trimmed.toLowerCase();
    const go = (dest: string) => () => {
      onClose();
      onNavigate(dest);
    };
    const result: PaletteItem[] = [];

    const keyMatch = trimmed.match(TICKET_KEY_RE);
    const directKey = keyMatch ? `${keyMatch[1]?.toUpperCase()}-${keyMatch[2]}` : null;
    if (keyMatch && directKey) {
      const pKey = keyMatch[1]?.toUpperCase() ?? "";
      result.push({
        id: `jump-${directKey}`,
        section: "Direct Jump",
        label: `Jump to ticket ${directKey}`,
        subtitle: `Open /p/${pKey}/tickets/${directKey}`,
        shortcut: "Enter",
        icon: <Ticket className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />,
        onSelect: go(`/p/${pKey}/tickets/${directKey}`),
      });
    }

    for (const hit of searchQuery.data?.items ?? []) {
      if (directKey && hit.key.toUpperCase() === directKey) continue;
      result.push({
        id: `ticket-${hit.id}`,
        section: "Tickets",
        label: `${hit.key} — ${hit.title}`,
        subtitle: `${hit.project_key} · ${hit.status_key} · ${hit.priority}`,
        icon: <Ticket className="w-4 h-4 text-ink-muted" strokeWidth={1.75} aria-hidden="true" />,
        onSelect: go(`/p/${hit.project_key}/tickets/${hit.key}`),
      });
    }

    if (trimmed.length > 0) {
      result.push({
        id: "global-search-query",
        section: "Search",
        label: `Search all tickets for "${trimmed}"`,
        subtitle: "Open full search results and facets",
        icon: <Search className="w-4 h-4 text-accent-primary" strokeWidth={1.75} aria-hidden="true" />,
        onSelect: go(`/search?q=${encodeURIComponent(trimmed)}`),
      });
    }

    const actions: Array<{ keywords: string; item: PaletteItem }> = [
      {
        keywords: "create new ticket quick issue task bug",
        item: {
          id: "action-quick-create",
          section: "Actions",
          label: "Create new ticket",
          shortcut: "C",
          icon: <Plus className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />,
          onSelect: () => {
            onClose();
            onOpenQuickCreate();
          },
        },
      },
      {
        keywords: "my work dashboard home assigned",
        item: {
          id: "action-my-work",
          section: "Navigation",
          label: "Go to My Work",
          icon: <Home className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />,
          onSelect: go("/my-work"),
        },
      },
      ...(trimmed.length === 0
        ? [
            {
              keywords: "global search tickets find",
              item: {
                id: "action-global-search",
                section: "Navigation",
                label: "Open Global Search",
                shortcut: "/",
                icon: <Search className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />,
                onSelect: go("/search"),
              },
            },
          ]
        : []),
      {
        keywords: "theme dark light mode appearance toggle",
        item: {
          id: "action-toggle-theme",
          section: "Preferences",
          label: theme === "dark" ? "Switch to light mode" : "Switch to dark mode",
          icon:
            theme === "dark" ? (
              <Sun className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <Moon className="w-4 h-4 text-ink-secondary" strokeWidth={1.75} aria-hidden="true" />
            ),
          onSelect: () => {
            onToggleTheme();
            onClose();
          },
        },
      },
    ];

    for (const entry of actions) {
      if (!lower || entry.item.label.toLowerCase().includes(lower) || entry.keywords.includes(lower)) {
        result.push(entry.item);
      }
    }

    for (const p of projects) {
      if (!lower || `${p.key} ${p.name}`.toLowerCase().includes(lower)) {
        result.push({
          id: `project-${p.id}`,
          section: "Projects",
          label: `${p.key} — ${p.name}`,
          subtitle: p.template_type,
          icon: <FolderKanban className="w-4 h-4 text-ink-muted" strokeWidth={1.75} aria-hidden="true" />,
          onSelect: go(`/p/${p.key}/overview`),
        });
      }
    }

    return result;
  }, [query, searchQuery.data, projects, theme, onClose, onNavigate, onOpenQuickCreate, onToggleTheme]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, items.length]);

  if (!open) return null;

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      onClose();
      return;
    }
    if (items.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % items.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIndex((prev) => (prev - 1 + items.length) % items.length);
    } else if (e.key === "Enter") {
      e.preventDefault();
      items[activeIndex]?.onSelect();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-surface-inverse/50 pt-20 px-4"
      onClick={onClose}
      onKeyDown={handleKeyDown}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        onClick={(e) => e.stopPropagation()}
        className="w-full max-w-xl rounded-lg bg-surface-1 border border-border-strong shadow-lg overflow-hidden"
      >
        <div className="flex items-center gap-2 px-3 py-2.5 border-b border-border-hairline">
          <Search className="w-4 h-4 text-ink-muted shrink-0" strokeWidth={1.75} aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            role="combobox"
            aria-expanded={items.length > 0}
            aria-controls="command-palette-list"
            aria-label="Command palette search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to ticket (e.g. CORE-12), project, or command..."
            className="w-full bg-transparent text-sm text-ink-primary placeholder:text-ink-muted focus:outline-none"
          />
          <span className="text-xs font-mono text-ink-muted px-1.5 py-0.5 rounded bg-surface-2">ESC</span>
        </div>

        <div id="command-palette-list" role="listbox" className="max-h-80 overflow-y-auto p-1.5 space-y-0.5">
          {items.length === 0 ? (
            <div className="px-3 py-6 text-center text-xs text-ink-muted">No matching commands or tickets.</div>
          ) : (
            items.map((item, idx) => {
              const selected = idx === activeIndex;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onMouseEnter={() => setActiveIndex(idx)}
                  onClick={item.onSelect}
                  className={`w-full flex items-center justify-between gap-3 px-3 py-2 rounded text-left text-sm transition-colors ${
                    selected ? "bg-accent-primary-soft text-accent-primary" : "text-ink-primary hover:bg-surface-2"
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    {item.icon}
                    <div className="min-w-0">
                      <div className="truncate font-medium">{item.label}</div>
                      {item.subtitle && <div className="truncate text-xs text-ink-muted">{item.subtitle}</div>}
                    </div>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-xs text-ink-muted">{item.section}</span>
                    {item.shortcut && (
                      <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-surface-2 text-ink-secondary">
                        {item.shortcut}
                      </span>
                    )}
                    {selected && <CornerDownLeft className="w-3.5 h-3.5 text-accent-primary" aria-hidden="true" />}
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
