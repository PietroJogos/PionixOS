# SPDX-License-Identifier: MIT
"""Pionix Desktop - shared library (Pionix OS)."""

import os

DATA_DIR = os.environ.get("PIONIX_DATA_DIR", "/usr/share/pionix")


def release_info():
    """Values from /etc/pionix-release (written at build time)."""
    info = {}
    try:
        with open("/etc/pionix-release", encoding="utf-8") as fh:
            for line in fh:
                if "=" in line:
                    k, v = line.rstrip("\n").split("=", 1)
                    info[k] = v.strip().strip('"')
    except OSError:
        pass
    return info


# version of the installed system (external/pionix.version, via /etc/pionix-release)
_rel = release_info()
VERSION = _rel.get("PIONIX_VERSION", "0.0.3")
STAGE = _rel.get("PIONIX_STAGE", "Alpha")
del _rel
