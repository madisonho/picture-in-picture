#!/usr/bin/env python3
"""Build pip-photo-recap.skill (a zip of the skill folder) from pip-photo-recap/.

    python3 tools/package_skill.py          # rebuild the package
    python3 tools/package_skill.py --check  # fail if the package is out of date
"""
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "pip-photo-recap"
PACKAGE = ROOT / "pip-photo-recap.skill"


def skill_files() -> dict:
    return {str(f.relative_to(ROOT)): f.read_bytes() for f in sorted(SKILL.rglob("*"))
            if f.is_file() and f.name != ".DS_Store" and "__pycache__" not in f.parts}


def main() -> None:
    files = skill_files()
    if "--check" in sys.argv:
        if not PACKAGE.exists():
            sys.exit(f"{PACKAGE.name} is missing; run python3 tools/package_skill.py")
        with zipfile.ZipFile(PACKAGE) as z:
            packed = {n: z.read(n) for n in z.namelist()}
        if packed != files:
            sys.exit(f"{PACKAGE.name} is out of date with pip-photo-recap/; run python3 tools/package_skill.py")
        print(f"{PACKAGE.name} is up to date ({len(files)} files)")
        return
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    PACKAGE.write_bytes(buf.getvalue())
    print(f"wrote {PACKAGE.name} ({len(files)} files)")


if __name__ == "__main__":
    main()
