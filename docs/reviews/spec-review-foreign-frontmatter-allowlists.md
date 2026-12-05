# Spec-Review — Fremd-Frontmatter-Allowlists für Claude/OpenCode (#1429)

> **Geprüftes Dokument:** `docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md` (Rev. 1.0, Status: Entwurf)
> **Basis:** HEAD `a2cd5ed1` (read-only gemessen)
> **Review-Modus:** Spec-Review (§8) — Pflichtsektionen, Trace-Anker, Approval-Marker, No-Placeholder
> **Verdikt:** **CHANGES_REQUESTED**

## Scope

Geprüft wurden ausschließlich das Spec-Dokument und die darin behaupteten Fakten gegen den
Repo-Stand: Provider-Registry (`config/ai-providers.yaml`), Provider-Entry-Schema
(`schemas/provider-entry.schema.json`), Checker
(`scripts/lib/consistency/foreign_frontmatter_keys.py`), Artifact-Contract
(`scripts/lib/artifact_validate.py`), Testpin
(`tests/test_foreign_frontmatter_key_check.py`) sowie die gerenderten Frontmatter in
`.claude/agents/*.md` und `.opencode/agents/*.md`. Kein Testlauf, keine Edits am Spec.

### Antworten auf die sechs Prüfpunkte

1. **Key-Sets vs. Render:** Claude (11) ist **exakt** die Union der gerenderten Keys — bestätigt
   (`memory` z. B. `validator.md:17`, `permissionMode` `validator.md:18`, `based-on`
   `developer.md:4`). OpenCode: die Renders tragen 7 Keys (name, version, description,
   prompt_mode, generated-from, mode, permissions) — alle in den 12 enthalten, **kein
   gerenderter Key fehlt**. Die 12 enthalten aber 5 nicht gerenderte Keys (model, steps,
   permission, temperature, max_tokens) — und die Herleitung „allowed-fields (11) ∪ prompt_mode"
   ist **faktisch falsch** (siehe F1).
2. **Semantik unverändert:** Ja. Ein zusätzlicher Registry-Schlüssel ändert weder
   `resolve_validate_allowed_keys`/`_file_findings` noch `allowed-fields`/`reject-fields`/
   `surface-version`; `resolve_artifact_contract` liest nur diese (F10).
3. **Testpins:** Beide Pins (`:47-52`, `:78-81`) sind korrekt identifiziert. Die Umstellung auf
   `Continue` ist tragfähig (Provider existiert, `agents_dir: .continue/agents`, kein
   `validate-allowed-keys`). Die #1418-Gemini-Regression (`test_ac1418_4`, `test_clean_render`,
   `test_gemini_*`) bleibt erhalten — keine Schwächung.
4. **ACs falsifizierbar:** Überwiegend ja; **AC-3** ist in der aktuellen Fassung nicht erfüllbar
   (F4), **AC-9** nennt eine falsche erwartete Menge (F2), **AC-7** referenziert eine V0-Baseline,
   die V0 nicht erhebt (F5). AC-7 (Byte-Identität) **hält** inhaltlich, weil nur Check-Daten
   geändert werden und weder `_GOLDEN_CORPUS_SHA256` noch `_FIXTURE_TREES` die Config hashen.
5. **Offene Fragen/Risiken:** Q1–Q3 haben je genau einen Default. R1 (künftige Keys) und R2
   (Doc-Drift) decken die geforderten Risiken ab.
6. **Trace/ID/Scope:** `spec-id` vorhanden, Pflichtsektionen vollständig, keine Platzhalter,
   kein Code-/Schema-Change nötig. Die Dateizahl-Behauptung ist aber mehrdeutig (F6).

## Findings nach Severity

### Major

**F1 — Major — Vollständigkeit/Logik — IC-2: `allowed-fields` ist 16, nicht 11**
`docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md:180-183` gegen
`config/ai-providers.yaml:534-566`.
Behauptet: „12 Keys = `allowed-fields` (11, :534-545) ∪ `prompt_mode`". Tatsächlich umfasst
`allowed-fields` **16** Einträge: die 11 aus `:535-545` plus `prompt_mode`, `subagent`, `hidden`,
`color` (`:558-561`) und `system` (`:566`). `prompt_mode` ist also bereits enthalten, und die
12er-Liste lässt `subagent`/`hidden`/`color`/`system` still fallen. Das widerspricht Ziel 1 /
ADR-1 („genau die gerenderten Keys") **und** der eigenen v1-Abdeckungsbegründung (R3): der
Registry-Kommentar `:562-565` bezeichnet `system` ausdrücklich als legitimen v1-emittierten Key.
Für Konsumenten mit v1-Renders entsteht damit genau das Falsch-Positiv-Risiko, das R3 verhindern
soll.
*Vorschlag:* Entweder die 12er-Liste als bewusste, begründete Teilmenge deklarieren (dann jede
Auslassung, insbesondere `system`, explizit rechtfertigen und die Falsch-Positiv-Grenze in R3
aufnehmen), oder die volle `allowed-fields`-Menge (16) als Basis nehmen. Arithmetik und
Datei:Zeilen-Bereich korrigieren.

**F2 — Major — Konsistenz/Testbarkeit — AC-9 nennt die falsche erwartete Menge**
`…-spec.md:283-287` gegen `scripts/lib/artifact_validate.py:126-131`.
AC-9 verlangt für `surface-version: v2` „die unveränderte **11er**-Menge". `resolve_artifact_contract`
liefert für v2 aber die unveränderte **16**-Element-Menge (`set(allowed)` aus `:127-131`). Ein
literal implementierter Test schlägt fehl, obwohl die Semantik korrekt unverändert ist.
*Vorschlag:* Erwartungswert auf die tatsächliche 16er-Menge korrigieren (oder gegen den
Pre-Change-Snapshot vergleichen statt gegen eine Zahl).

**F3 — Major — Umsetzbarkeit — IC-2 nennt einen einfügenden, YAML-korrumpierenden Anker**
`…-spec.md:156-158`.
„direkt nach `allowed-fields` (`:534-545`)" ist innerhalb der 16-elementigen Liste (`:534-566`).
Ein Einfügen nach `:545` zerschneidet die Liste: die Resteinträge `:558-566` würden unter den
neuen Schlüssel rutschen bzw. das YAML brechen.
*Vorschlag:* Anker auf `:566` (`- system`) bzw. auf `reject-fields: []` (`:567`) verschieben.

**F4 — Major — Logik/Scope — AC-3 ist für Gemini nicht erfüllbar und widerspricht den Nicht-Zielen**
`…-spec.md:255-259` gegen `…-spec.md:104-109, 303-304` und `config/ai-providers.yaml:370-373`.
AC-3 fordert für **alle drei** Blöcke (Claude, Opencode, Gemini) einen `# Source:`-Kommentar mit
`http`-URL und ISO-Datum. Der bestehende Gemini-Kommentar enthält aber keine URL
(nur `Source: gemini-cli … agentLoader.ts`, `:371`). Entweder muss Gemini umgeschrieben werden —
was „Gemini unverändert" (`:109`) und die Dateiliste „zwei neue Blöcke" (`:303-304`) verletzt —
oder AC-3 muss auf Claude/Opencode begrenzt werden.
*Vorschlag:* AC-3 explizit auf die zwei neuen Blöcke beschränken; Gemini-Comment-Form als
Bestand außerhalb des Scopes deklarieren.

### Minor

**F5 — Minor — Testbarkeit — AC-7 referenziert eine nicht existierende V0-Baseline**
`…-spec.md:271-277` gegen `…-spec.md:313-327`. AC-7 vergleicht die `--check`-Summary „zur in V0
notierten Baseline"; V0 erhebt nur `--validate` (Schritt 2), keine `--check`-Summary.
*Vorschlag:* V0 um „`sync.py --check`-Summary wörtlich notieren" ergänzen oder die Klausel
streichen (die übrigen AC-7-Assertions — Diff-Ausschluss, unveränderte Fixture-Hashes — tragen
die Byte-Identität bereits).

**F6 — Minor — Scope — AC-12 („genau zwei Dateien") ist mehrdeutig**
`…-spec.md:295-299`. Die Zwei-Datei-Aussage gilt nur, wenn das Spec-Dokument selbst nicht im
selben Diff liegt (der Auftragskontext nennt dagegen „spec + test file"). 
*Vorschlag:* „ohne diese Spec-Datei" explizit aufnehmen oder den Basis-Commit fixieren.

**F7 — Minor — Testbarkeit — AC-3-Kommentarform ≠ IC-1/IC-2-Template**
`…-spec.md:257` gegen `…-spec.md:128-130, 160-164`. IC-1/IC-2 setzen „Source:" mitten in den Satz
mit URL/Datum auf Folgezeilen; AC-3 verlangt einen `# Source:`-Kommentar mit URL und Datum. Ein
naiver Grep-Test ist brittle.
*Vorschlag:* ein kanonisches Kommentar-Template definieren, das AC-3 wörtlich erfüllt, und in
IC-1/IC-2 verwenden.

### Info

**F8 — Info — V0-Schritt 6 ist gegenstandslos** — `schemas/provider-entry.schema.json:85-178`
deklariert `validate-allowed-keys` bereits unter `agentTransform` (mit `additionalProperties:
false`), also ist kein Schema-Change nötig. Der genannte Fallback („Quelle bleibt als
YAML-Kommentar, kein neuer Key") würde den Check faktisch abschalten und das Spec-Ziel aufheben —
entfernen oder umformulieren.

**F9 — Info — Zeilendrift** — Geminis `validate-allowed-keys` steht auf `config:374`, nicht
`:370-373` (`:370-373` ist der Kommentar). Unkritisch dank V0, aber im Spec nachziehen.

**F10 — Info — verifizierte Positiva** — Claude-11 = exakte Render-Union; OpenCode-Renders (7)
vollständig in der 12er-Liste enthalten; keine `frontmatter_keep_fields` für Claude/OpenCode →
`_keep_findings` bleibt leer; `_GOLDEN_CORPUS_SHA256` (`tests/test_project_context_injection_render.py:953-957`)
und `_FIXTURE_TREES` hashen die Registry nicht → AC-7 hält bei reiner Config-Änderung; Checker,
`resolve_*` und `allowed-fields`/`reject-fields`/`surface-version` bleiben unberührt (Issue-AC4).

## Spec-Template-Checks (§8)

| Check | Status |
|---|---|
| Pflichtsektionen (Interface Contracts, Acceptance Criteria, Datenfluss, Problem/Ziel/Nicht-Ziele, Offene Fragen + Risiken) | vorhanden |
| Trace-Anker `spec-id: SPEC-foreign-frontmatter-allowlists-2026-12-05` | vorhanden |
| Approval-Marker `Status: Entwurf` | vorhanden, konsistent |
| No-Placeholder | keine `TODO`/`TBD`/`{{…}}` in Pflichtsektionen |
| Falsifizierbarkeit / Konsistenz | **verletzt** durch F1–F4 |

## Verdikt

**CHANGES_REQUESTED** — Die Grundarchitektur ist tragfähig (additive, check-only Registry-Daten,
kein Code-/Schema-Change, Byte-Identität hält), aber vier major Findings blockieren:
die falsche `allowed-fields`-Herleitung samt falscher AC-2/IC-2/AC-9-Mengen (F1/F2), der
YAML-korrumpierende Einfügeanker (F3) und die unerfüllbare bzw. widersprüchliche AC-3 (F4).
Nach Korrektur von F1–F4 (F5–F7 optional, aber empfohlen) ist ein APPROVED im nächsten Lauf
realistisch. Kein `requirements`-Handoff; bei APPROVED schreitet die Pipeline
`quality_pipelines.concept-driven-dev` zu `plan` fort.

---

# Re-Review Runde 2 — Rev. 1.1 (2026-12-05)

> **Geprüft:** Deltas F1–F9 gegen den Repo-Stand (HEAD `a2cd5ed1`, read-only).
> **Verdikt:** **APPROVED**

## Delta-Prüfung

| Finding | Status | Beleg |
|---|---|---|
| **F1** Opencode = 16er-`allowed-fields` | **behoben** | IC-2 (`:183-199`) und AC-2 (`:277-281`) listen exakt die 16 Registry-Einträge (`config/ai-providers.yaml:535-545,558-561,566`), gleiche Reihenfolge/Menge. Aktuelle Renders tragen 7 Keys — alle ⊂ 16 → kein Falsch-Positiv. |
| **F2** AC-9 = unveränderte 16er-Menge | **behoben** | `:313-318`; deckt sich mit `artifact_validate.py:126-131` (`set(allowed)`). |
| **F3** Einfügeanker | **behoben** | `:172-176` und YAML-Snippet `:178-201`: nach `- system` (`:566`), vor `reject-fields: []` (`:567`). |
| **F4** AC-3 nur neue Blöcke | **behoben** | `:282-289`: ausschließlich Claude/Opencode; Gemini `:370-373`/`:374` explizit ausgenommen. |
| **F5** V0-Baseline | **behoben** | V0-Schritt 3 (`:349-350`) erhebt die `--check`-Summary; Format `action(s) | unchanged | skipped | warning(s)` stimmt mit `scripts/lib/log.py:175-179` überein. |
| **F6** Zwei-Datei-Diff | **behoben** | AC-12 (`:326-331`) schließt „diese Spec-Datei" und `schemas/provider-entry.schema.json` aus. |
| **F7** Kanonisches Source-Template | **behoben** | `:155-165`; IC-1 (`:134-135`) und IC-2 (`:181-182`) folgen dem Template wörtlich. |
| **F8** Schema-Blessing statt Fallback | **behoben** | V0-Schritt 7 (`:359-361`); `schemas/provider-entry.schema.json:171-178` deklariert den Key bereits. |
| **F9** Gemini-Zeilenpräzision | **behoben** | `:287` nennt Kommentar `:370-373`, Key `:374` — korrekt. |

Zusätzlich bestätigt: Claude-11-Set unverändert (IC-1 `:136-147`, AC-1 `:272-276`, deckungsgleich
mit der Render-Union); beide Testpins unverändert in IC-4 (`:233-241`) und AC-11; Datenfluss
(`:249-251`), Q3 („27 Einzelzeilen" = 11+16) und ADR-1/ADR-2 auf 16 konsistent.

## Restfindings (nicht blockierend)

**R2-1 — Minor — Ziel-1-Wortlaut vs. OpenCode-Superset** (`:94-97`): „genau die Keys, die der
Renderer … erzeugt" gilt für Claude (11 = Render-Union), nicht für OpenCode (16 ⊃ 7 Renders).
ADR-1 (`:414`) löst die Absicht korrekt auf; die Zielzeile sollte die Asymmetrie explizit nennen
(Claude = exakt, OpenCode = `allowed-fields`-Superset).

**R2-2 — Minor — stale V0-Querverweis in R2** (`:370`): „V0-Schritt 5" ist nach dem Einfügen des
neuen Schritts 3 der Doc-URL-Schritt 6 (`:357-358`). Rein redaktionell.

**R2-3 — Info — Snippet-Platzhalter** (`:180`): `# ... 16 bestehende Einträge …` ist illustrativ
und darf nicht wörtlich in die Registry übernommen werden.

## Verdikt Runde 2

**APPROVED** — Alle vier Major-Blocker (F1–F4) sowie F5–F9 sind behoben; keine neuen
Widersprüche. Die zwei Minor-Punkte (R2-1, R2-2) sind redaktionell und blockieren nicht.
Pipeline `quality_pipelines.concept-driven-dev` kann zu `plan` fortschreiten.
