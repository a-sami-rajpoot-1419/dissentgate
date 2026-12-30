"""Lays out a finished Vercel build of the service as Vercel runs it, to test it without an account.

python service/unpack.py <staged folder> <new folder>
"""

import json
import shutil
import sys
from pathlib import Path


def main(staged: Path, target: Path) -> None:
    function = staged / ".vercel/output/functions/fastapi.func"
    files = json.loads((function / ".vc-config.json").read_text())["filePathMap"]
    for name, source in files.items():
        place = target / name
        place.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged / source, place)
    megabytes = sum(p.stat().st_size for p in target.rglob("*") if p.is_file()) / 1e6
    # Vercel allows 500 MB. Far less keeps the start quick and proves no research tools slipped in.
    if megabytes > 150:
        raise SystemExit(f"The service is {megabytes:.0f} MB, more than the 150 MB we allow.")
    print(f"ok  {megabytes:.0f} MB")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
