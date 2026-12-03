"""qnx-tcg-bootkit: boot-timing analysis for QNX 8.0 under pure-TCG QEMU.

Standard-library only. No QNX installation is required to import this
package; :mod:`bootkit.launch` needs a QEMU binary and a QNX ``.ifs``
image only when it is actually asked to boot one.
"""

from bootkit.parse import BootLog, Phase, parse_log
from bootkit.report import compare_to_baseline, render_markdown, to_json

__all__ = ["BootLog", "Phase", "parse_log", "compare_to_baseline",
           "render_markdown", "to_json"]

__version__ = "0.1.0-skeleton"
