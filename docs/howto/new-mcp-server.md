# Neuen MCP-Server registrieren und routbar machen

Diese Howto beschreibt den vollständigen Weg vom Katalog-Eintrag bis zum
grünen Checklisten-Test. SSOT ist `config/plugin-catalog.yaml`; generierte
Dateien unter `.claude/skills/` und `.claude/rules/mcp-*` werden **nie**
manuell bearbeitet.

## Kurz-Checkliste

| Schritt | Was | Ort |
|---|---|---|
| 1 | Server registrieren | `config/plugin-catalog.yaml` |
| 2 | Server aktivieren | `.meta-config/project.yaml` (`plugins:`) oder Platform-Bundle |
| 3 | Lazy-Rule anlegen | `config/rules-presets.yaml` → `lazy` |
| 4 | Pointer-Tabelle ergänzen | `rules/1-generic/use-lazy-rules.md` |
| 5 | Guardrail prüfen | automatisch aus `tools.blocked_tools` |
| 6 | Validieren | `sync.py --validate` + Checklisten-Test |

## 1. Registrieren (SSOT)

Eintrag unter `plugins:` in `config/plugin-catalog.yaml`:

```yaml
plugins:
  my-server:
    kind: mcp-server            # oder: cli-tool
    origin-type: local-process  # remote-saas | local-process | repo-owned-process | local-binary
    availability-probe: npx-resolve
    description: Was der Server liefert (Englisch, ein Satz)
    category: database
    enabled-by-default: false
    tools:
      allowed: [query]
      blocked: [write]          # steuert Guardrail + permissions.deny
    agent-hint: |
      query: Wann nutzen? Kurzer Trigger.
      write: VERBOTEN.
    connection:
      type: sse                 # sse | stdio
      url: '{{MCP_MY_URL}}'
      headers:
        Authorization: 'Bearer {{MCP_MY_TOKEN}}'
    secrets:
      - MCP_MY_URL
      - MCP_MY_TOKEN
```

Regeln:

- Jeder `{{VAR}}`-Platzhalter aus `connection` muss unter `secrets:` stehen.
- Keine Klartext-Credentials — nur Env-Referenzen (`{{VAR}}` / `${VAR}`).
- `tools.blocked_tools` ist die einzige Quelle für Verbote; die Prosa in
  `rules/1-generic/mcp-guardrails.md` und die nativen Provider-Denies werden
  daraus generiert. Native Denies sind `permissions.deny` (`mcp__<server>__<tool>`)
  bei Claude bzw. OpenCode-MCP-Action-Regeln `<server>_<tool>` (v1:
  `permission`-Map, v2: `permissions[]` mit `resource: "*"`, `effect: "deny"`).
  Ein Projekt-/Consumer-Katalog darf weiterhin das Legacy `tools.blocked`
  schreiben: die Konsumenten fallen darauf zurück (bei beiden Schlüsseln gilt
  die Union), `--validate` warnt per `mcp.legacy-tool-keys`.
- CLI-Tools (`kind: cli-tool`) erzeugen den Stem `tool-<name>` statt
  `mcp-<name>` (Beispiel: `graphify` → `tool-graphify`).
- Server mit Tool-Domänen statt einer handgepflegten `allowed_tools`-Liste
  brauchen einen vendorten Snapshot unter
  `config/mcp-manifests/<server>.tool-manifest.json`; Rollen optieren dann über
  `mcp-tool-domains` ein. Fehlt der Snapshot, meldet `--validate`
  `mcp.manifest-missing` (nur für Server, die Domänen deklarieren).

### Optionales Arbeitsverzeichnis (`cwd`, #814)

Ein stdio-Server darf ein Arbeitsverzeichnis mitbringen:

```yaml
    connection:
      type: stdio
      command: my-mcp-server
      args: ['--db', '.mymcp/index.db', 'mcp']
      cwd: '{{MCP_REPO_ROOT}}'
      env:
        MYMCP_TOKEN: '{{MCP_MY_TOKEN}}'
```

Regeln für `cwd`:

- Gilt nur für `type: stdio`. Fehlt der Key oder ist er leer, wird **kein**
  `cwd` geschrieben — es gibt keinen Default.
- Wird **nur** in Formaten emittiert, deren Stdio-Schema `cwd` belegt
  (`cwd-capable`-Trait in `scripts/lib/mcp_provider_config.py`). Ein nicht
  belegtes Format bekommt **keinen** `cwd`-Key: ein striktes Provider-Schema
  verwirft sonst den **ganzen** Server-Eintrag — ein verifizierter Hinweis auf
  einen unbekannten Key ist besser als ein stiller Bruch. Die Format-Matrix
  steht unten; emittiert wird in beiden Ausgabeformen, die das Trait tragen
  (opencode `command` als Array, generisch `command`/`args`).
- Wird `cwd` für ein aktives Format verworfen, ist das **nicht still**:
  `sync.py --validate` warnt mit Servername und Format(en) (siehe Schritt 6).
- Platzhalter laufen durch dieselbe Substitution wie alle anderen Strings:
  `{{VAR}}` bleibt in der **committed** Config eine Env-Referenz (`${VAR}`
  bzw. `{env:VAR}`) und wird nur im Secrets-Render aufgelöst. (`args` werden
  derzeit unverändert durchgereicht — für repo-relative Pfade in `args` ist
  deshalb `cwd` plus relativer Pfad der richtige Weg, kein Platzhalter.)
- Keine absoluten Host-Pfade in committed Configs: `sync.py --check` läuft in
  CI auf anderen Maschinen, ein host-lokaler Pfad würde die Datei bei jedem
  Host umschreiben. Repo-bezogene Pfade immer über einen Platzhalter
  (`{{MCP_REPO_ROOT}}`) ausdrücken, nie über den Sync-Zeitpunkt-cwd.
- Reine Strings — `cwd` wird nie gegen `PATH`/`Path.cwd()` aufgelöst.
- Ein `{{VAR}}` in `cwd` muss wie jeder andere Connection-Platzhalter unter
  `secrets:` deklariert sein.

#### Format-Matrix `cwd` (#814)

| Format | `cwd` | Beleg |
|---|---|---|
| `opencode-json` / `opencode-json-v2` | **unterstützt** | Issue #814 AC-1 (lokaler Server, `cwd`-Key) |
| `claude-settings` (`.mcp.json`) | **unterstützt** | Issue #814 AC-1 (generische `command`/`args`-Form) |
| `kimi-json` | **unterstützt** | `docs/providers/kimi-code.md:103` (stdio: `command`/`args`/`env`/`cwd`) |
| `zcode-json` | **unterstützt** | `docs/analysis/evidence/2026-09-30-runtime-codex-kimi-zcode.md:112` (striktes Schema mit `cwd: string().optional()`) |
| `continue-yaml` | unverifiziert, aus | Continue-Zod verwirft unbekannte Keys still |
| `gemini-settings` | unverifiziert, aus | kein belegter Stdio-`cwd`-Key |
| `antigravity-mcp-json` | unverifiziert, aus | UNVERIFIED (AC-1416-6 / #860) |
| `vscode-settings` | unverifiziert, aus | kein belegter Stdio-`cwd`-Key für `.vscode/mcp.json` |
| `codex-toml-mcp` | unverifiziert, aus | nicht belegt (`codex mcp` im Probe nicht erreichbar) |

Ein neues Format wird an **einer** Stelle freigeschaltet: `cwd-capable` in
`_FORMAT_TRAITS` ergänzen (plus Beleg oben). Builder, `--validate`-Warnung und
Tests lesen alle dasselbe Trait — keine zweite Format-Liste.

### Host-Config von einem externen Tool erzeugen (`config-generated-by`)

Manche Server lassen sich gar nicht als statisches `command`/`args`/`cwd`-Tripel
beschreiben, weil ihre Aufrufzeile pro Repository von einem Installer erzeugt
wird (Beispiel: `projectatlas` → `projectatlas init` schreibt versionierte
Host-Configs mit `--require-version`, `--db`, `--config`). Für diesen Fall gibt
es den dokumentierten External-Tool-Modus:

```yaml
  projectatlas:
    kind: mcp-server
    enabled-by-default: false
    config-generated-by: projectatlas init   # dokumentarischer Marker
    connection:
      type: stdio
      command: projectatlas
      args: []
```

- Der Marker ersetzt **keine** echte Invocation. Das Feld ist bewusst nicht
  maschinell ausgewertet — der Builder erfindet keine Aufrufzeile.
- `--validate` warnt bei jedem **aktiven** Eintrag mit `config-generated-by`,
  dass der emittierte Eintrag ohne den externen Lauf im Repo nicht lauffähig
  sein kann. Warnung, kein Fehler; der Eintrag bleibt `enabled-by-default:
  false`.
- Ein unbekannter `connection`-Key (z. B. ein Tippfehler wie `working-dir`) warnt
  ebenfalls, statt still verworfen zu werden.

## 2. Aktivieren

Bevorzugt über den einheitlichen `plugins:`-Block:

```yaml
# .meta-config/project.yaml
plugins:
  my-server:
    enabled: true
```

Alternativ implizit über ein Platform-Bundle
(`rules/2-platform/<platform>-mcp.yaml`) — dort greift
`enabled-by-default: true`. Ein explizites `enabled: false` gewinnt immer.

## 3. Lazy-Rule / Skill anlegen

`sync.py` generiert für jeden aktiven Server automatisch `mcp-<name>.md`.
Ohne kuratierte Lazy-Rule ist der Server für Agenten aber praktisch unsichtbar
(Signal-Hierarchie: Hook > Lazy-Rule > Inline-Docs > generisches MCP).

Eintrag im `lazy`-Preset (`config/rules-presets.yaml`), Key = generierter Stem:

```yaml
presets:
  lazy:
    mcp-my-server:
      channel: skill
      skill-description: "Use when <Trigger> — <Kontrast zum überlappenden Tool>; details in `config/plugin-catalog.yaml`."
```

Pflichtbestandteile der Description (Englisch, eine Zeile):

- **Use when** — expliziter Trigger,
- **Kontrast** — Abgrenzung zum überlappenden Tool,
- **Link** — `config/plugin-catalog.yaml`.

`channel: skill` rendert die Rule als
`<skills_dir>/mcp-my-server/SKILL.md`; nur `name` + `description` landen im
System-Prompt, der Body wird on demand geladen. Andere Provider behalten die
normale Rule-Datei.

## 4. Pointer-Tabelle ergänzen

Zeile in `rules/1-generic/use-lazy-rules.md`:

```markdown
| mcp-my-server | Kurzer Trigger-Hinweis |
```

Ohne Tabellenzeile bleibt der generierte Skill für Agenten unsichtbar.

## 5. Guardrail

Nichts manuell eintragen: Hat der Server `tools.blocked_tools`, erscheint er
automatisch

- als Bullet in `rules/1-generic/mcp-guardrails.md`
  (`{{MCP_GUARDRAILS_LIST}}`), und
- als native Provider-Deny-Regel: Claude `permissions.deny`
  (`mcp__<server>__<tool>`), OpenCode v1 `permission`-Map bzw. v2
  `permissions[]` mit `action: "<server>_<tool>"`, `resource: "*"`,
  `effect: "deny"` (Namen normalisiert: alles außer Buchstaben, Ziffern, `_`
  und `-` wird zu `_`), oder als Hook-Manifest-Fallback.

Leere `blocked`-Liste → kein Eintrag.

## 6. Validieren

```bash
python3 scripts/sync.py --validate
python3 -m pytest tests/test_mcp_server_checklist.py -q
```

`--validate` prüft unter anderem MCP-URLs und Secret-Referenzen (#1262):
ungültiges URL-Schema oder Klartext-Credential → exit 1 mit Servername;
ungesetzte Env-Variable → Warnung, kein Fehler.

Drei zusätzliche Warnungen sichern die Katalog-Ehrlichkeit (#814):

- **Unbekannter `connection`-Key** — ein Key, den der Provider-Config-Builder
  nicht kennt (alles außer `type`, `command`, `args`, `env`, `url`, `headers`,
  `cwd`, `disabled`, `timeout`, `oauth`), wurde bisher stillschweigend
  verworfen. `--validate` nennt Server und Keys; der Sync-Lauf selbst bleibt
  erfolgreich.
- **`config-generated-by`** — ein Eintrag, dessen Host-Config ein externes Tool
  schreibt (z. B. `projectatlas init`), warnt, dass der emittierte Eintrag ohne
  diesen Lauf im Repo nicht lauffähig sein kann. Das ist der dokumentierte
  Terminal-Zustand für solche Server, kein Fehler.
- **`connection.cwd` in einem unverifizierten Format** — ein stdio-Server mit
  `cwd`, für den ein aktives Provider-Format das Trait `cwd-capable` nicht trägt
  (siehe Format-Matrix oben), bekommt keinen `cwd`-Key. `--validate` nennt
  Server und jedes betroffene Format, damit die Lücke sichtbar bleibt; Warnung,
  kein Fehler.

Der Checklisten-Test (`tests/test_mcp_server_checklist.py`) parametrisiert
über **alle** Katalog-Server und prüft:

- Katalog-Eintrag vollständig (description, category, origin-type,
  connection/tools, deklarierte Secrets),
- `lazy`-Preset-Eintrag mit `channel: skill`, „Use when", Kontrast und Link,
- Tabellenzeile in `use-lazy-rules.md`,
- tatsächlich gerenderte `<skills_dir>/<stem>/SKILL.md` (Temp-Sync, keine
  handgepflegten ignored Dateien),
- Guardrail-Bullet bei gesetzter `blocked`-Liste,
- #1262-Validierung ohne ERROR.

Ein neuer Katalog-Eintrag ohne diese Verdrahtung lässt den Test **mit dem
Servernamen** rot werden — das ist die gewünschte Absicherung.

## Nicht-Ziele

- Keine manuellen Edits an `.claude/skills/**`, `.claude/rules/mcp-*` oder
  anderen generierten Provider-Dateien.
- Kein `if provider == "..."` im Syncer; Routing ausschließlich über
  Config-Keys/Capabilities.

## Siehe auch

- [MCP Setup — Best Practices](../guides/mcp-setup.md)
- [MCP Onboarding-Checkliste](../guides/mcp-onboarding-checklist.md)
- `config/plugin-catalog.yaml` — Registrierung (SSOT)
- `config/rules-presets.yaml` — Lazy-Preset (Mechanik)
