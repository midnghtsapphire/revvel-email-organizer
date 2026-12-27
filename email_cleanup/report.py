"""Markdown cleanup report generation."""

from __future__ import annotations

import os
from pathlib import Path

from email_cleanup.models import CleanupReport, SenderStats


def _sender_table(senders: list[SenderStats], limit: int = 15) -> str:
    if not senders:
        return "_None identified._\n"
    lines = [
        "| Sender | Messages | Unread | Promotional | Excluded | Candidates |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for stats in senders[:limit]:
        lines.append(
            f"| `{stats.sender_email}` | {stats.message_count} | {stats.unread_count} | "
            f"{stats.promotional_count} | {stats.excluded_count} | {stats.candidate_count} |"
        )
    return "\n".join(lines) + "\n"


def render_markdown(report: CleanupReport) -> str:
    mode = "DRY RUN (no mailbox changes)" if report.dry_run else "APPLY (non-destructive actions)"
    lines = [
        "# Revvel Email Cleanup Report",
        "",
        f"- **Generated:** {report.generated_at}",
        f"- **Mode:** {mode}",
        f"- **Query:** `{report.query}`",
        f"- **Messages scanned:** {report.scanned}",
        f"- **Promotional / newsletter:** {report.promotional}",
        f"- **Safety exclusions:** {report.excluded}",
        f"- **Cleanup candidates:** {report.candidates}",
        f"- **Actions applied:** {report.applied}",
        "",
        "## Safety exclusions",
        "",
    ]
    if report.exclusion_counts:
        lines.extend(
            [
                "| Reason | Count |",
                "| --- | ---: |",
            ]
        )
        for reason, count in sorted(report.exclusion_counts.items()):
            lines.append(f"| `{reason}` | {count} |")
        lines.append("")
    else:
        lines.append("_No messages matched a safety exclusion._")
        lines.append("")

    lines.extend(
        [
            "## High-volume promotional / newsletter senders",
            "",
            _sender_table(report.high_volume_senders),
            "## Top senders",
            "",
            _sender_table(report.sender_stats),
            "## Planned or applied actions",
            "",
        ]
    )
    if report.action_counts:
        lines.extend(["| Action | Count |", "| --- | ---: |"])
        for action, count in sorted(report.action_counts.items()):
            lines.append(f"| `{action}` | {count} |")
        lines.append("")
    else:
        lines.append("_No cleanup actions matched the configured rules._")
        lines.append("")

    candidates = [item for item in report.decisions if item.candidate]
    lines.append("## Candidate messages")
    lines.append("")
    if not candidates:
        lines.append("_None._")
        lines.append("")
    else:
        lines.extend(
            [
                "| Action | Rule | Sender | Subject |",
                "| --- | --- | --- | --- |",
            ]
        )
        for decision in candidates[:50]:
            subject = decision.message.subject.replace("|", "\\|") or "(no subject)"
            lines.append(
                f"| `{decision.action}` | `{decision.matched_rule}` | "
                f"`{decision.message.sender_email}` | {subject} |"
            )
        if len(candidates) > 50:
            lines.append("")
            lines.append(f"_Showing 50 of {len(candidates)} candidates._")
        lines.append("")

    if report.dry_run:
        lines.extend(
            [
                "## Dry-run notice",
                "",
                "No messages were archived, labeled, or moved to Trash. "
                "Re-run with `DRY_RUN=false` only after reviewing this report.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Apply notice",
                "",
                "Only archive, label, or Trash actions were used. "
                "Messages were never permanently deleted.",
                "",
            ]
        )

    if report.errors:
        lines.append("## Errors")
        lines.append("")
        for error in report.errors:
            lines.append(f"- {error}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def write_report(markdown: str, report_path: Path) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(markdown, encoding="utf-8")


def write_github_step_summary(markdown: str) -> None:
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_path:
        return
    with open(summary_path, "a", encoding="utf-8") as handle:
        handle.write(markdown)
        if not markdown.endswith("\n"):
            handle.write("\n")
