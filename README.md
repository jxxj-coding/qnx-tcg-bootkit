# qnx-tcg-bootkit

> **Status: skeleton — validated against synthetic logs only; real QNX 8.0
> boot-log validation pending.**
>
> This tool has not yet booted a real QNX 8.0 image. Every timing number
> in the tests is synthetic. Real-log validation items are tracked in
> [`VALIDATION-TODO.md`](VALIDATION-TODO.md) and must be completed
> before this project is submitted anywhere.

Boot-timing analysis for QNX 8.0 running under **pure-TCG QEMU** — no
KVM, no libvirt, no hardware. It boots a minimal QNX `.ifs` image with
a direct `qemu-system-x86_64` command, parses the serial boot log into
timed phases (IPL → kernel → startup script → SSH ready), and compares
each phase against a saved baseline so a slowdown shows up as a
regression instead of a vague "it feels slower".

## Why this exists (and how it differs from QNX Bootlab)

[QNX Bootlab](https://devpost.com/software/qnx-bootlab) (submitted to
the same hackathon, 2026-11-06) already does one-click build + boot +
serial assertions, and it proved that QNX 8.0 boots under TCG — it
reports a 21.5 s TCG boot. Bootlab answers **"did it boot?"** with
PASS/FAIL assertions.

`qnx-tcg-bootkit` answers a different question: **"where did the boot
time go, and did it get slower than last time?"**

* **Timing attribution, not just assertions.** Each boot is broken
  into phases with durations, so a regression can be blamed on a
  specific stage (e.g. kernel init vs. startup script) instead of
  failing a single global check.
* **Baseline regression tracking.** A saved `parse` JSON becomes the
  baseline; `report` flags any phase slower than the baseline by more
  than a threshold (default 10%).
* **No libvirt.** Bootlab's flow goes through `mkqnximage --run`,
  which depends on libvirt networking (`check-net`). That check fails
  inside containerised VMs. This tool boots with a direct QEMU
  command, which is the only route that works on a KVM-less cloud VM.

Related prior work in the same space: the QNX deadline debugger
(post-hoc `.kev` analysis) and Permute (deterministic simulation).
This tool does neither — it is a boot-time profiler and minimal
launcher.

## Requirements

* Python 3.10+ (standard library only — zero third-party dependencies)
* `qemu-system-x86_64` 8.x for the `launch` subcommand
* A QNX 8.0 `.ifs` image (built with `mkqnximage` from QNX SDP 8.0,
  or with `mkifs`). Building the image is outside this tool's scope;
  see the codelab that accompanies this project.

## Memory budget (no-KVM host)

| Item | Budget |
|---|---|
| Guest RAM (`-m`) | 512 MB (raise to 1024 MB only if the host has ≥ 2 GB free) |
| Guest vCPUs (`-smp`) | 1 (TCG gains almost nothing from more cores) |
| Host RAM free before launch | ≥ 1.5 GB recommended |

Do not compile inside the guest: cross-compile on the host with `qcc`
and let the guest only run.

## Usage

```bash
# 1. Boot the image under TCG, capture the serial log (killed after 120 s;
#    a booted guest keeps running, so the timeout is the normal ending).
python3 bootkit.py launch --image ~/qnxvm/image.ifs --log logs/boot-001.log

# 2. Parse the log into timed phases.
python3 bootkit.py parse --log logs/boot-001.log --out logs/boot-001.json

# 3. Save the first good run as the baseline, then compare later runs.
cp logs/boot-001.json baseline.json
python3 bootkit.py report --current logs/boot-002.json --baseline baseline.json

# 4. Assert a boot is good (exit 0 = pass, 1 = fail).
python3 bootkit.py check --log logs/boot-002.log
python3 bootkit.py check --log logs/boot-002.log --max-seconds 60
```

`check` only asserts `Startup complete` by default. The SSH-ready
assertion is opt-in (`--ssh-ready-pattern <regex>
--require-ssh-ready`) because the real SSH-ready line format has not
been verified against a genuine QNX 8.0 boot log yet.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | OK — boot completed, no regression / all assertions passed |
| 1 | Regression found, boot incomplete, or an assertion failed |
| 2 | Usage / input error (missing file, bad JSON, bad regex, ...) |

`launch` returns 0 even when QEMU is stopped by the timeout: a
successfully booted QNX guest keeps running until killed, so the
timeout is the expected ending. Parse the log to judge the boot.

## What is NOT measured yet (TODO — real log)

* Real per-phase timings on this host. **TODO(real log)** — no boot
  time of this tool's own is claimed anywhere in this repo.
* The exact SSH-ready line format. **TODO(real log)**.
* Whether the guest's serial log carries `[ seconds ]` timestamps at
  all; the parser falls back to line order when it does not.
  **TODO(real log)**.

## Project layout

```
bootkit.py              CLI (launch / parse / report / check)
bootkit/
  __init__.py
  parse.py              Serial-log parser (timestamps, phases)
  report.py             JSON / Markdown reports, baseline comparison
  launch.py             QEMU command builder + runner (TCG)
tests/
  test_parse.py         Parser tests (synthetic logs only)
  test_report.py        Comparison/report tests (synthetic data only)
```

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).
