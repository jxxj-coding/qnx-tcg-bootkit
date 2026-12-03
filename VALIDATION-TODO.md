# Real-log validation TODO

This skeleton was built and tested **only against synthetic logs**
(see the header comments in `tests/test_parse.py` and
`tests/test_report.py`). Nothing here has been verified against a
genuine QNX 8.0 boot yet, because the myQNX registration is blocked
(waiting on the user for a US mailing address + telephone) and SDP 8.0
is not installed. Work through this list once QEMU boots a real image,
and tick each item only with evidence in hand (paste the real log
excerpt or the command output that proves it).

## Blocking: environment

- [ ] myQNX account created; QNX Everywhere license accepted + deployed
- [ ] QNX SDP 8.0 installed via QSC CLI to `~/qnx800`;
      `qcc`, `mkqnximage`, `traceprinter` resolve after
      `source ~/qnx800/qnxsdp-env.sh` (record the SDP version + build)
- [ ] `mkqnximage --type=qemu --arch=x86_64 --build` produces a
      ~170 MB image (record real size + build time)
- [ ] QEMU 8.2.2 launches the image with the `launch` subcommand;
      record whether `mkqnximage --run` (libvirt) works on this host
      or the direct-QEMU fallback is required

## 1. Real boot-log sample

- [ ] Capture a full real serial boot log to `logs/boot-001-real.log`
      (via `bootkit.py launch`, timeout as needed)
- [ ] Confirm the exact kernel banner line (node name, version
      string, target string) and update `KERNEL_BANNER_RE` if the
      real format differs
- [ ] Confirm the exact `Startup complete` line and its position
- [ ] Record the real total boot time under TCG (first timestamp →
      `Startup complete`) — do NOT copy Bootlab's 21.5 s; measure ours

## 2. Timestamp format

- [ ] Do real serial-log lines carry `[ seconds ]` or plain-seconds
      prefixes at all? If yes, note the exact format; if no, the
      parser's line-order fallback is the real behaviour — document it
      and consider adding a wall-clock fallback in `launch.py`
- [ ] Check timestamp monotonicity (any resets / wraps during boot?)

## 3. SSH-ready line format

- [ ] Find the real line that marks SSH as ready (if any) in the
      serial log; record it verbatim
- [ ] Set `--ssh-ready-pattern` to match it and re-run `parse` +
      `check --require-ssh-ready` against the real log
- [ ] If SSH readiness is only visible via `mkqnximage --getip` /
      an SSH probe (not in the serial log), document that and make
      `post_startup` depend on a probe result instead of a log line

## 4. Phase model vs reality

- [ ] Real per-phase durations: IPL, kernel, post-startup
      (record them; these become the first real `baseline.json`)
- [ ] Are there intermediate markers worth splitting out (e.g. a
      distinct "startup script" phase between the kernel banner and
      `Startup complete`)? If yes, add a marker + phase and extend the
      tests with the real line
- [ ] Regression threshold sanity: run the same image twice, confirm
      the run-to-run jitter, and pick a threshold above the jitter
      (default 10% may be too tight or too loose under TCG)

## 5. tracelogger / traceprinter sample (codelab material)

- [ ] SSH into the guest, run `tracelogger -w -s 3 -f /tmp/test.kev`,
      copy the `.kev` back, run `traceprinter -f test.kev`
- [ ] Save 3–5 real `traceprinter` output lines for the codelab
      (Section 7) — verbatim, with a plain-language reading of each

## 6. End-to-end CLI check on real data

- [ ] `bootkit.py launch` → `parse` → `report --baseline` →
      `check` all pass on the real log; paste the outputs into the
      codelab appendix
- [ ] Re-run the full unit-test suite after any parser change made
      for real-log compatibility (`python3 -m unittest discover -s tests -v`)
- [ ] Only after every item above is done: remove the "skeleton"
      status banner from `README.md` and replace the
      `TODO(real log)` placeholders with measured numbers
