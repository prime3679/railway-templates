#!/usr/bin/env python3
"""ghcr.io/asciimoo/hister:v0.20.0 and :v0.20.0-root share revision
0b3b8cd7566705455f1ef643a41510105e17b9fa. The registry config for
v0.20.0 sets User to 65532:65532. v0.20.0-root sets User to root.
Railway mounts volumes as root, so the non-root tag cannot write
/hister/data.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "hister" / "Dockerfile"
README = ROOT / "hister" / "README.md"
PIN = "ghcr.io/asciimoo/hister:v0.20.0-root"

OLD_DOCKERFILE = """\
FROM ghcr.io/asciimoo/hister:v0.20.0
ENV HISTER__SERVER__ADDRESS=0.0.0.0:4433
EXPOSE 4433
"""


def problems(dockerfile: str, readme: str) -> list[str]:
    froms = [line.strip() for line in dockerfile.splitlines() if line.startswith("FROM ")]
    found: list[str] = []
    if froms != [f"FROM {PIN}"]:
        found.append(
            "hister/Dockerfile must pin "
            f"`FROM {PIN}`. "
            "v0.20.0 runs as uid 65532 and cannot write a root-owned Railway volume. "
            "v0.20.0-root is that same build with User root."
        )
    if f"`{PIN}`" not in readme:
        found.append(
            f"hister/README.md must name `{PIN}` so the folder docs match the Dockerfile."
        )
    return found


def prove() -> None:
    old = problems(OLD_DOCKERFILE, "Dockerfile pins `ghcr.io/asciimoo/hister:v0.20.0`")
    if not old:
        raise SystemExit("prove failed: the v0.20.0 pin was accepted")
    good_file = f"FROM {PIN}\nENV HISTER__SERVER__ADDRESS=0.0.0.0:4433\nEXPOSE 4433\n"
    good = problems(good_file, f"Dockerfile pins `{PIN}`")
    if good:
        raise SystemExit("prove failed: the root pin was rejected: " + " ".join(good))
    print("prove: v0.20.0 pin rejected, v0.20.0-root pin accepted")
    for line in old:
        print(line)


def main() -> None:
    if "--prove" in sys.argv:
        prove()
        return
    found = problems(DOCKERFILE.read_text(), README.read_text())
    if found:
        print("\n".join(found), file=sys.stderr)
        raise SystemExit(1)
    print(f"ok {PIN}")


if __name__ == "__main__":
    main()
