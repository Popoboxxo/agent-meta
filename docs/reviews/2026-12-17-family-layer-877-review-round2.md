# Concept Review — Domain-Cluster und Familien-Layer (#877) — Runde 2

> **Datum:** 2026-12-17
> **Reviewer:** concept-reviewer (Critic-Lauf, Iteration 2)
> **Subjekt:** `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` — Rev. 2 (`Status: PROPOSED`), `concept-id: CONCEPT-family-layer-877`, F1–F7, O1–O9, B1-a, R1–R13, 349 Zeilen
> **Basis:** Worktree `feat/877-family-layer-impl` (Arbeitsstand 2026-12-17, Concept-Commit `d7883bf4`); Anker stichprobenweise nachgemessen; keine Tests, kein `sync.py`, kein Netz
> **Scope geprüft:** Auflösung der Round-1-Befunde `RVW-FAM877-01..07` (major) sowie `08..17` (minor/info); neue Widersprüche durch die Revision; Konsistenz mit O1–O9 und B1-a; Nachmessen der geänderten Anker
> **Nicht geändert:** das Concept. Einziges neues Artefakt: dieses Review-File (plus Index-Zeile).
> **Verdict:** **APPROVED**

## 1. Verdict + Begründung

**APPROVED.** Alle sieben major-Befunde aus Runde 1 sind in Rev. 2 inhaltlich aufgelöst: §2 beschreibt jetzt beide Gates und den project-owned Rules-Kanal, F5 hält `v=` als Body-Hash unverändert, Snippets und Vertrags-Daten haben je eine benannte v1-Route, die Containment-Lage ist durchgängig „innerhalb des Mitgliedsrepos", F7/R12 entscheiden die Trust-Boundary explizit, und Discovery bleibt in v1 ausdrücklich unberührt. Die bindenden Entscheidungen O1–O9 und B1-a sind im Concept konsistent abgebildet.

Es verbleiben **drei minor** Punkte (Formulierung in §1, noch nicht erfolgter O9-Plan-Zeilen-Umzug im Phase-I-Plan, ein Anchor-Präzisionshinweis) — keiner blockiert die Freigabe. Keine neuen critical/major-Widersprüche.

## 2. Auflösung der Round-1-Befunde (finding-by-finding)

| ID | Sev | Status | Beleg / Prüfergebnis in Rev. 2 |
|---|---|---|---|
| RVW-FAM877-01 | major | **aufgelöst** | §2 `:22`, `:37`, `:43-46`; §4g `:116-120`; §7/§8 `:231`, `:267`; R1 `:292`. Zwei Gates (`frontmatter.collect_sources`, `rules.collect_rule_sources`) und der projectRule-/`3-project`-Kanal sind im Ist-Zustand erfasst; Option „Familie speist projectRule-Kanal" ist in §4g abgewogen und mit Begründung abgelehnt; Zielroute neuer Source-Slot in `collect_rule_sources` nach `3-project` mit Präfix/No-Overwrite festgelegt. Nachgemessen: `scripts/lib/rules.py:399-429`, `:54`, `:497-508`; `scripts/lib/sync_pipeline.py:1639-1643`; `scripts/lib/config.py:1305-1332`; `config/project-config.schema.json:4564-4615`, `:4023`. |
| RVW-FAM877-02 | major | **aufgelöst** | F5 `:202`, §8 `:267`, Invariante 6 `:327`, R8 `:299`. `v=` bleibt Body-Hash; der Pin geht nicht in `v=` ein und lebt in Frontmatter `family-source` / Kopfzeile / Sidecar; „Pin als Hash-Input" ist als Alternative mit `has_drift`-Begründung abgelehnt. Nachgemessen: `scripts/lib/managed_block.py:32-39,42-46,49-60` (`v=` = `sha256(body)[:12]`). |
| RVW-FAM877-03 | major | **aufgelöst** | §6-Tabelle `:160`, §7 `:232`, §8 Schritt 4 `:267`, O7 `:283`. Snippets erhalten einen als **neuen Mechanismus** deklarierten dynamischen Namespace `{{FAMILY_<STEM>_BLOCK}}` in `build_variables` (ausdrücklich nicht `AGENT_BLOCK_SNIPPETS`), nur opt-in referenziert, unbekannter Name = Validierungsfehler. Bestand nachgemessen: `AGENT_BLOCK_SNIPPETS` ist das geschlossene 11er-Tupel in `scripts/lib/config.py:4713-4729`. Anchor-Präzision siehe RVW-FAM877-21. |
| RVW-FAM877-04 | major | **aufgelöst** | §6-Tabelle `:161`, Klassifikationsregel `:163`, `FamilySource` `:248-250`, §8 Schritte 3–4 `:266-267`, O7 `:283`. Vertrags-Daten haben Zielroute (`.meta-config/family/<name>.json` + Sidecar `.meta-config/family/<name>.meta.yaml` mit `family-source`, `pin`, `sha256`), Konsument (Projekt-Tool/Template, kein Auto-Load) und Verzeichnis-Allowlist `contracts/`. Klassifikation ausschließlich über Kanon-Verzeichnis (`rules/`/`snippets/`/`contracts/`). |
| RVW-FAM877-05 | major | **aufgelöst** | F3 `:186-187`, §8 Schritt 2 `:265`, O2 `:278`, R4 `:295`. Alle Stellen sagen jetzt konsistent: Checkout **innerhalb** des Mitgliedsrepos, relativer Pfad (Default `external/<family>-canon`), kein `..`/absolut, `realpath` unter Projektwurzel; das „außerhalb"-Modell ist in v1 ausdrücklich verworfen. Widerspruch R4 vs. §8/O2/F3 ist behoben. |
| RVW-FAM877-06 | major | **aufgelöst** | F7 `:216-221`, R12 `:303`. Trust-Boundary ist entschieden: Opt-in durch Mitglied = Vertrauenserklärung, Kanon-Review beim Kanon-Owner, technische Gates (Containment, Pin == Checkout ERROR, Allowlist, Präfix, Roster-WARN, Provenance); `approved`-äquivalentes Zentralgate ist als Alternative abgewogen und mit Begründung abgelehnt. Threat-Model-Kurzantwort in F7 beantwortet die Fragen zu eingebundenen Inhalten, Fehlbildern, Gegenmaßnahmen und Konsequenz (alle Mitglieder einer Familie). §4c beschreibt nur die Bestandsmechanik von External Skills, nicht die gewählte Gate-Form. |
| RVW-FAM877-07 | major | **aufgelöst** | §3 `:76`, F2 `:178`, §7 `:236` („Discovery-Andockpunkt (Rollen): Nicht v1"), R1 `:292`, §11 `:308`, Invariante 2 `:323`. §11 enthält keine Discovery-/`collect_sources`-Zeile mehr; R1 sagt „v1 ändert nur das Rules-Gate, Rollen-Gate bleibt unberührt"; die Rollen-Discovery ist nicht mehr im Aufwandsrahmen. |
| RVW-FAM877-08 | minor | **aufgelöst** | O6 `:282`, `validate_family_identity` `:258-259`, `FamilySource` `:243-244`, R10 `:301`: autoritativer Schlüssel = Kanon-Slug + Kanon-Repo-Referenz; gleicher Slug mit anderer Referenz = ERROR; Mitglied nicht im Roster = WARN. |
| RVW-FAM877-09 | minor | **aufgelöst** | F4 `:194`, §8 Schritt 6 `:269`, Invariante 3 `:324`: v1-Rules-Kollision = `--validate`/CI ERROR, Render überspringt den Familien-Eintrag deterministisch (Framework-Quelle bleibt) und protokolliert ERROR; späterer Rollen-Stem-Konflikt = `--validate` ERROR, Render nutzt `2-platform`. |
| RVW-FAM877-10 | minor | **aufgelöst** | `:72`, `:89`, `:120`: D12 verbietet Domänen-**Ordner** für `rules/`; Familien-Inhalte sind eine zweite **Quelle** im bestehenden Rules-Kanal, kein Domänen-Mechanismus (mit `rules.py:399-429`-Verweis). |
| RVW-FAM877-11 | minor | **aufgelöst** | §5 `:122-147`: Stakeholder/Owner-Tabelle, je Ziel ein prüfbares Erfolgskriterium, NFRs (offline, Laufzeit-Delta, höchstens ein `git rev-parse` je Checkout, Stdlib-only, 32-KiB-Grenze, Allowlist). |
| RVW-FAM877-12 | minor | **aufgelöst** | `:159`, `:45`, `:267`: Rules-Ziel ist provider-neutral über bestehende Rules-Writer/`rules_read_channels`, ausdrücklich kein hartes `.claude/rules/`. `scripts/lib/rule_channels.py:1-73` nachgemessen. |
| RVW-FAM877-13 | minor | **aufgelöst** | §8 Schritt 5 `:268`: `--check` ist Dry-Run (Would-be-Output-Vergleich, Exit 1 bei Abweichung/ERROR), nachgemessen `scripts/sync.py:740-744`; Kanon-Drift über neuen Consistency-Check. Pin-Matrix in §8 Schritt 2 `:265`: Checkout fehlt = ERROR, Checkout ≠ Pin = ERROR, Roster-Mismatch = WARN, gleicher Slug/andere Referenz = ERROR. |
| RVW-FAM877-14 | minor | **aufgelöst** | Header `:3`, §9 `:271-286`, §13 `:331`: O1–O9 als bindend entschieden dokumentiert, keine offenen User-Fragen; Status/Handoff konsistent. |
| RVW-FAM877-15 | minor | **aufgelöst** | Anhang `:335-349` trägt das aktualisierte Anker-Set. Stichprobe nachgemessen: `schema:4023` (`additionalProperties: true`), `schema:4564-4615` (`projectRule`, `source`-Pattern `:4574-4583`), `rules.py:54,399-429,497-508`, `sync_pipeline.py:1639-1643`, `config.py:1305-1332,4713-4729,4732-4816`, `managed_block.py:19,32-60`, `skills.py:152-177`, `plan-958:803-825`, `context-profiles-spec:2600` (Q31), `01-layer-model.md:32`, `ADR 0009:127-133,181-183`. |
| RVW-FAM877-16 | minor | **aufgelöst** | `:53`, `:223`, `:286`, `:296`: bindende Fassung `0-external < 1-generic < 2-platform < 3-project`, „`0-external` ist eine Quelle, keine Stufe"; Eigentümer der Korrektur ist #958 S5-T3, #877 nennt nur die Abhängigkeit. `docs/plans/2026-12-14-project-roles-958-plan.md:803-825` bestätigt. |
| RVW-FAM877-17 | info | **aufgelöst** | §4 enthält 4a–4g (inkl. neuer Option 4g); §5 existiert; Abschnittsnummerierung ist durchgehend (§1–§13). |
| RVW-FAM877-18 | info | **unverändert gültig** | Bestätigte Aussagen ohne Aktion; Header nennt `01..17`, `-18` war info/no action. |

**Counts Runde 1:** 0 critical · 7 major · 9 minor · 2 info → **alle 7 major aufgelöst**.

## 3. Verbleibende / neue Befunde

| ID | Severity | Dimension | Regel | Location | Befund | Verbesserungsvorschlag |
|---|---|---|---|---|---|---|
| RVW-FAM877-19 | minor | Consistency | CONCEPT-07 | `concept:22` vs. `:155-163`, `:230-233`, O7 `:283` | §1 sagt, #877 docke für v1 „ausschließlich am Rules-Inhaltskanal" an. Rev. 2 liefert aber drei v1-Inhaltsklassen mit getrennten Routen: Rules (Source-Slot `collect_rule_sources`), Snippets (dynamischer Block-Namespace), Vertrags-Daten (`.meta-config/family/`-Renderer). Die Formulierung verengt den Umfang falsch. | Auf „Inhaltskanäle (Rules, Snippets, Vertrags-Daten; F2/F6/O7), nicht an der Rollen-Discovery" präzisieren. |
| RVW-FAM877-20 | minor | Process / Coordination | CONCEPT-02 | `concept:57`, O9 `:285` vs. `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:37`, `:90`, `:174`, `:178` | O9 ist bindend entschieden („Plan-Zeilen auf realen Concept-Pfad ziehen"), der Phase-I-Plan im Worktree nennt aber weiter `domain-clusters-and-family-layer-820-877.md` (`:37`, `:90`) und schreibt „kein Concept" (`:174`) bzw. „Concept in Teilen" (`:178`). Der Umzug ist noch nicht erfolgt. | Plan-Zeilen im selben PR nachziehen oder O9 im Concept ausdrücklich als Folgearbeit (Specifier/Plan-Stage) markieren. Kein Concept-Blocker. |
| RVW-FAM877-21 | minor | Facts / Anchors | CONCEPT-01 | `concept:232`; `scripts/lib/config.py:4732-4816`, `:4930` | Die Zeile „Snippet-Namespace" nennt `build_variables` als Berührungspunkt, zitiert aber `:4732-4816` — das ist `_build_snippet_variables`; `def build_variables` beginnt bei `:4930`. Inhaltlich bestätigt (feste `AGENT_BLOCK_SNIPPETS`-Liste `:4713-4729`). | Anchor als „`build_variables` (`:4930`) / `_build_snippet_variables` (`:4732-4816`)" angeben. |

**Counts Runde 2:** 0 critical · 0 major · 3 minor · 0 info.

## 4. Abgleich mit den bindenden Entscheidungen

| Entscheidung | Concept-Bezug | Status |
|---|---|---|
| O1 `family:` | O1 `:277` | deckungsgleich |
| O2 eigenes Kanon-Repo, Checkout im Mitglied (relativ) | O2 `:278`, F3 `:186-187` | deckungsgleich |
| O3 Auflösung zur Sync-Zeit | O3 `:279` | deckungsgleich |
| O4 `2-platform` gewinnt, v1 keine Familien-Rollen, später Stem-Kollision = ERROR | F4 `:194`, O4 `:280` | deckungsgleich |
| O5 Frontmatter `family-source` + Kopfzeile + `v=` als Body-Hash | F5 `:202`, O5 `:281` | deckungsgleich |
| O6 Roster + Opt-in/Pin, Mismatch WARN, Slug/Referenz-Konflikt ERROR | O6 `:282`, `validate_family_identity` `:258-259` | deckungsgleich |
| O7 Rules + Snippets + Vertrags-Daten; keine Rollen/Hooks/Commands | O7 `:283`, §6 `:155-163` | deckungsgleich |
| O8 Tag im Kanon + Commit-Pin + Bump-PR, kein Auto-Merge | O8 `:284` | deckungsgleich |
| O9 Plan-Zeilen auf realen Concept-Pfad | O9 `:285`, §2 `:57` | Entscheidung dokumentiert; Plan-Datei noch nicht angepasst (RVW-FAM877-20, minor) |
| B1-a `0-external < 1-generic < 2-platform < 3-project`, `0-external` = Quelle; Eigentümer #958 S5-T3 | `:53`, `:223`, `:286`, R5 `:296` | deckungsgleich |

## 5. Geprüft / Grenzen

- Read-only-Review: keine Tests, kein `sync.py`, kein `consistency-check.py`, kein Netz; alle Verhaltensaussagen aus Quelltextlesung.
- Anker stichprobenweise nachgemessen (nicht Zeile für Zeile): `scripts/lib/rules.py:54,399-429,497-508`; `scripts/lib/config.py:1305-1332,4713-4729,4732-4816,4930`; `scripts/lib/sync_pipeline.py:1639-1643`; `scripts/lib/managed_block.py:19,32-60`; `scripts/lib/rule_channels.py:1-73`; `scripts/lib/skills.py:152-177,336-350`; `scripts/sync.py:740-744`; `config/project-config.schema.json:4023,4564-4615`; `docs/adr/0009-domain-subfolders.md:127-133,181-183`; `docs/architecture/01-layer-model.md:32`; `rules/2-platform/agent-meta-architecture.md:9-11,25-28`; `docs/plans/2026-12-14-project-roles-958-plan.md:803-825`; `docs/specs/2026-10-11-context-profiles-spec.md:2600`; `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:37,90,174,178`.
- `.opencode/snippets/concept-review-report.md` existiert im Worktree nicht (`.opencode` nicht vorhanden); Format nach Präzedenz `docs/reviews/2026-12-17-family-layer-877-review.md`.
- `.claude/agents/developer.md` ist im Worktree nicht aufgelöst; die Provenance-Aussage `:4,:18` bleibt hier nicht nachmessbar (kein Blocker, in Runde 1 bereits vermerkt).
- Kein Edit am Concept; nur dieses Review-File neu geschrieben (+ Index-Zeile).
