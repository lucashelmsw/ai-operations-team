"""Run report and the morning markdown summary."""

import os
from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional


@dataclass
class JobResult:
    name: str
    status: str = "pending"  # done | partial | skipped | failed | aborted
    processed: int = 0
    failed: int = 0
    already_done: int = 0
    cuts: int = 0
    reason: str = ""
    outputs: List[str] = field(default_factory=list)


@dataclass
class RunReport:
    started: datetime = field(default_factory=datetime.now)
    finished: Optional[datetime] = None
    results: List[JobResult] = field(default_factory=list)
    peak_c: Optional[float] = None
    trips: int = 0
    warnings: int = 0
    stop_reason: str = ""  # "" = ran to completion


def render_summary(report: RunReport) -> str:
    end = report.finished or datetime.now()
    mins = (end - report.started).total_seconds() / 60
    peak = f"{report.peak_c:.0f}°C" if report.peak_c is not None else "n/a (OS warning flag only)"
    lines = [
        f"# Overnight summary, {report.started:%Y-%m-%d}",
        "",
        f"- Started {report.started:%H:%M}, ran {mins:.0f} min",
        f"- Peak temperature: {peak}",
        f"- Thermal trips: {report.trips} (OS warnings seen: {report.warnings})",
        f"- Ended: {report.stop_reason or 'all jobs finished'}",
        "",
        "## Jobs",
        "",
        "| Job | Status | Processed | Failed | Already done | Cuts | Note |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in report.results:
        lines.append(f"| {r.name} | {r.status} | {r.processed} | {r.failed} | {r.already_done} | {r.cuts} | {r.reason} |")
    skipped = [r for r in report.results if r.status == "skipped"]
    ran = [r for r in report.results if r.status in ("done", "partial")]
    lines += ["", f"**Ran:** {', '.join(r.name for r in ran) or 'nothing'}", "",
              f"**Skipped:** {', '.join(f'{r.name} ({r.reason})' for r in skipped) or 'nothing'}", ""]
    return "\n".join(lines)


def write_summary(report: RunReport, directory: str) -> str:
    directory = os.path.expanduser(directory)
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, f"summary-{report.started:%Y-%m-%d}.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_summary(report))
    return path
