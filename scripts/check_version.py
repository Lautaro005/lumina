#!/usr/bin/env python3
"""Every file that carries Lumina's version says the same thing, and CHANGELOG.md has an entry for it.

    python3 scripts/check_version.py          # exits 1 and lists the mismatches
    python3 scripts/check_version.py --print  # prints the version (used by the tag workflow)

The source of truth is `lumina/__init__.py`; CI runs this on every push and pull request, and the tag workflow runs it
before it creates `v<version>`, so a release is never tagged with half-bumped files.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def found() -> dict[str, str | None]:
    def rx(rel: str, pattern: str) -> str | None:
        m = re.search(pattern, read(rel), re.M)
        return m.group(1) if m else None

    def js(rel: str) -> str | None:
        return json.loads(read(rel)).get("version")

    return {
        "lumina/__init__.py": rx("lumina/__init__.py", r'^__version__\s*=\s*"([^"]+)"'),
        "pyproject.toml": rx("pyproject.toml", r'^version\s*=\s*"([^"]+)"'),
        "web/package.json": js("web/package.json"),
        "apps/desktop/package.json": js("apps/desktop/package.json"),
        "apps/desktop/src-tauri/tauri.conf.json": js("apps/desktop/src-tauri/tauri.conf.json"),
        "apps/desktop/src-tauri/Cargo.toml": rx("apps/desktop/src-tauri/Cargo.toml", r'^version\s*=\s*"([^"]+)"'),
        "CHANGELOG.md (latest entry)": rx("CHANGELOG.md", r"^## \[(\d+\.\d+\.\d+[^\]]*)\]"),
        "README.md (badge)": rx("README.md", r'alt="Version ([^"]+)"'),
        "SECURITY.md (supported)": rx("SECURITY.md", r"\(latest: `([^`]+)`\)"),
        "site/index.html (chip)": rx("site/index.html", r'class="chip">Version ([^<]+)<'),
    }


def main() -> int:
    versions = found()
    want = versions["lumina/__init__.py"]
    if "--print" in sys.argv:
        print(want or "")
        return 0 if want else 1
    bad = {k: v for k, v in versions.items() if v != want}
    if not want or not re.fullmatch(r"\d+\.\d+\.\d+", want):
        print(f"lumina/__init__.py has no valid version: {want!r}")
        return 1
    if bad:
        print(f"Version {want} (lumina/__init__.py) does not match:")
        for k, v in bad.items():
            print(f"  {k}: {v}")
        return 1
    print(f"All files say {want}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
