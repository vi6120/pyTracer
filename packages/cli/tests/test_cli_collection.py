"""Collection loader: YAML and JSON, path resolution, validation."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml
from pytracer_replay import ReplayMode

from pytracer_cli import load_collection


def test_loads_yaml(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text(
        "name: t\nscenarios:\n"
        "  - name: s\n    agent: m:a\n    trace: t.jsonl\n    mode: partial\n",
        encoding="utf-8",
    )
    collection, base = load_collection(path)
    assert collection.name == "t"
    assert collection.scenarios[0].mode is ReplayMode.PARTIAL
    assert base == tmp_path


def test_loads_json(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_text(
        json.dumps(
            {"name": "t", "scenarios": [{"name": "s", "agent": "m:a", "trace": "t.jsonl"}]}
        ),
        encoding="utf-8",
    )
    collection, _ = load_collection(path)
    assert collection.scenarios[0].mode is ReplayMode.FULL  # default


def test_rejects_unknown_fields(tmp_path: Path) -> None:
    path = tmp_path / "c.yaml"
    path.write_text("name: t\nbogus: 1\nscenarios: []\n", encoding="utf-8")
    try:
        load_collection(path)
        raise AssertionError("expected validation error")
    except ValueError:
        pass


def _with_reproduces(tmp_path: Path, reproduces: object) -> Path:
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({"name": "c", "scenarios": [{
        "name": "s", "agent": "m:f", "trace": "t.jsonl",
        "assertions": [{"type": "no_errors"}, {"type": "returns", "name": "record", "expected": {}}],
        "reproduces": reproduces,
    }]}), encoding="utf-8")
    return path


def test_reproduces_names_the_captured_failure(tmp_path: Path) -> None:
    collection, _ = load_collection(_with_reproduces(tmp_path, {"fails": ["record"], "passes": ["no_errors"]}))
    pinned = collection.scenarios[0].reproduces
    assert pinned is not None and pinned.fails == ["record"] and pinned.passes == ["no_errors"]


@pytest.mark.parametrize(
    ("reproduces", "message"),
    [
        ({"fails": ["writes"]}, "does not have: ['writes']"),
        ({"fails": []}, "needs at least one assertion"),
        ({"fails": ["record"], "passes": ["record"]}, "cannot both fail and pass"),
        ({"fails": ["record"], "how": {"no_errors": "x"}}, "'reproduces.how' pins ['no_errors']"),
    ],
)
def test_reproduces_is_checked_against_the_scenarios_assertions(
    tmp_path: Path, reproduces: object, message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        load_collection(_with_reproduces(tmp_path, reproduces))


def _with_counterfactual(tmp_path: Path, counterfactual: object) -> Path:
    path = tmp_path / "c.yaml"
    path.write_text(yaml.safe_dump({"name": "c", "scenarios": [{
        "name": "s", "agent": "m:f", "trace": "t.jsonl", "assertions": [{"type": "no_errors"}],
        "counterfactual": counterfactual,
    }]}), encoding="utf-8")
    return path


def test_a_counterfactual_names_one_edit_and_why(tmp_path: Path) -> None:
    collection, _ = load_collection(_with_counterfactual(
        tmp_path, {"call": "search", "output": "nothing found", "reason": "the search comes back empty"}
    ))
    what_if = collection.scenarios[0].counterfactual
    assert what_if is not None and what_if.call == "search" and what_if.occurrence == 1


@pytest.mark.parametrize(
    ("counterfactual", "message"),
    [
        ({"call": "search", "reason": "why"}, "exactly one of 'set' or 'output'"),
        ({"call": "search", "output": "x", "set": {"a": 1}, "reason": "why"}, "exactly one of"),
        ({"call": "search", "output": "x"}, "reason"),
        ({"call": "search", "output": "x", "reason": "why", "occurrence": 0}, "occurrence"),
    ],
)
def test_a_counterfactual_is_checked(tmp_path: Path, counterfactual: object, message: str) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        load_collection(_with_counterfactual(tmp_path, counterfactual))
