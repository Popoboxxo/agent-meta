# Subagent-Depth bleibt bei Re-Sync veraltet (#1519) — Spec

> Status: APPROVED (2026-12-09)
> Datum: 2026-12-09 | Basis: `main` @ `1ac96a3f`
> Issue: #1519
> Klasse: **M / Bounded** (Test-Isolation + Regressionstest, kein Produktionscode)
> Trace-Anker: `spec-id: SPEC-subagent-depth-stale-1519-2026-12-09`

## 1. Problem

`tests/test_opencode_v2_surface.py::test_ac_b6_capability_change_updates_value`
ist intermittierend: Nach dem Rewrite von `config/provider-capabilities.yaml` von
`required_depth: 3` auf `4` und einem zweiten Lauf des v2 Managed-Key-Writers
bleibt `experimental.subagent_depth` bei `3` (`assert 3 == 4`). Gemessen im
Issue: dieselbe Datei-Selektion einmal rot, unmittelbar danach grün; der
Einzeltest läuft isoliert grün.

## 2. Root Cause

- `_write_capabilities` (`tests/test_opencode_v2_surface.py:427`) schreibt die
  YAML-Datei **in-place** (`Path.write_text`): gleicher Inode, gleiche
  Byte-Größe (`3` → `4` ist ein Zeichen), ohne `invalidate_yaml_cache`.
- `lib.providers.load_provider_capabilities` (`scripts/lib/providers.py:498`)
  liest über den prozessweiten Parse-Cache (`scripts/lib/yaml_cache.py`); Key =
  `(resolved path, st_mtime_ns, st_size, st_ino, st_ctime_ns)`
  (`yaml_cache.py:142-150`).
- Auf Dateisystemen mit grober Kernel-Zeit (Tick-/jiffies-Auflösung) können
  beide Versionen denselben Fingerprint tragen → Cache-Hit → der zweite Lauf
  sieht weiter `required_depth: 3` → die Entscheidungstabelle nimmt den
  Idempotenz-Zweig statt Zeile 2 → `assert 3 == 4`.
- `tests/conftest.py:124` leert den Cache nur **vor** jedem Test; die Kollision
  liegt **innerhalb** des Opfer-Tests.

## 3. Evidenz

| Fakt | Quelle | Status |
|---|---|---|
| Fingerprint = `(mtime_ns, size, ino, ctime_ns)` | `yaml_cache.py:142-150` | verifiziert |
| In-place-Writer müssen invalidieren | `yaml_cache.py:209-215`, `tests/README.md:167` | verifiziert |
| Natürliche Reproduktion auf diesem Host (200 Iterationen des Opfer-Ablaufs) | 0 stale, 0 Fingerprint-Kollisionen; kürzestes nicht-leeres `mtime_ns`-Delta ≈ 70,8 µs | **nicht reproduziert** (feine Clock dieses Hosts) |
| Erzwungener Fingerprint-Gleichstand (deterministische Simulation) | 50/50 stale; mit `invalidate_yaml_cache` nach dem Rewrite 0/50 | verifiziert |

Die Kausal-Kette ist damit belegt; die natürliche Häufigkeit hängt von der
Timestamp-Auflösung des Dateisystems ab und ist auf diesem Host ~0.

## 4. Nicht-Ziele

- Kein Umbau des YAML-Parse-Caches: der Stat-Fingerprint bleibt; den Inhalt zu
  lesen würde den Cache entwerten.
- Keine Änderung an Produktionscode (`scripts/lib/**`).
- Keine Änderung der Assertions des Opfer-Tests.

## 5. Lösung

`_write_capabilities` ruft nach dem In-place-Write `lib.io.invalidate_yaml_cache`
für den geschriebenen Pfad auf (dokumentierter Writer-Contract). Der
Regressionstest friert den Stat-Fingerprint per `monkeypatch` auf einen
konstanten Wert ein und macht die Kollision damit deterministisch: ohne
Invalidierung liefert der zweite Load `3`, mit Invalidierung `4`.

## 6. Acceptance Criteria

- **AC-1:** `_write_capabilities` invalidiert nach dem Write den Cache-Eintrag
  des Pfads.
- **AC-2:** Neuer Test `test_ac_b6_capability_rewrite_invalidates_parse_cache`
  ist ohne AC-1 deterministisch rot (`3 != 4`) und mit AC-1 grün.
- **AC-3:** `test_ac_b6_capability_change_updates_value` und
  `tests/test_yaml_parse_cache.py` bleiben grün.
- **AC-4:** `python3 scripts/sync.py --validate` und
  `python3 scripts/sync.py --render-standalone --check` exit 0.

## 7. Risiken

| ID | Risiko | Mitigation |
|---|---|---|
| R1 | Kollision auf feinen Clocks natürlich nicht reproduzierbar | Regressionstest simuliert den Fingerprint-Gleichstand deterministisch statt timing-abhängig |
| R2 | Weitere Test-Helper mit In-place-Rewrites desselben Pfads | Nur `_write_capabilities` wird mehrfach auf demselben Pfad aufgerufen |

## 8. Review

Self-Review: PASS. Minimaler Diff, keine Assertion-Abschwächung, der
Regressionstest ist beweisbar rot/grün statt probabilistisch.
