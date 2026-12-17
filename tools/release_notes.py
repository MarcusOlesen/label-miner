"""Prints the text of a version's page under Releases: what to download, in
Danish for the people who use it, and the version's section of CHANGELOG.md.

    python tools/release_notes.py 3.2
"""

import re
import sys
from pathlib import Path

CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"

DOWNLOADS = """\
## Hent Label Miner

- **Windows:** hent `Label-Miner-Setup.exe` herunder, og dobbeltklik på den. Siger Windows
  »Windows beskyttede din pc«, så klik på **Flere oplysninger** og derefter på **Kør alligevel**.
- **Mac** (med Apple-chip: M1 eller nyere): hent `Label-Miner-Mac.dmg`, åbn den, og træk Label Miner
  over i Programmer. Første gang skal du åbne **Systemindstillinger → Anonymitet & sikkerhed**
  og klikke på **Åbn alligevel**.

Har du allerede Label Miner, bliver den opdateret, og dine indstillinger bliver husket.
Vejledningen er `Label-Miner-Vejledning.pdf`.

## What's new
"""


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
    print(DOWNLOADS)
    print(section(CHANGELOG.read_text(encoding="utf-8"), sys.argv[1]))
