"""Clean Slack Block Kit payload renderers with plain-text fallback and mrkdwn escaping."""

from __future__ import annotations

from typing import Any

from aegispm.notifications.channels import DomainNotificationEvent


def _escape_mrkdwn(text: str) -> str:
    """Escape Slack mrkdwn control characters to prevent mention/link injection."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def format_user_ref(
    display_name: str,
    slack_user_id: str | None,
    slack_mentions_enabled: bool,
) -> str:
    """Format a user reference as Slack <@U...> ping only when mapped and unmuted."""
    if slack_user_id and slack_user_id.strip() and slack_mentions_enabled:
        return f"<@{slack_user_id.strip()}>"
    return _escape_mrkdwn(display_name)


def _header(text: str) -> dict[str, Any]:
    return {"type": "header", "text": {"type": "plain_text", "text": text[:150], "emoji": False}}


def _section(mrkdwn_text: str) -> dict[str, Any]:
    return {"type": "section", "text": {"type": "mrkdwn", "text": mrkdwn_text[:3000]}}


def _context(mrkdwn_text: str) -> dict[str, Any]:
    return {"type": "context", "elements": [{"type": "mrkdwn", "text": mrkdwn_text[:3000]}]}


def _ticket_url(base_url: str, project_key: str, ticket_key: str) -> str:
    return f"{base_url.rstrip('/')}/p/{project_key}/tickets/{ticket_key}"


def _ticket_link(base_url: str, event: DomainNotificationEvent) -> str:
    key = event.ticket_key or "TICKET"
    title = _escape_mrkdwn(event.ticket_title or "")
    url = _ticket_url(base_url, event.project_key, key)
    label = f"{key}: {title}" if title else key
    return f"*<{url}|{label}>*"


def _priority_label(priority: str | None) -> str:
    return (priority or "MEDIUM").title()


def _render_ticket_event(
    *,
    event: DomainNotificationEvent,
    base_url: str,
    assignee_ref: str | None,
    mentioned_refs: list[str] | None,
) -> tuple[str, list[dict[str, Any]]]:
    key = event.ticket_key or "TICKET"
    title = event.ticket_title or ""
    link = _ticket_link(base_url, event)
    actor = _escape_mrkdwn(event.actor_name)
    prio = _priority_label(event.priority)
    assignee = assignee_ref or "Unassigned"

    if event.event_type == "ticket.blocked":
        reason = _escape_mrkdwn(event.blocker_reason or "No reason provided")
        fallback = f"[{key}] Blocked: {title}"
        blocks = [
            _header(f"BLOCKED  •  {key}"),
            _section(f"{link}\n*Reason:* {reason}"),
            _context(
                f"*Project:* {event.project_key}  |  *Priority:* {prio}  |  "
                f"*Assignee:* {assignee}  |  *Flagged by:* {actor}"
            ),
        ]
        return fallback, blocks

    if event.event_type == "ticket.unblocked":
        fallback = f"[{key}] Unblocked: {title}"
        blocks = [
            _header(f"UNBLOCKED  •  {key}"),
            _section(f"{link}\n*Status:* {_escape_mrkdwn(event.status_key or 'IN_PROGRESS')}"),
            _context(f"*Project:* {event.project_key}  |  *Priority:* {prio}  |  *Updated by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "ticket.assigned":
        fallback = f"[{key}] Assigned to {assignee}: {title}"
        blocks = [
            _header(f"ASSIGNED  •  {key}"),
            _section(f"{link}\n*Assignee:* {assignee}"),
            _context(f"*Project:* {event.project_key}  |  *Priority:* {prio}  |  *Assigned by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "ticket.mentioned":
        mentions_str = ", ".join(mentioned_refs or [])
        excerpt = _escape_mrkdwn((event.comment_excerpt or "").strip())
        body = f"{link}\n*Mentioned:* {mentions_str}" if mentions_str else link
        if excerpt:
            body = f"{body}\n> {excerpt}"
        fallback = f"[{key}] Mentioned by {event.actor_name}: {title}"
        blocks = [
            _header(f"MENTIONED  •  {key}"),
            _section(body),
            _context(f"*Project:* {event.project_key}  |  *Mentioned by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "ticket.status_changed":
        from_s = _escape_mrkdwn(event.from_status_key or "UNKNOWN")
        to_s = _escape_mrkdwn(event.status_key or "UNKNOWN")
        fallback = f"[{key}] Status {event.from_status_key or ''} -> {event.status_key or ''}: {title}"
        blocks = [
            _header(f"STATUS  •  {key}"),
            _section(f"{link}\n*Transition:* {from_s} -> {to_s}"),
            _context(f"*Project:* {event.project_key}  |  *Priority:* {prio}  |  *Updated by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "ticket.comment_added":
        excerpt = _escape_mrkdwn((event.comment_excerpt or "").strip())
        body = f"{link}\n> {excerpt}" if excerpt else link
        fallback = f"[{key}] New comment by {event.actor_name}: {title}"
        blocks = [
            _header(f"COMMENT  •  {key}"),
            _section(body),
            _context(f"*Project:* {event.project_key}  |  *Author:* {actor}"),
        ]
        return fallback, blocks

    raise ValueError(f"Unsupported ticket notification event: {event.event_type}")


def _render_sprint_or_digest_event(
    *,
    event: DomainNotificationEvent,
    base_url: str,
) -> tuple[str, list[dict[str, Any]]]:
    base = base_url.rstrip("/")
    actor = _escape_mrkdwn(event.actor_name)
    sprint_name = _escape_mrkdwn(event.sprint_name or "Sprint")

    if event.event_type == "sprint.started":
        board_url = f"{base}/p/{event.project_key}/board"
        goal = _escape_mrkdwn(event.sprint_goal or "No sprint goal set")
        dates = f"{event.sprint_start_date or 'N/A'} -> {event.sprint_end_date or 'N/A'}"
        tickets = event.ticket_count or 0
        points = event.committed_points or 0
        fallback = f"[{event.project_key}] Sprint started: {event.sprint_name or 'Sprint'}"
        blocks = [
            _header(f"SPRINT STARTED  •  {event.project_key}"),
            _section(
                f"*<{board_url}|{sprint_name}>*\n*Goal:* {goal}\n"
                f"*Dates:* {dates}  |  *Tickets:* {tickets}  |  *Points:* {points}"
            ),
            _context(f"*Project:* {event.project_key}  |  *Started by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "sprint.completed":
        report_url = f"{base}/p/{event.project_key}/sprints"
        completed = event.completed_points or 0
        committed = event.committed_points or 0
        rolled = event.rolled_over_count or 0
        fallback = (
            f"[{event.project_key}] Sprint completed: {event.sprint_name or 'Sprint'} "
            f"({completed}/{committed} pts)"
        )
        blocks = [
            _header(f"SPRINT COMPLETED  •  {event.project_key}"),
            _section(
                f"*<{report_url}|{sprint_name}>*\n"
                f"*Completed:* {completed} / {committed} pts  |  *Rolled over:* {rolled}"
            ),
            _context(f"*Project:* {event.project_key}  |  *Completed by:* {actor}"),
        ]
        return fallback, blocks

    if event.event_type == "ticket.overdue_digest":
        lines: list[str] = []
        for item in event.overdue_tickets[:20]:
            t_key = str(item.get("key", ""))
            t_title = _escape_mrkdwn(str(item.get("title", "")))
            due = _escape_mrkdwn(str(item.get("due_date", "")))
            url = _ticket_url(base, event.project_key, t_key)
            lines.append(f"• <{url}|{t_key}: {t_title}> (due {due})")
        count = len(event.overdue_tickets)
        fallback = f"[{event.project_key}] Overdue digest: {count} ticket(s) past due"
        blocks = [
            _header(f"OVERDUE DIGEST  •  {event.project_key}"),
            _section("\n".join(lines)),
            _context(f"*Project:* {event.project_key}  |  *Overdue tickets:* {count}"),
        ]
        return fallback, blocks

    raise ValueError(f"Unsupported notification event: {event.event_type}")


def render_block_kit_payload(
    *,
    channel_id: str,
    event: DomainNotificationEvent,
    base_url: str,
    assignee_ref: str | None = None,
    mentioned_refs: list[str] | None = None,
) -> dict[str, Any]:
    """Render a complete Slack chat.postMessage payload with Block Kit + plain-text fallback."""
    if event.event_type in {"sprint.started", "sprint.completed", "ticket.overdue_digest"}:
        fallback_text, blocks = _render_sprint_or_digest_event(event=event, base_url=base_url)
    else:
        fallback_text, blocks = _render_ticket_event(
            event=event,
            base_url=base_url,
            assignee_ref=assignee_ref,
            mentioned_refs=mentioned_refs,
        )
    return {
        "project_id": str(event.project_id),
        "channel": channel_id,
        "text": fallback_text,
        "blocks": blocks,
    }
