# SPDX-License-Identifier: MIT
"""Small helpers: running commands, the privileged admin helper, file I/O."""

import os
import shlex
import subprocess

ADMIN = "/usr/libexec/pionix/pionix-admin"


def run(args, timeout=10, input_text=None):
    """Run a command; return (returncode, stdout, stderr). Never raises."""
    try:
        p = subprocess.run(args, input=input_text, capture_output=True, text=True,
                           timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)


def admin(*args, timeout=30, input_text=None):
    """Run a whitelisted action of the root helper through sudo (see sudoers.d).
    Secrets (passwords) go through input_text (stdin), never through argv."""
    cmd = [ADMIN, *args] if os.geteuid() == 0 else ["sudo", "-n", ADMIN, *args]
    return run(cmd, timeout=timeout, input_text=input_text)


def spawn(cmd, env=None, cwd=None):
    """Start a program detached from the caller (own session), in the home
    folder unless cwd is given (terminals open where they start)."""
    if isinstance(cmd, str):
        cmd = shlex.split(cmd)
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True,
                         env=env, close_fds=True, cwd=cwd or os.path.expanduser("~"))
        return True
    except OSError:
        return False


def read_text(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return default


def read_first(path, default=""):
    return read_text(path, default).strip()


def write_text(path, text, mode=0o644):
    """Atomic write (temp file + rename)."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = f"{path}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def human_bytes(n):
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TiB"
