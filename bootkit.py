#!/usr/bin/env python3
"""qnx-tcg-bootkit CLI: launch, parse, report and check QNX 8.0 boots
under pure-TCG QEMU (no KVM, no libvirt).

Subcommands
-----------
launch   Boot a QNX ``.ifs`` image with QEMU and capture the serial log.
parse    Parse a serial boot log to JSON (phases + total time).
report   Compare a parsed boot against a baseline and render Markdown.
check    Assert a boot log is good (``Startup complete`` seen, optional
         time budget and SSH-ready assertion).

Exit codes
----------
0  ok (boot completed, no regression / all assertions passed)
1  regression found, boot incomplete, or an assertion failed
2  usage / input error (missing file, bad JSON, bad regex, ...)

Standard library only. See README.md for the full story.
"""

from __future__ import annotations

import argparse
import json
import sys

from bootkit.launch import (
    DEFAULT_MEMORY_MB,
    DEFAULT_TIMEOUT_SECONDS,
    build_qemu_command,
    run_qemu,
)
from bootkit.parse import parse_log
from bootkit.report import (
    EXIT_ERROR,
    EXIT_OK,
    EXIT_REGRESSION,
    compare_to_baseline,
    load_json_file,
    render_markdown,
    to_json,
)


def _read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def cmd_launch(args: argparse.Namespace) -> int:
    try:
        command = build_qemu_command(
            args.image,
            memory_mb=args.memory,
            qemu=args.qemu,
            taskset_cpu=args.taskset_cpu,
            extra_args=args.extra_arg,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print("Running: " + " ".join(command))
    result = run_qemu(
        args.image,
        args.log,
        timeout_seconds=args.timeout,
        memory_mb=args.memory,
        qemu=args.qemu,
        taskset_cpu=args.taskset_cpu,
        extra_args=args.extra_arg,
    )
    print(f"Log written to: {result.log_path}")
    print(f"Elapsed: {result.elapsed_seconds:.1f} s "
          f"(timeout {args.timeout} s, timed out: {result.timed_out})")
    if result.timed_out:
        # A booted QNX guest keeps running until killed; a timeout is
        # the normal way a successful boot ends here.
        print("Note: QEMU was stopped by the timeout. Parse the log with "
              "`bootkit.py parse` to see how far the boot got.")
    return EXIT_OK


def cmd_parse(args: argparse.Namespace) -> int:
    try:
        text = _read_text(args.log)
        boot = parse_log(text, ssh_ready_pattern=args.ssh_ready_pattern)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    data = to_json(boot)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        print(f"Wrote {args.out}")
    else:
        print(json.dumps(data, indent=2))
    return EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    try:
        current = load_json_file(args.current)
        comparisons = None
        if args.baseline:
            baseline = load_json_file(args.baseline)
            comparisons = compare_to_baseline(
                baseline, current, threshold=args.threshold)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    text = render_markdown(
        current, comparisons=comparisons, threshold=args.threshold)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"Wrote {args.out}")
    else:
        print(text)
    if comparisons is not None and any(c.regressed for c in comparisons):
        return EXIT_REGRESSION
    if not current.get("has_startup_complete"):
        return EXIT_REGRESSION
    return EXIT_OK


def cmd_check(args: argparse.Namespace) -> int:
    """Assertions on a boot log.

    Only ``Startup complete`` is asserted by default. The time budget
    and the SSH-ready assertion are opt-in, because the real
    SSH-ready line format has not been verified against a genuine
    QNX 8.0 boot log yet (see VALIDATION-TODO.md).
    """
    try:
        text = _read_text(args.log)
        boot = parse_log(text, ssh_ready_pattern=args.ssh_ready_pattern)
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR

    failures: list[str] = []
    if not boot.has_startup_complete:
        failures.append("no 'Startup complete' marker in the log")
    if args.max_seconds is not None:
        if boot.total_seconds is None:
            failures.append("no timestamps: cannot check the time budget")
        elif boot.total_seconds > args.max_seconds:
            failures.append(
                f"total boot time {boot.total_seconds:.3f} s exceeds "
                f"budget {args.max_seconds:.3f} s")
    if args.require_ssh_ready:
        if not args.ssh_ready_pattern:
            print("error: --require-ssh-ready needs --ssh-ready-pattern",
                  file=sys.stderr)
            return EXIT_ERROR
        if not boot.ssh_ready_found:
            failures.append("SSH-ready line not found in the log")

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}")
        return EXIT_REGRESSION
    total = (f"{boot.total_seconds:.3f} s" if boot.total_seconds is not None
             else "unknown (no timestamps)")
    print(f"PASS: Startup complete seen, total boot time {total}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bootkit.py",
        description="QNX 8.0 boot-timing analysis under pure-TCG QEMU.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_launch = sub.add_parser(
        "launch", help="Boot a QNX .ifs image under QEMU, capture the log.")
    p_launch.add_argument("--image", required=True,
                          help="Path to the QNX .ifs image to boot.")
    p_launch.add_argument("--log", required=True,
                          help="File to write the serial console log to.")
    p_launch.add_argument("--timeout", type=int,
                          default=DEFAULT_TIMEOUT_SECONDS,
                          help="Kill QEMU after this many seconds "
                               "(default %(default)s).")
    p_launch.add_argument("--memory", type=int, default=DEFAULT_MEMORY_MB,
                          help="Guest RAM in MB (default %(default)s).")
    p_launch.add_argument("--qemu", default="qemu-system-x86_64",
                          help="QEMU binary (default %(default)s).")
    p_launch.add_argument("--taskset-cpu", type=int, default=None,
                          help="Pin QEMU to this host CPU core (optional).")
    p_launch.add_argument("--extra-arg", action="append", default=[],
                          help="Extra QEMU argument (repeatable).")
    p_launch.set_defaults(func=cmd_launch)

    p_parse = sub.add_parser("parse", help="Parse a boot log to JSON.")
    p_parse.add_argument("--log", required=True,
                         help="Serial boot log to parse.")
    p_parse.add_argument("--out", default=None,
                         help="Write JSON here instead of stdout.")
    p_parse.add_argument("--ssh-ready-pattern", default=None,
                         help="Regex for the SSH-ready line (optional, "
                              "unverified against real logs).")
    p_parse.set_defaults(func=cmd_parse)

    p_report = sub.add_parser(
        "report", help="Render a Markdown regression report.")
    p_report.add_argument("--current", required=True,
                          help="Parsed boot JSON (from `parse`).")
    p_report.add_argument("--baseline", default=None,
                          help="Baseline parsed-boot JSON (optional).")
    p_report.add_argument("--threshold", type=float, default=0.10,
                          help="Allowed slowdown fraction (default 0.10).")
    p_report.add_argument("--out", default=None,
                          help="Write Markdown here instead of stdout.")
    p_report.set_defaults(func=cmd_report)

    p_check = sub.add_parser("check", help="Assert a boot log is good.")
    p_check.add_argument("--log", required=True,
                         help="Serial boot log to check.")
    p_check.add_argument("--max-seconds", type=float, default=None,
                         help="Fail if total boot time exceeds this (s).")
    p_check.add_argument("--ssh-ready-pattern", default=None,
                         help="Regex for the SSH-ready line (optional).")
    p_check.add_argument("--require-ssh-ready", action="store_true",
                         help="Also require the SSH-ready line (needs "
                              "--ssh-ready-pattern).")
    p_check.set_defaults(func=cmd_check)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
