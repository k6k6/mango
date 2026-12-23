#!/usr/bin/env python3
"""Exercise upstream focus, overview and monitor changes with real windows.

Usage: python3 tests/upstream_merge.py /path/to/meson-build
Uses the isolated headless fixture from scroller_deck.py; never touches the
running desktop. Requires foot, cc, X11 development files and Xwayland.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

from scroller_deck import Session


def setup_x11(s):
    flags = subprocess.check_output(
        ["pkg-config", "--cflags", "--libs", "x11"], text=True).split()
    helper = s.root / "xwayland-focus"
    subprocess.run(["cc", "-Wall", "-Wextra", str(Path(__file__).with_name(
        "xwayland_focus.c")), "-o", str(helper), *flags], check=True)
    return helper


def open_x11(s, helper, name, mode, kind="normal", parent=None):
    log = s.root / f"x11-{name}.log"
    command = f"{helper} {name} {mode} {kind}"
    if parent is not None:
        command += f" {parent}"
    s.dispatch(f"spawn_shell,{command} > {log} 2>&1")
    s.wait(lambda: name in s.by_name(), f"X11 {name}")
    s.wait(lambda: log.exists() and "WINDOW " in log.read_text(), f"X11 id {name}")
    window = int(log.read_text().splitlines()[0].split()[1])
    return log, window


def focused(s, name):
    s.wait(lambda: s.get("focusing-client").get("title") == name,
           f"focus {name}")


def close_x11(s, name):
    s.dispatch("killclient", s.by_name()[name]["id"])
    s.wait(lambda: name not in s.by_name(), f"close {name}")


def exercise_focus_models(s):
    helper = setup_x11(s)
    s.dispatch("setoption,default_scroller_master_count,1")
    for name in "ABC":
        s.open(name)
    for mode in ("passive", "local", "global"):
        s.focus("B")
        name = "X-" + mode
        log, _ = open_x11(s, helper, name, mode)
        focused(s, name)
        assert s.by_name()[name]["is_tab_focus"], (mode, s.clients())
        s.focus("B")
        s.dispatch("focusdeck,next")
        focused(s, name)
        assert s.by_name()[name]["is_tab_focus"], (mode, s.clients())
        if mode == "global":
            assert "TAKE_FOCUS accept" in log.read_text(), log.read_text()
        close_x11(s, name)
        focused(s, "B")
        print(f"PASS X11 {mode}: open/deck/close focus", flush=True)

    s.focus("B")
    log, _ = open_x11(s, helper, "X-ignore", "ignore")
    s.dispatch("focusid", s.by_name()["X-ignore"]["id"])
    s.wait(lambda: "TAKE_FOCUS ignore" in log.read_text(), "ignored focus offer")
    assert s.get("focusing-client")["title"] == "B"
    s.focus("C")  # Cancel the outstanding offer with another real window.
    close_x11(s, "X-ignore")
    focused(s, "C")
    print("PASS X11 ignored offer/cancellation/unmap", flush=True)

    log, _ = open_x11(s, helper, "X-none", "none")
    assert s.get("focusing-client")["title"] == "C"
    s.dispatch("focusid", s.by_name()["X-none"]["id"])
    assert s.get("focusing-client")["title"] == "C"
    close_x11(s, "X-none")
    print("PASS X11 NONE never acquires focus", flush=True)

    s.dispatch("setlayout,tile")
    _, parent = open_x11(s, helper, "X-parent", "passive")
    focused(s, "X-parent")
    open_x11(s, helper, "X-child", "passive", parent=parent)
    focused(s, "X-child")
    if s.pointer_helper:
        s.dispatch("setoption,sloppy_focus,1")
        box = s.by_name()["X-parent"]
        s.pointer(box["x"] + 10, box["y"] + 10)
        time.sleep(0.08)
        assert s.get("focusing-client")["title"] == "X-child"
        s.dispatch("focusid", box["id"])
        focused(s, "X-parent")
        s.dispatch("setoption,sloppy_focus,0")
        print("PASS transient child retains sloppy focus; explicit parent focus works", flush=True)
    close_x11(s, "X-child")
    close_x11(s, "X-parent")


def exercise_blocked_deck(s):
    helper = setup_x11(s)
    s.dispatch("setoption,default_scroller_master_count,1")
    for name in "ABC":
        s.open(name)
    s.focus("B")
    open_x11(s, helper, "X-none", "none")
    # A B X-none C: the upstream NONE model must not trap local deck traversal.
    assert [c["title"] for c in s.clients()] == ["A", "B", "X-none", "C"]
    s.expect_focus("focusdeck,next", "C")
    s.expect_focus("focusdeck,prev", "B")
    s.dispatch("setoption,deck_tab_mode,0")
    s.expect_focus("focusdeck,next", "C")
    s.expect_focus("focusdeck,prev", "B")
    s.dispatch("setoption,deck_tab_mode,1")
    s.focus("A")
    s.expect_active("focusdeck,next", "A", "X-none")
    s.focus("C")
    s.dispatch("killclient")
    s.wait(lambda: "C" not in s.by_name(), "close C")
    focused(s, "B")
    print("PASS deck traversal and close skip X11 NONE", flush=True)


def exercise_overview_monitors(s):
    for name in "ABCD":
        s.open(name)
    for animations, duration in ((0, 300), (1, 0), (1, 120)):
        s.dispatch(f"setoption,animations,{animations}")
        s.dispatch(f"setoption,animation_duration_overview,{duration}")
        s.dispatch("setoption,animation_duration_move,0")
        s.dispatch("setoption,animation_duration_tag,0")
        s.dispatch("setoption,animation_curve_overview,linear")
        s.focus("C")
        time.sleep(0.18)
        before = {c["title"]: [c[k] for k in ("x", "y", "width", "height")]
                  for c in s.clients()}
        for _ in range(8):
            s.dispatch("enteroverview")
            s.dispatch("leaveoverview")
        time.sleep(0.2)
        after = {c["title"]: [c[k] for k in ("x", "y", "width", "height")]
                 for c in s.clients()}
        assert before == after, (animations, duration, before, after)
        focused(s, "C")
        (s.root / f"overview-{animations}-{duration}.json").write_text(
            json.dumps({"before": before, "after": after}, indent=2))
        print(f"PASS overview burst/restore animations={animations} duration={duration}", flush=True)

    s.dispatch("create_virtual_output,MERGE-SECOND")
    s.wait(lambda: len(s.get("all-monitors")["monitors"]) == 2, "second output")
    s.focus("C")
    for command in ("sleep_monitor", "wakeup_monitor", "sleep_toggle_monitor",
                    "sleep_toggle_monitor") * 4:
        s.dispatch(command + ",MERGE-SECOND")
    assert all(c["monitor"] == s.monitor for c in s.clients()), s.clients()
    s.dispatch("destroy_all_virtual_output")
    # This command also destroys the fixture's original headless output.
    s.wait(lambda: not s.get("all-monitors")["monitors"], "destroy headless outputs")
    s.dispatch("create_virtual_output,MERGE-RESTORED")
    s.wait(lambda: len(s.get("all-monitors")["monitors"]) == 1, "recreate output")
    s.monitor = "MERGE-RESTORED"
    s.focus("C")
    assert all(c["monitor"] == s.monitor for c in s.clients()), s.clients()
    print("PASS virtual output sleep/wake/toggle/destroy/recreate", flush=True)


def exercise_cursor_warp(s):
    if not s.pointer_helper:
        print("SKIP cursor warp: virtual pointer helper unavailable", flush=True)
        return
    for index, (warp, open_warp) in enumerate(((0, 0), (0, 1), (1, 1))):
        s.dispatch(f"setoption,warp_cursor,{warp}")
        s.dispatch(f"setoption,cursor_open_warp,{open_warp}")
        s.pointer(20, 20)
        before = s.get("cursorpos")
        name = f"WARP-{index}"
        s.open(name)
        actual = s.get("cursorpos")
        box = s.by_name()[name]
        if warp and open_warp:
            expected = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            assert abs(actual["x"] - expected[0]) <= 1, (box, actual, expected)
            assert abs(actual["y"] - expected[1]) <= 1, (box, actual, expected)
        else:
            assert (actual["x"], actual["y"]) == (before["x"], before["y"]), (before, actual)
        print(f"PASS cursor open warp warp_cursor={warp} cursor_open_warp={open_warp}", flush=True)


def main():
    if len(sys.argv) != 2 or not shutil.which("foot"):
        raise SystemExit(__doc__)
    for run in (exercise_focus_models, exercise_blocked_deck, exercise_overview_monitors,
                exercise_cursor_warp):
        session = Session(sys.argv[1])
        try:
            run(session)
        finally:
            session.close()
    print("All upstream merge checks passed.", flush=True)


if __name__ == "__main__":
    main()
