# Viz Event Source (`viz.event_source`) — Spec

> Status: APPROVED (2026-12-07)
> **Rev. 1.6 (2026-12-07):** Anzeige-Regel an die Umsetzung angepasst — Badge
> schlüsselt `degraded` zuerst, dann `effective || configured`; `effective: none` bei
> `reason: viz-mode-inactive` rendert die `none`-Zeile (Wahrheit statt "hook"),
> `reason` selbst bleibt bewusst ungerendert.
> **Rev. 1.5 (2026-12-07):** Zweite Code-Review-Runde eingearbeitet —
> `hook_drift`-Konsistenzprüfung muss dieselbe Regel nutzen wie `sync_hooks`
> (sonst falsches `--validate`-ERROR, neue AC-1479.6(b)); `hook_deployed` ist
> Capability-Wahrheit inkl. `viz.mode`; AC-1479.7d auf Verhalten statt auf
> Log-Text eingefroren; AC-1479.3 nennt die zweite gewollte Verhaltensänderung
> (`mode: off|static` + explizites `hooks.viz-log.enabled: true`).
> **Rev. 1.4 (2026-12-07):** PR-1-Code-Review eingearbeitet — `viz.mode` nicht
> `dynamic|full` ergibt jetzt `effective: none` mit `reason: viz-mode-inactive`
> (vorher meldete `hook`/nicht-degraded eine Schreibfähigkeit, die es nicht gibt);
> AC-1479.12 auf "mindestens eine Fehlerzeile" präzisiert (die vorgelagerte
> Schema-Warnung darf zusätzlich erscheinen); AC-1479.7d hält fest, dass die
> D5-Widerspruchswarnung in `--check` unterdrückt wird.
> **Rev. 1.3 (2026-12-07):** Freigabe eingearbeitet — Q-A entschieden (Kommentar in
> `viz-log.sh:9-11` wird in PR-1 korrigiert, dafür bewegen sich genau **2**
> Baseline-Einträge), Q-C = nein, Q-D = ja, Q-B = wie D7. AC-1479.3 angepasst.
> **Rev. 1.2 (2026-12-07):** Review-Runde 2 eingearbeitet — 1 Major (der
> `/api/state`-Vertrag steht in `docs/api/viz-api.md:21-60`, nicht in
> `admin-ui-reference.md`), 3 Minor (Writer-Seam nach Stage 11 statt Stage 6,
> `--check`-Zusage qualifiziert, Vorbedingung der #752-Negativ-Assertion),
> 3 Info (Append-Matcher, `_SKIP_RE`-Tempus, `--validate-config-only`).
> **Rev. 1.1 (2026-12-07):** Review-Runde 1 eingearbeitet — 1 Blocker (zweiter
> automatischer Schreiber im Admin-Server), 6 Major (reduzierbare
> `degraded`-Ursache, Writer-Seam vs. `--check`/`--validate`, `--dry-run`-Semantik,
> Dateierzeugung in viz-freien Projekten, fehlendes `agent_meta_root`,
> UI-Rückkehrpfad), 9 Minor, 2 Info.
> **Rev. 1.0 (2026-12-07):** Ersterstellung; drei bindende Nutzer-Entscheidungen
> (D1 Config-Key, D2 `mcp` = best-effort, D3 "eingeschränkt" nur bei belegbarer
> Nichtverfügbarkeit) eingearbeitet.
> **Issue:** #1479 — Teil 2 von #1272 (Teil 1 = Origin/Host-Guard, gemerged:
> `scripts/viz-logger.py:485-547`, Spec `docs/specs/2026-12-06-viz-origin-guard-spec.md`).
> **spec-id:** `SPEC-viz-event-source-2026-12-07`
> **Basis:** `main` @ `6111eac848ea9897edd3633c0ff8cc562d93c104`.
> **Ablage:** `docs/specs/2026-12-07-viz-event-source-spec.md` (Dateiname matcht
> `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:60`).
> **Batch:** 2026-12-07, 2 PRs (Split im Abschnitt "PR-Split").
> **Klassifikation:** L / **Bounded** (Begründung im Abschnitt "Klassifikation").

## Problem

Der Viz-Event-Strom wird im **Agenten-Pfad** von genau einem Schreiber gespeist:
dem `viz-log`-Hook. Für 7 von 9 Providern wird dieser Hook nie registriert; es gibt
keinen Fallback und keinen sichtbaren Hinweis. Das Dashboard zeigt dann ein leeres
Bild und nennt keine Ursache. (Einziger weiterer automatischer Schreiber ist der
Admin-Server-Watcher mit abweichendem Schema, P1 — bestehender #1267-Fall, hier nicht
angefasst.)

| # | Befund | Stelle (verifiziert @ `6111eac`) |
|---|---|---|
| P1 | Der Hook ist der einzige automatische Schreiber **im Agenten-Pfad**: festes Event `tool_call`, direktes Append nach `.meta-viz/events.jsonl`, fail-open. Daneben existiert genau ein weiterer automatischer Schreiber — der Admin-Server-`ConfigWatcher` (nur im Admin-Prozess, **anderes** Schema ohne `event`-Key) | `hooks/1-generic/viz-log.sh:4`, `hooks/1-generic/lib/hook_gate_viz_log.py:28-34`, `:42-46`, `:47-48`; `scripts/admin-server.py:2089`, `:2146-2159` |
| P2 | Registrierung setzt ein verifiziertes `hook_protocol` voraus; die Menge enthält nur `claude-code-json` und `antigravity-hooks-json` | `scripts/lib/hooks.py:580-585`, `scripts/lib/providers.py:1131`, `:1141-1150` |
| P3 | In `config/provider-capabilities.yaml` haben 7 von 9 Providern `hooks: false`; nur Claude (`:152`) und Gemini (`:312`) haben `true` | `config/provider-capabilities.yaml:152`, `:224`, `:312`, `:411`, `:476`, `:549`, `:636`, `:713`, `:786` |
| P4 | Registrierung ist zusätzlich an `viz.enabled is true` **und** `viz.mode in ("dynamic","full")` gekoppelt — ohne `provider ==`-Zweig | `scripts/lib/hooks.py:600-605`, `:692-698` |
| P5 | Es gibt **keinen** Config-Key: `viz_event_source`/`event_source` kommt in `scripts/`, `config/`, `hooks/` nicht vor. Der einzige alternative Pfad ist modellgetrieben: MCP-Tool `log_viz_event` bzw. CLI | `scripts/viz-logger.py:218-223`, `:690`, `scripts/lib/viz.py:753-799` |
| P6 | Fehlt die Event-Datei, liefert `read_events()` leer; `/api/state` schreibt den Hinweis nur ins **Server-Log**; die UI kennt keinen Quell-Begriff | `scripts/lib/viz.py:574-582`, `scripts/viz-report.py:752-778` (`:775-776`), `:103-118`, `docs/ui/live-dashboard.html:291-295`, `:663-666` |
| P7 | Das `viz`-Objekt im Schema ist `additionalProperties: false` — ein neuer Key würde heute nur **gewarnt**, nicht abgelehnt (stderr, kein Abbruch) | `config/project-config.schema.json:2796-2870` (`:2868-2869`), `scripts/lib/config.py:959-988` |

Zusatzbefund (Doku-Drift, in PR-1/PR-2 mitkorrigiert): `docs/architecture/01-layer-model.md:85-96`
und `hooks/1-generic/viz-log.sh:9-11` behaupten, `viz-log.sh` werde bei
`mode: off/static` **nicht kopiert**, und nennen `viz_active = viz_mode in
("dynamic", "full")` mit dem Anker "Zeile ~230-247". Tatsächlich wird die Datei immer
kopiert und in `.agent-meta-managed` geführt (`scripts/lib/hooks.py:657`, `:734-735`);
nur die **Registrierung** ist bedingt (`:605`), und `viz_active` hängt zusätzlich an
`viz.enabled`. Der Zustand ist heute also "kopiert, nicht registriert" — nicht
"gelöscht".

## Ziel

1. **Ein Config-Key** `viz.event_source` mit genau drei Werten (`hook`, `mcp`,
   `none`) und dokumentiertem Default `hook`, im Schema als `enum` + `default`.
2. **`hook` ist verhaltens-identisch** zu heute: identische Hook-Registrierung,
   identisches Event-Schema, identischer Prompt-Block. Zwei gewollte, dokumentierte
   Abweichungen: (a) der korrigierte Kopfkommentar in
   `hooks/1-generic/viz-log.sh:9-11` (Q-A, freigegeben, **2** Baseline-Einträge);
   (b) die Vorrang-Tabelle schlägt ab jetzt auch die Kombination `mode: off|static`
   bzw. `viz.enabled: false` **plus** explizites `hooks.viz-log.enabled: true`
   (HEAD registrierte dort über den `resolve_hook_enabled`-Fallback).
3. **`mcp`** erzeugt und bewirbt Events **ohne** Hook-Registrierung — ausschließlich
   über den MCP-/CLI-Pfad, und ist im Dashboard als **best-effort** markiert.
4. **`none`** schaltet beides ab und ist **explizit sichtbar** (Sync-Note + Dashboard),
   nicht still.
5. **Das Dashboard kennt seine Quelle**: `/api/state` liefert `source`, die UI zeigt
   ein Badge und nennt im Leerzustand die Ursache; "eingeschränkt" nur bei
   **belegbarer** Nichtverfügbarkeit.
6. **`--validate` ist hart** bei ungültigem Wert (Exit 1), nicht nur stderr-Warnung.
7. **Provider-agnostisch**: keine `if provider == ...`-Zweige; die Verfügbarkeit
   kommt aus `provider_hooks_supported()` (`scripts/lib/providers.py:1141-1150`)
   bzw. aus dem tatsächlich deployten Hook-Set.

## Nicht-Ziele

- **Keine neue Append-Stelle an `events.jsonl`.** Es gibt heute vier Schreiber: den
  Hook, `lib/viz.write_event`, `viz_logger.write_event_safe` und den
  Admin-Server-`ConfigWatcher` (`scripts/admin-server.py:2146-2159`, eigenes Schema).
  #1267 (Writer-Vereinheitlichung) bleibt offen; diese Spec fügt **keine fünfte**
  Stelle hinzu und fasst keine der vier an. Die aufgelöste Quelle ist ein
  Status-Artefakt, kein Event.
- **Keine Vereinheitlichung** der Writer und keine Änderung ihres Event-Schemas.
- **Kein automatischer Fallback** `hook -> mcp` bei fehlender Hook-Unterstützung.
  Der konfigurierte Wert bleibt der konfigurierte Wert; die Nichtverfügbarkeit wird
  gemeldet, nicht still umgeschaltet (D3).
- **Kein Hard-Enforcement** von `mcp`: kein Gate, kein `--validate`-ERROR, wenn das
  Modell `log_viz_event` nicht aufruft (D2).
- **Kein Staleness-/Timeout-Kriterium** für "eingeschränkt" (D3: nur belegbare
  Nichtverfügbarkeit, kein "seit N Minuten keine Events").
- Keine Änderung an `viz.mode`-Semantik (das Schema führt `mode` weiter ohne `enum`,
  `config/project-config.schema.json:2805-2809`).
- **Keine Ausgabe-Änderung in `--check` bei gültiger Konfiguration**: der Writer wird
  in diesem Modus nicht aufgerufen (IC-11/AC-19, `scripts/lib/sync_pipeline.py:1914-1916`).
  Ausnahme ist die gewollte Ablehnung: ein **ungültiger** `event_source` erzeugt in
  `--check`/`--validate` genau eine Fehlerzeile und Exit 1 (AC-1479.12).
- Kein Anfassen von Origin-Guard, Bindeverhalten, Token/Auth oder des stdio-MCP-Pfads.
- Kein Rebaseline außer dem in AC-1479.3 / Q-A genannten Umfang.

## Semantik (Kern der Spec)

### Was `mcp` konkret bedeutet — entschieden

`mcp` = **der modell-/prompt-getriebene Schreibpfad**: das MCP-Tool `log_viz_event`
(stdio, `config/plugin-catalog.yaml:81-105`, `scripts/viz-logger.py:218-223`) mit dem
CLI-Fallback `python scripts/viz-logger.py --event ...` (`:687-712`), beworben durch
den Prompt-Block (`scripts/lib/viz.py:753-799`). Das ist durch das Issue festgelegt
und wird hier nicht neu bewertet.

Verworfene Lesarten (nur zur Abgrenzung, nicht wieder zu öffnen):

| Lesart | Was sie technisch wäre | Warum verworfen |
|---|---|---|
| "Dashboard liest aus MCP statt aus `events.jsonl`" | `viz-report.py` wird MCP-Client, invertiert den Datenfluss | Kein Event-**Schreiben**; würde das Dashboard an einen laufenden Server koppeln und die Log-Datei als Wahrheit ablösen — anderes Feature, anderes Risiko |
| "Der HTTP-MCP-Server empfängt Event-Posts" | `viz-logger.py --http` als Schreib-Endpunkt | Nur ein **Transport** desselben Tools; schreibt nichts automatisch. Der Transport bleibt `stdio` (`config/plugin-catalog.yaml:99-104`), HTTP ist der Dashboard-SSE-Server |

### Wer schreibt in `mcp`-Modus?

**Das Modell.** Der Prompt-Block verpflichtet jeden Agenten, `agent_start`,
`delegate_out` und `agent_end` zu protokollieren (`scripts/lib/viz.py:793-822`); der
Hook entfällt. Daraus folgen zwei harte Konsequenzen, die die Spec benennt statt
versteckt:

1. **Ohne Tool-Aufruf entsteht kein Event.** Das Dashboard bleibt leer; es wird
   **nicht** als Fehler behandelt, sondern als `best_effort` markiert (D2). Kein
   ERROR, kein Gate, keine Retry-Mechanik.
2. **Die Event-Klasse `tool_call` fehlt strukturell.** `log_viz_event` kennt nur
   `agent_start|delegate_out|agent_end` (`scripts/viz-logger.py:228`); `tool_call`
   schreibt ausschließlich der Hook (`hook_gate_viz_log.py:30`). In `mcp` entfallen
   damit `agents[].tool_calls`, `agents[].tools_used` (`scripts/viz-report.py:188-193`)
   und die 🔧-Zeilen der Timeline. Das ist kein Bug, sondern eine Eigenschaft der
   Quelle — und der Grund, warum `mcp` dauerhaft als best-effort gilt.

### `none`

Kein Hook registriert, kein Prompt-Block injiziert (`scripts/lib/agent_sync.py:1245-1249`),
Sync gibt eine `log.note(...)`-Zeile mit der Quelle aus. Das Dashboard zeigt
"Event-Erfassung per Konfiguration deaktiviert (`viz.event_source: none`)", nicht
"keine Session-Daten". `none` ist ein **gültiger** Wert; `--validate` erzeugt dafür
keinen ERROR, sondern lediglich eine **WARNUNG** (Exit bleibt 0), wenn `none` mit
`viz.enabled: true` und `viz.mode in ("dynamic","full")` zusammentrifft (sich
widersprechende Konfiguration).

### Vorrang-Regeln

| Regel | Verhalten |
|---|---|
| `viz.enabled is not true` | Keine Events, kein Prompt-Block, keine Registrierung — unabhängig von `event_source`. `event_source` wird nicht ausgewertet |
| `viz.mode not in ("dynamic","full")` | Wie heute: keine Registrierung, kein Prompt-Block (bestehendes Verhalten, `hooks.py:600-605`, `agent_sync.py:1246`) |
| `event_source` ungleich `hook` | `viz-log` wird **nicht registriert**, auch nicht bei explizitem `hooks.viz-log.enabled: true`; letzteres erzeugt eine Warnung (D5) |
| `event_source` = `hook` **und** `hooks.viz-log.enabled: false` | Die Auto-Aktivierung gewinnt (heutiges, getestetes Verhalten `hooks.py:692-698`); **keine** Warnung. D5 begründet das ausdrücklich |
| `event_source` ungültig (z. B. `http`) | Sync: Warnung + Default `hook` (heutiges Verhalten, kein Regress); `--validate`/`--check`: **ERROR + Exit 1** |

### Entscheidungen

| ID | Entscheidung | Begründung |
|---|---|---|
| **D1** (bindend, Nutzer) | Key heißt **`viz.event_source`**, im bestehenden `viz`-Block | Kein Stutter (`viz.viz_event_source`), kein Top-Level-Key; der Block ist die bestehende Heimat von `enabled`/`mode`/`event_log`. Ersetzt den Arbeitsnamen `viz_event_source` aus Teil 1 |
| **D2** (bindend, Nutzer) | `mcp` ist **best-effort**; kein Hard-Enforcement, kein `--validate`-ERROR, wenn keine Events entstehen | Das Modell ist die Quelle; ein Gate würde einen legitimen Modus bestrafen |
| **D3** (bindend, Nutzer) | "eingeschränkt" **nur** bei belegbarer Nichtverfügbarkeit (`hook` konfiguriert, aber kein aktiver Provider mit verifiziertem `hook_protocol`); "noch keine Events" bleibt normaler Leerzustand; **kein** Staleness-Schwellwert | Ein leerer Graph ist normal; ein falscher Alarm macht den Marker wertlos |
| D4 | Default ist `hook` | Hält das heutige Verhalten byte-identisch (Issue-AC 2) |
| D5 | `event_source` ist für `viz-log` **autoritativ** gegenüber `hooks.viz-log.enabled: true`; Widerspruch ⇒ Warnung. Die Gegenrichtung (`event_source: hook` + explizit `false`) bleibt bewusst beim bestehenden Auto-Enable ohne Warnung | Ohne die Autorität wäre `none` nicht abschaltbar. Die Gegenrichtung ist das dokumentierte Feature-Verhalten (`hooks.py:691-693`, `docs/architecture/01-layer-model.md:85-90`); eine Warnung dort träfe jedes korrekt konfigurierte Projekt |
| D6 | `viz-log.sh` wird **immer kopiert**, nur die Registrierung ist bedingt (bestehende Lehre, `hooks.py:539`) | Hält den Managed-Index stabil, erzeugt keine Delete-/Re-Copy-Zyklen beim Umschalten, und `hook` bleibt byte-identisch |
| D7 | Die aufgelöste Quelle wird als **Status-Artefakt** `.meta-viz/viz-source.json` geschrieben — **nur** wenn `viz.enabled is true` **oder** die Datei bereits existiert | `.meta-viz/` ist der deklarierte State-Ort (`scripts/lib/viz.py:510`). Die Gitignore-Einträge für `.meta-viz/` entstehen nur bei aktivem Viz (`scripts/lib/sync_pipeline.py:2097-2101`); ein "immer schreiben" würde in viz-freien Projekten eine ungetrackte Datei erzeugen. Kein `.gitignore`-Change (anders als `.meta-config/*.resolved.json`, `scripts/lib/gitignore.py:43-48`) |
| D8 | Datei ist **deterministisch** (kein Timestamp), aber bewusst **kein** Render-Artefakt: sie wird in PR-1 in `_SKIP_RE` aufgenommen (`tests/test_ac01_render_identity.py:1326-1330`, heute noch nicht dort) und ist nicht Teil von `--check` | Deterministischer Inhalt macht den Dry-Run-Vergleich stabil (AC-1479.7). Die Manifest-Blindstelle ist bewusst: es ist Laufzeit-Zustand wie `.meta-viz/sync-status.json`, kein gerenderter Vertrag |

### Klassifikation

**L / Bounded**, ~13 Dateien (Schätzung im PR-Split). Die F7-Zusatzkriterien sind
geprüft und **nicht** erfüllt: der Schema-Zusatz ist eine **optionale, additive**
Property mit Default (kein Bruch eines bestehenden Contracts; Bestandsprojekte
rendern unverändert), `/api/state` wächst additiv um einen Key, und es wird **keine**
Subsystem-Grenze überschritten (Config → Sync → Dashboard ist der bestehende
Viz-Fluss). Kein vorgelagertes Systemdesign nötig; die Interface-Contracts unten
sind das Design. Falls der Reviewer F7 anders liest, ist die kleinste Auflösung ein
1-seitiger Design-Abschnitt in dieser Spec, kein separates Design-Dokument.

## Interface Contracts

### Geändert: `config/project-config.schema.json` (Objekt `viz`, `:2796-2870`)

Neue Property im `viz`-Objekt, direkt nach `mode` (`:2805-2809`):

```json
"event_source": {
  "type": "string",
  "enum": ["hook", "mcp", "none"],
  "default": "hook",
  "description": "Where viz events come from. 'hook' = PreToolUse viz-log hook (automatic, requires a verified hook_protocol); 'mcp' = agent-driven via the log_viz_event MCP tool or the viz-logger CLI (best-effort, no tool_call events); 'none' = event capture disabled."
}
```

- Ohne diese Property lehnt das Schema den Key ab (`additionalProperties: false`,
  `:2868-2869`) — heute nur als stderr-Warnung (`scripts/lib/config.py:959-988`).
- Die Property ist **optional mit `default`**; sie darf **nicht** in gerenderte
  `project.yaml`-Dateien zurückgeschrieben werden (Präzedenz #1390), sonst bewegen
  sich 9 Baseline-Einträge.

### Neu/geändert: `scripts/lib/viz.py`

```python
EVENT_SOURCES = ("hook", "mcp", "none")
DEFAULT_EVENT_SOURCE = "hook"
VIZ_SOURCE_FILENAME = "viz-source.json"       # <viz-dir>/viz-source.json


def parse_event_source(value: object, log: SyncLog | None = None) -> str:
    """Return a valid event source; absent -> DEFAULT_EVENT_SOURCE.

    Lenient by design (mirrors the schema-warn path, config.py:959-988):
    a non-str or unknown value warns (when `log` is given) and yields the
    default. Never raises. The hard rejection lives in validate_event_source().
    """


def resolve_event_source(
    config: dict,
    *,
    providers_with_hooks: Sequence[str],
    all_providers: Sequence[str],
    mcp_server_active: bool,
) -> dict:
    """Pure: build the resolved-source payload (no I/O, no clock)."""


def write_event_source(
    project_root: Path,
    agent_meta_root: Path,
    config: dict,
    *,
    log: SyncLog,
    dry_run: bool,
    provider_config: dict,
    active_providers: Sequence[str],
) -> dict | None:
    """Resolve and persist <viz-dir>/viz-source.json; returns the payload.

    Returns None (and writes nothing) when `viz.enabled is not True` and the
    file does not exist yet (D7). `agent_meta_root` is required to resolve
    `mcp_server_active` via resolve_active_mcp_servers().

    Writes through io.write_checked(...) so dry-run, the #1475 pending
    overlay, secret scanning and the #752 'absent but gitignored' rule apply
    unchanged. Emits the visible status note for `none` / degraded states.
    """


def read_event_source(project_root: Path) -> dict | None:
    """Tolerant reader for viz-report.py: missing/corrupt -> None (no raise)."""


def validate_event_source(config: dict) -> list[tuple[str, str]]:
    """Return [("ERROR"|"WARNING", message)] for --validate/--check.

    ERROR: value not in EVENT_SOURCES (message names the key and all allowed
    values). WARNING: event_source == "none" while viz is enabled and
    mode in ("dynamic","full"). Empty list when the config is fine.
    """
```

- `resolve_event_source` leitet die Hook-Verfügbarkeit **ausschließlich** aus den
  übergebenen Provider-Mengen ab (Aufrufer nutzt `provider_hooks_supported`,
  `scripts/lib/providers.py:1141-1150`) — keine Provider-Namen im Modul.
- `mcp_server_active` = `"viz-logger" in resolve_active_mcp_servers(config,
  agent_meta_root, project_root)` (`scripts/lib/registry_query.py:126-176`); rein
  informativ, **nicht** gatend (D2).

### Status-Artefakt `.meta-viz/viz-source.json`

```json
{
  "schema_version": 1,
  "configured": "hook",
  "effective": "mcp",
  "degraded": true,
  "hook_deployed": false,
  "reason": "provider-without-hook-protocol",
  "viz_enabled": true,
  "viz_mode": "full",
  "hook_providers": ["Claude"],
  "hook_missing_providers": ["Opencode", "Continue"],
  "mcp_server_active": true
}
```

Geschlossene Wertebereiche:

| Feld | Werte |
|---|---|
| `configured` | `hook` / `mcp` / `none` — was in der Config steht |
| `effective` | `hook` / `mcp` / `none` — **Capability**, was schreiben *kann* |
| `hook_deployed` | **Capability-Wahrheit**: `true` genau dann, wenn `configured == "hook"`, `viz_enabled` und `viz_mode in ("dynamic","full")` und `hook_providers` nicht leer ist (also tatsächlich etwas registriert wird) |
| `degraded` | `true` genau dann, wenn `configured == "hook"`, Viz-Modus **aktiv** ist (`enabled` + `mode in ("dynamic","full")`) und `hook_deployed == false` |
| `reason` | `null` / `provider-without-hook-protocol` / `viz-disabled` / `viz-mode-inactive` / `mcp-server-inactive` |

- **`degraded` hat genau eine sync-beobachtbare Ursache:** `hook` konfiguriert, Viz-Modus
  aktiv (`enabled` + `mode in ("dynamic","full")`), aber kein aktiver Provider mit
  verifiziertem `hook_protocol`. Damit ist der von D3 genannte Fall "kein `viz-log`
  deployt" für die aktive Provider-Menge **derselbe** Fall (die Registrierung folgt 1:1
  aus `hook_providers` + `viz_active`, `hooks.py:600-605`, `:692-698`). Eine
  *nachträgliche* manuelle Deregistrierung ist zur Sync-Zeit nicht beobachtbar — siehe
  R1; deshalb gibt es **keinen** separaten `hooks-not-deployed`-Code. Ist der Viz-Modus
  gar nicht aktiv, ist nichts eingeschränkt, sondern schlicht aus
  (`reason: viz-mode-inactive`, `degraded: false`).
- `reason: mcp-server-inactive` ist **informativ** (D2): erreichbar, wenn
  `configured == "mcp"` und `viz-logger` nicht in den aktiven MCP-Servern ist
  (explizites `plugins.viz-logger.enabled: false` schlägt das Plattform-Bundle,
  #1260 — genau das tut dieses Repo). Er gatet nichts und macht `degraded` nicht true.
- Anzeige-Regel: Schlüssel-Reihenfolge ist `!resolved` → `degraded` →
  `effective || configured`; `degraded` gewinnt, weil ein degradierter Hook
  `effective: mcp` hat, und `effective` verhindert, dass ein inaktiver Modus als
  `hook` erscheint.

`effective`-Ableitung (eine Funktion, eine Wahrheit):

| `viz.enabled` | `viz.mode` | `configured` | `hook_providers` | `effective` |
|---|---|---|---|---|
| nicht `true` | egal | egal | egal | `none` (`reason: viz-disabled`) |
| `true` | nicht `dynamic`/`full` | egal | egal | `none` (`reason: viz-mode-inactive`, **nicht** degraded) |
| `true` | `dynamic`/`full` | `hook` | nicht leer | `hook` |
| `true` | `dynamic`/`full` | `hook` | leer | `mcp` (`degraded: true`, `reason: provider-without-hook-protocol`) |
| `true` | `dynamic`/`full` | `mcp` | egal | `mcp` (best-effort, **nicht** degraded) |
| `true` | `dynamic`/`full` | `none` | egal | `none` |

`viz.mode` ist damit eine echte Spalte der Ableitung: ohne `dynamic`/`full` registriert
`hooks.py` nichts (`viz_active`, `:600-605`) und `agent_sync.py` injiziert keinen
Prompt-Block (`:1245-1249`) — eine Aussage "Quelle: hook, alles gut" wäre falsch.

### Geändert: `scripts/lib/hooks.py` (eine Verzweigung)

- `viz_active` (`:600-605`) wird zu
  `viz_enabled and viz_mode in ("dynamic","full") and parse_event_source(viz_cfg.get("event_source")) == "hook"`.
- Der Auto-Enable-Zweig (`:692-698`) wird für `viz-log` **autoritativ**:
  `is_enabled = viz_active`; ist `viz_active` falsch, aber
  `project_hooks_cfg["viz-log"]["enabled"] is True`, kommt eine Warnung (D5).
  Alle anderen Hooks behalten `resolve_hook_enabled(...)` unverändert.
- Deployment (`:657`, `:663`), Stale-Cleanup (`:737-749`), Managed-Index
  (`:751-764`) und Registrierungs-Writer (`:770-790`) bleiben **unberührt** (D6).

### Geändert: `scripts/lib/consistency/hook_drift.py` (Konsistenzprüfung folgt derselben Regel)

- Die Prüfung `hooks.enabled-but-not-registered` (`:162-164`, `should_be_active`) leitet
  "sollte aktiv sein" heute nur aus `hooks.<name>.enabled` ab. Muss sie die neue
  Autorität nicht kennen, meldet `sync.py --validate` **ERROR** (Exit 1) für genau die
  Konfigurationen, die `hooks.py` nun absichtlich nicht registriert
  (`event_source: mcp|none`, `mode: off|static`, `viz.enabled: false`) — ein Widerspruch
  zu AC-1479.6 und zur eigenen Abhilfe ("run sync.py", die das nie beheben kann).
- Deshalb: **ein gemeinsamer Helper** (z. B. `viz_log_required(config) -> bool` neben
  `parse_event_source`) wird von `sync_hooks` **und** von `should_be_active` benutzt;
  ist er `false`, wird `viz-log` dort übersprungen. Keine zweite Regel, kein
  Provider-Name.

### Geändert: `scripts/lib/agent_sync.py`

Gate (`:1245-1249`) wird um `parse_event_source(...) != "none"` erweitert;
`inject_viz_prompt_block(...)` selbst bleibt **unverändert** (der Block nennt keinen
Hook — er bewirbt MCP + CLI, `scripts/lib/viz.py:793-822` — und ist damit für `hook`
und `mcp` identisch).

### Geändert: `scripts/lib/cli_commands.py` — Aufruf als **Stage 11b**

```python
# Stage 11b: resolved viz event source, AFTER stage 11 so a first sync of a
# viz-active project judges the file against an existing .meta-viz/ ignore rule.
if not getattr(ctx.args, "check", False):
    write_event_source(ctx.project_root, ctx.agent_meta_root, config,
                       log=ctx.log, dry_run=ctx.args.dry_run,
                       provider_config=provider_config,
                       active_providers=providers)
```

Der Aufruf steht unmittelbar **nach** `_sync_stage_gitignore(...)`
(`scripts/lib/cli_commands.py:2278-2281`, Stage 11) und innerhalb von
`with _track_writer_targets(...)` (`:2254`), damit der Pfad für den
Drift-Resolve als Writer-Ziel erfasst wird.

Begründung der Platzierung (Rev. 1.2, Review m4):

- **Nicht** in Stage 6 (`_sync_stage_per_provider`): die `.meta-viz/`-Einträge in den
  Managed-Block entstehen erst in Stage 11 (`scripts/lib/sync_pipeline.py:2097-2101`).
  Ein Writer in Stage 6 würde beim **ersten** Sync eines viz-aktiven Projekts gegen
  eine noch nicht existierende Ignore-Regel prüfen; die #752-Regel
  (`scripts/lib/io.py:648-664`) griffe in genau diesem Lauf nicht.
- **Nicht** in `--check`: der Guard trägt die Zusage
  "NEVER in `--check`/`--validate`: their output must stay byte-identical"
  (`scripts/lib/sync_pipeline.py:1914-1916`, IC-11/AC-19). Der Writer erzeugt eine
  Log-Zeile; ihn mitzunehmen bräche diese Zusage bei gültiger Konfiguration.
- `--validate` und `--validate-config-only` erreichen die Pipeline ohnehin nicht
  (`scripts/sync.py:1028-1029` → `_handle_validate`,
  `scripts/lib/cli_commands.py:1838`); dort greift nur das Gate.
- Ein `--dry-run`/`--hash-report`-Lauf im Sync-Pfad ruft den Writer mit
  `dry_run=True` auf; die Datei landet im #1475-Overlay (`scripts/lib/io.py:648-664`).

### Geändert: `scripts/sync.py`

Neue `_run_viz_source_gate(ctx)` **im Muster** von `_run_artifact_gate(ctx)`
(`:261-287`), aufgerufen direkt daneben (`:1148`):

```python
def _run_viz_source_gate(ctx) -> None:
    """Hard gate for viz.event_source: unknown value -> ERROR, exit 1."""
    if not any((getattr(ctx.args, "check", False),
                getattr(ctx.args, "validate", False),
                getattr(ctx.args, "validate_config_only", False))):
        return
    errors = 0
    for severity, message in validate_event_source(ctx.config):
        print(f"  {'X' if severity == 'ERROR' else '!'}  {message}", file=sys.stderr)
        errors += severity == "ERROR"
    if errors:
        sys.exit(1)
```

- Der Aufruf in `main()` liegt **vor** `_dispatch(ctx)` (`:1150`) und damit vor jedem
  Modus-Handler; er deckt deshalb `--check` (geht über `_handle_sync`, weil
  `--check` nur `dry_run` erzwingt, `sync.py:134-147`), `--validate`
  (`:1028` → `_handle_validate`) und `--validate-config-only` (`:1029`) ab.
- Die Prüfung ist **nicht** Teil von `load_config`/`_validate_config`
  (`scripts/lib/config.py:637`, `:888-991`) — ein `sys.exit` dort würde jeden
  Runtime-Leser treffen (u. a. `_load_viz_config` im Admin-Server,
  `scripts/admin-server.py:570-608`, das nur `Exception` fängt, nicht `SystemExit`).

### Geändert: `scripts/viz-report.py` + `docs/ui/live-dashboard.html`

`/api/state` (`:752-778`) bekommt einen zusätzlichen Top-Level-Key:

```json
"source": {
  "configured": "hook",
  "effective": "mcp",
  "degraded": true,
  "reason": "provider-without-hook-protocol",
  "best_effort": true,
  "resolved": true
}
```

- `resolved: false` und alle übrigen Felder `null`, wenn `.meta-viz/viz-source.json`
  fehlt oder unlesbar ist (kein Crash, keine Ausnahme — `read_event_source`).
- `best_effort: true` genau dann, wenn `effective == "mcp"` (D2).
- `build_session_state(...)` (`:103-212`) bleibt **unverändert**; der Key wird in
  `/api/state` danebengesetzt, damit die dokumentierte Rückgabeform (`:111-118`)
  stabil bleibt.
- UI: zwei feste Element-IDs — `#source-badge` (Header) und `#empty-reason`
  (Leerzustand). Beide werden aus `state.source` aktualisiert **bevor**
  `if (!hasData) return;` (`docs/ui/live-dashboard.html:663-665`) läuft; sonst wären
  sie genau im gemeldeten Fall (leerer Graph) tot. Textmatrix:

| `source` | `#source-badge` | `#empty-reason` |
|---|---|---|
| `hook`, nicht degraded | `Quelle: hook` | "Noch keine Events" |
| `hook`, degraded | `Quelle: hook (eingeschränkt)` | "Kein aktiver Provider mit verifiziertem Hook-Protokoll — Events kommen nur über `log_viz_event`/CLI" |
| `mcp` | `Quelle: mcp (best-effort)` | "Events entstehen nur, wenn der Agent `log_viz_event` aufruft" |
| `none` | `Quelle: none` | "Event-Erfassung per Konfiguration deaktiviert" |
| nicht `resolved` | `Quelle: unbekannt` | "Quelle nicht aufgelöst — Viz nicht aktiv oder noch kein Sync" |

`effective: none` (z. B. `reason: viz-mode-inactive`, `viz-disabled` oder
`configured: none`) rendert die `none`-Zeile; `reason` selbst bleibt ungerendert.

Der Marker "eingeschränkt" erscheint **nur** in der zweiten Zeile (D3).

## Datenfluss

```
sync.py
  config viz.event_source --+
                            +- parse_event_source() --> "hook" | "mcp" | "none"
  provider_hooks_supported()-+                              |
        |                                                   +-> hooks.py: viz-log registrieren? (nur "hook")
        |                                                   +-> agent_sync.py: Prompt-Block? (nicht "none")
        |                                                   +-> resolve_event_source() --> write_checked()
        |                                                       (nur wenn viz.enabled ODER Datei existiert)
        |                                                                                  --> .meta-viz/viz-source.json
        |
viz-log.sh (nur registriert bei "hook")   viz-logger.py (MCP-Tool / CLI, modellgetrieben)
        +---------------------+-------------------------------+
                              |
                    .meta-viz/events.jsonl   (unveraendert, KEIN neuer Writer)
                              |
                    viz-report.py /api/state (liest Event-Log + viz-source.json)
                              |
                    live-dashboard.html --> #source-badge + #empty-reason
```

Präzedenz im Dashboard (was **nicht** passiert): "noch keine Events" ist kein
Fehlerzustand — `hasData` bleibt die einzige Sichtbarkeitsregel
(`docs/ui/live-dashboard.html:663-665`); die Quelle ändert nur **Text** und **Badge**,
nie die Entscheidung "leer oder nicht".

## Acceptance Criteria

1. **AC-1479.1 (Schema):** `config/project-config.schema.json` enthält im `viz`-Objekt
   eine Property `event_source` mit `"enum": ["hook", "mcp", "none"]` und
   `"default": "hook"`; ein Test liest das Schema und prüft Enum-Menge und Default
   exakt. `viz.viz_event_source` und ein Top-Level-`event_source` existieren nicht.
2. **AC-1479.2 (Lenient Runtime-Parse):** `parse_event_source(None) == "hook"`;
   `parse_event_source("hook") == "hook"`; für `"http"`, `123`, `["hook"]` gilt:
   Rückgabe `"hook"` **und** — mit `log` — genau eine Warnung, die den Key nennt.
   Kein Raise. Verortet in `tests/test_viz_event_source.py`.
3. **AC-1479.3 (`hook` verhaltens-identisch):** `pytest tests/test_ac01_render_identity.py`
   ist grün; in `tests/fixtures/ac01-baseline/hashes.json` bewegen sich **genau 2**
   Einträge — `Claude/.claude/hooks/viz-log.sh` (`:140`) und
   `Gemini/.agents/hooks/viz-log.sh` (`:629`) —, begründet mit dem korrigierten
   Kopfkommentar (Q-A); **0** weitere Einträge. `hook_gate_viz_log.py` bleibt
   byte-identisch (`:118`, `:607` unverändert). Zusätzlich: ein Sync mit
   `viz: {enabled: true, mode: full, event_source: hook}` und Provider Claude
   erzeugt in `.claude/settings.json` genau einen `PreToolUse`-Eintrag für
   `viz-log.sh` — identisch zur Ausgabe ohne gesetzten Key (beide Läufe in
   `tmp_path`, Diff der `settings.json` ist leer).
4. **AC-1479.4 (`mcp` ohne Hook):** Sync mit `event_source: mcp`, `viz.enabled: true`,
   `mode: full`, Provider Claude ⇒ (a) kein `viz-log`-Eintrag in
   `.claude/settings.json`, (b) `viz-log.sh` bleibt auf Platte und im
   `.agent-meta-managed`-Index (D6), (c) der Prompt-Block **ist** im generierten
   Agenten vorhanden und enthält `log_viz_event`, (d)
   `python scripts/viz-logger.py --root <tmp_path> --event agent_start --agent developer`
   (bzw. `cwd=tmp_path`) schreibt genau eine Zeile nach
   `<tmp_path>/.meta-viz/events.jsonl` — der Root wird explizit gesetzt, weil
   `viz-logger.py` ihn sonst durch Aufwärtssuche bestimmt.
5. **AC-1479.5 (`none` explizit):** Sync mit `event_source: none`, `viz.enabled: true`,
   `mode: full` ⇒ kein `viz-log`-Eintrag, **kein** Prompt-Block in den Agenten, und
   der gerenderte Sync-Log (SyncLog-Zeilen, nicht stderr) enthält eine
   `log.note`-Zeile mit dem Teilstring `event_source: none`.
6. **AC-1479.6 (Vorrang `event_source`):** (a) Mit `event_source: mcp` **und**
   `hooks: {viz-log: {enabled: true}}` wird `viz-log` nicht registriert und der
   gerenderte Sync-Log enthält eine Warnung, die `viz.event_source` und
   `hooks.viz-log.enabled` nennt. Gegenprobe (D5-Gegenrichtung): mit
   `event_source: hook` und `hooks: {viz-log: {enabled: false}}` **ist** `viz-log`
   registriert und es entsteht **keine** Warnung — das ist das dokumentierte
   Auto-Enable-Verhalten und wird als Positiv-Assertion festgehalten.
   (b) **`sync.py --validate` bleibt für diese Konfigurationen Exit 0** (höchstens
   WARN): `event_source: mcp|none` + explizites `hooks.viz-log.enabled: true`,
   `mode: off|static` + explizites `true`, `viz.enabled: false` + explizites `true`
   erzeugen **kein** `hooks.enabled-but-not-registered`-ERROR, weil
   `lib/consistency/hook_drift.py` denselben Helper benutzt wie `sync_hooks`.
   Test in `tests/test_hook_enablement_consistency.py`.
7. **AC-1479.7 (Status-Artefakt + Dry-Run):**
   (a) Ein normaler Sync mit `viz.enabled: true` erzeugt `.meta-viz/viz-source.json`
   mit `schema_version: 1` und den Feldern aus dem Contract; zwei aufeinanderfolgende
   Syncs mit gleicher Config erzeugen **byte-identische** Dateien (D8).
   (b) `--dry-run` schreibt nicht; liegt die Datei bereits mit abweichendem Inhalt
   vor, meldet der Lauf eine Action-Zeile und der Inhalt bleibt unverändert.
   (c) `--dry-run` **ohne** vorhandene Datei schreibt nicht und meldet **keine**
   Action — Vorbedingung des Tests: das Projekt ist ein Git-Repo und `.meta-viz/` ist
   bereits ignoriert (dann greift die #752-Regel, `scripts/lib/io.py:648-664`;
   ohne Git-Repo ist `_is_gitignored_target` fail-open `False`, `:761-788`).
   (d) `--check` ruft den Writer nicht auf und erzeugt **keine** Artefakt-/Writer-Zeile
   (IC-11/AC-19 bezieht sich auf diese Ausgabe, nicht auf jeden Log-Text). Der
   `viz-log`-Hinweis darf umformuliert werden (er beschreibt jetzt den echten Grund);
   die D5-**Warnung** bleibt in `--check` unterdrückt
   (`emit_viz_source_warning = not args.check`). Der ungültige Fall ist die gewollte
   Ausnahme aus AC-1479.12.
   (e) Ein Projekt mit `viz.enabled: false` **ohne** vorhandene Datei erhält keine
   Datei; existiert sie bereits, wird sie auf `reason: viz-disabled` umgeschrieben.
8. **AC-1479.8 (Reduced nur bei Beleg):** `resolve_event_source` liefert
   `hook_deployed: true` und `degraded: false` für `configured: hook` mit nicht-leerer
   Provider-Menge bei aktivem Viz-Modus; `degraded: true` **nur** für `configured: hook`
   mit leerer Provider-Menge (`reason: provider-without-hook-protocol`). Für
   `configured: mcp` ist `degraded` **false** (auch ohne Events) und `best_effort` true;
   für `viz.enabled: false` ist `effective == "none"` mit `reason: viz-disabled`; für
   `viz.enabled: true` mit `mode: off|static` ist `effective == "none"` mit
   `reason: viz-mode-inactive`, `degraded: false` und `hook_deployed: false` (kein Hook
   registriert, kein Prompt-Block — aber auch nichts "eingeschränkt", weil nichts
   konfiguriert aktiv ist).
   Tabellentest über die sechs Zeilen der `effective`-Ableitung plus die
   `degraded`-Assertion. `mcp-server-inactive` beeinflusst `degraded` **nicht**.
9. **AC-1479.9 (`/api/state`):** Ein WSGI-Aufruf auf `/api/state` liefert `source`
   mit `configured`/`effective`/`degraded`/`reason`/`best_effort`/`resolved`;
   ohne `.meta-viz/viz-source.json` ist `resolved` false, alle übrigen Felder `null`,
   HTTP-Status 200 und `agents == {}` (kein Fehler). Mit einer Datei
   `{configured: hook, degraded: true}` ist `source.degraded` true.
10. **AC-1479.10 (UI):** `docs/ui/live-dashboard.html` enthält `#source-badge` und
    `#empty-reason`, beide aus `state.source` gespeist. Ein statischer Test
    (Muster `tests/test_viz_subserver_live.py:120-127`) prüft: beide IDs existieren,
    im JS wird `source.` gelesen, und die Badge-/Reason-Updates stehen **vor** der
    Zeile `if (!hasData) return;`. Ein DOM-Test (Playwright-Muster `:169-206`,
    `importorskip` + Skip ohne Chromium) lädt die Seite mit einem `/api/state`-Stub,
    der `timeline: []`, `agents: {}` und `source: {degraded: true, ...}` liefert,
    und assertiert den sichtbaren Badge-Text `eingeschränkt`.
11. **AC-1479.11 ("leer" ungleich "eingeschränkt"):** Im selben DOM-Test wird der
    Gegenfall mitgeprüft: `source: {degraded: false, configured: "hook"}` + leerer
    Timeline ⇒ `#empty-reason` enthält "Noch keine Events" und **nicht**
    "eingeschränkt", `#source-badge` ist sichtbar. Positiv- und Negativ-Assertion
    im selben Test, damit ein No-op (JS rendert nichts) nicht grün wird.
12. **AC-1479.12 (`--validate` hart):** `python3 scripts/sync.py --validate` mit
    `viz: {event_source: http}` endet mit **Exit 1** und **mindestens einer**
    stderr-Zeile, die `viz.event_source`, den abgelehnten Wert und alle drei erlaubten
    Werte nennt (die vorgelagerte Schema-Enum-Warnung aus
    `scripts/lib/config.py:959-988` darf zusätzlich erscheinen; das Gate ist die
    abschließende, handlungsleitende Zeile). Gleiches Verhalten für `--check` und
    `--validate-config-only`. Gegenprobe: mit `event_source: mcp` ist `--validate` Exit 0.
13. **AC-1479.13 (`none` = WARN, kein ERROR):** `--validate` mit
    `viz: {enabled: true, mode: full, event_source: none}` endet mit **Exit 0** und
    genau einer Warnung (Präfix `!`), die den Widerspruch benennt; es entsteht **kein**
    `ERROR`-Finding.
14. **AC-1479.14 (keine neue Schreibstelle):** Ein Quelltext-Scan über `scripts/` und
    `hooks/` findet **Append-Operationen** (`open(..., "a")` bzw. `open(..., "a",
    encoding=...)` auf dem Event-Log-Pfad) ausschließlich an den **vier** bekannten
    Orten (`scripts/lib/viz.py:543`, `scripts/viz-logger.py`,
    `hooks/1-generic/lib/hook_gate_viz_log.py:45`, `scripts/admin-server.py:2158`).
    Gematcht wird die Append-Operation, **nicht** das Textvorkommen von
    `events.jsonl` (der String steht an ≥9 weiteren Stellen ohne Append). Die Zahl
    vier ist die geprüfte Baseline; die Assertion schlägt fehl, sobald eine fünfte
    Stelle entsteht.
15. **AC-1479.15 (provider-agnostisch):** In den berührten Dateien
    (`scripts/lib/viz.py`, `scripts/lib/hooks.py`, `scripts/lib/agent_sync.py`,
    `scripts/lib/sync_pipeline.py`, `scripts/sync.py`, `scripts/viz-report.py`)
    kommt kein Vergleich auf einen Provider-Namen als Verzweigung hinzu
    (Quelltext-Assertion auf das in `provider-agnostic` beschriebene Muster).
16. **AC-1479.16 (Doku + Anker):** `docs/architecture/01-layer-model.md:81-96` wird
    auf `event_source` erweitert **und** korrigiert: die Kopier-Spalte ("bei
    off/static nicht kopiert" ⇒ kopiert, nicht registriert) und die Formel/der
    Zeilenanker `viz_active = viz_mode in ("dynamic", "full")` / "Zeile ~230-247"
    (`:92-96`) werden durch `hooks.py:600-605` (inkl. `viz.enabled`) ersetzt.
    `docs/guides/features/hooks.md:179` nennt `event_source` als zusätzliche
    Bedingung. Der **API-Vertrag** von `/api/state` steht in
    `docs/api/viz-api.md:21-60` und wird dort um den `source`-Block ergänzt
    (Response-Beispiel `:39-70` + Feldtabelle) sowie um den Hinweis auf
    `.meta-viz/viz-source.json` als Sync-Artefakt. `docs/api/admin-ui-reference.md`
    braucht **nur** das Ziehen der Zeilenanker (`:267-268` auf `viz-report.py` /
    `viz-logger.py`) — die Datei dokumentiert Ports, nicht `/api/state`.
    `docs/INDEX.md` erhält eine Zeile für diese Spec (Muster `:302-306`).

## Offene Fragen + Risiken

**Q-A — `viz-log.sh`-Headerkommentar (`:9-11`) — ENTSCHIEDEN (2026-12-07): korrigieren.**
Der Kommentar behauptet "ONLY copied and enabled when viz.mode is dynamic/full" — schon
heute falsch (immer kopiert, nur Registrierung bedingt). PR-1 korrigiert ihn auf den
tatsächlichen Zustand (kopiert immer; registriert nur bei `viz.enabled`, `mode in
("dynamic","full")` und `event_source: hook`). Kosten: genau **2** Baseline-Einträge
(`tests/fixtures/ac01-baseline/hashes.json:140`, `:629`), Ablauf über
`scripts/rebaseline.py` mit Begründung im PR-Body (AC-1479.3).

**Q-B — Datei in Projekten, die Viz nie nutzen?** Entschieden (Rev. 1.1): der Writer
läuft nur bei `viz.enabled is true` **oder** wenn die Datei bereits existiert (D7).
Damit bleiben viz-freie Projekte byte-identisch und es entsteht keine ungetrackte
Datei — der `.meta-viz/`-Ignore-Eintrag existiert dort gar nicht
(`scripts/lib/sync_pipeline.py:2097-2101`). Preis: ein laufendes Dashboard in einem
Projekt mit `viz.enabled: false` zeigt `resolved: false` ("Quelle unbekannt") statt
"viz aus"; der Text nennt beide Ursachen.

**Q-C — Soll `mcp` den MCP-Server für das Projekt aktivieren?**
Default: **nein**. `plugins.viz-logger.enabled` bleibt Nutzerentscheidung (#1260:
explizites Deaktivieren schlägt Plattform-Bundle). Ist der Server inaktiv, notiert der
Sync das (`mcp-server-inactive`), der CLI-Fallback trägt weiter. Kein Zwangseingriff.

**Q-D — Soll `docs/INDEX.md` in PR-2 mitgepflegt werden, obwohl der Index ohnehin
batch-weise nachgezogen wird?** Default: ja (eine Zeile, AC-1479.16), damit der Index
nicht weiter altert.

**R1 — "eingeschränkt" ist eine Sync-Aussage, keine Laufzeit-Aussage.** Wird der Hook
nach dem Sync manuell entfernt, bleibt `degraded: false`, bis der nächste Sync läuft.
Das ist bewusst: eine Laufzeit-Erkennung bräuchte Provider-/Pfadwissen im Dashboard
und wäre selbst fehleranfällig. Minderung: die Datei wird bei jedem Sync neu
geschrieben; die Doku nennt sie ein Sync-Artefakt.

**R2 — Zwei Wahrheiten (Config vs. aufgelöste Datei).** Die Datei ist die deployte
Wahrheit, die Config die Absicht. Bei einer Config-Änderung ohne Sync zeigt das
Dashboard den alten Stand. Minderung: `sync-on-config-change`-Hook (bestehend),
Doku-Hinweis aus AC-1479.16.

**R3 — Schema-Property könnte 9 Baseline-Einträge bewegen.** Wenn ein Writer die
Defaults materialisiert, ändern sich die gerenderten `.meta-config/project.yaml`
(Präzedenz #1390). Minderung: AC-1479.3 prüft 0 Bewegungen; schlägt das fehl, ist die
Ursache die Materialisierung — dann Default nicht materialisieren, statt zu rebaselinen.

**R4 — `--check`-Lärm.** Entfällt konstruktiv: der Writer läuft in `--check` nicht
(AC-1479.7d). In `--dry-run` (Sync-Pfad) gilt die #752-Regel; die Datei erscheint
nicht als Drift, wenn `.meta-viz/` ignoriert ist und sie fehlt. Beim **ersten** Sync
eines viz-aktiven Projekts existiert die Ignore-Regel noch nicht — deshalb liegt der
Writer in Stage 11b (nach `_sync_stage_gitignore`), nicht in Stage 6.

**R5 — `event_source` als Autorität über `hooks.viz-log.enabled: true` (D5)**
widerspricht dem dokumentierten Opt-in-Prinzip (`hooks.py:539-546`). Minderung: genau
eine Warnung bei Widerspruch, Doku-Satz in AC-1479.16, und die Begründung hier (ohne
D5 wäre `none` nicht durchsetzbar). Die Gegenrichtung bleibt absichtlich warnungsfrei
(D5, AC-1479.6).

## PR-Split

| PR | Inhalt | Dateien (ca.) | Abhängig von |
|---|---|---|---|
| **PR-1** (Config + Sync + Status-Artefakt) | Schema-Property, `parse_event_source`/`resolve_event_source`/`write_event_source`/`read_event_source`/`validate_event_source`, `hooks.py`-Verzweigung, `agent_sync.py`-Gate, `cli_commands.py` Stage 11b (unter dem `--check`-Guard), `sync.py`-Gate, `hooks/1-generic/viz-log.sh`-Kopfkommentar (Q-A), neue Testdatei, `_SKIP_RE`-Zeile, Rebaseline (2 Einträge) | ~10 | — |
| **PR-2** (Dashboard + Doku) | `viz-report.py` `/api/state`, `live-dashboard.html` `#source-badge`/`#empty-reason`, UI-Tests, `docs/api/viz-api.md`, `01-layer-model.md`, `features/hooks.md`, `admin-ui-reference.md` (nur Anker), `docs/INDEX.md` | ~8 | PR-1 (liest die Datei) |

Reihenfolge ist bindend: PR-2 ist ohne PR-1 nicht testbar (kein `source`-Key).
Kein PR berührt `hooks/1-generic/viz-log.sh` (Q-A) und keiner der beiden fügt eine
Schreibstelle an `events.jsonl` hinzu (AC-1479.14).

## Trace-Anker

- `spec-id: SPEC-viz-event-source-2026-12-07`
- Issue **#1479** (Teil 2 von #1272). Teil 1: `SPEC-viz-origin-guard-2026-12-06`
  (gemerged). D1 ersetzt den dort (`docs/specs/2026-12-06-viz-origin-guard-spec.md:11`)
  genannten Arbeitsnamen `viz_event_source` durch `viz.event_source`; die Teil-1-Spec
  bleibt als gemergtes Dokument unverändert (ihr Satz ist historisch korrekt: der
  Arbeitsname war dort ausdrücklich als Nicht-Ziel benannt).
  Verwandt: **#1267** (Writer-Vereinheitlichung, hier ausdrücklich Nicht-Ziel),
  **#630** (`SUPPORTED_HOOK_PROTOCOLS` als Wahrheit für Hook-Verfügbarkeit),
  **#1260** (explizites Plugin-Disable schlägt Bundle), **#1390** (kein
  Zurückschreiben von Config-Keys), **#1186**/`artifact-locations` (State-Ort),
  **#1475** (Dry-Run-Overlay/`--hash-report`), **#752** (fehlendes gitignoriertes
  Ziel ist kein Drift).
- Der Plan MUSS `**Spec:** docs/specs/2026-12-07-viz-event-source-spec.md` und diesen
  `spec-id` referenzieren.
- **Freigabe 2026-12-07:** Q-A = Kopfkommentar korrigieren (2 Hash-Einträge),
  Q-C = nein (kein Auto-Aktivieren des MCP-Servers), Q-D = ja (eine
  `docs/INDEX.md`-Zeile in PR-2), Q-B = wie D7 (Datei nur bei `viz.enabled` oder
  vorhandener Datei).

## Quellen (gelesen @ `6111eac`)

- `hooks/1-generic/viz-log.sh:4`, `:7`, `:9-11`, `:24`;
  `hooks/1-generic/lib/hook_gate_viz_log.py:28-34`, `:30`, `:42-46`, `:47-48`.
- `scripts/lib/hooks.py:525-533`, `:539-546`, `:580-585`, `:600-605`, `:657`,
  `:663`, `:686-689`, `:692-698`, `:726-735`, `:737-749`, `:751-764`, `:770-790`.
- `scripts/lib/providers.py:1131`, `:1141-1150`, `:1153-1166`;
  `config/provider-capabilities.yaml:152`, `:224`, `:312`, `:411`, `:476`, `:549`,
  `:636`, `:713`, `:786`.
- `scripts/lib/viz.py:510`, `:523-524`, `:574-582`, `:680-686`, `:753-799`, `:793-822`.
- `scripts/viz-logger.py:218-223`, `:228`, `:652-655`, `:664-712`, `:690`.
- `scripts/viz-report.py:103-118`, `:188-193`, `:204-212`, `:752-778`, `:775-776`,
  `:1004-1006`.
- `docs/ui/live-dashboard.html:291-295`, `:663-666`, `:674-675`.
- `config/project-config.schema.json:2796-2870` (`:2805-2809`, `:2868-2869`).
- `scripts/lib/config.py:637`, `:888-991` (`:959-988`), `:995-1044`.
- `scripts/sync.py:134-147`, `:261-287`, `:1028`, `:1029`, `:1148`, `:1150`;
  `scripts/lib/cli_commands.py:1838-1897`, `:2205-2216`, `:2254`, `:2278-2281`;
  `scripts/lib/agent_sync.py:1245-1249`;
  `scripts/lib/sync_pipeline.py:1532`, `:1587`, `:1779-1790`, `:1914-1926`,
  `:2097-2101`.
- `scripts/admin-server.py:570-608`, `:2089`, `:2146-2159`.
- `scripts/lib/registry_query.py:126-176`; `config/plugin-catalog.yaml:81-105`
  (`:88`, `:99-104`); `rules/2-platform/agent-meta-mcp.yaml:8`.
- `scripts/lib/io.py:603-664`, `:648-664`; `scripts/lib/gitignore.py:43-48`;
  `scripts/lib/consistency/hook_drift.py:162-164` (`should_be_active`).
- `tests/test_ac01_render_identity.py:1326-1330`, `:1340-1361`;
  `tests/fixtures/ac01-baseline/hashes.json:118`, `:140`, `:169`, `:590`, `:607`,
  `:629`; `tests/test_config_null_blocks.py:157-189`;
  `tests/test_viz_subserver_live.py:56-79`, `:120-127`, `:169-206`;
  `tests/test_viz_terminal_tool.py:44-53`.
- `docs/architecture/01-layer-model.md:81-96`;
  `docs/guides/features/hooks.md:179`; `docs/api/viz-api.md:21-70`
  (`/api/state`-Vertrag); `docs/api/admin-ui-reference.md:264-269`
  (`:267-268` Anker); `docs/INDEX.md:302-306`;
  `scripts/lib/consistency/spec_plan.py:31-35`, `:60`, `:97`.
