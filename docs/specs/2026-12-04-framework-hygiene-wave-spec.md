# Framework-Hygiene-Welle (2026-12-04) — Spec

> Status: APPROVED (2026-12-04)

> **Revision:** 1.5 (2026-12-05) — Faktenkorrektur: der in AC-1444.6 genannte Wert
> `14 warning(s)` war veraltet; korrekt ist `8 warning(s)` = 5 nach #1441 + 3 neue
> Surface-Warnungen. Keine inhaltliche Änderung.
> **Betroffener Bereich:** Active-Set-Referenz-Scan und Template-Guard
> (`scripts/lib/consistency/active_set_refs.py`, `tests/test_no_role_routes_in_templates.py`),
> Routing-Keyword-Ownership (`config/role-defaults.yaml`, `tests/test_routing_overlap.py`,
> `tests/routing-llm-eval/roles/*.generated.yaml`), Surface-Verifikation
> (`config/provider-capabilities.yaml`, `scripts/lib/consistency/context_budget.py`,
> `scripts/lib/sync_pipeline.py`) und zwei Consistency-Detektor-Präzisionen
> (`scripts/lib/consistency/crossrefs.py`, `config/project-config.schema.json`).
> **Umfang:** 4 Code-Issues (`#1441`, `#1442`, `#1444`, `#1445`) in **fünf sequenziellen PRs**
> plus eine **Issue-Schließung ohne Code** (`#1443`). Nichts anderes.
> **Versions-Bump:** Repo-`VERSION`, `.meta-config/project.yaml` (`agent-meta-version`) und
> `CHANGELOG.md` bleiben unberührt. **Template-Patch-Bumps sind Pflicht**: jedes in PR-A1
> geänderte Agent-Template (14) bekommt einen Patch-Bump, sonst wird
> `frontmatter.version-bump` (`scripts/lib/consistency/frontmatter.py:49-57`) im
> `--changed`-Modus rot (M4, ADR-9).
> **Belege:** Alle Baselines am HEAD `efe971e25a65eb45ab75e1349b3be85a4c06cec5`
> (Branch `main`, sauberer Baum außer vorbestehendem untracked `.claude/` und
> `docs/reviews/concept-review-routing-language-779-780.md`), read-only gemessen. Jede
> Datei:Zeilen-Angabe ist vor dem ersten Commit auf dem jeweiligen PR-Basis-Commit neu zu
> verifizieren (V0).
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan (`docs/plans/…`),
> Issue-Änderungen (außer dem Wortlaut des `#1443`-Kommentars), Commits, PR-Bodies, Freigabe.

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-04 | Erstfassung: 5 Issues, 30 ACs, 4-PR-Split (A1/A2/B/C), 7 offene Fragen, 8 ADRs. | Verifikationsrunde am HEAD `efe971e2`. |
| 1.1 | 2026-12-04 | B1 (Guard-Scope), M1–M6, m1–m4, IC-1445-2 auf `{{TMP_SINK_ABS_PATH}}`. | Review Runde 1. |
| 1.2 | 2026-12-04 | **B1-Rest:** Scope-Quelle = `compute_active_set(...).roles` (statt `project.yaml:roles:`), `validator.md` in PR-A1 (17 Dateien); **Gemini-Provenance-Korrektur:** der Skip deckt jetzt auch Body-Kommentare `<!-- agent-meta-provenance: … -->`, 66 + 6 = 72 INFO korrigiert; **N1:** Keywords sprachneutral, `tests/test_routing_keywords_language_neutral.py` in PR-B/AC; **N2:** `--check`-Warnungen 11 → **14**, `doctor.surface-unverified` bleibt 11; **m6** drei Komposita; **m7** drei getrennte Provenance-Fixtures; **m8** `intents.yaml` aus PR-B entfernt und AC gestrichen. ACs 37 → 38. | Review Runde 2 (0 Blocker, 3 Major, 4 Minor) + Orchestrator-Korrektur. |
| 1.3 | 2026-12-04 | **R3-1:** die 13 `standalone/agents/<role>.md`-Exporte sind getrackte Renders der 13 geänderten Templates und werden in **PR-A2b** rebaselined → **5 PRs** (A1 17 / A2a 17 / A2b 13 / B 18 / C 8), alle ≤20; `tests/test_standalone_export_in_sync.py` + `sync.py --render-standalone --check` als Gates, `sync.py --check` deckt `standalone/` nicht (`cli_commands.py:597`). **m9** `delegation_table.py:437`. **m10** AC-1442.5: 3 geändert + 2 geprüft-unverändert. **m11** AC-W.2 erweitert + AC-W.3 Vollsuite. ACs 38 → 41. | Review Runde 3 (1 Major, 3 Minor, 1 Info). |
| 1.4 | 2026-12-04 | Approval: Status APPROVED, Q1–Q7 defaults accepted; no content change. | Approval-Gate (`spec-plan-workflow`). |
| 1.5 | 2026-12-05 | Faktenkorrektur: `14 warning(s)` → `8 warning(s)` (= 5 nach #1441 + 3 Surface-Warnungen) in AC-1444.6, AC-W.1, IC-1444-2, R5, Q5, ADR-4, Ziel 4 und Datenfluss; `doctor.surface-unverified` bleibt 11. | Fehlrechnung: die 6 `dangling-mention-frontmatter`-WARNINGS entfallen mit #1441, die Basis ist 5, nicht 11. |

## Problem

Fünf offene Hygiene-Issues mit demselben Charakter: das Framework meldet etwas, das entweder
falsch positiv ist, doppeldeutig ist oder gar nicht sichtbar wird. Vier brauchen Code, eines
ist ein Messartefakt und wird geschlossen.

Die gemessene Ausgangslage (HEAD `efe971e2`):

| Gate | Ergebnis |
|---|---|
| `python3 scripts/sync.py --check` | Exit 0 · `0 action(s) \| 448 unchanged \| 65 skipped \| 11 warning(s)` |
| `python3 scripts/sync.py --doctor` | Exit 0 · 77 Findings (0 errors, 8 warnings, 69 infos) |
| `python3 scripts/consistency-check.py` | Exit 0 · **genau 1** Warning |
| `python3 -m pytest -q tests/test_routing_overlap.py` | 4 passed |

### #1441 — Inaktive Rollen werden in Agent-Templates und Provenance-Zeilen gemeldet

`--check` liefert **78** Findings: `sync.py --check 2>&1 | grep dangling-mention` = 78 Zeilen
= **72** `active-set.dangling-mention` (INFO) + **6** `active-set.dangling-mention-frontmatter`
(WARNING). **Alle 78 liegen unter `*/agents/*`; in `*/rules/*` und `*/snippets/*` sind es 0.**

Die 72 INFOs setzen sich aus zwei Quellen zusammen:

| Quelle | Findings |
|---|---|
| Body-Mentions in **13 aktiven 1-generic-Templates** | **66** |
| Body-Provenance-Kommentare in **6 Gemini-Renders** (`<!-- agent-meta-provenance: … based-on=1-generic/provider-expert.md@1.5.1 … -->`, z. B. `.gemini/agents/claude-expert.md:19`) | **6** |
| **Summe INFO** | **72** |

Die 6 WARNINGs stammen aus generierten Frontmatter-`based-on:`-Zeilen der
`agent-meta-*-expert`-Renders (z. B. `.claude/agents/claude-expert.md:17`). Der Unterschied
ist der Provider-Strip: Gemini entfernt `based-on`/`generated-from` aus dem Frontmatter und
schreibt sie als Body-Kommentar (`tests/test_gemini_frontmatter_strip.py`), alle anderen
Provider behalten sie im Frontmatter. **Folge:** der Frontmatter-Skip allein entfernt nur die
6 WARNINGs; die 6 Gemini-INFOs brauchen einen zweiten, zeilenweisen Skip (m5).

Über alle Befunde erscheinen **18** distinkte inaktive Rollen: `ai-security-guardian`,
`backend-reviewer`, `database-engineer`, `database-reviewer`, `frontend-reviewer`,
`meta-doctor`, `meta-optimizer`, `prompt-governor`, `provider-expert`, `rag-engineer`,
`se-architect`, `se-critic`, `security-auditor`, `se-interface-mgr`, `se-test-engineer`,
`se-validator`, `sre-engineer`, `ui-reviewer`.

Die 66 Body-Mentions stammen aus genau diesen 13 Templates:

`code-reviewer` (21), `agent-meta-manager` (6), `tester` (6), `data-engineer` (6),
`api-specialist` (3), `app-lifecycle-governor` (3), `concept-architect` (3),
`concept-reviewer` (3), `dependency-auditor` (3), `incident-responder` (3), `log-analyzer` (3),
`prompt-engineer` (3), `ui-ux-designer` (3) — alle unter `agents/1-generic/`. Die
Per-Datei-Zahlen sind die gemessene Aufschlüsselung; die Summe ist 66, nicht 72 (die Differenz
sind die 6 Gemini-Kommentare).

**Zwei weitere aktive Templates, die der Guard sieht (B1-Rest):**

- `agents/1-generic/validator.md:100` ist aktiv (`project.yaml:135`, Gate erfüllt) und nennt
  `security-auditor` in einem **DOD**-Gate:
  `{{#if DOD_SECURITY_AUDIT}}- Security audit: true — security-auditor mandatory{{/if}}`.
  `D-CONDITIONAL` deckt nur `ROLE_*_ACTIVE` (`_flag_role:307-311`), das `<context>` ab `:91`
  hat keine `## Role and boundary`-Überschrift, also greift auch `D-BOUNDARY` nicht.
- `agents/1-generic/se-component-requirements.md` steht in `project.yaml:152`, wird aber vom
  SE-Gate verworfen (`systems-engineering.enabled: false`, `project.yaml:18-19`; es ist der
  eine `active-set.gate-dropped`-Warning der Baseline) und ist damit **kein** aktives Template.
  Ein Guard, der `project.yaml:roles:` liest, würde es fälschlich scannen (11 Nennungen).

Ein Source-Guard für diesen Bestand existiert nicht. `tests/test_no_role_routes_in_templates.py`
prüft nur Dispatch-/Route-Konstrukte, besitzt aber die wiederverwendbaren Helfer
`conditional_block_roles:352`, `inline_conditional_spans:376`, `marker_problems:317` und die
Allow-Reasons `D-BOUNDARY`/`D-REFERENCE`/`D-CONDITIONAL`.
`agents/1-generic/orchestrator.md:174` ist die einzige bereits `ROLE_*_ACTIVE`-geschützte
Routing-Zelle — sie ist **nicht** Teil der 13.

**Wichtig (B1):** `rules/1-generic/dod-criteria.md:8,9` und
`rules/1-generic/security-paved-roads.md:27` nennen inaktive Rollen, erzeugen aber **0
Findings**, weil Lazy-Rules als Skills gerendert werden und der Mention-Scan Skills nicht
scannt. Dasselbe gilt für fremde Plattform-Overrides (`hacs-*`, `homeassistant-*`,
`sharkord-*`) — nicht gerendert, also nicht im Produktionsscan. Beides ist kein Fix-Ziel,
sondern ein dokumentierter Scope-Ausschluss (ADR-9).

**Drift zum Issue-Text:** Die zitierten Zeilennummern sind veraltet. Das Issue rahmt beide
Befunde als „unguarded template mentions“ — die 6 Frontmatter-WARNINGs und die 6
Gemini-INFOs sind Detektor-Präzisionsfehler, kein Template-Fehler. Issue-AC2 verlangt
`rules/1-generic`-Abdeckung; die ist durch die Messung (0 Findings) plus die dokumentierte
Scope-Entscheidung erfüllt (ADR-9).

### #1442 — Acht Rollen-Paare teilen neun Token, nur fünf Token feuern

`config/role-defaults.yaml` enthält acht geteilte Rollen-Paare mit neun geteilten Token
(`a11y` und `accessibility` gehören zum selben Paar):

| Token | Rollen (Zeile) | Status im aktiven Roster |
|---|---|---|
| `a11y` | `e2e-tester` (358-359) vs. `accessibility-specialist` (1615-1616) | **feuert** |
| `accessibility` | `e2e-tester` (358-359) vs. `accessibility-specialist` (1615-1616) | **feuert** |
| `Architektur` | `senior-developer` (124) vs. `ideation` (214) | **feuert** |
| `Design` | `ideation` (212) vs. `ui-ux-designer` (1310) | **feuert** |
| `refactoring` | `developer` (34) vs. `refactoring-specialist` (1645) | **feuert** |
| `audit` | `security-auditor` (461, inaktiv) vs. `code-reviewer` (1197) | einseitig inaktiv |
| `post-mortem` | `incident-responder` (742) vs. `sre-engineer` (1465, inaktiv) | einseitig inaktiv |
| `schema` | `database-engineer` (1412, inaktiv) vs. `knowledge-curator` (1916) | einseitig inaktiv |
| `se leaf` | `se-junior-developer` (999, inaktiv) vs. `se-developer` (1034, inaktiv) | beidseitig inaktiv |

`--check` meldet **5** `routing.keyword-overlap` (INFO) — genau die fünf feuernden Token.
Im `--doctor` erscheint dieselbe Klasse als Known-Issue **`doctor.routing-keyword-overlap-active`**
(`config/known-issues.yaml:505-509`) (m2).

Ein Auflösungsmechanismus existiert nicht: `routing.priority` kommt in
`config/role-defaults.yaml` **nirgends** vor (0 Treffer); `check_keyword_overlap`
(`active_set_refs.py:408-434`) annotiert eine Priorität nur, wenn sie schon da wäre.

**Render-Fan-out der Keywords (m4):**

- `delegation_table.get_intent_routing_table` (`:437`) → `config.py:3773` `INTENT_ROUTING_TABLE`,
- `agents.py:~276-300` (route_intent-Tool-Definition),
- `intent_routing.py:217` → `routing-details.md` je Provider (9 Dateien, in
  `tests/fixtures/ac01-baseline/hashes.json:145,270,397,566,730,832,957,1094,1223` gehasht),
- die Orchestrator-Tabelle `role||keywords|example` in den Goldens (gemessen: 8 Fixture-Dateien).

**Sprachneutralität ist ein eingefrorener Contract (N1):**
`tests/test_routing_keywords_language_neutral.py:24-45` wertet jedes Keyword mit Umlaut/ß
(`_UMLAUT_RE`) oder einem Stoplist-Wort ohne Allowlist-Eintrag als rot; die Allowlist
`config/routing-language.yaml: keyword_allow` darf nur schrumpfen
(`test_allowlist_only_shrinks`, `PHASE0_ALLOW_MAX = 17`). `delegation_table.py:238` hält fest,
dass Keywords kanonisch/sprachneutral sind. Neue Keywords müssen daher ASCII ohne Umlaute/ß
und ohne Stoplist-Wörter sein.

**Drift zum Issue-Text:** `routing.priority` existiert nicht; die „8 Overlaps“ sind eine
Config-Zählung, keine Befund-Zählung (5).

### #1443 — Behaupteter Framework-Defekt ist ein Messartefakt

`--doctor` meldet **0** `variable-unreferenced`. Der Detektor
(`scripts/lib/doctor_detectors.py:576-593`) iteriert ausschließlich Keys im **eigenen**
`variables:`-Block (`.meta-config/project.yaml`, 55 Keys). `TEST_ENV_NOTES` existiert im
Repository **nirgends** (0 Treffer). 18 Keys sind in
`scripts/lib/consistency/placeholders.py:54-61` registriert, ohne `{{KEY}}`-Konsumenten — das
sind Registry-Einträge für Konsumenten-Projekte, keine toten Framework-Variablen.
`CODE_QUALITY_RULES` (`project.yaml:248`) hat 0 Template-Konsumenten, ist aber als bekanntes
Problem geseedet (`config/known-issues.yaml:331-342`, `dead-variable-code-quality-rules`).

**Drift zum Issue-Text:** Issue behauptet Framework-Defekt und „19 unreferenced variables“.
Gemessen: 0 Findings, 18 Registry-Einträge (andere Semantik), eine nicht existierende
Variable, ein bereits geseedetes Known-Issue. Schließung statt Code (ADR-5).

### #1444 — Elf unverifizierte Surfaces sind nur im `--doctor` sichtbar

`--doctor` meldet **11** `doctor.surface-unverified` (INFO):
`Claude` commands/settings/mcp (3), `Gemini` commands/skills/settings/mcp (4), `Opencode`
commands/skills/settings/mcp (4). Quelle ist `config/provider-capabilities.yaml`
`surface_verified_state` (`:193-201` Claude, `:276-285` Opencode, `:360-369` Gemini); der
Detektor (`config/known-issues.yaml:462-475`) ist auf `surface_has_target` begrenzt, und das
kennt nur `skills`, `commands`, `mcp`, `settings`
(`scripts/lib/consistency/context_budget.py:501-511`).

Der Zustand wird für Capability-Entscheidungen gelesen
(`scripts/lib/doctor_predicates.py:238-263`), aber **nie an den Sync-Output propagiert**.
Zusätzlich fehlt für jede der 11 Zellen eine Begründung.

**Drift zum Issue-Text:** Keine Zählabweichung (11 = 11). Issue unterstellt stilles Ignorieren;
tatsächlich existiert ein `--doctor`-INFO, nur kein Build-Zeit-Signal.

### #1445 — Zwei Detektor-Präzisionen erzeugen falsche Signale

`consistency-check.py` meldet **genau 1** Warning (`temp-literal.sink-relative` auf
`config/project-config.schema.json:3278`, Wert `(<temp-root>/<user>/pytest-agent-meta)`);
`.meta-config/temp-literal-allowlist.yaml` ist `entries: []`.

1. **Changelog-Matcher.** `get_new_files_vs_main`
   (`scripts/consistency-check.py:141-154`, Aufruf `:310-313`) reicht alle neuen Dateien an
   `check_changelog_mentions_new_files` (`crossrefs.py:151`) weiter;
   `_is_agent_or_command` (`:302-306`) prüft per Substring
   `"agents/" in filepath or "commands/" in filepath`. Damit qualifiziert sich jede neue Datei
   unter `tests/fixtures/agents/…` als Agent-Artefakt.
2. **Schema-Wortlaut.** `_BASETEMP_RE` (`temp_literals.py:124`) zieht den Wert hinter
   `--basetemp`; `_is_relative_pin` (`:293-302`) behandelt alles, was nicht mit
   `("/", "\\", "~", "$", "%", "{{")` beginnt, als relativ. Der Schema-Satz dokumentiert ein
   Beispiel in Prosa-Klammern und widerspricht ADR-12 (`temp_literals.py:118-119`).
   **Falle:** der naheliegende Fix `/tmp/<user>/…` würde zusätzlich
   `temp-literal.system-temp` auslösen — `SYSTEM_TEMP_LITERAL_RE` (`:88-90`) matcht `/tmp/`.

**Drift zum Issue-Text:** Issue nennt „26 Consistency-Warnings“; gemessen ist 1, und zwar die
Schema-Klasse, nicht die Changelog-Klasse.

## Ziel

1. **#1441:** `--check` meldet **0** `active-set.dangling-mention` und **0**
   `active-set.dangling-mention-frontmatter`. Jede Nennung einer inaktiven Rolle in den **14
   aktiven Agent-Templates** ist rollenneutral formuliert oder liegt in einem positiven
   `{{#if ROLE_<ROLLE>_ACTIVE}}`-Zweig bzw. unter einer bestehenden `D-BOUNDARY`/`D-REFERENCE`-
   Zeile. Provenance-Werte (Frontmatter **und** Gemini-Body-Kommentar) sind keine
   Rollen-Mentions.
2. **#1442:** Jedes der fünf feuernden Token hat genau **einen** aktiven Eigentümer mit
   mindestens einem natürlichsprachigen, sprachneutralen Trigger; `--check` und `--doctor`
   melden 0 Overlaps; Rollen-Eval-Korpus und Orchestrator-Goldens sind regeneriert.
3. **#1443:** Issue mit Begründung geschlossen; kein Code; die Restwarnung bleibt sichtbar.
4. **#1444:** Jede unverifizierte Surface trägt eine inhaltliche Begründung; `sync.py` meldet
   die 11 Paare einmal pro Lauf als Warning (Warning-Zähler 5 → 8: nach #1441 bleiben
   5 der 11 Baseline-Warnungen, +3 Surface-Warnungen).
5. **#1445:** `consistency-check.py` meldet 0 Warnings; der Changelog-Matcher greift nur für
   Artefakt-Wurzeln; das Schema-Beispiel ist absolut (`{{TMP_SINK_ABS_PATH}}…`).

Alle Fixes sind lokal begründet, einzeln revertierbar, ohne neuen öffentlichen Contract, ohne
Schema-/Datenmodell-Änderung. Patch-Bumps der Templates sind Teil des Fixes (M4).

## Nicht-Ziele

- **#1443-Code:** kein Detektor, keine Registry, keine Variable wird geändert; das Known-Issue
  `dead-variable-code-quality-rules` bleibt als WARNING sichtbar (R10).
- **Rules/Snippets-Textänderungen (#1441):** `rules/1-generic/**` und `snippets/**` werden
  **nicht** angefasst; sie erzeugen 0 Mention-Findings (gemessen).
- **`se-component-requirements.md`:** wird **nicht** angefasst; das SE-Gate ist aus, das
  Template ist nicht aktiv und erzeugt keinen Produktionsbefund (B1-Rest).
- **`tests/orchestration/fixtures/intents.yaml`:** bleibt unverändert. Die Datei hat keinen
  Konsumenten (kein Test lädt sie; die Dry-Run-Engine nimmt programmatische `SubTask`s). Der
  veraltete `Architektur`→`ideation`-Fall ist **Out-of-Scope-Cleanup** (m8, R12), kein Teil
  dieser Welle.
- **Unrelated `--check`-Warnungen:** `context.over-soft-cap` (1),
  `artifact-locations.deprecated-alias` (1), `active-set.gate-dropped` (1),
  `orchestrator-topology.gate-inactive` (1), externer Pinned-Commit-Drift (1) bleiben.
- **`doctor.surface-unverified`-Semantik:** bleibt INFO mit 11; #1444 ergänzt Begründung +
  Build-Signal, verifiziert keine Surface.
- **Rollen aktivieren:** #1441 löst Nennungen auf, aktiviert keine der 18 Rollen.
- **`routing.priority` / neuer Resolver:** nicht einführen (Q4).
- **`keyword_allow`-Allowlist:** wird **nicht** erweitert (N1; shrink-only).
- **`based-on`-Pins der drei betroffenen 2-platform-Overrides:** bleiben unverändert (ADR-10).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Kein neuer öffentlicher Contract, keine Schema-/Datenmodell-Änderung.

### IC-1441-1 — `scripts/lib/consistency/active_set_refs.py` (Provenance-Skip, zwei Formen)

`_collect` behält seine Signatur:
```python
def _collect(project_root: Path, providers: Sequence[str],
             active_set, kind: str) -> list[Finding]
```

Zwei Provenance-Formen, beide **zeilenweise** und **nur für `kind == "mention"`**:

1. **Frontmatter-Schlüssel** (`based-on`, `generated-from`) — Deckung inklusive
   Block-Skalar/Liste. Liefert die Zeilennummern des gesamten Blocks:
   ```python
   def _provenance_block(lines: list[str], key: str) -> set[int]
   ```
   Key-Zeile (`^<key>\s*:`) plus alle Folgezeilen, die eingerückt sind oder mit `- ` beginnen.
2. **Provenance-Kommentar (neu, Gemini)** — steht im **Body**, außerhalb des Frontmatters:
   ```python
   _PROVENANCE_COMMENT_RE = re.compile(r"^\s*<!--\s*agent-meta-provenance:")
   def _is_provenance_comment(line: str) -> bool
   ```
   Wahr, wenn die Zeile auf `_PROVENANCE_COMMENT_RE` matcht **und** `based-on=` oder
   `generated-from=` enthält.

Anwendung in `_collect`, nur für `kind == "mention"`:

```python
prov = set()                                   # Frontmatter-Zeilen
for key in fm_keys:
    prov |= _provenance_block(lines, key)
for lineno, dispatch, mentions in _line_hits(...):
    if _is_provenance_comment(lines[lineno - 1]) or lineno in prov:
        continue                               # Zeile komplett verwerfen
    ...
```

Alle `mentions` einer Provenance-Zeile werden verworfen; `dispatch` ist nicht betroffen
(Dispatch skippt Frontmatter ohnehin und Provenance-Kommentare enthalten keine
Dispatch-Formate). Die beiden Mechanismen bleiben getrennt, weil `_provenance_block` Kontext
braucht (Fortsetzungszeilen), der Kommentar dagegen zeilenlokal erkennbar ist.

- Konfigurierbar über `config/active-set-references.yaml` → `provenance_keys:`; Default
  `("based-on", "generated-from")`.
- **Unterstützte Formen (getestet):** einzeiliger Skalar, `|`-Block, YAML-Liste,
  `<!-- agent-meta-provenance: … -->`. **Nicht** unterstützt (dokumentierte Grenze):
  Flow-Mapping und mehrzeilige Doppelquote-Skalare mit Zeilenumbruch — beide kommen im Repo
  nicht vor (0 Treffer).
- **Fehlerpfad:** fehlende/ungültige Config → Default; nicht lesbarer Wert ist kein Fehler.
  Eine normale Body-Zeile mit demselben Rollennamen bleibt eine Mention.
- **Nicht geändert:** `_line_hits` (`:244-270`), Token-Regex `:247`, `check_keyword_overlap`.

### IC-1441-2 — `tests/test_no_role_routes_in_templates.py` (neue Prüfklasse, korrigierter Scope)

Der Guard lebt in der bestehenden Datei und **nutzt die vorhandenen Helfer**, kein Fork
(`conditional_block_roles:352`, `inline_conditional_spans:376`, `marker_problems:317`).

- **Scope (B1-Rest, bindend):** die **aktive, post-gate** Rollenmenge — dieselbe Quelle, die
  `sync.py` benutzt:
  ```python
  def active_render_files(repo_root: Path = REPO_ROOT) -> list[Path]:
      cfg = load_project_config(repo_root)
      active = compute_active_set(cfg, REPO_ROOT, repo_root)   # ActiveSet.roles
      roles = set(active.roles)
      name = str((cfg.get("project") or {}).get("name") or "")
      files = [repo_root / "agents" / "1-generic" / f"{r}.md" for r in sorted(roles)]
      files += sorted((repo_root / "agents" / "2-platform").glob(f"{name}-*.md"))
      return [p for p in files if p.is_file()]
  ```
  `compute_active_set(cfg, agent_meta_root, project_root)` (`scripts/lib/active_set.py:103-109`)
  ist die Laufzeit-Wahrheit; sie wendet die Activation-Gates an (`resolve_active_roles`,
  `scripts/lib/roles.py:228-268`) und verwirft damit `se-component-requirements` (SE-Gate aus).
  Die eigene Plattform (`project.name` = `agent-meta` → `agent-meta-*.md`) ist die Menge, die
  dieser Repo-Sync rendert; `hacs-*`, `homeassistant-*`, `sharkord-*` sind fremde Plattformen
  und werden hier nicht gerendert.
- Neue Prüfklasse `T-INACTIVE-MENTION` mit Allow-Reasons `D-CONDITIONAL` (positiver
  `ROLE_<ROLLE>_ACTIVE`-Zweig), `D-PROVENANCE`, `D-BOUNDARY`, `D-REFERENCE`.
  ```python
  def inactive_role_mentions(repo_root: Path = REPO_ROOT) -> list[Finding]
  ```
  Inaktive Rollen = `load_roles(repo_root) - set(active.roles)`; Token-Regex
  `(?<![\w-])<rolle>(?![\w-])` (case-sensitiv wie der Produktionsscan).
- **Fixture-Tests:** synthetisches Repo mit aktivem `tester` und einer
  `agents/1-generic/tester.md`, die `security-auditor` ungeschützt nennt → 1 Finding; im
  positiven `{{#if ROLE_SECURITY_AUDITOR_ACTIVE}}`-Block → 0; im `{{else}}`-Zweig → 1; unter
  `**Not your job:**` → 0; in einer `based-on:`-Zeile → 0; in einem
  `<!-- agent-meta-provenance: … -->`-Kommentar → 0. Zusätzlich ein Gate-Test: eine Rolle, die
  in `project.yaml:roles:` steht, aber vom Gate verworfen wird
  (`systems-engineering.enabled: false`), erzeugt **kein** Finding.
- **Fehlerpfad:** fehlt `roles:` in `project.yaml` → alle bekannten Rollen gelten als inaktiv →
  der Test schlägt laut fehl (kein stilles Grün).
- **Pin-Anpassung (M5):** `tests/test_active_set_dangling.py:56-59` pinnt
  `{("code-reviewer.md","validator"), ("release.md","validator"), ("developer.md","validator"),
  ("tester.md","se-test-engineer")} <= pairs` gegen ein gesynctes Fixture-Projekt (die echten
  Templates werden gesynct). `code-reviewer.md` und `tester.md` verlieren diese Nennungen →
  Arbeitsposten: die beiden Paare entfernen und die Assertion als Mengengleichheit der
  verbleibenden zwei Paare formulieren.

### IC-1442-1 — `config/role-defaults.yaml` (Datenvertrag, kein Code)

Die Strings sind konsumentensichtbarer Routing-Contract (M3) **und** müssen sprachneutral sein
(N1: ASCII, kein Umlaut/ß, kein Stoplist-Wort, nicht allowlistet).

| Rolle | vorher (relevanter Teil) | nachher (exakt) |
|---|---|---|
| `e2e-tester` | `E2E, End-to-End, Browser-Test, visuelle Regression, Accessibility, a11y` | `E2E, End-to-End, Browser-Test, visuelle Regression, browser accessibility, browser a11y check` |
| `accessibility-specialist` | `accessibility, a11y, WCAG, ARIA, screen reader, keyboard navigation, color contrast, focus management` | unverändert |
| `ideation` | `Design, Konzept, Architektur, Idee` | `Idee, Konzept, product vision, product idea` |
| `senior-developer` | `Komplex, Architektur, schwieriger Bug, Cross-Cutting` | unverändert |
| `ui-ux-designer` | `UI, UX, Mockup, Design` | unverändert |
| `developer` | `Bugfix, Refactoring, Implementierung, Code schreiben` | `Bugfix, Implementierung, Code schreiben, small refactor` |
| `refactoring-specialist` | `refactoring, strangler fig, legacy modernization, code smell, systematic transformation` | unverändert |

Verworfen (drei künstliche Komposita, m6): `E2E-Accessibility-Check`, `Refactoring-Bedarf`,
`Architektur-Recherche`. Kein neuer String enthält einen Umlaut, ß oder ein Stoplist-Wort; die
Bestandsstrings `Idee`, `Konzept`, `Browser-Test`, `visuelle Regression`, `Code schreiben`
passieren den Guard bereits heute und bleiben. `ideation` behält mit `Idee`/`Konzept` zwei
natürliche Trigger; `developer` behält mit `small refactor` einen natürlichen Trigger für
kleine Refactorings, ohne das Token `refactoring` zu duplizieren.

- **Kein** `routing.priority`-Key. `check_keyword_overlap` bleibt unverändert.
- `KNOWN_KEYWORD_OVERLAPS` (casefold-Keys) enthält danach **exakt** `audit`, `post-mortem`,
  `schema`, `se leaf`; jeder Eintrag nennt die inaktive Gegenseite.
- **Abhängige Artefakte (deterministisch rot ohne Regeneration):**
  `tests/routing-llm-eval/roles/{catalog,promptfooconfig}.generated.yaml` (Generator liest
  `routing_patterns.keywords`, `scripts/gen_role_routing_eval_catalog.py:86-102`; enthält heute
  `rc-a11y-e2e-tester-*`, `rc-architektur-ideation-*`, `rc-design-ideation-*`,
  `rc-refactoring-developer-*`), `tests/test_routing_keyword_overlap_check.py:44`
  (`assert len(findings) == 9`) und die Orchestrator-Goldens (8 Dateien).
- **Sprach-Guard:** `tests/test_routing_keywords_language_neutral.py` bekommt eine explizite
  Regression für die fünf geänderten Rollen (die neuen Strings dürfen `find_german_keywords`
  nicht auslösen). `keyword_allow` und `PHASE0_ALLOW_MAX` bleiben **unberührt**.

### IC-1444-1 — `scripts/lib/consistency/context_budget.py::unverified_surfaces`

```python
def unverified_surfaces(caps: Mapping) -> list[str]
```

- Sortierte Surface-Namen, für die **beides** gilt: `surface_target_key(name) is not None`
  (`:501-511`) **und** `caps["surface_verified_state"][name] == "UNVERIFIED"`.
- `caps` ist das per-Provider-Mapping. Nicht-Mapping/fehlende Keys → `[]`.
- Einzige Quelle für „welche Surface zählt“ bleibt `_SURFACE_TARGET_KEYS`.
- **Fehlerpfad:** fehlendes `surface_verified_state` → `[]`; `VERIFIED-RUNTIME` u. ä. zählt nicht.

### IC-1444-2 — `scripts/lib/sync_pipeline.py` (Build-Zeit-Signal)

```python
def _surface_unverified_notice(providers: Sequence[str],
                               capabilities: Mapping) -> list[str]
```

- Eine Zeile pro betroffenem Provider, deterministisch sortiert:
  `surface-unverified: <Provider> <s1>, <s2> (generated artifacts may be ignored; see provider-capabilities.yaml surface_rationale)`.
- Emission: **einmal pro Sync-Lauf** im Bereich der bestehenden run-level Warnungen
  (`sync_pipeline.py:1540-1555`), nur aktive Provider (Claude, Opencode, Gemini —
  `project.yaml:6-9`), via `log.warning(...)`, kein `p0=True`. Der Pfad `--check`/`--init`
  durchläuft denselben Provider-Loop (in V0 bestätigen).
- **Warning-Zähler (N2):** `log.py:175-179` fasst `len(self.warnings)` in die Summary. Nach
  #1441 entfallen die 6 `dangling-mention-frontmatter`-WARNINGS, die Basis ist **5**; drei neue
  Warnungen heben die `--check`-Summary von **5** auf **8** `warning(s)`. Das ist gewollt und
  in AC-1444.6 festgeschrieben; `--doctor` bleibt bei 11 `surface-unverified`.
- Registry über den fail-saferen `load_provider_capabilities(...)`; Ladefehler ⇒ `{}` ⇒ keine
  Warnung.
- Import funktionslokal (`from .consistency.context_budget import unverified_surfaces`),
  Muster wie `:425`/`:1543`.
- **Fehlerpfad:** leerer `providers`-Iterator → keine Warnung, kein Fehler. Kein Render-,
  Hash- oder Datei-Effekt.

### IC-1444-3 — `config/provider-capabilities.yaml` (Begründungsfeld)

- Neuer Geschwister-Key je Provider:
  ```yaml
  surface_rationale:
    commands: "<Begründung>"
  ```
  nur für Surfaces, die `UNVERIFIED` **und** target-tragend sind (11 Einträge).
- **Nicht** unter `surface_verified_state` verschachteln (dort wird ein String-Pfad gelesen:
  `doctor_predicates.py:238-263`, `doctor_registry.py:307-315`).
- **Inhalts-Rubric (M6):** die Begründung nennt (a) **wodurch** die Surface unverifiziert ist
  (fehlende Runtime-/Quell-Evidenz, konkret) und (b) **welcher Probe** sie verifizieren würde;
  Mindestlänge 40 Zeichen; kein `TODO`/`TBD`/`FIXME`, kein Platzhalter.
- **Fehlerpfad:** fehlender Eintrag ist kein Crash, aber ein Testfehler (AC-1444.3).

### IC-1445-1 — `scripts/lib/consistency/crossrefs.py::_is_agent_or_command`

Signatur unverändert (`str -> bool`), Semantik: **nur Artefakt-Wurzeln**.

```python
_ARTIFACT_ROOTS = ("agents/", "commands/")

def _is_agent_or_command(filepath: str) -> bool:
    name = filepath.rsplit("/", 1)[-1]
    if name.startswith("."):
        return False
    return filepath.startswith(_ARTIFACT_ROOTS)
```

- `filepath` stammt aus `git diff --name-only --diff-filter=A` (Repo-relativ, POSIX).
- **Fehlerpfad:** `""`/Pfad ohne `/` → `False`; Marker-Datei-Regel bleibt.
- **Nicht geändert:** `check_changelog_mentions_new_files` (Signatur/Text).

### IC-1445-2 — `config/project-config.schema.json:3278` (Wortlaut)

- Ersetzen durch: `--basetemp {{TMP_SINK_ABS_PATH}}/<user>/pytest-agent-meta`.
- Warum nicht `/tmp/...`: `SYSTEM_TEMP_LITERAL_RE` (`temp_literals.py:88-90`) matcht `/tmp/`.
  Warum `{{TMP_SINK_ABS_PATH}}`: `{{` ist in `_ABSOLUTE_VALUE_PREFIXES` (`:118-119`) →
  `_is_relative_pin` False; kein System-Temp-Literal; es ist der im Fix-Hinweis (`:320-321`)
  genannte Weg.
- Kein Allowlist-Eintrag (`.meta-config/temp-literal-allowlist.yaml` bleibt `entries: []`).

## Datenfluss

```
#1441
compute_active_set(cfg, REPO_ROOT, repo_root).roles      [post-gate, = sync.py]
  → active_render_files: 14 aktive 1-generic-Templates + agent-meta-*.md
  → test_no_role_routes_in_templates.inactive_role_mentions
  → D-CONDITIONAL | D-PROVENANCE | D-BOUNDARY | D-REFERENCE | neutraler Text
  → 0 ungedeckte Nennungen

config/role-defaults.yaml (bekannte Rollen) − ActiveSet.roles
  → active_set_refs._dangling_roles → _line_hits (Token-Regex)
  → Zeile ist Provenance? (Frontmatter-Key/Block ODER <!-- agent-meta-provenance: -->)
       ja  → Mentions verworfen (kein Finding)
       nein→ Frontmatter → dangling-mention-frontmatter (WARNING)
             Body        → dangling-mention (INFO)
  → sync.py --check                                   [72 INFO + 6 WARN → 0 + 0]

#1442
config/role-defaults.yaml routing_patterns.keywords (final, sprachneutral)
  → check_keyword_overlap (nur aktive routbare Rollen)   [5 → 0]
  → test_routing_keywords_language_neutral.find_german_keywords  [0 Treffer]
  → delegation_table.get_intent_routing_table → config.py:3773 INTENT_ROUTING_TABLE
  → agents.py route_intent-Tool-Definition
  → intent_routing.py:217 routing-details.md × 9 Provider
  → gen_role_routing_eval_catalog → tests/routing-llm-eval/roles/*.generated.yaml
  → Orchestrator-Goldens (8 Fixture-Dateien) + Hashes (Rebaseline)

#1444
config/provider-capabilities.yaml surface_verified_state + surface_rationale
  → context_budget.unverified_surfaces(provider-caps)   [nur target-tragende Surfaces]
  → sync_pipeline._surface_unverified_notice → log.warning ×3
  → --check-Summary: 5 → 8 warning(s); doctor.surface-unverified bleibt 11

#1445
git diff --diff-filter=A → get_new_files_vs_main
  → crossrefs._is_agent_or_command (nur agents/, commands/)
  → crossrefs.changelog-missing-entry / -no-unreleased

config/project-config.schema.json description
  → temp_literals._BASETEMP_RE → _is_relative_pin   [{{ ⇒ absolut]
  → SHIP-Scan SYSTEM_TEMP_LITERAL_RE                 [kein /tmp/ ⇒ kein system-temp]
```

## Acceptance Criteria (nummeriert, testbar)

Alle ACs laufen auf dem jeweiligen PR-Branch gegen den Basis-Commit. Das genannte
`pytest -q <datei>` ist das minimale Gate. `[PR-A2a]`/`[PR-A2b]` markieren ACs, die erst nach
dem jeweiligen Rebaseline erfüllbar sind.

### #1441 (PR-A1; AC-1441.1/.8 erst nach PR-A2a erfüllbar)

- **AC-1441.1** [PR-A2a] Given der Branch, When `python3 scripts/sync.py --check` läuft, Then
  Exit 0 und die Zählung `active-set.dangling-mention` = **0** sowie
  `active-set.dangling-mention-frontmatter` = **0**.
- **AC-1441.2** Given den Quellbaum, When `inactive_role_mentions()` über
  `active_render_files()` läuft, Then ist das Ergebnis `[]` — insbesondere enthält die
  gescannte Menge **kein** `se-component-requirements.md` (SE-Gate aus) und **enthält**
  `validator.md` (aktiv).
- **AC-1441.3** Given Fixtures (synthetisches Repo), When `inactive_role_mentions()` läuft,
  Then: nackte Nennung → 1 Finding; positiver `{{#if ROLE_SECURITY_AUDITOR_ACTIVE}}`-Block → 0;
  `{{else}}`-Zweig → 1; `**Not your job:**`-Zeile → 0; `based-on:`-Zeile → 0;
  `<!-- agent-meta-provenance: -->`-Zeile → 0.
- **AC-1441.4** *(Fixture 1 — `based-on` als einzeiliger Skalar im Frontmatter)* Given
  `based-on: "1-generic/provider-expert.md@1.5.1"` und `provider-expert` inaktiv, When
  `check_dangling_mention_frontmatter(...)` läuft, Then 0 Findings.
- **AC-1441.5** *(Fixture 2 — `generated-from` als `|`-Block bzw. als Liste)* Given
  `generated-from: |` mit der Folgezeile `  1-generic/provider-expert.md@1.5.1` bzw. dieselbe
  Form als `  - …`-Liste, When der Scan läuft, Then je 0 Findings.
- **AC-1441.6** *(Fixture 3 — Gemini-Provenance-Kommentar vs. normale Body-Mention)* Given eine
  Body-Zeile `<!-- agent-meta-provenance: version=1.0.0 based-on=1-generic/provider-expert.md@1.5.1 -->`
  **und** eine zweite Body-Zeile mit `provider-expert` in Prosa, When der Scan läuft, Then genau
  **ein** `active-set.dangling-mention` (die Prosa-Zeile), kein Finding für die Kommentarzeile.
- **AC-1441.7** Given ein Template mit Provenance-Block **und** einer Body-Mention derselben
  inaktiven Rolle, When der Scan läuft, Then genau ein Body-Finding, kein Frontmatter-Finding.
- **AC-1441.8** [PR-A2a] Given der Branch, When `--check` nach dem Rebaseline läuft, Then sind die
  einzigen geänderten versionierten Render-/Fixture-/Hash-Artefakte die der PR-A2a-Liste;
  `tests/test_ac01_render_identity.py` und
  `tests/test_opencode_v2_surface.py::test_fixture_tree_digests_consistent` sind grün.
- **AC-1441.9** Given der Branch, When
  `python -m pytest -q tests/test_no_role_routes_in_templates.py tests/test_active_set_dangling.py
  tests/test_active_set.py tests/test_rebaseline_helper.py
  tests/test_standalone_export_in_sync.py` läuft, Then grün.
- **AC-1441.10** Given der Branch (PR-A1), When `python3 scripts/consistency-check.py --changed`
  läuft, Then 0 Errors — insbesondere **kein** `frontmatter.version-bump` für die 14 Templates.
- **AC-1441.11** Given `tests/test_active_set_dangling.py:56-59`, When der Test nach der
  Neutralisierung läuft, Then ist die Subset-Assertion auf Mengengleichheit der verbleibenden
  zwei Paare umgestellt und fängt weiterhin unerwartete Paare.
- **AC-1441.12** *(R3-1, pre-fix rot)* [PR-A2b] Given der Branch vor dem Standalone-Rebaseline,
  When `python3 scripts/sync.py --render-standalone --check` (bzw.
  `python -m pytest -q tests/test_standalone_export_in_sync.py`) läuft, Then Exit ≠ 0 (13 stale
  Dateien); nach dem Rebaseline Exit 0. `sync.py --check` ist dafür **kein** Ersatz
  (`cli_commands.py:597`).
- **AC-1441.13** Given `standalone/agents/`, When `--render-standalone --check` nach PR-A2b
  läuft, Then sind genau die 13 Exporte der geänderten Templates aktualisiert und
  `standalone/agents/validator.md` ist **unverändert** (DOD-Flag false,
  `_CONDITIONAL_FALSE_FLAGS`, `standalone.py:131,461`).

### #1442 (PR-B)

- **AC-1442.1** Given der Branch, When `python3 scripts/sync.py --check` läuft, Then ist die
  Zählung `routing.keyword-overlap` = **0** (vorher 5).
- **AC-1442.2** Given der Branch, When `python3 scripts/sync.py --doctor` läuft, Then enthält die
  Finding-Menge **kein** `doctor.routing-keyword-overlap-active`.
- **AC-1442.3** Given die fünf ehemals geteilten Token (`a11y`, `accessibility`, `architektur`,
  `design`, `refactoring` — casefold), When ein Test je Token die aktiven Eigentümer sammelt,
  Then ist die Menge genau einelementig.
- **AC-1442.4** Given `KNOWN_KEYWORD_OVERLAPS`, When der Test die Map gegen die real
  überlappenden Token prüft, Then enthält sie **exakt** `{audit, post-mortem, schema, se leaf}`
  und keinen Eintrag für die fünf aufgelösten Token.
- **AC-1442.5** *(Sprachneutralität + Natürlichkeit)* Given **drei geänderte Rollen**
  (`e2e-tester`, `ideation`, `developer`) **und zwei geprüft-unveränderte Rollen**
  (`accessibility-specialist`, `refactoring-specialist`), When
  `find_german_keywords(_real_keywords(), allow)` läuft, Then ist das Ergebnis `[]` (kein
  Umlaut/ß, kein Stoplist-Wort außerhalb der Allowlist); jede der drei geänderten Rollen behält
  mindestens einen natürlichsprachigen Trigger aus IC-1442-1, die zwei unveränderten behalten
  ihre bestehenden Trigger, und **keine** Rolle führt eines der drei verbotenen Komposita.
- **AC-1442.6** Given `tests/routing-llm-eval/roles/`, When
  `python -m pytest -q tests/test_role_routing_eval_catalog.py` läuft, Then sind
  `catalog.generated.yaml` und `promptfooconfig.generated.yaml` frisch regeneriert (`:198-209`
  byte-gleich, `--check` grün) und kein `rc-*`-Fall verweist auf ein entferntes Token-Eigentum.
- **AC-1442.7** Given `tests/test_routing_keyword_overlap_check.py`, When der Test läuft, Then
  ist `len(findings)` an `len(KNOWN_KEYWORD_OVERLAPS)` (**4**) gebunden statt an die Literal-9,
  und `test_all_roles_fixture_reports_all_nine_overlap_tokens` ist entsprechend umbenannt.
  **Warum 9:** der `pall`-Fixture aktiviert über `all_gates=True` alle Rollen, also zählt der
  Check alle neun Config-Token; nach der Schärfung sind es vier.
- **AC-1442.8** Given der Branch, When `python3 scripts/sync.py --check` nach dem Rebaseline
  läuft, Then sind die einzigen geänderten versionierten Artefakte die 18 Dateien der
  PR-B-Liste; `test_ac01_render_identity.py` und
  `test_opencode_v2_surface.py::test_fixture_tree_digests_consistent` sind grün.
- **AC-1442.9** Given der Branch, When
  `python -m pytest -q tests/test_routing_overlap.py tests/test_routing_keyword_overlap_check.py
  tests/test_role_routing_eval_catalog.py tests/test_routing_keywords_language_neutral.py
  tests/test_routing_language_guard.py` läuft, Then grün (inkl. `PHASE0_ALLOW_MAX` unverändert
  bei 17 und `keyword_allow` unverändert).

### #1443 (kein PR)

- **AC-1443.1** Given das Issue, When es geschlossen wird, Then enthält der Kommentar wörtlich
  den Text aus Abschnitt „#1443 — Schließung“ (Wortlaut-Präsenz prüfbar), und es ist keine Datei
  geändert.
- **AC-1443.2** *(Nicht-Regressionsanker, kein Pre-Fix-Rot — m3.)* Given der Branch, When
  `python3 scripts/sync.py --doctor` läuft, Then ist `variable-unreferenced` weiterhin **0** und
  `doctor.dead-variable-code-quality-rules` weiterhin **1** (R10).

### #1444 (PR-C)

- **AC-1444.1** Given `config/provider-capabilities.yaml`, When `unverified_surfaces(caps)` je
  Provider läuft, Then exakt **11** Paare: `Claude` {commands, settings, mcp} (3), `Gemini`
  {commands, skills, settings, mcp} (4), `Opencode` {commands, skills, settings, mcp} (4);
  alle anderen Provider 0.
- **AC-1444.2** Given ein aktives Roster mit diesen Providern, When
  `_surface_unverified_notice(...)` läuft, Then genau 3 Zeilen (eine pro Provider) mit den
  jeweiligen Surface-Namen, deterministisch; der zweite Aufruf ist identisch.
- **AC-1444.3** Given jeder `UNVERIFIED`-und-target-tragende Eintrag, When ein Test `(a)` die
  Länge ≥ 40, `(b)` das Fehlen von `TODO|TBD|FIXME|…`, `(c)` das Vorkommen eines
  Evidenz-Vokabulars (`unverified|not verified|no runtime|missing evidence|source gap|probe|verify`)
  prüft, Then besteht jeder Eintrag; Surfaces ohne Target brauchen keinen Eintrag.
- **AC-1444.4** Given der Branch, When `python3 scripts/sync.py --doctor` läuft, Then bleibt
  `doctor.surface-unverified` bei **11**.
- **AC-1444.5** *(pre-fix rot)* Given der Pre-Fix-Stand, When
  `python3 scripts/sync.py --check 2>&1 | grep -c "surface-unverified"` läuft, Then ist die Zahl
  **0** (rot); nach dem Fix **3** (grün).
- **AC-1444.6** *(N2 — Zähler-Delta)* Given der Branch, When `python3 scripts/sync.py --check`
  läuft, Then ist die Summary **`8 warning(s)`** (5 nach #1441 + 3 Surface-Warnungen) und die
  bestehenden 11 Warnungstypen sind einzeln unverändert; **keine** Rebaseline (das Signal ist
  reine Laufzeitausgabe). Falls ein Test die Zahl `11 warning(s)` pinnt, wird er in diesem PR
  auf 8 aktualisiert (V0 sucht ihn).
- **AC-1444.7** Given der Branch, When
  `python -m pytest -q tests/test_surface_verified_signal.py` läuft, Then grün.

### #1445 (PR-C)

- **AC-1445.1** Given der Branch, When `python3 scripts/consistency-check.py` läuft, Then Exit 0
  mit **0** Warnings.
- **AC-1445.2** *(End-to-End, pre-fix rot)* Given ein Scratch-Repo mit einer neuen Datei
  `tests/fixtures/agents/x.md`, When `python3 scripts/consistency-check.py --changed` läuft,
  Then **kein** `crossrefs.changelog-*`-Finding; mit `agents/1-generic/x.md` → ein Finding.
- **AC-1445.3** Given die Pfadliste
  `["agents/a.md", "commands/b.md", "tests/fixtures/agents/c.md", "tests/fixtures/commands/d.md",
  "docs/agents/e.md", ".claude/agents/f.md"]`, When `_is_agent_or_command` je Pfad läuft, Then
  `True` nur für die ersten zwei.
- **AC-1445.4** Given `config/project-config.schema.json`, When ein Test die `description` des
  `temp-root`-Keys liest, Then steht dort `--basetemp {{TMP_SINK_ABS_PATH}}/<user>/pytest-agent-meta`,
  das Beispiel beginnt mit `{{`, und weder `--basetemp (` noch `/tmp/` kommen vor.
- **AC-1445.5** Given `temp_literals`, When der SHIP-Scan über die Schema-Datei läuft, Then feuert
  weder `temp-literal.sink-relative` noch `temp-literal.system-temp`.
- **AC-1445.6** Given `.meta-config/temp-literal-allowlist.yaml`, When ein Test die Datei liest,
  Then ist `entries` weiterhin `[]`.
- **AC-1445.7** Given der Branch, When
  `python -m pytest -q tests/test_consistency_changelog_scope.py
  tests/test_consistency_temp_literals.py` läuft, Then grün.

### Wellen-Gate

- **AC-W.1** Given alle fünf PRs gemerged, When
  `python3 scripts/sync.py --check && python3 scripts/sync.py --render-standalone --check
  && python3 scripts/sync.py --doctor && python3 scripts/consistency-check.py
  && python3 scripts/consistency-check.py --changed` läuft, Then: `--check` Exit 0 mit
  `8 warning(s)`, 0 `active-set.dangling-mention*` und 0 `routing.keyword-overlap`;
  `--render-standalone --check` Exit 0 (kein stale Standalone-Export); `--doctor` Exit 0 mit
  11 `doctor.surface-unverified` und 1 `doctor.dead-variable-code-quality-rules`; beide
  Consistency-Läufe Exit 0 mit 0 Warnings/Errors.
- **AC-W.2** Given der Branch, When
  `python -m pytest -q tests/test_routing_overlap.py tests/test_routing_keyword_overlap_check.py
  tests/test_role_routing_eval_catalog.py tests/test_routing_keywords_language_neutral.py
  tests/test_routing_language_guard.py tests/test_no_role_routes_in_templates.py
  tests/test_active_set_dangling.py tests/test_consistency_temp_literals.py
  tests/test_surface_verified_signal.py tests/test_standalone_export_in_sync.py
  tests/test_context_budgets.py tests/test_ac01_render_identity.py` läuft, Then grün.
- **AC-W.3** *(m11 — Vollsuite)* Given der Branch, When `python -m pytest -q` läuft, Then grün
  (Baseline-Rotstellen dokumentiert). **Warum:** die Datei-Teil Mengen der übrigen ACs haben
  R3-1 verdeckt — `standalone/` wird von `sync.py --check` nicht abgedeckt
  (`cli_commands.py:597`), und genau diesen Pfad prüft nur
  `tests/test_standalone_export_in_sync.py`. Die Vollsuite ist das Gate, das eine weitere
  unentdeckte generierte Fläche ausschließt; `tests/test_context_budgets.py` bleibt dabei
  unkritisch (4 KB Toleranz, `:46-48,375`).

## Fix-Topologie / Unabhängigkeit

- **PR-A1 → PR-A2a → PR-A2b → PR-B → PR-C** strikt sequenziell; jeder PR zweigt nach dem Merge
  des Vorgängers neu von `main`. Grund: A1/A2a/A2b und B teilen dieselben Rebaseline-Artefakte
  (`generated-file-hashes.json`, `ac01-baseline/hashes.json`, `_FIXTURE_TREES`); ein paralleler
  Schnitt kollidiert beim zweiten Merge. PR-C ist inhaltlich unabhängig, läuft aber sequenziell.
- Innerhalb PR-A1: Detektor (`active_set_refs.py` + Tests) → Guard (`test_no_role_routes_…`) →
  die 14 Template-Texte + Patch-Bumps → `test_active_set_dangling.py`-Pin.
- Innerhalb PR-A2a, PR-A2b und PR-B: genau **ein** Rebaseline-Zyklus über
  `scripts/rebaseline.py` (`step_standalone`/`standalone/**`, `rebaseline.py:182,317-318`).
- Keine öffentliche Schnittstelle, kein Schema, kein Datenmodell. Klassen nach der
  Dateizahl-Matrix: A1 **L** (17), A2a **L** (17), A2b **L** (13), B **L** (18), C **M** (8) —
  jeder PR **≤ 20**, also durchgehend **Bounded** und **kein XL-Zuschnitt**. Der Review-Loop
  bleibt verbindlich.

### Dateiliste PR-A1 (#1441 Quellseite), 17

1. `scripts/lib/consistency/active_set_refs.py` (IC-1441-1)
2. `tests/test_no_role_routes_in_templates.py` (IC-1441-2)
3. `tests/test_active_set_dangling.py` (M5-Pin)
4. `agents/1-generic/code-reviewer.md`
5. `agents/1-generic/agent-meta-manager.md`
6. `agents/1-generic/tester.md`
7. `agents/1-generic/data-engineer.md`
8. `agents/1-generic/api-specialist.md`
9. `agents/1-generic/app-lifecycle-governor.md`
10. `agents/1-generic/concept-architect.md`
11. `agents/1-generic/concept-reviewer.md`
12. `agents/1-generic/dependency-auditor.md`
13. `agents/1-generic/incident-responder.md`
14. `agents/1-generic/log-analyzer.md`
15. `agents/1-generic/prompt-engineer.md`
16. `agents/1-generic/ui-ux-designer.md`
17. `agents/1-generic/validator.md`

Kein `rules/**`, kein `snippets/**`, kein `se-component-requirements.md`, keine
`agent-meta-*-expert`-Datei (ADR-9).

**`validator.md`-Fix (B1-Rest, exakt):** Zeile 100 wird zu

```
{{#if DOD_SECURITY_AUDIT}}- Security audit: true — {{#if ROLE_SECURITY_AUDITOR_ACTIVE}}security-auditor{{else}}security audit{{/if}} mandatory{{/if}}
```

Alle Marker stehen auf einer Zeile (Inline-Form, `marker_problems`-konform). Wirkung: der
Name erscheint nur, wenn Rolle **und** DOD-Flag aktiv sind; sonst steht die neutrale Phrase.
Das behebt zugleich die inhaltliche Fehlaussage, dass ein inaktiver Auditor „mandatory“ sei.

### Dateiliste PR-A2a (#1441 Rebaseline Golden/Hashes), 17

1. `tests/fixtures/slimming-golden/code-reviewer.md`
2. `tests/fixtures/slimming-golden/agent-meta-manager.md`
3. `tests/fixtures/slimming-golden/tester.md`
4. `tests/fixtures/slimming-golden/data-engineer.md`
5. `tests/fixtures/slimming-golden/api-specialist.md`
6. `tests/fixtures/slimming-golden/app-lifecycle-governor.md`
7. `tests/fixtures/slimming-golden/concept-architect.md`
8. `tests/fixtures/slimming-golden/concept-reviewer.md`
9. `tests/fixtures/slimming-golden/dependency-auditor.md`
10. `tests/fixtures/slimming-golden/incident-responder.md`
11. `tests/fixtures/slimming-golden/log-analyzer.md`
12. `tests/fixtures/slimming-golden/prompt-engineer.md`
13. `tests/fixtures/slimming-golden/ui-ux-designer.md`
14. `.meta-config/generated-file-hashes.json`
15. `tests/fixtures/ac01-baseline/hashes.json`
16. `tests/test_project_context_injection_render.py` (nur `_GOLDEN_CORPUS_SHA256:950`)
17. `tests/test_opencode_v2_surface.py` (nur `_FIXTURE_TREES:5613-5617`)

**`validator.md` steht bewusst nicht in A2a (verifiziert):**
`tests/fixtures/slimming-golden/validator.md:85-86` enthält nur
`**Active DoD flags:**` gefolgt von einer Leerzeile — alle `{{#if DOD_*}}`-Zeilen rendern in
diesem Repo zu nichts, und der Golden-Corpus hat kein Frontmatter (der Patch-Bump ist dort
nicht sichtbar). Die Änderung an `validator.md:100` erzeugt damit **keine** Fixture-Differenz.
Der Render-Hash in `ac01-baseline/hashes.json` ändert sich trotzdem (Frontmatter-Version),
aber das ist ein Manifest-Eintrag, keine zusätzliche Datei. Die 13 übrigen
`slimming-golden`-Stems existieren (geprüft).

### Dateiliste PR-A2b (#1441 Rebaseline `standalone/`), 13

`standalone/agents/<role>.md` ist ein getrackter Render von
`agents/1-generic/<role>.md` (`scripts/lib/standalone.py:439-461`: Frontmatter wird entfernt,
Body übernommen, danach `strip_inactive_conditional_blocks`). Die 13 Body-Neutralisierungen
ändern daher 13 getrackte Exporte:

1. `standalone/agents/code-reviewer.md`
2. `standalone/agents/agent-meta-manager.md`
3. `standalone/agents/tester.md`
4. `standalone/agents/data-engineer.md`
5. `standalone/agents/api-specialist.md`
6. `standalone/agents/app-lifecycle-governor.md`
7. `standalone/agents/concept-architect.md`
8. `standalone/agents/concept-reviewer.md`
9. `standalone/agents/dependency-auditor.md`
10. `standalone/agents/incident-responder.md`
11. `standalone/agents/log-analyzer.md`
12. `standalone/agents/prompt-engineer.md`
13. `standalone/agents/ui-ux-designer.md`

`standalone/agents/validator.md` bleibt **unverändert**: der Diff liegt im
`{{#if DOD_SECURITY_AUDIT}}`-Zweig, der in `_CONDITIONAL_FALSE_FLAGS`
(`standalone.py:131-135,461`) false ist.

**Warum ein eigener PR:** `sync.py --check` deckt `standalone/` **nicht** ab — der
Standalone-Pfad läuft nur mit `--render-standalone` (`cli_commands.py:597-603`). Die Frische
erzwingt allein `tests/test_standalone_export_in_sync.py:14-22`
(`sync.py --render-standalone --check`). Zusammen mit A2a wären es 30 Dateien (>20) — deshalb
die Abspaltung.

### Dateiliste PR-B (#1442), 18

1. `config/role-defaults.yaml`
2. `tests/test_routing_overlap.py`
3. `tests/test_routing_keyword_overlap_check.py` (`len(findings) == 9` → `len(KNOWN_KEYWORD_OVERLAPS)`)
4. `tests/test_routing_keywords_language_neutral.py` (Regression für die fünf neuen Keywords; `keyword_allow`/`PHASE0_ALLOW_MAX` unberührt)
5. `tests/routing-llm-eval/roles/catalog.generated.yaml`
6. `tests/routing-llm-eval/roles/promptfooconfig.generated.yaml`
7. `tests/fixtures/slimming-golden/orchestrator.md`
8. `tests/fixtures/compact-golden/orchestrator.md`
9. `tests/fixtures/topology-golden/orchestrator.declared-primary.md`
10. `tests/fixtures/topology-golden/orchestrator.declared-subagent.md`
11. `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md`
12. `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.claude.md`
13. `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md`
14. `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.opencode.md`
15. `.meta-config/generated-file-hashes.json`
16. `tests/fixtures/ac01-baseline/hashes.json`
17. `tests/test_project_context_injection_render.py` (`_GOLDEN_CORPUS_SHA256`)
18. `tests/test_opencode_v2_surface.py` (`_FIXTURE_TREES`)

**Gates, unverändert (nicht in der Dateiliste, aber in AC-1442.9):**
`tests/test_routing_language_guard.py`, `tests/test_role_routing_eval_catalog.py`.

**Messgrundlage (M1):** `grep -l "ideation||" tests/fixtures` liefert genau die 8 Golden-Dateien
(Zeilen 7–14). `tests/orchestration/fixtures/intents.yaml` ist **entfernt** (m8: kein
Konsument; Out-of-Scope-Cleanup, R12). **18 ≤ 20 ⇒ PR-B2 wird nicht benötigt**; der
Split-Trigger bleibt dokumentiert, greift aber nicht.

### Dateiliste PR-C (#1444 + #1445), 8

1. `config/provider-capabilities.yaml` (IC-1444-3, 11 Rationale-Einträge)
2. `scripts/lib/consistency/context_budget.py` (IC-1444-1)
3. `scripts/lib/sync_pipeline.py` (IC-1444-2)
4. `scripts/lib/consistency/crossrefs.py` (IC-1445-1)
5. `config/project-config.schema.json` (IC-1445-2)
6. `tests/test_surface_verified_signal.py` (neu)
7. `tests/test_consistency_changelog_scope.py` (neu)
8. `tests/test_consistency_temp_literals.py` (AC-1445.4/.5)

### Template-Version-Bumps und `based-on` (M4)

Jedes der 14 Templates in PR-A1 erhält einen **Patch-Bump** (`frontmatter.version-bump` ist im
`--changed`-Modus ein ERROR; `tests/test_conventions_platform_cascade.py:100-117` prüft
`based-on`-Drift). Drei 2-platform-Overrides pinnen eine der geänderten Basen:

| Override | `based-on` (Zeile) | Basis in PR-A1 |
|---|---|---|
| `agents/2-platform/hacs-code-reviewer.md` | `1-generic/code-reviewer.md@1.9.4` (:4) | ja |
| `agents/2-platform/hacs-tester.md` | `1-generic/tester.md@2.10.3` (:4) | ja |
| `agents/2-platform/homeassistant-log-analyzer.md` | `1-generic/log-analyzer.md@1.6.1` (:4) | ja |

**Entscheidung (ADR-10):** die drei Pins bleiben **unverändert**. Der Drift-Test prüft nur
`_PLAN_CHANGED_ROLES` (`test_conventions_platform_cascade.py:77-80`) — keine dieser drei Rollen
ist darin; ein Pin-Bump ohne erneute Prüfung der Override-Patches wäre eine unbelegte
Review-Behauptung. Der Rest ist als R11 dokumentiert und im PR-Body zu nennen. Damit bleibt
PR-A1 bei 17 Dateien.

### Aufteilung #1441 in A1 / A2a / A2b — Begründung

Zusammen wären es **47** Dateien (17 Quell-/Testdateien + 17 Golden-/Hash-Artefakte + 13
`standalone/`-Exporte) — weit über der 20er-Grenze. A1 ändert Semantik (Detektor, Guard, Texte,
Versionen); A2a und A2b enthalten nur abgeleitete Artefakte, getrennt nach Fläche (Golden/Hashes
vs. Standalone-Export). Jeder Schritt bleibt ≤20 Dateien und einzeln revertierbar.

## PR-/Commit-Struktur

Conventional Commits, Englisch, Imperativ, ≤72 Zeichen, kein BOM. Jeder Commit trägt im Footer
`**Spec:** docs/specs/2026-12-04-framework-hygiene-wave-spec.md`.

- **PR-A1:** Branch `fix/hygiene-1441-mentions-2026-12-04` ab `origin/main`.
  1. `fix(consistency): skip provenance blocks and comments in the mention scan`
  2. `test(templates): guard inactive role mentions by active-set scope`
  3. `fix(templates): neutralise inactive role mentions` (14 Templates + Patch-Bumps)
  4. `test(active-set): repin dangling mention pairs after neutralisation`
  PR-Body: `Part of #1441` (A2b schließt).
- **PR-A2a:** Branch `chore/hygiene-1441-rebaseline-2026-12-04`, nach Merge von A1.
  1. `chore: rebaseline agent renders for neutralised mentions` (Dateien 1–17)
  PR-Body: `Part of #1441`.
- **PR-A2b:** Branch `chore/hygiene-1441-standalone-2026-12-04`, nach Merge von A2a.
  1. `chore: rebaseline standalone exports for neutralised mentions` (13 Dateien)
  PR-Body: `Closes #1441`.
- **PR-B:** Branch `fix/hygiene-1442-keywords-2026-12-04`, nach Merge von A2b.
  1. `fix(routing): sharpen five ambiguous role keywords`
  2. `test(routing): pin language-neutral keywords and eval corpus`
  3. `chore: regenerate routing eval corpus and orchestrator goldens`
  PR-Body: `Closes #1442`.
- **PR-C:** Branch `fix/hygiene-1444-1445-signals-2026-12-04`, nach Merge von B.
  1. `fix(sync): surface unverified provider surfaces at build time`
  2. `docs(config): document per-surface verification rationale`
  3. `fix(consistency): scope the changelog check to artifact roots`
  4. `docs(schema): use the sink placeholder for the pytest temp example`
  PR-Body: `Closes #1444, #1445`.
- **#1443:** kein PR, nur der Issue-Kommentar.
- **Kein Repo-Bump-Commit.** Merge ausschließlich als echter Merge-Commit (`--no-ff`), nur bei
  vollständig grüner CI; kein Squash/Rebase/Force.

## #1443 — Schließung

Auszuführender Kommentar (wörtlich, danach `closed as not planned`):

```
Closing as consumer-only, not a framework defect (verified at efe971e2).

- `sync.py --doctor` reports `variable-unreferenced` = 0 in this repository. The detector
  (`scripts/lib/doctor_detectors.py:576-593`) only iterates keys present in the project's own
  `variables:` block, so an unused framework-side variable cannot show up here.
- The 18 keys registered in `scripts/lib/consistency/placeholders.py:54-61` without a
  `{{KEY}}` consumer are registry entries, not dead code: they resolve only in consumer
  projects that set them, and removing them would break those projects.
- `TEST_ENV_NOTES` does not exist anywhere in this repository (0 matches across all files).
- `CODE_QUALITY_RULES` is already tracked as its own known issue
  (`config/known-issues.yaml:331-342`, `dead-variable-code-quality-rules`), so the one real
  finding stays visible and is not hidden by closing this issue.

Residual risk: `doctor.dead-variable-code-quality-rules` remains open and is deliberately not
fixed by the 2026-12-04 framework hygiene wave. Retiring the variable needs a separate
framework decision and its own change.

No code change.
```

## V0 — Preflight (pro PR, vor dem ersten Commit)

Auf dem jeweiligen Basis-Commit sind **alle** Angaben neu zu verifizieren.

1. `git rev-parse HEAD` notieren, mit `efe971e2` vergleichen; Abweichung als Drift in den PR-Body.
2. Sechs Gates als Baseline: `sync.py --check`, `sync.py --render-standalone --check`,
   `sync.py --doctor`, `consistency-check.py`, `consistency-check.py --changed`,
   `pytest -q tests/test_routing_overlap.py`. Erwartet: alle Exit 0.
3. #1441: `sync.py --check 2>&1 | grep -c "active-set.dangling-mention "` → **72**;
   `grep -c "dangling-mention-frontmatter"` → **6**;
   `sync.py --check 2>&1 | grep "dangling-mention" | grep -v "/agents/"` → leer;
   `grep -c "agent-meta-provenance" .gemini/agents/*-expert.md` → 6;
   `python3 -c "from lib.active_set import compute_active_set; …"` → `validator` in `.roles`,
   `se-component-requirements` **nicht**.
4. #1442: `grep -n "priority" config/role-defaults.yaml` (0);
   `grep -n "len(findings) == 9" tests/test_routing_keyword_overlap_check.py`;
   `grep -l "ideation||" tests/fixtures | wc -l` (8);
   `grep -c "rc-a11y" tests/routing-llm-eval/roles/catalog.generated.yaml`;
   `python3 -m pytest -q tests/test_routing_keywords_language_neutral.py` (grün, 17 Einträge).
5. #1444: `grep -n "UNVERIFIED" config/provider-capabilities.yaml`;
   `sync.py --doctor 2>&1 | grep -c "surface-unverified"` (11);
   `sync.py --check 2>&1 | tail -5` → `11 warning(s)` als Pre-Fix-Zähler notieren und per
   `grep -rn "11 warning"` prüfen, ob ein Test die Zahl pinnt.
6. #1445: `consistency-check.py` (genau 1 Warning); `grep -n "temp-root" config/project-config.schema.json`;
   `cat .meta-config/temp-literal-allowlist.yaml`.
7. `grep -n "version:" agents/1-generic/{code-reviewer,agent-meta-manager,tester,data-engineer,api-specialist,app-lifecycle-governor,concept-architect,concept-reviewer,dependency-auditor,incident-responder,log-analyzer,prompt-engineer,ui-ux-designer,validator}.md`
   als Bump-Ausgangsstand notieren; `git ls-files standalone/agents | wc -l` und
   `python3 scripts/sync.py --render-standalone --check` als Standalone-Ausgangsstand.
8. Jede genannte `datei:zeile` per `grep -n`/`sed -n` gegenlesen; Abweichungen im PR-Body.

## Risiken

- **R1 — Rebaseline-Umfang #1441.** Drei Flächen, drei PRs: 13 Templates ändern ihren Body und
  liegen im `slimming-golden`-Corpus (A2a), alle 14 ändern ihre Version und damit die
  `ac01-baseline`-Hashes (bis zu 126 Hash-Zeilen = 14 × 9 Provider) plus zwei Digest-Literale
  (A2a), und 13 Templates ändern ihren getrackten `standalone/`-Export (A2b). Mitigation:
  AC-1441.8/.12/.13 nennen die exakten Allowlists; Rebaseline nur über `scripts/rebaseline.py`
  (`step_standalone`/`standalone/**`, `rebaseline.py:182,317-318`).
- **R2 — Routing-Blast-Radius (#1442).** Keywords wirken auf `INTENT_ROUTING_TABLE`
  (`config.py:3773`), die route_intent-Tool-Definition (`agents.py`), `routing-details.md` × 9
  Provider (`intent_routing.py:217`) und den Rollen-Eval-Korpus. Mitigation: AC-1442.3/.5/.6,
  AC-1442.8.
- **R3 — Detektor-Schwächung (#1441).** Ein Provenance-Skip könnte zu breit greifen.
  Mitigation: zeilen- und schlüsselgebunden; AC-1441.6/.7 pinnen Kommentar- vs. Prosa-Zeile.
- **R4 — Guard-Interaktion (#1441).** Die neue Prüfklasse teilt Helfer mit dem Route-Guard.
  Mitigation: unveränderte Helfer, AC-1441.9 fährt die volle Datei.
- **R5 — Surface-Signal-Rauschen und Zähler (#1444).** Drei neue Warnungen heben die Summary
  von 5 auf 8 (nach #1441). Mitigation: AC-1444.2 (Zeilenzahl), AC-1444.6 (exakter Zähler), V0-Schritt 5 (suche
  nach Tests, die `11 warning(s)` pinnen).
- **R6 — Kein Repo-Bump ⇒ verzögerte Auslieferung.** Bewusst akzeptiert (ADR-6).
- **R7 — Evidenz-Drift.** Zeilen gegen einen lokalen HEAD geprüft; Issue-Texte veraltet.
  Mitigation: V0 + Drift-Liste.
- **R8 — Schema-Wortlaut vs. Allowlist (#1445).** Mitigation: AC-1445.6 pinnt die leere
  Allowlist, ADR-7 die Beispielform.
- **R9 — Absichtlich kein `routing.priority`.** Verworfen (Q4/ADR-2).
- **R10 — #1443-Restwarnung.** `doctor.dead-variable-code-quality-rules` bleibt WARNING.
- **R11 — `based-on`-Drift (#1441).** Drei Overrides pinnen steigende Basen; kein Test erzwingt
  den Abgleich (ADR-10). Im PR-Body benannt.
- **R12 — Veraltete `intents.yaml` (m8).** Die Fixture dokumentiert
  `Architektur`→`ideation`, das nach IC-1442-1 nicht mehr stimmt. Sie hat keinen Konsumenten
  und bleibt in dieser Welle unberührt; als Out-of-Scope-Cleanup im PR-B-Body zu vermerken.

## Offene Fragen (je genau ein Default)

- **Q1 — Wie viele PRs für #1441?**
  *Default:* drei (A1 17 Quellseite, A2a 17 Golden/Hashes, A2b 13 `standalone/`-Exporte), weil
  zusammen 47 Dateien die 20er-Grenze reißen und `standalone/` ein eigenes Gate besitzt
  (`--render-standalone --check`, von `sync.py --check` nicht abgedeckt). Trade-off: zwei
  Merges mehr; dafür bleibt jede Fläche isoliert prüfbar und einzeln revertierbar.
- **Q2 — #1441 Fix-Stil: Guards oder neutrale Formulierung?**
  *Default:* neutral formulieren, wo der Rollenname nicht der Inhalt ist; `{{#if ROLE_…}}` nur,
  wo der bedingte Zweig eigenen Inhalt trägt (validator.md ist der Musterfall: Guard **plus**
  neutraler `else`-Zweig). Trade-off: Neutralisierung verliert den exakten Namen; Guards blähen
  Templates auf.
- **Q3 — #1441 Provenance: Detektor-Skip oder Keys verschieben?**
  *Default:* Detektor-Skip, jetzt für **beide** Formen (Frontmatter und Body-Kommentar).
  Verschieben bräche `template-auditor`/`agent-meta-manager`. Trade-off: zwei Sonderfälle im
  Detektor gegen einen Bruch bestehender Konsumenten.
- **Q4 — #1442: Keywords schärfen oder `routing.priority` einführen?**
  *Default:* Keywords schärfen (finale, sprachneutrale Strings in IC-1442-1). Trade-off:
  Render-Churn gegen einen Warnungs-Fix ohne Routing-Verbesserung.
- **Q5 — #1444 Signal: Sync-Warnung oder Artefakt-Caveat?**
  *Default:* Sync-Warnung (Zähler 5 → 8, AC-1444.6). Trade-off: flüchtige Warnung gegen null
  Render-Effekt.
- **Q6 — #1445 Matcher: auf Artefakt-Wurzeln begrenzen oder Fixtures ausschließen?**
  *Default:* auf `agents/`/`commands/` begrenzen. Trade-off: neue Artefakt-Wurzeln müssen
  bewusst ergänzt werden.
- **Q7 — #1443: jetzt schließen oder mit der Auslieferung?**
  *Default:* sofort schließen. Trade-off: R10 ist vor dem Merge sichtbar dokumentiert.

(Guard-Scope und Keyword-Sprachneutralität sind **nicht** offen: entschieden durch Messung bzw.
eingefrorenen Ratchet — ADR-9/ADR-11.)

## ADRs (Entscheidungen dieses Specs)

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1441 | Provenance ist keine Rollen-Mention — Frontmatter-Keys **und** `<!-- agent-meta-provenance: -->`-Body-Kommentare; zeilenweise | 6 WARNINGs + 6 INFOs verschwinden, Body-Mentions bleiben; zwei dokumentierte Grenzen |
| **ADR-2** | #1442 | Keywords werden geschärft, kein `routing.priority` | Routing-Signal eindeutig; Render-Churn |
| **ADR-3** | #1441 | Ein Template-Guard statt 72 Einzel-Fixes ohne Netz | Regression testbar |
| **ADR-4** | #1444 | Surface-Zustand wird Build-Zeit-Signal, nicht Artefakt-Text | Null Render-Effekt; Warnungszähler 5 → 8 |
| **ADR-5** | #1443 | Issue wird geschlossen, nicht implementiert | Kein Code; Restwarnung sichtbar |
| **ADR-6** | Welle | Kein Repo-Bump, fünf sequenzielle PRs, echter Merge-Commit | Auslieferung beim nächsten Sync/Release |
| **ADR-7** | #1445 | `--basetemp {{TMP_SINK_ABS_PATH}}/<user>/…` statt `/tmp/…` oder Allowlist | Weder `sink-relative` noch `system-temp` |
| **ADR-8** | #1445 | Changelog-Check gilt nur für `agents/` und `commands/` | Fixtures erzeugen kein Finding |
| **ADR-9** | #1441 | Guard-Scope = **`compute_active_set(...).roles`** (post-gate) + eigene Plattform-Overrides (`agent-meta-*`); Rules, Snippets, fremde Plattformen ausgeschlossen | `se-component-requirements` fällt raus, `validator` kommt rein; 17 Dateien; kein Fix ohne Produktionsbefund |
| **ADR-10** | #1441 | `based-on`-Pins der drei Overrides bleiben unverändert | Kein stiller Bruch, kein unbelegter Review-Anspruch; R11 |
| **ADR-11** | #1442 | Neue Keywords sind ASCII/sprachneutral (kein Umlaut/ß, kein Stoplist-Wort), `keyword_allow` bleibt unangetastet | Guard-Ratchet bleibt bei 17; `test_routing_keywords_language_neutral.py` pinnt die fünf Rollen |

## Trace-Anker

`spec-id: SPEC-framework-hygiene-wave-2026-12-04`

Der Plan trägt als Trace-Verweis einen reinen Pfad:
`**Spec:** docs/specs/2026-12-04-framework-hygiene-wave-spec.md` (der Validator prüft
`(project_root / ref).exists()`, `spec_plan.py:409-431`); die `spec-id` steht zusätzlich als
Text/Trace-Anker im Plan. Kein `**Spec:** SPEC-…`-Kurzform-Eintrag.
