# Template-Audit — L0-Baseline aller Agent-Templates (#1696, 2026-12-31)

> Status: ABGESCHLOSSEN

- **Issue:** #1696 — „audit(agents): L0 baseline of all 116 agent templates — quality findings, optimization levers and token savings“
- **Datum:** 2026-12-31 · **Basis-Commit:** `b0dc1a50` (origin/main) · **Auditor:** `template-auditor` (read-only)
- **Methode:** deterministischer L0-Scan (Python 3, Stdlib + PyYAML), **keine LLM-Aufrufe**
- **Scope:** `agents/1-generic` (99 Rollen-Templates + 3 Reservedateien) und `agents/2-platform` (18 Templates) = **117 Templates**

<!-- template-audit: corpus=sha256:361c91718fb56fd958dd7cc4c9a09c6210acccc3a3b8a68cf22da309462ae826 templates=99 roles=99 date=2026-12-31 auditor=template-auditor -->

## Methode

Der Scan lief ad hoc aus der Worktree-Wurzel (`python3`, Python 3.9-kompatibel) und nutzte die
Repo-eigene Discovery (`sys.path.insert(0, 'scripts'); from lib.discovery import scan_role_tree,
corpus_digest`). Jede Messung ist deterministisch wiederholbar; alle Befunde tragen eine
`datei:zeile`-Quelle.

- **Rollen-Templates (Discovery):** `corpus_digest(Path('.'))` → Digest `sha256:361c91718fb56fd958dd7cc4c9a09c6210acccc3a3b8a68cf22da309462ae826`, `99` Templates / `99` Rollen (nur `agents/1-generic`, ohne `_`-Reservedateien und ohne Domänen-Unterordner — es existieren aktuell keine Domänen-Ordner).
- **Plattform-Overrides:** `agents/2-platform/*.md` = 18 Dateien (10 `extends:`-Patches, 8 Full-Replacements).
- **PF-Kanonische-Sektionen (Heuristik, explizit):** deterministische Regex-Suche über Markdown-Überschriften (`#`…`######`) und XML-Tags (`<persona>`, `<workflow>`, `<context>`, `<constraints>`, `<output_contract>`). Akzeptierte Synonyme: *Purpose/Zweck* = Überschrift mit purpose/zweck/role/rolle/responsibility/mission/goal/ziel/expertise/aufgaben **oder** erste H1-Überschrift **oder** `<persona>`; *Boundaries/Grenzen* = Überschrift mit boundar/grenzen/scope/rights and write/out of scope/limits; *Workflow/Ablauf* = Überschrift mit workflow/ablauf/process/verfahren/procedure/phase(n)/schritt(e)/steps **oder** `<workflow>`; *Output contract/Ausgabe* = Überschrift/Tag `<output_contract>`/output schema/json output/response envelope **oder** vorhandener `STATUS:`-Marker; *Don'ts/Verbote* = Überschrift don'ts/donts/verbote/constraints/prohibition/banned/safety rules **oder** `<constraints>`; *Project context/Projektkontext* = Überschrift project context/projektkontext/kontext/code-konventionen **oder** `<context>` **oder** `{{PROJECT_CONTEXT}}`; *Language/Sprache* = Überschrift Language/Sprache **oder** `**Language:**`/`**Sprache:**`-Zeile **oder** `language.md`-Verweis. Fehlende Sektionen werden mit `datei:1` verankert (Abwesenheit hat keine Zeile). `extends:`-Plattformdateien werden nicht geprüft, weil sie nur Patches tragen und den Vertrag von der Basis erben.
- **Provider-Agnostik:** Scan aller Zeilen in `agents/1-generic/**` außerhalb der Frontmatter; Platzhalter `{{…}}` werden vor der Literal-Suche maskiert; mengenmäßig geprüft wurden `.claude/`, `.gemini/`, `.opencode/`, `.agents/`, `Claude Code`, `Gemini`, `Opencode`, `Copilot`, `Continue`, `Mammouth` sowie ergänzend `Anthropic`, `OpenAI`, `Claude` (als Literal-Kategorie dokumentiert). Beispielblöcke mit `> **Example (provider-specific):**` werden als Kategorie markiert; Provider-Verzweigungen (`provider ==`) werden separat gesucht.
- **Sprachregeln (Heuristik):** Zerlegung des Bodys (ohne Frontmatter und Code-Fences) in Sektionen an Markdown-Überschriften und XML-Block-Tags; Sektionen mit < 25 Wörtern werden ignoriert. DE-Marker = `_DE_MARKERS` aus `scripts/lib/consistency/template_rubric.py`; EN-Marker = eine feste Menge häufiger englischer Funktionswörter (`the, and, is, are, not, with, for, from, to, of, in, on, at, by, this, that, when, which, who, while, …`). Eine Sektion gilt als DE-dominant, wenn sie ≥ 4 DE-Marker und mehr DE- als EN-Marker hat; analog EN-dominant. **Gemischt** = mindestens eine DE-dominante und mindestens eine EN-dominante Sektion; **Englisch-only** = nur EN-dominante Sektionen. 10 `extends:`-Patches haben keinen Body außerhalb der YAML-Patches und werden als geerbt behandelt.
- **Veraltete Verweise:** Repo-relative Pfade der Präfixe `rules/`, `snippets/`, `docs/`, `scripts/`, `config/`, `agents/`, `templates/`, `howto/`, `schemas/` mit Dateiendung (`.md/.py/.yaml/.yml/.json/.sh/.txt`) werden per `os.path.exists` geprüft; Tokens mit `{{`, `*`, `<`, `>`, URLs werden übersprungen. Zielprojekt-Doku-Pfade in `agents/2-platform` (z. B. `docs/index.md` in `homeassistant-documenter`) sind Zielprojekt-Beispiele und werden nicht als Framework-Fehler gezählt. Zusätzlich geprüft: Balance von `{{#if`/`{{/if}}` und Wohlgeformtheit von `{{%NAME%}}`-Escapes.
- **Severity-Modell:** `Blocker (P0)` = vertragsbrechend (Pflichtfelder/Tools/Platzhalter kaputt), `Mittel (P1)` = Verhaltens-/Risiko- oder Vertragsverstoß mit Wirkung, `Niedrig (P2)` = Hygiene-/Konsistenz-/Rubrik-Lücke, `Info (P3)` = Dokumentations-/Beobachtungsbefund ohne akuten Handlungsbedarf.

## Inventar

**Gruppen-Split (gemessen):**

| Gruppe | Templates | Bytes | Zeilen |
|---|---:|---:|---:|
| `agents/1-generic` (Rollen) | 99 | 816278 | 16114 |
| `agents/2-platform` | 18 | 93685 | 1942 |
| **Summe** | **117** | **909963** | **18056** |

- Nicht als Rolle gezählt: 3 Reservedateien in `agents/1-generic` (`_README.md`, `_reference-agent.md`, `_wf-orchestrator-reference.md`) und 1 Datei in `agents/0-external`.
- **Abweichung zur Issue-Formulierung:** Der Issue-Titel nennt 116 Templates; der aktuelle Baum enthält **117** Rollen-Templates (99 generische + 18 Plattform). Der Korpus-Digest deckt definitionsgemäß nur die 99 generischen Rollen ab (`templates=99 roles=99`).
- **Größen-Optimierungshebel (gemessen):** Gesamtkorpus 909963 Bytes / 18056 Zeilen. Größte Templates: `agents/1-generic/orchestrator.md` (66.639 Bytes / 674 Zeilen), `agents/1-generic/agent-meta-manager.md` (19.993 Bytes / 268 Zeilen), `agents/1-generic/se-component-requirements.md` (16.525 Bytes / 301 Zeilen), `agents/1-generic/security-auditor.md` (16.361 Bytes / 244 Zeilen), `agents/1-generic/documenter.md` (13.456 Bytes / 211 Zeilen). Drei Templates überschreiten den Soft-Cap (300 Zeilen bzw. 20.480 Bytes) — siehe Cluster `Größe / Optimierung`.
- **Vollständige Template-Liste:**

| Rolle | Gruppe | Pfad | Bytes | Zeilen |
|---|---|---|---:|---:|
| `accessibility-specialist` | 1-generic | `agents/1-generic/accessibility-specialist.md` | 9186 | 184 |
| `agent-meta-manager` | 1-generic | `agents/1-generic/agent-meta-manager.md` | 19993 | 268 |
| `agent-meta-scout` | 1-generic | `agents/1-generic/agent-meta-scout.md` | 5279 | 123 |
| `ai-governance-engineer` | 1-generic | `agents/1-generic/ai-governance-engineer.md` | 8383 | 147 |
| `ai-observability-engineer` | 1-generic | `agents/1-generic/ai-observability-engineer.md` | 8793 | 152 |
| `ai-security-guardian` | 1-generic | `agents/1-generic/ai-security-guardian.md` | 7118 | 133 |
| `api-specialist` | 1-generic | `agents/1-generic/api-specialist.md` | 6729 | 158 |
| `app-lifecycle-governor` | 1-generic | `agents/1-generic/app-lifecycle-governor.md` | 5181 | 120 |
| `backend-reviewer` | 1-generic | `agents/1-generic/backend-reviewer.md` | 4240 | 100 |
| `bug-feature-analyzer` | 1-generic | `agents/1-generic/bug-feature-analyzer.md` | 5234 | 150 |
| `chaos-engineer` | 1-generic | `agents/1-generic/chaos-engineer.md` | 9463 | 136 |
| `code-reviewer` | 1-generic | `agents/1-generic/code-reviewer.md` | 12340 | 259 |
| `concept-architect` | 1-generic | `agents/1-generic/concept-architect.md` | 6929 | 149 |
| `concept-reviewer` | 1-generic | `agents/1-generic/concept-reviewer.md` | 10424 | 214 |
| `concept-specifier` | 1-generic | `agents/1-generic/concept-specifier.md` | 7894 | 154 |
| `context-engineer` | 1-generic | `agents/1-generic/context-engineer.md` | 8122 | 148 |
| `control-framework-assessor` | 1-generic | `agents/1-generic/control-framework-assessor.md` | 12693 | 178 |
| `copyeditor` | 1-generic | `agents/1-generic/copyeditor.md` | 7355 | 151 |
| `data-engineer` | 1-generic | `agents/1-generic/data-engineer.md` | 6834 | 164 |
| `database-engineer` | 1-generic | `agents/1-generic/database-engineer.md` | 6014 | 151 |
| `database-reviewer` | 1-generic | `agents/1-generic/database-reviewer.md` | 5329 | 109 |
| `dependency-auditor` | 1-generic | `agents/1-generic/dependency-auditor.md` | 9632 | 185 |
| `design-system-architect` | 1-generic | `agents/1-generic/design-system-architect.md` | 7028 | 133 |
| `developer` | 1-generic | `agents/1-generic/developer.md` | 8863 | 177 |
| `devops-engineer` | 1-generic | `agents/1-generic/devops-engineer.md` | 8485 | 215 |
| `docker` | 1-generic | `agents/1-generic/docker.md` | 5434 | 140 |
| `documenter` | 1-generic | `agents/1-generic/documenter.md` | 13456 | 211 |
| `e2e-tester` | 1-generic | `agents/1-generic/e2e-tester.md` | 7177 | 167 |
| `effort-estimator` | 1-generic | `agents/1-generic/effort-estimator.md` | 8069 | 146 |
| `explorer` | 1-generic | `agents/1-generic/explorer.md` | 7058 | 151 |
| `export-manager` | 1-generic | `agents/1-generic/export-manager.md` | 5094 | 137 |
| `feedback` | 1-generic | `agents/1-generic/feedback.md` | 4338 | 116 |
| `fraud-risk-assessor` | 1-generic | `agents/1-generic/fraud-risk-assessor.md` | 8637 | 151 |
| `frontend-component-engineer` | 1-generic | `agents/1-generic/frontend-component-engineer.md` | 6387 | 110 |
| `frontend-reviewer` | 1-generic | `agents/1-generic/frontend-reviewer.md` | 4490 | 103 |
| `git` | 1-generic | `agents/1-generic/git.md` | 11956 | 244 |
| `ideation` | 1-generic | `agents/1-generic/ideation.md` | 7165 | 191 |
| `incident-responder` | 1-generic | `agents/1-generic/incident-responder.md` | 7595 | 151 |
| `intern-developer` | 1-generic | `agents/1-generic/intern-developer.md` | 4054 | 77 |
| `junior-developer` | 1-generic | `agents/1-generic/junior-developer.md` | 4519 | 127 |
| `knowledge-curator` | 1-generic | `agents/1-generic/knowledge-curator.md` | 4536 | 108 |
| `knowledge-gardener` | 1-generic | `agents/1-generic/knowledge-gardener.md` | 3782 | 89 |
| `knowledge-indexer` | 1-generic | `agents/1-generic/knowledge-indexer.md` | 4109 | 130 |
| `knowledge-ingestor` | 1-generic | `agents/1-generic/knowledge-ingestor.md` | 6292 | 146 |
| `knowledge-linter` | 1-generic | `agents/1-generic/knowledge-linter.md` | 3880 | 87 |
| `knowledge-migrator` | 1-generic | `agents/1-generic/knowledge-migrator.md` | 6013 | 125 |
| `knowledge-querier` | 1-generic | `agents/1-generic/knowledge-querier.md` | 3972 | 100 |
| `llm-evaluator` | 1-generic | `agents/1-generic/llm-evaluator.md` | 8742 | 156 |
| `log-analyzer` | 1-generic | `agents/1-generic/log-analyzer.md` | 5869 | 163 |
| `mammouth-expert` | 1-generic | `agents/1-generic/mammouth-expert.md` | 3582 | 94 |
| `memory-architect` | 1-generic | `agents/1-generic/memory-architect.md` | 8101 | 147 |
| `meta-doctor` | 1-generic | `agents/1-generic/meta-doctor.md` | 7924 | 148 |
| `meta-feedback` | 1-generic | `agents/1-generic/meta-feedback.md` | 4097 | 120 |
| `meta-optimizer` | 1-generic | `agents/1-generic/meta-optimizer.md` | 6579 | 118 |
| `openscad-developer` | 1-generic | `agents/1-generic/openscad-developer.md` | 4018 | 124 |
| `orchestrator` | 1-generic | `agents/1-generic/orchestrator.md` | 66639 | 674 |
| `performance-optimizer` | 1-generic | `agents/1-generic/performance-optimizer.md` | 6749 | 169 |
| `planner` | 1-generic | `agents/1-generic/planner.md` | 12977 | 257 |
| `plugin-lifecycle-manager` | 1-generic | `agents/1-generic/plugin-lifecycle-manager.md` | 4630 | 109 |
| `principal-developer` | 1-generic | `agents/1-generic/principal-developer.md` | 9253 | 188 |
| `privacy-compliance-officer` | 1-generic | `agents/1-generic/privacy-compliance-officer.md` | 9028 | 150 |
| `product-manager` | 1-generic | `agents/1-generic/product-manager.md` | 5132 | 139 |
| `prompt-engineer` | 1-generic | `agents/1-generic/prompt-engineer.md` | 10153 | 183 |
| `prompt-governor` | 1-generic | `agents/1-generic/prompt-governor.md` | 6317 | 144 |
| `proofreader` | 1-generic | `agents/1-generic/proofreader.md` | 6530 | 142 |
| `provider-expert` | 1-generic | `agents/1-generic/provider-expert.md` | 3748 | 115 |
| `rag-engineer` | 1-generic | `agents/1-generic/rag-engineer.md` | 7974 | 151 |
| `red-team-agent` | 1-generic | `agents/1-generic/red-team-agent.md` | 9385 | 149 |
| `refactoring-specialist` | 1-generic | `agents/1-generic/refactoring-specialist.md` | 6842 | 157 |
| `release` | 1-generic | `agents/1-generic/release.md` | 7481 | 163 |
| `reproducible-builds-engineer` | 1-generic | `agents/1-generic/reproducible-builds-engineer.md` | 9446 | 136 |
| `requirements` | 1-generic | `agents/1-generic/requirements.md` | 4827 | 117 |
| `risk-based-audit-planner` | 1-generic | `agents/1-generic/risk-based-audit-planner.md` | 8608 | 152 |
| `se-architect` | 1-generic | `agents/1-generic/se-architect.md` | 7781 | 135 |
| `se-component-requirements` | 1-generic | `agents/1-generic/se-component-requirements.md` | 16525 | 301 |
| `se-critic` | 1-generic | `agents/1-generic/se-critic.md` | 7953 | 138 |
| `se-developer` | 1-generic | `agents/1-generic/se-developer.md` | 9825 | 221 |
| `se-integration-and-test-manager` | 1-generic | `agents/1-generic/se-integration-and-test-manager.md` | 12817 | 304 |
| `se-interface-mgr` | 1-generic | `agents/1-generic/se-interface-mgr.md` | 7803 | 187 |
| `se-junior-developer` | 1-generic | `agents/1-generic/se-junior-developer.md` | 8936 | 204 |
| `se-requirements` | 1-generic | `agents/1-generic/se-requirements.md` | 9678 | 207 |
| `se-senior-developer` | 1-generic | `agents/1-generic/se-senior-developer.md` | 7573 | 160 |
| `se-termination` | 1-generic | `agents/1-generic/se-termination.md` | 8490 | 188 |
| `se-test-engineer` | 1-generic | `agents/1-generic/se-test-engineer.md` | 7924 | 167 |
| `se-testreviewer` | 1-generic | `agents/1-generic/se-testreviewer.md` | 8258 | 183 |
| `se-validator` | 1-generic | `agents/1-generic/se-validator.md` | 8501 | 220 |
| `se-verifier` | 1-generic | `agents/1-generic/se-verifier.md` | 10788 | 215 |
| `secrets-manager` | 1-generic | `agents/1-generic/secrets-manager.md` | 9057 | 148 |
| `security-auditor` | 1-generic | `agents/1-generic/security-auditor.md` | 16361 | 244 |
| `senior-developer` | 1-generic | `agents/1-generic/senior-developer.md` | 8286 | 184 |
| `sre-engineer` | 1-generic | `agents/1-generic/sre-engineer.md` | 7578 | 154 |
| `technical-writer` | 1-generic | `agents/1-generic/technical-writer.md` | 5277 | 128 |
| `template-auditor` | 1-generic | `agents/1-generic/template-auditor.md` | 8906 | 191 |
| `test-executor` | 1-generic | `agents/1-generic/test-executor.md` | 7454 | 131 |
| `tester` | 1-generic | `agents/1-generic/tester.md` | 6729 | 163 |
| `ui-reviewer` | 1-generic | `agents/1-generic/ui-reviewer.md` | 4519 | 100 |
| `ui-ux-designer` | 1-generic | `agents/1-generic/ui-ux-designer.md` | 4150 | 120 |
| `ux-researcher` | 1-generic | `agents/1-generic/ux-researcher.md` | 8501 | 148 |
| `validator` | 1-generic | `agents/1-generic/validator.md` | 6423 | 143 |
| `agent-meta-claude-expert` | 2-platform | `agents/2-platform/agent-meta-claude-expert.md` | 1697 | 38 |
| `agent-meta-continue-expert` | 2-platform | `agents/2-platform/agent-meta-continue-expert.md` | 1945 | 38 |
| `agent-meta-copilot-expert` | 2-platform | `agents/2-platform/agent-meta-copilot-expert.md` | 1874 | 38 |
| `agent-meta-developer` | 2-platform | `agents/2-platform/agent-meta-developer.md` | 8816 | 180 |
| `agent-meta-gemini-expert` | 2-platform | `agents/2-platform/agent-meta-gemini-expert.md` | 1891 | 38 |
| `agent-meta-mammouth-expert` | 2-platform | `agents/2-platform/agent-meta-mammouth-expert.md` | 4468 | 101 |
| `agent-meta-opencode-expert` | 2-platform | `agents/2-platform/agent-meta-opencode-expert.md` | 1694 | 37 |
| `hacs-code-reviewer` | 2-platform | `agents/2-platform/hacs-code-reviewer.md` | 4850 | 40 |
| `hacs-developer` | 2-platform | `agents/2-platform/hacs-developer.md` | 8346 | 106 |
| `hacs-devops-engineer` | 2-platform | `agents/2-platform/hacs-devops-engineer.md` | 1584 | 22 |
| `hacs-release` | 2-platform | `agents/2-platform/hacs-release.md` | 3883 | 35 |
| `hacs-tester` | 2-platform | `agents/2-platform/hacs-tester.md` | 3208 | 44 |
| `homeassistant-developer` | 2-platform | `agents/2-platform/homeassistant-developer.md` | 9209 | 183 |
| `homeassistant-documenter` | 2-platform | `agents/2-platform/homeassistant-documenter.md` | 10537 | 264 |
| `homeassistant-log-analyzer` | 2-platform | `agents/2-platform/homeassistant-log-analyzer.md` | 7884 | 187 |
| `sharkord-developer` | 2-platform | `agents/2-platform/sharkord-developer.md` | 5287 | 111 |
| `sharkord-docker` | 2-platform | `agents/2-platform/sharkord-docker.md` | 6795 | 189 |
| `sharkord-release` | 2-platform | `agents/2-platform/sharkord-release.md` | 9717 | 291 |

## Baseline-Kriterien

| Kriterium | Messung | Ergebnis (gemessen) |
|---|---|---|
| 1. Inventar | 99 generische Rollen + 18 Plattform-Templates; Reservedateien separat | 117 Templates; Digest `sha256:361c91718fb56fd958dd7cc4c9a09c6210acccc3a3b8a68cf22da309462ae826` |
| 2. Frontmatter | Pflicht `name`/`version`/`description`; `description` ≤ 160; `prompt_mode`; kein `model:`; `tools:` (leer nur mit `extends:`); SemVer/nicht 0.x; `based-on:`-Pins | Pflichtfelder 117/117 vorhanden; `model:` 0; `tools` leer ohne `extends` 0; `prompt_mode` fehlt in 22 (Niedrig); 0.x in 10 (Niedrig); `description` > 160 in 4 Plattform-Dateien (Mittel); 18/18 `based-on`-Pins stimmen mit der Basisversion überein (0 Drift) |
| 3. Pflichtsektionen | Output-Marker (`STATUS:`, `RESULT:`, `ARTIFACTS:`); Extension-Hook (`{{EXTENSION_DIR}}`); 7 kanonische Sektionen (Heuristik siehe Methode) | 99/99 generische Templates haben alle 3 Marker; in 7/8 Full-Replacement-Plattformdateien fehlen Marker (Mittel); Extension-Hook fehlt in 9 (4 generisch + 5 Plattform-Experten); kanonische Lücken: Grenzen 70, Sprache 25, Projektkontext 21, Ablauf 18, Verbote 17, Zweck 0, Ausgabe 0 |
| 4. Tool-Angaben | Tool-Anzahl ≥ 8; Read-only-Rollen mit `Write`/`Edit`/`Agent`; leere Tools ohne `extends` | 96 Templates mit deklarierten < 8 Tools (22 ≤ 4 = Niedrig, 74 5–7 = Info); 4 Read-only-Rollen tragen `Write` (Mittel); 0 leere Tools ohne `extends` |
| 5. Provider-Agnostik | Provider-Literale/Plattformpfade in `agents/1-generic/**` (ohne Platzhalter); `provider ==`-Verzweigungen | 9 Zeile-Treffer in 4 Dateien, alle als `Info` kategorisiert (Beispielblock/Allowlist/False-Positive/Quellzitat); 0 `provider ==`-Verzweigungen |
| 6. Sprachregeln | Sektionsweise DE-/EN-Marker, Schwellen siehe Methode | 35 gemischtsprachig (Niedrig: 33 generisch + 2 Plattform); 71 Englisch-only (Info: 66 generisch + 5 Plattform); 10 `extends:`-Patches ohne eigenen Body |
| 7. Veraltete Verweise | Repo-relative Pfade mit Dateiendung per Existenzprüfung; Platzhalter-Balance | 7 fehlende Pfade (Niedrig) + 1 bedingte Referenz (Info); `{{#if`/459 vs `{{/if}}`/459 balanciert; 11 wohlgeformte `{{%NAME%}}`-Escapes, 0 malformed |

## Befunde nach Schwere

**Gesamt: 429 Befunde — 0 Blocker (P0), 15 Mittel (P1), 259 Niedrig (P2), 155 Info (P3).**

### Übersicht nach Schwere

| Schwere | Anzahl |
|---|---:|
| Blocker (P0) | 0 |
| Mittel (P1) | 15 |
| Niedrig (P2) | 259 |
| Info (P3) | 155 |
| **Summe** | **429** |

### Übersicht nach Cluster

| Cluster | Blocker | Mittel | Niedrig | Info | Summe |
|---|---:|---:|---:|---:|---:|
| Frontmatter | 0 | 4 | 32 | 0 | 36 |
| Pflichtsektionen | 0 | 7 | 160 | 0 | 167 |
| Tool-Angaben | 0 | 4 | 22 | 74 | 100 |
| Provider-Agnostik | 0 | 0 | 0 | 9 | 9 |
| Sprachregeln | 0 | 0 | 35 | 71 | 106 |
| Veraltete Verweise | 0 | 0 | 7 | 1 | 8 |
| Größe / Optimierung | 0 | 0 | 3 | 0 | 3 |
| **Summe** | **0** | **15** | **259** | **155** | **429** |

### Kanonische Sektionen — Detailzählung

| Kanonische Sektion | Fehlend (Niedrig) |
|---|---:|
| Purpose/Zweck | 0 |
| Boundaries/Grenzen | 70 |
| Workflow/Ablauf | 18 |
| Output contract/Ausgabe | 0 |
| Don'ts/Verbote | 17 |
| Project context/Projektkontext | 21 |
| Language/Sprache | 25 |

### Detailbefunde

Alle Befunde sind deterministisch aus dem aktuellen Baum gemessen; `datei:1` bedeutet „fehlende Sektion/Zeile“ (Abwesenheit), nicht eine inhaltliche Zeile 1. Die Detailtabelle ist nach Cluster und Schwere gruppiert.

### Frontmatter — Mittel (P1) (4)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-001 | Mittel (P1) | `agents/2-platform/hacs-code-reviewer.md:5` | Frontmatter | description hat 182 Zeichen (Limit 160) | description auf <=160 Zeichen kürzen. |
| L0-002 | Mittel (P1) | `agents/2-platform/hacs-developer.md:5` | Frontmatter | description hat 179 Zeichen (Limit 160) | description auf <=160 Zeichen kürzen. |
| L0-003 | Mittel (P1) | `agents/2-platform/sharkord-developer.md:5` | Frontmatter | description hat 254 Zeichen (Limit 160) | description auf <=160 Zeichen kürzen. |
| L0-004 | Mittel (P1) | `agents/2-platform/sharkord-release.md:5` | Frontmatter | description hat 264 Zeichen (Limit 160) | description auf <=160 Zeichen kürzen. |

### Frontmatter — Niedrig (P2) (32)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-005 | Niedrig (P2) | `agents/1-generic/accessibility-specialist.md:3` | Frontmatter | Version 0.6.3 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-006 | Niedrig (P2) | `agents/1-generic/copyeditor.md:3` | Frontmatter | Version 0.5.3 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-007 | Niedrig (P2) | `agents/1-generic/data-engineer.md:3` | Frontmatter | Version 0.7.4 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-008 | Niedrig (P2) | `agents/1-generic/design-system-architect.md:3` | Frontmatter | Version 0.6.2 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-009 | Niedrig (P2) | `agents/1-generic/frontend-component-engineer.md:3` | Frontmatter | Version 0.7.0 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-010 | Niedrig (P2) | `agents/1-generic/knowledge-curator.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-011 | Niedrig (P2) | `agents/1-generic/knowledge-gardener.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-012 | Niedrig (P2) | `agents/1-generic/knowledge-indexer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-013 | Niedrig (P2) | `agents/1-generic/knowledge-ingestor.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-014 | Niedrig (P2) | `agents/1-generic/knowledge-linter.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-015 | Niedrig (P2) | `agents/1-generic/knowledge-migrator.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-016 | Niedrig (P2) | `agents/1-generic/knowledge-querier.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-017 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-018 | Niedrig (P2) | `agents/1-generic/product-manager.md:3` | Frontmatter | Version 0.4.3 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-019 | Niedrig (P2) | `agents/1-generic/proofreader.md:3` | Frontmatter | Version 0.5.3 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-020 | Niedrig (P2) | `agents/1-generic/refactoring-specialist.md:3` | Frontmatter | Version 0.5.3 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-021 | Niedrig (P2) | `agents/1-generic/se-architect.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-022 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-023 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-024 | Niedrig (P2) | `agents/1-generic/se-developer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-025 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-026 | Niedrig (P2) | `agents/1-generic/se-interface-mgr.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-027 | Niedrig (P2) | `agents/1-generic/se-junior-developer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-028 | Niedrig (P2) | `agents/1-generic/se-requirements.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-029 | Niedrig (P2) | `agents/1-generic/se-senior-developer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-030 | Niedrig (P2) | `agents/1-generic/se-termination.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-031 | Niedrig (P2) | `agents/1-generic/se-test-engineer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-032 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-033 | Niedrig (P2) | `agents/1-generic/se-validator.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-034 | Niedrig (P2) | `agents/1-generic/se-verifier.md:1` | Frontmatter | prompt_mode fehlt | prompt_mode: modern ergänzen (77/99 Templates setzen es). |
| L0-035 | Niedrig (P2) | `agents/1-generic/sre-engineer.md:3` | Frontmatter | Version 0.7.2 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |
| L0-036 | Niedrig (P2) | `agents/1-generic/technical-writer.md:3` | Frontmatter | Version 0.4.2 ist 0.x (Pre-1.0) | Version auf 1.0.0+ stabilisieren. |

### Pflichtsektionen — Mittel (P1) (7)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-037 | Mittel (P1) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-038 | Mittel (P1) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-039 | Mittel (P1) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-040 | Mittel (P1) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-041 | Mittel (P1) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-042 | Mittel (P1) | `agents/2-platform/sharkord-docker.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: STATUS:, RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |
| L0-043 | Mittel (P1) | `agents/2-platform/sharkord-release.md:1` | Pflichtsektion · Output-Contract | Output-Contract-Marker fehlen: RESULT:, ARTIFACTS: | Output-Contract-Block mit STATUS/RESULT/ARTIFACTS ergänzen. |

### Pflichtsektionen — Niedrig (P2) (160)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-078 | Niedrig (P2) | `agents/1-generic/intern-developer.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-117 | Niedrig (P2) | `agents/1-generic/se-architect.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-123 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-138 | Niedrig (P2) | `agents/1-generic/se-requirements.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-167 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-173 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-179 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-185 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-195 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Extension-Hook | Extension-Hook-Zeile ({{EXTENSION_DIR}}) fehlt | Extension-Hinweiszeile mit {{EXTENSION_DIR}}/{{PREFIX}}-<role>-ext.md ergänzen. |
| L0-044 | Niedrig (P2) | `agents/1-generic/accessibility-specialist.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-045 | Niedrig (P2) | `agents/1-generic/agent-meta-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-046 | Niedrig (P2) | `agents/1-generic/agent-meta-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-047 | Niedrig (P2) | `agents/1-generic/agent-meta-scout.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-048 | Niedrig (P2) | `agents/1-generic/ai-governance-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-049 | Niedrig (P2) | `agents/1-generic/ai-observability-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-050 | Niedrig (P2) | `agents/1-generic/ai-security-guardian.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-051 | Niedrig (P2) | `agents/1-generic/api-specialist.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-052 | Niedrig (P2) | `agents/1-generic/app-lifecycle-governor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-053 | Niedrig (P2) | `agents/1-generic/backend-reviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-054 | Niedrig (P2) | `agents/1-generic/bug-feature-analyzer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-055 | Niedrig (P2) | `agents/1-generic/chaos-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-056 | Niedrig (P2) | `agents/1-generic/code-reviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-057 | Niedrig (P2) | `agents/1-generic/context-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-058 | Niedrig (P2) | `agents/1-generic/control-framework-assessor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-059 | Niedrig (P2) | `agents/1-generic/data-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-060 | Niedrig (P2) | `agents/1-generic/database-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-061 | Niedrig (P2) | `agents/1-generic/database-reviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-062 | Niedrig (P2) | `agents/1-generic/dependency-auditor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-063 | Niedrig (P2) | `agents/1-generic/design-system-architect.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-064 | Niedrig (P2) | `agents/1-generic/developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-065 | Niedrig (P2) | `agents/1-generic/devops-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-066 | Niedrig (P2) | `agents/1-generic/docker.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-067 | Niedrig (P2) | `agents/1-generic/documenter.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-068 | Niedrig (P2) | `agents/1-generic/e2e-tester.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-069 | Niedrig (P2) | `agents/1-generic/effort-estimator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-070 | Niedrig (P2) | `agents/1-generic/explorer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-071 | Niedrig (P2) | `agents/1-generic/export-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-072 | Niedrig (P2) | `agents/1-generic/feedback.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-073 | Niedrig (P2) | `agents/1-generic/fraud-risk-assessor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-074 | Niedrig (P2) | `agents/1-generic/frontend-component-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-075 | Niedrig (P2) | `agents/1-generic/frontend-reviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-076 | Niedrig (P2) | `agents/1-generic/git.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-077 | Niedrig (P2) | `agents/1-generic/incident-responder.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-079 | Niedrig (P2) | `agents/1-generic/intern-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-080 | Niedrig (P2) | `agents/1-generic/intern-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-081 | Niedrig (P2) | `agents/1-generic/knowledge-curator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-082 | Niedrig (P2) | `agents/1-generic/knowledge-curator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-083 | Niedrig (P2) | `agents/1-generic/knowledge-gardener.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-084 | Niedrig (P2) | `agents/1-generic/knowledge-gardener.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-085 | Niedrig (P2) | `agents/1-generic/knowledge-indexer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-086 | Niedrig (P2) | `agents/1-generic/knowledge-indexer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-087 | Niedrig (P2) | `agents/1-generic/knowledge-ingestor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-088 | Niedrig (P2) | `agents/1-generic/knowledge-linter.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-089 | Niedrig (P2) | `agents/1-generic/knowledge-linter.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-090 | Niedrig (P2) | `agents/1-generic/knowledge-migrator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-091 | Niedrig (P2) | `agents/1-generic/knowledge-querier.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-092 | Niedrig (P2) | `agents/1-generic/llm-evaluator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-093 | Niedrig (P2) | `agents/1-generic/log-analyzer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-097 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-094 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-096 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-095 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-098 | Niedrig (P2) | `agents/1-generic/memory-architect.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-099 | Niedrig (P2) | `agents/1-generic/meta-doctor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-100 | Niedrig (P2) | `agents/1-generic/meta-feedback.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-101 | Niedrig (P2) | `agents/1-generic/meta-optimizer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-102 | Niedrig (P2) | `agents/1-generic/openscad-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-103 | Niedrig (P2) | `agents/1-generic/orchestrator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-104 | Niedrig (P2) | `agents/1-generic/performance-optimizer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-105 | Niedrig (P2) | `agents/1-generic/plugin-lifecycle-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-106 | Niedrig (P2) | `agents/1-generic/privacy-compliance-officer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-107 | Niedrig (P2) | `agents/1-generic/product-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-108 | Niedrig (P2) | `agents/1-generic/prompt-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-109 | Niedrig (P2) | `agents/1-generic/prompt-governor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-110 | Niedrig (P2) | `agents/1-generic/provider-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-111 | Niedrig (P2) | `agents/1-generic/rag-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-112 | Niedrig (P2) | `agents/1-generic/red-team-agent.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-113 | Niedrig (P2) | `agents/1-generic/refactoring-specialist.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-114 | Niedrig (P2) | `agents/1-generic/release.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-115 | Niedrig (P2) | `agents/1-generic/reproducible-builds-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-116 | Niedrig (P2) | `agents/1-generic/requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-119 | Niedrig (P2) | `agents/1-generic/se-architect.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-118 | Niedrig (P2) | `agents/1-generic/se-architect.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-120 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-122 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-121 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-124 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-128 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-125 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-127 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-126 | Niedrig (P2) | `agents/1-generic/se-critic.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-129 | Niedrig (P2) | `agents/1-generic/se-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-130 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-132 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-131 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-133 | Niedrig (P2) | `agents/1-generic/se-interface-mgr.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-134 | Niedrig (P2) | `agents/1-generic/se-interface-mgr.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-136 | Niedrig (P2) | `agents/1-generic/se-interface-mgr.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-135 | Niedrig (P2) | `agents/1-generic/se-interface-mgr.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-137 | Niedrig (P2) | `agents/1-generic/se-junior-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-139 | Niedrig (P2) | `agents/1-generic/se-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-141 | Niedrig (P2) | `agents/1-generic/se-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-140 | Niedrig (P2) | `agents/1-generic/se-requirements.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-142 | Niedrig (P2) | `agents/1-generic/se-senior-developer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-143 | Niedrig (P2) | `agents/1-generic/se-termination.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-144 | Niedrig (P2) | `agents/1-generic/se-termination.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-146 | Niedrig (P2) | `agents/1-generic/se-termination.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-145 | Niedrig (P2) | `agents/1-generic/se-termination.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-149 | Niedrig (P2) | `agents/1-generic/se-test-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-147 | Niedrig (P2) | `agents/1-generic/se-test-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-148 | Niedrig (P2) | `agents/1-generic/se-test-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-152 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-150 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-151 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-155 | Niedrig (P2) | `agents/1-generic/se-validator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-153 | Niedrig (P2) | `agents/1-generic/se-validator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-154 | Niedrig (P2) | `agents/1-generic/se-validator.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-158 | Niedrig (P2) | `agents/1-generic/se-verifier.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-156 | Niedrig (P2) | `agents/1-generic/se-verifier.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-157 | Niedrig (P2) | `agents/1-generic/se-verifier.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-159 | Niedrig (P2) | `agents/1-generic/secrets-manager.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-160 | Niedrig (P2) | `agents/1-generic/sre-engineer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-161 | Niedrig (P2) | `agents/1-generic/technical-writer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-162 | Niedrig (P2) | `agents/1-generic/test-executor.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-163 | Niedrig (P2) | `agents/1-generic/tester.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-164 | Niedrig (P2) | `agents/1-generic/ui-reviewer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-165 | Niedrig (P2) | `agents/1-generic/ui-ux-designer.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-166 | Niedrig (P2) | `agents/1-generic/ux-researcher.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-168 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-172 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-169 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-171 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-170 | Niedrig (P2) | `agents/2-platform/agent-meta-claude-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-174 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-178 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-175 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-177 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-176 | Niedrig (P2) | `agents/2-platform/agent-meta-continue-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-180 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-184 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-181 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-183 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-182 | Niedrig (P2) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-186 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-190 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-187 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-189 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-188 | Niedrig (P2) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-194 | Niedrig (P2) | `agents/2-platform/agent-meta-mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-191 | Niedrig (P2) | `agents/2-platform/agent-meta-mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-193 | Niedrig (P2) | `agents/2-platform/agent-meta-mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-192 | Niedrig (P2) | `agents/2-platform/agent-meta-mammouth-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-196 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-200 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-197 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Don'ts/Verbote) | Kanonische Sektion Don'ts/Verbote gemäß Rubrik-Heuristik ergänzen. |
| L0-199 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Project context/Projektkontext) | Kanonische Sektion Project context/Projektkontext gemäß Rubrik-Heuristik ergänzen. |
| L0-198 | Niedrig (P2) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Language/Sprache) | Kanonische Sektion Language/Sprache gemäß Rubrik-Heuristik ergänzen. |
| L0-201 | Niedrig (P2) | `agents/2-platform/sharkord-docker.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |
| L0-202 | Niedrig (P2) | `agents/2-platform/sharkord-docker.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Workflow/Ablauf) | Kanonische Sektion Workflow/Ablauf gemäß Rubrik-Heuristik ergänzen. |
| L0-203 | Niedrig (P2) | `agents/2-platform/sharkord-release.md:1` | Pflichtsektion · Kanonische Sektion | Kanonische Sektion fehlt (Boundaries/Grenzen) | Kanonische Sektion Boundaries/Grenzen gemäß Rubrik-Heuristik ergänzen. |

### Tool-Angaben — Mittel (P1) (4)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-204 | Mittel (P1) | `agents/1-generic/concept-reviewer.md:7` | Tool-Angaben · Read-only + Schreibrecht | Read-only-Rolle trägt Write | Schreibrechte prüfen und ggf. entfernen (read-only-Rolle). |
| L0-205 | Mittel (P1) | `agents/1-generic/control-framework-assessor.md:7` | Tool-Angaben · Read-only + Schreibrecht | Read-only-Rolle trägt Write | Schreibrechte prüfen und ggf. entfernen (read-only-Rolle). |
| L0-206 | Mittel (P1) | `agents/1-generic/fraud-risk-assessor.md:7` | Tool-Angaben · Read-only + Schreibrecht | Read-only-Rolle trägt Write | Schreibrechte prüfen und ggf. entfernen (read-only-Rolle). |
| L0-207 | Mittel (P1) | `agents/1-generic/se-critic.md:8` | Tool-Angaben · Read-only + Schreibrecht | Read-only-Rolle trägt Write | Schreibrechte prüfen und ggf. entfernen (read-only-Rolle). |

### Tool-Angaben — Niedrig (P2) (22)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-208 | Niedrig (P2) | `agents/1-generic/agent-meta-scout.md:11` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-209 | Niedrig (P2) | `agents/1-generic/backend-reviewer.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-210 | Niedrig (P2) | `agents/1-generic/database-reviewer.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-211 | Niedrig (P2) | `agents/1-generic/effort-estimator.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-212 | Niedrig (P2) | `agents/1-generic/frontend-reviewer.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-213 | Niedrig (P2) | `agents/1-generic/intern-developer.md:7` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-214 | Niedrig (P2) | `agents/1-generic/knowledge-curator.md:6` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-215 | Niedrig (P2) | `agents/1-generic/knowledge-gardener.md:6` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-216 | Niedrig (P2) | `agents/1-generic/knowledge-indexer.md:6` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-217 | Niedrig (P2) | `agents/1-generic/knowledge-linter.md:6` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-218 | Niedrig (P2) | `agents/1-generic/knowledge-querier.md:6` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-219 | Niedrig (P2) | `agents/1-generic/memory-architect.md:9` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-220 | Niedrig (P2) | `agents/1-generic/meta-feedback.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-221 | Niedrig (P2) | `agents/1-generic/meta-optimizer.md:9` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-222 | Niedrig (P2) | `agents/1-generic/openscad-developer.md:10` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-223 | Niedrig (P2) | `agents/1-generic/se-architect.md:6` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-224 | Niedrig (P2) | `agents/1-generic/se-critic.md:8` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-225 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:7` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-226 | Niedrig (P2) | `agents/1-generic/se-requirements.md:9` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-227 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:7` | Tool-Angaben · Umfang | nur 3 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-228 | Niedrig (P2) | `agents/1-generic/test-executor.md:9` | Tool-Angaben · Umfang | nur 2 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |
| L0-229 | Niedrig (P2) | `agents/1-generic/ui-reviewer.md:7` | Tool-Angaben · Umfang | nur 4 Tools deklariert (<8) | Tool-Umfang prüfen; ggf. auf >=8 ergänzen. |

### Tool-Angaben — Info (P3) (74)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-230 | Info (P3) | `agents/1-generic/accessibility-specialist.md:11` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-231 | Info (P3) | `agents/1-generic/ai-security-guardian.md:11` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-232 | Info (P3) | `agents/1-generic/api-specialist.md:11` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-233 | Info (P3) | `agents/1-generic/app-lifecycle-governor.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-234 | Info (P3) | `agents/1-generic/bug-feature-analyzer.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-235 | Info (P3) | `agents/1-generic/chaos-engineer.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-236 | Info (P3) | `agents/1-generic/code-reviewer.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-237 | Info (P3) | `agents/1-generic/concept-architect.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-238 | Info (P3) | `agents/1-generic/concept-reviewer.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-239 | Info (P3) | `agents/1-generic/concept-specifier.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-240 | Info (P3) | `agents/1-generic/context-engineer.md:9` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-241 | Info (P3) | `agents/1-generic/control-framework-assessor.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-242 | Info (P3) | `agents/1-generic/copyeditor.md:9` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-243 | Info (P3) | `agents/1-generic/data-engineer.md:11` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-244 | Info (P3) | `agents/1-generic/database-engineer.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-245 | Info (P3) | `agents/1-generic/dependency-auditor.md:11` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-246 | Info (P3) | `agents/1-generic/design-system-architect.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-247 | Info (P3) | `agents/1-generic/developer.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-248 | Info (P3) | `agents/1-generic/devops-engineer.md:11` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-249 | Info (P3) | `agents/1-generic/docker.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-250 | Info (P3) | `agents/1-generic/documenter.md:11` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-251 | Info (P3) | `agents/1-generic/e2e-tester.md:9` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-252 | Info (P3) | `agents/1-generic/explorer.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-253 | Info (P3) | `agents/1-generic/export-manager.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-254 | Info (P3) | `agents/1-generic/feedback.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-255 | Info (P3) | `agents/1-generic/fraud-risk-assessor.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-256 | Info (P3) | `agents/1-generic/frontend-component-engineer.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-257 | Info (P3) | `agents/1-generic/git.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-258 | Info (P3) | `agents/1-generic/ideation.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-259 | Info (P3) | `agents/1-generic/incident-responder.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-260 | Info (P3) | `agents/1-generic/junior-developer.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-261 | Info (P3) | `agents/1-generic/knowledge-ingestor.md:6` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-262 | Info (P3) | `agents/1-generic/knowledge-migrator.md:9` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-263 | Info (P3) | `agents/1-generic/llm-evaluator.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-264 | Info (P3) | `agents/1-generic/log-analyzer.md:9` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-265 | Info (P3) | `agents/1-generic/meta-doctor.md:9` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-266 | Info (P3) | `agents/1-generic/orchestrator.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-267 | Info (P3) | `agents/1-generic/performance-optimizer.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-268 | Info (P3) | `agents/1-generic/planner.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-269 | Info (P3) | `agents/1-generic/plugin-lifecycle-manager.md:9` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-270 | Info (P3) | `agents/1-generic/privacy-compliance-officer.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-271 | Info (P3) | `agents/1-generic/product-manager.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-272 | Info (P3) | `agents/1-generic/prompt-engineer.md:12` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-273 | Info (P3) | `agents/1-generic/prompt-governor.md:10` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-274 | Info (P3) | `agents/1-generic/proofreader.md:9` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-275 | Info (P3) | `agents/1-generic/red-team-agent.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-276 | Info (P3) | `agents/1-generic/refactoring-specialist.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-277 | Info (P3) | `agents/1-generic/release.md:10` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-278 | Info (P3) | `agents/1-generic/reproducible-builds-engineer.md:11` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-279 | Info (P3) | `agents/1-generic/requirements.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-280 | Info (P3) | `agents/1-generic/risk-based-audit-planner.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-281 | Info (P3) | `agents/1-generic/se-component-requirements.md:8` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-282 | Info (P3) | `agents/1-generic/se-developer.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-283 | Info (P3) | `agents/1-generic/se-interface-mgr.md:6` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-284 | Info (P3) | `agents/1-generic/se-junior-developer.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-285 | Info (P3) | `agents/1-generic/se-termination.md:6` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-286 | Info (P3) | `agents/1-generic/se-test-engineer.md:7` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-287 | Info (P3) | `agents/1-generic/se-validator.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-288 | Info (P3) | `agents/1-generic/se-verifier.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-289 | Info (P3) | `agents/1-generic/secrets-manager.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-290 | Info (P3) | `agents/1-generic/security-auditor.md:12` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-291 | Info (P3) | `agents/1-generic/technical-writer.md:12` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-292 | Info (P3) | `agents/1-generic/template-auditor.md:9` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-293 | Info (P3) | `agents/1-generic/tester.md:9` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-294 | Info (P3) | `agents/1-generic/ui-ux-designer.md:10` | Tool-Angaben · Umfang | 6 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-295 | Info (P3) | `agents/1-generic/ux-researcher.md:7` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-296 | Info (P3) | `agents/1-generic/validator.md:10` | Tool-Angaben · Umfang | 5 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-297 | Info (P3) | `agents/2-platform/agent-meta-developer.md:8` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-298 | Info (P3) | `agents/2-platform/hacs-developer.md:8` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-299 | Info (P3) | `agents/2-platform/homeassistant-developer.md:8` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-300 | Info (P3) | `agents/2-platform/homeassistant-documenter.md:8` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-301 | Info (P3) | `agents/2-platform/sharkord-developer.md:8` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-302 | Info (P3) | `agents/2-platform/sharkord-docker.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |
| L0-303 | Info (P3) | `agents/2-platform/sharkord-release.md:7` | Tool-Angaben · Umfang | 7 Tools deklariert (<8) | Info: minimaler Tool-Umfang, kein Zwang zur Erweiterung. |

### Provider-Agnostik — Info (P3) (9)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-304 | Info (P3) | `agents/1-generic/agent-meta-scout.md:49` | Provider-Agnostik · Literal | Literal Anthropic, OpenAI — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-305 | Info (P3) | `agents/1-generic/agent-meta-scout.md:76` | Provider-Agnostik · Literal | Literal Anthropic — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-306 | Info (P3) | `agents/1-generic/prompt-engineer.md:43` | Provider-Agnostik · Literal | Literal OpenAI — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-307 | Info (P3) | `agents/1-generic/prompt-engineer.md:130` | Provider-Agnostik · Literal | Literal OpenAI — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-308 | Info (P3) | `agents/1-generic/prompt-engineer.md:132` | Provider-Agnostik · Literal | Literal Anthropic — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-309 | Info (P3) | `agents/1-generic/prompt-engineer.md:133` | Provider-Agnostik · Literal | Literal Claude — Quellzitat/Buchtitel (Doku-Referenz, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-310 | Info (P3) | `agents/1-generic/release.md:38` | Provider-Agnostik · Literal | Literal .agents/, Gemini — Beispielblock (Scannertoleranz) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-311 | Info (P3) | `agents/1-generic/se-termination.md:24` | Provider-Agnostik · Literal | Literal Continue — False Positive (englisches Wort, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |
| L0-312 | Info (P3) | `agents/1-generic/se-termination.md:33` | Provider-Agnostik · Literal | Literal Continue — False Positive (englisches Wort, Allowlist) | Im generischen Template durch Platzhalter/{{{{CONTEXT_FILE}}}} ersetzen oder als Beispiel markieren. |

### Sprachregeln — Niedrig (P2) (35)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-313 | Niedrig (P2) | `agents/1-generic/ai-governance-engineer.md:141` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Background-Process Guard (issue #506)" (14 DE-Marker) neben EN-Sektion "#top" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-314 | Niedrig (P2) | `agents/1-generic/ai-observability-engineer.md:146` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Background-Process Guard (issue #506)" (14 DE-Marker) neben EN-Sektion "#top" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-315 | Niedrig (P2) | `agents/1-generic/code-reviewer.md:242` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Background-Process Guard (issue #506)" (16 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-316 | Niedrig (P2) | `agents/1-generic/concept-architect.md:86` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "6. Handoff" (7 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-317 | Niedrig (P2) | `agents/1-generic/concept-reviewer.md:119` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "8. Spec-Review-Modus{{#if SPEC_PLAN_WORKFLOW_ENABLED}} (Spec-Template der Master-Rule `spec-plan-workflow`){{/if}}" (49 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-318 | Niedrig (P2) | `agents/1-generic/control-framework-assessor.md:111` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Provenance" (12 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-319 | Niedrig (P2) | `agents/1-generic/dependency-auditor.md:139` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Provenance" (5 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-320 | Niedrig (P2) | `agents/1-generic/documenter.md:70` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "6. Plan-Archivierung" (26 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-321 | Niedrig (P2) | `agents/1-generic/effort-estimator.md:90` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Provenance" (10 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-322 | Niedrig (P2) | `agents/1-generic/explorer.md:72` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "5. Spike-Modus (optional)" (28 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-323 | Niedrig (P2) | `agents/1-generic/ideation.md:45` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "4. Klassifikation (S/M/L/XL ↔ Klasse)" (44 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-324 | Niedrig (P2) | `agents/1-generic/knowledge-curator.md:13` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Curator — {{PROJECT_NAME}}" (11 DE-Marker) neben EN-Sektion "Schema Governance (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-325 | Niedrig (P2) | `agents/1-generic/knowledge-gardener.md:13` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Gardener — {{PROJECT_NAME}}" (7 DE-Marker) neben EN-Sektion "Frontmatter authority & taxonomy (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-326 | Niedrig (P2) | `agents/1-generic/knowledge-indexer.md:12` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Indexer — {{PROJECT_NAME}}" (8 DE-Marker) neben EN-Sektion "Catalog completeness & staleness (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-327 | Niedrig (P2) | `agents/1-generic/knowledge-ingestor.md:14` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Ingestor — {{PROJECT_NAME}}" (9 DE-Marker) neben EN-Sektion "Extraction & provenance (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-328 | Niedrig (P2) | `agents/1-generic/knowledge-linter.md:13` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Linter — {{PROJECT_NAME}}" (8 DE-Marker) neben EN-Sektion "Gap refinements (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-329 | Niedrig (P2) | `agents/1-generic/knowledge-migrator.md:18` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Migrator — {{PROJECT_NAME}}" (9 DE-Marker) neben EN-Sektion "Migration standards (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-330 | Niedrig (P2) | `agents/1-generic/knowledge-querier.md:13` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Knowledge Querier — {{PROJECT_NAME}}" (8 DE-Marker) neben EN-Sektion "Retrieval strategy & answer quality (#775, literatur-anchored)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-331 | Niedrig (P2) | `agents/1-generic/llm-evaluator.md:150` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Background-Process Guard (issue #506)" (14 DE-Marker) neben EN-Sektion "#top" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-332 | Niedrig (P2) | `agents/1-generic/mammouth-expert.md:17` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Provider Expert — {{PROJECT_NAME}}" (15 DE-Marker) neben EN-Sektion "Platform-Specific Best Practices" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-333 | Niedrig (P2) | `agents/1-generic/orchestrator.md:35` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "0. Spec/Plan-Workflow — Phasen-Dispatch" (125 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-334 | Niedrig (P2) | `agents/1-generic/planner.md:36` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "3. Plan-Vertrag (Pflicht)" (18 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-335 | Niedrig (P2) | `agents/1-generic/rag-engineer.md:145` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Background-Process Guard (issue #506)" (14 DE-Marker) neben EN-Sektion "#top" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-336 | Niedrig (P2) | `agents/1-generic/se-architect.md:16` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Context Boundary" (6 DE-Marker) neben EN-Sektion "Decomposition Criteria (Parnas, #772)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-337 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:16` | Sprachregeln · Sprachmischung | Deutsch-dominant (Sektion "SE Component Requirements Agent", 8 DE-Marker) | Template-Sprache auf Englisch gemäß Rubrik R11 vereinheitlichen. |
| L0-338 | Niedrig (P2) | `agents/1-generic/se-critic.md:51` | Sprachregeln · Sprachmischung | Deutsch-dominant (Sektion "Review-Protokoll & RVW-IDs (Issue #339 B5)", 14 DE-Marker) | Template-Sprache auf Englisch gemäß Rubrik R11 vereinheitlichen. |
| L0-339 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:22` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Projektkontext" (5 DE-Marker) neben EN-Sektion "System-Prompt: se-integration-and-test-manager" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-340 | Niedrig (P2) | `agents/1-generic/se-requirements.md:19` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Workflow (3-Phase)" (5 DE-Marker) neben EN-Sektion "NFR Capture (#772)" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-341 | Niedrig (P2) | `agents/1-generic/se-senior-developer.md:76` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "SE Interface Discipline" (13 DE-Marker) neben EN-Sektion "SE Senior Developer Agent" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-342 | Niedrig (P2) | `agents/1-generic/se-testreviewer.md:142` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Evaluator-Optimizer Modus (Reflection-Loop)" (20 DE-Marker) neben EN-Sektion "System-Prompt: se-testreviewer" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-343 | Niedrig (P2) | `agents/1-generic/security-auditor.md:170` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Provenance" (6 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-344 | Niedrig (P2) | `agents/1-generic/template-auditor.md:19` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Template Auditor — {{PROJECT_NAME}}" (23 DE-Marker) neben EN-Sektion "6. Report" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-345 | Niedrig (P2) | `agents/1-generic/validator.md:82` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "7. Verdict" (11 DE-Marker) neben EN-Sektion "persona" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-346 | Niedrig (P2) | `agents/2-platform/agent-meta-mammouth-expert.md:21` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Mammouth Code Expert — {{PROJECT_NAME}}" (15 DE-Marker) neben EN-Sektion "Mammouth-Specific Best Practices" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |
| L0-347 | Niedrig (P2) | `agents/2-platform/sharkord-release.md:17` | Sprachregeln · Sprachmischung | Gemischtsprachig: DE-Sektion "Release Agent — {{PROJECT_NAME}}" (8 DE-Marker) neben EN-Sektion "3. Build erstellen" | Sektionen sprachlich vereinheitlichen (Template-Sprache Englisch,德语 nur wo erlaubt). |

### Sprachregeln — Info (P3) (71)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-348 | Info (P3) | `agents/1-generic/accessibility-specialist.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (171 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-349 | Info (P3) | `agents/1-generic/agent-meta-manager.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (360 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-350 | Info (P3) | `agents/1-generic/agent-meta-scout.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (76 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-351 | Info (P3) | `agents/1-generic/ai-security-guardian.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (123 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-352 | Info (P3) | `agents/1-generic/api-specialist.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (132 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-353 | Info (P3) | `agents/1-generic/app-lifecycle-governor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (78 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-354 | Info (P3) | `agents/1-generic/backend-reviewer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (85 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-355 | Info (P3) | `agents/1-generic/bug-feature-analyzer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (94 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-356 | Info (P3) | `agents/1-generic/chaos-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (284 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-357 | Info (P3) | `agents/1-generic/concept-specifier.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (171 EN-Marker, 11 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-358 | Info (P3) | `agents/1-generic/context-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (289 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-359 | Info (P3) | `agents/1-generic/copyeditor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (143 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-360 | Info (P3) | `agents/1-generic/data-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (108 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-361 | Info (P3) | `agents/1-generic/database-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (108 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-362 | Info (P3) | `agents/1-generic/database-reviewer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (116 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-363 | Info (P3) | `agents/1-generic/design-system-architect.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (143 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-364 | Info (P3) | `agents/1-generic/developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (246 EN-Marker, 2 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-365 | Info (P3) | `agents/1-generic/devops-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (90 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-366 | Info (P3) | `agents/1-generic/docker.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (75 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-367 | Info (P3) | `agents/1-generic/e2e-tester.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (176 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-368 | Info (P3) | `agents/1-generic/export-manager.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (52 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-369 | Info (P3) | `agents/1-generic/feedback.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (88 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-370 | Info (P3) | `agents/1-generic/fraud-risk-assessor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (288 EN-Marker, 6 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-371 | Info (P3) | `agents/1-generic/frontend-component-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (140 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-372 | Info (P3) | `agents/1-generic/frontend-reviewer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (92 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-373 | Info (P3) | `agents/1-generic/git.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (322 EN-Marker, 7 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-374 | Info (P3) | `agents/1-generic/incident-responder.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (140 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-375 | Info (P3) | `agents/1-generic/intern-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (142 EN-Marker, 5 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-376 | Info (P3) | `agents/1-generic/junior-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (73 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-377 | Info (P3) | `agents/1-generic/log-analyzer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (89 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-378 | Info (P3) | `agents/1-generic/memory-architect.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (263 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-379 | Info (P3) | `agents/1-generic/meta-doctor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (227 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-380 | Info (P3) | `agents/1-generic/meta-feedback.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (67 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-381 | Info (P3) | `agents/1-generic/meta-optimizer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (197 EN-Marker, 7 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-382 | Info (P3) | `agents/1-generic/openscad-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (57 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-383 | Info (P3) | `agents/1-generic/performance-optimizer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (99 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-384 | Info (P3) | `agents/1-generic/plugin-lifecycle-manager.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (147 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-385 | Info (P3) | `agents/1-generic/principal-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (217 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-386 | Info (P3) | `agents/1-generic/privacy-compliance-officer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (293 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-387 | Info (P3) | `agents/1-generic/product-manager.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (72 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-388 | Info (P3) | `agents/1-generic/prompt-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (240 EN-Marker, 1 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-389 | Info (P3) | `agents/1-generic/prompt-governor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (122 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-390 | Info (P3) | `agents/1-generic/proofreader.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (135 EN-Marker, 1 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-391 | Info (P3) | `agents/1-generic/provider-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (52 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-392 | Info (P3) | `agents/1-generic/red-team-agent.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (283 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-393 | Info (P3) | `agents/1-generic/refactoring-specialist.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (120 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-394 | Info (P3) | `agents/1-generic/release.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (217 EN-Marker, 1 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-395 | Info (P3) | `agents/1-generic/reproducible-builds-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (257 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-396 | Info (P3) | `agents/1-generic/requirements.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (103 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-397 | Info (P3) | `agents/1-generic/risk-based-audit-planner.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (291 EN-Marker, 6 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-398 | Info (P3) | `agents/1-generic/se-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (230 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-399 | Info (P3) | `agents/1-generic/se-interface-mgr.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (141 EN-Marker, 4 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-400 | Info (P3) | `agents/1-generic/se-junior-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (204 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-401 | Info (P3) | `agents/1-generic/se-termination.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (138 EN-Marker, 4 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-402 | Info (P3) | `agents/1-generic/se-test-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (129 EN-Marker, 5 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-403 | Info (P3) | `agents/1-generic/se-validator.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (144 EN-Marker, 5 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-404 | Info (P3) | `agents/1-generic/se-verifier.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (180 EN-Marker, 3 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-405 | Info (P3) | `agents/1-generic/secrets-manager.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (257 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-406 | Info (P3) | `agents/1-generic/senior-developer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (155 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-407 | Info (P3) | `agents/1-generic/sre-engineer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (190 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-408 | Info (P3) | `agents/1-generic/technical-writer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (86 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-409 | Info (P3) | `agents/1-generic/test-executor.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (233 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-410 | Info (P3) | `agents/1-generic/tester.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (170 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-411 | Info (P3) | `agents/1-generic/ui-reviewer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (81 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-412 | Info (P3) | `agents/1-generic/ui-ux-designer.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (63 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-413 | Info (P3) | `agents/1-generic/ux-researcher.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (296 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-414 | Info (P3) | `agents/2-platform/agent-meta-claude-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (44 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-415 | Info (P3) | `agents/2-platform/agent-meta-continue-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (60 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-416 | Info (P3) | `agents/2-platform/agent-meta-copilot-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (46 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-417 | Info (P3) | `agents/2-platform/agent-meta-gemini-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (47 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |
| L0-418 | Info (P3) | `agents/2-platform/agent-meta-opencode-expert.md:1` | Sprachregeln · Englisch-only | Englisch-only internes Template (46 EN-Marker, 0 DE-Marker) | Info: konsistent Englisch; keine Aktion nötig. |

### Veraltete Verweise — Niedrig (P2) (7)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-419 | Niedrig (P2) | `agents/1-generic/api-specialist.md:98` | Veralteter Verweis | Referenz schemas/api-spec-report.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-420 | Niedrig (P2) | `agents/1-generic/code-reviewer.md:142` | Veralteter Verweis | Referenz schemas/code-review.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-421 | Niedrig (P2) | `agents/1-generic/devops-engineer.md:134` | Veralteter Verweis | Referenz schemas/infra-report.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-422 | Niedrig (P2) | `agents/1-generic/export-manager.md:44` | Veralteter Verweis | Referenz schemas/export-payload.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-423 | Niedrig (P2) | `agents/1-generic/performance-optimizer.md:91` | Veralteter Verweis | Referenz schemas/perf-report.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-424 | Niedrig (P2) | `agents/1-generic/plugin-lifecycle-manager.md:35` | Veralteter Verweis | Referenz scripts/plugin_manager.py existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |
| L0-425 | Niedrig (P2) | `agents/1-generic/ui-ux-designer.md:68` | Veralteter Verweis | Referenz schemas/ui-spec.schema.json existiert nicht im Repo | Pfad korrigieren oder Datei/Generator anlegen. |

### Veraltete Verweise — Info (P3) (1)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-426 | Info (P3) | `agents/1-generic/documenter.md:66` | Veralteter Verweis | docs/ARCHITECTURE.md existiert nicht im Repo (bedingte Referenz „nur wenn Datei existiert“) | Info: bedingter Hinweis auf Zielprojekt-Doku; keine Aktion im Framework-Repo. |

### Größe / Optimierung — Niedrig (P2) (3)

| ID | Schwere | Datei:Zeile | Kriterium | Befund | Empfehlung |
|---|---|---|---|---|---|
| L0-427 | Niedrig (P2) | `agents/1-generic/orchestrator.md:1` | Größe / Optimierung | 674 Zeilen / 66639 Bytes (Soft-Cap 300 Zeilen / 20480 Bytes) | Progressive Disclosure prüfen (Referenz-Datei auslagern). |
| L0-428 | Niedrig (P2) | `agents/1-generic/se-component-requirements.md:1` | Größe / Optimierung | 301 Zeilen / 16525 Bytes (Soft-Cap 300 Zeilen / 20480 Bytes) | Progressive Disclosure prüfen (Referenz-Datei auslagern). |
| L0-429 | Niedrig (P2) | `agents/1-generic/se-integration-and-test-manager.md:1` | Größe / Optimierung | 304 Zeilen / 12817 Bytes (Soft-Cap 300 Zeilen / 20480 Bytes) | Progressive Disclosure prüfen (Referenz-Datei auslagern). |


## Gates

| Gate | Befehl | Ergebnis |
|---|---|---|
| Sync-Validierung | `python3 scripts/sync.py --validate` | rc 0; 8 Warnings (vorbestehend; u. a. `hook-target`, `mcp-deny.missing-rule`) |
| Consistency | `python3 scripts/consistency-check.py --json` | rc 0; 0 Errors; nach diesem Report 44 Warnings (vorbestehend; u. a. 38 `report.completeness` in `docs/analysis`, 3 `templates.size-lines`, 1 `templates.size-bytes`; `templates.audit-evidence-stale` entfällt durch diesen Report) |
| Doc-Index | `python3 scripts/doc-index-check.py` | rc 0; „skipped (knowledge engine owns indexing)“ |
| Template-Tests | `python3 -m pytest tests/test_template_audit_evidence.py tests/test_template_rubric_lint.py -q` | rc 0; 327 passed, 298 skipped |

Reproduzierbare Evidenz: Der Evidenzblock oben (`template-audit`) entspricht dem aktuellen `corpus_digest` (99 Templates / 99 Rollen); der neue Report ist der jüngste `template-*.md`-Report und macht den bisherigen Stale-Befund (Report vom 2026-12-14) gegenstandslos.

## Nicht geprüft

- **L1-Verhaltens-Evals:** tatsächliches Agentenverhalten, Prompt-Treue, Tool-Nutzung und Aufgabenqualität (keine LLM-Aufrufe; nur statische L0-Messung).
- **Exakte Token-Zahlen:** keine Tokenizer-Messung; Bytes/Zeilen sind belastbare Proxys, keine Token-Zählung. Eine daraus abgeleitete Token-Ersparnis ist nicht gemessen.
- **Inhaltliche Qualität/Fachkorrektheit** der Rollen-Prompts (z. B. Vollständigkeit der Domain-Regeln, Genauigkeit von Best Practices).
- **Semantische Präzision und Redundanz** jenseits der definierten Heuristiken (Wortschärfe, Abschnittsreihenfolge, Dubletten zwischen Templates).
- **Projekt-lokale Rollen** (`.meta-config/agents`) und **External Skills** (`agents/0-external`) — nicht Teil dieser Baseline.
- **Plattform-Overrides mit `extends:`**: nur Frontmatter/Pins und Sprache im Patch geprüft, Body-Vererbung nicht erneut gelesen; `agents/2-platform`-Zielprojekt-Doku-Pfade (z. B. `docs/index.md`) wurden als Zielprojekt-Beispiele ausgenommen.
- **Kanonische Sektionen als Semantik:** die Sektionsprüfung ist eine deterministische Überschriften-/Tag-Heuristik, keine inhaltliche Bewertung; ein Treffer/eine Lücke ist kein Urteil über die Qualität der Sektion.

## Empfohlene Folge-Fix-Batches

1. **Batch A — P1 Mittel (Vertrag & Sicherheit, 15 Befunde):**
   - Output-Contract-Marker in den 7 Full-Replacement-Plattform-Templates ergänzen (`agent-meta-*-expert.md` ohne Marker, `sharkord-docker.md`, `sharkord-release.md` mit nur `STATUS:`).
   - Read-only-Rollen ohne Schreibrecht ausstatten: `concept-reviewer`, `control-framework-assessor`, `fraud-risk-assessor`, `se-critic` (`Write` entfernen oder Rolle/Begründung klären).
   - `description` in 4 Plattform-Dateien auf ≤ 160 Zeichen kürzen (`hacs-code-reviewer`, `hacs-developer`, `sharkord-developer`, `sharkord-release`).
2. **Batch B — P2 Kern-Hygiene (Frontmatter, Verweise, Extension, Größe):**
   - `prompt_mode: modern` in 22 generischen Templates ergänzen; 10 Templates von 0.x auf 1.0.0+ stabilisieren.
   - 7 fehlende Pfadreferenzen klären/ergänzen (`schemas/api-spec-report.schema.json`, `schemas/code-review.schema.json`, `schemas/export-payload.schema.json`, `schemas/infra-report.schema.json`, `schemas/perf-report.schema.json`, `schemas/ui-spec.schema.json`, `scripts/plugin_manager.py`).
   - Extension-Hook-Zeile in 9 Templates nachziehen (4 generisch + 5 Plattform-Experten).
   - Progressive Disclosure für die 3 Soft-Cap-Überschreiter prüfen (v. a. `orchestrator.md` 674 Zeilen / 66.639 Bytes; `se-component-requirements.md`, `se-integration-and-test-manager.md`).
3. **Batch C — P2 Kanonische Struktur & Spracheinthemen (niedrige Komplexität, je Datei):**
   - `Boundaries/Grenzen` (70), `Language/Sprache` (25), `Project context/Projektkontext` (21), `Workflow/Ablauf` (18), `Don'ts/Verbote` (17) gemäß Rubrik ergänzen.
   - 35 gemischtsprachige Templates sprachlich vereinheitlichen (Template-Sprache Englisch; deutsche Domain-Doku bewusst kennzeichnen).
4. **Batch D — P3 Info / Beobachtungen (keine akute Änderung):**
   - Tool-Umfang < 8 (96 Templates) nur bei konkretem Bedarf erweitern; minimaler Tool-Umfang ist kein Fehler.
   - Englisch-only interne Templates (71) als konsistent bestätigen; Provider-Literale (9 Zeilen) sind Allowlist/Beispiel/Quellzitat und nur bei Gelegenheit bereinigen.

