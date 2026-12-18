"""Prints the text of a version's page under Releases: what to download,
and the version's section of CHANGELOG.md.
GitHub shows every line break on that page, so wrapped lines are joined.

    python tools/release_notes.py 3.2
"""

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"

DOWNLOADS = """\
## Download

- **Windows:** download `Label-Miner-Setup.exe` below and double-click it. If Windows says "Windows
  protected your PC", click **More info** and then **Run anyway**.
- **Mac** (with an Apple chip: M1 or newer): download `Label-Miner-Mac.dmg`, open it, and drag Label
  Miner to Applications. The first time, open **System Settings → Privacy & Security** and click
  **Open Anyway**.

If you already have Label Miner, it is updated and your settings are kept. The manual,
`Label-Miner-Vejledning.pdf`, is in Danish and has the same steps.

## What's new
"""


def unwrap(text: str) -> str:
    """Join each wrapped line to the one before it: a new paragraph, list item,
    heading, table row or code block starts its own line."""
    lines, in_code = [], False
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
        starts_own = not stripped or in_code or stripped.startswith(("```", "#", "|", "- ", "* ", "> "))
        previous = lines[-1].strip() if lines else ""
        if not starts_own and previous and not previous.startswith(("```", "#", "|")):
            lines[-1] = f"{lines[-1].rstrip()} {stripped}"
        else:
            lines.append(line)
    return "\n".join(lines)


def section(changelog: str, version: str) -> str:
    """What the changelog says about a version, without its heading."""
    match = re.search(
        rf"^## {re.escape(version)} - [^\n]*\n(.*?)(?=^## |\Z)", changelog, re.MULTILINE | re.DOTALL
    )
    if not match or not match.group(1).strip():
        raise SystemExit(f"CHANGELOG.md has no section for {version}")
    return match.group(1).strip()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(unwrap(DOWNLOADS))
    print(unwrap(section(CHANGELOG.read_text(encoding="utf-8"), sys.argv[1])))
