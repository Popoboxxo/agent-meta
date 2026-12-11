# Report-Contract

Für `analysis`/`audits`. Prüfung: `scripts/lib/consistency/report_content.py`;
Skelett: `templates/reports/analysis-report.template.md`.

- Kopf (≤20 Zeilen): `> Status: WIP|ABGESCHLOSSEN` (Aliase: `DRAFT`=WIP, `FINAL`=ABGESCHLOSSEN); erste gültige Zeile gewinnt, zwei Werte → `report.duplicate-status`.
- Pflichtsektion: `## Nicht geprüft`|`## Not verified`.
- Pending: `_(pending)_`, `TODO`, `TBD`, `_(wird nach Abschluss befüllt)_`; WIP/DRAFT still, final → `report.incomplete-final`.
- `report.completeness` (Kopf/Sektion fehlt): ERROR nur geändert, sonst WARNING; andere `report.*` immer WARNING.
- Zitate (opt-in `--check-citations`): `path:line`/`path:start-end` repo-relativ; Findings `report.citation-*`; nur Range-Plausibilität.
