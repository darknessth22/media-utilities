"""Explain a GPU probe that never answered.

The AI tools check for a GPU by starting torch in the bundled Python (see
detect_device in core/vocal_isolator.py and core/upscaler.py). When that
process crashes instead of printing "cpu" or "cuda", its Windows exit code says
why, and showed up raw in the UI ("exit=3221225478"). This turns it into a
sentence people can act on.
"""
from __future__ import annotations

from core.i18n import tr

# Windows exit codes (as unsigned numbers) of a process that died loading torch.
_CRASHES = {
    0xC0000006: "gpu_probe_disk_error",  # STATUS_IN_PAGE_ERROR: a DLL couldn't be read from the drive
}


def problem_key(returncode: int | None, stdout: str | None) -> str | None:
    """Locale key for why the probe gave no answer, or None if it answered."""
    if (stdout or "").strip() in ("cpu", "cuda"):
        return None
    return _CRASHES.get((returncode or 0) & 0xFFFFFFFF, "gpu_probe_broken")


def problem(returncode: int | None, stdout: str | None) -> str | None:
    """The same, as text in the current language."""
    key = problem_key(returncode, stdout)
    return tr(key) if key else None


# ── Graphics card details (name, memory, generation) ─────────────────────────
# Some tools need more than "is there CUDA": FlashVSR needs a big, recent card.
# nvidia-smi answers in a fraction of a second without loading torch.

def parse_nvidia_smi(text: str) -> tuple[str, int, tuple[int, int] | None] | None:
    """(name, memory_mb, compute_capability) from the first line of
    ``nvidia-smi --query-gpu=name,memory.total[,compute_cap] --format=csv,noheader,nounits``."""
    line = next((ln for ln in (text or "").splitlines() if ln.strip()), "")
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 2:
        return None
    try:
        memory_mb = int(float(parts[1]))
    except ValueError:
        return None
    cap = None
    if len(parts) >= 3:
        try:
            major, _, minor = parts[2].partition(".")
            cap = (int(major), int(minor or 0))
        except ValueError:
            cap = None
    return parts[0], memory_mb, cap


def nvidia_gpu() -> tuple[str, int, tuple[int, int] | None] | None:
    """The first NVIDIA card as (name, memory_mb, compute_capability), or None.

    compute_capability is None on drivers too old to report it.
    """
    import shutil
    import subprocess
    import sys

    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    flags = 0x08000000 if sys.platform == "win32" else 0  # no console window
    for fields in ("name,memory.total,compute_cap", "name,memory.total"):
        try:
            out = subprocess.run(
                [exe, f"--query-gpu={fields}", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=10, creationflags=flags,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if out.returncode == 0:
            return parse_nvidia_smi(out.stdout)
    return None
