#!/usr/bin/env python3
"""speedtest-tracker v1.15.0 sets cipher AES-256-CBC.

Laravel accepts that cipher only when the decoded APP_KEY is 32 bytes.
Railway secret(n) returns n characters. The template form of
openssl rand -base64 32 is secret(43, standard alphabet) plus one '='.
"""

import base64
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "speedtest-tracker" / "README.md"
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/"
CORRECT = 'base64:${{secret(43, "' + ALPHABET + '")}}='
RECIPE = re.compile(r"base64:\$\{\{secret\(([^)]*)\)\}\}=*")
TABLE_ROW = re.compile(r"^\|\s*APP_KEY\s*\|", re.MULTILINE)


def sample_length(recipe: str) -> str:
    match = RECIPE.fullmatch(recipe)
    if match is None:
        return "not a base64 secret() recipe"
    args, pad = match.group(1), recipe.split("}}", 1)[1]
    parts = [part.strip() for part in args.split(",", 1)]
    try:
        length = int(parts[0])
    except ValueError:
        return "a non-integer secret() length"
    alphabet = parts[1].strip().strip('"').strip("'") if len(parts) == 2 else None
    if alphabet != ALPHABET:
        return "a non-standard alphabet, so the decoded length is not fixed at 32 bytes"
    try:
        size = len(base64.b64decode("A" * length + pad))
    except Exception as exc:
        return f"not decodable ({exc})"
    return f"{size} bytes"


def section_problems(name: str, blob: str) -> list[str]:
    found = [match.group(0) for match in RECIPE.finditer(blob)]
    if not found:
        return [
            f"{name} must contain the exact recipe `{CORRECT}`. "
            "A valid copy in another section does not count."
        ]
    bad = [
        f"{name} recipe `{recipe}` is {sample_length(recipe)}, not the 32-byte "
        f"recipe `{CORRECT}`."
        for recipe in found
        if recipe != CORRECT
    ]
    if bad:
        return bad
    if found.count(CORRECT) < 1:
        return [f"{name} is missing the exact recipe `{CORRECT}`."]
    return []


def app_key_cell(text: str) -> str:
    for line in text.splitlines():
        if TABLE_ROW.match(line):
            cells = [cell.strip() for cell in line.split("|")]
            if len(cells) >= 3:
                return cells[2]
    return ""


def failure_section(text: str) -> str:
    marker = "## If the deploy fails"
    if marker not in text:
        return ""
    rest = text.split(marker, 1)[1]
    next_heading = rest.find("\n## ")
    return rest if next_heading < 0 else rest[:next_heading]


def problems(text: str) -> list[str]:
    return section_problems("variables table APP_KEY", app_key_cell(text)) + section_problems(
        "deploy-failure section", failure_section(text)
    )


def document(table_value: str, failure_recipe: str) -> str:
    return (
        "## Variables\n"
        "| Var | Value |\n"
        "|---|---|\n"
        f"| APP_KEY | {table_value} |\n"
        "\n## If the deploy fails\n"
        f"Set APP_KEY to `{failure_recipe}` when creating the template.\n"
        "\n## Expected monthly cost on Railway\n"
        "later\n"
    )


def prove() -> None:
    overpad = 'base64:${{secret(44, "' + ALPHABET + '")}}===='
    decoded = len(base64.b64decode("A" * 44 + "===="))
    if decoded != 33:
        raise SystemExit(f"prove failed: 44 chars plus four '=' decoded to {decoded}, not 33")
    if len(base64.b64decode("A" * 43 + "=")) != 32:
        raise SystemExit("prove failed: the documented recipe sample is not 32 bytes")

    old = problems(
        document("`base64:${{secret(32)}}`", "base64:${{secret(32)}}")
    )
    if len(old) < 2:
        raise SystemExit(f"prove failed: secret(32) in both sections produced {old}")

    padded = problems(document(f"`{overpad}`", CORRECT))
    if not padded or not any("variables table" in item for item in padded):
        raise SystemExit(f"prove failed: secret(44) plus ==== was accepted: {padded}")

    broken = problems(document("broken", CORRECT))
    if not broken or not any("variables table" in item for item in broken):
        raise SystemExit(f"prove failed: a broken variables table was accepted: {broken}")
    if any("deploy-failure" in item for item in broken):
        raise SystemExit("prove failed: the valid failure section was blamed for a broken table")

    valid = problems(
        document(
            f"`{CORRECT}` (Laravel AES-256-CBC key)",
            CORRECT,
        )
    )
    if valid:
        raise SystemExit("prove failed: the documented recipe was rejected: " + " ".join(valid))

    lowercase_note = problems(
        document(f"`{CORRECT}`", CORRECT)
    )
    if lowercase_note:
        raise SystemExit("prove failed: a second exact copy was rejected")

    print("prove: secret(32) rejected; secret(44) plus ==== rejected (33 bytes); broken table rejected; exact recipe accepted")
    for line in padded:
        print(line)
    for line in broken:
        print(line)


def main() -> None:
    if "--prove" in sys.argv:
        prove()
        return
    found = problems(README.read_text())
    if found:
        print("\n".join(found), file=sys.stderr)
        raise SystemExit(1)
    print("ok APP_KEY recipe is the 32-byte template form in both sections")


if __name__ == "__main__":
    main()
