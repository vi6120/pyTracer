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
    ],
)
def test_reproduces_is_checked_against_the_scenarios_assertions(
    tmp_path: Path, reproduces: object, message: str
) -> None:
    with pytest.raises(ValueError, match=re.escape(message)):
        load_collection(_with_reproduces(tmp_path, reproduces))
