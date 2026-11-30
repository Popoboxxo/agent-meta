# Errata zu SPEC-FLEET-SERVER-2026-10-23 Rev. 1.7

> **Gegenstand:** `docs/specs/2026-10-23-fleet-server-spec.md`, `revision: 1.7`, `status: APPROVED (2026-10-29)`.
> **Art:** Errata/Klarstellungen aus der Umsetzung von Fleet F2 Phase 4 (Branch `feat/fleet-server-f2-phase4`).
> Die freigegebene Spec-Datei bleibt **unverändert**; bei Abweichung gilt diese Errata für die genannten Punkte.
> **Keine Scope-Erweiterung** der Phasen 1-4, keine neue Entscheidung: die Punkte halten den implementierten Stand fest.
> Datum: 2026-11-30. Sprache: Deutsch.
> **Geänderte Entscheidung (E-5):** Die Spec führt R-20 als „akzeptiertes Restrisiko, keine Codeänderung (RVW-8)". E-5 kehrt das
> um (Backups jetzt `0600`); vom Nutzer am 2026-11-30 bestätigt.

## Problem

Die Umsetzung von Fleet F2 Phase 4 hat fünf Stellen ergeben, an denen die freigegebene Spec Rev. 1.7 vom implementierten
(und vom Nutzer bestätigten) Stand abweicht oder unscharf ist. Die Spec selbst wird nicht geändert.

## Ziel

Die Abweichungen als bindende Errata festhalten (E-1 bis E-5), damit Tests, Howto und API-Referenz gegen eine
eindeutige Lesart prüfen.

## Nicht-Ziele

- Keine Änderung der Spec-Datei, keine neue Phase, keine Scope-Erweiterung.
- Kein Verhalten für `set` auf einen null-Abschnitt (bleibt `invalid_args`).
- Kein Server-Audit-Test für `put-config`.

## Interface Contracts

Die Errata stehen unter „Interface Contracts".

### E-1 — D12 / DECISION A9: Kommentar-Semantik ist verlustbasiert

Die Formulierung „würde das Schreiben YAML-Kommentare (oder die Schlüsselreihenfolge) verlieren" gilt **verlustbasiert**
(`ConfigManager.write(..., roundtrip_guard=True)` wirft `YamlRoundTripLoss`). `error/comments_lost` entsteht genau dann, wenn

- die Datei nicht patchbar ist (Anker/Alias, Multi-Dokument, Tabs, Self-Check-Mismatch) **und** der Full-Dump Kommentare
  verlöre oder Schlüssel umordnen würde,
- bei einer patchbaren Datei mit Kommentaren ein Kommentar **innerhalb** eines geänderten Top-Level-Abschnitts steht
  (Inline oder eingerückt), weil der Patch diesen Abschnitt neu rendert,
- ein kommentierter Abschnitt gelöscht wird, oder
- sich die Schlüsselreihenfolge ändert.

Eine nicht patchbare Datei **ohne** Kommentare ist kein Verlustfall: sie wird per Vollausgabe geschrieben (Anker werden
dabei umbenannt, z. B. `&id001`) und liefert `ok` mit Backup. Kommentare in Spalte 0 oberhalb eines Schlüssels und alle
Kommentare unveränderter Abschnitte bleiben erhalten. Der Abbruch (kein Remote-Opt-in, Datei byte-identisch, kein Backup)
bleibt unverändert.

### E-2 — IC-7: Text der `comments_lost`-Meldung

Die in IC-7 / IC-15 als fest geführte Meldung lautet in der Implementierung (`_fleet_put_config_handler`, ≤ 200 Zeichen,
Englisch, ohne Hinweis auf einen Opt-in-Schlüssel):

```text
Write refused: it would drop comments or change key order (file with comments not patchable, comment in a changed section, or commented section deleted). Edit locally.
```

Ersetzt zwei frühere Fassungen: (1) den in der Spec (IC-7/D12) beschriebenen Wortlaut „YAML comments or key order of
.meta-config/project.yaml would be lost; edit the file manually" und (2) den zwischenzeitlichen Code-Text „project.yaml is
not patchable without losing comments; edit the file locally", der den Fall „Kommentar in geänderter Sektion" nicht
abdeckte.

### E-3 — AC-53 (a) und (c): Klarstellung, `invalid_config`, kein Erfolg

`max-parallel-agents` steht in der Default-Allowlist, aber nicht in `PROJECT_WRITABLE_SECTIONS`. `set` (a) und `delete` (c)
auf `max-parallel-agents` führen daher zu Terminal-Ack `error/invalid_config` (`message` enthält `section not allowed`,
beim Löschen `section not allowed: max-parallel-agents`), Datei byte-identisch — **nicht** zu einem erfolgreichen Schreiben.
Das ist **keine Abweichung von der Spec**: AC-53 (a)/(c) fordert bereits `error/invalid_config` mit `section not allowed`.
Es klärt den Planwortlaut (Plan Task 15/19), der fälschlich ein erfolgreiches Schreiben nahelegte und die Fehllesung auslöste.
Die Prüffälle sind so zu lesen; Tests: `tests/test_fleet_put_config_handler.py` (`TestAdminUiParity`).

### E-4 — AC-53 (d): `environments` steht auf `REMOTE_NEVER_WRITABLE`

`environments` ist Mitglied von `REMOTE_NEVER_WRITABLE` (IC-15). Eine bloße Erweiterung von `REMOTE_WRITE_ALLOWLIST` genügt
daher nicht: `put-config` auf `environments` wird vor `accepted` mit `rejected/path_not_writable` abgewiesen und erreicht den
Guard `_guard_test_environments_config` nicht. Der Wirksamkeitstest dieses Guards benötigt zusätzlich eine
testweise **gepatchte Sperrliste** (`REMOTE_NEVER_WRITABLE` ohne `environments`). Für `commit` gilt (d) wie spezifiziert
(Allowlist-Erweiterung genügt).

### E-5 — R-20: Backup-Modus ist `0600`

Die Restrisiko-Aussage „Backup- und `.tmp`-Dateien erben umask-abhängige Rechte" ist für **Backups** überholt:
`ConfigManager._backup` legt Backups (`*.bak.*`, alle `ConfigManager`-Pfade inkl. Admin-UI) mit Modus `0600` an
(`os.open(..., 0o600)` plus `fchmod`, umask-unabhängig, kein Zeitfenster mit lockererem Modus). Bereits vorhandene ältere
Backups behalten ihre Rechte. Die kurzlebige `.tmp`-Datei vor `os.replace` erbt weiterhin die umask; die Zieldatei
(`PROJECT_FILES`) wird nach dem Ersetzen auf `0600` gesetzt. Tests: `test_r20_backup_mode_0600_under_permissive_umask`,
`test_r20_config_manager_backup_mode_0600_under_permissive_umask`.

## Datenfluss

Unverändert gegenüber Spec Rev. 1.7 (IC-15): Poll-Thread-Prüfung, `accepted`, Write-Worker, Terminal-Ack. Geändert sind nur
Ack-Text (E-2) und Backup-Modus (E-5).

## Acceptance Criteria

- E-1/E-2: `test_ac45_*` in `tests/test_fleet_put_config_handler.py` prüfen Code, Länge ≤ 200 und Meldungsinhalt.
- E-3/E-4: `TestAdminUiParity` in derselben Datei.
- E-5: `test_r20_*` (Fleet-Pfad und `ConfigManager`) mit `os.umask(0o000)`.

## Offene Fragen

Keine.

## Trace-Anker

Bezug: `docs/specs/2026-10-23-fleet-server-spec.md` (Rev. 1.7; Abschnitte D12, DECISION A9, IC-7, IC-15, AC-45, AC-53, R-20).
Howto: `docs/howto/fleet-server.md`; API-Referenz: `docs/api/fleet-api-reference.md`.
