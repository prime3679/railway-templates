#!/usr/bin/env python3
"""speedtest-tracker v1.15.0 sets cipher AES-256-CBC.

Laravel accepts that cipher only when the decoded APP_KEY is 32 bytes.
Railway secret(n) returns n characters. Base64 of 32 bytes is 44
characters: 43 from the standard alphabet and one '='. That is the
openssl rand -base64 32 form in the Railway template variable docs.
secret(32) is 32 characters and decodes to 24 bytes.
"""

import base64
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "speedtest-tracker" / "README.md"
ALPHABET = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789+/"
CORRECT = (
    'base64:${{secret(43, "'
    + ALPHABET
    + '")}}='
)
RECIPE = re.compile(r"base64:\$\{\{secret\(([^)]*)\)\}\}(=*)")

OLD_SNIPPET = "APP_KEY | `base64:${{secret(32)}}`"


def decoded_len(length: int, pad: int) -> int | None:
    total = length + pad
    if total % 4:
        return None
    return (total // 4) * 3 - pad


def problems(text: str) -> list[str]:
    found = RECIPE.findall(text)
    if not found:
        return [
            "speedtest-tracker/README.md has no APP_KEY "
            f"`{CORRECT}` recipe. "
            "secret(32) decodes to 24 bytes. AES-256-CBC needs 32."
        ]
    bad: list[str] = []
    for args, pad in found:
        pad_n = len(pad)
        parts = [part.strip() for part in args.split(",", 1)]
        try:
            length = int(parts[0])
        except ValueError:
            bad.append(f"secret() length is not an integer: {args}")
            continue
        alphabet = None
        if len(parts) == 2:
            alphabet = parts[1].strip().strip('"').strip("'")
        size = decoded_len(length, pad_n)
        if alphabet != ALPHABET or size != 32:
            shown = f"base64:${{{{secret({args})}}}}{'=' * pad_n}"
            bad.append(
                f"APP_KEY recipe `{shown}` decodes to {size} bytes, not 32. "
                f"Use `{CORRECT}`."
            )
    return bad


def prove() -> None:
    if decoded_len(32, 0) != 24 or decoded_len(43, 1) != 32 or decoded_len(44, 0) != 33:
        raise SystemExit("prove failed: base64 length table is wrong")
    short = base64.b64decode("A" * 32)
    full = base64.b64decode("A" * 43 + "=")
    if len(short) != 24 or len(full) != 32:
        raise SystemExit(
            f"prove failed: decoder lengths were {len(short)} and {len(full)}"
        )
    old = problems(OLD_SNIPPET)
    if not old:
        raise SystemExit("prove failed: base64:${{secret(32)}} was accepted")
    if problems(f"APP_KEY | `{CORRECT}`"):
        raise SystemExit("prove failed: the 32-byte recipe was rejected")
    print("prove: secret(32) rejected (24 bytes), secret(43) plus '=' accepted (32 bytes)")
    for line in old:
        print(line)


def main() -> None:
    if "--prove" in sys.argv:
        prove()
        return
    found = problems(README.read_text())
    if found:
        print("\n".join(found), file=sys.stderr)
        raise SystemExit(1)
    print("ok APP_KEY decodes to 32 bytes")


if __name__ == "__main__":
    main()
