#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check that every user-visible string of the Pionix apps has an English
translation. Source strings are pt-BR literals passed to _() (or x._());
strings of module-level lists named LIMITATIONS are checked too. Exit code 1
lists the missing strings."""

import ast
import os
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                    "external", "board", "common", "overlay", "usr", "lib", "pionix")


def strings(path):
    tree = ast.parse(open(path, encoding="utf-8").read(), path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args:
            f = node.func
            name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            if name in ("_", "gettext") and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                yield node.args[0].value, node.lineno
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "LIMITATIONS"
                                                for t in node.targets):
            for el in getattr(node.value, "elts", []):
                if isinstance(el, ast.Constant):
                    yield el.value, el.lineno


def main():
    sys.path.insert(0, ROOT)
    from pionix.i18n_en import EN  # noqa: PLC0415
    missing = []
    total = 0
    for d, _dirs, files in os.walk(os.path.join(ROOT, "pionix")):
        for fn in sorted(files):
            if fn.endswith(".py") and fn != "i18n_en.py":
                p = os.path.join(d, fn)
                for s, line in strings(p):
                    total += 1
                    if s not in EN:
                        missing.append(f"{os.path.relpath(p, ROOT)}:{line}: {s!r}")
    for m in missing:
        print(m)
    print(f"check-i18n: {total} strings, {len(missing)} without English translation")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
