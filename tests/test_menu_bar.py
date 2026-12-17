"""The Mac's menu bar. Most of it is ordinary Tk menus, and is tested on Windows too."""

import sys
import tkinter as tk
from types import SimpleNamespace

import pytest

from label_miner.ui.menu_bar import MenuBar

pytestmark = pytest.mark.gui


@pytest.fixture
def bar():
    try:
        root = tk.Tk()
    except tk.TclError as error:  # no display
        pytest.skip(f"no display: {error}")
    done, offered = [], set()

    def does(name):
        return lambda: done.append(name)

    review = SimpleNamespace(record=None, confirm=does("approve"), skip=does("skip"), close=does("close"))
    app = SimpleNamespace(
        root=root,
        choose_photos=does("choose"),
        can_choose_photos=lambda: "choose" in offered,
        can=lambda action: action in offered,
        open_review=does("review"),
        show_settings=does("settings"),
        review_window_in_front=lambda: review if "in front" in offered else None,
        **{f"{name}_button": SimpleNamespace(invoke=does(name)) for name in ("open", "save", "copy")},
    )
    root.update()
    yield SimpleNamespace(menu=MenuBar(app), root=root, done=done, offered=offered, label=review)
    root.destroy()


def states(bar):
    """{text: can be chosen}, as the menus look when they are opened."""
    found = {}
    for menu in bar.menu.bar.winfo_children():
        if menu.index("end") is None:
            continue
        bar.root.tk.call(menu.cget("postcommand"))
        for index in range(menu.index("end") + 1):
            if menu.type(index) == "command":
                found[menu.entrycget(index, "label")] = menu.entrycget(index, "state") == "normal"
    return found


def test_only_what_can_be_done_now_can_be_chosen(bar):
    assert [text for text, possible in states(bar).items() if possible] == ["Om Label Miner"]
    bar.offered |= {"choose", "save", "in front"}
    possible = {text for text, possible in states(bar).items() if possible}
    assert possible == {"Om Label Miner", "Vælg billeder eller ZIP-fil…", "Gem igen", "Luk vindue"}
    bar.label.record = object()  # a label is shown in the window in front
    assert states(bar)["Godkend"] and states(bar)["Spring over"]


def test_the_commands_do_what_they_say(bar):
    for text in ("Vælg billeder eller ZIP-fil…", "Gem igen", "Godkend"):
        bar.menu._run(bar.menu.commands[text])
    assert bar.done == []  # nothing is possible yet
    bar.offered |= {"choose", "save", "in front"}
    bar.label.record = object()
    for text in ("Vælg billeder eller ZIP-fil…", "Gem igen", "Godkend", "Luk vindue"):
        bar.menu._run(bar.menu.commands[text])
    assert bar.done == ["choose", "save", "approve", "close"]


def test_not_while_a_question_waits_for_its_answer(bar):
    bar.offered.add("choose")
    question = tk.Toplevel(bar.root)
    question.update()
    question.grab_set()
    assert not states(bar)["Vælg billeder eller ZIP-fil…"]
    question.destroy()
    assert states(bar)["Vælg billeder eller ZIP-fil…"]


@pytest.mark.skipif(sys.platform != "darwin", reason="a Mac's own menus")
def test_the_systems_own_items_are_danish(bar):
    from label_miner import mac

    bar.root.focus_force()
    bar.root.update()
    mac.translate_menus()
    menus = mac.menu_titles()
    print(menus)
    texts = [text for menu in menus for text in menu]
    assert "Om Label Miner" in texts and "Indstillinger…" in texts and "Minimer" in texts
    english = ("Quit", "Hide", "Show", "Help", "Preferences", "Bring", "Source", "Widget", "About")
    assert not [text for text in texts if text.startswith(english) or text.endswith("Help")]
    assert mac.is_dark() in (True, False)
