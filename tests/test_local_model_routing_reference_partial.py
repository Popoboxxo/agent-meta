"""Contract markers for the non-rendered orchestrator reference partial (task-9).

Covers D9/D10/D11 of SPEC-local-model-routing (IC-5, AC 55, AC 56, AC 58,
AC 73, AC 75, AC 85, AC 86) in the runtime-read source partial
``agents/1-generic/_wf-orchestrator-reference.md``:

* D9 write-proof contract table (write-capable vs read-only proof,
  pre-dispatch baseline, failed classification) and the recovery rows
  "Write-Verifikation fehlgeschlagen" / "Zero-Write lokal", the latter
  explicitly stating local precedence over the generic retry rows.
* D10 recovery rows "Local instruction precondition unmet" / "Runtime
  instructions disabled" plus the §4b session-scope/audit note.
* D11 recovery rows "Spawn-Limit überschritten (max-total)" / "Spawn-Limit
  max-parallel" plus the assignment-scoped counter/scope note.
* No frontmatter/version line; the ``_``-prefixed partial is not an emitted
  role template (no golden/hash pin).
"""
from __future__ import annotations

import re
from pathlib import Path

from scripts.lib.discovery import iter_role_templates

_REPO_ROOT = Path(__file__).resolve().parent.parent
_PARTIAL_REL = "agents/1-generic/_wf-orchestrator-reference.md"
_PARTIAL = _REPO_ROOT / _PARTIAL_REL


def _text() -> str:
    return _PARTIAL.read_text(encoding="utf-8")


def _section(text: str, heading: str) -> str:
    start = text.index(heading)
    rest = text[start:]
    nxt = re.search(r"\n#{2,3} ", rest[1:])
    if nxt is None:
        return rest
    return rest[: nxt.start() + 1]


def _row(text: str, label: str) -> str:
    prefix = f"| {label} |"
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1, (
        f"expected exactly one row {label!r}, found {len(rows)}"
    )
    return rows[0]


def test_task_9_reference_rows():
    text = _text()

    proof = _section(text, "## Write-Proof Contract")
    flat = " ".join(proof.split())
    lowered = flat.lower()
    # Write-capable vs read-only proof.
    assert "write-capable" in lowered
    assert "read-only" in lowered
    assert "new commit hash" in lowered
    assert "pre-dispatch `HEAD`" in flat
    assert "git status --porcelain" in flat
    assert "git diff --name-only" in flat
    assert "non-VCS" in flat
    assert "stated artifact path" in lowered
    assert "explicit read-only" in lowered
    assert "SCOPE" in flat and "EXPECTED_OUTPUT" in flat
    assert "takes precedence over the template-write-tools heuristic" in flat
    assert "explorer" in flat
    assert "developer" in flat
    assert "output-artifact proof" in lowered
    assert "STATUS" in flat and "RESULT" in flat and "ARTIFACTS" in flat
    # Self-claim is never proof + read-only observation path.
    assert "self-claim is never proof" in lowered
    assert "read-only observation path" in lowered
    assert "`Read`" in flat
    assert "git status" in flat
    # Pre-dispatch baseline.
    assert "pre-dispatch baseline" in lowered
    assert "HEAD hash" in flat
    # Failed classification.
    assert "counts as `failed`" in flat
    assert "never enters the status table" in lowered
    assert "BARRIER" in flat
    assert "success summary" in lowered
    assert "no new runtime tools/hooks" in lowered

    failed_row = _row(text, "Write-Verifikation fehlgeschlagen")
    assert "`failed`" in failed_row
    assert "§7 step 4" in failed_row
    assert "§10" in failed_row

    zero_write_row = _row(text, "Zero-Write lokal")
    assert "kein weiterer lokaler Retry" in zero_write_row
    assert "§10" in zero_write_row
    assert "Vorrang" in zero_write_row
    assert "takes precedence" in zero_write_row
    assert "Max. 1 Retry" in zero_write_row
    assert "1x Retry" in zero_write_row
    assert "Nach 2 Fehlern für selben Intent" in zero_write_row
    assert "local-delegation.on-zero-write" in zero_write_row
    assert "`block`" in zero_write_row
    assert "`escalate`" in zero_write_row
    assert "nie Schleife" in zero_write_row


def test_task_9_d10_d11_rows():
    text = _text()

    precondition_row = _row(text, "Local instruction precondition unmet")
    assert "§4b" in precondition_row
    assert "Ehrlicher Bericht" in precondition_row
    assert "Optionen" in precondition_row
    assert "never silent external dispatch" in precondition_row

    disabled_row = _row(text, "Runtime instructions disabled")
    assert "local-delegation.runtime-instructions: false" in disabled_row
    assert "do not treat as control" in disabled_row
    assert "Config-Policy" in disabled_row
    assert "`local-delegation`" in disabled_row
    assert "`local-workers`" in disabled_row
    assert "`local-models`" in disabled_row

    d10_note = _section(text, "### D10 §4b note")
    assert "session-/assignment-scoped" in d10_note
    assert "no config write" in d10_note
    assert "no persistence" in d10_note
    assert "reason=user-instruction" in d10_note
    assert "local-instruction:" in d10_note
    assert "scope=<roles|all-workers>" in d10_note
    assert "runtime-instructions-disabled" in d10_note

    max_total_row = _row(text, "Spawn-Limit überschritten (max-total)")
    assert "blockieren" in max_total_row
    assert "stop + tell user" in max_total_row
    assert "kein Retry" in max_total_row
    assert "keine Schleife" in max_total_row
    assert "Optionen" in max_total_row
    assert "neues Assignment" in max_total_row
    assert "setzt Zähler zurück" in max_total_row
    assert "kein Config-Write" in max_total_row
    assert "kein Auto-Increase" in max_total_row

    max_parallel_row = _row(text, "Spawn-Limit max-parallel")
    assert "split into waves" in max_parallel_row
    assert "Wellen" in max_parallel_row
    assert "explicit simultaneous" in max_parallel_row
    assert "over-cap" in max_parallel_row
    assert "stop + tell user" in max_parallel_row

    d11_note = _section(text, "### D11 counter/scope note")
    assert "SPAWN_COUNTS" in d11_note
    assert "SPAWN_INFLIGHT" in d11_note
    assert "assignment-scoped" in d11_note
    assert "tracker/checkpoint" in d11_note
    assert "reset only on a new user assignment" in d11_note
    assert "Worker dispatches only" in d11_note
    assert "retries, re-dispatches" in d11_note
    assert "D9 escalate" in d11_note
    assert "target model's class" in d11_note
    assert "main_chat → orchestrator" in d11_note
    assert "never counted" in d11_note
    assert "never limit-checked" in d11_note


def test_task_9_no_frontmatter_or_version():
    text = _text()
    assert not text.startswith("---")
    lines = text.splitlines()
    assert not any(line.startswith("version:") for line in lines)
    assert not any(line.startswith("name:") for line in lines)


def test_task_9_partial_is_not_emitted():
    emitted = {t.rel_source for t in iter_role_templates(_REPO_ROOT)}
    assert _PARTIAL_REL not in emitted
    assert "_wf-orchestrator-reference" not in {
        t.role for t in iter_role_templates(_REPO_ROOT)
    }
    reserved = {
        t.rel_source
        for t in iter_role_templates(_REPO_ROOT, include_reserved=True)
    }
    assert _PARTIAL_REL in reserved
