# Cross-Cutting-Findings #778 — Rest-Scope (F-2/F-3/F-4/F-5) — Spec

> Status: APPROVED (2026-12-15) — Freigabe durch den User (Mandat 2026-12-15: #778 vollständig umsetzen).
> **Issue:** #778 (offen; Dispositionen im APPROVED-Konzept vom 2026-11-22, Commit `9fa3815`)
> **Verwandt:** #1014 (Per-Role-Evidenz-Rollout, offen), #885 (Framework-Konformitäts-Audit, offen),
> #1510 / `docs/specs/2026-12-09-spec-plan-paths-1510-spec.md` (APPROVED, Plan-Ablage),
> #1314 (Doku-Index-Politik), #773/#774 (Review-Fleet/Review-Rules-Vorarbeit), #676 (unabhängig)
> **Basis:** `agent-meta` `v2.0.0-beta.17` (`README.md:3`); Arbeitsbaum-Stand 2026-12-13,
> alle Zeilenanker in dieser Spec gegen den Arbeitsbaum selbst geprüft
> **Design-Basis (bindend):** `docs/concepts/cross-cutting-findings-778.md` — APPROVED 2026-11-22,
> Dispositionen F-1 „umsetzen — bereits implementiert", F-2/F-3/F-4/F-5 „abspalten", F-6 „verwerfen"
> **Klassifikation:** **XL (>20 Dateien) → Architectural**; Dateischätzung **≈ 81** (gemessen,
> Korrektur der Triage-Schätzung 31–35 — siehe §„Slice-Größen-Korrektur"); **kein vorgelagertes
> Systemdesign nötig**, weil das APPROVED-Konzept die Systementscheidungen (D3/D4/D5/D7) bereits trifft
> **Trace-Anker:** `spec-id: SPEC-cross-cutting-778-rest`

## Problem

Issue #778 sammelt sechs querschnittliche Befunde an den generischen Rollen-Templates, ohne
Umsetzungsbeschluss. Das APPROVED-Konzept `docs/concepts/cross-cutting-findings-778.md` hat je Befund
genau eine Disposition festgelegt. Diese Spec formuliert **ausschließlich den abgespaltenen Rest**
aus — sie bewertet die Dispositionen nicht neu.

| Finding | Disposition (Konzept §2) | Rest-Scope dieser Spec |
|---|---|---|
| F-1 Referenzstandard-Feld | umsetzen — **bereits implementiert** | **keiner** (nicht neu bauen) |
| F-2 Boundary-Platzierung | abspalten | Routing-Zeiger aus Templates entfernen, zentral verankern, Guard schärfen (S3) |
| F-3 Review-Rule-IDs + Evidenzpflicht | abspalten | 4 fehlende Domänen + `standard_ref`-Normalisierung + ID-Mismatch (S1, S2) |
| F-4 MCP-/Tool-Bedarf | abspalten | Doku-Deliverable mit vier Item-Entscheidungen (S5) |
| F-5 Review-Methodik/Provenienz | abspalten | Provenienz-Artefakt je Rolle (S4) |
| F-6 `provider-expert`/`intern-developer` | verwerfen | **keiner** (nicht anfassen) |

### Belegter Ist-Stand (gemessen 2026-12-13)

**F-1 — umgesetzt, kein Rest:** `scripts/lib/frontmatter.py:42` (`REFERENCE_STANDARDS_FIELD`),
`:568` (`parse_reference_standards`), `:48` (`FRONTMATTER_QUIET_STRIP_FIELDS`);
`scripts/lib/consistency/reference_standards.py:50` (`check_reference_standards`);
`scripts/consistency-check.py:79` (Import), `:258` (Aufruf je Agent-Datei);
`config/project-config.schema.json:1086,1091` (`frontmatter-strip-fields`, Default
`reference_standards`); Tests `tests/test_consistency_reference_standards.py`,
`tests/test_reference_standards_strip.py`, `tests/test_reference_standards_documented.py`;
Spec `docs/specs/2026-09-15-reference-standards-design.md` (APPROVED).

**F-6 — verworfen, bereits umgesetzt:** `config/role-defaults.yaml:1940-1952` (`provider-expert`
mit `addressability: name_only` + `name_only_reason`, Zeile `:1948-1949`);
`config/role-defaults.yaml:99-111` (`intern-developer`, `:107-108`);
`agents/1-generic/intern-developer.md:20`.

**F-3 — Vorarbeit vorhanden:** sechs Domänen-Dateien `config/review-rules/{ai,backend,database,
frontend,security,ui}.yaml`; Evidenzpflicht in `frontend-reviewer.md:25,50,93,95`,
`backend-reviewer.md:25,50,90,92`, `database-reviewer.md:25,51,99,101`,
`ui-reviewer.md:25,50,89,91`, `security-auditor.md:34,159,196`.

**F-2 — Guard existiert, aber mit Ausnahmen:** `tests/test_no_role_routes_in_templates.py` prüft
bereits rollenbasierte Routing-Zeiger (`classify_line`, `:409-468`; `find_findings`, `:649-651`;
`new_findings`, `:649`). Er lässt aber genau die kritischen Formen durch:
`_REFERENCE_PREFIX = "**Delegation (reference only):**"` (`:162`, Exemption `D-REFERENCE`, `:443-444`),
`"reference only"` in `_BOUNDARY_LABEL_RE` (`:115-119`), `**Boundary:**`/`**Scope:**` in
`_BOUNDARY_PREFIXES` (`:164`), Arrow-Listen unter Boundary-Labels (`test_list_arrow_under_out_of_scope_label_is_allowed`, `:1042`).
`ROUTE_RATCHET` ist leer (`:180`). Im **Consistency-Lauf** (`scripts/`) gibt es dazu **nichts** —
`grep review-rules|routing` über `scripts/` liefert 0 Treffer für diesen Guard.

### Gemessene Mengen (statt Triage-Schätzung)

| Größe | Messung 2026-12-13 | Fundstelle |
|---|---|---|
| Templates mit `**Delegation (reference only):**` | **34** | `grep -c` über `agents/1-generic/*.md`, Liste in S3 |
| Templates mit `**Boundary:**`-Zeile | **20** | dito; nur 4 davon mit `→`-Zeiger (`validator.md:105`, `tester.md:97`, `data-engineer.md:28`, `product-manager.md:23`) |
| Pfeil-Zeiger auf einen Rollen-Key (roh, Backticks optional) | **161** Zeilen | inkl. Nicht-Rollen-Arrows (z. B. `database-engineer.md:80`, `export-manager.md:81`) |
| `## Boundary to`-Sektionen | **2** | `requirements.md:75`, `planner.md:94` |
| `**Not your job:**`-Zeilen mit Rollen-Pfeil | **3** | `concept-specifier.md:105`, `concept-reviewer.md:138`, `concept-architect.md:107` |

**Folge:** F-2 ist **nicht** ein 8-Dateien-Aufrag, sondern ~53 Templates. Die 8 in der Triage
genannten Dateien sind die *Evidenzstichprobe* des Konzepts, nicht der Umfang (Konzept §3 F-2
verweist auf D3 „alle 80 Rollen, vollständig" und WP2-AC3 „grep-basierter Vollcheck").

### Rest-Scope-Details je Finding

**F-3-Lücken (gemessen):**

- Kein `rule_id`/`review-rules`-Bezug in `code-reviewer.md`, `concept-reviewer.md`,
  `accessibility-specialist.md`, `dependency-auditor.md` (0 Treffer; `grep` über `agents/1-generic`).
- Kein `<rules-index>`-Block in diesen vier Templates (Fleet hat ihn: `frontend-reviewer.md:22-38`).
- ID-Mismatch: `ai-security-guardian.md:71` zitiert `AIS-0x` „from rules index", die eigene Tabelle
  `:52-57` definiert `AIS-01`…`AIS-06`; `config/review-rules/ai.yaml:25-100` definiert
  ausschließlich `AI-01`…`AI-08`.
- Unvollständige Regel-Objekte: `frontend.yaml:47-50` (FE-07), `backend.yaml:54-57` (BE-07),
  `database.yaml:47-50` (DB-07) haben **kein** `blocking` und **kein** `claim_type` — alle anderen
  Regeln derselben Dateien haben beide.
- `standard_ref` ist uneinheitlich: `security.yaml:17` (`OWASP-A03;CWE-89;…`, Semikolon-String),
  `ui.yaml:44` (`"WCAG@2.2#3.2.4"`, D2-Grammatik), `frontend.yaml:46` (`CWE-798`, Einzelwert),
  `ai.yaml:58` (`OWASP-LLM01`), sonst leerer Skalar.
- Kein Test/Check für Rule-ID-Eindeutigkeit über alle Dateien (`scripts/` 0 Treffer;
  `tests/test_review_fleet.py:70-80` prüft nur 5 Fleet-Rollen gegen ihre eigene Datei).

**F-4/F-5:** kein Doku-Artefakt vorhanden; F-4 nur als Plan-Notiz
(`docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md:366-375`, D5) und F-5 nur als
D7-Notiz (`:386-389`). Ein separates MCP-Design-Issue ist im Repo nicht belegt (Konzept §5).

## Ziel

1. **F-2 — eine Routing-Wahrheit:** kein Template dupliziert `config/role-defaults.yaml`
   (`routing`, `handoff`) oder `agents/1-generic/orchestrator.md` (Routing/Eskalation). Jedes
   betroffene Template trägt höchstens **eine** kanonische Zeigerzeile auf die zentrale Quelle;
   Verhaltens-Selbstbeschränkungen (`does NOT`, `never`) bleiben.
2. **F-2 — Guard ohne Schlupfloch:** die Ausnahmen `D-REFERENCE`, `reference only`,
   `**Boundary:**`/`**Scope:**`-Zeilenexemption und Arrow-Listen unter Boundary-Labels entfallen;
   `ROUTE_RATCHET` bleibt leer; der Guard bleibt **single source** (kein zweiter Check in `scripts/`).
3. **F-3 — vollständige Review-Fleet:** vier neue Domänen-Indizes (`code`, `concept`,
   `accessibility`, `dependency`) mit `id: <DOMAIN>-NN`; die vier Rollen zitieren daraus und
   belegen jedes Finding mit `rule_id` + `file:line` + Snippet.
4. **F-3 — einheitliches Regel-Schema:** alle zehn Dateien validieren gegen ein dokumentiertes
   Schema (`id`, `title`, `severity_hint`, `blocking`, `claim_type`, `standard_ref` als Liste im
   D2-Format); Rule-IDs sind über alle Dateien eindeutig.
5. **F-3 — ein ID-Raum:** der `AIS-`-Phantom-Raum verschwindet; die sechs Guardian-Regeln werden
   als `AI-09`…`AI-14` in `ai.yaml` geführt und im Template zitiert.
6. **F-4 — Entscheidung dokumentiert:** ein Doku-Artefakt hält für alle vier Items fest:
   kein neuer MCP-Server, welcher manuelle Pfad gilt, welches Follow-up-Issue offen ist.
7. **F-5 — Provenienz offengelegt:** ein Doku-Artefakt nennt je Review-/Audit-Rolle die
   Literatur-/Standard-Anker, die Quelle-Klasse (interner Literatur-Index vs. verifizierter
   Online-Standard) und den Prüfstatus.
8. **Regressionsschutz:** Block-Budget (`tests/test_context_compact_mode.py:607-644`, ≤ 224),
   Contract-Ratchet (`tests/test_contract_labels.py:114-182`), Version-Bump-Pflicht
   (`scripts/lib/consistency/frontmatter.py:49-56`), 1510-Pins (`tests/test_spec_plan_locations.py:360-377`),
   Rebaseline (`scripts/rebaseline.py`) bleiben grün.

## Nicht-Ziele

- **F-1 nicht neu bauen:** keine Änderung an `REFERENCE_STANDARDS_FIELD`,
  `check_reference_standards`, der D2-Grammatik `"<STANDARD>[@<version>][#<section>]"` oder am
  Schema-Default `reference_standards` in `frontmatter-strip-fields`.
- **F-6 nicht anfassen:** `provider-expert` und `intern-developer` bleiben byte-gleich.
- **Keine Änderung an `agents/1-generic/orchestrator.md`** (Routing-Zentrale, `:78`, `:104-120`)
  und keine an `config/role-defaults.yaml`-`routing`-Blöcken; `handoff`-Deklarationen bleiben
  inhaltlich unverändert (nur Kommentarzeile in IC-8).
- **Kein neues Schema-Feld** in `config/role-defaults.yaml` oder `config/project-config.schema.json`;
  kein neuer Platzhalter.
- **Keine neuen Agenten-Rollen** und keine Rollen-Löschung; der Rollen-Satz bleibt unverändert
  (Block-Budget-Ratchet hängt daran).
- **Kein zweiter Guard in `scripts/`:** keine neue Datei unter `scripts/lib/consistency/`; der
  bestehende Test-Guard bleibt die einzige Implementierung (D2).
- **Keine Issue-Administration:** #1014/#885 werden nicht geschlossen, zusammengelegt oder
  kommentiert (das ist `main_chat`/`feedback`).
- **Keine Umsetzung durch diese Spec.**

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Alle ICs sind **Text-, YAML- und Test-Kontrakte**; neuer Python-Code entsteht nur dort, wo es
ausdrücklich steht (IC-7 Test-Funktionen).

### IC-1: Template-Text-Kontrakt (F-2) — erlaubte vs. verbotene Formen

**Verboten** in `agents/1-generic/*.md`, `agents/2-platform/*.md`, `rules/**/*.md`,
`snippets/**/*.md` (Scope des Guards, `tests/test_no_role_routes_in_templates.py:71-77`):

1. `**Delegation (reference only):**` — Block oder Zeile (ersatzlos zu entfernen).
2. Ein Pfeil auf einen Rollen-Key (`→ <role>` bzw. `-> <role>`, Backticks optional), wenn
   `<role>` ein Key aus `config/role-defaults.yaml` (`roles:`) ist — unabhängig von
   `**Boundary:**`, `**Scope:**`, `**Not your job:**` oder `Out of scope`-Label
   (Exemptionen entfallen, IC-2).
3. Eine `## Boundary to`-Überschrift sowie jede Sektion, deren einziger Zweck die Nennung von
   Dispatch-Zielen ist.
4. Imperative Handoff-Sätze mit Rollenziel (`hand off to`, `hand back to`, `route to`,
   `delegate to`, `weiterleiten an`, … — `config/active-set-references.yaml:14-29`).

**Erlaubt** (und ausdrücklich gewollt):

1. **Negativ-Selbstbeschränkung** ohne Pfeil, z. B. `**Boundary:** you do NOT replace the
   security audit (OWASP Top 10, injection, auth).` — Rollennamen in Klammern ohne
   Dispatch-Semantik sind zulässig.
2. **Genau eine kanonische Zeigerzeile** je Template, byte-identisch:
   ```
   **Handoff:** declared centrally in `config/role-defaults.yaml` (`handoff`) — do not restate targets here.
   ```
3. **D-CONDITIONAL:** eine Rollennennung, die nur im positiven Zweig ihres eigenen
   `{{#if ROLE_<TARGET>_ACTIVE}}` steht (Guard-Regel `:47-56`, Tests `:1065-1120`).
4. **Vergleichstabellen** (`## Role and boundary`, `## Unterschied zu <role>`) ohne Pfeile.
5. `agents/1-generic/orchestrator.md` vollständig (`D-ORCHESTRATOR`, `:160`).

**Betroffene Dateien (gemessen, 53 = 34 + 19):**

*Wellen-1-Menge (34 Templates mit `**Delegation (reference only):**`, Block → Zeigerzeile):*
`ai-observability-engineer`, `release`, `database-reviewer`, `ai-security-guardian`,
`incident-responder`, `e2e-tester`, `frontend-component-engineer`, `prompt-governor`,
`refactoring-specialist`, `ui-reviewer`, `ui-ux-designer`, `documenter`, `backend-reviewer`,
`product-manager`, `sre-engineer`, `code-reviewer`, `technical-writer`, `dependency-auditor`,
`llm-evaluator`, `proofreader`, `test-executor`, `database-engineer`, `principal-developer`,
`design-system-architect`, `frontend-reviewer`, `rag-engineer`, `tester`, `accessibility-specialist`,
`app-lifecycle-governor`, `senior-developer`, `security-auditor`, `data-engineer`, `copyeditor`,
`ai-governance-engineer` (alle unter `agents/1-generic/`).

*Wellen-2-Menge (19 Templates, Sonderfälle):*

| Datei:Zeile | Heute | Ziel |
|---|---|---|
| `requirements.md:75-77` | `## Boundary to` + Handoff-Prosa (Zielrolle planner) | Selbstbeschränkung ohne Rollen-/Pfad-Dispatch; der Satz enthält weiter `{{ARTIFACT_PLANS_DIR}}/plan-<YYYY-MM-DD>-<topic>.md` (Pin `tests/test_spec_plan_locations.py:371-377`) |
| `planner.md:94-96` | `## Boundary to` (Zielrolle ideation) | `**Scope:** starts on a concept, REQ, or bug; raw-idea scoping is not repeated here.` (kein Rollenname) |
| `ideation.md:20` | `…hand off in a structured way` | `…and leave the output ready to be formalized.` |
| `se-validator.md:29` | `- Internal inspection needed → delegate to` + Zielrolle | `- Internal inspection is out of scope here; validate black-box behaviour only.` |
| `se-integration-and-test-manager.md:20` | `…and delegate to specialized V&V agents` | `…and coordinate the V&V work of the specialized roles below.` |
| `incident-responder.md:94-95` | zwei Conditional-Rollenzeiger (documenter, developer) | Ziel ohne Rollenzeiger: „delivered as a blameless post-mortem …" / „with root cause + affected module as context" |
| `validator.md:105` | `**Boundary:** code quality →` + Zielrolle | Pfeilfreie Fassung (`code quality is not checked here`) |
| `tester.md:97` | `**Boundary:**` mit zwei Zielrollen (integration tests, system validation) | pfeilfreie Negativform ohne Zielrollen |
| `data-engineer.md:28` | `… → the database owner` | pfeilfreie Negativform |
| `product-manager.md:23` | `… → hand to` + Zielrolle | pfeilfreie Negativform (`a formal traceable requirement is not authored here`) |
| `concept-specifier.md:105,133-136` | `**Not your job:** … →` + Zielrollen | `**Not your job:** …` mit Rollenname in Klammern, ohne Pfeil |
| `concept-reviewer.md:138,173-179` | dito | dito |
| `concept-architect.md:107,135-138` | dito | dito |
| `feedback.md:105`, `meta-feedback.md:107` | Conditional-Rollenzeiger | pfeilfreie Negativform |
| `bug-feature-analyzer.md:82,84` | Tabellenzellen mit Rollenzeiger (developer, feedback) | Tabelle behält Spalte, Zelle ohne Rollenzeiger |
| `ux-researcher.md:102-106`, `privacy-compliance-officer.md:104-109`, `se-requirements.md:108`, `se-senior-developer.md:151` | Rollen-Arrow-Listen | pfeilfreie Negativform bzw. `D-CONDITIONAL` |

- **Regel:** Wortlaut der Ersatzsätze ist **nicht** frei — jede Ersetzung muss (a) den
  Negativ-Selbstbezug erhalten, (b) keinen Rollen-Key als Pfeilziel enthalten, (c) keine
  `{{#if ROLE_*}}`-Semantik verlieren (inaktive Rollen dürfen nicht namentlich auftauchen,
  Guard-Regel `:789-810`).
- **Fehlerpfade:** verbleibender Pfeil oder `**Delegation (reference only):**` → IC-2/AC-1/AC-4 rot;
  verlorene `{{#if}}`-Klausel mit Rollennamen → `test_repo_active_templates_have_no_inactive_mentions`
  (`:789`) rot; entfernte `{{ARTIFACT_PLANS_DIR}}`-Zeile in `requirements.md` → AC-2 rot.

### IC-2: Guard-Kontrakt — `tests/test_no_role_routes_in_templates.py`

Bestehende Signaturen bleiben (Public-API des Guards):

```python
def classify_line(line: str, *, roles: set[str], pipeline_ids: set[str],
                  is_boundary: bool, workflow_file: bool, is_orchestrator: bool = False,
                  handoff_pattern: "re.Pattern[str] | None" = None,
                  block_roles: frozenset = frozenset(),
                  allow_conditional: bool = True) -> list[tuple[str, list[str]]]   # :409
def find_findings(repo_root: Path = REPO_ROOT) -> list[Finding]
def new_findings(repo_root: Path = REPO_ROOT,
                 ratchet: frozenset = ROUTE_RATCHET) -> list[Finding]              # :649
ROUTE_RATCHET: frozenset[str] = frozenset()                                        # :180
```

**Änderungen (Kontrakt):**

1. `_REFERENCE_PREFIX` (`:162`) und die `D-REFERENCE`-Zuweisung (`:443-444`) entfallen.
2. `"reference only"` entfällt aus `_BOUNDARY_LABEL_RE` (`:115-119`);
   `**Boundary:**`/`**Scope:**` entfallen aus `_BOUNDARY_PREFIXES` (`:164`) — es bleibt
   `**Not your job:**`, und auch dieser Prefix deckt **keine** Pfeile mehr
   (Pfeil-Prüfung läuft vor der Zeilen-Exemption).
3. `_ARROW_LIST_RE`-Treffer unter Boundary-Labels sind **Findings**:
   `test_list_arrow_under_out_of_scope_label_is_allowed` (`:1042`) wird zu
   `test_list_arrow_under_out_of_scope_label_is_flagged`.
4. `test_delegation_reference_lines_have_no_dispatch_semantics` (`:859`) wird zu
   `test_no_delegation_reference_blocks_remain` (Assertion: `find_findings()` enthält für
   `T-ROLE-ARROW`/`T-HANDOFF` **keinen** Treffer aus einer `**Delegation (reference only):**`-Zeile,
   weil keine mehr existiert; zusätzlich `grep`-freie Zusicherung über `iter_scope_files()`).
5. Neu (fenced, damit die Backticks unmissverständlich sind):
   ```
   _CENTRAL_POINTER = "**Handoff:** declared centrally in `config/role-defaults.yaml` (`handoff`) — do not restate targets here."
   ```
   dazu `test_central_handoff_pointer_is_byte_identical()` — jede Vorkommnis in `agents/1-generic/*.md`
   ist byte-gleich (kein Templating, keine Rollennamen).
6. Neu: `test_no_imperative_delegate_prose()` — in Scope-Dateien kommt die Zeichenfolge
   `delegate to ` nicht vor, außer in der Selbstbeschränkung `re-delegate to <orchestrator>`
   (die ~20 `**Worker role:**`-Zeilen bleiben damit unangetastet).
7. `config/active-set-references.yaml` bleibt **unverändert** (kein `delegate to` in
   `dispatch_phrases` — es würde die ~20 `re-delegate to`-Selbstbeschränkungen falsch positiv melden).

**Fehlerpfade:** `ROUTE_RATCHET` nicht leer → `test_route_ratchet_only_shrinks` (`:669-674`) rot;
`marker_problems` unbalanciert in einer berührten Datei → `test_repo_conditional_markers_are_well_formed`
(`:1139`) rot; Abweichung von der Zeigerzeile → IC-2.5 rot.

### IC-3: `config/review-rules/<domain>.yaml` — Regel-Schema (F-3b)

Jede Datei:

```yaml
version: 1
domain: <DOMAIN-LOWERCASE>
rules:
  - id: <DOMAIN>-NN            # ^(AI|BE|DB|FE|SEC|UI|CR|CONCEPT|A11Y|DEP)-\d{2}$
    title: <non-empty string>
    severity_hint: critical|high|medium|low
    blocking: true|false
    claim_type: verifiable|judgment
    standard_ref:              # Liste; jede Entry im D2-Format "<STANDARD>[@<version>][#<section>]"
      - CWE-89
    source: <optional string>   # nur ai.yaml nutzt es heute
    asvs_level: <optional string>  # nur security.yaml
```

- **Feldreihenfolge** kanonisch wie oben (Kommentar-Header und `version`/`domain` bleiben).
- **`standard_ref` ist immer eine YAML-Liste.** Leer = `standard_ref: []`. Semikolon-Strings werden
  in Listeneinträge zerlegt (`OWASP-A03;CWE-89;CWE-79` → drei Einträge), Einzelstrings zu
  Ein-Element-Listen (`CWE-798` → `[CWE-798]`), D2-Grammatik bleibt unverändert
  (`"WCAG@2.2#3.2.4"` bleibt ein Eintrag).
- **Pflichtfelder:** `id`, `title`, `severity_hint`, `blocking`, `claim_type`, `standard_ref`.
- **Nicht erlaubt:** zweiter ID-Präfix in derselben Datei; doppelte `id` über alle Dateien;
  `domains`-Feld o. ä.
- **Fehlerpfade:** fehlendes `blocking`/`claim_type` → IC-7-Test rot (heute betroffen: FE-07,
  BE-07, DB-07); `standard_ref` als Skalar → Schema-Test rot; doppelte `id` → Eindeutigkeits-Test rot.

### IC-4: vier neue Domänen-Dateien (F-3a) — Inhalt und ID-Räume

| Datei | Domain | Rolle(n) | Pflicht-Regeln (Quelle im Template) | Mindest-`standard_ref` |
|---|---|---|---|---|
| `config/review-rules/code.yaml` | `code` | `code-reviewer` | `CR-01` Single Responsibility/God-Objects, `CR-02` DRY (≥2 Stellen), `CR-03` KISS/YAGNI, `CR-04` Blast-Radius ohne Analyse (SIGNIFICANT/CRITICAL), `CR-05` Claim ohne Beleg (kein file:line), `CR-06` Rating ohne worst-case-Vorrang | `CR-01`…`CR-06` dürfen leer sein; mind. einer mit Standard (z. B. `ISO/IEC 25010`) |
| `config/review-rules/concept.yaml` | `concept` | `concept-reviewer` | `CONCEPT-01` Vollständigkeit, `-02` Logiklücken, `-03` ungeprüfte Annahmen, `-04` fehlende Alternativen, `-05` Risiken ohne Mitigation, `-06` Machbarkeit, `-07` Konsistenz Ziel↔Ansatz (Spiegel der 7 Dimensionen `concept-reviewer.md:30-38`) | mind. `-01`/`-07` mit Standard (z. B. `ISO/IEC/IEEE 29148`) |
| `config/review-rules/accessibility.yaml` | `accessibility` | `accessibility-specialist` | `A11Y-01`…`A11Y-06` = WCAG-2.2-Delta (`2.5.8`, `2.5.7`, `2.4.11`, `3.2.6`, `3.3.7`, `3.3.8`, `accessibility-specialist.md:64-70`), `A11Y-07` Semantik/Keyboard/Fokus, `A11Y-08` Kontrast, `A11Y-09` ARIA-Praxis (APG) | `A11Y-01`…`-06` je `"WCAG@2.2#<SC>"`; `-09` `"WAI-ARIA@1.2"` |
| `config/review-rules/dependency.yaml` | `dependency` | `dependency-auditor` | `DEP-01` bekannte CVE, `DEP-02` Versions-Drift/EOL, `DEP-03` Lizenzkonflikt, `DEP-04` deprecated/archiviert, `DEP-05` transitive Lücke, `DEP-06` fehlende Provenienz/Supplier (Spiegel `dependency-auditor.md:59-66`) | mind. `-01` `CWE-1104`, `-03` `SPDX (ISO/IEC 5962)` |

- **ID-Räume:** `CR-`, `CONCEPT-`, `A11Y-`, `DEP-` (Konzept §2 F-3 / D4).
- **Inhaltliche Grenze:** keine neuen Literatur-Recherchen; Regeln werden aus dem vorhandenen
  Template-Inhalt abgeleitet (Q2).
- **Fehlerpfade:** Datei ohne `version`/`domain` → Schema-Test rot; Regel ohne Template-Bezug
  (keine Zeile im Rollen-Template, die sie abdeckt) → Review-Befund, kein Testabbruch.

### IC-5: `<rules-index>`-Kontrakt der vier Templates (F-3a)

Struktur exakt wie die Fleet-Vorlage (`frontend-reviewer.md:22-38`):

```
<rules-index>
## Rules index (P3)

If `config/review-rules/<domain>.yaml` exists → load it. Every finding MUST cite a `rule_id`
from that index; findings citing unknown IDs are invalid.

No index file → built-in defaults, cite IDs as-is:

| ID | Rule |
|----|------|
| CR-01 | … |
</rules-index>
```

- **Platzierung:** direkt nach `</persona>`, vor `<workflow>`.
- **Fallback-Tabelle** enthält genau die IDs aus IC-4 (keine zusätzlichen, keine fehlenden) —
  sonst wäre der Fallback eine zweite Wahrheit.
- **Evidenzpflicht** im Finding-Schema jedes der vier Templates (analog
  `database-reviewer.md:51`): `id · severity · file:line · rule_id · confidence · evidence(snippet) · fix`.
- **Output-Contract:** `RESULT`/`FINDINGS` bleiben strukturell unverändert; `MERGE_SCORE` wird
  **nicht** eingeführt (IC-7, D5).
- **Fehlerpfade:** `<rules-index>` fehlt → IC-7-Test rot; ID in der Tabelle, die in der YAML-Datei
  fehlt → Eindeutigkeits-/Konsistenz-Test rot; `MERGE_SCORE` in einem der vier Templates → AC-8 rot.

### IC-6: `AIS-0x` ↔ `AI-NN` — ein ID-Raum (F-3b)

- **Heute:** `ai-security-guardian.md:52-57` (Tabelle `AIS-01`…`AIS-06`), `:71` (`**rule_id:** AIS-0x (from rules index)`).
- **Ziel:** die sechs Guardian-Regeln werden als `AI-09`…`AI-14` an `config/review-rules/ai.yaml`
  **angehängt** (Mapping in dieser Reihenfolge: AIS-01→AI-09 Hallucinated dependencies,
  AIS-02→AI-10 Fabricated IAM actions, AIS-03→AI-11 Insecure AI defaults,
  AIS-04→AI-12 Brittle conditional logic, AIS-05→AI-13 Non-existent API endpoints,
  AIS-06→AI-14 Leaked training-data patterns); `AI-01`…`AI-08` bleiben byte-gleich.
- **Template:** Tabelle `:52-57` zitiert `AI-09`…`AI-14`, `:71` wird
  `**rule_id:** AI-NN (from rules index)`.
- **Grenze:** keine semantische Änderung an `AI-01`…`AI-08`; `source`-Felder der neuen Regeln
  nennen die Guardian-Taxonomie, keine neue Literatur.
- **Fehlerpfade:** verbleibendes `AIS-` in `agents/` → AC-9 rot; `AI-09` doppelt → AC-10 rot.

### IC-7: Test-Kontrakte (F-3a/F-3b)

1. `tests/test_review_fleet.py` — **bestehende Zusicherungen bleiben**:
   `FLEET_ROLES` (5 Rollen, `:15-22`), P1 (`:41-48`), P5 `MERGE_SCORE` (`:51-57`),
   `<rules-index>` (`:60-67`), ID↔Datei (`:70-80`), P4 (`:83-86`), Tier (`:89-96`).
   **Neu:**
   - `RULES_DOMAIN_BY_ROLE: dict[str,str] = {"code-reviewer": "code", "concept-reviewer": "concept",
     "accessibility-specialist": "accessibility", "dependency-auditor": "dependency"}`.
   - `test_domain_rules_index_section()` — für diese vier Rollen: `<rules-index>` vorhanden,
     Datei existiert.
   - `test_domain_rules_indexes_cite_ids_matching_templates()` — jeder im Template genannte
     `<DOMAIN>-NN` existiert in der Datei (Regex erweitert um `CR|CONCEPT|A11Y|DEP`, `\d{2}`).
   - `FLEET_ROLES` wird **nicht** erweitert (D5).
2. `tests/test_review_rules_index.py` (neu):
   - `test_all_indexes_validate_against_schema()` — jedes `config/review-rules/*.yaml` gegen
     `schemas/review-rules.schema.json` (stdlib-Validator, kein `jsonschema`-Import).
   - `test_rule_ids_are_globally_unique()` — alle `id` über alle Dateien.
   - `test_one_prefix_per_file()` — Präfix-Menge je Datei hat genau ein Element und passt zu `domain`.
   - `test_standard_ref_is_list_in_d2_grammar()` — nutzt
     `scripts/lib/consistency/reference_standards.py:35` (`parse_reference_standards_entry`), **ohne**
     deren Semantik zu ändern.
3. **Fehlerpfade:** Test-Import von `parse_reference_standards_entry` schlägt fehl → Test rot mit
   klarer Meldung (kein `skip`); YAML-Ladefehler → Fehlermeldung mit Dateiname.

### IC-8: `config/role-defaults.yaml` — Verankerung ohne neues Feld (F-2)

- `handoff.target_roles`/`handoff.input_contracts` sind die **einzige** deklarierte Handoff-Quelle
  (Beispiele `:16-18` `orchestrator`, `:40-41` `developer`, `:81-82` `junior-developer`,
  `:202-210` `requirements`, `:229-233` `ideation`).
- **Erlaubte Änderung:** genau **ein** Kopfkommentar (nach Zeile 6, vor `roles:`) im Stil der
  bestehenden Kommentare `:1-6`:
  ```
  # Handoff targets are declared HERE (`handoff.target_roles`), not in the agent templates:
  # templates carry at most one pointer line (see tests/test_no_role_routes_in_templates.py).
  ```
- **Nicht erlaubt:** neues Feld, Änderung bestehender `target_roles`, Änderung an `routing`.
- **Prüfung:** `check_handoff_contracts` (`scripts/consistency-check.py:275`) bleibt grün; für die
  vier Rollen aus IC-4/IC-5 wird geprüft, dass `handoff` entweder `target_roles` oder
  `advisory: true` trägt — **ohne** Änderung in diesem Slice (Befund → offene Frage Q7, nicht Fix).
- **Fehlerpfade:** neuer Key → `config_unknown_keys`/Schema-Check rot; geänderte `target_roles` →
  AC-11 rot.

### IC-9: F-4-Deliverable — MCP-/Tool-Bedarfsentscheidung

- **Datei:** `{{ARTIFACT_ANALYSIS_DIR}}/analysis-2026-12-13-mcp-tool-needs-778.md`
  (Default `docs/analysis/`, `kind: analysis`, Namensschema `{kind}-{date}-{slug}.md`,
  `scripts/lib/artifact_locations.py:179-182`).
- **Pflichtabschnitte:**
  1. `## Kontext` — D5-Zitat (`docs/plans/2026-09-12-…:366-375`), Verweis auf #778 F-4, Aussage
     „kein neuer MCP-Server in diesem Batch".
  2. `## Items` — vier Zeilen mit den Spalten `Item | Entscheidung | Manueller Pfad | Folge-Issue`:
     OpenTelemetry GenAI (Observability), RAG/Embedding-Retrieval (über Knowledge-Wiki),
     Confluence/Jira/Notion (`export-manager`, manuell + Idempotenz), LiteLLM/OpenRouter
     (out of scope, späteres Design).
  3. `## Nicht-Entschieden` — was nur ein separates MCP-Design-Issue klären darf
     (Server-Auswahl, Auth, Tool-Domänen, `config/skills-registry.yaml`).
  4. `## Trace` — `spec-id: SPEC-cross-cutting-778-rest`, D5, WP13.
- **Grenze:** keine Änderung an `config/skills-registry.yaml`, kein neuer MCP-Eintrag, keine
  Tool-Domäne.
- **Fehlerpfade:** fehlende Spalte → AC-12 rot; Item ohne Entscheidung → AC-12 rot.

### IC-10: F-5-Provenienz-Artefakt

- **Datei:** `{{ARTIFACT_ANALYSIS_DIR}}/analysis-2026-12-13-review-provenance-778.md`.
- **Tabelle** mit den Spalten
  `Rolle | Domäne/Regeldatei | Literatur-/Standard-Anker | Quellklasse | Prüfstatus`:
  - `Quellklasse` ∈ {`a` = interner Literatur-Index (Chunks/Score, `docs/plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md:12-13`),
    `b` = verifizierter Online-Standard (mit URL/Version)}.
  - `Prüfstatus` ∈ {`übernommen (nicht erneut geprüft)`, `online verifiziert (Datum)`} — exakt die
    Unterscheidung aus D7 (`docs/plans/2026-09-12-…:312,386-389`).
  - **Zeilen (10 Rollen):** `code-reviewer`, `concept-reviewer`, `frontend-reviewer`,
    `backend-reviewer`, `database-reviewer`, `ui-reviewer`, `security-auditor`,
    `ai-security-guardian`, `dependency-auditor`, `accessibility-specialist`.
- **Anker-Spalte** nennt die Werte aus dem `reference_standards`-Frontmatter der Rolle
  (z. B. `accessibility-specialist.md:6-9` → `WCAG 2.2`, `WAI-ARIA 1.2`, `EN 301 549`) — **keine
  neue Semantik** an F-1.
- **Grenze:** kein Code, keine Template-Änderung, keine HTTP-Nachprüfung im Slice.
- **Fehlerpfade:** Rolle ohne Zeile → AC-13 rot; `Prüfstatus` außerhalb der zwei Werte → AC-13 rot.

## Datenfluss

```
Design-Basis (bindend, nicht neu bewerten)
  docs/concepts/cross-cutting-findings-778.md  (APPROVED 2026-11-22)
        │  Dispositionen F-2/F-3/F-4/F-5
        ▼
Zentrale Routing-Wahrheit (F-2, unverändert ausser IC-8-Kommentar)
  config/role-defaults.yaml  →  routing / handoff.target_roles
  agents/1-generic/orchestrator.md:78,104-120  →  Routing/Eskalation
        │
        │  Templates tragen höchstens EINE Zeigerzeile (IC-1.2)
        ▼
Guard (single source, F-2)
  tests/test_no_role_routes_in_templates.py
    classify_line() :409   → iter_scope_files() :247
    find_findings() / new_findings() / ROUTE_RATCHET :180
        │
        ▼
Review-Fleet (F-3)
  config/review-rules/<domain>.yaml   ai backend database frontend security ui
                                   +  code concept accessibility dependency (neu)
        │  id: <DOMAIN>-NN · title · severity_hint · blocking · claim_type · standard_ref[]
        ▼
  agents/1-generic/{code-reviewer,concept-reviewer,accessibility-specialist,
                    dependency-auditor}.md   <rules-index> (Fallback-Tabelle = IC-4-IDs)
        │
        ▼
  tests/test_review_fleet.py · tests/test_review_rules_index.py · schemas/review-rules.schema.json
        │
        ▼
Doku-Deliverables (kein Code)
  docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md      (F-4, IC-9)
  docs/analysis/analysis-2026-12-13-review-provenance-778.md   (F-5, IC-10)
        │
        ▼
Regressions-/Doku-Pfad
  scripts/rebaseline.py            → tests/fixtures/ac01-baseline/hashes.json,
                                     tests/fixtures/slimming-golden/*, standalone/agents/*
  scripts/sync.py --validate · scripts/consistency-check.py · scripts/doc-index-check.py
```

## Optionen (bewertet)

### (a) F-2 — Routing-Zeiger streichen vs. auf zentrale Quelle verlinken vs. Status quo

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(a1) Zeiger ersatzlos streichen** | maximale DRY-Konformität, kleinster Kontext | Rollen verlieren jede Orientierung, wer wann übernimmt; Leser suchen die Routing-Quelle | **abgelehnt** |
| **(a2) Genau eine kanonische Zeigerzeile je Template (IC-1.2)** | D3 wörtlich („Routing-Verweise zeigen auf die zentrale Quelle"); netto **schrumpfen** die Templates (bis 7 Rollenzeilen → 1 Zeile); byte-gleich testbar; keine neuen Rollennamen | ~53 Templates anfassen; neue Zeile in Dateien, die bisher keine hatten | **empfohlen** (D1) |
| **(a3) Status quo (Guard-Ausnahmen behalten)** | null Aufwand, Guard bleibt grün | genau der von D3 verworfene Zustand („Alles in Templates"); Drift bleibt, `reference only` ist eine Dauer-Allowlist | **abgelehnt** |

### (b) F-3 — 4 Einzeldateien vs. eine Datei mit Domänen-Präfixen

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(b1) Vier Dateien `code/concept/accessibility/dependency.yaml`** | D4-Granularität („je Domäne"); Rolle lädt nur ihre Datei; Fleet-Test-Muster `:60-67` passt | vier statt eine Datei; Namens-Mapping Rolle→Datei nötig (`code-reviewer`→`code`) | **empfohlen** (D3) |
| **(b2) Eine Datei `misc.yaml` mit vier Präfixen** | eine Datei weniger | verletzt „eine Domäne pro Datei", macht `test_p3_rules_index_section`-Muster (`domain = role.replace('-reviewer','')`) sinnlos, lädt fremde Regeln | **abgelehnt** |
| **(b3) Mega-Index für alle 10 Domänen** | eine Datei, ein ID-Raum | D4 hat (c) „zentrales Mega-Index-File" ausdrücklich verworfen; Lärm beim Laden je Rolle | **abgelehnt** |

### (c) F-5 — ein Sammelartefakt vs. Pro-Rolle-Abschnitt

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(c1) Ein Sammelartefakt mit Tabelle über 10 Rollen** | ein Ort, vergleichbar, ein Index-Eintrag; kein Block-Budget-Verbrauch | Discoverability nur über Index/Doku | **empfohlen** (D6) |
| **(c2) Pro-Rolle-Abschnitt im jeweiligen Template** | maximale Nähe zur Rolle | +10 Templates im Block-Budget-Pfad, Rede-Splitter über 10 Dateien, widerspricht D7 „Doku, kein Code", blockiert Ratchet | **abgelehnt** |
| **(c3) Zwei Artefakte (Reviewer / Auditoren)** | thematische Trennung | zwei Tabellen, zwei Index-Zeilen, künstliche Grenze (security-auditor ist beides) | **zurückgestellt** |

### (d) F-4 — wo lebt die MCP-Entscheidung

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(d1) `{{ARTIFACT_ANALYSIS_DIR}}` (`docs/analysis`, kind `analysis`)** | Analytische Entscheidung mit Optionen/Status; Matrix deckt es ab; kein Status-Gate nötig | kein APPROVED-Marker wie bei Konzepten | **empfohlen** (D4) |
| **(d2) `{{ARTIFACT_CONCEPTS_DIR}}`** (`docs/concepts`) | Konzept-Klasse hat Status-Marker | ein zweites #778-Konzept neben dem bestehenden; Konzept-Klasse suggeriert Design-Freigabe | **abgelehnt** |
| **(d3) Nur Issue-Text (kein Repo-Artefakt)** | kein Repo-Rauschen | nicht versioniert, nicht prüfbar, nicht indexierbar; D5 verlangt ein Deliverable | **abgelehnt** |

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | F-2: 34 Delegations-Blöcke + 2 Boundary-Sektionen + Arrow-Listen; D3 fordert zentrale Routing-Wahrheit | Option (a2): Blocks ersatzlos, je Template **eine** byte-identische Zeigerzeile; Verhaltens-Selbstbeschränkungen bleiben; Guard-Ausnahmen `D-REFERENCE`/`reference only`/`**Boundary:**` entfallen | ~53 Templates; Templates schrumpfen netto; `ROUTE_RATCHET` bleibt leer; Rollen bleiben handlungsfähig über `role-defaults`/`orchestrator` |
| **D2** | Guard existiert als Test, nicht als `consistency/`-Modul | Kein zweites Guard-Modul in `scripts/`; der Test bleibt single source; keine Änderung an `config/active-set-references.yaml` | Ein Implementierungsort; `consistency-check` meldet Routing-Zeiger weiterhin nicht (bewusst, in Q1 dokumentiert); `delegate to`-Prosa wird über IC-2.6 gepinnt statt über `dispatch_phrases` |
| **D3** | F-3: vier fehlende Domänen; D4 verlangt „je Domäne" | Option (b1): vier Einzeldateien mit einem Präfix je Datei; `code-reviewer`→`code`, `concept-reviewer`→`concept`, `accessibility-specialist`→`accessibility`, `dependency-auditor`→`dependency` | Rolle→Datei-Mapping muss im Test stehen (Fleet-Muster `:60-67` funktioniert für `-reviewer`-Namen nicht 1:1) |
| **D4** | F-4 braucht ein Deliverable, D5 verlangt Doku statt Infrastruktur | Option (d1): `docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md`, `kind: analysis` | Ein neues Dokument + eine `docs/INDEX.md`-Zeile; kein `skills-registry`-Eintrag; Folge-Issue bleibt extern |
| **D5** | Vier Rollen sind keine Fleet-Rollen (kein `MERGE_SCORE`) | `FLEET_ROLES` (`tests/test_review_fleet.py:15-22`) bleibt bei 5; neue Zusicherungen laufen über `RULES_DOMAIN_BY_ROLE`; kein `MERGE_SCORE` in den vier Templates | Fleet-P1/P5-Pins bleiben unverändert grün; keine Angleichung der Output-Contracts (kein versteckter Scope) |
| **D6** | F-5: Sammel- vs. Pro-Rolle-Artefakt | Option (c1): ein Sammelartefakt mit 10-Zeilen-Tabelle im `docs/analysis`-Baum | Kein Template-Zuwachs; Block-Budget unberührt; Provenienz ist an einem Ort prüfbar |
| **D-778-1** | Konzept §5: Ort des Folgeplans unentschieden (Phase-H-Folgeplan vs. Loop-Rubrik) | **Der Folgeplan liegt unter `{{ARTIFACT_PLANS_DIR}}` (= `docs/plans/`)** als `plan-2026-12-13-cross-cutting-778-rest.md`; er referenziert `spec-id: SPEC-cross-cutting-778-rest` | Begründung: `docs/specs/2026-12-09-spec-plan-paths-1510-spec.md` (APPROVED, AC-6/IC-5) setzt `{{ARTIFACT_PLANS_DIR}}` als **einzige** Plan-Ablage durch, und die Loop-Rubrik (`docs/plans/2026-11-14-agent-improvement-loop-plan.md`) ist **DRAFT** (`:4` `status: DRAFT`, `:17` „Status: **DRAFT**") mit Platzhalter-Spec (`:37`) — keine belastbare Ablage. Die Roadmap-Zuordnung zu Batch 6.2–6.10 (`docs/plans/2026-11-15-master-roadmap.md:61,223`) und die Audit-Empfehlung (`docs/analysis/2026-11-15-fable-framework-settings-audit.md:159,233`) bleiben als Verweis bestehen, ohne die Ablage zu bestimmen. Konsequenz: kein `docs/superpowers/plans`-Artefakt, keine Plan-Seite unter `knowledge/wiki/plans/`, keine Änderung an der Loop-Rubrik |
| **D7** | F-3b: `standard_ref` ist heute drei Formen (Semikolon-String, D2-String, leerer Skalar) | `standard_ref` wird **überall** YAML-Liste im D2-Format (leer = `[]`); Feldreihenfolge kanonisch; FE-07/BE-07/DB-07 erhalten `blocking`+`claim_type` | Einheitlicher Parser-Pfad; Schema-Datei dokumentiert es; F-1-Grammatik bleibt unverändert (keine Semantik-Änderung) |

## Umsetzungs-Schnitt (S1–S5 + Slice-Größen-Korrektur)

**Slice-Größen-Korrektur (gemessen):** Die Triage-Schätzung „Gesamtrest 31–35" gilt nur, wenn F-2
auf die 8 Evidenzdateien begrenzt würde. D3/WP2-AC3 verlangen die Bereinigung **aller**
Rollen-Templates; gemessen sind es 34 Delegations-Blöcke + 19 Sonderfälle. Damit ist der Rest
**≈ 81 Dateien** (statt 31–35) — die Klassifikation **XL/Architectural** bleibt, die Begründung
wird stärker, nicht schwächer.

**S1 — F-3a: vier Domänen-Indizes + vier Templates + Fleet-Test · 9 Dateien · Klasse L**
`config/review-rules/code.yaml`, `config/review-rules/concept.yaml`,
`config/review-rules/accessibility.yaml`, `config/review-rules/dependency.yaml` (IC-4);
`agents/1-generic/code-reviewer.md`, `concept-reviewer.md`, `accessibility-specialist.md`,
`dependency-auditor.md` (IC-5, inkl. Version-Bump);
`tests/test_review_fleet.py` (IC-7.1).

**S2 — F-3b: Schema + Normalisierung + ID-Raum · 9 Dateien · Klasse M**
`config/review-rules/{ai,backend,database,frontend,security,ui}.yaml` (IC-3/D7),
`agents/1-generic/ai-security-guardian.md` (IC-6),
`schemas/review-rules.schema.json` (neu, IC-3), `tests/test_review_rules_index.py` (neu, IC-7.2).
Reihenfolge: nach S1 (S1 legt die Listen-Form an, S2 normalisiert die Bestandsdateien).

**S3 — F-2: Routing-Zeiger entfernen + Guard schärfen · ~53 Templates + Guard + Fixtures · Klasse XL (2 Wellen à L)**
Welle 1 (34 Templates, IC-1 „Wellen-1-Menge"): Delegations-Block → Zeigerzeile.
Welle 2 (19 Templates, IC-1 „Wellen-2-Menge") + `tests/test_no_role_routes_in_templates.py` (IC-2) +
`config/role-defaults.yaml` (IC-8, Kommentarzeile) + Rebaseline-Fixtures
(`tests/fixtures/ac01-baseline/hashes.json`, `tests/fixtures/slimming-golden/*`, `standalone/agents/*`
— regeneriert, nicht hand-editiert). Überlappung: `concept-reviewer.md`, `code-reviewer.md`,
`accessibility-specialist.md`, `dependency-auditor.md`, `ai-security-guardian.md`, `tester.md`,
`security-auditor.md`, `backend-reviewer.md`, `database-reviewer.md`, `ui-reviewer.md`,
`frontend-reviewer.md`, `technical-writer.md`, `documenter.md` sind **auch** in S1/S2 → S3 startet
nach S1+S2 (kein Parallel-PR auf denselben Templates).

**S4 — F-5: Provenienz-Artefakt · 2 Dateien · Klasse S**
`docs/analysis/analysis-2026-12-13-review-provenance-778.md` (IC-10) + `docs/INDEX.md`-Zeile.

**S5 — F-4: MCP-/Tool-Bedarfsentscheidung · 2 Dateien · Klasse S**
`docs/analysis/analysis-2026-12-13-mcp-tool-needs-778.md` (IC-9) + `docs/INDEX.md`-Zeile
(zusätzlich die Index-Zeile dieser Spec selbst).

**Gesamt:** ≈ 81 Dateien inkl. generierter Fixtures; S1/S2/S4/S5 parallelisierbar untereinander,
S3 nach S1+S2. Jeder Slice eigenes PR; S3 in zwei Commits (Welle 1/2) im selben PR.

## Acceptance Criteria (nummeriert, testbar)

Jedes AC nennt den Interface Contract, den es beobachtet (Pflicht: jedes AC mappt auf mindestens
einen IC).

1. **AC-1 (IC-1/IC-2, keine Delegations-Blöcke):** *Given* `agents/**`, `rules/**`, `snippets/**`,
   *when* über den Guard-Scope gesucht wird, *then* ist `**Delegation (reference only):**` 0×
   vorhanden. Prüfung: `grep -rn "Delegation (reference only)" agents/ rules/ snippets/` → 0.
2. **AC-2 (IC-1, requirements ohne Boundary, 1510-Pin hält):** *Given* `requirements.md`,
   *when* geprüft wird, *then* existiert kein `## Boundary to`, und die Zeile mit
   `{{ARTIFACT_PLANS_DIR}}/plan-` existiert weiter.
   Prüfung: `python3 -m pytest tests/test_spec_plan_locations.py -q` grün (Pins `:360-377`).
3. **AC-3 (IC-1, planner unverändert gepinnt):** *Given* `planner.md`, *when* gerendert,
   *then* ist `**Persisted to:** docs/plans/plan-<YYYY-MM-DD>-<topic>.md` byte-gleich
   (`tests/test_spec_plan_locations.py:360-368`). Prüfung: derselbe Testlauf wie AC-2.
4. **AC-4 (IC-2, Guard ohne Schlupfloch):** *Given* den Repo-Stand, *when*
   `python3 -m pytest tests/test_no_role_routes_in_templates.py -q` läuft, *then* sind
   `test_no_uncovered_role_routes_in_templates` (`:662`) und `test_route_ratchet_only_shrinks`
   (`:669`) grün, `ROUTE_RATCHET` ist leer (`:180`), und die invertierten Fixtures
   (`test_list_arrow_under_out_of_scope_label_is_flagged`) melden einen Fund.
5. **AC-5 (IC-2.6, keine imperative Delegations-Prosa):** *Given* den Guard-Scope, *when*
   `grep -rn "delegate to " agents/ rules/ snippets/` läuft, *then* sind 0 Treffer außer
   `re-delegate to`. Prüfung: `test_no_imperative_delegate_prose` grün.
6. **AC-6 (IC-2.5, Zeigerzeile byte-gleich):** *Given* eine berührte Template-Datei, *when* sie
   die Zeigerzeile trägt, *then* ist sie byte-identisch zur Konstante `_CENTRAL_POINTER`.
   Prüfung: `test_central_handoff_pointer_is_byte_identical` grün.
7. **AC-7 (IC-3/IC-7.2, Schema vollständig):** *Given* `config/review-rules/*.yaml`,
   *when* `tests/test_review_rules_index.py` läuft, *then* hat jede Regel `id`, `title`,
   `severity_hint`, `blocking`, `claim_type`, `standard_ref` (Liste); FE-07, BE-07, DB-07 sind
   nachweislich nachgezogen; alle Entries parsen mit `parse_reference_standards_entry`.
8. **AC-8 (IC-4/IC-5, vier Domänen vollständig):** *Given* die vier neuen Dateien und Templates,
   *when* geprüft wird, *then* existiert je Rolle ein `<rules-index>`, die Fallback-Tabelle nennt
   genau die IDs der Datei, jedes Finding-Schema enthält `rule_id` + `evidence(snippet)`, und
   `MERGE_SCORE` kommt in keiner der vier Dateien vor.
9. **AC-9 (IC-6, ein ID-Raum):** *Given* `agents/1-generic/ai-security-guardian.md` und
   `config/review-rules/ai.yaml`, *when* gesucht wird, *then* ist `AIS-` 0× vorhanden,
   `AI-09`…`AI-14` existieren in `ai.yaml`, und `AI-01`…`AI-08` sind byte-gleich.
10. **AC-10 (IC-7, Fleet-Test unverändert grün + Eindeutigkeit):** *Given* beide Testmodule,
    *when* sie laufen, *then* sind `FLEET_ROLES` (5 Rollen, `:15-22`) und die P1/P5/P4-Zusicherungen
    unverändert, `RULES_DOMAIN_BY_ROLE` deckt die vier Rollen, und alle `id` sind global eindeutig.
11. **AC-11 (IC-8, zentrale Verankerung):** *Given* `config/role-defaults.yaml`,
    *when* diffed, *then* ist die Änderung auf Kommentarzeilen beschränkt; kein `target_roles`-Wert
    geändert; `agents/1-generic/orchestrator.md` ist byte-gleich.
12. **AC-12 (IC-9, F-4-Deliverable):** *Given* das Analyse-Dokument, *when* geprüft wird,
    *then* enthält die Item-Tabelle genau vier Zeilen mit den Spalten
    `Item | Entscheidung | Manueller Pfad | Folge-Issue`, jede Entscheidung lautet „kein neuer
    MCP-Server in diesem Batch", und `config/skills-registry.yaml` ist unverändert.
13. **AC-13 (IC-10, F-5-Provenienz):** *Given* das Provenienz-Dokument, *when* geprüft wird,
    *then* hat die Tabelle 10 Rollenzeilen, jede `Quellklasse` ∈ {a, b} und jeder `Prüfstatus`
    ∈ {`übernommen (nicht erneut geprüft)`, `online verifiziert (<Datum>)`}.
14. **AC-14 (Block-Budget + Rollen-Satz):** *Given* dieser Slice, *when*
    `tests/test_context_compact_mode.py` läuft, *then* ist der Compact-Managed-Block
    ≤ 224 Zeilen (`:607-644`) und der Rollen-Satz ist unverändert (kein neuer/entfernter Eintrag
    im Agent-Directory).
15. **AC-15 (Contract-Ratchet + Version-Bumps):** *Given* alle berührten Templates, *when*
    `tests/test_contract_labels.py` und `scripts/consistency-check.py` laufen, *then* sind die
    Marker (`STATUS`/`RESULT`/`ARTIFACTS`, `:114-182`) in jedem Vertrags-Template vorhanden und
    jede geänderte Template-Datei hat eine erhöhte `version` (`frontmatter.version-bump`,
    `scripts/lib/consistency/frontmatter.py:49-56`).
16. **AC-16 (Rebaseline + Sync + Doku-Index):** *Given* alle Änderungen, *when*
    `python3 scripts/rebaseline.py` läuft, *then* sind `tests/fixtures/ac01-baseline/hashes.json`,
    `tests/fixtures/slimming-golden/*` und `standalone/agents/*` **regeneriert** (nicht
    hand-editiert), `python3 scripts/rebaseline.py --check-only` ist clean,
    `python3 scripts/sync.py --validate` und `python3 scripts/consistency-check.py` sind grün, und
    `python3 scripts/doc-index-check.py --index docs/INDEX.md` meldet
    `doc-index.missing-entry` für die drei neuen Dokumente **nicht**.

## Offene Fragen + Risiken

### Offene Fragen (jeweils mit Default) — entschieden mit Default (2026-12-15)

Alle zehn Fragen Q1–Q10 sind am 2026-12-15 mit dem jeweiligen Default entschieden (User-Freigabe); der Default ist damit die bindende Entscheidung.

| ID | Frage | Default |
|---|---|---|
| **Q1** | Soll der Routing-Guard zusätzlich im `consistency-check` (Sync-Feedback) laufen? Heute nur pytest. | Nein (D2): eine Implementierung, kein Parallel-Check; Beobachtung über CI-Pytest |
| **Q2** | Woher kommen die Regel-Inhalte der vier neuen Domänen (Literatur vs. Template-Ableitung)? | Ableitung aus dem jeweiligen Template (Workflow/Dimensionen/Kategorien), keine neue Literatur-Recherche; `standard_ref` nur aus bereits genannten Standards |
| **Q3** | Schlägt die Guard-Verschärfung auch in `rules/1-generic`/`snippets/`/`agents/2-platform/` zu (unbekannte Anzahl Treffer)? | Erwartet: ja, einzelne Treffer; sie werden in S3 mitbereinigt, `ROUTE_RATCHET` bleibt leer. Messung beim Slice-Start, Zahl wird im PR dokumentiert |
| **Q4** | Ist `CONCEPT-` als Präfix mit dem `concept-*`-Rollen-Cluster verwechselbar? | Nein: Präfix bezieht sich auf die Domäne, nicht auf Rollen; `concept.yaml` ist eine Datei unter `config/review-rules/` |
| **Q5** | Überlappung mit #1014 (Per-Role-Evidenz-Rollout): wer fasst die Templates zuerst an? | #778-Rest zuerst (Struktur/Guard/Indizes), #1014 danach (Inhalt/Evidenz); keine parallelen Edits an denselben Dateien |
| **Q6** | Überlappung mit #885 (Framework-Konformitäts-Audit, Baseline beta.1)? | #885 wird von `main_chat` behandelt (Audit-Empfehlung `:159,233`: mit #1014/#778 zusammenlegen); diese Spec ändert #885 nicht und schließt es nicht |
| **Q7** | Fehlt bei `concept-reviewer` ein `handoff.target_roles` (Konsistenz-Befund beim Lesen von `role-defaults.yaml:1258-1263`)? | Nicht in diesem Slice beheben; als Befund an `main_chat`/`feedback` melden (keine `handoff`-Änderung, AC-11) |
| **Q8** | Dürfen Regel-IDs über 99 hinausgehen (`\d{2}`)? | Nein; bei Bedarf dritter Stelle späterer Slice (Format `\d{2}` bleibt) |
| **Q9** | Ist `code.yaml` der richtige Dateiname für `code-reviewer` (statt `cr.yaml`)? | Ja: Dateien sind nach Domäne benannt (`frontend.yaml` ↔ `frontend-reviewer`), nicht nach Präfix |
| **Q10** | Muss `tests/fixtures/slimming-golden/*` für **alle** 53 Templates regeneriert werden? | Nur für die dort vorhandenen Golden-Kopien; die Liste ist im Rebaseline-Lauf sichtbar (`scripts/rebaseline.py --check-only`), nicht handgepflegt |

### Risiken

- **R1 (Slice-Größe S3):** ~53 Templates + Rebaseline in einem PR ist groß. Minderung: zwei Wellen
  im selben PR, Welle 1 mechanisch (Block → Zeigerzeile), Welle 2 einzeln begründet; Guard bleibt
  während Welle 1 auf `D-REFERENCE`-Flip, Welle 2 flippt `D-BOUNDARY`-Arrows.
- **R2 (Kontext-/Bedeutungsverlust):** Rollen verlieren ihre „wer macht was"-Listen. Minderung:
  IC-1.2-Zeigerzeile + Negativ-Selbstbeschränkungen bleiben; `orchestrator`-Routing-Tabelle ist die
  Antwort zur Laufzeit.
- **R3 (Guard-Fehlalarme):** verschärfte Regeln können legitime Formen (Vergleichstabellen,
  `re-delegate to`) treffen. Minderung: `D-CONDITIONAL` und Tabellen bleiben erlaubt; `re-delegate to`
  explizit ausgenommen (IC-2.6); Fixture-Tests decken beide Seiten ab.
- **R4 (Ratchet-Kollision):** `tests/test_contract_labels.py` (`:114-182`) verlangt Marker in jedem
  Vertrags-Template; ein gelöschter Delegations-Block darf keinen Marker mitnehmen. Minderung: AC-15.
- **R5 (Block-Budget):** die Zeigerzeile ersetzt längere Blöcke (netto kleiner), aber neue
  `<rules-index>`-Blöcke vergrößern die vier Review-Templates. Minderung: AC-14 misst nur den
  AGENTS.md-Managed-Block (Rollen-Satz unverändert); Template-Größen werden in AC-14 nicht erfasst —
  bewusst, weil `context_size`-Grenzen nicht Teil dieses Slice sind.
- **R6 (1510-Pin):** `requirements.md` muss den Plan-Pfad behalten (AC-2), obwohl die Delegation
  fällt. Minderung: IC-1-Sonderfall-Tabelle nennt den Zielwortlaut.
- **R7 (#1014-Überlappung):** beide Wellen fassen dieselben Rollen an. Minderung: Q5-Reihenfolge,
  S3 nach S1+S2, kein paralleler PR.
- **R8 (ID-Churn `AIS`→`AI`):** externe Notizen/Zitate könnten `AIS-0x` nennen. Minderung: Mapping
  in IC-6 dokumentiert; `ai.yaml` enthält die `source`-Herkunft der sechs Regeln.
- **R9 (Doku-Index):** drei neue Dokumente ohne `docs/INDEX.md`-Zeile → `doc-index-check` rot
  (#1314-Politik). Minderung: AC-16; Index-Zeilen in S4/S5.

## Trace-Anker

- `spec-id: SPEC-cross-cutting-778-rest`
- Issue #778; Design-Basis `docs/concepts/cross-cutting-findings-778.md` (APPROVED 2026-11-22).
- Verwandt: #1014, #885, #1510 (`SPEC-spec-plan-paths-2026-12-09`), #1314, #773/#774.
- Folgeplan muss `**Spec:** docs/specs/2026-12-13-cross-cutting-findings-778-spec.md` und diesen
  `spec-id` referenzieren; Ablage nach **D-778-1**: `{{ARTIFACT_PLANS_DIR}}/plan-2026-12-13-cross-cutting-778-rest.md`.
