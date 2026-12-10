# Copyright 2026 RoboScope Team
# SPDX-License-Identifier: Apache-2.0

"""Exercise real eval-session cleanup without importing a simulator."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
import weakref
from pathlib import Path

import pytest


@pytest.fixture
def session(monkeypatch):
    path = Path(__file__).resolve().parents[3] / "benchmarks/robotwin/roboscope_robotwin_launcher.py"
    monkeypatch.setitem(sys.modules, "yaml", types.ModuleType("yaml"))
    spec = importlib.util.spec_from_file_location("robotwin_cache_test", path)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    monkeypatch.delenv("ROBOTWIN_RENDER_CACHE_EPISODES", raising=False)
    monkeypatch.delenv("ROBOTWIN_RENDER_SERVICE", raising=False)
    events = []
    scenes = []

    class Scene:
        def __init__(self, index):
            self.index = index
            self.cycle = self

        def __del__(self):
            events.append(("freed", self.index))

    def setup():
        index = len(scenes)
        events.append(("setup", index))
        scene = Scene(index)
        scenes.append(weakref.ref(scene))
        return scene

    fake = types.SimpleNamespace(
        render=types.SimpleNamespace(clear_cache=lambda: events.append(("clear", len(scenes))))
    )
    monkeypatch.setitem(sys.modules, "sapien", fake)
    monkeypatch.setattr(launcher, "_roboscope_restore_expert_state", setup)
    monkeypatch.setattr(launcher, "_close_active_models", lambda: None)
    monkeypatch.setattr(
        launcher, "instrument_eval_source", lambda _: "scene = _roboscope_restore_expert_state()"
    )

    def run(counts, *, source=None, limit=None):
        if source is not None:
            monkeypatch.setattr(launcher, "instrument_eval_source", lambda _: source)
        if limit is not None:
            monkeypatch.setenv("ROBOTWIN_RENDER_CACHE_EPISODES", str(limit))
        specs = [
            {"env": {} if count is None else {"ROBOTWIN_TEST_NUM": str(count)}}
            for count in counts
        ]
        monkeypatch.setattr(sys, "stdin", io.StringIO("\n".join(map(json.dumps, specs))))
        launcher.run_eval_session(Path("eval.py"))

    return launcher, run, events, scenes


def test_single_episode_items_reuse_cache_but_free_every_scene(session, capsys):
    _, run, events, scenes = session
    run([1] * 7)
    assert [value for event, value in events if event == "clear"] == [5, 7]
    assert [value for event, value in events if event == "freed"] == list(range(7))
    assert all(scene() is None for scene in scenes)
    assert events.index(("freed", 4)) < events.index(("clear", 5))
    assert capsys.readouterr().out.count('"ok": true') == 7


def test_episode_budget_clears_before_a_group_would_cross_the_limit(session):
    _, run, events, scenes = session
    run([2, 2, 2, 1, 4])
    assert events == [
        ("setup", 0), ("freed", 0), ("setup", 1), ("freed", 1), ("clear", 2),
        ("setup", 2), ("freed", 2), ("setup", 3), ("freed", 3), ("clear", 4),
        ("setup", 4), ("freed", 4), ("clear", 5),
    ]
    assert all(scene() is None for scene in scenes)


def test_large_or_unspecified_item_clears_at_both_boundaries(session):
    _, run, events, _ = session
    run([1, 12, 1, None])
    assert [value for event, value in events if event == "clear"] == [1, 2, 3, 4]


def test_interval_one_restores_baseline_per_item_clears(session):
    _, run, events, _ = session
    run([1, 2, 1], limit=1)
    assert [value for event, value in events if event == "clear"] == [1, 2, 3]


@pytest.mark.parametrize("exception", ["RuntimeError('broken')", "SystemExit(2)"])
def test_failed_item_frees_scene_and_cache_and_ends_session(session, capsys, exception):
    _, run, events, scenes = session
    run([1, 1], source=f"scene = _roboscope_restore_expert_state(); raise {exception}")
    assert events == [("setup", 0), ("freed", 0), ("clear", 1)]
    assert scenes[0]() is None
    assert capsys.readouterr().out.count('"ok": false') == 1


def test_policy_close_failure_still_releases_scene_and_cache(session, monkeypatch, capsys):
    launcher, run, events, scenes = session

    def broken_close():
        raise RuntimeError("close failed")

    monkeypatch.setattr(launcher, "_close_active_models", broken_close)
    run([1, 1])
    assert events == [("setup", 0), ("freed", 0), ("clear", 1)]
    assert scenes[0]() is None
    assert '"ok": false' in capsys.readouterr().out


def test_malformed_next_spec_clears_partial_cache(session, monkeypatch):
    launcher, _, events, scenes = session
    monkeypatch.setattr(
        sys, "stdin", io.StringIO('{"env": {"ROBOTWIN_TEST_NUM": "1"}}\ninvalid json')
    )
    with pytest.raises(json.JSONDecodeError):
        launcher.run_eval_session(Path("eval.py"))
    assert events == [("setup", 0), ("freed", 0), ("clear", 1)]
    assert scenes[0]() is None


@pytest.mark.parametrize("limit", [0, -1, "invalid"])
def test_invalid_cache_budget_fails_before_running_a_task(session, limit):
    _, run, events, _ = session
    with pytest.raises(ValueError):
        run([1], limit=limit)
    assert events == []


@pytest.mark.parametrize("count", [0, -1, "invalid"])
def test_invalid_next_episode_count_clears_previous_cache(session, count):
    _, run, events, _ = session
    with pytest.raises(ValueError):
        run([1, count])
    assert events == [("setup", 0), ("freed", 0), ("clear", 1)]


def test_missing_episode_count_does_not_reuse_previous_environment(session, monkeypatch):
    _, run, events, _ = session
    monkeypatch.setenv("ROBOTWIN_TEST_NUM", "1")
    run([None, None])
    assert [value for event, value in events if event == "clear"] == [1, 2]


def test_upstream_cache_clear_is_preserved(session):
    _, run, events, _ = session
    run([1], source="scene = _roboscope_restore_expert_state(); "
        "__import__('sapien').render.clear_cache()")
    assert events == [("setup", 0), ("clear", 1), ("freed", 0), ("clear", 1)]


def test_central_rendering_keeps_per_item_clearing(session, monkeypatch):
    _, run, events, _ = session
    monkeypatch.setenv("ROBOTWIN_RENDER_SERVICE", "unix:///render.sock")
    run([1, 1, 1], limit=5)
    assert [value for event, value in events if event == "clear"] == [1, 2, 3]
