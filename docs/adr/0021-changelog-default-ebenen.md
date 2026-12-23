# ADR 0021: CHANGELOG-Default in drei Ebenen — `entry_prefix` folgt der REQ-Traceability

- Status: Accepted
- Datum: 2026-12-23
- Bezug: löst ADR 0003 ab (`docs/adr/0003-entry-prefix-ic4-ausnahme.md`)

## Kontext

- Das `default`-Preset lieferte vier CHANGELOG-Kategorien, während `release.md` sechs zur Pflicht machte; die Datumszeile stand in zwei Formaten im selben Agenten.
- `entry_prefix: "REQ-xxx: "` galt auch in Projekten ohne REQ-Traceability. ADR 0003 hielt das fest, weil die Ausgabe byte-identisch bleiben sollte, und verlangt für jede Änderung einen eigenen ADR.
- Der Nutzer hat die Angleichung am 2026-12-23 freigegeben.

## Entscheidung

- Framework-Default: sechs Keep-a-Changelog-Kategorien, eine Datumszeile `## [x.y.z] - YYYY-MM-DD` für alle Formate.
- `entry_prefix: null` heißt „abgeleitet": `REQ-xxx: ` nur bei aktivem `dod.req-traceability`, sonst kein Präfix. Ein gesetzter String (auch `""`) gilt wörtlich.
- Ebenen über die vorhandene Kaskade, ohne neuen Mechanismus: Framework (`default`-Preset) < Plattform (`conventions-preset` in `platform-configs/<plattform>.defaults.yaml`) < Projekt (`conventions-preset`, `conventions:`).
- Mappings werden gemergt, Listen ersetzt. Ein Projekt mit eigenem `sections` oder `custom_checklist` ersetzt die Preset-Liste vollständig.

## Konsequenzen

- Die generierte `release.md` ändert sich in jedem Projekt beim nächsten Sync; `tests/test_conventions_migration_invariant.py` pinnt die neue Ausgabe.
- Projekte, die das alte Format behalten wollen, setzen `conventions.release.changelog.sections` und `entry_prefix`.
- Ein explizites `conventions-preset: default` im Projekt schlägt einen Plattform-Default.
- Veröffentlichte CHANGELOG-Abschnitte werden nicht umgeschrieben.
