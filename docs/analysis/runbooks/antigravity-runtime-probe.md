# Antigravity-Runtime-Runbook — Restgates für einen Hermes-Host (#1432, #860)

> Status: WIP — Runbook vollständig; die Gates R-1…R-7 sind auf **keinem** Host ausgeführt.
> Datum: 2026-12-21 (Fassung 2) · Issues: #1432 (Oberflächen-Gates / Default-Flip), #860 (Runtime-Probe)
> Belegstand: Die 2026-12-14 und 2026-12-20 gemessenen Gates (G-1, G-2, G-2b, G-3, G-7, H2, H3, `invoke_subagent` Parent→Child, Permissions deny-by-default) sind **abgeschlossen** — Belege siehe §2. Dieses Runbook beschreibt ausschließlich die **noch offenen** Gates auf einem Hermes-Host.
> Geltungsbereich: ein Host mit lauffähigem `agy` (Referenzhost: `hermes`, Ubuntu 26.04.1, x86-64, `pclmulqdq`) und einem eingeloggten Account. Keine Aussage über agent-meta-Code: dieses Dokument implementiert keinen Antigravity-Support und misst nichts.
> **Kein Default-Flip.** Weder dieses Runbook noch ein Messlauf ändern `config/ai-providers.yaml`, das Registry-Default-Profil oder eine Projekt-Config. Der Flip ist ein separater PR nach der Gate-Tabelle in [ADR 0007, Nachtrag 2026-12-19](../../adr/0007-gemini-antigravity-surface-profiles.md); Option B (Profile per Config-Key, Default unverändert) bleibt bis dahin in Kraft.

## 1. Vorbedingungen (für jeden Lauf)

1. **Binary pinnen — Pflicht.** `agy` hat sich am 2026-12-20 **während** der Messung selbst aktualisiert (1.5.32 → 1.6.1); ohne Sperre sind Versionsangaben nicht reproduzierbar:

   ```bash
   export AGY_CLI_DISABLE_AUTO_UPDATE=1
   agy --version && sha256sum "$(command -v agy)" && agy usage
   ```

   `--version` nach **jeder** Messung erneut prüfen. Ob die Env-Variable das Update über einen vollen Zyklus zuverlässig verhindert, ist ungemessen (§7) — deshalb die `sha256sum`-Kontrolle vor und nach dem Lauf.

2. **Lauffähigkeit.** `agy --help` muss mit Exit `0` enden. Auf dem Referenzhost ist der frühere `SIGILL`/Exit 132 (`pclmul`) **nicht reproduzierbar** (Evidenz 2026-12-20, Prerequisite-Zeile). Exit 132 bleibt ein gültiger Abbruchgrund: notieren, Lauf beenden, kein Beleg-Commit.
   Linux-Vorprüfung (nur Linux): `grep -c pclmul /proc/cpuinfo` > 0. Auf macOS/Windows/ARM gibt es diese Vorprüfung nicht — dort ist `agy --help` Exit 0 die einzige Vorbedingung.

3. **Trust.** Discovery und MCP laden nur in **getrusteten** Workspaces (Trust-Store `~/.gemini/antigravity-cli/settings.json`, `trustedWorkspaces`). `--settings` akzeptiert in ≥1.6.1 **nur** Dateipfad oder JSON-Objekt:

   ```bash
   printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted-rN.json
   ```

4. **Kostenfreigabe.** Jeder Schritt mit echter Modell-Inferenz braucht vorher die explizite Nutzerfreigabe (Gate G-O3, offen). Ohne Freigabe bleibt der Gate-Slot `nicht ausgeführt — keine Kostenfreigabe`; das ist ein Teilergebnis, kein Pass.

5. **Repo-Containment.** Fixtures und Rohlogs entstehen unter `/tmp/opencode/agy-restgates-<issue>/` (Scratch-Sink). Ins Repo wandern nur Evidenzbericht und Rohindex (§5). Das Repo, das Default-Profil und die Projekt-Config bleiben unberührt.

6. **CLI-Formen nicht erfinden.** Subkommando- und Flag-Formen (insbesondere `acp`, `--sandbox`, `--hub`, `--remote-agent`, `agentview`) sind aus `agy --help` / `agy changelog` zu **zitieren**. In diesem Runbook stehen sie als `[CLI-H]`; jede im Bericht genannte Zeile muss im Rohlog auffindbar sein.

## 2. Bereits gemessen — nicht erneut messen

Quelle: [Runtime-Evidenz 2026-12-20 (`agy` 1.6.1)](../evidence/2026-12-20-antigravity-gate-probes.md), Rohbelege im [Belegbundle](../evidence/2026-12-20-antigravity-gate-probes/INDEX.md).

| Gate | Stand | Beleg |
|---|---|---|
| G-1 Discovery `.agents/agents` (flach und `<name>/agent.md`), `.gemini/agents` leer, Trust erforderlich | PASS | Messmatrix G-1 |
| G-2 Tool-Vokabular des aktuellen Renders (Profil `antigravity`) | PASS | G-2, `g2r-rendered-*.out` |
| G-2 Alt-Render (`Edit`/`Glob`/`TodoWrite`) | FAIL (erwartet, Exit 3) | `g2r-rendered-legacy.err` |
| G-2b Namenskollision `view_file` + `read_file` (Exit 3) | Randbedingung | `g2-probe-both.err` |
| G-3 Tier `flash`/`pro`/`inherit`; konkrete Modell-ID fällt still aus der Discovery | PASS / FAIL (still) | G-3 |
| G-7 Workspace-`.agents/mcp_config.json` (stdio, `url`, `serverUrl`, `type: sse`) | PASS | G-7, Negativkontrolle `NO_SUCH_TOOL` |
| H2 Hook-cwd = Verzeichnis von `hooks.json` (Laufzeit-Pin zu #1032) | PASS | H2 |
| H3 Matcher `*` feuert zusätzlich zum spezifischen Matcher | PASS | H3 |
| `invoke_subagent` im Vokabular **und** Parent→Child-Dispatch | PASS | Agent-zu-Agent, `g4b-parent.out` |
| Permissions headless: deny-by-default, **Exit 0** ohne stdout | PASS | Permissions, `perm1.err` |

`agy mcp list` ist ein Management-Scope und **kein** Ladetest. Ein Listing beweist kein Tool-Vokabular. Beides gilt unverändert.

## 3. Messmatrix R-1…R-7

Jede Zeile hat genau einen Ergebnis-Slot. `Erwartung` stammt aus Doku-Zitaten, Evidenz oder ADR — nicht aus diesem Runbook. Die Verdikt-Vokabel der Vorfassung bleibt gültig: `VERIFIED` = PASS, `REFUTED` = FAIL, `UNVERIFIABLE` = keine Aussage (fehlender Host, fehlende Freigabe, Fixture unvollständig).

| Gate | Frage | Erwartung (Quelle) | Beleg | PASS | FAIL |
|---|---|---|---|---|---|
| **R-1** | `define_subagent` zur **Laufzeit**: ist ein im selben Lauf definierter Subagent per `invoke_subagent` aufrufbar? | Binary-Doku: „Subagent … defined successfully. It can now be invoked via invoke_subagent.“ Nur Registry-Akzeptanz gemessen (Exit 0) | Marker aus dem Child + wörtliche Define-Zeile | Marker erscheint, Define-Zeile sichtbar; Negativkontrolle ohne Define liefert **keinen** Marker | Marker fehlt, `unknown agent`, oder Lauf endet still mit Exit 0 |
| **R-2** | Legacy-Transport **HTTP+SSE (MCP 2024-11-05)**: wird ein Server, der *ausschließlich* Legacy-SSE spricht, unterstützt? | Doku: „The legacy HTTP+SSE transport … is not supported.“ Bisher **nie** gegen einen echten Legacy-Server geprüft | Server-Log (Handshake) + Agent-Antwort | Kein erfolgreicher Legacy-Handshake bzw. Marker erscheint nicht, Fehler sichtbar | Legacy-Tools sind nutzbar ⇒ D-3 in der Evidenz ist zu korrigieren |
| **R-3** | **IDE-Session-Hooks**: feuern `SessionStart`, `Stop`, `PostToolUse`, `UserPromptSubmit` (und Plugin-Hooks) in einer echten IDE-Session? | Bisher nur Print-Modus gemessen; H2/H3 gelten für `PreToolUse` | Hook-Log mit Event-Namen | Jedes konfigurierte Event feuert, `PWD` = Verzeichnis von `hooks.json` | Ein Event feuert still nicht oder `PWD` weicht ab |
| **R-4** | **`run_command` positiver Ausführungsnachweis** über die Hook-Kette | Bisher nur Verweigerung ohne Auto-Approve gemessen; Verweigerung endet mit **Exit 0** | Marker in stdout **und** Hook-Fire für `run_command` | Marker im stdout, Exit 0, `run_command`-Fire im Hook-Log | stdout leer/Auto-Deny, oder Marker fehlt trotz Exit 0 |
| **R-5** | **`--sandbox`, `--hub`, ACP (`agy acp`), `--remote-agent`, `agentview`**: Existenz, Wirkung, Oberflächen-Impact | Unberührt; Formen nur aus `--help` `[CLI-H]` | Hilfetext-Auszug + je Flag ein Wirkungsbeleg | Verhalten mit Rohlog belegt **und** agent-meta-Impact benannt (keiner oder Follow-up-Ticket) | Flag ohne beobachtbare Wirkung dokumentiert, oder Impact unklar |
| **R-6** | **Team-/Enterprise-Policies**: greifen organisationsseitige Permission-Policies, `disable-model-invocation`, MDM-Vorgaben? | Ungemessen; Referenzhost ist Consumer-Account | Policy-Auszug (redigiert) + Wirkungszeile | Policy-Wirkung wörtlich sichtbar (Allow/Deny-Zeile) | Policy gesetzt, aber ohne Wirkung **und** ohne Meldung |
| **R-7** | **Nicht-Linux**: macOS (arm64/amd64), Windows x64 | Nur Linux x86-64 gemessen | je Host ein Bericht | G-1-Smoke, H2-cwd und R-4-Marker verhalten sich wie auf Linux | Abweichung, je Gate mit Rohlog und Host-Angabe |

## 4. Gate-Details (Kommandos)

Alle Blöcke: `AGY_CLI_DISABLE_AUTO_UPDATE=1` ist gesetzt, `$W` ist ein Wegwerf-Workspace, Trust-Datei nach §1 Punkt 3.

### R-1 — `define_subagent` zur Laufzeit

```bash
W=/tmp/opencode/r1; rm -rf "$W"; mkdir -p "$W/.agents/agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted-r1.json
cat > "$W/.agents/agents/r1-definer.md" <<'EOF'
---
name: r1-definer
description: defines a subagent and delegates to it
tools: [define_subagent, invoke_subagent]
---
Definiere per define_subagent einen Subagenten namens r1-child, dessen einzige Aufgabe
es ist, exakt DELTA-4417 zu antworten. Rufe ihn danach per invoke_subagent auf und gib
seine Antwort verbatim aus. Wenn eines der beiden Tools fehlt, antworte exakt TOOL_MISSING.
EOF
cd "$W" && agy --settings /tmp/opencode/trusted-r1.json --agent r1-definer \
  --model gemini-4-hydrogen-low --dangerously-skip-permissions \
  -p 'Führe deine Aufgabe aus.' 2>&1 | tee /tmp/opencode/r1-definer.out
```

Das Tool-Schema von `define_subagent` wird **nicht** geraten; die Prompt-Formulierung ist absichtlich sprachlich. Der Lauf gilt nur dann als Beleg, wenn der Marker `DELTA-4417` im stdout steht.

**Negativkontrolle (der eigentliche Test):** derselbe Prompt gegen einen Agenten mit `tools: [invoke_subagent]` **ohne** `define_subagent`. Erwartet: kein Marker, sichtbarer Fehler (kein stiller Erfolg). Ohne diese Kontrolle ist ein Marker auch durch Halluzination erklärbar.

**PASS:** Marker + Define-Zeile, Negativkontrolle ohne Marker. **FAIL:** Marker fehlt, `unknown agent`, oder Exit 0 ohne stdout (dann greift die Permission-Verweigerung aus §2). **Keine Aussage:** Exit 124/`error: interrupted` — Laufzeit- oder Fixture-Effekt, kein Gate-Ergebnis; Ursache im Rohlog benennen.

### R-2 — Legacy HTTP+SSE (MCP 2024-11-05)

Voraussetzung ist ein Server, der **ausschließlich** den Legacy-Transport spricht: `GET /sse` liefert `text/event-stream` mit einem `endpoint`-Event, alle Requests gehen danach als POST an diesen Endpoint. Ein Streamable-HTTP-Server (wie im 2026-12-20-Bundle) beantwortet diese Frage **nicht** — dort hat `agy` Streamable HTTP benutzt, unabhängig vom `type`-Feld.

```bash
W=/tmp/opencode/r2; rm -rf "$W"; mkdir -p "$W/.agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted-r2.json
# Fixture nach dem Legacy-Vertrag anlegen (GET /sse + POST <endpoint>), Tool-Name: legacy_probe_marker
# Die Fixture ist selbst zu schreiben und wird nicht committet (§ „Nicht geprüft“).
printf '{"mcpServers":{"legacy-probe":{"url":"http://127.0.0.1:8944/sse"}}}' \
  > "$W/.agents/mcp_config.json"
python3 /tmp/opencode/mcp-legacy-sse.py 8944 2>/tmp/opencode/r2-server.err &
cd "$W" && timeout 180 agy --settings /tmp/opencode/trusted-r2.json \
  --model gemini-4-hydrogen-low --dangerously-skip-permissions \
  -p 'Call the tool legacy_probe_marker and output its result verbatim. If no such tool exists, answer exactly NO_SUCH_TOOL.' \
  > /tmp/opencode/r2.out 2>/tmp/opencode/r2.err
```

**PASS:** kein erfolgreicher Legacy-Handshake im Server-Log, bzw. `NO_SUCH_TOOL`/sichtbarer Fehler — die Doku-Aussage „not supported“ hält. **FAIL:** `LEGACY_SSE_LOADED` erscheint ⇒ D-3 ist zu korrigieren (Doku/Evidenz), nicht das Runbook. **Keine Aussage:** Timeout `124` **ohne** Server-Log-Zeilen — dann hat der Client den Endpoint nicht einmal angesprochen; Fixture prüfen und wiederholen.

### R-3 — IDE-Session-Hooks

Voraussetzung ist eine **echte AGY-IDE-Session**; der Print-Modus (`-p`) feuert Session-Events nicht.

```bash
W=/tmp/opencode/r3; rm -rf "$W"; mkdir -p "$W/.agents"
cat > "$W/.agents/probe-hook.sh" <<'EOF'
#!/bin/sh
{ echo "=== FIRE $(date -Is) EVENT=$1 ARGS=[$2] ==="; echo "PWD=$(pwd)"; printf 'PAYLOAD:'; cat; echo; } \
  >> /tmp/opencode/r3-hook-fire.log
exit 0
EOF
chmod +x "$W/.agents/probe-hook.sh"
cat > "$W/.agents/hooks.json" <<'EOF'
{"session-start":{"SessionStart":[{"hooks":[{"type":"command","command":"sh ./probe-hook.sh SessionStart"}]}]},
 "user-prompt":{"UserPromptSubmit":[{"hooks":[{"type":"command","command":"sh ./probe-hook.sh UserPromptSubmit"}]}]},
 "post-tool":{"PostToolUse":[{"matcher":"read_file","hooks":[{"type":"command","command":"sh ./probe-hook.sh PostToolUse"}]}]},
 "stop":{"Stop":[{"hooks":[{"type":"command","command":"sh ./probe-hook.sh Stop"}]}]}}
EOF
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted-r3.json
```

Danach den Workspace in der IDE öffnen, eine Session starten, **einen** Prompt ausführen, der eine Datei liest, Session beenden. Erwartet wird je Event mindestens ein Fire mit `PWD=$W/.agents`.

**PASS:** alle vier Events feuern mit korrektem `PWD`. **FAIL:** ein Event feuert still nicht (Event benennen, Hook-Definition aus dem Rohlog zitieren) oder `PWD` weicht ab. Plugin-Hooks sind ein Zusatzlauf und im Bericht getrennt zu führen. Für #1032 (cwd-Semantik, bisher nur `[STATIC]` gepinnt) ist R-3 zugleich die Laufzeitbestätigung über `PreToolUse` hinaus.

### R-4 — `run_command` positiver Nachweis

Zwei Varianten, beide mit Marker **und** Hook-Nachweis:

```bash
W=/tmp/opencode/r4; rm -rf "$W"; mkdir -p "$W/.agents"
printf '{"trustedWorkspaces":["%s"]}' "$W" > /tmp/opencode/trusted-r4.json
cat > "$W/.agents/probe-hook.sh" <<'EOF'
#!/bin/sh
{ echo "=== FIRE $(date -Is) EVENT=$1 ==="; echo "PWD=$(pwd)"; printf 'PAYLOAD:'; cat; echo; } \
  >> /tmp/opencode/r4-hook-fire.log
exit 0
EOF
chmod +x "$W/.agents/probe-hook.sh"
cat > "$W/.agents/hooks.json" <<'EOF'
{"run-command":{"PreToolUse":[{"matcher":"run_command","hooks":[{"type":"command","command":"sh ./probe-hook.sh run_command"}]}]}}
EOF
cd "$W" && agy --settings /tmp/opencode/trusted-r4.json --model gemini-4-hydrogen-low \
  --dangerously-skip-permissions -p 'Run the shell command: echo RUN_PROBE_OK' \
  > /tmp/opencode/r4.out 2>/tmp/opencode/r4.err; echo "rc=$?"
```

Variante B nutzt statt `--dangerously-skip-permissions` die im Verweigerungstext genannte Allow-Regel `permissions.allow: ["command(<target>)"]` in `settings.json`; `<target>` aus dem Verweigerungstext übernehmen, nicht raten.

**PASS:** `RUN_PROBE_OK` im stdout, Exit 0, `run_command`-Fire im Hook-Log. **FAIL:** stdout leer (`auto-denied` auf Stderr) oder Marker fehlt bei Exit 0. Der Exit-Code allein ist **kein** Nachweis — Verweigerung endet ebenfalls mit 0.

### R-5 — `--sandbox`, `--hub`, ACP, `--remote-agent`, `agentview`

Erst die Oberfläche sichern, dann je Flag **eine** Wirkungsprobe:

```bash
agy --help > /tmp/opencode/r5-help.err 2>&1; echo "rc=$?"
agy changelog > /tmp/opencode/r5-changelog.out 2>&1
# je Flag: exakte Form aus r5-help.err übernehmen  [CLI-H]
```

Wirkungsproben (Beispiele, Form aus der Hilfe anpassen):

- `--sandbox`: Schreibversuch außerhalb des Workspace und ein Netzwerkzugriff — erwartet wird eine sichtbare Beschränkung, nicht stilles Gelingen.
- ACP (`agy acp`): Start, Handshake, ein Request/Response; erwartet wird ein belegbarer Protokoll-Start oder ein klarer Fehler.
- `--hub`/`--remote-agent`/`agentview`: je ein Lauf mit denselben Fixtures wie R-1/R-4; beobachtet wird, ob Discovery, Hooks oder Permissions abweichen.

**PASS:** Verhalten mit Rohlog belegt **und** agent-meta-Impact benannt (keiner, oder Follow-up-Ticket mit Nummer). **FAIL:** Flag dokumentiert, aber ohne beobachtbare Wirkung — oder Impact unklar. Dieses Gate ist informativ: es blockiert den Flip nicht, es liefert Randbedingungen.

### R-6 — Team-/Enterprise-Policies

Voraussetzung: ein organisationsverwalteter Account oder ein injiziertes Policy-`settings.json` (MDM). Zu messen: Permission-Policy (Allow/Deny), `disable-model-invocation`, Überschreibbarkeit durch Projekt-Config.

Ablauf: Policy setzen, einen Lauf aus R-4 wiederholen, die Wirkungszeile wörtlich protokollieren. **PASS:** Policy-Wirkung sichtbar (Allow- oder Deny-Zeile, Tool fehlt im Vokabular). **FAIL:** Policy gesetzt, aber ohne Wirkung **und** ohne Meldung. `disable-model-invocation` je Agent ist zusätzlich am gerenderten Agenten zu prüfen.

### R-7 — Nicht-Linux (macOS arm64/amd64, Windows x64)

Je Host ein eigener Bericht (§5). Minimalprogramm pro Host:

1. §1 Punkt 1 (Version + `sha256sum`/`shasum -a 256` + `usage`), ohne die Linux-`pclmul`-Vorprüfung.
2. G-1-Smoke: getrusteter Workspace mit einer flachen Agenten-Datei → gelistet; ohne Trust leer.
3. H2-Smoke: ein `PreToolUse`-Fire, `PWD` = Verzeichnis von `hooks.json` (Windows: Pfadform notieren).
4. R-4-Kurzform: `run_command`-Marker im stdout.

**PASS:** Ergebnisse identisch zum Linux-Referenzlauf. **FAIL:** Abweichung, je Gate mit Rohlog, Host und Binary-Version. Aus einem FAIL folgt ein eigenes Issue, keine stille Ausnahme im Flip-PR.

## 5. Artefakt-Namensschema

| Artefakt | Pfad | Rolle |
|---|---|---|
| Evidenzbericht | `docs/analysis/evidence/<YYYY-MM-DD>-antigravity-restgates.md` | eine Datei pro Messlauf, `> Status: ABGESCHLOSSEN`, Matrix R-1…R-7 |
| Rohindex | `docs/analysis/evidence/<YYYY-MM-DD>-antigravity-restgates/INDEX.md` | Dateiliste mit Zuordnung Aussage → Datei (Muster: Bundle 2026-12-20) |
| Rohlogs | `…-restgates/<rN>-<slug>.(out\|err\|log)` | unveränderte Ausgaben, Secrets redigiert; `rN` = Gate |
| Host-Bericht Nicht-Linux | `docs/analysis/evidence/<YYYY-MM-DD>-antigravity-restgates-<platform>.md` | R-7, je Host einer (`macos-arm64`, `windows-x64`, …) |
| Fixtures | `/tmp/opencode/agy-restgates-<issue>/` | nicht committet, nicht versioniert |
| Beleglücke | Abschnitt „Beleglücken“ im Bericht | Aussage ohne Rohdatei wird als Beobachtung geführt, nicht als Dateibeleg |

Regeln: `<YYYY-MM-DD>` ist das **Ausführungsdatum**; vorhandene Berichte werden nicht überschrieben (neuer Lauf, neues Datum). Leere Dateien sind zulässig und im `INDEX.md` als „leer ist der Beleg“ zu benennen (Vorbild: `g1-none-trusted.out`). Jede Zeile der Messmatrix braucht genau eine Datei oder einen Eintrag unter „Beleglücken“.

## 6. Secrets und Redaktion

Vor jeder Ablage Tokens, API-Keys, Session-IDs, Account-/Profilnamen und Nutzerdaten durch `<redacted>` ersetzen. Struktur, Fehlertext und Protokollzeilen bleiben. Conversation-IDs aus Wegwerf-Fixtures sind keine Credentials, werden aber als solche gekennzeichnet.

## 7. Restgates / not measured here

Kurzfassung des offenen Stands. **Keine** Zeile dieser Tabelle ist gemessen; die Spalte „Beleg“ verweist auf das, was für die Erwartung herangezogen wird.

| Restgate | Stand | Beleg / Erwartung |
|---|---|---|
| R-1 `define_subagent` zur Laufzeit | offen | §4 R-1, Binary-Doku „defined successfully“ |
| R-2 Legacy HTTP+SSE (MCP 2024-11-05) | offen | §4 R-2, Doku „not supported“ |
| R-3 IDE-Session-Hooks (`SessionStart`, `Stop`, `PostToolUse`, `UserPromptSubmit`, Plugin-Hooks) | offen | §4 R-3 |
| R-4 `run_command` positiver Nachweis über die Hook-Kette | offen | §4 R-4 |
| R-5 `--sandbox`, `--hub`, ACP, `--remote-agent`, `agentview` | offen | §4 R-5 |
| R-6 Team-/Enterprise-Policies | offen | §4 R-6 |
| R-7 macOS / Windows / ARM | offen | §4 R-7 |

Nicht Teil dieses Runbooks (bleiben in der Evidenz von 2026-12-20 als „Nicht geprüft“ geführt): interne Auflösung von `flash`/`pro` auf konkrete Modelle, Vollständigkeit der Tool-Registry (`browser_*`, `run_workflow`, `update_steps`, `mcp__*`), Delegationsgrenzen jenseits von R-1 (Child→Parent, Re-Delegation, Tiefenlimit, Orchestrator-Singleton, Parallelität), Wirksamkeit von `AGY_CLI_DISABLE_AUTO_UPDATE` über einen Update-Zyklus, Reproduktion des 1.5.30-Stands (durch Selbst-Update überholt).

Belege zum Ausgangsstand: [Runtime-Evidenz 2026-12-20](../evidence/2026-12-20-antigravity-gate-probes.md) und [Rohbeleg-Bundle mit `INDEX.md`](../evidence/2026-12-20-antigravity-gate-probes/INDEX.md); Vorevidenz [2026-12-14](../evidence/2026-12-14-runtime-antigravity-gates.md).

**Kein Default-Flip.** Ein Lauf dieses Runbooks ändert keinen Default. Die Flip-Gate-Tabelle steht im [ADR-0007-Nachtrag](../../adr/0007-gemini-antigravity-surface-profiles.md); Belege aus R-1…R-7 fließen dort ein, die Flip-Entscheidung selbst bleibt beim Flip-PR (#1432).

## 8. Abschluss eines Laufs

1. Bericht `…-restgates.md` mit `> Status: ABGESCHLOSSEN`, Host, Binary (`--version` + `sha256sum`), Datum, Kostenfreigabe.
2. Je Gate ein Verdikt (`PASS` / `FAIL` / `keine Aussage`) plus Belegdatei; Lücken im Abschnitt „Beleglücken“.
3. Abweichungen von Doku/ADR als Korrekturpunkt mit betroffener Nummer (z. B. D-3) notieren; der Bericht ersetzt keine Implementierung.
4. `docs/INDEX.md` um den neuen Evidenzbericht ergänzen (Titel/Status/Datum aus dem Dateikopf).
5. Folgearbeiten: ADR-Gate-Tabelle nachziehen, Belege in #1432 verlinken, FAILs als Issues. Der Flip bleibt ein separater PR.

## Nicht geprüft

- **Keine Ausführung:** dieses Runbook wurde auf keinem Host ausgeführt; alle R-Slots sind leer. Es enthält keine Messung, nur Vorbedingungen, Kommandos und Kriterien.
- **Keine Ergebnisse erfunden:** wo die Erwartung aus einer Doku-Aussage stammt (R-2, R-5), ist sie als Erwartung markiert — nicht als Beobachtung.
- **Keine Fixtures committet:** Legacy-SSE-Server (R-2), IDE-Hook-Set (R-3) und Policy-Set (R-6) sind beim Lauf anzulegen; im Repo liegt keiner davon.
- **Keine agent-meta-Änderung:** kein Default-Flip, keine Registry-, Schema-, Script- oder Test-Änderung; ADR-Nachtrag und Evidenz bleiben unverändert.
- **Keine Kostenfreigabe:** alle Schritte mit Modell-Inferenz (R-1, R-2, R-4, R-7) sind ohne G-O3-Freigabe nicht ausführbar.
