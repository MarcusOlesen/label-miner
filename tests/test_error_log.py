"""The log file of what went wrong (label_miner.error_log)."""

import threading

import pytest

from label_miner import error_log
from label_miner.error_log import log_error, log_path, log_uncaught_errors


def failing():
    raise ValueError("Ødelagt")


def test_an_error_says_what_failed_and_where():
    try:
        failing()
    except ValueError as error:
        log_error("Reading IMG_1.HEIC", error)
        log_error("The webshop couldn't be asked", error, trace=False)
    first, _, last = log_path().read_text(encoding="utf-8").strip().partition("\n")
    assert "Reading IMG_1.HEIC: ValueError('Ødelagt')" in first
    assert "in failing" in last
    assert last.splitlines()[-1].endswith("The webshop couldn't be asked: ValueError('Ødelagt')")


def test_the_file_never_grows_without_end(monkeypatch):
    monkeypatch.setattr(error_log, "MAX_BYTES", 200)
    for _ in range(20):
        log_error("x" * 50)
    files = sorted(path.name for path in log_path().parent.iterdir())
    assert files == ["label-miner.log", "label-miner.old.log"]
    assert all(path.stat().st_size < 400 for path in log_path().parent.iterdir())


def test_a_log_that_cannot_be_written_is_no_error():
    log_path().mkdir(parents=True)  # a folder is in its place
    log_error("Something")


@pytest.mark.filterwarnings("ignore::pytest.PytestUnhandledThreadExceptionWarning")
def test_an_error_nothing_expected_is_logged(monkeypatch):
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)  # put back afterwards
    monkeypatch.setattr("sys.excepthook", None)
    log_uncaught_errors()
    thread = threading.Thread(target=failing, name="reading")
    thread.start()
    thread.join()
    assert "Uncaught error on reading: ValueError('Ødelagt')" in log_path().read_text(encoding="utf-8")
