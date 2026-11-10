# Phase I Konzept-Fahrplan (Features/RFC)

> Status: DRAFT
> Basis: `origin/main a3d65da4` | Roadmap-Phase I (Welle 5, `docs/superpowers/plans/2026-11-10-backlog-roadmap.md`) | 17 Issues
> Dies ist KEIN Umsetzungsplan, sondern ein Konzept-Fahrplan: je Issue Concept -> Spec -> Approval-Gate -> Umsetzungsplan.

**Goal:** Reihenfolge, Entscheidungsbedarf und Abhängigkeiten für die 17 Phase-I-Issues festlegen (329, 330, 339, 548, 676, 679, 681, 783, 820+877, 832, 896, 957, 958, 1004, 1106, 1113). #898, #317 (Phase B) und #1000 (Phase C) sind per Entscheidung 16 vorgezogen und hier NICHT enthalten.
**Architecture:** Je Issue eine Stufenfolge. Stufe 1 Concept (docs/concepts), Stufe 2 Spec (docs/specs, `Status: APPROVED` nötig, M/L/XL), Stufe 3 Approval-Gate (User), Stufe 4 Umsetzungsplan im Plan-Template (eigener Teil-PR je Feature, Roadmap §3). Keine Umsetzung in diesem Dokument.
**Tech Stack:** Markdown/YAML (Concepts, Specs); spätere Umsetzung Python 3.9+ (stdlib, PyYAML-Ausnahme), pytest.
**Spec:** keine, siehe je Issue (Spec-Gate vor jeder Umsetzung). Ausnahmen mit bestehender Spec: #339 (APPROVED), #957 (DRAFT), #1113 (Spec als Teil des Umsetzungsplans, Entscheidung 15).

`pipeline_stages`-Frontmatter entfällt: kein Plan für eine `plan-driven`-Pipeline.

## Global Constraints

- Entscheidungen 1-16 der Roadmap §7 sind bindend (hier relevant: 7, 9, 14, 15, 16).
- Keine Umsetzung, kein Code, keine Issue-/PR-Änderung durch dieses Dokument.
- M/L/XL: Umsetzungsplan erst gegen Spec mit `Status: APPROVED`.
- Spätere Umsetzung: Python 3.9-kompatibel, stdlib + PyYAML, provider-agnostisch über Config-Keys/Capability-Flags (kein `if provider == ...`), englische Conventional-Commits <=72 Zeichen, keine Worktree-Isolation, Tests `python3 -m pytest <file>::<test>`, `python3 scripts/sync.py --validate`.
- Phase I startet erst nach Wellen 1-4 (Roadmap §5); Teil-PRs je Feature, ein offener Phasen-PR gleichzeitig außer bei disjunkten Dateien.
- Zeilenanker veralten; vor jeder Stufe Freshness-Check (`check_plan_refs.py` existiert in W NICHT, Glob ohne Treffer).

## File Structure

Nur Namen; angelegt erst in der jeweiligen Stufe (Pfade relativ zu W = `/home/hermes/repos/agent-meta/.tmp/wt-phase-plans`).

Concepts (`W/docs/concepts/`):
- Create: `se-baseline-change-control-329.md`, `se-metrics-reporting-330.md` (oder ein gemeinsames `se-governance-layer-329-330.md`, siehe Entscheidung N1)
- Create: `meta-agent-manager-rfc-548.md`
- Create: `hacs-best-practice-676-1106.md` (gemeinsam, siehe N2)
- Create: `web-best-practices-preset-679.md`
- Create: `subagent-liveness-681.md` (klein, evtl. direkt S-Doku)
- Create: `merge-policy-783.md`
- Create: `domain-clusters-and-family-layer-820-877.md` (Entscheidung 7, XL)
- Create: `config-overlay-local-832.md`
- Create: `project-roles-958.md`
- Create: `planner-parallel-phase-model-1004.md`
- Create: `ask-user-tool-contract-1113.md` NICHT nötig (Entscheidung 15: Spec ist Teil des Umsetzungsplans)

Specs (`W/docs/specs/`, Datumspräfix bei Anlage):
- Create: `<datum>-se-baseline-cr-spec.md`, `<datum>-se-metrics-spec.md` (329/330)
- Create: `<datum>-meta-agent-manager-spec.md` (548, je Teil B/C/D)
- Create: `<datum>-hacs-best-practice-spec.md` (676+1106)
- Create: `<datum>-web-best-practices-preset-spec.md` (679)
- Create: `<datum>-merge-policy-spec.md` (783)
- Create: `<datum>-domain-clusters-family-layer-spec.md` (820+877)
- Create: `<datum>-config-overlay-local-spec.md` (832)
- Create: `<datum>-project-roles-spec.md` (958)
- Create: `<datum>-planner-parallelism-spec.md` (1004, intern Teile A-F)
- Create: `<datum>-hacs-migration-a-c-spec.md`, `-d-spec.md`, `-e-spec.md`, `-f-spec.md` (1106, Teilspecs, Entscheidung 14)
- Modify: `2026-10-11-pr-templates-spec.md` (957, DRAFT -> Freigabe)
- Modify: `2026-10-07-339-se-housekeeper-standardization.md` nur falls Rest-Arbeit neu geschnitten wird

Umsetzungsplan #1113: ein Dokument `W/docs/superpowers/plans/<datum>-ask-user-tool-contract-1113.md` mit eingebettetem Spec-Abschnitt und Provider-Matrix.

## Vorgehensmodell (gilt für alle 17)

| Stufe | Artefakt | Gate |
|---|---|---|
| 1 | Concept (S-Issues: entfällt, direkt Spec/Plan) | Reviewer-OK |
| 2 | Spec mit Ist-Verifikation im Code | `Status: APPROVED` durch User (kein Self-Approve) |
| 3 | Approval-Gate | User-Freigabe, dann Plan |
| 4 | Umsetzungsplan (Template, TDD) + Teil-PR | CI grün, Squash-Merge |

## Fahrplan je Issue

Aufwandsklasse nach spec-plan-Gate (S/M/L/XL). Existenz-Aussagen "verifiziert" = in W gelesen/gegrept; sonst als "unverifiziert" markiert.

### Gruppe 1: SE-Kaskade (329, 330, 339)

**#339 (M, Rest-Arbeit)**
- Artefakte: Concept liegt NICHT mehr unter `docs/concepts/se-cascade-optimization-339.md`, sondern archiviert `W/docs/concepts/archive/2026-06-se-cascade-optimization-339.md` (Status dort "Konzept-Entwurf v1.2"). Spec `W/docs/specs/2026-10-07-339-se-housekeeper-standardization.md` hat Frontmatter `status: APPROVED` (approved 2026-10-07, by concept-reviewer), Review-Datei vorhanden, ADR-/Frontmatter-Prüflogik HK-1..HK-5 laut Spec §0 bereits in `scripts/lib/consistency/se_cascade.py`, CLI `sync.py --validate-se`. Auch `W/docs/architecture/07-se-cascade.md`.
- Abweichung zur Roadmap: Roadmap nennt Concept unter `docs/concepts/se-cascade-optimization-339.md`; existiert dort nicht (archiviert). "Concept-Stufe" entfällt, Spec ist schon APPROVED.
- Reihenfolge: ZUERST (kleinster Weg zum Umsetzungsplan, aber Freigabe-Aussage "APPROVED durch concept-reviewer" ist keine User-Freigabe, siehe N3).
- Entscheidungen: N3 (Gilt die Reviewer-Freigabe, oder braucht es User-Re-Approval?); Rest-Arbeit-Umfang nach Spec §5 Phasen-Plan gegen heutigen Code neu prüfen.
- Abhängigkeiten: keine auf A-H. Berührt `agents/1-generic/se-*.md`, damit gleiche Dateien wie 329/330 (sequentiell).
- Aufwand: M (laut Spec §10 Größen-Korrektur).

**#329 (L, Design) und #330 (L, Design)**
- Artefakte: nur Issue-Text (Concept-Platzhalter "Do NOT implement yet"); keine Concept-/Spec-Datei in W gefunden (Glob docs/concepts, docs/specs).
- Reihenfolge: nach #339 (gemeinsame se-*-Templates und Frontmatter-Schema aus #339 sind Voraussetzung für Baseline-Marker und Metriken). #329 vor #330 (Volatility-Index in #330 braucht CR-Daten aus #329).
- Entscheidungen: N1 (ein gemeinsames Concept oder zwei); Baseline-Freeze-Konfiguration in `project.yaml` ja/nein; neue Rolle für Metriken oder Erweiterung bestehender se-Agenten; Interaktion mit `requirements`- und `release`-Agent.
- Abhängigkeiten: #339; Phase C (Schema/Config-Änderungen, #1141 Schema-Warnung für neue Keys); Phase H (#1167 REQ-ID-Format).
- Aufwand: L je (Design, neue Layer).

### Gruppe 2: RFC und Plattform-/Preset-Inhalte (548, 676, 1106, 679, 681)

**#548 (XL, RFC)**
- Artefakte: nur Issue (RFC mit Abschnitten A-D, Basis #540, #547). Kein Concept/Spec in W gefunden.
- Reihenfolge: zuletzt in der Gruppe; zuerst RFC in Teile zerlegen (B Erweiterungen, C, D), jeder Teil bekommt eigenes Concept. Teil B1 (evaluation-gate) überschneidet sich mit #969/`eval_gate.py` (Phase H), B2 (drift-guard) mit `branch-guard.md`.
- Entscheidungen: N4 (RFC wird nur als Themenzerleger genutzt: welche Teile B/C/D werden überhaupt Issues, welche verworfen). Ohne diese Entscheidung kein Concept planbar.
- Abhängigkeiten: #547 (Phase A, Schließkandidat), #540, Phase H (#969), Phase D (Guards).
- Aufwand: XL (RFC, nicht als ein Teil planbar).

**#676 und #1106 (HACS, gemeinsame Datei `rules/2-platform/hacs-integration-development.md`, in W vorhanden)**
- #676 (M-L): Issue mit 8 Lücken (IQS, brand assets, runtime_data, Entity-Naming, pytest-HA-Harness, Lint, HACS-Publish, Repairs). Externe HA-/HACS-Aussagen unverifiziert (Roadmap §6), Quellen-URLs nicht geprüft. Kein Concept/Spec in W gefunden. Plattform-Configs in W: `platform-configs/hacs.defaults.yaml`, `homeassistant.defaults.yaml`, `sharkord.defaults.yaml`.
- #1106 (L, Entscheidung 14): Aufteilung A+C, D, E, F, abgestimmt mit #1102 (closed, Commit `23893133`). Teil B laut Issue Delta zu #1102; Roadmap nennt offen A, D, E, F; Issue-Tabelle trennt B (Delta) separat, daher B vor Spec gegen heutige Regeldatei prüfen (N5).
- Reihenfolge: Concept #676 (Faktenprüfung der HA-Aussagen zuerst), dann Spec #1106 Teil A+C, dann D, E, F als Teilspecs. #676-Punkt 3 (runtime_data statt hass.data) und #1106 A berühren dieselben Regelabschnitte, daher koordiniert in einem Concept `hacs-best-practice-676-1106.md`, aber getrennte Teil-PRs, sequentiell (gleiche Datei).
- Entscheidungen: N2 (ein gemeinsames Concept für 676+1106, Empfehlung ja); N5 (Teil B); wer verifiziert HA-/HACS-Aussagen (Web-Recherche durch Researcher-Rolle, Quellen mit Datum).
- Abhängigkeiten: Phase E/F nicht; Phase B/C nicht inhaltlich. #877 (HACS-Familie "ha-gauge") nutzt die Plattform, aber unabhängig.
- Aufwand: #676 M, #1106 L (vier Teilspecs).

**#679 (M, Design/Config)**
- Artefakte: nur Issue; in W kein `web-best-practices` (Grep über config/scripts/agents/rules/platform-configs/pr-templates ohne Treffer, Brace-Glob eventuell unzuverlässig, siehe "Nicht verifiziert"); `platform-configs/` hat kein Web-Preset.
- Reihenfolge: nach #676 (gleiches Muster Plattform-Preset mit Variablen, Lernkurve), vor #957 (PR-Templates mit `{{platform.<p>.<key>}}` brauchen Plattform-Variablenmodell).
- Entscheidungen: N6 (Preset-Schnitt: ein Preset oder SEO/A11y/DSGVO getrennt; Pflege-/Aktualitätsregel für DSGVO/WCAG-Inhalte; juristische Aussagen "keine Rechtsberatung").
- Abhängigkeiten: Phase C (Config-Schema, #1141: neue Preset-Keys ins Schema); Phase E (#1186 Artefaktorte, falls Preset Doku ablegt).
- Aufwand: M.

**#681 (S-M, Doku/Guidance)**
- Artefakte: nur Issue. Ziel ist Skill `subagent-driven-development` (Harness-Skill, nicht im Repo verifiziert) oder framework-eigene Orchestrator-Regeln.
- Reihenfolge: früh und klein; kein Concept nötig, direkt S-Spec/Plan. Inhaltlich eng mit #1004 Teil E und Phase D #1176 (Orchestrator beendet Turn bei laufenden Workern); als Querverweis abstimmen.
- Entscheidungen: N7 (Wo lebt die Liveness-Guidance: Orchestrator-Template `orchestrator.md` BARRIER-Abschnitt, neue Rule oder Skill; Schwellwert 90 min fest oder konfigurierbar).
- Abhängigkeiten: Phase D (#1176) vor Umsetzung, sonst Doppelarbeit in `orchestrator.md`.
- Aufwand: S-M.

### Gruppe 3: Governance/Config/Architektur (783, 832, 958, 820+877)

**#783 (M-L, Config + Guard)**
- Artefakte: nur Issue. Grep nach `merge-policy|auto_merge|merge_gate` in config/scripts/agents/rules ohne Treffer (bestätigt Issue-Aussage "existiert nicht", mit Vorbehalt Brace-Glob).
- Reihenfolge: nach Phase D (Guard-Pfad, #1210 Rollenbindung per Harness-Feld, #1172 Merge-Muster dokumentieren) und nach #832 (Overlay), weil `git.merge-policy` pro Projekt/Provider-Override Config-Precedence braucht.
- Entscheidungen: N8 (Schlüsselname `git.merge-policy` vs `merge_gate`; ob `auto` überhaupt angeboten wird; Verhältnis zu #1172 (Auto-Mode-Classifier blockiert Merges), das Merge-Muster dokumentieren will).
- Abhängigkeiten: Phase D (`orchestrator-guard`), Phase C (Schema), #832.
- Aufwand: L (Schema, Guard, Prompt-Rendering, Admin-UI).

**#832 (M, Config-Overlay)**
- Artefakte: nur Issue. `scripts/lib/config.py` hat `def load_config` bei Zeile 331 (Issue nennt `:221`, veraltet, Abweichung zur Roadmap/Issue); Funktion ist "single funnel".
- Reihenfolge: früh in Phase I, vor #783 und #958 (beide brauchen definierte Config-Quellen). Läuft frühestens nach Phase C (Config-Dateien `config.py`, #1141, #1142 gleiche Dateien).
- Entscheidungen: N9 (Deep-Merge-Regeln für Listen, `null`, Lösch-Semantik; Schutz gegen `.local` mit Credentials im Commit; Doctor-Anzeige der Effektiv-Quelle; `.gitignore`-Eintrag über `gitignore.py` (Phase C #1085c)).
- Abhängigkeiten: Phase C (insb. #1141, #1142, #1085c `gitignore.py`).
- Aufwand: M (Ist-Doc sagt M; Querwirkung auf alle Config-Consumer eher L-Rand).

**#958 (L)**
- Artefakte: nur Issue; `scripts/lib/config.py:2339` `variables["PROJECT_SPECIFIC_AGENTS"] = ""` (verifiziert, Zeile 2337 Kommentar "placeholder for future ..."; Issue nennt `~1694-1714`, veraltet). Context-Profiles-Spec `W/docs/specs/2026-10-11-context-profiles-spec.md` vorhanden (Q16 zurückgestellt); Abhängigkeit IC-17/IC-18 (Active-Set-Contract) im Code nicht geprüft.
- Reihenfolge: nach #832 und nach der `context.py`-Aufteilung (Phase C Plan `2026-11-11-phase-c-1086i-context-split.md`), weil Active-Set/Agent-Tabelle in `context.py` liegen.
- Entscheidungen: N10 (Quelle `.meta-config/agents/` plus `project-roles:`: beides oder eines; Kollision mit Framework-Rollen gleichen Namens; Doctor-Check Umfang).
- Abhängigkeiten: Phase C (1086i), #832, Context-Profiles-Spec IC-17/IC-18 (Status der Umsetzung ungeprüft).
- Aufwand: L.

**#820 + #877 gemeinsam (XL, Entscheidung 7)**
- Artefakte: nur Issues; kein Concept. #820 nennt 12 Fundstellen mit `glob("*.md")` (Tabelle im Issue); Grep in W/scripts zeigt tatsächlich 29 Treffer in 17 Dateien (u.a. `config_audit.py` 4, `crossrefs.py` 3, `admin-server.py` 2, `consistency-check.py` 2, `context.py` 1, `rules.py` 2, `commands.py` 2, `recovery.py` 1, `bootstrap.py` 1, `context_budget.py` 1, `docs.py` 1, `frontmatter.py` 2+1, `standalone.py` 2, `se_cascade.py` 2). Abweichung zur Issue-Tabelle: mehr Stellen, einige nicht in `1-generic`-Kontext (Einzelprüfung im Concept). `hermes_export.py` im Grep nicht gelistet (anderes Muster, Prüfung offen).
- Reihenfolge: letzte große Position (XL), erst nach #832, #958, #1141-Schema (Phase C); Layer-Modell (`2.5-subplatform`/`3.5-family` vs. `.meta-config family:`) ist Architekturentscheidung mit Wirkung auf Template-Discovery, Migration und Provider-Matrix.
- Entscheidungen: N11 (Reihenfolge innerhalb des gemeinsamen Concepts: 820 Domain-Unterordner als Schicht-0 vor 877 Familien-Layer, oder parallel); Name/Position der Familien-Schicht; Quelle (Canon-Repo vs. `.meta-config`) und Offline-/Pinning-Verhalten; Eindeutigkeit von Rollennamen (Stem); `based-on:`-Regex-Erweiterung; Migrationspfad.
- Abhängigkeiten: Phase C (`context.py`-Split 1086i, Config-Schema), #832, #958 (Active-Set), `bugfix-wave-plan.md:449` setzt #877 laut Roadmap voraus (nicht selbst geprüft).
- Aufwand: XL; Concept in Teilen, Spec in zwei Teilen (820, 877), je eigener Teil-PR.

### Gruppe 4: Admin-UI, PR-Templates (896, 957)

**#896 (M)**
- Artefakte: Plan `W/docs/plans/2026-10-07-admin-ui-network-and-manager-plan.md`, Status "Entwurf (DRAFT, wartet auf Nutzer-Freigabe; NICHT self-approved)" (Zeile 11). #897: laut Issue-Kommentaren (2026-10-29 "Abschluss mit Evidenz", `81b913c`, "Schließe als completed") faktisch erledigt; der Issue-Dump enthält keinen State-Header, daher Open/Closed-Status unverifiziert. Der Plan selbst nennt Merge-Status PR #913 "laut Orchestrator gemergt", nicht live verifiziert (Zeile 59). Admin-Server-Code: `scripts/admin-server.py:978` Bind-Host-Origin laut Kommentar, nicht von mir neu gelesen.
- Abweichung zur Roadmap: Roadmap sagt "hängt an #897"; die Kommentare zeigen, dass #897 inhaltlich fertig ist. Abhängigkeit damit voraussichtlich aufgelöst, State noch prüfen.
- Reihenfolge: ZUERST in Phase I (nur Freigabe des bestehenden DRAFT-Plans nötig, kleinste Distanz zur Umsetzung). Plan vor Freigabe gegen heutigen Code (Phase B #1173/#898 berühren `admin-server.py`/`admin-ui.html`) neu prüfen.
- Entscheidungen: N12 (Viz-Dashboard 8765 bindet bei `--host 0.0.0.0` netzweit, MCP 9090 loopback: gewollt oder anpassen; Issue-AK 4); User-Freigabe des DRAFT-Plans.
- Abhängigkeiten: Phase B (`admin-server.py`, `admin-ui.html`, #1173, #898, #317 Viz-Dashboard), #897.
- Aufwand: M.

**#957 (L)**
- Artefakte: Spec `W/docs/specs/2026-10-11-pr-templates-spec.md`, Status DRAFT (Zeile 11, "Approval-Marker `Status: APPROVED` ..." fehlt); `spec-id SPEC-PR-TEMPLATES-2026-10-11` laut Issue, 19 AK, IC-01..IC-11, offene Fragen. Im Repo existiert kein `pr-templates/`-Verzeichnis (Glob `{pr-templates,platform-configs}/*` listet nur `platform-configs`). Grep nach `pull_request_template` ohne Treffer in config/scripts/agents/rules/.
- Reihenfolge: nach #679 und Phase F (#1188 Label-Taxonomie, gleiche Host-/`GIT_PLATFORM`-Pfadlogik, PR-Label-Vorschläge) und Phase E (#1186 Artefaktorte-Matrix: wohin PR-Templates und `.meta-config/pr-templates/` gehören). Spec zuerst auf Konsistenz mit #1186/#1188 prüfen und neu datieren.
- Entscheidungen: N13 (offene Fragen der Spec auflösen; Freigabe durch User; MVP-Set `default/bugfix/release/docs`; Manager-Rückmeldung an Framework, Zusammenhang #548).
- Abhängigkeiten: Phase E (#1186), Phase F (#1188), Phase C (Schema-Key `pr-templates`), #679.
- Aufwand: L.

### Gruppe 5: Planner/Orchestrator (1004, 1113)

**#1004 (L, Entscheidung 9: ungeteilt, Teile E und F bleiben im Issue)**
- Artefakte: nur Issue. `W/agents/1-generic/planner.md` Frontmatter `version: "1.6.1"`; `parallel_with`/`conflicts_with` im Planner-Template nicht vorhanden (Grep ohne Treffer, verifiziert). `W/agents/1-generic/orchestrator.md:258` Abschnitt "## 7. BARRIER protocol" (Roadmap nannte `:240-276`, Abschnittsgrenzen jetzt 258-271+, Anker veraltet).
- Reihenfolge: Spec gliedert intern A (Parallelitätsmodell), B (Phasen/PR-Grenzen), C (Review-Befunde einarbeiten), D (Live-Review-Phase), E (Orchestrator-Abschluss), F (Arbeitsteilung/Bash für planner). E ist inhaltlich Phase D (#1176) und #681; daher E-Teil erst nach #1176-Umsetzung, A-D und F früher. Spec-Reihenfolge der Teile: A, B, C, D, F, E.
- Entscheidungen: N14 (F: reine Doku-Arbeitsteilung oder read-only Bash-Allowlist für planner; Letzteres ist Berechtigungsänderung, Security-relevant); `max_concurrent_agents`-Quelle (Host-Ressourcen, Config-Key?); Format des Dependency-Graphen (Mermaid vs ASCII). Dieser Fahrplan nutzt selbst die Plan-Template-Konvention; Planner-Template-Änderung muss mit `plan-driven`-Pipeline-Stages und dem verpflichtenden `pipeline_stages`-Frontmatter kompatibel bleiben.
- Abhängigkeiten: Phase D (#1176 Orchestrator beendet Turn; #1168 git-Trailer), #681; sync-Auswirkung: Template-Version-Bump `planner.md`, `--validate`.
- Aufwand: L (ein Spec mit sechs Teilen, ein Teil-PR je Teil A-D, E, F).

**#1113 (L, Entscheidung 15)**
- Artefakte: nur Issue. `agents/1-generic/orchestrator.md:22` Fallback-Zeile mit `ask-user={{UNKNOWN_FALLBACK_ASK_USER}}` (verifiziert), `:304` "Fallback: ask-user via `main_chat` → meta-feedback → main-chat" (verifiziert), `:105` Guardrail zu erfundenen Tool-Aufrufen (Zeile existiert, Wortlaut abgeschnitten, nicht ausgelesen). Issue nennt Zeilen `:290-295` (Abweichung: jetzt `:304`). `config/provider-capabilities.yaml:57-66` (`route_intent_tool: false`) und `config/provider-tools.yaml` nicht neu gelesen; Capability-Flag `ask_user_tool` existiert noch nicht (Grep `ask_user_tool` ohne Treffer in W).
- Reihenfolge: ein einziges Dokument Umsetzungsplan mit eingebettetem Spec-Abschnitt (Entscheidung 15). Gate: Spec-Abschnitt braucht `Status: APPROVED`, vorher keine Umsetzungstask ausführbar. Zuerst Provider-Matrix erheben (welche Provider haben eine Ask-User-Funktion; Roadmap §6: ungeprüft), dann Vertrag (Capability-Flag + Fallback-Text), dann Umsetzung nach dem `route_intent_tool`-Muster.
- Entscheidungen: N15 (Vertragsname `AskUserQuestion` provider-gemappt; Capability-Key-Name; Verhalten bei fehlendem Tool: strukturierter Textblock im Chat oder Relay über main_chat). Provider ohne Tool dürfen nicht stillschweigend `ask-user=true` melden.
- Abhängigkeiten: Phase D (#1176, gleiche Datei `orchestrator.md`), Phase G (Provider-Capability-Tabellen, #1171 Benennung `provider-tools.yaml`), Phase C (Schema/Capability-Validierung); #1004 Teil E (gleiche Datei, sequentiell).
- Aufwand: L.

## Gesamtreihenfolge (Vorschlag)

| Rang | Issue | Grund |
|---|---|---|
| 1 | #896 | Plan liegt als DRAFT vor, nur Freigabe/Refresh |
| 2 | #339 | Spec APPROVED (Reviewer), nur Rest-Arbeit + Re-Approval |
| 3 | #681 | klein, Guidance, nach Phase D #1176 |
| 4 | #832 | Basis für #783, #958, #820/877; nach Phase C |
| 5 | #783 | nach #832 und Phase D |
| 6 | #1004 (A-D, F) dann E | Spec je Teil; E nach #1176 |
| 7 | #1113 | nach Phase D/G und #1004-E (gleiche `orchestrator.md`) |
| 8 | #676 + #1106 | gemeinsames Concept, Faktenprüfung zuerst |
| 9 | #679, #957 | Preset-Muster vor PR-Templates; #957 nach Phase E/F |
| 10 | #958 | nach #832, 1086i |
| 11 | #329, #330 | nach #339 |
| 12 | #820 + #877 | XL, zuletzt, nach #832/#958 |
| 13 | #548 | RFC, nur Themenzerlegung, erst nach N4 |

Parallel-Möglichkeit (Dateilisten disjunkt, im jeweiligen Plan zu prüfen): {#896} || {#339, #329, #330} || {#676, #1106, #679}. Sequentiell wegen gleicher Datei: #1004-E, #1113, #681 (`orchestrator.md`); #676 und #1106 (`hacs-integration-development.md`); #832, #958, #820/#877 (`config.py`/`context.py`).

## Abhängigkeiten auf Phasenpläne (existierende Dateien in W/docs/superpowers/plans/)

- Phase A: `2026-11-11-phase-a-hygiene.md` (#547 für #548).
- Phase B: `2026-11-11-phase-b-small-bugs.md` (`admin-server.py`/`admin-ui.html` für #896).
- Phase C: `2026-11-11-phase-c-sync-config.md`, `2026-11-11-phase-c-1086i-context-split.md` (Config-Schema, `context.py`-Split; für #832, #958, #820/877, #783, #679, #957).
- Phase D: `2026-11-11-phase-d-guards-hooks.md` (Guard, `orchestrator.md`; für #783, #1004-E, #1113, #681).
- Phase E: `2026-11-11-phase-e-artifact-locations.md` (für #957, #679).
- Phase F: `2026-11-11-phase-f-label-taxonomy.md` (für #957).
- Phase G: kein Plan in W vorhanden (Glob: keine `phase-g*`-Datei); #1113 hängt von Provider-Capability-Tabellen ab, Stand unbekannt.
- Phase H: `2026-11-11-phase-h-context-eval.md` (#548-B1 ~ #969; #1167 für #329/#330).

## Offene Entscheidungen (neu)

Empfehlung jeweils zuerst.
- N1 (#329/#330): ein gemeinsames Concept `se-governance-layer` (Empfehlung) oder zwei getrennte.
- N2 (#676/#1106): ein gemeinsames Concept (Empfehlung), getrennte Specs/PRs; oder komplett getrennt.
- N3 (#339): Spec-Status `APPROVED` stammt von `concept-reviewer`; User-Re-Approval nötig (Empfehlung ja) oder gilt sie.
- N4 (#548): RFC nur als Themenquelle, jeder akzeptierte Teil bekommt eigenes Issue/Concept (Empfehlung); oder RFC als Ganzes als Concept.
- N5 (#1106): Teil B (Delta zu #1102) gegen den Stand von `rules/2-platform/hacs-integration-development.md` prüfen und in A+C einarbeiten (Empfehlung) oder eigener Teil.
- N6 (#679): ein Preset mit drei Variablenblöcken (Empfehlung) oder drei Presets; Aktualitätsregel für DSGVO/WCAG.
- N7 (#681): Ablageort der Liveness-Guidance (Empfehlung: `orchestrator.md` BARRIER-Abschnitt plus kurze Rule), 90-min-Schwelle konfigurierbar oder fest.
- N8 (#783): Schlüsselname und ob `auto` angeboten wird (Empfehlung: nur `manual`/`agent-allowed` in Stufe 1, `auto` später); Abgrenzung zu #1172.
- N9 (#832): Deep-Merge-Semantik für Listen und `null`, Credentials-Schutz.
- N10 (#958): beide Quellen (`.meta-config/agents/` und `project-roles:`) oder nur `project-roles:` (Empfehlung: beide wie im Issue); Kollisionsregel.
- N11 (#820/#877): Reihenfolge innerhalb des gemeinsamen Concepts (Empfehlung: 820 zuerst, dann 877 auf der rekursiven Discovery); Layer-Name und Quelle.
- N12 (#896): Bindeverhalten Viz-Dashboard 8765 vs MCP 9090 (Empfehlung: dokumentieren, nicht ändern, bis Absicht geklärt); State von #897 live prüfen.
- N13 (#957): Antworten auf die offenen Fragen der DRAFT-Spec; User-Freigabe.
- N14 (#1004 F): reine Doku-Arbeitsteilung (Empfehlung) oder read-only Bash-Allowlist für `planner` (Berechtigungsänderung, Security Boundary prüfen).
- N15 (#1113): Capability-Key-Name und Fallback-Modus bei fehlendem Tool.

## Frische-Check-Referenzen

- #329, #330, #339, #548, #676, #679, #681, #783, #820, #832, #877, #896, #897, #957, #958, #1004, #1102, #1106, #1113, #898, #317, #1000, #1176, #1168, #1172, #1186, #1188, #1141, #1142, #1085, #1086, #1167, #969, #540, #547, #1171, #885
- docs/concepts/archive/2026-06-se-cascade-optimization-339.md
- docs/concepts/se-cascade-optimization-339.md (existiert nicht)
- docs/specs/2026-10-07-339-se-housekeeper-standardization.md
- docs/specs/2026-10-11-pr-templates-spec.md
- docs/specs/2026-10-11-context-profiles-spec.md
- docs/specs/2026-11-09-artifact-locations-matrix-spec.md
- docs/specs/2026-11-09-issue-label-taxonomy-spec.md
- docs/plans/2026-10-07-admin-ui-network-and-manager-plan.md
- docs/architecture/07-se-cascade.md
- docs/superpowers/plans/2026-11-10-backlog-roadmap.md
- docs/superpowers/plans/2026-11-11-phase-a-hygiene.md
- docs/superpowers/plans/2026-11-11-phase-b-small-bugs.md
- docs/superpowers/plans/2026-11-11-phase-c-sync-config.md
- docs/superpowers/plans/2026-11-11-phase-c-1086i-context-split.md
- docs/superpowers/plans/2026-11-11-phase-d-guards-hooks.md
- docs/superpowers/plans/2026-11-11-phase-e-artifact-locations.md
- docs/superpowers/plans/2026-11-11-phase-f-label-taxonomy.md
- docs/superpowers/plans/2026-11-11-phase-h-context-eval.md
- agents/1-generic/planner.md
- agents/1-generic/orchestrator.md
- rules/2-platform/hacs-integration-development.md
- platform-configs/hacs.defaults.yaml
- platform-configs/homeassistant.defaults.yaml
- scripts/lib/config.py
- scripts/lib/config.py::load_config
- scripts/lib/config.py::PROJECT_SPECIFIC_AGENTS
- scripts/lib/consistency/se_cascade.py
- scripts/lib/config_audit.py
- scripts/admin-server.py
- config/provider-capabilities.yaml
- config/provider-tools.yaml
- scripts/check_plan_refs.py (existiert nicht, Glob ohne Treffer)

## Nicht verifiziert

- Open/Closed-Status von #897 (Dump ohne State-Header; nur Kommentare gelesen).
- #339-Spec: `status: APPROVED` nur Frontmatter gelesen; Phasen-Plan §5 und Rest-Arbeit gegen heutigen Code nicht geprüft; ob Rest-Arbeit schon umgesetzt ist.
- Alle Issues: Texte nur in den ersten 40-60 Zeilen gelesen (#1004 bis AK, #1106 bis Teil B, #1113 bis Vertragstabelle, #548, #676, #679, #681, #783, #832, #820, #877, #957 teilweise); Kommentare bei den meisten nicht gelesen.
- Grep-Negativbefunde (`merge-policy`, `web-best-practices`, `pull_request_template`, `ask_user_tool`) nutzten Brace-Globs; bei fehlerhafter Glob-Auflösung wären Treffer unterdrückt.
- `hermes_export.py`-Fundstellen von #820 nicht neu gezählt; 29 Treffer-Zählung nur nach Muster `glob("*.md")`.
- Existenz/Umsetzung von IC-17/IC-18 (Active-Set) für #958 nicht geprüft.
- `bugfix-wave-plan.md:449` (setzt #877 voraus) nicht gelesen.
- Externe HA/HACS-Aussagen (#676, #1106) und Opencode/Provider-Fähigkeiten für #1113 nicht geprüft.
- Inhalte der Phasenpläne A-H nur über Dateinamen referenziert, nicht gelesen; Phase G Plan fehlt.
- Aufwandsklassen sind Planner-Einschätzung; Aufwandsschätzung per `effort-estimator` steht aus.

## Self-Review

- 17 Issues je genau einmal behandelt: 329, 330, 339, 548, 676, 679, 681, 783, 820+877 (zwei Nummern in einem Abschnitt), 832, 896, 957, 958, 1004, 1106, 1113 (17 Nummern; #898, #317, #1000 ausgeschlossen).
- Keine TBD/Platzhalter außer bewusst als "<datum>" in Dateinamen künftiger Artefakte.
- Code-Aussagen mit Beleg: `config.py:331` load_config, `config.py:2339` PROJECT_SPECIFIC_AGENTS, `planner.md:3` Version 1.6.1 ohne `parallel_with`, `orchestrator.md:22/258/304`. Abweichungen zur Roadmap/Issue dokumentiert (#339-Concept archiviert, #832 `:221` vs `:331`, #1004 BARRIER `:258`, #1113 `:304`, #820 29 statt 12 Treffer, #896-Abhängigkeit #897).
- Mehrere Aussagen als unverifiziert markiert statt behauptet.
