"""The text on the downloads page. A release stops without it, so this fails first."""

import importlib.util
from pathlib import Path

import pytest

from label_miner import __version__

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("release_notes", ROOT / "tools" / "release_notes.py")
release_notes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_notes)


def test_only_the_versions_own_section():
    changelog = "# Changelog\n\n## 2.10 - 2026-02-01\n- New\n  - Detail\n\n## 2.1 - 2026-01-01\n- Old\n"
    assert release_notes.section(changelog, "2.10") == "- New\n  - Detail"
    assert release_notes.section(changelog, "2.1") == "- Old"
    with pytest.raises(SystemExit):
        release_notes.section(changelog, "2")


def test_wrapped_lines_are_joined():
    text = "## Heading\n- One item\n  wrapped\n  - A detail\n    wrapped\n\nA paragraph\nwrapped.\n"
    assert release_notes.unwrap(text) == (
        "## Heading\n- One item wrapped\n  - A detail wrapped\n\nA paragraph wrapped."
    )


def test_this_version_is_in_the_changelog():
    assert release_notes.section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), __version__)
