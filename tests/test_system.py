"""The parts that differ between Windows and the Mac; each runs on its own system in CI."""

import os
import subprocess
import sys

import pytest

from label_miner import system


def test_a_running_process_is_told_from_a_finished_one():
    assert system.process_is_running(os.getpid())
    finished = subprocess.Popen([sys.executable, "-c", ""])
    finished.wait()
    assert not system.process_is_running(finished.pid)


def test_settings_have_a_folder_of_their_own(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert system.data_dir() == tmp_path / "Label Miner"
    monkeypatch.delenv("APPDATA")
    if not system.IS_WINDOWS:
        assert system.data_dir().is_relative_to(system.Path.home())


def test_a_file_that_cannot_be_opened_is_an_os_error(tmp_path):
    with pytest.raises(OSError):
        system.open_file(tmp_path / "findes-ikke.xlsx")


def test_the_computer_says_whether_it_is_dark():
    assert system.is_dark() in (True, False)
