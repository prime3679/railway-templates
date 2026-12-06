#!/usr/bin/env python3
"""The Hister template's final image must be ghcr.io/asciimoo/hister:v0.20.0-root.

Railway mounts volumes as root. The non-root tag runs as uid 65532 and
cannot write /hister/data. The default check reads both tags from GHCR
and requires the root tag's User to be root and its revision to match
the non-root tag.
"""

import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCKERFILE = ROOT / "hister" / "Dockerfile"
README = ROOT / "hister" / "README.md"
PIN = "ghcr.io/asciimoo/hister:v0.20.0-root"
NON_ROOT = "ghcr.io/asciimoo/hister:v0.20.0"
REPO = "asciimoo/hister"

OLD_DOCKERFILE = """\
FROM ghcr.io/asciimoo/hister:v0.20.0
ENV HISTER__SERVER__ADDRESS=0.0.0.0:4433
EXPOSE 4433
"""
GOOD_README = f"Dockerfile pins `{PIN}`"


def final_image(dockerfile: str) -> str | None:
    image = None
    saw_from = False
    for raw in dockerfile.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        tokens = line.split()
        if tokens[0].lower() != "from":
            continue
        saw_from = True
        index = 1
        chosen = ""
        while index < len(tokens):
            token = tokens[index]
            if token.startswith("--"):
                index += 1 if "=" in token else 2
                continue
            chosen = token
            break
        image = chosen
    return image if saw_from else None


def problems(dockerfile: str, readme: str) -> list[str]:
    found: list[str] = []
    image = final_image(dockerfile)
    if image != PIN:
        shown = image if image else "(none)"
        found.append(
            "hister/Dockerfile final stage is "
            f"`{shown}`, not `{PIN}`. "
            "Docker uses the last FROM, in any letter case and with any indent. "
            f"{NON_ROOT} runs as uid 65532 and cannot write a root-owned Railway volume."
        )
    if f"`{PIN}`" not in readme:
        found.append(
            f"hister/README.md must name `{PIN}` so the folder docs match the Dockerfile."
        )
    return found


def ghcr_identity(tag: str) -> dict[str, str]:
    token_url = f"https://ghcr.io/token?service=ghcr.io&scope=repository:{REPO}:pull"
    with urllib.request.urlopen(token_url, timeout=30) as response:
        token = json.load(response)["token"]

    def fetch(url: str, accept: str) -> dict:
        request = urllib.request.Request(
            url,
            headers={"Authorization": f"Bearer {token}", "Accept": accept},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    index_accept = ", ".join(
        [
            "application/vnd.oci.image.index.v1+json",
            "application/vnd.docker.distribution.manifest.list.v2+json",
            "application/vnd.docker.distribution.manifest.v2+json",
            "application/vnd.oci.image.manifest.v1+json",
        ]
    )
    manifest = fetch(f"https://ghcr.io/v2/{REPO}/manifests/{tag}", index_accept)
    if "manifests" in manifest:
        picks = [
            item
            for item in manifest["manifests"]
            if item.get("platform", {}).get("os") == "linux"
            and item.get("platform", {}).get("architecture") == "amd64"
        ]
        manifest = fetch(
            f"https://ghcr.io/v2/{REPO}/manifests/{picks[0]['digest']}",
            "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json",
        )
    blob = fetch(
        f"https://ghcr.io/v2/{REPO}/blobs/{manifest['config']['digest']}",
        "application/octet-stream",
    )
    config = blob.get("config") or {}
    labels = config.get("Labels") or {}
    return {
        "user": config.get("User") or "",
        "revision": labels.get("org.opencontainers.image.revision") or "",
    }


def registry_problems() -> tuple[list[str], dict[str, str], dict[str, str]]:
    try:
        root = ghcr_identity("v0.20.0-root")
        plain = ghcr_identity("v0.20.0")
    except Exception as exc:
        return [f"could not read ghcr.io/{REPO} image config: {exc}"], {}, {}
    found: list[str] = []
    if root["user"] != "root":
        found.append(f"{PIN} User is {root['user'] or '(empty)'}, not root.")
    if plain["user"] != "65532:65532":
        found.append(f"{NON_ROOT} User is {plain['user'] or '(empty)'}, not 65532:65532.")
    if not root["revision"] or root["revision"] != plain["revision"]:
        found.append(
            "v0.20.0-root and v0.20.0 do not share a revision: "
            f"{root['revision'] or '(none)'} and {plain['revision'] or '(none)'}."
        )
    return found, root, plain


def prove() -> None:
    old = problems(OLD_DOCKERFILE, GOOD_README)
    docker_errors = [item for item in old if item.startswith("hister/Dockerfile")]
    readme_errors = [item for item in old if "README" in item]
    if not docker_errors or readme_errors:
        raise SystemExit(
            "prove failed: old FROM with the fixed README did not produce only a Dockerfile error: "
            + " | ".join(old)
        )

    lowercase = f"FROM {PIN}\nfrom {NON_ROOT}\n"
    lower = problems(lowercase, GOOD_README)
    if not any(item.startswith("hister/Dockerfile") for item in lower):
        raise SystemExit("prove failed: a lowercase final from of v0.20.0 was accepted")

    valid = {
        "lowercase good from": f"from {PIN}\nEXPOSE 4433\n",
        "indented good from": f"  FROM {PIN}\n",
        "platform flag": f"FROM --platform=linux/amd64 {PIN}\n",
        "earlier stage ignored": f"FROM alpine:3\nFROM {PIN}\n",
        "commented bad from": f"# FROM {NON_ROOT}\nFROM {PIN}\n",
    }
    for label, dockerfile in valid.items():
        found = problems(dockerfile, GOOD_README)
        if found:
            raise SystemExit(f"prove failed: valid {label} was rejected: {found}")

    readme_only = problems(f"FROM {PIN}\n", "no pin here")
    if not any("README" in item for item in readme_only):
        raise SystemExit("prove failed: a README missing the pin was accepted")
    if any(item.startswith("hister/Dockerfile") for item in readme_only):
        raise SystemExit("prove failed: a good Dockerfile was blamed for a README miss")

    print("prove: old FROM rejected with the README held fixed; lowercase final from rejected; valid FROM forms accepted")
    for line in docker_errors:
        print(line)


def main() -> None:
    if "--prove" in sys.argv:
        prove()
        return
    found = problems(DOCKERFILE.read_text(), README.read_text())
    registry, root, plain = registry_problems()
    found.extend(registry)
    if found:
        print("\n".join(found), file=sys.stderr)
        raise SystemExit(1)
    print(
        f"ok {PIN} User={root['user']} revision={root['revision']} "
        f"matches {NON_ROOT} User={plain['user']}"
    )


if __name__ == "__main__":
    main()
