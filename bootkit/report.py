"""Turn parsed boot logs into JSON / Markdown and compare with a baseline.

Exit-code semantics (used by the ``bootkit.py`` CLI and documented in
the README):

* ``0`` — boot completed (``Startup complete`` seen) and no phase
  regressed beyond the threshold.
* ``1`` — at least one phase regressed beyond the threshold, or the
  boot did not complete (no ``Startup complete`` marker).
* ``2`` — usage / input error (unreadable file, malformed JSON, ...).

A phase only counts as regressed when *both* the baseline and the
current run have a duration for it, and the current duration exceeds
``baseline * (1 + threshold)``. A phase that got faster is never a
regression. Phases missing from either side are reported as
``missing``, not as regressions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from bootkit.parse import BootLog

__all__ = [
    "to_json",
    "PhaseComparison",
    "compare_to_baseline",
    "render_markdown",
    "EXIT_OK",
    "EXIT_REGRESSION",
    "EXIT_ERROR",
]

EXIT_OK = 0
EXIT_REGRESSION = 1
EXIT_ERROR = 2


def to_json(boot: BootLog) -> dict:
    """Serialise a parsed boot log (same shape as ``BootLog.as_dict``)."""
    return boot.as_dict()


@dataclass
class PhaseComparison:
    name: str
    baseline_seconds: float | None
    current_seconds: float | None
    change_ratio: float | None  # (current - baseline) / baseline
    regressed: bool
    missing: bool

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "baseline_seconds": self.baseline_seconds,
            "current_seconds": self.current_seconds,
            "change_ratio": self.change_ratio,
            "regressed": self.regressed,
            "missing": self.missing,
        }


def compare_to_baseline(
    baseline: dict,
    current: dict,
    threshold: float = 0.10,
) -> list[PhaseComparison]:
    """Compare current phase durations against a baseline JSON dict.

    ``baseline`` and ``current`` are dicts in the shape produced by
    :func:`to_json`. ``threshold`` is the allowed slowdown as a
    fraction (default 0.10 = 10%).
    """
    base_phases = {p["name"]: p for p in baseline.get("phases", [])}
    cur_phases = {p["name"]: p for p in current.get("phases", [])}

    comparisons: list[PhaseComparison] = []
    for name in sorted(set(base_phases) | set(cur_phases)):
        base = base_phases.get(name)
        cur = cur_phases.get(name)
        base_dur = base.get("duration_seconds") if base else None
        cur_dur = cur.get("duration_seconds") if cur else None

        if base is None or cur is None or base_dur is None or cur_dur is None:
            comparisons.append(PhaseComparison(
                name=name,
                baseline_seconds=base_dur,
                current_seconds=cur_dur,
                change_ratio=None,
                regressed=False,
                missing=True,
            ))
            continue

        if base_dur > 0:
            change = (cur_dur - base_dur) / base_dur
        else:
            change = 0.0 if cur_dur == 0 else float("inf")
        comparisons.append(PhaseComparison(
            name=name,
            baseline_seconds=base_dur,
            current_seconds=cur_dur,
            change_ratio=change,
            regressed=change > threshold,
            missing=False,
        ))
    return comparisons


def _fmt(value: float | None, suffix: str = " s") -> str:
    if value is None:
        return "n/a"
    return f"{value:.3f}{suffix}"


def render_markdown(
    current: dict,
    comparisons: list[PhaseComparison] | None = None,
    threshold: float = 0.10,
    title: str = "QNX TCG boot-timing report",
) -> str:
    """Render a Markdown regression report for one parsed boot."""
    lines = [f"# {title}", ""]
    total = current.get("total_seconds")
    lines.append(
        f"- Boot completed (``Startup complete`` seen): "
        f"{'yes' if current.get('has_startup_complete') else 'NO'}"
    )
    lines.append(f"- Total boot time: {_fmt(total)}")
    lines.append(f"- SSH ready seen: {'yes' if current.get('ssh_ready_found') else 'no'}")
    lines.append(f"- Log lines: {current.get('total_lines')} "
                 f"({current.get('timestamped_lines')} timestamped)")
    lines.append("")
    lines.append("## Phases")
    lines.append("")
    lines.append("| Phase | Start (s) | End (s) | Duration (s) | Complete |")
    lines.append("|---|---|---|---|---|")
    for phase in current.get("phases", []):
        lines.append(
            f"| {phase['name']} | {_fmt(phase['start_seconds'], '')} | "
            f"{_fmt(phase['end_seconds'], '')} | "
            f"{_fmt(phase['duration_seconds'], '')} | "
            f"{'yes' if phase['complete'] else 'NO'} |"
        )
    lines.append("")

    if comparisons is not None:
        lines.append(f"## Regression vs baseline (threshold +{threshold:.0%})")
        lines.append("")
        lines.append("| Phase | Baseline (s) | Current (s) | Change | Verdict |")
        lines.append("|---|---|---|---|---|")
        for comp in comparisons:
            if comp.missing:
                verdict = "missing data"
                change = "n/a"
            elif comp.regressed:
                verdict = "REGRESSION"
                change = f"+{comp.change_ratio:.1%}"
            elif comp.change_ratio is None:
                verdict = "n/a"
                change = "n/a"
            else:
                verdict = "ok"
                change = f"{comp.change_ratio:+.1%}"
            lines.append(
                f"| {comp.name} | {_fmt(comp.baseline_seconds, '')} | "
                f"{_fmt(comp.current_seconds, '')} | {change} | {verdict} |"
            )
        lines.append("")
        regressed = [c for c in comparisons if c.regressed]
        lines.append(
            f"**Overall: {'REGRESSION' if regressed else 'OK'}** — "
            f"{len(regressed)} phase(s) slower than baseline by more than "
            f"{threshold:.0%}."
        )
        lines.append("")

    if not current.get("has_startup_complete"):
        lines.append(
            "> WARNING: no ``Startup complete`` marker was found in this "
            "log. Treat every duration above as partial; the boot may "
            "have been cut off by the launch timeout."
        )
        lines.append("")

    return "\n".join(lines)


def load_json_file(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a JSON object at the top level")
    return data
