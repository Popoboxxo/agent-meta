# Enge Ausnahmen vom Strict-Bash-Block — Design

> Status: Entwurf
> Revision: 3 (2026-12-31)
> Issue: #1832
> spec-id: `SPEC-strict-bash-exceptions-2026-12-31`
> Spec: `docs/specs/2026-12-31-strict-bash-exceptions-spec.md`
> Klassifikation: Architectural (Config-Schema + Guard-Contract)
> Basis: `main` @ `e37c8a12`; Zeilennummern beziehen sich darauf.

**Änderung Rev. 3:** D6 nennt das Gate `STATUS_GUARD_STRICT` (Guard-Semantik, Spec IC-6).

**Änderung Rev. 2:** D2 (kein neues Modul), D4 (auch `add` ohne `git`/`gh`) angepasst; D6-D8 neu (Strict-`/status` ohne Probe, kein Bytecode, nur Stufe `hook`).

## Ausgangslage

- Der Strict-Block (`hooks/1-generic/orchestrator-guard-impl.sh:932-951`) beendet jeden Main-Chat-Bash-Aufruf ohne `orchestrator`/`git`-Sentinel mit Exit 2.
- Der ausgelieferte Command `/status` ruft `sync.py --agent-status` im Main Chat auf und läuft damit in diesen Block (aus dem Code abgeleitet, nicht ausgeführt).
- Nutzerauftrag: Ausnahmen ermöglichen, provider-agnostisch.

## Kernidee

1. Eine deklarative Liste vollständiger Befehlsformen: Framework-Defaults im Guard-Modul, Projekt-Anpassung in `orchestrator.strict-bash-exceptions`.
2. Match nur, wenn der gesamte Befehlsstring aus einem sehr kleinen Zeichensatz besteht und Token für Token zur Regel passt. Kein Shell-Parsing.
3. Ein Match hebt ausschließlich den Strict-Block auf, nie bei Git-Mutation oder Destructive-Treffer.
4. Jeder Fehlerfall (Config, PyYAML, Platzhalter, cwd, Modul) ergibt „keine Ausnahme“.

## Entscheidungen (ADR-Kurzform)

| # | Entscheidung | Kontext | Konsequenz |
|---|---|---|---|
| D1 | Zeichensatz-Allowlist statt `tokens_of`/`split_shell_statements_with_ops` | Die vorhandenen Parser sind Erkennungs-Heuristiken | Quotes, Redirects, Pipes sind strukturell unmöglich; Argumente mit Leerzeichen sind nicht freigebbar. U+0020-Läufe sind erlaubt, weil leeres `$ARGUMENTS` sie erzeugt |
| D2 | Defaults und Matcher als Subcommand in `lib/hook_guard_policy.py` | Dort sitzt bereits der registrierte Config-Leser des Guards | Kein neues Modul, keine Datendatei; Änderung der Defaults ist Code-Änderung mit Review |
| D3 | Skriptpfad wird beim Sync eingebacken (`AGENT_META_REL_PATH`) | Gleicher Wert, den `commands/1-generic/status.md` rendert | Unsynced Quelle hat keine Ausnahmen; ein projekteigenes `scripts/sync.py` wird im Submodul-Layout nicht freigegeben |
| D4 | Keine `git`/`gh`-Ausnahmen, weder Default noch `add` | `git status` kann den Index schreiben; Repo-Config kann Programme starten; `gh` geht ins Netz und kann mergen | Handoff/Anreicherung bleiben außen vor |
| D5 | Fall-through statt `exit 0` bei Match; Matcher nur bei `_GIT_SCAN = none` | Spätere Gates und der `ask`-Pfad dürfen nicht berührt werden | Kein Zusammenspiel zwischen Ausnahme und Destructive-/Mutations-Gate |
| D6 | `/status` rendert in Strict ohne Live-Probe, neuer Wert `--probe-state skipped`; „Strict“ = `STATUS_GUARD_STRICT` je Provider mit Guard-Semantik, nicht `ORCH_MODE_STRICT` | Der Merge braucht stdin; Direkt-Dispatch an Worker ist verboten; ohne `hook-agent-id` blockiert Strict auch Subagenten | Kleiner als Delegation; Live-Antworten laufender Worker entfallen (Spec F3) |
| D7 | Kein Bytecode in den beiden Status-Modi (`sync.py`) | Sonst schreibt ein „read-only“ Aufruf `__pycache__`; eine Env-Variable im Test verdeckt das | AC-12 prüft ohne `PYTHONDONTWRITEBYTECODE` |
| D8 | v1 wirkt nur auf Stufe `hook`; eine neutrale Regelquelle | Opencode v2: volle Befehlszeile nur für einen einfachen Befehl belegt, kein cwd, Permission-Reihenfolge unverifiziert | Keine volle Provider-Abdeckung; Folgearbeit mit gemeinsamen Testvektoren (Spec F7) |

## Verworfene Alternativen

- Sentinel oder `agent_id` als Freigabe: modellbeeinflussbar, in ADR 0026 abgelehnt.
- Präfix-, Glob- oder Regex-Muster in der Config: `sync.py *` würde schreibende Modi freigeben.
- Alle `sync.py`-Read-only-Modi pauschal (z. B. über `_STDOUT_CLEAN_MODES`): die Liste enthält schreibfähige Modi.
- Strict auf `advisory` stellen: entfernt das Gate vollständig.
- `/status` komplett an einen Subagenten delegieren: Spawn je Abfrage, trägt ohne `hook-agent-id` nicht.
- `-c`/`-e`-Verbot in `add`: per `-Ic`, `--eval`, andere Interpreter umgehbar; vermittelt falsche Sicherheit.
- Frontmatter-Deklaration pro Command: Guard müsste Command-Dateien lesen, die Agenten ändern können.
- Ask-/Permission-Kanal (ADR 0026 Option B): anderes Problem, bleibt zurückgestellt.
- Provider-Override für die Ausnahmeliste: kein Bedarf belegt.

## Verhältnis zu ADR 0026

`docs/adr/0026-user-approved-release-command-main-chat.md` existiert zum Stand dieses Designs nicht auf `main`, sondern nur in einem Arbeitsstand unter `.tmp/wt-routing-1a` (dort `Status: Accepted`).

- Kein Widerspruch zum Kern von Option C: Freigabequelle ist hier die Framework-/Projekt-Config, nicht Sentinel, `agent_id` oder eine Zustimmung im Befehlstext. `git push` bleibt blockiert.
- Widerspruch zum Wortlaut: ADR 0026 verlangt „keine Lockerung der `strict`- oder Git-Mutations-Gates“ und hält fest, dass es ohne Security-Review „keinen automatischen Main-Chat-Ausführungspfad“ gibt. Dieser Vorschlag lockert `strict` dauerhaft und ohne Rückfrage: mit den Defaults für eine read-only Klasse, mit `add` für alles, was das Projekt einträgt.
- Die Bedingungen von Option B (nativer Ask-Kanal, einmalig) sind nicht erfüllt und nicht einschlägig.

**Urteil:** neue ADR nötig (voraussichtlich 0027). Sie grenzt 0026 ein (Mutationspfad über `git`/`gh` unverändert) und hebt die beiden zitierten Sätze für konfigurierte Befehle ausdrücklich auf; sie benennt, dass `add` schreibende Befehle zulassen kann. Kein vollständiges Supersede. Die Implementierung setzt auf den Stand mit ADR 0026 auf (gleiche Blockmeldungs-Stelle im Guard).

## Einstufung

**Convention boundary**: fail-closed gegen akzidentellen Missbrauch, keine Security boundary. Grenzen siehe Spec, Abschnitt „Offene Fragen + Risiken“.
