# Enge Ausnahmen vom Strict-Bash-Block — Spec

> Status: APPROVED (2026-12-31)
> Freigabe: durch den Nutzer, Dialog in der Main-Session am 2026-12-31 („Freigeben, Plan“); Entscheidungen F1–F7 unten.
> Review-Stand: Runde 2 endete mit CHANGES_REQUESTED. Der eine Blocker (`/status`-Gate an `STATUS_GUARD_STRICT`, siehe „Änderung Rev. 3“) wurde in Rev. 3 korrigiert; diese Korrektur wurde nicht erneut reviewt. Der Nutzer hat in Kenntnis dessen freigegeben.
> Revision: 3 (2026-12-31)
> Issue: #1832 — https://github.com/Popoboxxo/agent-meta/issues/1832
> spec-id: `SPEC-strict-bash-exceptions-2026-12-31`
> Design: `docs/specs/2026-12-31-strict-bash-exceptions-design.md`
> Klassifikation: Architectural (~21 Dateien inkl. Tests/Doku)
> Basis: `main` @ `e37c8a12`. Nichts wurde ausgeführt; alle Aussagen stammen aus Code-Lektüre.

**Änderung Rev. 3 (Review-Runde 2):** `/status`-Variante hängt an `STATUS_GUARD_STRICT` (Guard-Semantik je Provider) statt an `ORCH_MODE_STRICT`; `docs/api/cli-reference.md` und vier Sync-Dateien ergänzt; IC-6 und AC-10 im Wortlaut angeglichen.

**Änderung Rev. 2 (Review-Befunde):** Matcher erlaubt U+0020-Läufe und nachgestellte Leerzeichen; `/status` in Strict ohne Live-Probe (F3); Provider-Stufen korrigiert, Opencode v2 als v1-Grenze; `add` ohne `git`/`gh`/Shells/Wrapper und nie bei Git-/Destructive-Treffer; Bytecode-Schreiben in `sync.py` abgestellt; Matcher als Subcommand in `hook_guard_policy.py`.

## Problem / Ziel / Nicht-Ziele

**Problem:** Der Strict-Block sperrt jeden Main-Chat-Bash-Aufruf. Der ausgelieferte Command `/status` braucht genau dort `sync.py`-Aufrufe.

**Ziel:**

1. Deklarative, enge Ausnahmen mit sicheren Defaults; Projekte können ergänzen, einschränken, abschalten.
2. Match auf den ganzen Befehl; jeder Zweifel blockiert.
3. Eine providerneutrale Regelquelle (Config/Capability, kein Provider-Namensvergleich). Technisch wirksam in v1 nur auf der Stufe `hook`.
4. Audit je erlaubter Ausnahme.

**Nicht-Ziele:** Lockerung für `Write`/`Edit`; Freigabe von Git-/`gh`-Befehlen; Nutzer-Freigabe mutierender Befehle (ADR 0026 Option B); Ausnahmen im Opencode-Plugin oder in Opencode-Permissions (F7); Live-Probe im Strict-Main-Chat (F3); Behebung der Nebenbefunde; Freigabe über Sentinel, `agent_id` oder Modelltext.

## Interface Contracts

### IC-1 Config — `config/project-config.schema.json` → `properties.orchestrator.properties.strict-bash-exceptions`

```yaml
orchestrator:
  strict-bash-exceptions:
    enabled: true                  # boolean, Default true
    disable: [status-probe-merge]  # IDs von Default-Regeln, Default []
    add:                           # eigene Regeln, Default []
      - id: list-backups
        argv: ["python3", "scripts/sync.py", "--list-backups"]  # fester Befehlsanfang
        switches: []               # optional: Flags ohne Wert
        flags: {}                  # optional: Flag -> Liste erlaubter Werte
```

- Erlaubt ist nur der **vollständige Befehl**: `argv`, danach ausschließlich die aufgeführten `switches` und `flags`-Paare. Kein offenes Präfix.
- `additionalProperties: false` auf Block- und Regelebene; `id` Muster `^[a-z0-9][a-z0-9-]{0,39}$`, eindeutig, nicht gleich einer Default-ID; `argv` mindestens 2 Einträge.
- Jeder String in `argv`, `switches`, `flags` muss vollständig `[A-Za-z0-9_./-]+` erfüllen.
- Verboten als `argv[0]`, verglichen nach Basename (auch `/usr/bin/git`): `git`, `gh`, Shells (`sh bash zsh dash ksh fish cmd powershell pwsh`), die Schlüssel von `_WRAPPERS` in `hook_guard_policy.py` und `eval`.
- **`add` kann schreibende Befehle freigeben.** Der Guard prüft keine Read-only-Eigenschaft. Interpreter (`python3 -Ic …`, `node --eval …`, `perl -e …`), ein voller `sync.py`-Lauf oder `rm -rf src` sind konfigurierbar, und die späteren Gates fangen das meist nicht. Die Verantwortung liegt beim Projekt. Es gibt deshalb keine `-c`/`-e`-Prüfung, die Sicherheit vortäuschen würde.
- Einschränken = Default in `disable` setzen und engere Regel unter `add` anlegen. Abschalten = `enabled: false`.
- Fehlt der Block: `enabled: true`, nur Defaults.
- **Ungültiger Block** (Typ, unbekannter Schlüssel, unbekannte ID in `disable`, Regelverstoß): **alle** Ausnahmen aus, auch Defaults; Warnung auf stderr. `sync.py --validate` meldet ERROR.
- Kein `provider-overrides`. Keine Freigabe über `project.yaml.local`: `orchestrator` steht in `_EXPLICITLY_BLOCKED` (`scripts/lib/config.py:1176-1177`), und der Guard liest nur `.meta-config/project.yaml`.

### IC-2 Default-Regeln — `hooks/1-generic/lib/hook_guard_policy.py::_STRICT_DEFAULT_RULES`

Befehlsanfang jeweils `python3 <REL>scripts/sync.py <Modus>`; `<REL>` = eingebackener `AGENT_META_REL_PATH` (leer im Self-Hosting, sonst z. B. `.agent-meta/`).

| ID | Modus | switches | flags |
|---|---|---|---|
| `agent-status` | `--agent-status` | `--all` | `--session` (Session-ID), `--format` `table\|list\|compact\|json`, `--detail` `summary\|normal\|full` |
| `status-probe-merge` | `--status-probe-merge` | `--all` | wie oben, zusätzlich `--probe-state` `empty\|unavailable\|skipped` |

- Session-ID: `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` ohne `..` (nur in Defaults, nicht für `add` konfigurierbar).
- Nicht erlaubt: `--probe-response` (jeder Wert), `--config`, `--no-local-config`, `--harness`, `--flag=wert`-Schreibweise.
- Wiederholte Flags sind erlaubt, jedes Vorkommen wird geprüft (`/status` kann `--format` doppelt rendern).

**Aufnahmebedingung (Stop-Regel):** Die Read-only-Eigenschaft ist statisch nur teilweise belegt.

- Belegt: Handler (`scripts/sync.py:1557-1680`) ohne Schreibaufruf.
- Aus Rev. 1 übernommen, in Rev. 2 nicht nachgeprüft: `status_view*`, `status_probe*`, `recovery.py`, `plan_ledger.py` ohne Schreib-Primitive; Schema-Enum-Update als Dry-Run; der Common-Tail läuft nicht.
- Nicht erschöpfend belegt: transitive Importe.
- Daher: Beide Regeln kommen nur in die Defaults, wenn AC-12 im selben PR grün ist. Scheitert sie für einen Modus, bleibt er draußen.

**Bytecode:** `scripts/sync.py:49-54` setzt `sys.dont_write_bytecode = True` heute nur für `--doctor`, `--health`, `--optimize-config`, `--apply-config-patch`. `--agent-status` und `--status-probe-merge` werden in dieselbe Bedingung aufgenommen.

### IC-3 Matcher — Subcommand `strict-exception` in `hook_guard_policy.py`

```
python hook_guard_policy.py strict-exception <config> <meta_rel> <project_root> <cwd> <tool_cwd>
# Befehl auf stdin; stdout genau "ok <id>" oder "none", Exit 0
```

Eintrag in `readers` von `main()` (`hook_guard_policy.py:605-615`), stdin wie bei `sentinel`/`merge-intent`.

Match-Bedingungen (alle):

1. `re.fullmatch(r"[A-Za-z0-9_./-]+( +[A-Za-z0-9_./-]+)* *", command)`. Erlaubt sind Läufe von U+0020 zwischen Tokens und am Ende (leeres `$ARGUMENTS` erzeugt genau das). Blockiert bleiben führende Leerzeichen, Tab, CR, LF, Nicht-ASCII und `; & | < > $`, Backtick, Klammern, Quotes, Backslash, `* ? [ ~ { # = !`.
2. Tokens = `[t for t in command.split(" ") if t]`; sie beginnen exakt mit `argv` der Regel, danach nur `switches` oder Paare `flag wert` aus der Regel. Kein Env-Präfix, kein Wrapper, weil Token 0 exakt stimmen muss.
3. `<cwd>` ist der **rohe** Payload-Wert, nicht leer, und `realpath(cwd) == realpath(project_root)`. Der Guard-Fallback auf `$PWD` (`guard:400-403`) zählt nicht.
4. `<tool_cwd>` ist leer oder `realpath`-gleich `project_root` (relativ = keine Ausnahme). Grund: Der Antigravity-Adapter füllt `cwd` mit `workspacePaths[0]`, bevor er das `Cwd` des Befehls ansieht (`antigravity-json-adapter.sh:168-172`).
5. Bei Default-Regeln: `<project_root>/<REL>scripts/sync.py` ist eine reguläre Datei.

`$ARGUMENTS` wird nicht gesondert behandelt: Es ist Teil des Befehlsstrings.

Fehlerpfade (jeweils `none`): PyYAML fehlt (kein Zeilen-Fallback, auch keine Defaults), Config unlesbar, Block ungültig, `meta_rel` ist noch der Platzhalter, jede Exception.

### IC-4 Guard — `hooks/1-generic/orchestrator-guard-impl.sh`, Strict-Block (`:932-951`)

- Reihenfolge im Block: (a) Sentinel-Zeile `:942-944` unverändert; (b) Matcher nur, wenn `_P_TOOL_NAME = "Bash"` **und** `_GIT_SCAN = "none"`; (c) Ergebnis `ok <id>` → `_STRICT_EXCEPTION_ID=<id>`, **kein** `exit`, Fall-through; (d) sonst Blockmeldung, `exit 2`.
- Ein Git-Mutations- oder Destructive-Treffer erhält damit nie eine Ausnahme; der `ask`-Pfad (`:738`, `:1000`) bleibt unberührt.
- `PowerShell` (in `:322` auf `Bash` abgebildet) erhält keine Ausnahme: andere Shell-Semantik.
- `<tool_cwd>`: `hook_json_get_many` (`:257-259`) liest zusätzlich `tool_input.cwd` und `tool_input.dir_path`; der erste nicht leere Wert wird übergeben, widersprechen sich beide, gibt es keine Ausnahme. `dir_path` als Gemini-CLI-Feld ist nicht belegt.
- Veraltetes Modul (Exit 1), Interpreter-Fehler, unerwartete Ausgabe → Blockpfad.
- Die Ausnahme ist kein `permissionDecision: "allow"`; Permission-Regeln des Harness greifen weiter. Andere Guard-Hooks (Repo-Containment, DoD-Push) sind unberührt.
- Die Blockmeldung nennt zusätzlich: freigegebene Formen ohne Ergänzungen wie `2>&1` ausführen, sonst delegieren.
- `meta_rel` wird wie `{{AGENT_META_PROVIDER}}` beim Sync ersetzt (`scripts/lib/hooks.py:1407-1420`), Platzhalter `{{AGENT_META_HOOK_META_REL}}`, Wert identisch zu `AGENT_META_REL_PATH`.

### IC-5 Audit — `hook_audit_log_append` (`hooks/1-generic/lib/hook_common.sh`)

Direkt vor dem finalen `exit 0`, nur wenn `_STRICT_EXCEPTION_ID` gesetzt ist:

```
<UTC> decision=allowed class=strict-exception id=<id> cmd=<erste 200 Zeichen>
```

Neuer `decision`-Wert `allowed`. Log-Pfad wie bisher (`.claude/hooks/.guard-audit.log`, auch bei anderen Harnesses). Schreiben ist best-effort. Blockierte Aufrufe werden weiterhin nicht protokolliert.

### IC-6 Command — `commands/1-generic/status.md`, `--probe-state skipped`

**Gate:** neue Variable `STATUS_GUARD_STRICT`, **nicht** `ORCH_MODE_STRICT`. Der Command-Sync erhält die globalen Variablen ohne Provider-Override (`sync_pipeline.py:2271-2274`; die Kopie je Provider entsteht in `:1972-1993`, `commands.py:552-556` ergänzt nur Probe-Variablen), und `ORCH_MODE_STRICT` ist ohne `mode`/`strict` wahr (`variables.py:474-481`), der Guard dagegen nicht strict (`hook_guard_policy.py:243-246`, bis 2.1.0 gewollt, `consistency/orchestrator_strict.py:46-62`).

- Auflösung in `sync_commands_for_provider` (`scripts/lib/commands.py`) aus `config` und `provider`, neben `resolve_command_probe_vars`; damit ist auch der zweite Aufrufer `cli_commands.py:477` abgedeckt. `provider_variables` durchzureichen genügt nicht (impliziter Default bliebe strict).
- Semantik wie `hook_guard_policy.py::_strict`: `mode` = `provider-overrides.<provider>.mode`, sonst `orchestrator.mode`; wenn gesetzt, `str(mode).strip().lower() == "strict"`; sonst `bool(orchestrator.get("strict", False)) and bool(orchestrator.get("enabled", True))`. Fehlende Angaben = nicht strict. Die Guard-Semantik bleibt unverändert.
- Statische Registrierung wie `STATUS_PROBE_ENABLED`: `variables.py` (`_FALSE_DEFAULT_CONDITIONALS` `:225`, `conditional_vars` `:1279`), `consistency/placeholders.py:91`, `standalone.py:355` (`"false"`). Ohne sie bleiben in Render-Pfaden ohne den Wert beide Zweige stehen.
- Die Gleichheit gilt für mit PyYAML lesbare Configs; der Zeilen-Fallback des Guards gibt ohnehin keine Ausnahme (IC-3).

Bei `STATUS_GUARD_STRICT` rendert die Datei **keinen** Live-Probe-Ablauf (keine Query, kein `--probe-response`):

  1. `python3 <REL>scripts/sync.py --agent-status $ARGUMENTS`
  2. `python3 <REL>scripts/sync.py --status-probe-merge $ARGUMENTS --probe-state <S>` mit `<S>` = `skipped`, wenn der Provider Probe-Tools deklariert (`STATUS_PROBE_ENABLED`), sonst `unavailable` (wie heute).
- Ohne Strict ist der Body bis auf die Verbatim-Regel unverändert.
- Ergänzen (beide Varianten): Aufrufe verbatim ausführen (keine Pipes, Redirects, `cd`-Präfixe).
- Optionale `git`/`gh`-Anreicherung: blockiert → als Gap melden.
- `scripts/sync.py` (argparse-Choices, `:799-801`): neuer Wert `skipped`. `scripts/lib/status_probe_merge.py` (`:492-504`): Quelle `unavailable`, `SourceGap(kind="unavailable")` mit Text `live probe skipped: strict mode (no stdin merge in the main chat); artefact-only view`. Der `unavailable`-Text („no probe tool declared“) wäre hier falsch.
- Das ergänzt den Vertrag `--probe-state {unavailable,empty}` aus `SPEC-status-command`.

**Bestehende Tests:** `tests/test_status_command.py` zerlegt den Template-Body am ersten `{{#if STATUS_PROBE_ENABLED}}`/`{{else}}` (`:154-155`, `:191`, `:200`, `:211`); mit dem äußeren Strict-Zweig trifft das den falschen Block, anzupassen. Die Render-Aufrufe (`:293-296` mit Fixture ab `:305`, `:390`) übergeben `config={}` und bleiben nicht-strict; für die Strict-Fälle braucht `_render_provider` eine Config.

**Verlorene Funktion:** In Strict gibt es keine Live-Antworten laufender Worker mehr (kein aktueller Schritt, Fortschritt, Blocker-Grund aus der Probe), nur den Artefaktstand. Betroffen sind die Provider mit deklariertem Probe-Tool (Stand Config: Claude, Gemini, beide Stufe `hook`), und nur bei `STATUS_GUARD_STRICT`; Projekte mit bloß implizitem Default behalten die Probe.

### IC-7 Prompt-Text und Doku

- `rules/1-generic/use-orchestrator.md:88` **und** `:91` (beide Varianten von `AUTO_COMMIT_ENABLED`): „Strict: Main Chat ohne Bash“ um „außer den exakten Formen aus `orchestrator.strict-bash-exceptions`, wo der Guard-Hook erzwingt“ ergänzen.
- `:11` („ALLES -> `orchestrator`. Keine Ausnahmen.“) widerspricht dem sonst: auf die Ausnahme unter „Git Delegation“ verweisen. `:23`, `:37`, `:50` haben denselben „ALLES ->“-Satz ohne „Keine Ausnahmen“; sie betreffen Partial/Advisory/Neutral, wo nichts aufgehoben wird, und bleiben.
- Howto-Abschnitt zu IC-1; neue ADR (siehe Design); Schema-Beschreibung nennt „Convention boundary“.

### IC-8 Admin UI

Keine Änderung in v1. Die Seite „Project — Orchestrator“ hat Checkboxen und einen Listen-Editor für Strings (`docs/ui/admin-ui.html:8327-8389`); `enabled` und `disable` wären damit leicht abzubilden, `add` (Objekte mit `argv`/`switches`/`flags`) nicht. Gründe für „keine“: nicht angefragt, YAML genügt, eine Lockerung eines Guards soll bewusst in der Datei stehen. Die Seite klont den `orchestrator`-Block (`:8314`); dass der Speicherpfad den neuen Schlüssel erhält, ist per Test zu belegen.

## Verhalten je Provider-Stufe

Stufen nach `provider_runtime_gate_tier` (`scripts/lib/providers.py:1744-1773`):

| Stufe | Provider (Stand Config) | Ausnahme in v1 | `/status` in Strict |
|---|---|---|---|
| `hook` | Claude, Gemini (beide Surfaces) | wirksam | Artefakt-Sicht + Merge (`skipped`/`unavailable`) |
| `plugin` | Opencode v2 (`ai-providers.yaml:589,654-657`) | **nicht wirksam** | funktioniert im Main Chat nicht; unverändert |
| `permission` | Opencode v1 | nicht berührt | nicht untersucht |
| `advisory` | Codex, Continue, Copilot, Mammouth, ZCode, KimiCode, Hermes | nichts wird erzwungen oder aufgehoben | nur Prompt; Codex, KimiCode, Hermes haben keine Commands |

**Opencode v2 (v1-Grenze):** Das Plugin verweigert `shell` für jeden Agenten außerhalb der Allowlist, also Main Chat und Entry-Rolle, unabhängig von `orchestrator.mode` (`runtime_gate.py:134-146`, Template `:246-262`). Plugin-Support ist aus der Evidenz nicht sicher spezifizierbar:

- Die volle Befehlszeile in `resources` ist nur für einen einfachen Befehl belegt (Spike Lauf 14, v2.1.3: `resources:["echo MAIN-PROBE"]`). Ob zusammengesetzte Befehle als ein String oder zerlegt ankommen, ist nicht belegt; das Template wertet `resources` nur für `subagent` aus.
- Das Permission-Event liefert im ausgewerteten Feldsatz kein `cwd` (Template `:145-171`); IC-3 Bedingung 3 wäre nicht prüfbar.
- Ein statisches `deny` ruft den Hook nicht auf; die Merge-Reihenfolge von Projekt- und Agent-Permissions ist laut `docs/providers/opencode.md:279` UNVERIFIED.

Folgearbeit F7: Spike, danach JS-Matcher aus derselben Regelquelle mit gemeinsamen Testvektoren.

**Grenze bei Delegation (gilt für alle Stellen dieser Spec):** Ohne Capability `hook-agent-id` (heute hat sie nur Claude) trifft der Strict-Block auch Subagenten (`guard:932`); sie passieren nur mit `orchestrator`/`git`-Sentinel. „Delegation“ ist dort kein verlässlicher Ausweg. Die Ausnahme selbst gilt dort für Main Chat und Subagenten.

## Datenfluss

1. PreToolUse-Payload → Guard liest `tool_name`, `command`, `cwd`, `agent_id`, Tool-cwd.
2. Scan, BOM-, Destructive-, Merge-Gate.
3. Strict und Main-Thread: Sentinel-Prüfung, sonst bei `_GIT_SCAN = none` der Matcher (Config + Defaults + Befehl).
4. Kein Match → `exit 2`. Match → Mutations-/Grant-/Ask-Gate → Audit-Zeile → `exit 0`.
5. Persistiert wird nur die Audit-Zeile.

## Inventar ausgelieferter Commands und Skills/Rules

„Delegation“ = in Strict führt ein Subagent den Bash-Teil aus (Grenze siehe oben); keine Template-Änderung.

| Command / Rule | Ergebnis | Grund |
|---|---|---|
| `status` | Defaults + Command-Änderung | siehe unten |
| `diagnose` | Delegation | `--dry-run`: Schreibfreiheit nicht bestätigt |
| `analysis` | Delegation | `python -c`, beliebiger Code |
| `pipelines` | Delegation | Python-Heredoc; Umbau auf CLI-Flag wäre Folgearbeit |
| `handoff` | Delegation | `git`/`gh`-Lesezugriffe |
| `doc-index` | Delegation | Skriptpfad variabel; `--fix --write` schreibt |
| `consistency-check` | Delegation | Schreibfreiheit nicht geprüft |
| `admin` | Delegation | startet einen Server |
| `add-mcp-server`, `add-project-role`, `add-provider`, `set-preset`, `set-release-checklist`, `update-extensions`, `update-meta`, `commit`, `merge` | Delegation | schreibend |
| `checkpoint` | Delegation | `clear` löscht; keine feste Befehlszeile |
| `open-docs`, `what-is` | nichts nötig | mit `Read`/`Glob` erfüllbar |
| `test-orchestration` | nichts nötig | deklariert `Bash`, enthält keine Befehlszeile |
| `upgrade-meta` und übrige `Agent`-Commands | nichts nötig | laufen über Agenten |
| Rule `artifact-locations` (`--status-artifacts --json`) | Delegation; Kandidat für später | Schreibfreiheit nicht geprüft |
| Rules `session-recovery`, `plan-ledger` (`--rehydrate`) | Delegation; Kandidat für später | nicht geprüft |
| Rule `agent-meta-sync-interface` (`--check`, `--dry-run --check`) | Delegation | nicht bestätigt |
| Rule `worker-liveness` (`git status`/`log`) | nichts nötig / Delegation | Worker-Kontext |
| Rule `agent-meta-admin-ui` | Delegation | Serverbetrieb |

### `/status` in Strict auf Stufe `hook`

| Zweig | Ergebnis |
|---|---|
| Ohne Probe-Tool | funktioniert (`unavailable`) |
| Mit Probe-Tool, mit oder ohne laufende Ziele | funktioniert als Artefakt-Sicht (`skipped`); keine Live-Probe |
| Leeres `$ARGUMENTS` oder dokumentierte Flags | funktioniert |
| `agent_status.enabled: false` | leere Ausgabe wie heute |
| `git`/`gh`-Anreicherung | entfällt, als Gap gemeldet |

Voraussetzung: cwd ist die Projekt-Wurzel. Ohne Strict ist der Guard nicht betroffen, alle Zweige bleiben wie heute.

## Testmatrix

| Gruppe | Eingaben | Erwartung |
|---|---|---|
| Positiv | jede gerenderte `/status`-Form mit leerem und dokumentiertem `$ARGUMENTS`; doppelte und nachgestellte Leerzeichen; doppeltes `--format`; `--session abc --all` | Exit 0 + Audit |
| Whitespace/Zeichen | führendes Leerzeichen, Tab, CR, LF (auch nachgestellt), NBSP, anderes Unicode, leerer Befehl | Exit 2 |
| NUL | NUL im `command` | Exit 2 (Payload-Fehler, `guard:247-264`) |
| Verkettung | `; rm x`, `&& id`, `\|\| id`, `\| head`, `&` | Exit 2 |
| Redirect/Expansion | `> f`, `2>&1`, `< f`, `<<EOF`, `$(id)`, Backticks, `<(id)`, `$HOME`, `${X}`, `*`, `~`, `{a,b}` | Exit 2 |
| Präfix/Wrapper | `X=1 python3 …`, `env …`, `timeout 5 …`, `bash -c '…'`, `cd . && …`, `/usr/bin/python3 …`, `python …` | Exit 2 |
| Flags | `--config x`, `--probe-response -`, `--probe-response f`, `--dry-run`, `--format=json`, `--format yaml`, `--session ../x`, `--session` ohne Wert, Zusatzargument | Exit 2 |
| Pfad | cwd fehlt/leer; cwd im Unterverzeichnis; fremdes `tool_input.cwd`; `./scripts/sync.py`; absoluter Pfad; fremdes `scripts/sync.py` im Submodul-Layout | Exit 2 |
| Identität | Sentinel `developer` + erlaubter Befehl im Main Chat; „# approved“ | Exit 2 |
| `hook-agent-id=false` | Guard-Kopie mit diesem Wert: erlaubte Form ohne `agent_id` / sonstiger Befehl ohne Sentinel | Exit 0 / Exit 2 |
| Config | `enabled: false`; `disable`; gültiges/ungültiges `add`; unbekannter Schlüssel; kein PyYAML; kaputtes YAML; Platzhalter nicht ersetzt | wie IC-1/IC-3 |
| `add`-Verbote | `argv[0]` = `git`, `/usr/bin/git`, `gh`, `bash`, `env`, `xargs`, `eval` | Block ungültig, Exit 2 |
| `add` schreibend (dokumentiert) | `add` auf `python3 -Ic x` | Exit 0 (belegt die genannte Grenze) |
| Übrige Gates | destruktiver Befehl mit passender `add`-Regel, auch mit aktivem `ask` | Exit 2, kein `ask`-JSON aus dem Ausnahmepfad |
| Unverändert | `Write`/`Edit` im Main Chat; Nicht-Strict; Subagent mit `agent_id` | wie bisher, kein Ausnahme-Audit |
| Tool | `PowerShell` mit erlaubtem String | Exit 2 |

## Acceptance Criteria

1. **AC-1** (IC-2/4) Given Strict, Main-Thread, cwd = Wurzel, When ein Befehl exakt einer Default-Form entspricht, Then Exit 0.
2. **AC-2** (IC-3) Given dieselbe Lage, When ein Fall der Gruppen Whitespace/Zeichen, NUL, Verkettung, Redirect/Expansion, Präfix/Wrapper, Flags, Pfad läuft, Then Exit 2.
3. **AC-3** (IC-4) Given eine passende `add`-Regel und `_GIT_SCAN != none`, Then wird der Matcher nicht angewendet und der Aufruf endet mit Exit 2.
4. **AC-4** (IC-3/4) Given ein Sentinel oder Freigabetext im Befehl, Then entsteht daraus nie ein Match.
5. **AC-5** (IC-1) Given ungültiger Block (inkl. verbotenem `argv[0]`), fehlendes PyYAML oder unlesbare Config, Then keine Ausnahme (Exit 2) und eine Warnung.
6. **AC-6** (IC-1) Given `enabled: false` bzw. `disable: [agent-status]`, Then ist alles bzw. diese Regel gesperrt; die andere bleibt bei `disable` erlaubt.
7. **AC-7** (IC-5) Given eine wirksame Ausnahme, Then genau eine Zeile `decision=allowed class=strict-exception id=<id>`; bei Exit 2 keine solche Zeile.
8. **AC-8** (IC-4) Given `Write`/`Edit`, Nicht-Strict oder Subagent, Then identisches Verhalten wie vorher; bestehende Guard-Tests bleiben grün.
9. **AC-9** (IC-2/4/6) Given Sync im Self-Hosting und im Submodul-Layout, Then steht im deployten Hook derselbe `<REL>` wie in der gerenderten `status.md`, und jede gerenderte Strict-Befehlsform matcht mit leerem und mit dokumentiertem `$ARGUMENTS`.
10. **AC-10** (IC-6) Given `status.md` in Strict (auch per Provider-Override), Then enthält sie weder `--probe-response` noch eine Probe-Query und nutzt `skipped` bzw. `unavailable`; ohne Strict ist der Body bis auf die Verbatim-Regel unverändert. `--probe-state skipped` liefert Exit 0 und den Gap-Text aus IC-6. Ein Übereinstimmungstest vergleicht je Fall die gerenderte Variante mit der Ausgabe von `hook_guard_policy.py strict <config> <provider>`: Override in beide Richtungen (global strict/Provider advisory und umgekehrt), `mode` und `strict` fehlen, Legacy `strict: true` (auch mit `enabled: false`).
11. **AC-11** (IC-3/4) Given der neue Code, Then enthält er keinen Provider-Namensvergleich.
12. **AC-12** (IC-2) Given ein Fixture-Projekt je Layout (Self-Hosting, Submodul) ohne `__pycache__`, mit Checkpoint-, Progress- und Plan-Daten (inkl. einer korrupten Datei), When jede Default-Form **ohne** `PYTHONDONTWRITEBYTECODE` läuft, Then ist der Dateibaum (Pfade, Inhalte, mtimes) inklusive Framework-Verzeichnis unverändert und ein `sys.addaudithook` sieht kein schreibendes `open`, kein `rename/remove/mkdir` und keine Subprozesse außer lesenden `git`-Aufrufen.

## Rollout / Sync

- Reihenfolge: ADR freigeben → ADR 0026 auf `main` → Implementierung.
- Guard-Version minor erhöhen.
- Wirkung erst nach `sync.py` im Zielprojekt; ohne Sync bleibt das heutige Verhalten.
- **Default an:** Bestehende Strict-Projekte bekommen die zwei Ausnahmen mit dem Update; bei explizit gesetztem Strict entfällt die Live-Probe im Text von `/status`. CHANGELOG-Eintrag mit beidem und der Abschalt-Zeile.
- Nachziehen: Template-Version `status.md`, gerenderte Artefakte/Goldens, AC-01-Hashes, Context-Pins, Schema.
- Berührt: `orchestrator-guard-impl.sh`, `lib/hook_guard_policy.py`, `scripts/lib/hooks.py`, `scripts/sync.py`, `scripts/lib/status_probe_merge.py`, `scripts/lib/commands.py`, `scripts/lib/variables.py`, `scripts/lib/consistency/placeholders.py`, `scripts/lib/standalone.py`, `docs/api/cli-reference.md` (`:421`, `--probe-state`-Werte), Schema, `--validate`-Check, `status.md`, `use-orchestrator.md`, Tests, ADR, Howto, CHANGELOG.

## Offene Fragen + Risiken

### Entscheidungen (F1–F7, 2026-12-31)

Keine offenen Fragen. F1, F2, F3, F5 und F7 hat der Nutzer im Dialog der Main-Session entschieden; F4 und F6 wurden nicht gesondert gefragt.

1. **F1 — Defaults an oder opt-in?** Entscheidung (Nutzer: „Ja“): von Anfang an an. Grund: Sonst bleibt `/status` in Strict defekt. Verworfen: opt-in.
2. **F2 — ADR 0027 und Security-Review?** Entscheidung (Nutzer: „Ja“): neue ADR (voraussichtlich 0027) plus Security-Review, weil ein Guard gelockert wird.
3. **F3 — Live-Probe in Strict?** Entscheidung (Nutzer: „Ja“ zu Option b): `/status` zeigt in Strict nur den Artefaktstand.
   - (b), gewählt (IC-6): keine Probe, Artefakt-Sicht mit ehrlichem Gap. Klein; verliert die Live-Antworten laufender Worker.
   - (a), verworfen — Merge delegieren: Rolle `developer` führt den Merge mit JSONL als Daten (gequoteter Heredoc-Delimiter) aus; `use-orchestrator.md:99` braucht eine Dispatch-Ausnahme (heute nur `orchestrator`/`git`, `:101` verbietet einen zweiten Orchestrator); Fallback ist (b). Behält die Probe, kostet einen Spawn, weitet den Direkt-Dispatch und trägt ohne `hook-agent-id` (Gemini) nicht, weil der Subagent ebenfalls blockiert wird.
   - (a) oder ein argumentfreies Eingabeverfahren bleiben später bei Bedarf möglich.
4. **F4 — Admin-UI für `enabled`/`disable`?** Nicht gesondert gefragt, Spec-Vorschlag gilt: nein in v1 (IC-8).
5. **F5 — Eigene Regeln (`add`) schon in v1, obwohl sie Schreiben freigeben können?** Entscheidung (Nutzer: „Ja“): ja, vom Auftrag verlangt, mit der Warnung aus IC-1. Verworfen: v1 nur `enabled`/`disable`.
6. **F6 — `--status-artifacts --json`, `--rehydrate` als weitere Defaults?** Nicht gesondert gefragt, Spec-Vorschlag gilt: nicht in v1; später, je mit eigener Schreibprobe.
7. **F7 — Reicht für v1 die Stufe `hook`, obwohl der Auftrag „provider-agnostisch“ verlangt?** Entscheidung (Nutzer: „Ja, mit Folge-Issue“): v1 nur Claude und Gemini. Regelquelle und Schema sind neutral, die Wirkung nicht: Opencode v2 bleibt blockiert. Folge-Issue: Spike zu `resources`/cwd/Permission-Reihenfolge.

### Grenzen (Convention boundary)

- Wer `project.yaml`, `sync.py`, `scripts/lib/`, die deployten Hooks oder ein Modul neben `sync.py` (z. B. `yaml.py`) ändern kann, erweitert, was läuft. Subagenten können das.
- `python3` wird über `PATH` aufgelöst; Aliase, Funktionen, `PYTHONPATH` u. ä. sind für den Guard unsichtbar. Vorhandene `.pyc`-Dateien werden weiterhin geladen.
- cwd stammt aus Payload bzw. Adapter; TOCTOU zwischen Prüfung und Ausführung bleibt.
- Git-Repo-Config kann auch bei `git describe` wirken.
- Ausgaben enthalten Task-Texte aus Artefakten (Datum, keine Instruktion).
- Modelle, die `2>&1` o. ä. anhängen, werden blockiert.

### Nicht verifiziert

- Nichts wurde ausgeführt, auch kein Test.
- Gemini/Antigravity: tatsächliche Payload-Felder (`cwd`, `dir_path`), Ersetzung von `{{args}}` im Command.
- Ob die Conditional-Engine verschachtelte `{{#if}}/{{else}}` in `status.md` korrekt auflöst (AC-10 prüft es).

### Nebenbefunde (außerhalb des Scopes, je Issue empfohlen)

Durch Lesen bestätigt, nicht durch Ausführung:

- **O1:** Ohne `hook-agent-id` beendet ein `orchestrator`-Sentinel in Strict bei `guard:942-943` mit Exit 0, bevor das Mutations-Gate (`:962`) läuft. Entscheidung (Nutzer: „Ja, Issue anlegen“): als eigenes Issue melden.
- **O2:** `orchestrator.native-extensions` verspricht laut Schema eine Strict-Ausnahme; der Strict-Block liest den Schlüssel nicht.
- **O3:** Fehlender `mode`/`strict`: Sync-Seite ist strict (`scripts/lib/variables.py:112-114`), der Hook-Leser ergibt nicht-strict (`hook_guard_policy.py:244-246`). IC-6 folgt deshalb dem Guard; wer O3 behebt (Default-Flip 2.1.0), ändert `STATUS_GUARD_STRICT` mit (Übereinstimmungstest AC-10).

## Trace-Anker: spec-id: SPEC-strict-bash-exceptions-2026-12-31
