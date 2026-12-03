"""Parse QNX 8.0 serial boot logs into timed phases.

Only log lines that are documented to exist are matched by name:

* ``Startup complete`` — the boot-finished marker (documented in the
  JetBrains CLion QNX walkthrough and in the ``mkqnximage`` workflow).
* ``QNX noname 8.0.0 ... x86pc x86_64`` — the kernel banner line
  (same sources). Matched with a regex, not a literal string, because
  the node name and version suffix may vary between builds.

No other QNX output format is assumed. Anything not matched is kept
as an opaque line; unknown lines never cause a parse failure.

Timestamps
----------
A line may carry a seconds-since-boot prefix in one of two forms::

    [ 123.456] <text>
    123.456 <text>

or carry no timestamp at all. When a phase boundary has no timestamp,
its duration is reported as ``None`` and phases fall back to line
order only. Durations are therefore only as trustworthy as the
timestamps in the log; see ``VALIDATION-TODO.md``.

Phases
------
Markers are looked for in order and phases are the intervals between
consecutive markers:

* ``ipl``       — first line -> kernel banner
* ``kernel``    — kernel banner -> ``Startup complete``
* ``post_startup`` — ``Startup complete`` -> SSH-ready line
  (only present when an SSH-ready pattern is supplied *and* matched)

The SSH-ready line format is NOT yet verified against a real boot
log, so its pattern is configurable and disabled by default. See
``VALIDATION-TODO.md``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

__all__ = ["Phase", "BootLog", "parse_log", "KERNEL_BANNER_RE",
           "STARTUP_COMPLETE"]

STARTUP_COMPLETE = "Startup complete"

# Kernel banner, e.g. "QNX noname 8.0.0 ... x86pc x86_64".
# Only the documented shape is assumed: "QNX", a node name, an 8.0.x
# version, and the "x86pc" target string.
KERNEL_BANNER_RE = re.compile(r"QNX\s+\S+\s+8\.0\.\d+.*x86pc")

# Optional seconds-since-boot prefix: "[ 123.456] " or "123.456 ".
TIMESTAMP_RE = re.compile(
    r"^\s*(?:\[\s*(?P<bracket>\d+(?:\.\d+)?)\s*\]|(?P<plain>\d+(?:\.\d+)?))\s+"
)


@dataclass
class Phase:
    """One timed interval of the boot."""

    name: str
    start_seconds: float | None
    end_seconds: float | None
    start_line: int
    end_line: int
    complete: bool = True  # False when the end marker was never seen

    @property
    def duration_seconds(self) -> float | None:
        if self.start_seconds is None or self.end_seconds is None:
            return None
        return self.end_seconds - self.start_seconds

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "start_seconds": self.start_seconds,
            "end_seconds": self.end_seconds,
            "duration_seconds": self.duration_seconds,
            "start_line": self.start_line,
            "end_line": self.end_line,
            "complete": self.complete,
        }


@dataclass
class BootLog:
    """Result of parsing one serial boot log."""

    phases: list[Phase] = field(default_factory=list)
    total_seconds: float | None = None
    has_startup_complete: bool = False
    ssh_ready_found: bool = False
    total_lines: int = 0
    timestamped_lines: int = 0

    def phase(self, name: str) -> Phase | None:
        for phase in self.phases:
            if phase.name == name:
                return phase
        return None

    def as_dict(self) -> dict:
        return {
            "total_seconds": self.total_seconds,
            "has_startup_complete": self.has_startup_complete,
            "ssh_ready_found": self.ssh_ready_found,
            "total_lines": self.total_lines,
            "timestamped_lines": self.timestamped_lines,
            "phases": [p.as_dict() for p in self.phases],
        }


@dataclass
class _Line:
    number: int  # 1-based
    seconds: float | None
    text: str


def _split_timestamp(raw: str) -> tuple[float | None, str]:
    match = TIMESTAMP_RE.match(raw)
    if not match:
        return None, raw.strip()
    value = match.group("bracket") or match.group("plain")
    return float(value), raw[match.end():].strip()


def parse_log(text: str, ssh_ready_pattern: str | None = None) -> BootLog:
    """Parse boot-log text into :class:`BootLog`.

    ``ssh_ready_pattern`` is an optional regex for the line that marks
    SSH as ready. It is off by default because the real line format
    has not been verified against a genuine QNX 8.0 boot log yet.
    """
    ssh_re = re.compile(ssh_ready_pattern) if ssh_ready_pattern else None

    lines: list[_Line] = []
    for i, raw in enumerate(text.splitlines(), start=1):
        seconds, stripped = _split_timestamp(raw)
        lines.append(_Line(number=i, seconds=seconds, text=stripped))

    # Locate markers in order. The kernel banner must come before
    # "Startup complete"; if the banner is missing we still anchor the
    # boot at the first line and at "Startup complete" when present.
    kernel_idx: int | None = None
    startup_idx: int | None = None
    ssh_idx: int | None = None
    for i, line in enumerate(lines):
        if kernel_idx is None and KERNEL_BANNER_RE.search(line.text):
            kernel_idx = i
        if startup_idx is None and STARTUP_COMPLETE in line.text:
            startup_idx = i
        if ssh_re is not None and ssh_idx is None and ssh_re.search(line.text):
            ssh_idx = i

    result = BootLog(
        total_lines=len(lines),
        timestamped_lines=sum(1 for ln in lines if ln.seconds is not None),
        has_startup_complete=startup_idx is not None,
        ssh_ready_found=ssh_idx is not None,
    )

    first = lines[0] if lines else None

    def seconds_of(idx: int | None) -> float | None:
        if idx is None:
            return None
        return lines[idx].seconds

    def line_no(idx: int | None) -> int:
        return lines[idx].number if idx is not None else (len(lines) or 0)

    # Phase: ipl — first line -> kernel banner (or EOF if no banner).
    if first is not None:
        end_idx = kernel_idx if kernel_idx is not None else len(lines) - 1
        result.phases.append(Phase(
            name="ipl",
            start_seconds=first.seconds,
            end_seconds=seconds_of(end_idx),
            start_line=first.number,
            end_line=line_no(end_idx),
            complete=kernel_idx is not None,
        ))

    # Phase: kernel — kernel banner -> "Startup complete".
    if kernel_idx is not None:
        end_idx = startup_idx if startup_idx is not None else len(lines) - 1
        result.phases.append(Phase(
            name="kernel",
            start_seconds=seconds_of(kernel_idx),
            end_seconds=seconds_of(end_idx),
            start_line=line_no(kernel_idx),
            end_line=line_no(end_idx),
            complete=startup_idx is not None,
        ))

    # Phase: post_startup — "Startup complete" -> SSH-ready line.
    if startup_idx is not None and ssh_idx is not None:
        result.phases.append(Phase(
            name="post_startup",
            start_seconds=seconds_of(startup_idx),
            end_seconds=seconds_of(ssh_idx),
            start_line=line_no(startup_idx),
            end_line=line_no(ssh_idx),
            complete=True,
        ))

    # Total boot time: first timestamp -> "Startup complete" timestamp.
    if first is not None and startup_idx is not None:
        if first.seconds is not None and lines[startup_idx].seconds is not None:
            result.total_seconds = lines[startup_idx].seconds - first.seconds

    return result
