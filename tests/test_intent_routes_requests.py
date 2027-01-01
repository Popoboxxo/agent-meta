"""Literal trigger hits for the twelve approved requests (spec stage 7, decision 10)."""
from pathlib import Path

import pytest

from scripts.lib.pipelines import load_quality_pipelines
from scripts.lib.roles import load_roles_config
from scripts.lib.routing_text import _contains_run, _words

ROOT = Path(__file__).resolve().parents[1]

EXPECTED = {
    "System oder Architektur entwerfen": set(),
    "Bug beheben": {"pipeline:bugfix"},
    "Bug nur melden": set(),
    "Issue triagieren": {"bug-feature-analyzer"},
    "System statt Oberfläche entwerfen": set(),
    "Konzept oder Design-Dokument prüfen": {"concept-reviewer", "ideation", "ui-ux-designer"},
    "Doku für externe Leser": {"documenter", "technical-writer"},
    "Release Notes schreiben": {"release"},
    "Vorhandene Tests nur ausführen": {"test-executor", "tester"},
    "Barrierefreiheit im Browserlauf prüfen": set(),
    "Wiki aufräumen": {"knowledge-gardener"},
    "Sprint planen": {"product-manager"},
}


def hits(request: str) -> set:
    owners = {name: (info.get("routing_patterns") or {}).get("keywords") or []
              for name, info in load_roles_config(ROOT)["roles"].items()}
    owners.update({f"pipeline:{name}": pipeline.get("signal_keywords") or []
                   for name, pipeline in load_quality_pipelines(str(ROOT)).items()})
    words = _words(request)
    return {name for name, triggers in owners.items()
            if any(_contains_run(words, _words(trigger)) for trigger in triggers)}


@pytest.mark.parametrize("request_text,expected", EXPECTED.items())
def test_literal_hits(request_text, expected):
    assert hits(request_text) == expected
