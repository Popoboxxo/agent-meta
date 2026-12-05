# Review — OpenCode-V2-Frontmatter-Shape & Metadaten-Provenance (#1464) — Spec

> **Reviewed artefact:** `docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md` (Status: Entwurf, Rev. 1.2)
> **Reviewer:** concept-reviewer (Runden 1+2), Orchestrator-Nachverifikation (Runde 3)
> **Datum:** 2026-12-05
> **Basis:** Arbeitsbaum (read-only), parallel #1461 im selben Tree
> **Verdict:** APPROVED_WITH_NOTES — 0 Blocker, 1 Major (AC-19-Surface), 2 Minor

## Scope

Dieses Dokument fasst drei Prüfungen zusammen:

- **Runde 1** (concept-reviewer, Rev. 1.0 → 1.1): 1 Blocker, 5 Major, 7 Minor.
- **Runde 2** (concept-reviewer, Rev. 1.1 → 1.2): 1 Blocker, 3 Major, 4 Minor.
- **Runde 3** (gezielte Nachverifikation, Rev. 1.2): nur die zwei technischen
  Claims des Rev-1.2-Fixes (Blocker-Behebung, R8) — kein Wording-Review.

Kein Testlauf, keine Code-Änderung.

## Runde 1 — Ergebnis (Rev. 1.0 war falsch)

| ID | Schwere | Befund | Status in Rev 1.2 |
|---|---|---|---|
| F1 | **BLOCKER** | `strip_fields` hat **zwei** Konsumenten (`provider_transform.py:913-914` und `:1465-1469`); Union in `frontmatter_strip_fields` erzeugt **zwei** Kommentarzeilen, die erste unvollständig | behoben (Runde 2 → N1) |
| F2 | MAJOR | ac01-Matrix rendert **v1** (`test_ac01_render_identity.py:1292-1305`), Registry-Default `ai-providers.yaml:438` → kein ac01-Delta | behoben (AC-11 Negativ-Pin) |
| F3 | MAJOR | `.opencode/` ist **gitignored** (`.gitignore:15,32`) → 58 Renders nie im PR-Diff; „68 Dateien" zählte untrackte Artefakte | behoben (18 getrackt, L) |
| F4 | MAJOR | Zwei getrackte Topology-Goldens tragen die Metadaten und werden string-exakt verglichen | behoben (AC-14), Runde 2 → N2 |
| F5 | MAJOR | `_V2_OPENCODE_REMOVE_FIELDS` enthält `prompt`/`disable`/`subagent` **nicht** | behoben (Problem §1, AC-4) |
| F6 | MAJOR | Fehlende ACs: External-Skill-Reader, keep-fields, Ein-Zeilen-Pin, Konsumenten-v1, ac01-Negativ-Pin | behoben (AC-11/15/16/18/19) |
| F7–F13 | MINOR | Status-Marker, AC↔PR-Zuordnung, `variant`, `hint: \|`, Anker E9/E12/E22, R6, Doppelzählung | behoben |

## Runde 2 — Ergebnis (Rev. 1.1 war überkorrigiert)

**N1 (BLOCKER):** Rev. 1.1 führte einen eigenen Key `provenance_strip_fields` ein,
der **nur** den Builder erreichte. Damit sieht `build_frontmatter` nur
`strip_fields = ["reference_standards"]` — und `reference_standards` ist **quiet**
(`frontmatter.py:42-48`) → `preserved` leer → **gar kein** Kommentar. Zusätzlich
strippt der Builder `version`/`generated-from` dann nicht (`:1476-1479`, Bedingung
`not in strip_fields`) und `prompt_mode` gar nicht (`:1505-1509`). Der Defekt wäre
inhaltlich bestehen geblieben.

**Auflösung in Rev 1.2:** zurück auf den Rev-1.0-Kanal (Union in das
**Laufzeit-`strip_fields`**, das beide Konsumenten sehen) **plus** ein Guard im
v2-Builder, der keine zweite Zeile anhängt.

| ID | Schwere | Befund | Status |
|---|---|---|---|
| N1 | **BLOCKER** | eigener Key → kein Kommentar | behoben (IC-2a/2b + ADR-3) |
| N2 | MAJOR | `tests/test_orchestrator_topology_docs.py:1235-1241` zählt `len(diff) == 2`; mit Body-Kommentar würde es 4 | behoben (15./16. Datei, `_body_diff`-Maskierung) |
| N3 | MAJOR | `_VOLATILE_FRONTMATTER_KEYS` **nicht** erweitern — `:540` fordert exakte Gleichheit | behoben (IC-5) |
| N4 | MAJOR | `additionalProperties: false` steht **auf** `agentTransform` (`provider-entry.schema.json:88`) → Deklaration ist **Pflicht** | behoben (E24, IC-3, AC-17) |
| N5–N8 | MINOR | `system`-Doppelnennung, R8-Wächter, ADR/Doku, CI-Registrierung | behoben |

## Runde 3 — Gezielte Nachverifikation (dieses Dokument)

Auftrag: ausschließlich zwei technische Claims prüfen, kein Wording.

### Claim 1 — Rev-1.2-Fix: Union in Laufzeit-`strip_fields` + Guard im v2-Builder

**Verdikt: PROVEN** (Behebung korrekt), mit **einer Einschränkung** (siehe N3-1).

Belegkette, selbst am Baum nachgelesen:

1. `build_frontmatter` erhält `strip_fields` mit den fünf Keys und baut den
   Kommentar aus dem **vollständigen** Original-Frontmatter:
   `preserved = {k: existing_fm[k] …}` (`frontmatter.py:285-289`), plus
   `generated-from`-Sonderfall (`:290-295`), dann
   `<!-- agent-meta-provenance: {pairs} -->` (`:296-298`). `reference_standards`
   bleibt quiet (`:48`) und wird nicht genannt. Danach Strip (`:315-321`) und
   `_insert_after_frontmatter` (`:322-323`) → **eine vollständige Zeile**.
2. Der v2-Builder parst das **bereits gestrippte** Frontmatter
   (`provider_transform.py:1465-1469`); `_opencode_provenance_comment` würde nur
   noch `generated-from=` rekonstruieren (`:1354-1359`) → **zweite, unvollständige
   Zeile**, wenn kein Guard existierte.
3. Mit Guard (`provenance_comment` nur anhängen, wenn der Body noch keinen trägt):
   `new_body = body.lstrip('\n')` (`:1512`) beginnt mit der Zeile aus Schritt 1 →
   Guard greift → **genau eine** Zeile. `updates["version"]`/`generated-from`
   werden durch `"… not in strip_fields"` (`:1476-1479`) korrekt unterdrückt, es
   entsteht also kein Rückbau.
4. `frontmatter.py` bleibt byte-gleich; `resolve_frontmatter_strip_fields` bleibt
   byte-gleich (AC-7).

### Claim 1b — „Der Guard heilt auch den vorbestehenden Doppelkommentar bei projektseitigem Strip"

**Verdikt: PROVEN** (mit Surface-Einschränkung — siehe N3-1).

Ein Projekt mit
`provider-options.Opencode.frontmatter-strip-fields: [version, prompt_mode, generated-from]`
erzeugt **heute** denselben Doppelkommentar:

- `build_frontmatter` schreibt die Voll-Zeile (alle drei Werte) und strippt.
- Der v2-Builder parst danach das gestrippte Frontmatter; `preserved` ist leer,
  aber der `generated-from`-Sonderfall (`provider_transform.py:1354-1359`) liefert
  `<!-- agent-meta-provenance: generated-from=… -->` → **zweite Zeile**.
- Bestehender Test `tests/test_agents_frontmatter.py:161-182` prüft nur
  „`agent-meta-provenance` in content", **nicht** die Anzahl → Bug unentdeckt.

Der Guard behebt das mit derselben Bedingung. **Einschränkung:** der Guard sitzt
nur im **v2**-Builder; der v1-Builder (`provider_transform.py:1200-1216`) hat
denselben Doppelkommentar-Pfad und bleibt unangetastet (v1-Freeze, E13). AC-19
muss deshalb ausdrücklich die **v2**-Surface pinnen.

### Claim 2 — R8: `hint: |` (Block-Skalar) bricht den Ein-Zeilen-Kommentar

**Verdikt: PROVEN**

- `f"{k}={v}"` mit mehrzeiligem `v` erzeugt einen Umbruch **innerhalb** des
  Kommentars. In Rev 1.2 entsteht der Kommentar in `frontmatter.py:296-298`
  (nicht mehr im Builder), der Sonderfall-Formatter
  `provider_transform.py:1362` ist nur noch sekundär. AC-5(b) („endet mit `-->`")
  ist der wirksame Wächter; AC-5(a) („genau eine Zeile beginnt mit dem Präfix")
  bliebe grün, weil nur die **erste** Zeile das Präfix trägt.
- Betroffene Templates: genau **zwei**, beide `agents/1-generic/`:
  `se-developer.md:5`, `se-junior-developer.md:5`.
- **Beide sind heute nicht im aktiven Set:** `.meta-config/project.yaml:95-154`
  listet `se-component-requirements`, aber **nicht** `se-developer` /
  `se-junior-developer`; in `.opencode/agents/` existiert keine `se-*`-Datei.
  Kein aktueller Render ist betroffen.
- **Zusatzrisiko (neu, nicht in R8):** die Folgezeilen eines umbrochenen
  Kommentars sind für `_is_provenance_comment`
  (`consistency/active_set_refs.py:295-299`) **kein** Kommentar mehr und würden
  als Body-Text gescannt (Dangling-Mention-Risiko). Bei Aktivierung einer der
  beiden Rollen ist der Whitespace-Kollaps im Formatter Pflicht, nicht optional.

## Findings dieser Runde

| ID | Schwere | Befund | Erforderlich |
|---|---|---|---|
| N3-1 | MAJOR | AC-19 pinnt die Surface nicht. Auf v1 greift der Guard nicht (v1-Builder, `provider_transform.py:1200-1216`) → der Test würde rot statt den Fix zu belegen. | AC-19 auf `surface-version: v2` festlegen; v1-Verhalten ausdrücklich als „unverändert, Doppelkommentar bleibt" dokumentieren. |
| N3-2 | MINOR | R8 nennt `provider_transform.py:1362` als Formatter; unter Rev 1.2 ist `frontmatter.py:296-298` die primäre Stelle. | Anker in R8 korrigieren, `:1362` als sekundär kennzeichnen. |
| N3-3 | MINOR | Das Dangling-Mention-Zusatzrisiko (Folgezeilen eines umbrochenen Kommentars) fehlt in R8. | Satz in R8 ergänzen. |

## Nicht geprüft (bewusst)

- Wording, Stil, Abschnittsreihenfolge (auftragsgemäß ausgeschlossen).
- Lauffähigkeit der ACs (kein Testlauf; #1461 belegt denselben Tree).
- Die 58 Render-Dateien selbst (gitignored, nur über den Hash-Store bezeugt).

## Verdict

**APPROVED_WITH_NOTES.** Der Rev-1.2-Fix ist technisch korrekt und behebt den
Blocker; die „heilt auch den Projekt-Fall"-Behauptung ist belegt, gilt aber nur
für die v2-Surface. R8 ist belegt und beide Rollen sind heute außerhalb des
aktiven Sets. **Vor dem Approval-Gate** sind N3-1 (Major, ein Satz in AC-19) und
die zwei Minor-Ankerkorrekturen in die Spec zu ziehen.
