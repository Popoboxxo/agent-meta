# Rebaseline-Helper

Ein Befehl für alle Pin-/Golden-Rebaselines nach einer Template-/Render-Änderung
(Issue #1237, #1115). Spec: `docs/specs/2026-11-15-rebaseline-helper-spec.md`.

```
python3 scripts/rebaseline.py --reason "<Grund, min. 10 Zeichen>" \
    [--expect GLOB]... [--expect-key GLOB]... [--base REF] \
    [--check-only | --dry-run] [--root DIR] [--steps LIST] [--skip-verify] [--json]
```

## Ablauf (feste Reihenfolge)

1. Preflight: Rebaseline-Artefakte dürfen nicht schon verändert sein (Quell-Änderungen und
   Hand-Goldens dürfen uncommittet sein); Snapshot für Rollback im Tmp-Sink (`.tmp/rebaseline/`).
2. Schritte `ac01` (nur driftende Schlüssel in `hashes.json`), `standalone`, `sync`,
   `topology` (a2a-Fixtures), `digests` (nur das Digest-Literal in `_FIXTURE_TREES`),
   `ceilings` (nur Ausgabe des Re-Pin-Blocks für `_IST_FULL`/`_IST_COMPACT`, keine Dateiänderung).
3. Diff-Gate nach jedem Schritt; Verletzung -> Rollback.
4. Zweiter Drift-Durchlauf (Idempotenz), gezielte Pin-Tests (Verify), Log-Eintrag.

Hand-gepflegte Goldens (`slimming-golden`, `compact-golden`, `schema-property-paths.json`)
und die Ceiling-Tabellen schreibt der Helper nicht; er meldet sie als `betroffen`/`OFFEN`.
Hand-Patches zuerst, dann den Helper laufen lassen.

## Diff-Gate

Erlaubt sind: die Klassen-Allowlist (`hashes.json`, `generated-file-hashes.json`,
`context-hashes.json`, `standalone/**`, `_FIXTURE_TREES`-Zeilen, a2a-Fixtures, Log),
Sync-Nebenwirkungen (`CLAUDE.md`, `AGENTS.md`, `schemas/**`, nur im Schritt `sync`),
`--expect`-Pfade und Hash-Schlüssel, deren Pfad einen Stem der geänderten Quellen
(`agents/`, `rules/`, `hooks/`, `templates/`) enthält. Quellen ohne Stem (`config/**`,
`scripts/lib/**`) erlauben keine Schlüssel: dann `--expect-key` angeben (fail-closed).

## Exit-Codes

| Code | Bedeutung |
|---|---|
| 0 | OK (Check-only: keine Drift) |
| 1 | nur Check-only: Drift |
| 2 | Aufruf-/Preflight-Fehler (kein `--reason`, Config fehlt, Artefakte dirty, unbekannter Step, Tmp-Sink aus) |
| 3 | Diff-Gate verletzt, zurückgerollt |
| 4 | Teilschritt-Subprozess fehlgeschlagen, zurückgerollt |
| 5 | Verify rot; Änderungen bleiben (Vorrang vor 6) |
| 6 | Rest-Drift nach dem Durchlauf; Änderungen bleiben, Log `idempotency: failed` |

## Log und Grenzen

- Pro ändernden Lauf eine JSON-Zeile in `.meta-config/rebaseline-log.jsonl`
  (`ts, reason, base, head, steps, changed_files, changed_keys, gate, verify, idempotency`).
- Der Helper schreibt nie in Git (kein commit/stash/checkout) und löscht keine Verzeichnisse;
  Scratch-Verzeichnisse unter `.tmp/rebaseline/` räumst du selbst auf.
- Root kommt aus dem Ort des Skripts (nicht `cwd`); jeder `sync.py`-Aufruf bekommt
  `--config <ROOT>/.meta-config/project.yaml`.
- Idempotenz und Check-only-Exit 0 sind nur unter Linux zugesichert.
- Verweis für die Verfahrensregel (#1115 AC 2): im `conventions`-Skill ist der Verweis noch nicht
  ergänzt (Quelle ist eine Rule-Vorlage mit Render-Wirkung; Folge-PR mit dem fertigen Helper).
