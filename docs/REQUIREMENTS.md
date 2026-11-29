# Anforderungen — agent-meta

> Einzige Quelle der Wahrheit für alle Anforderungen des agent-meta Frameworks.
> Format: `REQ-xxx` (dreistellig) oder thematisch präfixiert (z.B. `REQ-CMD-xx`).
> Einmal vergebene IDs dürfen nie geändert oder wiederverwendet werden.

---

## Commands-System

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-CMD-01 | sync.py verwaltet Commands über ein Vier-Schichten-Modell mit den Verzeichnissen `commands/0-external/`, `commands/1-generic/` und `commands/2-platform/`. Layer-Priorität (höchste gewinnt): 2-platform überschreibt 1-generic, 0-external liefert eigenständige Commands. Bei 2-platform gilt Naming-Konvention: `<platform>-<name>.md` → Output `<name>.md`. | Must |
| REQ-CMD-02 | sync.py kopiert bei jedem normalen Sync alle aktiven Commands nach `.claude/commands/`. Dabei werden `{{VAR}}`-Platzhalter analog zu Rules substituiert. Veraltete Dateien werden über Stale-Tracking via `.claude/commands/.agent-meta-managed` erkannt und entfernt. Der Sync findet nur statt wenn `"Claude"` in den konfigurierten `ai-providers` des Projekts enthalten ist. | Must |
| REQ-CMD-03 | sync.py kopiert bei jedem normalen Sync alle aktiven Commands nach `.continue/prompts/`. Continue-Frontmatter-Felder `name` und `description` werden unverändert übernommen. Fehlt `invokable: true` im Frontmatter, fügt sync.py es automatisch hinzu. Stale-Tracking via eigenen Continue-Commands-Index `.continue/prompts/.agent-meta-commands-managed` (`commands_managed_index` in `config/ai-providers.yaml`), getrennt vom Rollen-Index `.agent-meta-managed`. Der Sync findet nur statt wenn `"Continue"` in den konfigurierten `ai-providers` des Projekts enthalten ist. | Must |
| REQ-CMD-04 | Die Logik für das Commands-System wird in einem neuen Modul `scripts/lib/commands.py` implementiert. Das Modul enthält mindestens `collect_command_sources()` und `sync_commands_for_provider()`. Es ist analog zu `scripts/lib/rules.py` aufgebaut und darf maximal 600 Zeilen umfassen. | Must |
| REQ-CMD-05 | Commands benötigen keine Enable/Disable-Konfiguration in `.meta-config/project.yaml`. Sie werden automatisch kopiert, sobald der zugehörige Provider (Claude oder Continue) im Projekt aktiv ist. Es ist kein Eintrag in `.claude/settings.json` erforderlich. | Must |
| REQ-CMD-06 | Claude-Commands übernehmen die Frontmatter-Felder `description`, `allowed-tools` und `argument-hint` unverändert aus der Quelldatei. Continue-Commands übernehmen `name` und `description` unverändert; sync.py ergänzt `invokable: true` automatisch, falls das Feld fehlt. Ausnahmen: die Generator-Direktive `requires_roles` wird von sync.py ausgewertet und aus dem generierten Frontmatter entfernt; `{{PLATZHALTER}}` im Command-Inhalt werden substituiert. Kein anderes Frontmatter-Feld wird von sync.py verändert oder entfernt. | Must |
| REQ-CMD-07 | Das Repository enthält einen generischen Claude-Slash-Command `commands/1-generic/doc-now.md`. Der Command `/doc-now` delegiert an den `documenter`-Agenten und veranlasst diesen, `CODEBASE_OVERVIEW.md` sofort zu aktualisieren. Der Command akzeptiert ein optionales `$ARGUMENTS`-Token, mit dem der Nutzer den zu dokumentierenden Bereich eingrenzen kann. | Should |
| REQ-CMD-08 | `sync.py --create-command <name>` legt eine projektspezifische Command-Datei unter `.claude/commands/<name>.md` an. Die so erstellte Datei bleibt bei späteren Syncs unangetastet, solange der Name nicht mit einem agent-meta-Command kollidiert; bei Kollision überschreibt der Sync die Datei ohne Backup und nimmt sie in den Managed-Index auf (kann später per Stale-Cleanup gelöscht werden). Das Verhalten ist analog zu `--create-rule <name>`. | Should |
| REQ-CMD-09 | Das Commands-System ist vollständig dokumentiert in `docs/guides/features/commands.md` (Schichten-Modell, Sync-Verhalten, Frontmatter-Felder, Anleitung zum Anlegen eines projektspezifischen Commands). Zusätzlich werden `CLAUDE.md` (Verzeichnisstruktur, Sync-Verhalten-Tabelle) und `docs/guides/setup/instantiate-project.md` (Verweis auf Commands) aktualisiert. | Should |
| REQ-CMD-10 | Jeder registrierte Provider trägt explizit ein `commands`-Capability-Feld (`commands: true|false`). Bei `commands: false` gibt sync.py eine explizite "not supported"-Information aus; bei `commands: true` ohne konfiguriertes `commands_dir` bricht sync.py mit einem harten Fehler ab. (Quelle: WP2) | Must |

---

## Agent-Generierung

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-GEN-01 | Agent-Templates mit `deprecated: true` im YAML-Frontmatter werden von sync.py aus der Generierung ausgeschlossen — sie erzeugen keine Agent-Datei und erscheinen nicht in CLAUDE.md-Tabelle/-Hints oder Visualisierung. Die Filterung erfolgt zentral in `collect_sources()` nach Auflösung der Layer-Override-Kette (1-generic < 2-platform < 3-project), sodass ein nicht-deprecated Override ein deprecated Basis-Template ersetzen kann. Fehlt das Feld oder ist es nicht explizit `true`, gilt das Template als aktiv (rückwärtskompatibler Default). | Must |

---

## Provider-Agnostik & Capability-Contracts

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-PROV-01 | In Dispatch-Pfaden darf keine Verhaltensverzweigung über `if provider ==` erfolgen. Jede Provider-spezifische Verzweigung ist über einen expliziten Capability- oder Config-Key auszudrücken; stille Defaults sind unzulässig. (Quelle: Issue #735) | Must |

---

## Sync-Sicherheit — Backup & Read-only-Audit

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-SYNC-01 | Vor jedem Sync-Overwrite einer von agent-meta verwalteten Datei legt sync.py ein zeitgestempeltes Backup an (fail-soft: ein fehlgeschlagenes Backup darf den Sync nicht abbrechen). Backup-Dateien sind gitignored. (Quelle: Issue #734) | Must |
| REQ-SYNC-02 | Der Audit-Modus `sync.py --audit-config` ist strikt read-only und darf weder `env.*`-Dateien noch `sync.log` schreiben. (Quelle: Issue #738) | Should |

---

## SE-Pipeline-Erweiterung — Teilresultat-Protokoll & Rollentrennung

> Quelle: `docs/concepts/archive/2026-06-se-pipeline-extension.md`

### Lösung A — Teilresultat-Protokoll (Persistence)

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-SE-01 | Jeder SE-Agent persistiert nach Abschluss seines Schrittes seinen strukturierten Output atomar (write-to-tmp + rename) in die definierte Datei innerhalb `docs/se/<projektname>/`. Das Frontmatter jeder Output-Datei enthält `step`, `agent`, `iteration`, `status`, `timestamp`, `schema_version`. | Must |
| REQ-SE-02 | Iterations-Suffix-Konvention: `*.iter-1.md`, `*.iter-2.md`, ... `*.iter-N.md` für Zwischenstände, `*.final.md` für die vom Critic approved finale Version. Single-Shot-Schritte (Requirements, Interfaces, Termination) ohne Iteration erhalten kein Suffix. | Must |
| REQ-SE-03 | Eine `.se-state.yaml`-Datei dient als Wiederaufnahme-Pointer mit `last_completed_step`, `next_expected_step` und `budget_consumed`. Eine neue Session liest diesen Pointer, identifiziert den letzten abgeschlossenen Schritt und setzt dort auf. | Must |
| REQ-SE-04 | Die `.se-state.yaml` wird atomar geschrieben (write-to-tmp + rename). Beim Lesen wird Schema-Validation durchgeführt; bei Korruption wird auf Verzeichnis-Inspektion als Fallback zurückgefallen. | Should |
| REQ-SE-05 | Die `output_parent_path`- und `FolderName`-Felder im A2A-Envelope-Payload legen den Zielpfad für die Persistenz fest. Die Verzeichnisstruktur folgt: `{SE_BASE_DIR}/{parent_path}/L{level}/{FolderName}/`. | Must |

### Lösung B — Rollentrennung Requirements vs. Architect

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-SE-10 | Der `se-requirements`-Agent DARF KEINE Architektur-Pattern, Technologien, Deployment-Topologien, interne Schnittstellen oder Protokolle festlegen. Stattdessen signalisiert er Architekturbedarf via `arch_impact: true`-Flag mit `arch_trigger`-Beschreibung. | Must |
| REQ-SE-11 | Das JSON-Output-Schema von `se-requirements` wird um die Felder `arch_impact` (bool, default false), `arch_trigger` (string, nur bei arch_impact=true), `acceptance_criteria` (string[]) und `scope` (enum: system/component/both) erweitert. | Must |
| REQ-SE-12 | Der `se-critic` erhält einen zusätzlichen Prüfschritt "Role Boundary Check" bei `review_target: "requirements"`. Dieser prüft auf verbotene Architektur-Begriffe und lehnt Requirements mit Rollenverstoß ab (status: rejected, correction_hint zur Reformulierung). | Must |
| REQ-SE-13 | Der `se-architect` empfängt mit der Black-Box-Anforderung die Liste aller `arch_impact: true`-Triggers und muss in seinem `architectural_rationale` explizit auf jeden eingehen. | Must |

### Lösung C — Pipeline-Trennung (optional)

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-SE-20 | Der Orchestrator klassifiziert eingehende SE-Aufträge basierend auf `scope` (system/component/both) und `arch_impact`-Flag in Pipeline A (System-Level, vollständiger Decomposition-Stack) oder Pipeline B (Component-Level, nur Developer + Reviewer + Validator). Default: `scope: system`. | Should |
| REQ-SE-21 | Pipeline A durchläuft: se-requirements → se-critic(req) → se-architect → se-critic(arch) → se-interface-mgr → se-termination. Endpunkt ist entweder leaf (Dispatch zu Pipeline B) oder continue (Spawn L+1). | Should |
| REQ-SE-22 | Pipeline B durchläuft: se-requirements(refinement) → se-developer-tier → se-code-reviewer → se-validator + se-verifier. Kein se-architect, kein se-interface-mgr, kein se-termination. Endpunkt ist V&V-Floor. | Should |

---

## Dynamische Modellerfassung & Tier-Presets

> Quelle: `docs/concepts/planned/dynamic-model-presets.md`

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-MOD-01 | `sync.py` erhält den CLI-Parameter `--update-models`, welcher das neue Modul `scripts/lib/model_discovery.py` aufruft, um verfügbare Modelle von den Provider-APIs (Anthropic, Gemini, Opencode-GO) abzurufen. | Must |
| REQ-MOD-02 | Abgerufene Modelle werden zentral in `config/generated/model-registry.json` gespeichert. | Must |
| REQ-MOD-03 | Ein Preis-Overlay (`config/pricing-overlay.yaml`) reichert die Modell-Daten um Input/Output-Kosten an, woraus ein normalisierter `Cost Factor` (Score 1-100) berechnet wird. | Must |
| REQ-MOD-04 | Die starre Modell-Zuweisung in `ai-providers.yaml` wird durch ein Preset-System (Verschiebungs-Matrix) ersetzt. Presets (Cheap, Normal, Advanced, Expensive, Expensive as Hell) mappen Agenten-Tiers dynamisch auf Modell-Klassen unter Berücksichtigung von Kostendifferenzierung (Verdünnung). | Must |
| REQ-MOD-05 | Jedes Preset besitzt eine `(SE)` Variante, die speziell Systems-Engineering Rollen (se-architect, se-critic etc.) künstlich um 1-2 Tiers aufwertet, bevor das Matrix-Mapping greift. | Must |
| REQ-MOD-06 | Projekte können ihr gewünschtes Preset global oder lokal über `.meta-config/project.yaml` definieren. Fehlt die Angabe, wird ein Standard-Preset (z.B. Normal) verwendet. | Must |
| REQ-MOD-07 | Die Admin UI (`scripts/admin-server.py`) erhält ein "Model Discovery & Pricing" Dashboard mit sortierbarer Modell-Tabelle, Crawl-Button und Heatmap, sowie einen Preset-Selector mit Live-Vorschau in den Project Settings. | Should |

---

## Admin UI Setup-Modus

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-ADM-01 | Wenn `admin-server.py` in einem Projekt gestartet wird, in dem noch keine `.meta-config/project.yaml` existiert, bricht der Server nicht mehr ab, sondern startet in einem interaktiven Setup/Onboarding-Modus. *Status: implementiert (Commits 18b5ca1f, 7f2ae830).* | Must |
| REQ-ADM-02 | Im Setup-Modus bietet die Admin UI einen geführten Assistenten (Wizard) an, mit dem die initiale `.meta-config/project.yaml` schrittweise visuell konfiguriert und anschließend `sync.py` zur Erst-Instanziierung ausgeführt werden kann. *Status: implementiert (Commits 4a7cf636, 7f2ae830, 50451c49).* | Must |
| REQ-ADM-03 | Ein Schreibversuch auf eine nicht-schreibbare Section der Admin UI wird mit einem expliziten 4xx-Status beantwortet. Die UI zeigt einen fehlgeschlagenen Save-Vorgang sichtbar als Fehler an. (Quelle: Issue #730) *Status: implementiert (Commit 0463641a).* | Should |

---

## Provider Context — Projektspezifische Notizen & User Content Injection

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-CTX-01 | Das Konzept für manuell gepflegte projektspezifische Notizen in Provider Context Files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md` etc.) wird überarbeitet. Der bisherige starr generierte Hinweistext `## Eigene Notizen\nHier kannst du eigene, projektspezifische Notizen eintragen...` soll durch ein eleganteres, weniger invasives Konzept ersetzt werden (z.B. Einbindung externer Custom-Notiz-Dateien aus `.meta-config/notes/` via Partials oder dezenteres Handling im Template). | Should |




---

## Performance der Testzyklen (PERF-001)

| ID | Anforderung | Priorität |
|----|-------------|-----------|
| REQ-PERF-01 | YAML-Parsing in `scripts/lib` läuft zentral über `io.yaml_safe_load` (libyaml-Loader mit Fallback) unter einem prozesslokalen Parse-Cache. Ausgabe aller Provider bleibt byte-identisch (AC-01-Hash-Gate). (Quelle: PERF-001, docs/specs/2026-11-28-perf-test-cycles-spec.md) | Must |
| REQ-PERF-02 | `AGENT_META_FSYNC=0` überspringt `fsync` ausschließlich für Test-Läufe; Produktions-Sync nutzt immer `fsync`. Mindestens ein CI-Job läuft mit `AGENT_META_FSYNC=1`. (Quelle: PERF-001, docs/specs/2026-11-28-perf-test-cycles-spec.md) | Must |
| REQ-PERF-03 | Die Testdoku (`tests/README.md`) beschreibt Mess-Gate, Cache-Invalidierung für In-place-Schreiber, Loader-Parität und das minimale Testset je Änderungstyp. (Quelle: PERF-001, docs/specs/2026-11-28-perf-test-cycles-spec.md) | Should |
