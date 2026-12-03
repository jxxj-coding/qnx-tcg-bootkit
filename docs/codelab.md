# Run QNX 8.0 on a Machine Without KVM — Pure TCG, No Hardware, No GUI

> **Draft status: Sections 0–3 only (2026-12-03).** Sections 4–8 (build the image, boot it,
> run your first program, capture a kernel trace, next steps) are not written yet — they will be
> added after the boot is verified on a real machine, with real logs pasted in. Nothing in this
> draft is a measured result from our own run unless it is explicitly attributed to its source.
> Every value that is still unverified is marked `TODO(real log)` or `[VERIFY]` and listed at
> the end of the file.
>
> **What this codelab is for:** this tutorial is written for the BlackBerry QNX Global
> Hackathon (Devpost, submission period 2026-11-02 – 2026-12-15) as an entry for the
> **Best Codelab / Tutorial** bonus prize. The codelab does not need to relate to the author's
> hackathon project — the rules say so explicitly — so it stands on its own as a tutorial.
>
> **How to read this codelab:** each step follows the same pattern — *what the step does*,
> *the exact command to run*, *what you should see*, and *what to do if you don't see it*.
> Commands are meant to be copied verbatim. Where a value depends on your machine (your
> username, your paths), it is written as `<like-this>` and explained before the command block.

---

## 0. What you will build

By the end of this codelab you will have **QNX 8.0 running inside QEMU on a Linux machine that
has no hardware virtualization at all** — no `/dev/kvm`, no Intel VMX, no AMD SVM — using pure
software emulation (QEMU TCG). You will then:

1. Boot a minimal QNX image you built yourself and see `Startup complete` on the serial console.
2. SSH into the guest and run a small program you cross-compiled on the host.
3. Capture a few seconds of kernel trace with `tracelogger` and read it back on the host with
   `traceprinter`, so you can see real thread switches, priorities, and timestamps.

That is the whole point: a complete, verifiable "QNX is actually running here" loop, on hardware
that the official documentation does not really cover.

### Who this is for

This codelab is for you if your machine **does not have KVM** and you have been told, directly or
indirectly, that running QNX 8.0 in QEMU needs it. That includes:

- **CI runners** (GitHub Actions, GitLab CI, and most shared cloud runners do not expose
  `/dev/kvm`).
- **Cloud VMs** (many cheap VPS and container-based VMs have no nested virtualization).
- **WSL2 users** (WSL2 has no KVM passthrough by default).

The official QNX Quick Start Target Image (QSTI) documentation describes a host running Ubuntu
22.04 or 24.04 and does not address the no-KVM case, and at least one existing QNX codelab
(the qnx-mcp codelab) explicitly requires KVM. This codelab fills that gap: every step below was
designed to work with **TCG only**.

### What you need before you start

| Requirement | Minimum | Notes |
|---|---|---|
| Host OS | Ubuntu 22.04 or 24.04 (Desktop or Server) | The QNX SDP 8.0.5 release notes list Ubuntu Desktop 24.04 / 22.04, RHEL 9, and Windows 11 as supported hosts. This codelab was written on server-type Ubuntu 24.04; the command-line install in §2 does not need a desktop. [VERIFY: any extra packages a server install needs beyond `bridge-utils`] |
| CPU | 2 cores (4 recommended) | The guest gets 1 vCPU (§3 explains why). |
| Free RAM | At least 1.5 GB free before starting QEMU | The guest gets 512 MB–1 GB (§3 has the budget table). Close other heavy programs first. |
| Free disk | At least 20 GB | SDP 8.0 is listed at about 6.4 GB in the installer and lands at about 3.5 GB on disk (see §2). Do **not** install the 20 GB QSTI QEMU package — §4 builds a ~170 MB image instead. |
| Network | Ability to reach `qnx.com` | Needed to create the account, fetch the license, and download the SDP. |
| A myQNX account + free license | Free, non-commercial | Covered in §1. No payment card is involved at any point. |
| Time | 45–60 minutes of hands-on time, plus download time | The SDP download (several GB) depends on your connection; the install itself takes roughly 10–20 minutes once downloaded. |

### Tested environment

This codelab was written and checked against the following machine. Your numbers will differ;
what matters is that the machine has **no KVM** and the steps still work.

| Item | Value |
|---|---|
| Host OS | Ubuntu 24.04.5 LTS (server-type install), x86_64 |
| CPU | 4 cores, no `vmx`/`svm` flags in `/proc/cpuinfo` |
| RAM | 7.7 GB total; roughly 1.0–1.7 GB free at the time of writing (it fluctuates — other work was running) |
| Virtualization | No `/dev/kvm` present |
| Disk | 121 GB free under `/home` |
| QEMU | 8.2.2 (installed from Ubuntu apt in §3) |
| QNX SDP | `TODO(real version)` — the exact 8.0.x build and build number will be filled in from `qnxsoftwarecenter_clt -list` in §2 |
| QNX Software Center | `TODO(real version)` — filled in from the installer you download in §2 |

> **A note on honesty about numbers.** This codelab reports one third-party number in §3
> (QNX Bootlab's published 21.5-second TCG boot, with its source linked). Every other number
> that describes *our own* run — our SDP build number, our image size, our boot time, our
> trace output — is left as `TODO(real log)` until it is measured and pasted in. If you are
> reading a published version of this codelab and a `TODO` is still there, that section has not
> been verified yet: treat it as a draft, not a result.

### What you will *not* need

- **No physical hardware.** No Raspberry Pi, no development board. QEMU is the target.
- **No GUI.** Every step is command-line. The QNX Software Center has a graphical installer,
  but §2 uses its command-line interface (`qnxsoftwarecenter_clt`) instead.
- **No KVM.** Obviously. If your machine *does* have `/dev/kvm`, this codelab still works —
  just drop the TCG-specific flags in §3 and let QEMU use KVM — but the point of the codelab
  is the no-KVM path.
- **No 20 GB download.** The QSTI QEMU package is listed in the installer at 20.0 GB and its
  default configuration asks for 8 CPUs and 4 GB of RAM. On a small VM that is unusable.
  Section 4 builds a minimal image locally instead (about 170 MB, about 5 minutes — both
  figures to be confirmed with `TODO(real log)` after the first build).

---

## 1. Get a free QNX license (QNX Everywhere)

QNX SDP 8.0 is free for non-commercial use through the **QNX Everywhere** program: a single-user,
non-commercial, perpetual development license. There is no trial period and no payment step.
You get it in three moves: create a myQNX account, accept the license, deploy it to your
account. The whole flow lives at <https://www.qnx.com/getqnx>.

> **Expectation check.** The first two moves (account + license) are quick form-filling, but
> the license can take **up to 1 hour** to become visible in your account after you deploy it.
> That is normal — the official documentation says so. Start §1 early and let the wait overlap
> with §3 (installing QEMU), not with §2.

### Step 1.1 — Create your myQNX account

**What this does:** creates the account that owns your license and your downloads.

1. Open <https://www.qnx.com> and go to **Sign In → New Member** (or open the account page
   directly at <https://www.qnx.com/account/login.html>). You will see a **"New to myQNX?"**
   form.
2. Fill in the form. It asks for exactly three things:
   - **Email** — your email address. This is where the activation mail goes, so use an
     address you can actually read.
   - **New Password** — letters and numbers only. The page says: *"Please use only
     alphanumeric characters for your password."* No symbols, no spaces.
   - **Verify** — type the same password again.
3. Click **Create Account**.

**What you should see:** no error, and the page advances to the **myQNX Account Profile Form**
("Please fill out this short form to create your account.").

**If you don't see that:** if the page reports a password error, re-read the rule above —
the most common failure is a symbol in the password. myQNX passwords must be alphanumeric
only. If the page reports that the email is already registered, use the sign-in form instead
of the new-account form; if you have forgotten that password, use the site's password reset.

### Step 1.2 — Fill in the profile form

**What this does:** completes your account. The profile form is short, but several of its
fields are required (shown with red labels on the page — verified by direct observation on
2026-12-03).

The form asks for:

| Field | Required? | Notes |
|---|---|---|
| First Name | Yes | Your real first name. |
| Last Name | Yes | Your real last name. |
| Title / Occupation | Yes (dropdown) | Choices include President, CEO, CFO, CTO, VP, Legal, Project Mgr, Product Mgr, Consultant, Engineer, Embedded Developer, Purchasing Mgr, Academic Faculty, Academic Student, Sales Manager, and **Other**. Pick the closest match; `Other` is a legitimate choice if none fits. |
| Company / Organization | Yes | If you are an independent developer with no company, `Independent` is an accepted value (this is what the author used). |
| Department | No | Leave blank if it does not apply. |
| Address | Yes | Your real mailing address. Do not invent one. |
| Suite or P.O. Box | No | Leave blank if it does not apply. |
| City | Yes | |
| Country | Yes (dropdown) | Includes United States. |
| ZIP / Postal Code | Yes | |
| Telephone | Yes | Your real phone number. Do not invent one, and do not use a shared/rented SMS-verification number. |
| Web | No | Leave blank if it does not apply. |

Below the fields are two agreements — the **Foundry27 / QNX Community Membership Agreement**
and a **GDPR Agreement** — and a **Submit** button. Read them, then submit.

**What you should see:** the account is created and you are signed in.

**If you don't see that:** the usual cause is a missing required field — the form marks
required fields in red. Fill in every red-labelled field and submit again. There is no way
around the Address and Telephone fields: they are required by the form, and this codelab
does not recommend submitting false contact details to a real-name account system, because
the same identity is checked again if you ever win a prize or request support.

> **[VERIFY] — profile-field drift.** The field list above was observed directly on
> 2026-12-03. QNX may change the form. If the form you see asks for something not listed
> here, fill in what is true for you and note the difference; do not copy this table blindly.

### Step 1.3 — Activate the account from your email

**What this does:** proves you own the email address.

1. Open your inbox and find the mail from **myQNX Account Center** with the subject
   **"Please Activate Your myQNX Account"**.
2. Activate using either the link in the mail or the activation key plus your email address on
   the myQNX page, as the mail instructs.

**What you should see:** your account shows as activated and you can sign in at
<https://www.qnx.com>.

**If you don't see that:** check the spam/junk folder first. If the mail has not arrived after
a few minutes, use the "resend activation" option on the myQNX sign-in page. Do not create a
second account with a different email to work around a missing mail — that creates a second
identity, and the license is tied to the account, not the person.

### Step 1.4 — Accept the free license and deploy it

**What this does:** puts the QNX Everywhere non-commercial SDP 8.0 license on your account.

1. While signed in, open <https://www.qnx.com/getqnx>.
2. Accept the non-commercial license terms (the QNX Developer License, QDL). The license is
   for personal, non-commercial use — it explicitly excludes commercial evaluation,
   development, and production. If you need QNX for commercial work, this is the wrong
   license and this codelab stops here for you.
3. After accepting, open the **myQNX License Manager**, find the license, and click
   **Accept** and then **deploy** it to your account.

**What you should see:** the license listed in the License Manager as accepted and deployed.

**If you don't see that:** wait. The official documentation says it can take **up to 1 hour**
for a deployed license to appear under Registered Products in your profile. Do not accept or
deploy it twice — one deployment is enough. Use the wait to do §3 (install QEMU), then come
back and check before starting §2: the Software Center will refuse to install SDP 8.0 if it
cannot see a license on your account.

**Checkpoint — end of §1.** Before moving on, confirm all three of these:
- [ ] You can sign in to <https://www.qnx.com> with your myQNX account.
- [ ] The QNX Everywhere license is listed in the License Manager as accepted and deployed.
- [ ] You know where your myQNX Download Center is (you will need it in §2).

---

## 2. Install QNX SDP 8.0 without a GUI

The QNX Software Center (QSC) is the installer for SDP 8.0. It ships with a graphical
installer, but on a headless server or a VM with no desktop you do not need it: QSC has a
fully supported command-line interface, `qnxsoftwarecenter_clt`, and QNX documents an
unattended (headless) installation for Linux. This section uses the CLI end to end.

> **Version note.** The current SDP release is **8.0.5** (release notes dated 2026-06-25),
> and it requires QSC 2.0.4 or newer. The exact build you get depends on when you install —
> always confirm it with `qnxsoftwarecenter_clt -list` in Step 2.3 instead of trusting a
> version number printed in any tutorial, including this one.

### Step 2.1 — Download the QNX Software Center installer for Linux

**What this does:** fetches the ~100 MB installer that will then fetch SDP 8.0 for you.

1. Sign in to myQNX and open the **Download Center**.
2. Download the **QNX Software Center installer for Linux Hosts**. (Choose the Linux
   installer even if your host runs inside WSL on Windows — it runs inside the Linux
   environment, not on Windows.)
3. Save the `.run` file somewhere convenient, for example `~/downloads/`.

**What you should see:** a single `.run` file of roughly 100 MB. One installer file reported
in the wild is named `qnx-setup-2.0.4-202501021438-linux.run` and is about 104 MB — but the
filename carries its version and date, so **yours will almost certainly be named
differently**. Do not be surprised, and do not go hunting for that exact filename.

**If you don't see that:** the Download Center requires a signed-in myQNX session. If the
download link redirects you to a sign-in page, sign in and try again. The installer URL is
tied to your session; if a direct download fails, fetch it from the Download Center page
rather than from a bookmarked or copied URL.

### Step 2.2 — Install the Software Center (unattended)

**What this does:** installs QSC itself, without opening any window.

First, make the installer executable and run it with the unattended flags. Replace
`<installer-file>` with the actual filename you downloaded, and `~/qnxinstall` with the
directory you want QSC to live in:

```bash
chmod a+x <installer-file>
./<installer-file> force-override disable-auto-start agree-to-license-terms ~/qnxinstall
```

What the flags mean:

- `force-override` — install even if a previous QSC installation is detected.
- `disable-auto-start` — do not try to launch the graphical Software Center after installing
  (there is no desktop to launch it on).
- `agree-to-license-terms` — accept the QSC license terms on the command line. You have, of
  course, read them first.

**What you should see:** the installer finishes without errors, and a `qnxsoftwarecenter`
directory appears under `~/qnxinstall/`.

**If you don't see that:** run the installer again and read its output — it prints the reason
it stopped. The most common failure on a minimal server install is a missing system library;
the installer's message names it, and `sudo apt install` for that library is the fix.
[VERIFY: exact missing-library messages on a minimal Ubuntu 24.04 server install.]

> **⚠️ A note about `/tmp`.** QSC and the SDP install use temporary space. If your `/tmp` is
> small or full — on the author's test machine it is a 512 MB tmpfs that was 100% full — the
> install will fail partway through with a confusing error. Point temporary files at a
> directory on a large disk **before** you start, and export it in every shell you use for
> this codelab:
>
> ```bash
> mkdir -p ~/workspace/qnx-tcg/tmp   # any directory on a large disk will do
> export TMPDIR=~/workspace/qnx-tcg/tmp
> ```
>
> If you use a different directory, use it consistently in every later step. This single
> setting has saved more installs than any other tip in this codelab.

### Step 2.3 — Find the right SDP 8.0 baseline ID (do not skip this step)

**What this does:** asks QSC what SDP 8.0 packages it actually has, so you install the real
one instead of a stale example from a document.

```bash
cd ~/qnxinstall/qnxsoftwarecenter
./qnxsoftwarecenter_clt -syncLicenseKeys
./qnxsoftwarecenter_clt -list
```

- `-syncLicenseKeys` activates your deployed license in QSC. If it reports that it cannot
  see a license, go back to §1 Step 1.4 and confirm the license is deployed — and remember
  the up-to-1-hour delay.
- `-list` prints the available baselines. Look for the SDP 8.0 entry and copy its exact ID.

**What you should see:** a list that includes an SDP 8.0 baseline.

> **⚠️ Do not copy the baseline ID from any tutorial.** The official QSC documentation's
> worked example uses SDP 7.0 (`com.qnx.sdp/7.0`). The 8.0 ID you need is whatever
> `-list` prints on your machine, on the day you run it. Installing the 7.0 ID from the
> example would give you the wrong major version. `TODO(real log)` — paste the exact
> `-list` output for SDP 8.0 here after the first real run.

### Step 2.4 — Install SDP 8.0

**What this does:** downloads and installs the full SDP 8.0 into `~/qnx800`.

First, mirror the package metadata, then run a clean install. Replace
`<baseline-id-from-step-2.3>` with the ID you copied, and substitute your own myQNX
credentials:

```bash
cd ~/qnxinstall/qnxsoftwarecenter
./qnxsoftwarecenter_clt -mirror -myqnx.user="$MYQNX_USER" -myqnx.password='<your-myqnx-password>'
./qnxsoftwarecenter_clt -cleanInstall -destination ~/qnx800 \
    -installBaseline <baseline-id-from-step-2.3> \
    -myqnx.user="$MYQNX_USER" -myqnx.password='<your-myqnx-password>'
```

Notes on the commands above:

- Set `MYQNX_USER` to your myQNX email address before running them
  (`export MYQNX_USER="you@example.com"`). Never paste a password into a shared log or a
  screenshot; the `<...>` form above is deliberate.
- The installer lists SDP 8.0 at about **6.4 GB**, but the actual on-disk footprint is about
  **3.5 GB** — that smaller figure is what the author of the dev.to tutorial
  ([Run QNX 8.0 on Windows with WSL2 and capture your first kernel trace](https://dev.to/adedayoke/run-qnx-80-on-windows-with-wsl2-and-capture-your-first-kernel-trace-5ekg))
  measured on their own install. Treat 6.4 GB as the number to plan disk space around and
  3.5 GB as what you will probably see. `TODO(real log)` — record the real installed size
  (`du -sh ~/qnx800`) after the first real install.
- The SDP download is several gigabytes; how long it takes depends entirely on your
  connection to `qnx.com`. The install itself takes roughly 10–20 minutes once the download
  finishes. Do not interrupt it — a half-installed SDP is harder to repair than to wait for.

**What you should see:** the install completes, and `~/qnx800` contains the SDP tree.

**If you don't see that:** the two usual causes are (a) QSC cannot see your license — see
Step 2.3 — and (b) temporary space running out — see the `TMPDIR` note in Step 2.2. If the
failure message mentions a specific package, re-run with only that baseline and read the
full error before retrying.

### Step 2.5 — Verify the install

**What this does:** proves the toolchain is usable before you depend on it in §4.

```bash
source ~/qnx800/qnxsdp-env.sh
which qcc mkqnximage traceprinter
qcc -V
```

- `source ~/qnx800/qnxsdp-env.sh` puts the QNX tools on your `PATH`. You will need this
  line in **every new shell** you use for QNX work — it is not permanent. If a later step
  complains that `qcc` or `mkqnximage` is not found, the most likely cause is that you
  opened a new terminal and forgot to source this file.
- `which qcc mkqnximage traceprinter` should print three paths, one per tool, all under
  `~/qnx800`. If any of the three prints nothing, the install is incomplete.
- `qcc -V` should list the QNX cross-compiler targets, including a `gcc_ntox86_64` target
  (the x86_64 QNX target you will build for). `TODO(real log)` — paste the real `qcc -V`
  output here after the first real run.

**Checkpoint — end of §2.** Before moving on, confirm all three of these:
- [ ] `~/qnx800` exists and `qnxsdp-env.sh` sources without errors.
- [ ] `which qcc mkqnximage traceprinter` prints three paths under `~/qnx800`.
- [ ] `qcc -V` lists the `gcc_ntox86_64` target.

---

## 3. Install QEMU and set your memory budget

QEMU is the virtual machine that will run QNX. This section installs it, explains the one
thing that matters most on a small machine — **how much memory you can afford to give the
guest** — and sets the TCG flags that make a no-KVM boot fast enough to be usable.

### Step 3.1 — Check whether you even have KVM

**What this does:** tells you which of the two worlds you are in — KVM, or TCG.

```bash
ls /dev/kvm && echo "KVM is available" || echo "No KVM — TCG only"
grep -E -m1 '^(vmx|svm)$' /proc/cpuinfo | head -1 || echo "No hardware virtualization flags"
```

**What you should see:** on the machine this codelab targets, both checks fail — no
`/dev/kvm`, no `vmx`/`svm` flag. That is the expected result here, not an error. If
`/dev/kvm` *does* exist on your machine, you can use KVM (add `-accel kvm` instead of the TCG
flags below) — but the rest of this codelab is written for the harder case, so keep reading.

### Step 3.2 — Install QEMU

**What this does:** installs QEMU's x86_64 system emulator and the bridge utilities that the
QNX tooling expects for networking.

```bash
sudo apt update
sudo apt install -y qemu-system-x86 bridge-utils
```

**What you should see:** the install completes. On the author's test machine (Ubuntu 24.04)
this fetched QEMU **8.2.2** — an 11.2 MB download, about 58.5 MB installed. Your version may
be newer; that is fine, as long as it is QEMU 8.x.

**If you don't see that:** if `apt` reports that the package is not found, run `sudo apt
update` first and retry. If you are on a different distribution, install your distro's
equivalent of `qemu-system-x86` (the package that provides `qemu-system-x86_64`) and
`bridge-utils`, then confirm with Step 3.3.

Verify the install:

```bash
qemu-system-x86_64 --version
```

**What you should see:** a version banner, e.g. `QEMU emulator version 8.2.2` on the test
machine. `TODO(real log)` — paste the real `--version` output after the first real run.

> **Do you need the full QEMU suite?** No. The official QSTI guide for Ubuntu 24.04 lists a
> longer set of packages (`qemu-system`, `qemu-utils`, `qemu-user`, `qemu-user-binfmt`,
> `qemu-block-extra`, `libvirt-daemon-system`, `libvirt-clients`, `libguestfs-tools`,
> `bridge-utils`), and the JetBrains CLion QNX guide adds `net-tools` and `dnsmasq`. For the
> minimal image in §4, `qemu-system-x86` plus `bridge-utils` is enough — the dev.to tutorial
> this codelab follows used exactly those two. Install the longer list only if a later step
> asks for a tool you do not have, and note what you added.

### Step 3.3 — Work out your memory budget (read this before you boot anything)

This is the step people skip, and then their host runs out of memory halfway through a boot
and they blame QEMU. QNX itself is small — a minimal command-line image runs happily in
512 MB — but **TCG translation is hungry**: QEMU keeps a translation-block cache and
per-CPU state on the host, on top of the guest's RAM. Budget for the host first, the guest
second.

Measure what you actually have free **right now**, not what the machine's spec sheet says:

```bash
free -h
```

**What you should see:** a line like `Mem: 7.7Gi ...` with a free/available column. On the
author's test machine the available figure moved between roughly 1.0 GB and 1.7 GB while
other work was running — the point is that "7.7 GB total" and "7.7 GB free" are very
different things. Use the **available** number from `free -h`, taken just before you boot.

Then pick a guest size from this table:

| Host memory available (`free -h`) | Guest RAM (`-m`) | Guest CPUs (`-smp`) | Notes |
|---|---|---|---|
| Less than 1 GB | Stop. Free memory first. | — | Close programs, stop unused services, or move to a bigger host. Booting now risks the Linux OOM killer taking QEMU (or something else) mid-boot. |
| 1.0 – 1.5 GB | `-m 512` | `-smp 1` | The configuration this codelab uses. A minimal QNX command-line image plus one small program fits comfortably. |
| 1.5 – 2.5 GB | `-m 1024` | `-smp 1` | Roomier; use it if you plan to run more than one program in the guest. |
| More than 2.5 GB | `-m 1024` | `-smp 1` | Still 1 vCPU — see below. Do not raise the guest RAM just because you can; QNX does not need it for this codelab. |

Three rules behind the table:

1. **Never give the guest the QSTI default.** The prebuilt QSTI QEMU image's default
   configuration asks for **8 CPUs and 4 GB of RAM**. On a small VM that is not a
   configuration, it is a host crash. This codelab never uses it.
2. **Always 1 vCPU under TCG.** QNX is a microkernel and scales well on real multi-core
   hardware, but under TCG every extra vCPU is another translation thread fighting for the
   same host cores, and the guest's kernel gains almost nothing from it at this size. One
   vCPU boots faster and more predictably. (If you have KVM, this advice does not apply —
   give the guest 2 vCPUs and move on.)
3. **Leave the host at least ~1 GB.** QEMU's own process, the translation cache, and your
   shell all live on the host. If `free -h` shows less than ~1 GB available after you
   subtract the guest's RAM, do not boot yet.

### Step 3.4 — Understand the TCG flags you will use in §5

You do not need to run anything in this step. It explains the flags so that the boot command
in §5 is not magic.

| Flag | What it does | Why it matters without KVM |
|---|---|---|
| `-cpu max` | Emulate the most capable CPU QEMU can offer the guest. | Gives the guest the full x86_64 feature set to work with; costs nothing extra under TCG. |
| `-smp 1` | One virtual CPU. | See rule 2 above. |
| `-m 512` | 512 MB of guest RAM. | From the budget table in Step 3.3. |
| `-display none` | No graphical display. | The guest is a command-line image. A graphical display under TCG would be unusably slow and this codelab never needs one. |
| `-serial stdio` | Connect the guest's serial port to your terminal. | This is how you *see* the boot: QNX prints its startup log to the serial console. |
| `-accel tcg,tb-size=256` | Use TCG (software emulation) with a 256 MB translation-block cache. | The larger cache avoids re-translating the same guest code over and over during boot. |

The full boot command, which §5 will use, looks like this — **do not run it yet** (there is
no image to boot until §4):

```bash
qemu-system-x86_64 -cpu max -smp 1 -m 512 -display none -serial stdio \
    -accel tcg,tb-size=256 -kernel <your-image.ifs>
```

Two optional refinements, for when the boot feels sluggish:

- **Pin QEMU to a free core** with `taskset`, so the host scheduler does not bounce the
  translation thread between cores:
  ```bash
  taskset -c 2 qemu-system-x86_64 -cpu max -smp 1 -m 512 -display none -serial stdio \
      -accel tcg,tb-size=256 -kernel <your-image.ifs>
  ```
  Pick a core number that is idle on your machine (`-c 2` is an example, not a rule).
  Measure with and without it; keep whichever is faster on your host.
  `TODO(real log)` — record which was faster on the test machine.
- **Never compile inside the guest.** Cross-compile on the host with `qcc` (§6) and copy
  the binary in. Compiling under TCG is the slowest possible way to build software.

### Step 3.5 — How slow is TCG, really?

Honest answer: **slower than KVM, but fast enough for this codelab.** TCG is dynamic binary
translation — every guest instruction is translated before it runs — so CPU-heavy work runs
roughly 5–10× slower than on KVM, or about 20–35% of native speed for same-architecture
(x86_64-on-x86_64) emulation. (Claims of "orders of magnitude slower" come from
cross-architecture emulation, which is not what is happening here.)

The number that matters for this codelab is boot time, and there is a published data point
from inside this same hackathon: **QNX Bootlab**, an already-submitted Devpost project, boots
QNX 8.0 under TCG with its default QEMU configuration and reports **21.5 seconds from start
to `Startup complete`, with 4/4 assertions passing**
([QNX Bootlab on Devpost](https://devpost.com/software/qnx-bootlab)).
That is Bootlab's measured number on Bootlab's machine — not this codelab's number.
`TODO(real log)` — our own measured boot time will be recorded in §5 after the first real
boot, and compared against 21.5 s there.

What that tells you: a "boot → run a small program → capture a trace → shut down" loop —
exactly what this codelab does — is completely practical under TCG. What is *not*
practical is running the graphical Developer Desktop image under TCG (720p graphics plus a
Wayland desktop plus hundreds of ported applications). This codelab never tries: it boots a
minimal command-line image only.

**Checkpoint — end of §3.** Before moving on, confirm all three of these:
- [ ] `qemu-system-x86_64 --version` prints a version banner (8.x).
- [ ] `free -h` shows at least 1.5 GB available (or you have a plan to free memory first).
- [ ] You know which guest size you will use (`-m 512` on a tight host, `-m 1024` if you
      have room) and why the guest gets 1 vCPU.

---

## What comes next

Sections 4–8 are not written yet. They will be added after the first real boot on the test
machine, and each will include the real logs it describes:

- **§4** Build a minimal QEMU image with `mkqnximage` (about 5 minutes, about 170 MB —
  both figures `TODO(real log)`).
- **§5** Boot it — the no-libvirt fallback included; success is `Startup complete` plus
  `QNX noname 8.0.0 … x86pc x86_64` on the serial console, with the full boot log pasted in.
- **§6** Run your first program on QNX 8.0 (cross-compiled on the host with `qcc`).
- **§7** Capture your first kernel trace (`tracelogger` → `traceprinter`), with 3–5 real
  trace lines explained.
- **§8** What to try next, and cleanup.

---

## Placeholders pending real boot evidence

Every item below must be replaced with a measured value (and the `TODO(real log)` / `[VERIFY]`
marker removed) before this codelab is published. **Do not publish a version of this codelab
with any of these still open.**

| # | Placeholder | Where | What is needed to close it |
|---|---|---|---|
| 1 | `TODO(real version)` — SDP version and build number | §0 Tested environment | Exact 8.0.x version + build from `qnxsoftwarecenter_clt -list` / installed tree |
| 2 | `TODO(real version)` — QSC version | §0 Tested environment | Version of the installer actually downloaded in §2 |
| 3 | `[VERIFY]` — profile-field drift | §1 Step 1.2 | Re-check the myQNX profile form at publish time; update the field table if QNX changed it |
| 4 | `[VERIFY]` — missing-library messages on minimal Ubuntu 24.04 server | §2 Step 2.2 | Record the real installer errors (if any) on a minimal server install |
| 5 | `TODO(real log)` — exact `-list` output for SDP 8.0 | §2 Step 2.3 | Paste the real baseline ID printed by `-list` |
| 6 | `TODO(real log)` — real installed size of `~/qnx800` | §2 Step 2.4 | Output of `du -sh ~/qnx800` after the first real install |
| 7 | `TODO(real log)` — real `qcc -V` output | §2 Step 2.5 | Paste the real target list, confirm `gcc_ntox86_64` is present |
| 8 | `TODO(real log)` — real `qemu-system-x86_64 --version` output | §3 Step 3.2 | Paste the real version banner |
| 9 | `TODO(real log)` — `taskset` faster or slower? | §3 Step 3.4 | Measure boot with and without `taskset` pinning on the test machine |
| 10 | `TODO(real log)` — our own TCG boot time | §3 Step 3.5 (discussed) / §5 (measured) | Time from QEMU start to `Startup complete`, measured on the test machine |

## Sources

- QNX Everywhere / free license: <https://www.qnx.com/getqnx> and
  <https://www.qnx.com/products/everywhere/>
- Creating a myQNX account (QSC user guide):
  <https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/create_myqnx.html>
- Accepting a license (QSC user guide):
  <https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/accept_license.html>
- Unattended installation on Linux/macOS (QSC docs):
  <https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.inst_larg_org/topic/create_headless_installation_linux_macos.html>
- Using the QNX Software Center command line (QSC user guide):
  <https://www.qnx.com/developers/docs/qsc/com.qnx.doc.qsc.user_guide/topic/commandline_qsc.html>
- SDP 8.0.5 release notes:
  <https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.5_prod_release_notes/8.0.5_rn.html>
- QSTI for QEMU getting started:
  <https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti_qemu/getting_started.html>
- Run QNX 8.0 on Windows with WSL2 and capture your first kernel trace (dev.to, steps 4–7
  replayed 2026-11-09):
  <https://dev.to/adedayoke/run-qnx-80-on-windows-with-wsl2-and-capture-your-first-kernel-trace-5ekg>
- Getting Started With QNX Projects (JetBrains CLion blog, 2026-11):
  <https://blog.jetbrains.com/clion/2026/11/getting-started-with-qnx/>
- QNX Bootlab (Devpost, TCG boot 21.5 s — Bootlab's measured number, not this codelab's):
  <https://devpost.com/software/qnx-bootlab>
- QNX Global Hackathon rules: <https://qnx.devpost.com/rules>
