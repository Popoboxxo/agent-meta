# Antigravity-Tool-Vokabular (#1577) — Spec

> Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.
> Rev. 2 (2026-12-14): Registry-Probe (agy 1.5.30) eingearbeitet — Mapping-Tabelle nach User-Entscheidung, OQ-1…OQ-5/OQ-7 geklärt; Evidenz docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md.
> **Issue:** #1577 (`fix(antigravity): translate Edit/Glob/TodoWrite so agy stops rejecting rendered frontmatter`)
> **Evidenz:** `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md` (Registry-Probe
> `agy 1.5.30`, Sentinel-Methode, 0 LLM-Turns; Rohbelege `.tmp/evidence/1577-registry-probe/INDEX.md`)
> und `docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md`, Abschnitt **D-2** (`:44-49`).
> **Basis:** Arbeitsbaum `main` @ `13ec611c`; alle hier genannten Zahlen sind in dieser Session
> per YAML-Parse über `agents/1-generic/*.md` verifiziert bzw. als Exploration gekennzeichnet
> (Anhang A).
> **Klassifikation:** **M** — **4 handgeschriebene Code-/Test-Dateien** (1 Config-Datei, 2 bestehende
> Testdateien, 1 neue Testdatei) + Begleitdatei `docs/INDEX.md`, **0 generierte Goldens** im
> empfohlenen Profil-Split (genau 1 Golden nur in der verworfenen Block-Default-Variante, siehe
> D1/IC-6). Kein Produktivcode in `scripts/lib`.
> **Trace-Anker:** `spec-id: SPEC-antigravity-tool-vocabulary-1577`

## Problem

`agy 1.5.30` lehnt generierte Agent-Frontmatter mit **Exit 3** ab
(„unknown component: tool … not found in registry"), sobald ein unbekanntes Tool-Token in der
`tools:`-Liste steht; damit lädt **kein** agent-meta-Agent auf der Antigravity-Oberfläche
(Load-Bruch, kein Hänger). Die Registry-Probe (Sentinel-Methode: Agent mit
`tools: [__bogus_sentinel__, <kandidaten…>]` endet **immer Exit 3 vor jedem Modellrequest**; die
Fehlermeldung listet **alle** unbekannten Namen; nicht gelistete Namen sind akzeptiert;
`registry.go:34` warnt bei akzeptierten, aber deprecated Namen) belegt (Evidenz
`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`):

- **Effektiv akzeptiert (nicht deprecated):** `view_file`, `read_file`, `write_file`, `edit_file`,
  `write_to_file`, `replace_file_content`, `run_command`, `manage_task`, `manage_subagents`,
  `invoke_subagent`, `send_message`, `define_subagent`, `search_web`, `ask_question`,
  `webview_browser`, `desktop`, `schedule`, `run_workflow`, `generate_image`, `finish`,
  `ask_custom_permission`, `send_command_input`, `command_status`.
- **Akzeptiert, aber deprecated/wirkungslos:** `grep_search`, `read_url_content`,
  `multi_replace_file_content`, `list_dir`, `find_by_name`, `notebook_edit`, `ask_permission`.
- **Abgelehnt (Exit 3):** u. a. `web_fetch`, `web_search`, `fetch_url`, `open_browser_url`,
  `ask_user`, `ask_user_question`, `ask_followup_question`, `code_search`, `search_files`,
  `glob_files`, `bash`, `shell`, `terminal`, `find`, `grep`, `sed` — **sowie alle Claude-Tokens**
  (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`, `TodoWrite`, `AskUserQuestion`, `WebFetch`,
  `WebSearch`, `Agent`).
- **Gesamtliste nicht per CLI enumerierbar:** `agy --help`, `help agent`, `agents --help`,
  `models`, `usage` geprüft (Exit 0, keine Tool-Liste).
- Der generierte `developer.md`-Stand trägt
  `tools: [run_command, view_file, replace_file_content, Edit, Glob, grep_search, TodoWrite]`
  (Evidenz D-2 `:46`; `Edit`, `Glob`, `TodoWrite` ⇒ Exit 3).
- Feldbeobachtete AGY-Namen im Hook-Adapter (`hooks/1-generic/antigravity-json-adapter.sh:144-153`):
  `run_command`, `write_to_file`, `replace_file_content`, `read_file`, `view_file`, `list_dir`,
  `manage_task` — durch die Registry-Probe jetzt gedeckt (akzeptiert bzw. deprecated), soweit oben
  gelistet. `read_file` ist akzeptiert, wird aber als Ziel nicht verwendet (OQ-6: `view_file` bleibt).

### Ursachenkette im heute ausgelieferten Stand

1. **Map heute zu klein:** Der Block-Default mappt 4 Tokens
   (`Read→view_file`, `Write→replace_file_content`, `Grep→grep_search`, `Bash→run_command`;
   `config/ai-providers.yaml:486-490`). Das Antigravity-Surface-Profil überschreibt nur
   `Bash: run_command` (`:348-349`) und erbt die übrigen drei per rekursivem Merge
   (`scripts/lib/surface_view.py:109-123`). `Edit`, `Glob`, `TodoWrite` fehlen.
2. **Pass-Through:** `_apply_tool_name_map` gibt unbekannte Quellnamen unverändert durch
   (`scripts/lib/provider_transform.py:264-276`, insbesondere `:274`), Reihenfolge und Duplikate
   bleiben. Genau so landen `Edit`/`Glob`/`TodoWrite` im Render.
3. **Keine Allowlist:** Das Antigravity-Profil deklariert **kein** `agent-transform.tool-allowlist`;
   der Kommentar `config/ai-providers.yaml:336-340` begründet das mit
   „no tool-allowlist until a live probe names the surface vocabulary" — die Probe ist gelaufen
   (Evidenz `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`).
   Ohne Allowlist ist `_surface_allowed_tools` ein No-op (`provider_transform.py:176-189`;
   `apply_tool_allowlist` mit `None` liefert alles, `surface_view.py:360-379`).
4. **Prüfung heute blind:** `surface-tool-unmapped` (ERROR) prüft nur, **wenn** eine Allowlist
   existiert (`scripts/lib/consistency/surface_tool_names.py:62-64`, `:90-93`). Registriert ist der
   Check nur im `--validate`-Pfad (`scripts/lib/cli_commands.py:2077-2080`), nicht im
   `scripts/consistency-check.py`.

### Token-Bestand (korrigiert, YAML-Parse)

**99 Rollen** in `agents/1-generic` tragen einen `tools:`-Block, **Summe 559 Einträge,
11 distinct Tokens** (Tabelle in IC-2 und Anhang A). Die frühere Grep-Zählung war falsch, weil
**23 Rollen** `tools:` als unindentierte Liste (`- Read`) und **76 Rollen** als 2-Space-Liste führen
— ein Grep auf `^  - ` zählt 76 der 99 Rollen. Konsequenz: Zählungen müssen YAML-parsen, nie greppen
(AC-10). `agents/2-platform` (4 `hacs-*` erben per `extends:` ohne eigenes `tools:`) und
`agents/0-external/_skill-wrapper.md` tragen dieselben Token-Klassen; ohne `tools:` sind
`agents/1-generic/_README.md` und `_wf-orchestrator-reference.md`.

### Was heute den Defekt festpinnt

| Pin | Datei:Zeile | Inhalt |
|---|---|---|
| Abwesenheit der Allowlist | `tests/test_gemini_surface_1416.py:171-175` | „kein `tool-allowlist` in Default **und** `antigravity`" |
| UNVERIFIED-Marker | `tests/test_gemini_surface_1416.py:178-181` | Antigravity-Block trägt `UNVERIFIED` / `#860` / `AC-1416-6` |
| Block-Default-Map | `tests/test_provider_config_contracts.py:54-61`, `:307-311` | Block-Map exakt 4 Einträge (`_ANTIGRAVITY_TOOL_NAME_MAP`) |
| Pass-Through | `tests/test_transform_contracts.py:236-241` | unmapped `Glob` bleibt im Default-Render (`assert "Glob" in tools`) |
| Ask-User-Render | `tests/test_ask_user_provider_transform.py:167-180` | `AskUserQuestion` bleibt im Antigravity-Render, `ask_user` fehlt |
| Golden mit Defekt | `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` | zeigt `- TodoWrite` im Default-Gemini-Render |
| CLI-Profil-Konsistenz | `tests/test_gemini_surface_1416.py:164-168`, `:205-222`, `:287-312` | Map-Werte ⊆ Allowlist, Render ⊆ Allowlist, `--validate` ERROR |

## Ziel

1. **Antigravity-Render lädt:** Bei gewähltem Surface-Profil `antigravity` enthält kein gerenderter
   Agent ein Claude-Token (`Read`, `Write`, `Edit`, `Bash`, `TodoWrite`, `WebSearch`,
   `AskUserQuestion`, `Agent`, `Grep`, `Glob`, `WebFetch`) und nur Namen aus der gemessenen
   Allowlist (8 Mapping-Ziele ∪ 3 native Tools = 10 Namen).
2. **Daten statt Code:** Die Korrektur lebt vollständig in `config/ai-providers.yaml` (Antigravity-
   Profil) und nutzt die bestehende Allowlist-Mechanik (`apply_tool_allowlist`,
   `_surface_allowed_tools`) ohne neuen Render-Code und ohne Provider-Name-Branch.
3. **Keine erfundenen Übersetzungen:** Nur gegen die Registry gemessene, **nicht deprecated** Namen
   werden als Mapping-Ziele verwendet (User-Entscheidung 2026-12-14); `Grep`, `Glob`, `WebFetch`
   werden per Allowlist entfernt, nicht geraten.
4. **Prüfung scharf:** Mit gesetzter Allowlist meldet `surface-tool-unmapped` (ERROR) jeden
   Konfigurations- und Render-Verstoß für Antigravity; der Bestand ist grün.
5. **Nativ injizierte Tools bleiben erhalten:** Die Antigravity-Allowlist enthält jedes Tool, das
   der Render-Pfad nativ injizieren kann — `invoke_subagent`, `send_message`, `define_subagent`;
   ein fehlendes natives Tool ist Vertragsbruch, nicht Konfigurationsfreiheit (IC-7).
6. **Default unangetastet:** Das Gemini-CLI-Default-Profil und die eingecheckten Default-Goldens
   bleiben byte-identisch (OF-1 = B); G4-2 wird als offene Frage gepflegt, nicht nebenbei umgebaut.

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec liefert Verträge, Datenfluss und Abnahmekriterien; die
  Umsetzung folgt dem Plan.
- **N2 — Kein Default-Flip.** Das Antigravity-Profil wird nicht zum Default; die Projekt-Config
  wählt es weiter über `provider-options.Gemini.surface-profile: antigravity` (G4-1/OF-1 = B,
  `config/provider-capabilities.yaml:822`).
- **N3 — Keine erfundenen Mapping-Ziele.** Nur die gemessenen, nicht deprecated Zielnamen aus
  IC-1/IC-2; `Grep`, `Glob`, `WebFetch` erhalten kein Ziel (Allowlist-Drop). Kein deprecated Name
  (`grep_search`, `read_url_content`, `multi_replace_file_content`, `list_dir`, `find_by_name`,
  `notebook_edit`, `ask_permission`) in Map oder Allowlist.
- **N4 — Keine Änderung an `scripts/lib/`.** `provider_transform.py`, `surface_view.py`,
  `consistency/surface_tool_names.py` bleiben unverändert; kein neuer Check, kein Dedupe-Code.
- **N5 — Keine Änderung an Template-Tools.** `agents/1-generic/**`, `agents/2-platform/**`,
  `agents/0-external/**` behalten die Claude-Tokens; Templates bleiben provider-agnostisch.
- **N6 — Keine Änderung am Default-Block (`config/ai-providers.yaml:450-491`) oder am `gemini-cli`-
  Profil (`:232-315`).** Damit bleibt der Block-Map-Pin (`test_provider_config_contracts.py:311`)
  grün; G4-2 bleibt offen (OQ-8).
- **N7 — Kein Golden-Rebaseline im empfohlenen Split.** `topology-golden/**` bleibt byte-identisch
  (IC-6); eine Rebaseline wäre nur in der verworfenen Block-Default-Variante zulässig und dann nur
  mit dokumentiertem Grund.
- **N8 — Keine MCP-Wildcards.** Die Allowlist enthält kein `mcp_*`/`mcp__*` (gleiche Begründung wie
  im `gemini-cli`-Profil, `ai-providers.yaml:282-285`; Templates emittieren für Gemini keine
  MCP-Tool-Namen, `provider-tools.yaml:63`).
- **N9 — Keine Änderung am Hook-Adapter, an MCP-Configs oder am `consistency-check.py`-Runner.**
  Adapter-Backticks (D-1), MCP-Feldvertrag (D-3) und Runner-Split (#885) sind eigene Themen (OQ-9).
- **N10 — Kein Provider-Name-Branch.** Kein `if provider == …`; alles ist deklarative Config.

## Interface Contracts

Nummerierung folgt dem Ablauf: Konfiguration → Token-Vertrag → Render-Drop → Prüfung → Pins →
Goldens → native Injektion.

### IC-1 — Konfigurationsvertrag `config/ai-providers.yaml` (Antigravity-Profil)

- **Datei:** `config/ai-providers.yaml`, Abschnitt `providers.Gemini.surface-profiles.antigravity`
  (`:316-349`), Unterblock `agent-transform` (`:341-349`).
- **Map-Erweiterung (Daten, User-Entscheidung 2026-12-14):** Im Profil wird
  `agent-transform.tool-name-map` wie folgt gesetzt:

  ```yaml
  tool-name-map:
    Bash: run_command            # bestehend (:349)
    Write: write_file            # override Block-Default replace_file_content
    Edit: edit_file              # neu
    Grep: null                   # explizit unsets geerbten Eintrag Grep→grep_search (Drop)
    TodoWrite: manage_task       # neu (OQ-5 geklärt)
    WebSearch: search_web        # neu (OQ-2 geklärt)
    AskUserQuestion: ask_question # neu (OQ-3 geklärt)
    Agent: invoke_subagent       # neu (OQ-4 geklärt)
  ```

  `Read: view_file` erbt das Profil per rekursivem `merge_profile_override` vom Block-Default
  (`:486-490`; `surface_view.py:109-123`). `Grep: null` entfernt den geerbten Schlüssel
  (explizites Unset, `surface_view.py:112-117`), damit `grep_search` **nicht** als Map-Wert im
  effektiven Profil steht (sonst `surface-tool-unmapped`-ERROR, s. Fehlerpfad) und `Grep` als
  durchgereichtes Token von der Allowlist entfernt wird. **Effektive Antigravity-Map:** 8 Schlüssel
  (`Read`, `Write`, `Edit`, `Bash`, `TodoWrite`, `WebSearch`, `AskUserQuestion`, `Agent`) → 8
  Zielnamen.
- **Neue Allowlist (Daten):** Im selben `agent-transform`-Block — **8 Mapping-Ziele ∪ 3 native
  Tools = 10 eindeutige Namen** (alle gemessen akzeptiert, keiner deprecated):

  ```yaml
  tool-allowlist:
  - view_file
  - write_file
  - edit_file
  - run_command
  - manage_task
  - search_web
  - ask_question
  - invoke_subagent
  - send_message
  - define_subagent
  ```

  Begründung der Einträge: die 8 Map-Ziele aus der User-Entscheidung plus die 2 weiteren nativ
  injizierbaren Tools (`native_agent_tools` `["define_subagent", "send_message", "invoke_subagent"]`,
  `config/provider-capabilities.yaml:767`; `worker_control_tools` `["send_message"]`, `:768`;
  `dispatch_tool: invoke_subagent`, `ai-providers.yaml:329`) — Pflicht aus IC-7. `invoke_subagent`
  ist gleichzeitig Map-Ziel (`Agent`) und natives Tool. `read_file` und `replace_file_content` sind
  gemessen akzeptiert, aber nicht emittiert (kein Map-Ziel) und deshalb nicht in der Allowlist;
  `grep_search` wäre deprecated und ist ausgeschlossen. Kein Wildcard, kein `mcp_*` (N8).
- **Invariante:** Jeder Wert der effektiven Antigravity-`tool-name-map` liegt in der Allowlist; die
  Allowlist enthält jedes nativ injizierbare Tool (IC-7). Die Block-Default-Map bleibt unverändert
  4 Einträge (N6).
- **Kommentar:** Der Kommentar `:336-340` wird auf den gemessenen Stand (Evidenz
  `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`, `agy 1.5.30`, 2026-12-14)
  umgestellt; UNVERIFIED-Marker für **andere** Achsen (Discovery `:318`, Dispatch `:325`,
  `run_command` `:330`) bleiben, soweit sie nicht durch diese Probe gedeckt sind.
- **Fehlerpfad:** Map-Wert ∉ Allowlist → `surface-tool-unmapped` ERROR auf `config/ai-providers.yaml`
  (`surface_tool_names.py:59-75`), `--validate` rc 1. Fehlende/ungültige Allowlist (kein List-Typ)
  würde die Prüfung still deaktivieren (bestehendes Verhalten); ein Test sichert ab, dass die
  Allowlist eine Liste mit genau den 10 Namen ist (AC-2).

### IC-2 — Token-Entscheidungsvertrag (alle 11 Tokens, User-Entscheidung 2026-12-14)

- **Geltung:** Jedes in `agents/1-generic/*.md` vorkommende `tools:`-Token (99 Rollen, Summe 559,
  11 distinct; YAML-Parse, nicht Grep) hat genau **eine** Kategorie:
  **(a) mappen** auf einen gemessenen, nicht deprecated Namen, **(b) per Allowlist/Filter
  entfernen**, **(c) durchreichen**. **Kategorie (c) hat 0 Tokens:** Keines der 11 Claude-Tokens ist
  mit einem gemessenen AGY-Namen identisch. Die folgende Tabelle ist nach der Registry-Probe
  (Evidenz `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`) und der
  User-Entscheidung vom 2026-12-14 **verbindlich**.

| Token | Count | Kategorie | Entscheidung / Zielname | Beleg / Ableitung |
|---|---:|---|---|---|
| Read | 99 | (a) mappen | `view_file` | Registry-Probe akzeptiert (nicht deprecated); Block-Map `ai-providers.yaml:487`; OQ-6: `view_file` bleibt |
| Write | 66 | (a) mappen | `write_file` | Registry-Probe akzeptiert (nicht deprecated); `replace_file_content` ebenfalls akzeptiert, aber nicht mehr Ziel (User-Entscheidung) |
| Edit | 45 | (a) mappen | `edit_file` | Registry-Probe akzeptiert (nicht deprecated); `Edit` Exit 3; `multi_replace_file_content` deprecated; User-Entscheidung |
| Bash | 66 | (a) mappen | `run_command` | Registry-Probe akzeptiert (nicht deprecated); Profil-Map `:349`, Block `:490` |
| TodoWrite | 74 | (a) mappen | `manage_task` | Registry-Probe akzeptiert (nicht deprecated); OQ-5 geklärt; User-Entscheidung |
| WebSearch | 8 | (a) mappen | `search_web` | Registry-Probe akzeptiert (nicht deprecated); `web_search`/`google_web_search` abgelehnt; OQ-2 geklärt; User-Entscheidung |
| AskUserQuestion | 1 | (a) mappen | `ask_question` | Registry-Probe akzeptiert (nicht deprecated); `ask_user`/`ask_user_question` abgelehnt; OQ-3 geklärt; User-Entscheidung |
| Agent | 4 | (a) mappen | `invoke_subagent` | Registry-Probe akzeptiert (nicht deprecated); Claude-Tokens Exit 3; OQ-4 geklärt; User-Entscheidung (Filter-Reihenfolge siehe unten) |
| Grep | 87 | (b) entfernen | Allowlist-Drop (kein Map-Ziel; durchgereicht → Drop mit Note) | `grep_search` deprecated/wirkungslos; kein effektiver Name; Suche über `run_command`; User-Entscheidung |
| Glob | 89 | (b) entfernen | Allowlist-Drop (kein Map-Ziel; durchgereicht → Drop mit Note) | Kein effektiver Globs-/Pfadsuchname gemessen; User-Entscheidung |
| WebFetch | 20 | (b) entfernen | Allowlist-Drop (kein Map-Ziel; durchgereicht → Drop mit Note) | `web_fetch`/`fetch_url`/`open_browser_url` Exit 3; `read_url_content` deprecated/wirkungslos; OQ-1 geklärt; User-Entscheidung |

- **Filter-Reihenfolge bei `Agent` (belegt):** Im `filter`-Modus (Gemini Block-Default
  `tools-format: filter`, `ai-providers.yaml:483`) entfernt die Whitelist-Prüfung `Agent` über
  `gemini-silent` (`provider-tools.yaml:60-63`) **vor** der Map (`provider_transform.py:979-998`).
  Der Map-Eintrag `Agent: invoke_subagent` wirkt daher in `keep`/`map`-Modi und hält den Vertrag
  für den Fall einer Whitelist-Änderung; die primäre Rolle erhält `invoke_subagent` unabhängig
  davon über die native Dispatch-Injektion (`native-dispatch-tool: inject`, IC-7). Kein Test darf
  verlangen, dass eine Nicht-Primärrolle mit `Agent` im Filter-Modus `invoke_subagent` erhält.
- **Funktionsverluste bei Kategorie (b), ausdrücklich benannt:**
  - **Grep (87 Rollen) / Glob (89 Rollen):** Kein dediziertes Such-/Glob-Werkzeug im
    Antigravity-Render; Suche/Dateianzeige nur über `run_command` (Shell), sofern die Rolle `Bash`
    deklariert. Rollen ohne `Bash` verlieren jede Suchfähigkeit.
  - **WebFetch (20 Rollen):** Kein Web-Abruf über dieses Token im Render; `read_url_content` ist
    deprecated/wirkungslos und wird nicht gemappt; Abruf nur über `run_command`, sofern `Bash`
    vorhanden. OQ-1 geklärt (Drop).
- **Keine Mehrdeutigkeiten:** Alle 8 Mapping-Ziele sind 1:1 (`Write→write_file`,
  `Edit→edit_file`, `Read→view_file`, `Bash→run_command`, `TodoWrite→manage_task`,
  `WebSearch→search_web`, `AskUserQuestion→ask_question`, `Agent→invoke_subagent`); kein
  Many-to-One mit Duplikatfolge mehr (OQ-10 eingeordnet). `_with_native_tools` fügt native Tools
  nur hinzu, wenn sie nicht bereits in der Liste stehen (`provider_transform.py:167-172`).
- **Zähl-Invariante:** Bestandszählung nur per YAML-Parse; 23 unindentierte vs. 76 eingerückte
  `tools:`-Listen (AC-10). Ein Grep-basierter Pin wäre falsch und ist unzulässig.

### IC-3 — Render-Drop-Semantik (Reuse, kein neuer Code)

- **Dateien (unverändert):** `scripts/lib/provider_transform.py:176-189` (
  `_surface_allowed_tools`) und `scripts/lib/surface_view.py:360-379` (`apply_tool_allowlist`).
- **Vertrag:** Die Allowlist wird in allen drei Tools-Modi **nach** Map und **nach** nativer
  Injektion angewandt (`keep` `:990`, `filter` `:999`, `map` `:1004`):
  `_apply_tool_name_map` → `_with_native_tools` → `_surface_allowed_tools`.
  - `apply_tool_allowlist(tools, allowlist)` liefert `(kept, dropped)`; exakter Match oder Präfix
    mit `*`; Reihenfolge bleibt; `None`/Nicht-Liste ⇒ alles bleibt; `[]` ⇒ alles fällt.
  - Jeder Drop wird per `log.note` protokolliert: `"{provider}/{role}: tool '<name>' has no surface
    mapping (tool-allowlist) — not passed through"` (`provider_transform.py:186-188`).
  - Duplikate werden nicht dedupliziert (Dokumentierter Bestand `:268-269`).
- **Kein neuer Code:** Keine Änderung an `provider_transform.py`, `surface_view.py` oder
  `consistency/*`; keine provider-spezifische Verzweigung. Die neue Wirkung entsteht ausschließlich
  durch den neuen Config-Schlüssel im Antigravity-Profil.
- **Fehlerpfad:** Ist die Allowlist keine Liste, bleibt der Render permissiv (bestehendes
  Verhalten); die Config-Prüfung greift dann nicht (`surface_tool_names.py:63-64`). Deshalb ist die
  List-Form Teil von AC-2. Ein Drop ist kein Abbruch; er erscheint als Note im Sync-Log.

### IC-4 — `surface-tool-unmapped` scharf für Antigravity

- **Datei (unverändert):** `scripts/lib/consistency/surface_tool_names.py`, Finding-ID
  `surface-tool-unmapped` (`:39`), Severity **ERROR**.
- **Kontrakt mit gesetzter Antigravity-Allowlist:**
  1. **Konfigurationsprüfung** (`:49-75`): Für Block und jedes deklarierte Surface-Profil (inkl.
     `antigravity`, gemergt mit dem Block) muss jeder Wert von `tool-name-map` in der Allowlist
     liegen. Verstoß → ERROR auf `config/ai-providers.yaml` mit Profil-Label.
  2. **Render-Prüfung** (`:89-106`): Für aktive Provider mit gewähltem Profil muss jedes `tools:`-
     Token jedes gerenderten Agenten in der Allowlist des effektiven Profils liegen. Verstoß →
     ERROR auf der Agent-Datei. **Ausgelöst über** `scripts/lib/cli_commands.py:2077-2080`
     (`--validate`; rc 1 bei ERROR).
- **Registrierung:** Bleibt im `--validate`-Pfad; **nicht** im `scripts/consistency-check.py`
  (Runner-Split ist OQ-9).
- **Fehlerpfad / Grenze:** Ohne Allowlist prüft `surface-tool-unmapped` nichts (Default bleibt
  unangetastet, N6). Im Render selbst kann nach dem Sync kein Token außerhalb der Allowlist stehen;
  ein Finding entsteht nur bei manuell/veraltet gerenderten Dateien oder bei Config-Drift
  (Map-Wert ∉ Allowlist). Ein **gedropptes** Token ist nicht im Render und erzeugt daher **kein**
  Finding — nur eine Sync-Note (siehe IC-7-Falle).

### IC-5 — Pin-Inversion der Tests

- **Datei `tests/test_gemini_surface_1416.py`:**
  - `test_default_and_antigravity_have_no_tool_allowlist` (`:171-175`): Die Antigravity-Hälfte
    wird invertiert. Der Default bleibt ohne Allowlist und mit `body-note: gemini-registration`;
    das `antigravity`-Profil **hat** jetzt eine `tool-allowlist` (exakt die 10 Namen aus IC-1).
    Vorschlag: Testname `test_default_has_no_allowlist_and_antigravity_is_restricted`.
  - `test_antigravity_tool_names_marked_unverified` (`:178-181`): wird ersetzt durch eine
    Evidenz-/Kommentar-Prüfung, die im Antigravity-Profilblock das Fehlen der Aussage
    „no tool-allowlist until a live probe" und das Vorhandensein der Messreferenz (Evidenzpfad
    `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`, `2026-12-14`) prüft;
    `UNVERIFIED`-Marker für andere Achsen (Discovery, Dispatch, Hooks) bleiben zulässig und dürfen
    nicht pauschal verlangt oder entfernt werden.
  - Bestehende Tests `:164-168` (gemini-cli-Map), `:184-189`, `:205-222`, `:225-235`, `:287-312`
    bleiben inhaltlich gültig; `test_real_registry_profiles_are_consistent` (`:231-235`) muss mit der
    neuen Antigravity-Allowlist grün bleiben.
- **Datei `tests/test_ask_user_provider_transform.py`:**
  - `test_antigravity_surface_stays_live_open` (`:167-180`) wird invertiert: `ask_question` ist im
    Antigravity-Render vorhanden, `AskUserQuestion` nicht (Map `AskUserQuestion → ask_question`,
    OQ-3 geklärt); `ask_user` bleibt abwesend; `_CAPABILITIES["Gemini"]["ask_user_tool"] is True`
    bleibt. Vorschlag: Testname `test_antigravity_surface_renders_ask_question`.
- **Datei `tests/test_transform_contracts.py`:**
  - `test_tool_name_map_unknown_source_passes_through_unchanged` (`:236-241`) pinnt den
    Pass-Through im **Default**-Render (kein Profil). Dieser Pin bleibt gültig und unverändert grün;
    die neue Antigravity-Pin liegt in der neuen Testdatei: Mit gewähltem `antigravity`-Profil
    erscheint `Glob` **nicht** mehr durchgereicht, sondern wird per Allowlist entfernt (IC-2).
- **Datei `tests/test_provider_config_contracts.py`:**
  - `_ANTIGRAVITY_TOOL_NAME_MAP` (`:54-61`) und der Block-Pin `:307-311` (4 Einträge) bleiben
    unverändert (N6, Profil-Split); **neu** wird in der neuen Testdatei (oder additiv) geprüft:
    effektive Antigravity-Map (Profil + Block) hat 8 Schlüssel, die Allowlist hat die 10 Namen, und
    `Grep` ist im effektiven Map nicht enthalten (`Grep: null` unset).
- **Neue Datei `tests/test_antigravity_tool_vocabulary_1577.py`:** deckt AC-1 bis AC-10 ab
  (Token-Matrix, Render in `tmp_path`, Negativprobe Allowlist ohne natives Tool, YAML-Zählung).
- **Fehlerpfad:** Jeder invertierte Pin muss bei der alten Config rot und mit der neuen Config grün
  sein (Red-before-Nachweis im Plan); das ist Teil der Abnahme (AC-5).

### IC-6 — Goldens und Rebaseline-Vertrag

- **Empfohlener Split (D1, Profil-only):** Das Golden
  `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` (zeigt
  `- TodoWrite`) ist der Render **ohne** Profilwahl (`render_orchestrator("Gemini", ...)` gegen die
  Repo-Config `.meta-config/project.yaml`, die keine `surface-profile` setzt;
  `tests/test_orchestrator_topology_effective_flags.py:632-662`, Body-Vergleich `:599-626`). Mit der
  Profil-only-Änderung bleibt es **byte-identisch** und wird nicht rebaselined. Ebenso bleiben
  `tests/fixtures/slimming-golden/**`, `compact-golden/**`, `topology-golden/**`,
  `baseline-*` unverändert (AC-6, AC-8).
- **Verworfene Block-Default-Variante:** Würde die Map/Allowlist stattdessen im Block-Default
  (`:450-491`) landen, änderte sich der Default-Render (Golden `:5-8`, `test_render_default_tools_unchanged`
  `test_gemini_surface_1416.py:280-285`, `_frontmatter_delta`-Prüfung
  `test_orchestrator_topology_effective_flags.py:612-626`). Dann wäre eine Rebaseline über
  `render_orchestrator` (nie Handedit) **Pflicht**, mit datiertem Eintrag im Rebaseline-Log
  `tests/fixtures/topology-golden/README.md` und Docstring-Begründung. Diese Variante ist mit D1
  abgelehnt; der Vertrag bleibt als dokumentierte Bedingung bestehen.
- **Fehlerpfad:** Jede Änderung an einem Golden ohne dokumentierten Grund und ohne Generator-Lauf
  ist ein Vertragsbruch; handgeschriebene Golden-Änderungen sind unzulässig.

### IC-7 — Native-Injektions-Invariante (Falle: Allowlist filtert nach Injektion)

- **Dateien (unverändert, nur gelesen):** `scripts/lib/provider_transform.py:966-1004`,
  `scripts/lib/surface_view.py:201-231`, `config/provider-capabilities.yaml:747,767-768,799`,
  `config/ai-providers.yaml:329,342`.
- **Vertrag (verbindlich):** Die Antigravity-`tool-allowlist` **MUSS** jedes Tool enthalten, das
  der Render-Pfad für diese Oberfläche nativ in `tools:` injizieren kann. Konkret für Gemini/
  Antigravity:
  - `worker_control_tools: ["send_message"]` (`provider-capabilities.yaml:768`) — wird der primären
    Rolle in **allen** Tools-Modi vor der Validierung angehängt (`provider_transform.py:966-971`);
  - `dispatch_tool: invoke_subagent` (`ai-providers.yaml:329` im Profil) bei
    `native-dispatch-tool: inject` (`:342`) — wird der primären Rolle angehängt (`:975-978`);
  - `native_agent_tools: ["define_subagent", "send_message", "invoke_subagent"]`
    (`provider-capabilities.yaml:767`) — wird über `_with_native_tools` injiziert, sobald
    `subagents-allowlist` + `subagent_allowlist_required: true` greifen (`:988-989`, `:997-998`);
    heute `false` (`:799`), die Allowlist hält das Tool trotzdem bereit.
  Weil `_surface_allowed_tools` **nach** der Injektion läuft (`:990`, `:999`, `:1004`), entfernt
  eine lückenhafte Allowlist diese Tools **stillschweigend** (nur Log-Note). `surface_tool_names`
  fängt das **nicht**: seine Dateiprüfung sieht nur die gerenderten `tools:` — ein bereits
  gedropptes Tool ist dort gar nicht vorhanden (`surface_tool_names.py:89-106`). Ein fehlendes
  natives Tool ist deshalb ein **Vertragsbruch**, kein Konfigurationsfreiraum.
- **Konsequenz für die Allowlist:** Enthält mindestens
  `{define_subagent, send_message, invoke_subagent}` plus die 8 Mapping-Ziele aus IC-1/IC-2
  (10 eindeutige Einträge). Die Registry-Probe hat alle drei nativen Namen als akzeptiert und nicht
  deprecated gemessen (OQ-7 geklärt; Evidenz
  `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`).
- **Ask-User-Seite (gleicher Mechanismus, andere Quelle):** `ask_user_tool: true`
  (`provider-capabilities.yaml:747`) verhindert den Strip von `AskUserQuestion`
  (`provider_transform.py:964-965`, `:1011-1017`); das Token passiert die Whitelist
  (`provider-tools.yaml:54`), wird per Map auf `ask_question` übersetzt (Registry-Probe akzeptiert)
  und passiert die Allowlist. Es ist **kein** nativ injiziertes Tool; der Kontrast bleibt bewusst:
  nativer Vertrag = aufnehmen; gemapptes Template-Token = Ziel in der Allowlist; unbelegte Tokens =
  entfernen.
- **Fehlerpfad:** Wird ein natives Tool aus der Allowlist entfernt, muss der Konfigurations-Test
  (Allowlist ⊇ native Tools) **rot** werden; der Render-Test (primary role enthält
  `invoke_subagent` und `send_message`) belegt die Wirkung (AC-7, Negativprobe).

## Datenfluss

```
agents/1-generic/**/*.md  (tools: 559 Einträge, 11 Tokens, YAML)
        │
        ▼
load_providers_config(root, project_config)  [surface_view.apply_surface_profiles]
        │  ohne Profil → Default-Transform (Block-Map 4 Einträge, keine Allowlist) → unverändert
        │  mit provider-options.Gemini.surface-profile = "antigravity"
        │      → merge_profile_override: Block-Map + Profil-Map (8 Schlüssel, Grep:null unset),
        │        + tool-allowlist (10 Namen)
        ▼
provider_transform.py, Tools-Schritt (:952-1009)
  1. YAML `tools:` parsen (:959-960)
  2. ask-user capability strip (:964-965): ask_user_tool=true ⇒ AskUserQuestion bleibt
  3. Primärrolle: worker_control_tools `send_message` anhängen (:966-971)
                 dispatch_tool `invoke_subagent` anhängen (:975-978)
                 native_agent_tools nur bei subagents-allowlist (:989/:998; heute false)
  4. Whitelist-Validierung (:980-982): gemini-Whitelist (:39-54) filtert;
     `Agent` fällt als `gemini-silent` (:60-63) mit INFO-Note
  5. `_apply_tool_name_map` (:996; 8 Schlüssel): Read→view_file, Write→write_file,
     Edit→edit_file, Bash→run_command, TodoWrite→manage_task, WebSearch→search_web,
     AskUserQuestion→ask_question, Agent→invoke_subagent; Unbekanntes (Grep, Glob, WebFetch)
     passiert vorerst
  6. `_surface_allowed_tools` → `apply_tool_allowlist` (:999; surface_view.py:360-379):
     behält nur Allowlist-Namen (8 Map-Ziele + 3 native = 10); jeder Drop → log.note (:186-188)
  7. Frontmatter `tools:` neu schreiben (:1000-1001)
        │
        ├─► .agents/agents/<role>.md (Antigravity-Profil): nur Allowlist-Namen;
        │      Grep/Glob/WebFetch + Agent-Token (Filter) weg; übrige Tokens umgesetzt
        └─► .gemini/agents/<role>.md (Default, kein Profil): byte-identisch zu heute
        │
        ▼
scripts/lib/cli_commands.py --validate (:2077-2080)
  └─► surface_tool_names.check_surface_tool_names
        ├─ Konfig: effektive Map-Werte ⊆ Allowlist (sonst ERROR config/ai-providers.yaml)
        └─ Render: gerenderte `tools:` ⊆ Allowlist (sonst ERROR auf Agent-Datei)
```

| Stufe | Eingang | Transformation | Ausgang | Fehlerpfad |
|---|---|---|---|---|
| 1 Profilwahl | Projekt-Config + Registry | `apply_surface_profiles` / `merge_profile_override` | effektiver Gemini-Transform | `UnknownSurfaceProfile` → Sync-Fehler |
| 2 Tools-Parse | Template-Frontmatter | YAML `tools:` | Token-Liste | unparsebar → anderer Check |
| 3 Native Injektion | Primärrolle + Capabilities | `_with_native_tools` (`send_message`, `invoke_subagent`) | erweiterte Liste | fehlende Allowlist ⇒ stiller Drop (IC-7-Test fängt) |
| 4 Whitelist | Token-Liste | `_validate_tools_against_whitelist` (`filter`) | gefilterte Liste; `Agent` → INFO | unbekannt → WARNING (kein Abbruch) |
| 5 Map | gefilterte Liste + 8er-Map | `_apply_tool_name_map` | Provider-Namen; Unbekanntes (`Grep`, `Glob`, `WebFetch`) durchgereicht | — |
| 6 Allowlist | gemappte Liste + 10 Namen | `apply_tool_allowlist` | `(kept, dropped)`; Drops als Note | kein Abbruch |
| 7 Prüfung | Config + gerenderte Agenten | `check_surface_tool_names` | Findings `surface-tool-unmapped` (ERROR) | rc 1 |

## Optionen (bewertet)

### (a) Wo leben Map und Allowlist? (D1)

| Variante | Vorteil | Nachteil |
|---|---|---|
| **A1: Antigravity-Profil only (Empfehlung)** | Default und `gemini-cli` bleiben byte-identisch; Block-Pin `test_provider_config_contracts.py:311` bleibt grün; Profil erbt Block-Map per Merge; `surface-tool-unmapped` prüft das Profil bereits generisch | G4-2 bleibt offen: Block-Default mappt weiter Antigravity-Namen auf der Default-CLI-Oberfläche (`provider-capabilities.yaml:823`); Projekte ohne Profilwahl bleiben beim gemischten Default |
| A2: Block-Default only | Wirkt für alle Gemini-Renders ohne Profil | Ändert den Gemini-CLI-Default (verletzt OF-1 = B); bricht Block-Pin `:311`, Default-Render (`test_render_default_tools_unchanged :280-285`), Golden `:5-8` und Body-/Frontmatter-Delta `:612-626`; löst G4-2 **nicht**, sondern verteilt Antigravity-Vokabular weiter |
| A3: beide | scheinbar vollständig | doppelte Pflege derselben Daten; Block-Änderung bringt alle Nachteile von A2 ohne Gewinn; keine Provider-Agnostik-Frage, aber Redundanz |

**Gewählt: A1.** Konsequenz für `test_provider_config_contracts.py:311`: Pin bleibt unverändert
gültig (Block-Map weiter 4 Einträge). Konsequenz für **G4-2**: bleibt als OQ-8 offen und wird nicht
in #1577 mitentschieden; ein Default-Flip ist Sache von #1411/#860.

### (b) Glob-Behandlung (D2, User-Entscheidung 2026-12-14)

**Gewählt: Allowlist-Drop.** Die Registry-Probe belegt keinen effektiven Globs-/Pfadsuchnamen
(`glob_files`, `find`, `find_by_name` abgelehnt bzw. deprecated; `grep_search` deprecated/wirkungslos);
eine Suche erfolgt über `run_command`. Es gibt kein Glob-Mapping mehr.

### (c) TodoWrite-Behandlung (D3, User-Entscheidung 2026-12-14)

**Gewählt: `TodoWrite → manage_task`.** Die Registry-Probe belegt `manage_task` als akzeptiert und
nicht deprecated (OQ-5 geklärt); das Todo-Tracking bleibt funktional erhalten. Frühere Drop-Annahme
ist damit überholt (Historie im Revisionsvermerk).

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | Ort von Map/Allowlist (Option a) | Nur im Antigravity-Surface-Profil (`ai-providers.yaml:341-349`); Block-Default und `gemini-cli` unangetastet | Default-Render und Goldens bleiben byte-identisch; Block-Pin `:311` bleibt grün; G4-2 bleibt offen (OQ-8) |
| **D2** | Grep/Glob (Registry-Probe 2026-12-14) | Allowlist-Drop für beide; `Grep: null` unsets geerbten Map-Eintrag | Keine erfundene Pfadsuche; Such-Rollen verlieren Suchwerkzeug ohne `Bash` |
| **D3** | TodoWrite (Option c) | `TodoWrite → manage_task` (User-Entscheidung) | Todo-Tracking bleibt erhalten; `manage_task` gemessen akzeptiert, nicht deprecated (OQ-5 geklärt) |
| **D4** | Übrige Tokens (`WebFetch`, `WebSearch`, `Agent`, `AskUserQuestion`) | User-Entscheidung: `WebSearch → search_web`, `Agent → invoke_subagent`, `AskUserQuestion → ask_question`, `WebFetch → Drop` (`read_url_content` deprecated) | Antigravity-Render enthält nur gemessene, nicht deprecated Namen; nur `WebFetch`-Funktion entfällt |
| **D5** | Allowlist-Umfang | 8 Mapping-Ziele ∪ 3 nativ injizierbare Tools = 10 eindeutige Namen | Nativ injizierte Tools werden nicht still entfernt; IC-7-Test sichert die Injektionsreihenfolge ab |
| **D6** | Render-Mechanik | Reuse von `apply_tool_allowlist` / `_surface_allowed_tools`, kein neuer Code, keine Provider-Branches | Änderung ist reine Config + Tests; geringer Blast Radius |
| **D7** | Goldens | Kein Rebaseline im Profil-Split; Rebaseline nur mit dokumentiertem Grund in der verworfenen Block-Variante | Golden `orchestrator.unset-derived-subagent.gemini.md:5-8` bleibt byte-identisch |
| **D8** | Mapping-Grundlage | Registry-Probe `agy 1.5.30` (Sentinel-Methode) + User-Entscheidung 2026-12-14 | Nur effektiv akzeptierte, nicht deprecated Namen als Ziele; Evidenz `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md` |

## Umsetzungs-Schnitt (Dateiliste, Klassifikation M)

**Handgeschrieben (4 Code-/Test-Dateien + Begleitdatei):**

1. `config/ai-providers.yaml` — IC-1: Profil `antigravity` setzt `agent-transform.tool-name-map`
   (8 effektive Schlüssel inkl. `Grep: null`-Unset; `Write→write_file`, `Edit→edit_file`,
   `TodoWrite→manage_task`, `WebSearch→search_web`, `AskUserQuestion→ask_question`,
   `Agent→invoke_subagent`), neue `tool-allowlist` (10 Namen), Kommentar `:336-340` auf
   Registry-Probe-Messstand umgestellt. Keine Änderung am Block-Default (`:450-491`) oder
   `gemini-cli` (`:232-315`).
2. `tests/test_gemini_surface_1416.py` — IC-5: Pin-Inversion `:171-175` und `:178-181`;
   übrige Tests unverändert lassen.
3. `tests/test_ask_user_provider_transform.py` — IC-5: Pin-Inversion `:167-180`
   (`AskUserQuestion` → `ask_question`, `AskUserQuestion` nicht mehr im Render); übrige Tests
   unverändert lassen.
4. `tests/test_antigravity_tool_vocabulary_1577.py` **neu** — IC-2/IC-3/IC-7/AC-1..AC-10:
   Token-Matrix (11 Tokens, Kategorie/Ziel), Allowlist-Inhalt und Listenform, effektive 8er-Map,
   Render der Antigravity-Variante in `tmp_path` (developer + orchestrator), native Tools im Render
   (`invoke_subagent`, `send_message`, `define_subagent`), Negativprobe Allowlist ohne
   `invoke_subagent`, YAML-Parse-Zählung (99/559/11), Grep-Guard gegen Provider-Name-Branches in
   den berührten Config-Daten (Scripts unverändert).

**Explizit unverändert/gültig:** `tests/test_transform_contracts.py:236-241` (Pass-Through-Pin im
Default-Render bleibt grün). **Begleitdatei:** `docs/INDEX.md` (je eine Zeile für Spec und Plan).

**Generierte Artefakte getrennt gezählt:**

- **Goldens: 0** im empfohlenen Profil-Split (keine Änderung an `tests/fixtures/**`).
- **Generierte Agenten:** 0 eingecheckte Render-Dateien im Framework-Repo (`.gemini/agents`,
  `.agents/agents` sind nicht eingecheckt); Test-Renders landen ausschließlich in `tmp_path`.
- **Nur in verworfener Variante A2:** 1 Golden
  (`tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md`) + ggf.
  `baseline-*`-Neupin — nicht Teil dieser Spec.

## Acceptance Criteria

Jedes AC nennt die ICs, die es beobachtet. Alle Prüfungen laufen ohne Netz; Render-Tests nur in
`tmp_path` (wie `tests/test_gemini_surface_1416.py:20`).

1. **AC-1 (IC-1, IC-2, IC-3 — kein Claude-Token im Antigravity-Render):** *Given* ein
   `tmp_path`-Projekt mit `ai-providers: [Gemini]` und
   `provider-options.Gemini.surface-profile: antigravity`, *when* `sync.py --init` läuft, *then*
   enthält die `tools:`-Liste jedes gerenderten Agenten unter `.agents/agents/*.md` kein Token aus
   `{Read, Write, Edit, Bash, TodoWrite, WebSearch, AskUserQuestion, Agent, Grep, Glob, WebFetch}`
   und nur Namen aus der 10er-Allowlist (IC-1); `Read` erscheint als `view_file`, `Write` als
   `write_file`, `Edit` als `edit_file`, `Bash` als `run_command`, `TodoWrite` als `manage_task`,
   `WebSearch` als `search_web`, `AskUserQuestion` als `ask_question`; `Grep`, `Glob` und `WebFetch`
   fehlen im Render vollständig; kein deprecated Name (`grep_search`, `read_url_content`,
   `multi_replace_file_content`, `list_dir`, `find_by_name`, `notebook_edit`, `ask_permission`)
   kommt vor. `orchestrator.md` enthält `invoke_subagent`, `send_message`, `manage_task`,
   `ask_question`; `developer.md` enthält `run_command`, `view_file`, `write_file`, `edit_file`,
   `manage_task` und weder `Grep` noch `Glob` noch `replace_file_content`. Prüfung:
   `python3 -m pytest tests/test_antigravity_tool_vocabulary_1577.py -q`.
2. **AC-2 (IC-1, IC-2 — Config-Vertrag):** *Given* `config/ai-providers.yaml` mit gewähltem Profil
   `antigravity`, *when* die effektive `agent-transform` gemergt wird, *then* ist die
   `tool-name-map` exakt `{Read: view_file, Write: write_file, Edit: edit_file, Bash: run_command,
   TodoWrite: manage_task, WebSearch: search_web, AskUserQuestion: ask_question,
   Agent: invoke_subagent}` (8 Schlüssel; `Grep` ist durch `Grep: null` nicht enthalten) und
   `tool-allowlist` ist eine Liste mit exakt den 10 Namen `{view_file, write_file, edit_file,
   run_command, manage_task, search_web, ask_question, invoke_subagent, send_message,
   define_subagent}`; kein deprecated Name, kein Wildcard, kein `mcp_*`; die Block-Default-Map hat
   weiterhin exakt 4 Einträge. Prüfung: neue Testdatei + bestehender
   `test_provider_config_contracts.py:307-311` bleibt grün.
3. **AC-3 (IC-3 — Drop-Semantik per Reuse, kein neuer Code):** *Given* ein synthetischer Transform
   mit Allowlist und den Tokens `["Glob", "view_file", "WebFetch", "view_file"]`, *when* der
   Tools-Schritt läuft, *then* ist die Ausgabe `["view_file", "view_file"]` (Reihenfolge und
   Duplikate erhalten), für jeden Drop existiert genau eine Sync-Note mit
   `"has no surface mapping (tool-allowlist)"`, und `scripts/lib/provider_transform.py`,
   `scripts/lib/surface_view.py`, `scripts/lib/consistency/surface_tool_names.py` sind im Diff
   unverändert. Prüfung: bestehender `test_apply_tool_allowlist_drops_unmapped` +
   Render-Test in der neuen Datei.
4. **AC-4 (IC-4 — `surface-tool-unmapped` scharf):** *Given* `provider-options.Gemini.surface-profile:
   antigravity`, *when* `--validate` auf einem frischen Render läuft, *then* sind 0 Findings
   `surface-tool-unmapped` vorhanden (Bestand grün, auch
   `test_real_registry_profiles_are_consistent`). *When* in ein gerendertes
   `.agents/agents/developer.md` manuell `- Glob` unter `tools:` eingefügt wird, *then*
   meldet `--validate` genau ein Finding `surface-tool-unmapped` (Severity ERROR, Datei
   `.agents/agents/developer.md`) und beendet mit rc ≠ 0. *When* in einer Testkopie der Config ein
   Map-Wert nicht in der Allowlist steht, *then* entsteht ein ERROR-Finding auf
   `config/ai-providers.yaml`.
5. **AC-5 (IC-5 — Pin-Inversionen belegt):** *Given* der fertige Diff, *when*
   `tests/test_gemini_surface_1416.py` läuft, *then* prüft der invertierte Test, dass der Default
   weiterhin keine Allowlist hat und `antigravity` die 10er-Allowlist; der Marker-Test prüft die
   Messreferenz (`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`,
   2026-12-14) statt pauschaler UNVERIFIED-Behauptung, und alle übrigen Tests (`:164-168`,
   `:184-189`, `:205-222`, `:225-235`, `:287-312`) bleiben grün. *Given* der fertige Diff, *when*
   `tests/test_ask_user_provider_transform.py` läuft, *then* enthält der Antigravity-Render
   `ask_question` statt `AskUserQuestion` und `ask_user_tool: true` bleibt. *Given* die alte
   Config (vor der Änderung), *then* schlagen die invertierten Pins fehl (Red-before belegt im Plan).
   `tests/test_transform_contracts.py:236-241` bleibt unverändert grün; der neue Antigravity-Pin
   (kein Pass-Through von `Glob`, Drop im Render) liegt in der neuen Testdatei.
6. **AC-6 (IC-6 — Golden-/Rebaseline-Vertrag):** *Given* der Gesamt-Diff, *when*
   `git diff --stat -- tests/fixtures/topology-golden tests/fixtures/slimming-golden
   tests/fixtures/compact-golden` läuft, *then* ist die Ausgabe leer;
   `orchestrator.unset-derived-subagent.gemini.md:5-8` bleibt byte-identisch. *Given* eine
   Abweichung (nur zulässig, falls D1 verworfen und Block-Default gewählt würde), *then* muss das
   Golden über `render_orchestrator` regeneriert und mit datiertem Grund im Rebaseline-Log
   (`tests/fixtures/topology-golden/README.md`) sowie Docstring belegt sein; Handedit ist
   unzulässig.
7. **AC-7 (IC-7 — native Injektion bleibt erhalten):** *Given* `provider-options.Gemini.surface-profile:
   antigravity`, *when* die primäre Rolle (`orchestrator`) gerendert wird, *then* enthält deren
   `tools:`-Liste weiterhin `invoke_subagent` und `send_message` (neben den gemappten
   Template-Tools). *When* ein Konfigurations-Test die Allowlist gegen die nativen Capabilities
   (`native_agent_tools` ∪ `worker_control_tools` ∪ `dispatch_tool` bei `native-dispatch-tool:
   inject`) prüft, *then* ist die Teilmengen-Invariante erfüllt. *Negativprobe:* Wird
   `invoke_subagent` aus einer Testkopie der Allowlist entfernt, *then* schlägt der
   Konfigurations-Test fehl (rot) — obwohl `surface-tool-unmapped` allein den stillen Drop nicht
   meldet.
8. **AC-8 (IC-6, IC-1, IC-5 — Gemini-CLI-Default unbeeinflusst):** *Given* ein Projekt ohne
   `surface-profile`, *when* `sync.py --init` läuft, *then* ist der Gemini-Default-Render
   byte-identisch zu vorher: `test_render_default_tools_unchanged` ist grün (`TodoWrite` im
   Default-Render vorhanden), Block-Map-Pin `test_provider_config_contracts.py:311` ist grün,
   `surface-tool-unmapped` findet im Default keine Allowlist (keine Findings). Prüfung:
   `tests/test_gemini_surface_1416.py`, `tests/test_transform_contracts.py`,
   `tests/test_provider_config_contracts.py`.
9. **AC-9 (IC-3 — Provider-Agnostik):** *Given* der Diff, *when* die geänderten/neuen
   Python-Dateien und die geänderte Config auf Namensverzweigungen geprüft werden, *then* enthält
   `scripts/lib/**` keinen neuen `if provider ==`-Zweig und keine Profilnamen-Literale; die
   Wirkung entsteht ausschließlich aus Config-Daten. Prüfung: Grep-Guard im neuen Test (Muster
   wie `test_surface_tool_module_has_no_provider_names` `:238-242`).
10. **AC-10 (IC-2 — YAML-Zähl-Invariante):** *Given* `agents/1-generic/*.md` @ `13ec611c`,
    *when* der Bestand per YAML-Parse (nicht Grep) erhoben wird, *then* liefert die Erhebung
    **99** Rollen mit `tools:`-Block, **559** Einträge und **11** distinct Tokens mit den Counts
    Read 99, Glob 89, Grep 87, TodoWrite 74, Write 66, Bash 66, Edit 45, WebFetch 20, WebSearch 8,
    Agent 4, AskUserQuestion 1; die 23 unindentierten vs. 76 eingerückten `tools:`-Listen werden
    korrekt mitgezählt. Prüfung: Bestandstest in der neuen Datei (parse-basiert).

## Offene Fragen + Risiken

### Offene Fragen

**Geklärt durch Registry-Probe (`agy 1.5.30`, 2026-12-14; Evidenz
`docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`):**

| ID | Frage | Messergebnis / Klärung | Entscheidung in dieser Spec |
|---|---|---|---|
| **OQ-1** | Ersatzname für `WebFetch` (20 Rollen)? | `web_fetch`, `fetch_url`, `open_browser_url` abgelehnt (Exit 3); `read_url_content` akzeptiert, aber deprecated/wirkungslos ⇒ kein effektiver Name | **KLÄRUNG:** Allowlist-Drop, kein Mapping; Web-Abruf nur über `run_command` |
| **OQ-2** | Ersatzname für `WebSearch` (8 Rollen)? | `search_web` akzeptiert, nicht deprecated; `web_search` abgelehnt | **KLÄRUNG:** Map `WebSearch → search_web` |
| **OQ-3** | Nativer Ask-Name für `AskUserQuestion` (1 Rolle)? | `ask_question` akzeptiert, nicht deprecated; `ask_user`/`ask_user_question` abgelehnt | **KLÄRUNG:** Map `AskUserQuestion → ask_question`; `ask_user_tool: true` bleibt |
| **OQ-4** | `Agent` (4 Rollen) auf `invoke_subagent` mappen? | `invoke_subagent` akzeptiert, nicht deprecated; Claude-Token `Agent` Exit 3 | **KLÄRUNG:** Map `Agent → invoke_subagent`; im Filter-Modus greift `gemini-silent` vor der Map (IC-2), primäre Rolle erhält `invoke_subagent` nativ |
| **OQ-5** | Ist `manage_task` akzeptiert (Ersatz für `TodoWrite`, 74 Rollen)? | `manage_task` akzeptiert, nicht deprecated | **KLÄRUNG:** Map `TodoWrite → manage_task`; Todo-Tracking bleibt |
| **OQ-6** | `Read → view_file` oder `read_file`? | Beide akzeptiert, nicht deprecated; Block-Map nutzt `view_file` | **KLÄRUNG:** `view_file` bleibt; `read_file` wird nicht Map-Ziel und nicht in der Allowlist geführt |
| **OQ-7** | Sind die nativ injizierten Tools `invoke_subagent`, `send_message`, `define_subagent` akzeptiert? | Alle drei akzeptiert, nicht deprecated | **KLÄRUNG:** alle drei in der Allowlist (IC-7); kein Runtime-Restrisiko |

**Weiter offen:**

| ID | Frage | Warum noch offen | Default in dieser Spec | fällig vor |
|---|---|---|---|---|
| **OQ-8** | G4-2: Block-Default mappt Antigravity-Namen auf der Default-Gemini-CLI-Oberfläche (`provider-capabilities.yaml:823`) | Profil-Split berührt den Default nicht; eine Bereinigung wäre ein Default-Verhalten-/Golden-Wechsel (OF-1 = B) | Offen lassen; nicht Teil von #1577 | nach #1411/#860 |
| **OQ-9** | Soll `surface-tool-unmapped` zusätzlich im `scripts/consistency-check.py` laufen (Runner-Split wie #885)? | Heute nur im `--validate`-Pfad (`cli_commands.py:2077-2080`); Runner-Parität ist eigener Umbau | Nein; nur `--validate` | separates Issue |
| **OQ-10** | Duplikate in `tools:` nach Mapping? | Eingeordnet: Map ist jetzt 1:1 (kein Many-to-One); `_with_native_tools` dedupliziert native Anhänge (`provider_transform.py:167-172`); ein Dedupe-Vertrag für künftige Maps bleibt bestehen | Kein Dedupe-Code in #1577; bestehender Vertrag `provider_transform.py:268-269` bleibt unberührt | Folgeprobe, falls künftig Many-to-One |

### Risiken

- **R1 — Native Namen (geklärt):** `invoke_subagent`/`send_message`/`define_subagent` sind durch
  die Registry-Probe als akzeptiert und nicht deprecated belegt (OQ-7); kein Runtime-Restrisiko mehr.
- **R2 — Stiller Verlust nativer Tools:** Eine zu enge Allowlist entfernt injizierte Tools nach
  `:990/:999/:1004` ohne Finding. Minderung: IC-7, AC-7 mit Negativprobe und Konfigurations-Test.
- **R3 — Funktionsverluste durch Drops:** `Grep` (87 Rollen) und `Glob` (89 Rollen) verlieren das
  dedizierte Such-/Glob-Werkzeug im Antigravity-Render, `WebFetch` (20 Rollen) den Web-Abruf;
  Suche/Abruf nur über `run_command`, sofern die Rolle `Bash` deklariert. TodoWrite (`manage_task`),
  WebSearch (`search_web`) und AskUserQuestion (`ask_question`) bleiben funktional erhalten.
  Minderung: offen benannt (IC-2, OQ-1 bis OQ-5); keine stillen Erfindungen.
- **R4 — Duplikate in `tools:`** sind durch das 1:1-Mapping weitgehend entschärft (OQ-10
  eingeordnet); native Injektion dedupliziert (`_with_native_tools`). Vertrag bleibt unberührt.
- **R5 — Default-Projekte ohne Profilwahl:** Sie bleiben beim gemischten Default (G4-2) und laden
  auf Antigravity weiterhin nicht; die Korrektur greift nur mit
  `provider-options.Gemini.surface-profile: antigravity`. Minderung: bewusste Entscheidung D1/N2,
  OQ-8; Nutzerkommunikation im Plan.
- **R6 — Gedroppte Tokens erzeugen kein Finding:** `surface-tool-unmapped` prüft nur die gerenderten
  Dateien; ein per Allowlist entferntes Template-Token verschwindet spurlos (bis auf Sync-Note).
  Minderung: Token-Matrix als Config-Test (AC-2/AC-10) und OQ-9 getrennt führen.

## Anhang A — Belegtabelle

### A.1 Gemessene Token-Zählung (`agents/1-generic/*.md` @ `13ec611c`, YAML-Parse)

| Token | Count |
|---|---:|
| Read | 99 |
| Glob | 89 |
| Grep | 87 |
| TodoWrite | 74 |
| Write | 66 |
| Bash | 66 |
| Edit | 45 |
| WebFetch | 20 |
| WebSearch | 8 |
| Agent | 4 |
| AskUserQuestion | 1 |
| **Summe** | **559** (11 distinct, 99 Rollen mit `tools:`) |

**Korrektur gegenüber der ersten Grep-Zählung:** 23 Rollen führen `tools:` als unindentierte Liste
(`- Read`), 76 als 2-Space-Liste; ein Grep auf `^  - ` zählt 76 statt 99. Ein künftiger Grep-Check
auf `tools:` wäre falsch; Zählung muss YAML-parsen (AC-10).

**Weitere Quellen (aus Exploration, in dieser Session nicht neu geparst):**
`agents/2-platform`: Bash 14, Read 14, Glob 14, Grep 14, TodoWrite 14, Write 13, Edit 13,
WebFetch 7, WebSearch 1, Agent 1; 4 `hacs-*` erben per `extends:` ohne eigenes `tools:`.
`agents/0-external/_skill-wrapper.md`: Read/Bash/Glob/Grep. Ohne `tools:`:
`agents/1-generic/_README.md`, `agents/1-generic/_wf-orchestrator-reference.md`.

### A.2 Gemessene Runtime-Lage (`agy 1.5.30`, Evidenz D-2)

| Befund | Beleg |
|---|---|
| Registry akzeptiert `run_command`, `view_file`, `replace_file_content`, `grep_search`, `read_file` (Exit 0) | Evidenz `docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md:47` |
| `Edit`, `Glob`, `TodoWrite` ⇒ Exit 3, „unknown component: tool … not found in registry" | Evidenz `:24`, `:47-48` |
| `agy --agent developer` ⇒ Exit 3; `probe-edit` ⇒ Exit 3; `probe-readfile` ⇒ Exit 0 | Evidenz `:48`, `:81-84` |
| Generierter `developer.md`-Stand | `tools: [run_command, view_file, replace_file_content, Edit, Glob, grep_search, TodoWrite]` (Evidenz `:46`) |
| Feldbeobachtete AGY-Namen im Adapter | `hooks/1-generic/antigravity-json-adapter.sh:144-153` (`run_command`, `write_to_file`, `replace_file_content`, `multi_replace_file_content`, `read_file`, `view_file`, `list_dir`, `manage_task`) |
| Nicht geprüft: `write_to_file`, `multi_replace_file_content`, `list_dir`, `manage_task`, `browser_*`, `invoke_subagent` | Evidenz `:104` |
| `run_command`-Ausführung auf Messhost durch Guard blockiert | Evidenz `:107` |

### A.3 Mechanik-Anker (Datei:Zeile, in dieser Session gelesen)

| Bereich | Anker | Befund |
|---|---|---|
| Block-Map | `config/ai-providers.yaml:486-490` | 4 Einträge: Read→view_file, Write→replace_file_content, Grep→grep_search, Bash→run_command |
| Block-Tools-Format | `config/ai-providers.yaml:483` | `tools-format: filter` |
| `gemini-cli`-Profil | `config/ai-providers.yaml:232-315` | Map `:288-301`, Allowlist `:302-315` |
| `antigravity`-Profil | `config/ai-providers.yaml:316-349` | `dispatch_tool: invoke_subagent` `:329`; `bash_tool_name`/`terminal_tool` `:334-335`; Kommentar `:336-340`; `agent-transform` `:341-349`; `native-dispatch-tool: inject` `:342`; `antigravity-frontmatter` `:347`; Map nur `Bash: run_command` `:348-349` |
| Profil-Merge | `scripts/lib/surface_view.py:109-123`, `:143-166` | `merge_profile_override` rekursiv; `None` unset; `apply_surface_profiles` |
| Allowlist-Funktion | `scripts/lib/surface_view.py:357-379` | `TOOL_ALLOWLIST_KEY = "tool-allowlist"`; `apply_tool_allowlist`; Präfix `*`; Reihenfolge |
| Dispatch-View | `scripts/lib/surface_view.py:201-231` | `dispatch_tool` aus Profil `:222-224`; `native-dispatch-tool` aus Transform |
| Map/Pass-Through | `scripts/lib/provider_transform.py:264-276` | unbekannter Name bleibt (`:274`) |
| Native-Injektion | `scripts/lib/provider_transform.py:159-173`, `:192-213`, `:966-978` | `_with_native_tools`; worker control + dispatch vor Validierung |
| Whitelist | `scripts/lib/provider_transform.py:46-83` | `filter`-Modus filtert; silent = INFO; unbekannt = WARNING |
| Tools-Schritt | `scripts/lib/provider_transform.py:952-1009` | keep `:983-992`, filter `:993-1001`, map `:1002-1007`; Allowlist nach Injektion `:990/:999/:1004` |
| Drop-Note | `scripts/lib/provider_transform.py:176-189` | `_surface_allowed_tools` loggt jeden Drop |
| Ask-User | `scripts/lib/provider_transform.py:964-965`, `:1011-1017`; `config/provider-capabilities.yaml:747`; `config/provider-tools.yaml:54` | `ask_user_tool: true`; Token bleibt, Allowlist entscheidet |
| Check | `scripts/lib/consistency/surface_tool_names.py:39`, `:49-75`, `:89-106`, `:109-137` | ID `surface-tool-unmapped`; Config + Render; nur mit Allowlist |
| Check-Registrierung | `scripts/lib/cli_commands.py:2077-2080` | nur `--validate`; `scripts/consistency-check.py` hat 0 Treffer |
| Capabilities | `config/provider-capabilities.yaml:767-768`, `:799`, `:822-824` | `native_agent_tools`; `worker_control_tools`; `subagent_allowlist_required: false`; G4-1/G4-2/G4-3-Notizen |
| Whitelist Gemini | `config/provider-tools.yaml:39-54`, `:56-63` | `Edit`/`Glob`/`TodoWrite` `:48/:49/:51`; `send_message` `:52`; `invoke_subagent` `:53`; `AskUserQuestion` `:54`; `gemini-silent` `Agent`/`Task`/`mcp__*` |
| Templates | `agents/1-generic/developer.md:10-17`; `agents/1-generic/orchestrator.md:7-12` | Developer-Tools; Orchestrator `[TodoWrite, Agent, Read, Write, AskUserQuestion]` |

### A.4 Pin-Anker (Tests)

| Test | Datei:Zeile | Heutige Aussage |
|---|---|---|
| CLI-Map | `tests/test_gemini_surface_1416.py:164-168` | `gemini-cli`-Map == `_CLI_MAP`, Werte ⊆ Allowlist |
| Abwesenheit | `tests/test_gemini_surface_1416.py:171-175` | Default und `antigravity` ohne Allowlist |
| UNVERIFIED | `tests/test_gemini_surface_1416.py:178-181` | Antigravity-Block enthält `UNVERIFIED`, `#860`, `AC-1416-6` |
| Allowlist-Drop | `tests/test_gemini_surface_1416.py:184-189` | `apply_tool_allowlist`-Semantik |
| Check-Findings | `tests/test_gemini_surface_1416.py:205-222`, `:225-235` | Render-/Config-Finding; Skip ohne Allowlist |
| Registry-Konsistenz | `tests/test_gemini_surface_1416.py:231-235` | alle Profile konsistent |
| Render/validate CLI | `tests/test_gemini_surface_1416.py:280-312` | Default unverändert; CLI-Render ⊆ Allowlist; validate ERROR |
| Default-Map/G2 | `tests/test_transform_contracts.py:222-233` | `view_file`, `run_command`, `grep_search`, `replace_file_content` |
| Pass-Through | `tests/test_transform_contracts.py:236-241` | unmapped `Glob` bleibt im Default |
| Block-Map-Pin | `tests/test_provider_config_contracts.py:54-61`, `:307-311` | Block-Map exakt 4 Einträge |
| Golden | `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` | `- TodoWrite`, `- view_file`, `- replace_file_content` |
| Golden-Vergleich | `tests/test_orchestrator_topology_effective_flags.py:599-626`, `:632-662` | Body-Identität; Frontmatter-Delta nur Release-Pins |
| Golden-Generator | `tests/fixtures/topology-golden/README.md:93-153` | Generierung nur über `render_orchestrator`; Rebaseline-Log |
| Ask-User-Pin | `tests/test_ask_user_provider_transform.py:167-180` | `AskUserQuestion` im Antigravity-Render, `ask_user` fehlt |

### A.5 Registry-Probe `agy 1.5.30` (2026-12-14)

Evidenz: `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md`; Rohbelege
`.tmp/evidence/1577-registry-probe/INDEX.md`.

| Befund | Beleg |
|---|---|
| Host `perfsandbox`, `agy 1.5.30`, sha256 `54665b3dac7445b08a0c2807e6db12de03ff5872e3d3adb59f8a0a8b1ead9c78`; 0 LLM-Turns verbraucht | Evidenzbericht, Kopf |
| Sentinel-Methode: Agent mit `tools: [__bogus_sentinel__, <kandidaten…>]` endet immer Exit 3 vor jedem Modellrequest; Fehlermeldung listet **alle** unbekannten Namen; nicht gelistete Namen sind akzeptiert; `registry.go:34` warnt bei akzeptierten, aber deprecated Namen | Evidenzbericht, Methode |
| Effektiv akzeptiert (nicht deprecated): `view_file`, `read_file`, `write_file`, `edit_file`, `write_to_file`, `replace_file_content`, `run_command`, `manage_task`, `manage_subagents`, `invoke_subagent`, `send_message`, `define_subagent`, `search_web`, `ask_question`, `webview_browser`, `desktop`, `schedule`, `run_workflow`, `generate_image`, `finish`, `ask_custom_permission`, `send_command_input`, `command_status` | Evidenzbericht, Ergebnisliste |
| Akzeptiert, aber deprecated/wirkungslos: `grep_search`, `read_url_content`, `multi_replace_file_content`, `list_dir`, `find_by_name`, `notebook_edit`, `ask_permission` | Evidenzbericht, Ergebnisliste |
| Abgelehnt (Exit 3): `web_fetch`, `web_search`, `fetch_url`, `open_browser_url`, `ask_user`, `ask_user_question`, `ask_followup_question`, `code_search`, `search_files`, `glob_files`, `bash`, `shell`, `terminal`, `find`, `grep`, `sed`, … sowie alle Claude-Tokens (`Read`, `Write`, `Edit`, `Glob`, `Grep`, `Bash`, `TodoWrite`, `AskUserQuestion`, `WebFetch`, `WebSearch`, `Agent`) | Evidenzbericht, Ergebnisliste |
| Gesamtliste nicht per CLI enumerierbar (`agy --help`, `help agent`, `agents --help`, `models`, `usage`: Exit 0, keine Tool-Liste) | Evidenzbericht, Methode |
| User-Entscheidung 2026-12-14: Read→`view_file`, Write→`write_file`, Edit→`edit_file`, Bash→`run_command`, TodoWrite→`manage_task`, WebSearch→`search_web`, AskUserQuestion→`ask_question`, Agent→`invoke_subagent`; Grep/Glob/WebFetch→Allowlist-Drop | Aufgabenkontext/Rev. 2 |

## Anhang B — Trace

| Feld | Wert |
|---|---|
| Spec-ID | `SPEC-antigravity-tool-vocabulary-1577` |
| Issue | #1577 (`fix(antigravity): translate Edit/Glob/TodoWrite so agy stops rejecting rendered frontmatter`) |
| Evidenz | `docs/analysis/evidence/2026-12-14-antigravity-tool-registry-probe.md` (Registry-Probe `agy 1.5.30`, Sentinel-Methode; Rohbelege `.tmp/evidence/1577-registry-probe/INDEX.md`); `docs/analysis/evidence/2026-12-14-runtime-antigravity-gates.md` — D-2 (`:44-49`) |
| Verwandte Tickets | #860 (Antigravity-Runtime-Probe), #1432 (Oberflächen-Gates), #1416 (Gemini-Surface-Vokabular/Allowlist), #1395 (Dispatch-Tool-Injektion), #1171 (Shell-Tool-Name), #1113 (Ask-User-Token), #885 (Runner-Split, nur als OQ-9 referenziert) |
| Konfigurationsanker | `config/ai-providers.yaml:316-349`, `:486-490`; `config/provider-capabilities.yaml:747`, `:767-768`, `:799`, `:822-824`; `config/provider-tools.yaml:39-63` |
| Mechanikanker | `scripts/lib/provider_transform.py:176-189`, `:264-276`, `:952-1009`; `scripts/lib/surface_view.py:109-123`, `:201-231`, `:357-379`; `scripts/lib/consistency/surface_tool_names.py:39-137`; `scripts/lib/cli_commands.py:2077-2080` |
| Testanker | `tests/test_gemini_surface_1416.py`; `tests/test_ask_user_provider_transform.py:167-180`; `tests/test_transform_contracts.py:222-241`; `tests/test_provider_config_contracts.py:54-61`, `:307-311`; `tests/fixtures/topology-golden/orchestrator.unset-derived-subagent.gemini.md:5-8` |
| Entscheidungen | D1 (Profil-only), D2 (Grep/Glob-Drop), D3 (`TodoWrite→manage_task`), D4 (WebSearch/Agent/AskUserQuestion gemappt, WebFetch-Drop), D5 (Allowlist = 8 Map-Ziele ∪ 3 native = 10), D6 (Reuse, kein Code), D7 (kein Golden-Rebaseline), D8 (Registry-Probe `agy 1.5.30`) |
| Offene Fragen | OQ-1..OQ-7 geklärt (Registry-Probe); offen: OQ-8 (G4-2), OQ-9 (Runner-Split), OQ-10 (eingeordnet, kein Many-to-One mehr) |
