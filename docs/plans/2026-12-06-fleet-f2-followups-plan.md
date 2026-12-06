---
pipeline_stages:
  implement: 4   # Stage `implement` (plan-driven) -> Step 4 (apply_config_ops); Tasks 2/4/6/8 sind Implementierungs-Tasks
status: geplant
date: 2026-12-06
rev: 1
spec-id: SPEC-fleet-f2-followups-2026-12-06
klasse: M (7 Dateien)
base-commit: 2c595183
branches:
  - fix/fleet-f2-followups-2026-12-06
closes:
  - "#1407"
refs:
  - "#1434"
  - "#1475"
---

# Fleet F2 Phase-4 Follow-ups (2026-12-06) — Implementation Plan

> Status: **geplant**, Rev. 1. Spec `APPROVED` Rev. 1.2.
> **Ein PR**: `fix/fleet-f2-followups-2026-12-06`. Kein Rebaseline.
> **Punkte 4 und 5 sind vertagt** (D-2 TOCTOU, D-3 `fleet_protocol.py`-Split) —
> der PR schließt #1407 mit den drei umgesetzten Punkten und benennt die zwei
> Vertagungen im Body.

**Goal:** `_count_comments` zählt nur echte Kommentare (`#` innerhalb eines
YAML-Scalars nicht, Kopfzeilen-Kommentar eines Block-Skalars schon);
`put-config set` legt eine fehlende **oder** leere (`null`) Zwischen-Section an;
drei Tests belegen `write_gate_denied` für `put-config` inklusive `detail`.

**Architecture:** `_count_comments` bekommt einen span-basierten Kern
(`yaml.scan(..., Loader=yaml.SafeLoader)`, `ScalarToken`-Spans maskieren) mit
Zeilen-Scanner-Fallback für nicht-parsbares YAML. `apply_config_ops` behandelt
`None` wie „fehlend" für `set`, bleibt für `delete` streng. Die Gate-Tests sind
Test-only.

**Tech Stack:** Python 3.9-kompatibel; PyYAML 6.0.3 (dokumentierte Ausnahme);
pytest.

**Spec:** docs/specs/2026-12-06-fleet-f2-followups-spec.md

## Global Constraints

- **Block-Skalar-Maske beginnt erst ab `start_line + 1`.** Sonst verliert man
  den Kopfzeilen-Kommentar `dev: |  # why`, den
  `tests/test_meta_optimizer_applier.py:502` ausdrücklich verlangt.
- **End-Semantik:** `end_col == 0` ⇒ Ende kollabiert auf das Zeilenende der
  vorherigen Zeile (`scan_block_scalar_breaks:1121-1132` setzt `end_mark` eine
  Zeile hinter den Inhalt).
- **`try` umschließt die ganze Iteration**, nicht nur `yaml.scan(...)` —
  `scan` ist ein Generator (`yaml/__init__.py:29-38`), `ScannerError` kommt
  beim Iterieren.
- **`Loader=yaml.SafeLoader`** explizit (Modul steht auf der Allowlist,
  `tests/test_yaml_loader_parity.py:253-255`).
- **Beide Zähler-Seiten nutzen denselben Pfad** —
  `meta_optimizer.prove()` vergleicht `roundtrip.lost_comments` gegen
  `_count_comments(fragment)` (`scripts/lib/meta_optimizer.py:1468`,
  `:1484-1486`).
- **`tests/test_fleet_put_config.py:204-211` wird bewusst aufgeteilt** — der
  `None`-Fall wechselt von „wirft" zu „set legt an, delete wirft".
- Kein `fleet_protocol.py`-Split (D-3, AC-1407.12).
- Kein `isolation: "worktree"`.

## File Structure

- **Modify:** `scripts/lib/yaml_roundtrip.py` — `_yaml_scalar_spans`,
  `_count_comments` (span-basiert + Fallback).
- **Modify:** `scripts/lib/fleet_client.py` — `apply_config_ops` `null`-Zweig.
- **Modify:** `tests/test_fleet_put_config.py` — Test-Aufteilung.
- **Modify:** `tests/test_fleet_write_server.py` — drei
  `write_gate_denied`-Tests für `put-config`.
- **Create:** `tests/test_yaml_comment_count.py` — Zähler-Vertrag
  (AC-1407.1-6).
- **Modify:** `docs/howto/fleet-server.md` — `:894-896`, `:935`.
- **Modify:** `docs/api/fleet-api-reference.md` — `null`-Semantik.

---

### Task 1: Zähler-Vertrag als Test (fail)

**Files:** Create: `tests/test_yaml_comment_count.py`
**Interfaces:** Consumes: `_count_comments`, `analyze_roundtrip`
(`scripts/lib/yaml_roundtrip.py`). Produces: sieben Vertragsfälle.
- [ ] Step 1: `sys.path`-Setup `scripts/`; Import
  `from lib.yaml_roundtrip import _count_comments, analyze_roundtrip`.
- [ ] Step 2: AC-1407.1: `_count_comments('a: "x # y"') == 0`.
- [ ] Step 3: AC-1407.2a: `_count_comments("roles:\n  dev: |  # why\n    x\n# real\n") == 2`.
- [ ] Step 4: AC-1407.2b: `_count_comments("roles:\n  dev: |\n    # fake\n# real\n") == 1`.
- [ ] Step 5: AC-1407.3: `_count_comments('a: "x\n# fake\ny"') == 0`.
- [ ] Step 6: AC-1407.5: ein Fragment, das `yaml.scan` mit `ScannerError`
  abbricht ⇒ Ergebnis entspricht dem heutigen Zeilen-Scanner, kein Raise.
- [ ] Step 7: AC-1407.4: `before` = Text mit echtem Kommentar + mehrzeiligem
  Wert mit `#`; `after` = derselbe Text ohne den echten Kommentar (per
  `yaml.dump`-Nachbau); `analyze_roundtrip(before, after).lossy is True`.
- [ ] Step 8: `python3 -m pytest tests/test_yaml_comment_count.py -q` ⇒ rot.
- [ ] Step 9: Commit `test: pin comment counting across scalar spans (#1407)`.

### Task 2: `_yaml_scalar_spans` + Zähler (pass)

**Files:** Modify: `scripts/lib/yaml_roundtrip.py`
**Interfaces:** Consumes: `yaml` (SafeLoader). Produces:
`_yaml_scalar_spans(text) -> list[tuple[int,int,int,int]]`,
`_count_comments(text) -> int` (Signatur unverändert).
- [ ] Step 1: `_yaml_scalar_spans` implementieren: `yaml.scan(text,
  Loader=yaml.SafeLoader)` in einem `try`, das die **ganze**
  `for token in ...`-Schleife umschließt; je `ScalarToken` Zeile/Spalte aus
  `start_mark`/`end_mark`; `style` prüfen, um Block-Skalare zu erkennen
  (`"|"`/`">"`).
- [ ] Step 2: Block-Skalar-Start auf `start_line + 1` heben; `end_col == 0` ⇒
  `end_line - 1`, `end_col = <Länge der Zeile>`.
- [ ] Step 3: `_count_comments` — Zeilen-Scanner wie heute, aber jeder `#`-
  Kandidat wird gegen die Spans geprüft; Treffer innerhalb eines Spans zählt
  nicht.
- [ ] Step 4: Fallback: wenn der Scan wirft, den bisherigen Rein-Zeilen-Pfad
  nehmen (Code in eine innere Funktion `_count_comments_lines(text)` ziehen,
  die auch der Fallback nutzt).
- [ ] Step 5: `python3 -m pytest tests/test_yaml_comment_count.py
  tests/test_ai_providers_roundtrip_847.py tests/test_meta_optimizer_applier.py
  -q` ⇒ grün.
- [ ] Step 6: Commit `fix: count comments outside YAML scalar spans (#1407)`.

### Task 3: `meta_optimizer`-Invariante pinnen

**Files:** Modify: `tests/test_meta_optimizer_applier.py`
**Interfaces:** Consumes: `mo.analyze_roundtrip`, `mo._count_comments`,
`mo._removed_lines`. Produces: AC-1407.6-Beweis.
- [ ] Step 1: Neuer Test: entfernte Zeilen enthalten eine `#`-Zeile
  **innerhalb** eines Block-Skalars; Assertion
  `roundtrip.lost_comments == mo._count_comments("".join(mo._removed_lines(before, after)))`.
- [ ] Step 2: `python3 -m pytest tests/test_meta_optimizer_applier.py -q` ⇒
  grün (rot, falls die beiden Pfade divergieren).
- [ ] Step 3: Commit `test: pin the optimizer comment-loss invariant (#1407)`.

### Task 4: `null`-Section — Tests zuerst, dann Aufteilung

**Files:** Modify: `tests/test_fleet_put_config.py`
**Interfaces:** Consumes: `apply_config_ops`, `REMOTE_WRITE_ALLOWLIST`.
Produces: drei getrennte Tests statt eines Sammel-Falls.
- [ ] Step 1: `test_traverse_non_mapping_raises_value_error` (`:204-211`) auf
  die echten Nicht-Mappings reduzieren: `{"model-overrides": "scalar"}`,
  `{"model-overrides": ["a"]}`, weiterhin für `set` **und** `delete`.
- [ ] Step 2: `test_set_into_null_section_creates_mapping` neu:
  `apply_config_ops({"model-overrides": None}, [_set("model-overrides.developer")],
  REMOTE_WRITE_ALLOWLIST)` ⇒ `{"model-overrides": {"developer": "x"}}`.
- [ ] Step 3: `test_delete_through_null_section_raises` neu: gleicher Input,
  `delete` ⇒ `ValueError("path does not exist")`.
- [ ] Step 4: `python3 -m pytest tests/test_fleet_put_config.py -q` ⇒ rot
  (`set` wirft noch).
- [ ] Step 5: Commit `test: split the null-section case from non-mapping (#1407)`.

### Task 5: `apply_config_ops` `null`-Zweig (pass)

**Files:** Modify: `scripts/lib/fleet_client.py`
**Interfaces:** Consumes: nichts Neues. Produces: `apply_config_ops`
(Signatur/Deep-Copy/Allowlist unverändert).
- [ ] Step 1: Elternschleife (`:779-787`) umbauen: `child = node.get(part)`
  einmal; `if op == "set" and child is None: child = {}; node[part] = child`;
  `elif child is None: raise ValueError("path does not exist: ...")`; dann
  `if not isinstance(child, dict): raise ValueError("path segment is not a
  mapping: ...")`.
- [ ] Step 2: `python3 -m pytest tests/test_fleet_put_config.py
  tests/test_fleet_put_config_handler.py -q` ⇒ grün.
- [ ] Step 3: Commit `fix: treat a null section like a missing one for set (#1407)`.

### Task 6: `write_gate_denied`-Tests für `put-config`

**Files:** Modify: `tests/test_fleet_write_server.py`
**Interfaces:** Consumes: Server-Fixture (`self.server`, `server.command`,
`server.state_dir/audit.log`). Produces: drei Tests.
- [ ] Step 1: `test_write_gate_denied_put_config_missing_write_token`: ohne
  `X-Fleet-Write-Token` ⇒ 401 `write_reauth_required`, Audit enthält
  `write_gate_denied` mit `"detail": "write_reauth_required"`.
- [ ] Step 2: `test_write_gate_denied_put_config_write_disabled`: enrolled
  ohne `allow_remote_write` ⇒ 403 `write_disabled`, `detail="write_disabled"`,
  kein `command_enqueued`. Docstring: „extends
  `tests/test_fleet_server.py:1373-1379`, which already covers the 403 but not
  the `detail` or the broker state."
- [ ] Step 3: `test_write_gate_denied_put_config_revoked`: revoicte Instanz ⇒
  403 `instance_revoked`, `detail="instance_revoked"`.
- [ ] Step 4: `python3 -m pytest tests/test_fleet_write_server.py -q` ⇒ grün.
- [ ] Step 5: Commit `test: cover write_gate_denied for put-config (#1407)`.

### Task 7: Doku

**Files:** Modify: `docs/howto/fleet-server.md`, `docs/api/fleet-api-reference.md`
**Interfaces:** Consumes: nichts. Produces: korrigierte Semantik-Doku.
- [ ] Step 1: `docs/howto/fleet-server.md:894-896` — der Satz „Ein `set`
  unterhalb eines bestehenden, aber leeren Abschnitts (Wert `null`) ist kein
  Zwischenknoten und ergibt `error/invalid_args`" wird ersetzt durch: set legt
  das Mapping an, `delete` bleibt `error/invalid_args`.
- [ ] Step 2: `:935` (`invalid_args`-Tabelle) — Zeile präzisieren.
- [ ] Step 3: `docs/api/fleet-api-reference.md` — gleiche Klarstellung im
  `put-config`-Fehlercode-Abschnitt, plus Verweis „the follow-up issue
  recommended in SPEC-fleet-f2-followups-2026-12-06 D-2".
- [ ] Step 4: Commit `docs: align put-config null-section semantics (#1407)`.

### Task 8: Abschluss und Gate-Beweis

**Files:** keine (Verifikation)
**Interfaces:** Consumes: alles. Produces: PR-Evidenz.
- [ ] Step 1: `python3 scripts/sync.py --check` ⇒ Exit 0.
- [ ] Step 2: `python3 scripts/sync.py --validate` ⇒ Exit 0.
- [ ] Step 3: `python3 -m pytest tests/test_yaml_comment_count.py
  tests/test_fleet_protocol.py tests/test_fleet_put_config.py
  tests/test_fleet_put_config_handler.py tests/test_fleet_write_server.py
  tests/test_fleet_write.py tests/test_fleet_server.py
  tests/test_ai_providers_roundtrip_847.py tests/test_meta_optimizer_applier.py
  tests/test_admin_server.py -q` ⇒ grün.
- [ ] Step 4: `wc -l scripts/lib/fleet_protocol.py` ⇒ 350 (D-3).
- [ ] Step 5: PR-Body: `Closes #1407`; Deviation-Absatz mit D-2 und D-3
  (beide vertagt, Begründung aus der Spec), plus die bewusste Test-Aufteilung
  in `tests/test_fleet_put_config.py`.

## Self-Review

- **AC-Abdeckung:** AC-1407.1 → Task 2; .2 → Task 2; .3 → Task 2; .4 → Task 2;
  .5 → Task 2 Step 4 + Task 1 Step 6; .6 → Task 3; .7 → Task 4+5; .8 → Task 4;
  .9 → Task 8 Step 3; .10 → Task 6; .11 → Task 7; .12 → Task 8 Step 4.
- **Jeder Task hat einen Test.**
- **Traceability:** `SPEC-fleet-f2-followups-2026-12-06` ↔ Tasks 1-8 ↔ ACs.
- **Kein Placeholder.**

## Trace-Anker

spec-id: SPEC-fleet-f2-followups-2026-12-06
