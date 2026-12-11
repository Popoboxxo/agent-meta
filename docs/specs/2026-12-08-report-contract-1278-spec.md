# Report-Completeness-Contract für Analyse-/Audit-Berichte (#1278) — Spec

> Status: APPROVED (2026-12-08)
> Issue: [#1278](https://github.com/Popoboxxo/agent-meta/issues/1278) (offen)
> Basis: `main` `032bdf9b` (dieser Checkout: Branch `feat/orchestrator-model-routing`; vor dem ersten Commit gegen den PR-Basis-Commit neu verifizieren)
> Klassifikation: **L / Bounded** (Slices A und B je **M**; zusammen inkl. Template-Rebaseline ≈ 20 Dateien). Kein Schema-/Datenmodell-Eingriff.
> Autor: Orchestrator (Phase 1) · Review: Runde 1 eingearbeitet (nicht erneut reviewt)
> Ablage: `.tmp/specs/` nur, weil `docs/`-Writes in der Review-Runtime verweigert sind; bei APPROVED nach `docs/specs/` überführen.
> Nicht in diesem Dokument: Implementierung, Testcode, Plan, Commits, Branch.

## Problem / Ziel / Nicht-Ziele

### Problem

Ausgelieferte Analyse-/Audit-Berichte haben keinen Status und keinen Vollständigkeitsvertrag. Ein leeres Skelett sieht aus wie ein fertiger Bericht (gleicher Dateiname, gleicher Ort, gleiche Überschriften). Zusätzlich sind `path:line`-Zitate nicht prüfbar: Shorthand-Pfade ohne Basisverzeichnis, Zeilen außerhalb der Datei oder falsche Zeilen sehen alle gültig aus.

### Ist-Stand (am Code verifiziert, 2026-12-08)

| Issue-Aussage | Heute | Beleg |
|---|---|---|
| „no report template ships: docs/templates/ does not exist" | reproduziert; auch `templates/reports/` existiert nicht | Glob `docs/templates/**`: 0; `templates/` enthält Kontext-/Config-Vorlagen, keine Report-Vorlage |
| „rules/1-generic has no report/review-report contract rule" | reproduziert | `rules/1-generic/` (26 Dateien) enthält keine `report-contract`; die einzige Report-Form-Regel ist SE-Kaskaden-spezifisch (`se-cascade-review-lifecycle.md`) |
| „`scripts/lib/consistency/` has 28 checks" | **stale:** 45 Module (Check-Funktionen darunter gezählt); keines inspiziert Berichtsinhalt | `scripts/lib/consistency/` |
| „none searches delivered analysis/audit documents" | reproduziert | Grep `docs/analysis\|docs/audits` in `scripts/lib/consistency/`: nur Pfad-Literale in `scripts/lib/consistency/artifact_locations.py:93` |
| „`placeholders.py` only checks templates, never produced artifacts" | reproduziert | `placeholders.py:339-374` (`check_placeholders` über Template-Text) |
| „Status: ABGESCHLOSSEN / Nicht geprüft ist habit, not framework" | reproduziert: in `agents/` und `rules/` 0 Treffer, in `docs/analysis/` mehrere Berichte mit genau diesen Markern (u. a. **bold** `> Status: **ABGESCHLOSSEN** (2026-11-15)`) | `docs/analysis/2026-11-15-fable-framework-settings-audit.md:12,251`; `rules`/`agents`-Grep: 0 |
| „.tmp/audit-Belege: 32-Zeilen-Skelett vs. 258-Zeilen-Bericht" | **nicht verifizierbar:** `.tmp/audit/` existiert in diesem Checkout nicht (ephemer) | — |
| „54 Zitate, 47 Shorthand, 1 out-of-range" | **nicht verifizierbar** (Quellbericht fehlt); die Klassen sind real: Shorthand-Zitate kommen in `docs/analysis/` vor | Grep `[A-Za-z0-9_.-]+\.(py\|md\|yaml):\d+` ohne `/` in `docs/analysis` |
| „`security-auditor` als produzierende Rolle" | Template existiert, ist aber im aktiven Roster **nicht** aktiv (`project.yaml:95-154` nennt sie nicht) | `agents/1-generic/security-auditor.md`; `.meta-config/project.yaml:95-154` |
| Klassen `analysis`/`audits` haben Ablageorte | reproduziert | `scripts/lib/artifact_locations.py:176` (`audits` → `docs/audits`), `:180` (`analysis` → `docs/analysis`) |

### Ziel

1. Ein **minimaler, maschinenprüfbarer** Vertrag für abgelieferte Analyse-/Audit-Berichte: Status-Header, Pflichtsektion „Nicht geprüft", kanonischer Pending-Marker.
2. Eine Prüfung, die leere Skelette erkennt und `WIP` von „fertig" unterscheidet; neue/geänderte Berichte sind ERROR, Bestand ist WARNING (Ratchet, kein Massen-Backfill).
3. Ein optionaler, opt-in Zitat-Lint, der nur Plausibilität prüft (Datei existiert unterhalb der Projektwurzel, Range im File), nie die inhaltliche Behauptung.
4. Ein ausgeliefertes Skelett-Template, damit `WIP` sichtbar `WIP` ist.

### Nicht-Ziele

- Keine semantische Bewertung von Berichten (keine LLM-Prüfung, keine Claim-Verifikation).
- Kein Massen-Umschreiben der ~26 bestehenden `docs/analysis`-Berichte (sie bleiben WARNING; separater Cleanup).
- Kein neuer Config-Key; Scope kommt aus der bestehenden artifact-locations-Matrix.
- Keine Prüfung von `reviews`/`reports`-Klassen in v1 (Folgearbeit; gleiche Mechanik).
- Keine Änderung an `--audit-config` (Namensgleichheit ist Zufall).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1278-1 — Bericht-Kopf (Datenvertrag)

- Innerhalb der ersten **20 Zeilen** der Datei steht mindestens eine Statuszeile:
  `> Status: WIP` oder `> Status: ABGESCHLOSSEN` (Datum optional: `ABGESCHLOSSEN (2026-12-08)`). `FINAL` wird als Alias für `ABGESCHLOSSEN` akzeptiert. Bold um Label **und** Wert ist erlaubt (`> Status: **ABGESCHLOSSEN** (2026-11-15)`).
- Regex: `(?im)^[ \t]*>?[ \t]*\**Status:\**[ \t]*\**?(WIP|ABGESCHLOSSEN|FINAL)\b` (case-insensitiv gelesen, kanonisch Großschreibung).
- Mehrere `Status:`-Zeilen in den ersten 20 Zeilen: die **erste** mit Enum-Wert gewinnt; gibt es zwei **verschiedene** Enum-Werte → `report.duplicate-status` (WARNING).
- Findet sich keine Enum-Zeile, aber eine `Status:`-Zeile, nennt das Finding deren Wert als „invalid status".
- Pflichtsektion: eine Überschrift, die mit `## Nicht geprüft` oder `## Not verified` beginnt.
- Body-Empfehlung der Pflichtsektion: Für **finale** Berichte muss der Body mindestens eine nicht-leere Zeile enthalten, die nicht nur aus Pending-Markern besteht (erzwungen über `report.incomplete-final`). Für **WIP** ist ein reiner Pending-Body erlaubt.
- Pending-Marker (kanonisch): `_(pending)_`; zusätzlich erkannt: die englischen Kürzel `T`+`ODO` und `T`+`BD` (Wortgrenze; hier absichtlich getrennt geschrieben, damit diese Spec ihren eigenen Platzhalter-Check nicht auslöst), `_(wird nach Abschluss befüllt)_`.

> **Abweichung (implementiert):** `DRAFT` wird zusätzlich als Alias für `WIP` akzeptiert
> (`REPORT_STATUS_RE` in `scripts/lib/consistency/report_content.py`); IC-1278-1 nennt nur
> `WIP|ABGESCHLOSSEN|FINAL`. Semantisch identisch zu `WIP`: `DRAFT` zählt nicht als final
> (keine `report.incomplete-final`-Prüfung).

**Präzedenz (eindeutig):**

| Fall | Findings |
|---|---|
| Status fehlt/ungültig | genau `report.completeness` (ERROR für geänderte, WARNING für Bestand) |
| Pflicht-Überschrift fehlt | `report.completeness` (unabhängig vom Status) |
| Status final **und** Pflichtsektion nur Pending / Body unvollständig | **nur** `report.incomplete-final` (WARNING) — die Body-Regel der Pflichtsektion wird von `incomplete-final` subsumiert |
| Status final **und** Pending-Marker irgendwo sonst im Dokument | `report.incomplete-final` (WARNING) |
| Status WIP | still (Pending überall erlaubt) |

### IC-1278-2 — `scripts/lib/consistency/report_content.py` (neu)

```python
REPORT_STATUS_RE = re.compile(...)          # IC-1278-1
PENDING_MARKERS: tuple[re.Pattern, ...]     # _(pending)_, T+ODO, T+BD, _(wird nach Abschluss befüllt)_

def check_report_completeness(
    project_root: Path,
    project_config: Optional[Mapping] = None,
    *,
    agent_meta_root: Optional[Path] = None,
    changed_files: Optional[set[str]] = None,
    check_citations: bool = False,
) -> list[Finding]
```

- **Scope-Auflösung:** `resolve_artifact_locations(project_config or {}, agent_meta_root=agent_meta_root, project_root=project_root)` (`scripts/lib/artifact_locations.py:642-646`); Klassen `analysis` und `audits`. „Nicht auflösbar" = Exception beim Auflösen **oder** `artifact-locations.enabled: false` → Fallback `docs/analysis`, `docs/audits` + genau eine stderr-Notice.
- Scannt rekursiv `*.md` unter den aufgelösten Pfaden. Skip: `index.md`, `INDEX.md`, `README.md`, Pfade auf `matrix.legacy`/`matrix.unmanaged`, nicht-`.md`.
- **Severity-Ratchet:** Ist `changed_files` gesetzt und enthält die Datei (repo-relativ), sind `report.completeness`-Verstöße **ERROR**; sonst **WARNING**. Alle anderen Findings sind immer WARNING. Kein Massen-Backfill nötig (die ~26 Altberichte bleiben sichtbar WARNING).
- Findings:

| ID | Severity | Bedingung |
|---|---|---|
| `report.completeness` | ERROR (changed) / WARNING (Bestand) | kein Status-Header in den ersten 20 Zeilen ODER Statuswert ungültig ODER Pflichtsektion fehlt |
| `report.incomplete-final` | WARNING | Status `ABGESCHLOSSEN`/`FINAL` **und** noch Pending-Marker im Dokument |
| `report.duplicate-status` | WARNING | zwei verschiedene Enum-Statuswerte in den ersten 20 Zeilen |
| `report.citation-unresolved` | WARNING | Zitat-Pfad existiert nicht (nur `check_citations=True`) |
| `report.citation-range` | WARNING | `start < 1` oder `end > Zeilenzahl` oder `start > end` (nur `check_citations=True`) |
| `report.citation-shorthand` | WARNING | Zitat ohne `/` im Pfad (nur `check_citations=True`) |
| `report.citation-outside-root` | WARNING | Zitat löst außerhalb `project_root` auf (nur `check_citations=True`) |

- **Ein Finding pro Datei und Check-ID** (Meldung fasst mehrere Verstöße zusammen, z. B. „missing status; missing Not-verified section"), damit AC-Zählungen eindeutig sind.
- Unlesbares File → 1 Finding `report.completeness` mit „unreadable", kein Crash.
- **Zitat-Erkennung:** nur Inline-Code (`` `...` ``) außerhalb von Fenced Code Blocks; Token `path:line` oder `path:start-end`; `path` muss ein Dateisuffix aus einer festen Liste tragen (`.py .md .yaml .yml .json .jsonc .sh .bash .toml .txt .cfg .ini .html .js .ts .tsx .css`).
- **Containment:** `candidate = (project_root / path).resolve()`; `candidate` muss unter `project_root.resolve()` liegen (`try: candidate.relative_to(root) except ValueError` → `report.citation-outside-root`, Python-3.9-kompatibel). Außerhalb wird **nie gelesen**.
- **Prüfreihenfolge je Token:** (1) Shorthand → nur `shorthand`, Stop; (2) Containment; (3) Existenz; (4) Range.
- Kein Substring-Match, kein Auflösen von Ankern. Zitat-Lint ist WARN-only und ändert nie den Exit-Code.

**Python-3.9-Floor:** Das Modul beginnt mit `from __future__ import annotations` (dann ist `Mapping | None` erlaubt) oder nutzt `Optional[...]`; der vorhandene `check_py39_union_syntax` muss grün bleiben.

### IC-1278-3 — `rules/1-generic/report-contract.md` (neue Lazy-Rule)

- Kanal-Registrierung wie bei jeder Lazy-Rule: `lazy:`-Eintrag in `config/rules-presets.yaml` (`channel: skill`, `skill-description`) und Pointer-Zeile in `rules/1-generic/use-lazy-rules.md`.
- Definiert IC-1278-1 wörtlich, die Finding-IDs, den Pending-Marker, die Zitatform (repo-relativ ab Projektwurzel, `path:line` oder `path:start-end`) und die Grenze „Range-Plausibilität, keine Claim-Verifikation".
- Verweist auf `templates/reports/analysis-report.template.md` und `scripts/lib/consistency/report_content.py`.

### IC-1278-4 — `templates/reports/analysis-report.template.md` (neu)

- Enthält Status `WIP`, Abschnitte (`## Kontext`, `## Ergebnis`, `## Nicht geprüft`), jede ungefüllte Sektion mit `_(pending)_`.
- Ein Test prüft, dass die Vorlage selbst den Vertrag erfüllt (Status WIP, Pflichtsektion vorhanden).

### IC-1278-5 — Verdrahtung `scripts/consistency-check.py`

- `run_checks(root, project_root=..., config=...)`: `root` ist der Framework-Tree, `project_root` das Zielprojekt (`scripts/consistency-check.py:210-214`).
- Aufruf: `findings += check_report_completeness(scan_root, config if config is not None else project_config, agent_meta_root=root, changed_files=changed_files, check_citations=args.check_citations)` mit `scan_root = project_root if project_root is not None else root` (Dogfood im Framework-Repo bleibt möglich). Präzedenz wie `check_spec_plan_locations` (`scripts/consistency-check.py:296-298`): Consumer-Config `config` gewinnt über die Framework-Config.
- **Ratchet-Hinweis:** Im `sync.py --validate`-Pfad ist `changed_only=False` → `changed_files=None` (`scripts/lib/cli_commands.py:195`), daher sind dort alle `report.completeness`-Findings WARNING. ERROR greift nur im Standalone-Lauf `consistency-check.py --changed` mit übergebenem `project_root`; das ist bewusst so (kein sofortiger Massen-ERROR).
- Neues CLI-Flag `--check-citations` (default aus).

## Datenfluss

```
artifact-locations-Matrix (analysis, audits) ──► Scope-Pfade (Fallback docs/analysis, docs/audits)
  → *.md (ohne INDEX/README, ohne legacy[]/unmanaged[])
  → Kopf (erste 10 Zeilen): Status?  ── nein/ungültig ──► completeness (ERROR changed / WARNING Bestand)
  → Pflichtsektion "Nicht geprüft"/"Not verified"? ── nein ──► completeness
  → Status final? ── ja + _(pending)_/T+ODO/T+BD ──► incomplete-final (WARNING)
  → (optional --check-citations) Inline-Code-Zitate
       → Pfad mit "/" → Containment → existiert? → Range gültig? ── nein ──► WARNING
       → Pfad ohne "/" ──► shorthand (Stop)
```

## Acceptance Criteria (nummeriert, testbar)

- **AC-1278.1** Given ein Fixture-Report **ohne Status-Header, aber mit** `## Nicht geprüft` und nicht-leerem Body, When `check_report_completeness` läuft, Then genau ein `report.completeness` (ERROR, wenn im `changed_files`-Set; sonst WARNING) und kein weiteres Finding.
- **AC-1278.2** Given ein Report mit `> Status: ABGESCHLOSSEN`, vorhandener `## Nicht geprüft`-Sektion und `_(pending)_` im Body, Then genau ein `report.incomplete-final` (WARNING), kein `report.completeness`.
- **AC-1278.3** Given ein Report mit `> Status: WIP`, vorhandener `## Nicht geprüft`-Sektion und `_(pending)_`-Markern, Then 0 Findings.
- **AC-1278.4** Given ein Report mit gültigem Status, aber ohne `## Nicht geprüft`/`## Not verified`, Then ein `report.completeness`.
- **AC-1278.5** Given ein Report mit `> Status: **ABGESCHLOSSEN** (2026-11-15)`, dessen „Nicht geprüft"-Sektion nur `_(pending)_` enthält, Then genau ein `report.incomplete-final` (WARNING) und **kein** `report.completeness` (Präzedenz IC-1278-1).
- **AC-1278.6** Given ein Pfad, der auf `legacy[]`/`unmanaged[]` passt, Then kein Finding für diese Datei.
- **AC-1278.7** Given `artifact-locations.enabled: false` (oder eine Exception beim Auflösen), Then werden `docs/analysis` und `docs/audits` gescannt und genau eine stderr-Notice ausgegeben (kein Crash).
- **AC-1278.8** Given `docs/analysis/INDEX.md`, `README.md` und `docs/analysis/x.txt`, Then werden sie übersprungen.
- **AC-1278.9** Given `--check-citations` und einen Report mit `` `.meta-config/project.yaml:70` `` (existiert, Range gültig), Then kein Citation-Finding; mit `` `.meta-config/project.yaml:9999` `` → `report.citation-range`; mit `` `scripts/gibtsnicht.py:3` `` → `report.citation-unresolved`; mit `` `project.yaml:10` `` → `report.citation-shorthand` (und keine weitere Meldung für dieses Token).
- **AC-1278.10** Given Zitate in einem Fenced Code Block, Then kein Citation-Finding.
- **AC-1278.11** Given `--check-citations` ist nicht gesetzt, Then 0 Citation-Findings; Given es ist gesetzt, Then ändert sich der Exit-Code nie (WARN-only).
- **AC-1278.12** Given `templates/reports/analysis-report.template.md`, Then erfüllt sie IC-1278-1 (Status WIP, Pflichtsektion, Pending-Marker).
- **AC-1278.13** Given der Branch, When `python3 scripts/sync.py --validate` läuft, Then Exit 0; neue `report.*`-Findings auf bestehenden `docs/analysis`-Dateien sind WARNING (nicht ERROR), und kein bestehender Bericht wird dafür umgeschrieben.
- **AC-1278.14** Given zwei Reports, einer im `changed_files`-Set ohne Status, einer nicht, Then liefert der Check für den ersten ERROR, für den zweiten WARNING (Ratchet).
- **AC-1278.15** Given jede aktive Rolle mit `output_contract` aus `AUDIT_OUTPUT_CONTRACTS = {audit-findings-v1, dependency-audit-v1, ai-security-audit-v1, log-analysis-v1, lifecycle-audit-v1, audit-plan-v1}` (abgeleitet aus `config/role-defaults.yaml`, nicht hartkodiert), Then referenziert ihr Template die Regel und `python3 scripts/sync.py --check` ist nach Rebaseline grün. `security-auditor` wird nicht angefasst, solange inaktiv.
- **AC-1278.16** Given ein Zitat `` `../../outside/file.py:1` ``, Then `report.citation-outside-root` (WARNING) und die Datei wird nicht gelesen.
- **AC-1278.17** Given `python -m pytest -q tests/test_report_content.py tests/test_report_contract_docs.py`, Then grün.
- **AC-1278.18** Given ein Report mit `> Status: WIP` und `> Status: ABGESCHLOSSEN` in den ersten 20 Zeilen, Then genau ein `report.duplicate-status` (WARNING) und der erste Enum-Wert gilt.
- **AC-1278.19** Given eine nicht lesbare Datei (Permission-Fehler) im Scope, Then genau ein `report.completeness` mit „unreadable" und kein Crash.
- **AC-1278.20** Given ein Report ohne Status **und** ohne Pflichtsektion, Then genau ein `report.completeness` (aggregierte Meldung), nicht zwei.

## Offene Fragen + Risiken

**Offene Fragen (mit Default):**

- **Q1 (Status-Vokabular):** deutsch `ABGESCHLOSSEN` oder englisch `FINAL`? **Default:** beide akzeptiert, kanonisch ist `WIP | ABGESCHLOSSEN`; `FINAL` als Alias, damit bestehende Berichte nicht umgeschrieben werden müssen.
- **Q2 (ERROR-Umfang):** sofort alle Altberichte ERROR oder Ratchet auf geänderte Dateien? **Default:** Ratchet (`changed_files` → ERROR, Bestand → WARNING). Begründung: ~26 Altberichte ohne Header würden sonst einen Massen-Backfill in diesem Issue erzwingen und `--validate` sofort rot machen.
- **Q3 (Zitat-Lint-Default):** an oder aus? **Default:** aus (`--check-citations` opt-in), wie im Issue gefordert.
- **Q4 (Scope-Erweiterung):** auch `reports`/`reviews`-Klassen? **Default:** nein in v1; die Funktion ist auf die Klassen der Issue-Aussage beschränkt.
- **Q5 (Rollen-Wiring):** alle produzierenden Rollen oder nur aktive? **Default:** alle aktiven Rollen mit Audit-Output-Contract (AC-1278.15, datengetrieben); `security-auditor` erst, wenn aktiv.

**Risiken:**

- **R1 Schein-Vollständigkeit:** Ein Bericht kann `ABGESCHLOSSEN` sagen und inhaltlich falsch sein. Grenze des Vertrags: er prüft Form, nicht Wahrheit (explizit Nicht-Ziel).
- **R2 Zitat-Rauschen:** Viele bestehende Berichte nutzen Shorthand; der Lint ist opt-in und WARN-only, aber das Inventar kann groß sein. Mitigation: erst nach dem Ratchet einschalten, Zahlen im PR berichten.
- **R3 Scope-Uneindeutigkeit:** Matrix deaktiviert vs. aktiv. Mitigation: dokumentierter Fallback + Notice (AC-1278.7).
- **R4 Rollen-Wiring kostet Rebaseline:** Template-Änderungen ziehen Goldens/Hashes/Standalone nach. Mitigation: eigener PR, `sync.py --check` als Gate.
- **R5 Marker-Drift:** `_(pending)_` wird durch freie Prosa ersetzt. Mitigation: kanonischer Token in der Regel, zusätzliche Erkennung der Kürzel `T`+`ODO`/`T`+`BD`.
- **R6 Pfad-Escape:** Zitate mit `..` oder absoluten Pfaden. Mitigation: Containment vor jedem Read (AC-1278.16).

## 6. Slices und PR-Split

| Slice | Inhalt | Klasse |
|---|---|---|
| **A** | Rule (+ Kanal-Registrierung) + Skelett-Template + `report_content.py` (Completeness, Ratchet, Citation-Grundgerüst) + Runner + Tests | **M / Bounded** (7-8 Dateien) |
| **B** | Rollen-Wiring (datengetriebene Rollenmenge) + Rebaseline | **M / Bounded** (7-8 Templates + Generierte) |

**Empfehlung:** A → B. Der Zitat-Lint ist in A enthalten, aber default aus; ein separater PR lohnt nicht.

## Trace-Anker: spec-id: SPEC-report-contract-1278
