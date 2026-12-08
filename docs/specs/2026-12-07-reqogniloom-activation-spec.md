# ReqogniLoom-Aktivierung — Spec

> Status: APPROVED (2026-12-07) · Rev. 3 (Tag-Pin) · Review: CHANGES_REQUESTED → eingearbeitet (2026-12-07) · Freigabe: Nutzer 2026-12-07, inkl. Q1–Q8-Defaults
> Datum: 2026-12-07 | Basis: `main` @ `4484aedf` | Issues: #1261, #1264, #1265 (zusammengelegt)
> Klasse: **L** (Architectural-Trigger: öffentlicher Contract + Datenmodell; ~20–24 Dateien)
> Server-Evidenz: ReqogniLoom-Checkout `/home/hermes/repos/ReqogniLoom` (read-only), Version `1.9.0-beta.10`
> Dokument: `docs/specs/2026-12-07-reqogniloom-activation-spec.md`

## Rev. 3 (2026-12-07)

- **Snapshot-Basis ist der Tag `v1.9.0-beta.10`, nicht der Checkout-HEAD.** Der Tag hat **318 Tools / 50 Präfixe**; HEAD `v1.9.0-beta.10-406-g9ac8b63e1` hat 366 Tools/50 Präfixe und ist **nicht** die Basis. HEAD-only-Tools dürfen in keiner Allow-/Blockliste, keinem Beispiel und keiner Test-Erwartung auftauchen.
- Vendoring: `git -C <ReqogniLoom-Checkout> show v1.9.0-beta.10:docs/agent-templates/tool-manifest.json`; `snapshot.server_version: "1.9.0-beta.10"`, `snapshot.source_commit: "48153ad5d7a9240e4a6674352d2cedc05f188a7c"` (Tag-Commit), `snapshot.note` verweist auf ReqogniLoom #2310.
- Upstream `generated_from: reqogniloom==unknown` wird verbatim übernommen; die belastbare Version liefert der Tag-Commit, nicht dieses Feld (ReqogniLoom #2310).
- Alle Zahlen der Migration (13-Domänen-Summe, Rollen-Näherungen, AC-2/AC-5) sind auf den Tag-Stand 318 gerechnet. Die frühere 138/366-Angabe war HEAD-basiert und entfällt.

## Problem

Die ReqogniLoom-Anbindung in agent-meta ist heute ein Bündel widersprüchlicher Quellen. Vier Befunde, alle am Code belegt:

1. **Zwei inkompatible Env-Verträge.** Katalog-Server `reqogniloom` (`config/plugin-catalog.yaml:151`) verlangt `MCP_REQOGNILOOM_URL` + vier weitere `MCP_REQOGNILOOM_*` (`:256-261`); das externe Claude-Plugin verlangt `REQOGNILOOM_MCP_URL` (Guide `docs/guides/mcp/reqogniloom-setup.md:53`). Der Guide nennt als Workaround, **beide** Variablensätze zu setzen (`:52-54`) — genau das ist der belegte Env-Drift. Praktisch scheiterten beide Einbindungen in der Planungssession an fehlenden Variablen (`INVALID_CONFIG`), `sync.py` warnt nur (`mcp.duplicate-plugin`, `scripts/lib/mcp_health.py:60-103`) und rendert weiter.
2. **Auth- und Header-Drift.** Der Katalog sendet `Authorization: Bearer …` plus drei Identitäts-Header (`config/plugin-catalog.yaml:251-255`). Der Server akzeptiert genau **eine** Credential — `Authorization: Bearer <reqlo_*>` **oder** `X-API-Key: <reqlo_*>` (`backend/mcp_server/protocol_handler.py:545-562`; SSE-Pfad `views.py:1050-1062`) — und die drei Header sind **dekorativ**: ein Server-Test belegt, dass sie die aufgelöste Identität nie erreichen (`backend/mcp_server/tests/test_mcp_workspace_id_header_decorative.py:127`). Der Setup-Guide behauptet zusätzlich ein Schlüsselpräfix `rf_` (`docs/guides/mcp/reqogniloom-setup.md:19`), das der Server nicht akzeptiert.
3. **Die Tool-Allowlist ist eine 54-Zeilen-Momentaufnahme.** `tools.allowed` (`config/plugin-catalog.yaml:161-215`) listet 54 Einzeltools (der Issue-Text nennt 55 — gemessen sind es 54), `tools.blocked` 18 (`:216-234`). Der Server hat am gepinnten Tag `v1.9.0-beta.10` 318 Tools in 50 Präfix-Gruppen (`docs/agent-templates/tool-manifest.json`, `tool_count: 318`; HEAD hat 366, siehe Rev. 3). Jedes Server-Update lässt die Liste verrotten; sie ist weder vollständig noch prüfbar.
4. **Kein Rollen-Opt-in außer `e2e-tester`.** `mcp-servers:` existiert genau einmal (`config/role-defaults.yaml:344-345`, playwright). ReqogniLoom-Tools sind damit für `requirements`, `validator`, `planner`, `concept-specifier`, `concept-architect`, `knowledge-querier` nicht gebunden, obwohl genau diese Rollen die Domäne brauchen.

Dazu drei belegte Drifts, die mit demselben Contract verschwinden:

- Der Guide verweist auf Secrets-Einträge (`:25-27`), die im Template **nicht existieren**: `templates/configs/mcp-secrets.local-template.yaml` hat keinen ReqogniLoom-Abschnitt (nur ReqFlow, `:33-38`) — und ReqFlow ist ein anderes Produkt mit `rf_`-Keys.
- Der Guide beschreibt den Doppel-Einbindungs-Sonderfall in Prosa (`:50-54`), der nach der Vereinheitlichung technisch behandelt wird.
- `/home/hermes/repos/ReqogniLoom/docs/api/MCP-SURFACE.md:138-191` dokumentiert 50 Gruppen mit anderen Zahlen als das Manifest: die Server-Doku driftet, das **Manifest** ist die belastbare Quelle.

## Ziel

Ein kanonischer Aktivierungs-Contract für agent-meta, der aus **einer** Datenquelle (dem vendorten Manifest) ableitbar, per `--validate` prüfbar und pro Rolle zuschneidbar ist:

1. **Ein Secret, ein URL-Var, ein Auth-Header.** `REQOGNILOOM_API_KEY` + `MCP_REQOGNILOOM_URL`, Auth ausschließlich `X-API-Key`. Keine Identitäts-Header.
2. **Domain-Allowlist statt Tool-Liste.** Rollen optieren über Tool-*Domänen* (Präfixe) ein; die Domäne expandiert zur Renderzeit deterministisch zu `mcp__reqogniloom__<tool>`-Namen. Einzelne Tools bleiben blockierbar.
3. **Plugin bevorzugt, Katalog als Fallback** — entschieden über Capability-Daten, ohne Provider-Literal im Code.
4. **Manifest als Beweisquelle**: vollständig vendort, versioniert, mit Konsistenztest gegen `allowed`/`blocked`/Rollen.
5. **Setup-Guide driftet nicht mehr**: ein Doc-Consistency-Test koppelt Guide und Katalog.
6. **Bestehende Deny-/Guardrail-Konsumenten bleiben versorgt**: der Wechsel auf Domänen darf `admin.*`/`user.*`/`permissions.*` nicht stillschweigend entsperren (siehe IC-2).

## Nicht-Ziele

- Keine Änderung am ReqogniLoom-Server (Checkout read-only, nie modifiziert).
- Keine Laufzeit-Durchsetzung der Allowlist auf Client-Seite jenseits der generierten Agent-Tool-Listen, der nativen `permissions.deny`-Regeln und der always-on-Guardrails; serverseitige RBAC bleibt autoritativ.
- Kein automatisches Aktivieren von ReqogniLoom für Projekte (`enabled-by-default: false` bleibt).
- Kein Netzwerk-Call in `--validate` (bestehende Regel, `scripts/lib/mcp_health.py:445-459`).
- Kein generischer „Plugin-Server"-Mechanismus über die vorhandene Capability `external_plugins_file` und den vorhandenen `provider-skip` hinaus; kein Provider-Name im Syncer.
- Keine Migration bestehender Consumer-`secrets.local.yaml` per Skript (nur WARN + Emitter-Alias, IC-9).
- Kein `write`-Feinfilter als Pflichtfeld — optional `mcp-allow-write: false` (IC-4), Default bleibt „alles".

## Klassifikation

| Kriterium | Befund |
|---|---|
| Dateizahl | ~20–24 (Katalog, Role-Defaults, Generator, neues Manifest-Modul, Deny-/Guardrail-Konsumenten, Validate-Wiring, Guide, Secrets-Template, Lazy-Rule, Presets, `docs/INDEX.md`, Manifest-JSON, 6–7 Testdateien, CHANGELOG) |
| Contract | ja — Env-Namen, Auth-Header, Tool-Oberfläche sind öffentliche Consumer-Schnittstellen |
| Datenmodell/Schema | ja — `tools`-Block im Katalog + `mcp-tool-domains` in `role-defaults.yaml` |
| Subsysteme | config-Registry, Agent-Generator, MCP-Deny, MCP-Health/Validate, Docs/Consistency, Skill-Channel |
| **Ergebnis** | **L, Architectural-Trigger** → Spec + Review-Loop + Approval, dann Plan |

## Interface Contracts

### IC-1: Katalog-Eintrag `reqogniloom` (die eine Quelle)

Datei `config/plugin-catalog.yaml` (Eintrag ab `:151`). Zielzustand:

```yaml
reqogniloom:
  kind: mcp-server
  enabled-by-default: false
  external-plugin-id-prefix: reqogniloom@      # bleibt: Capability-Anker (#1261)
  plugin-preferred: true                       # neu: Server hat ein Plugin-Zwilling
  tools:
    blocked_tools: [...]                        # Server-weite Sperre, siehe IC-2
    allowed_tools: []                           # optional, server-weite Ausnahme
  connection:
    type: sse
    url: '{{MCP_REQOGNILOOM_URL}}/mcp/sse/'
    auth-contract: single-credential          # opt-in für mcp.connection-header
    headers:
      X-API-Key: '{{REQOGNILOOM_API_KEY}}'     # genau eine Credential
  secrets: [MCP_REQOGNILOOM_URL, REQOGNILOOM_API_KEY]
  secrets-deprecated: [MCP_REQOGNILOOM_API_KEY]
```

Regeln:

- **Kein `allowed_domains` auf Server-Ebene.** Das Ceiling ist die Vereinigung der Rollen-Domänen; ein handgepflegtes Server-Ceiling wäre eine zweite driftende Liste (Review-Blocker F1). Der Katalog deklariert nur, was **immer** gesperrt ist.
- `tools.allowed`/`tools.blocked` entfallen für den Framework-Katalog ersatzlos. Für Consumer-/Projektkataloge bleibt die Legacy-Form **rückwärtskompatibel**: die drei Sperr-Konsumenten (IC-2) lesen `tools.blocked_tools` zuerst und fallen auf `tools.blocked` zurück; stehen beide Schlüssel im Eintrag, gilt die Union, damit keine Sperre verloren geht. `--validate` meldet die reine Legacy-Form als WARNING (`mcp.legacy-tool-keys`), einen Eintrag mit **beiden** Schlüsselformen als ERROR (mehrdeutig, kein stiller Vorrang).
- `connection.headers` enthält **genau einen** Credential-Header; jeder weitere `Authorization`/`X-*-ID`-Header ist ein ERROR (`mcp.connection-header`). Der Check ist opt-in über `connection.auth-contract: single-credential` und läuft nur für Server, die diesen Schlüssel deklarieren — kein Server-Name im Code; nicht deklarierende Server behalten ihre (unverifizierten) Header-Semantiken.
- `secrets` ist die vollständige Liste der Pflicht-Variablen; `secrets-deprecated` wird aufgelöst (IC-9), aber mit `mcp.secret-deprecated` gewarnt (ein Minor-Zyklus, Q2). Die drei Identitäts-Variablen (`…_PROJECT_ID`, `…_USER_ID`, `…_WORKSPACE_ID`) sind **obsolet und ersatzlos**; `MCP_REQOGNILOOM_API_KEY` ist durch `REQOGNILOOM_API_KEY` ersetzt; `MCP_REQOGNILOOM_URL` bleibt. Damit entfallen 4 der 5 Altnamen.
- Der `agent-hint` (`:235-247`) wird auf Domänen-Leitfaden umgeschrieben (welche Domäne für welche Aufgabe) und enthält **keine** Einzeltool-Tabellen und keinen Doppel-Einbindungs-Absatz mehr.

### IC-2: `blocked_tools` bleibt die Sperrquelle für alle drei Konsumenten

Heute lesen drei Pfade `tools.blocked`, keiner davon ist der Agent-Generator (Review-Blocker F2):

| Konsument | Ort | Wirkung |
|---|---|---|
| Deny-Regeln | `scripts/lib/mcp_deny.py:51-64` (`build_mcp_deny_rules`), verdrahtet in `scripts/lib/sync_pipeline.py:1748` | native `permissions.deny`-Einträge (`mcp__server__tool`) + Hook-Fallback `mcp-deny.json` |
| Guardrails-Liste | `scripts/lib/registry_query.py:179-194` (`build_mcp_guardrails_list`) → `MCP_GUARDRAILS_LIST`, gerendert in `scripts/lib/context.py:2998-3001`, `:3181-3187` | always-on-Verbotsliste im Kontext |
| Skill-Body | `scripts/lib/mcp.py:70-82` (Kommentar `:63-65`: Block-Listen sind **Instruktion** und werden nie gedroppt) | Prosa im `mcp-reqogniloom`-Skill |

Contract: alle drei lesen künftig `tools.blocked_tools` (gleiche Semantik, neuer Key) und fallen auf das Legacy-`tools.blocked` zurück, wenn `blocked_tools` fehlt; stehen beide im Eintrag, gilt die Union (IC-1). Sie dürfen `allowed_domains` **nicht** interpretieren (Domänen sind Rollen-Sache). Regressionstest: die Deny-Regel-Menge und die Guardrail-Liste enthalten nach dem Umbau weiterhin jedes gesperrte Tool, mindestens `admin.*`, `permissions.*`, `user.*`, `audit.*`, `events.*`, `workspace.close|reactivate|delete`.

### IC-3: Manifest-Snapshot `config/mcp-manifests/reqogniloom.tool-manifest.json`

- Vollständige Kopie des Tag-Manifests `v1.9.0-beta.10` (`git -C <checkout> show v1.9.0-beta.10:docs/agent-templates/tool-manifest.json`; 318 Tools, `inputSchema` inklusive) mit **vorangestelltem** Header-Objekt:

```json
{ "snapshot": { "server": "reqogniloom", "server_version": "1.9.0-beta.10",
                "source": "reqogniloom/docs/agent-templates/tool-manifest.json",
                "source_commit": "48153ad5d7a9240e4a6674352d2cedc05f188a7c",
                "exported_with": "python manage.py export_tool_manifest",
                "vendored_at": "2026-12-07", "tool_count": 318, "prefix_count": 50,
                "note": "upstream generated_from is reqogniloom==unknown (ReqogniLoom #2310)" },
  "generated_from": "reqogniloom==unknown", "tool_count": 318, "tools": [ ... ] }
```

- `server_version` und `source_commit` sind **Pflichtfelder und dürfen nicht `null` bleiben** (AC-5); `source_commit` wird beim Vendoring aus dem **Tag-Commit** `48153ad5…` gefüllt (nicht aus dem Checkout-HEAD). Das Upstream-Feld `generated_from` ist `reqogniloom==unknown` (`tool-manifest.json:2`) und taugt nicht als Version — beide Felder bleiben erhalten (Upstream-Bug dokumentiert, nicht kaschiert).
- Update-Prozedur (manuell, kein Netzwerk): Checkout auf den Ziel-Tag bringen bzw. den Tag committen → `python manage.py export_tool_manifest` → kopieren → Header (Version aus dem Tag-`VERSION`, Tag-Commit-Hash, `note` mit ReqogniLoom #2310) setzen → `python scripts/sync.py --validate` → verschwundene Domänen sind ERRORs, bis Katalog/Rollen nachgezogen sind → Commit mit Diff-Zusammenfassung (`+N tools`, neue/entfernte Präfixe).
- Fehlender Snapshot ist ERROR (`mcp.manifest-missing`) — **aber nur für Server, die Domänen deklarieren** (Review-Minor F7): `playwright`/`honcho` haben kein Manifest und dürfen nicht rot werden.

### IC-4: Rollen-Opt-in (`config/role-defaults.yaml`)

```yaml
requirements:
  mcp-servers: [reqogniloom]
  mcp-tool-domains:
    reqogniloom: [requirement, needs, traceability]
  mcp-allow-write:              # optional, Default true
    reqogniloom: true
  mcp-blocked-tools:            # optional, rollenspezifische Verschärfung
    reqogniloom: [requirement.outdate]
```

- Rollen-Domänen sind die **einzige** Quelle der Erlaubnis; sie werden gegen das Manifest geprüft (0 Tools → ERROR `mcp.domain-unknown`). Kein Ceiling-Cross-Check (entfällt mit IC-1).
- Fehlt `mcp-tool-domains` bei gesetztem `mcp-servers`, ist das ein ERROR (`mcp.role-domains-missing`) — kein stiller Full-Server-Fallback, weil „alles" 318 Tools wären.
- `mcp-allow-write: false` filtert Domänen-Expansion auf Manifest-Tools mit `is_write: false` (Manifest-Feld existiert, `tool-manifest.json` je Tool). Default `true`.
- Präzedenz (Review-Minor F10), von stark nach schwach:

  | Ebene | Quelle | Wirkung |
  |---|---|---|
  | 1 | `.meta-config/project.yaml` `plugins.<server>.enabled: false` | Server komplett inaktiv, keine Tools |
  | 2 | `mcp-role-tool-overrides.<role>.<server>` (Projekt) | ersetzt die Rollen-Domänen vollständig |
  | 3 | `mcp-role-overrides.<role>` (Projekt, Server-Liste) | ersetzt `mcp-servers` der Rolle |
  | 4 | `role-defaults.yaml` `mcp-servers` + `mcp-tool-domains` | Rolle-Default |
  | 5 | Katalog `tools.blocked_tools` | Sperre, gewinnt gegen jede Erlaubnis |

- Startumfang (6 Rollen, bindend): `requirements`, `validator`, `planner`, `concept-specifier`, `concept-architect`, `knowledge-querier`. Weitere Rollen sind reine Datenänderung, kein Code.

### IC-5: Generator (`scripts/lib/agent_sync.py:263-306`)

- `resolve_mcp_tools_for_role(...)` expandiert Domänen über IC-6 statt `tools.allowed` zu lesen; Signatur und Rückgabetyp (`list[str]` mit `mcp__<server>__<tool>`) bleiben.
- Nur aktive Server tragen bei (`resolve_active_mcp_servers`, unverändert).
- `ManifestDomainError` erreicht den Render-Pfad nicht: der Sync-Aufruf fängt sie, loggt `mcp.manifest-domain` (ERROR im Validate, WARN im Sync) und lässt die Rolle ohne ReqogniLoom-Tools statt mit einer falschen Menge.
- Expansion läuft **einmal je Sync** und wird je Rolle aus dem geparsten Manifest bedient (kein Datei-Read pro Provider, Review-Frage 5); Ergebnisliste je Rolle sortiert und dedupliziert (Dedupe bleibt listenbasiert wie heute).

### IC-6: Domänen-Expansion (`scripts/lib/mcp_manifest.py`, neu)

```python
load_manifest(agent_meta_root: Path, server: str) -> dict      # liest IC-3, fail-closed
domains(manifest: dict) -> dict[str, list[str]]                # prefix -> tool names, sortiert
expand(allowed_domains, blocked_tools, allowed_tools,
       allow_write: bool, manifest) -> list[str]
```

- Domäne `d` expandiert zu `{t for t in manifest.tools if t.prefix == d}` — Match auf das Manifest-Feld `prefix`, nicht auf String-Splitting des Namens.
- Deterministisch: sortiert, keine Mengen-Iteration in Render-Reihenfolge.
- Fail-closed: unbekannte Domäne (0 Manifest-Tools mit diesem Präfix) → `ManifestDomainError(domain, known_domains)`. Kein „leer = alles".
- Effektive Menge: `((∪ allowed_domains ∪ allowed_tools) \ blocked_tools) ∩ manifest`, bei `allow_write: false` zusätzlich `∩ {is_write == false}`.
- `blocked_tools` gewinnt bewusst gegen Domänen (Overlap erlaubt und getestet, nicht verboten). `allowed_tools` ist additiv für enge Ausnahmen; jeder Eintrag muss im Manifest existieren, sonst ERROR.

### IC-7: Plugin-vs-Katalog-Auswahl (Capability-Daten, kein Provider-Literal)

Eingangsdaten, alle bereits vorhanden:

| Fakt | Ort |
|---|---|
| Provider hat ein Plugin-System + User-Datei | `config/ai-providers.yaml:13-17` (`external_plugins_file.path/enabled_key`) |
| Server hat einen Plugin-Zwilling | `config/plugin-catalog.yaml` (`external-plugin-id-prefix`) |
| Plugin ist aktiv | `enabledPlugins`-Mapping in dieser Datei (nur User-Ebene) |
| Server ist für einen Provider lokal nicht gewünscht | **`provider-skip`** (`config/plugin-catalog.yaml:149-150` Honcho-Präzedenz), konsumiert in `scripts/lib/mcp_provider_config.py:451-461` |
| Server ist im Katalog aktiv | `resolve_active_mcp_servers` (`scripts/lib/registry_query.py:126-154`) |

Entscheidung: `plugin-preferred: true` **und** Plugin nachweislich aktiv → der Katalog-Server wird für diesen Provider **nicht** emittiert (`skip_servers`), plus INFO `mcp.plugin-preferred`. Nicht nachweisbar (Datei fehlt, projekt-/lokale Aktivierung) → Katalog wird emittiert, `mcp.duplicate-plugin` bleibt WARN.

Präzedenz der drei Skip-Quellen (Review-Major F6), stark nach schwach:

1. `plugins.<server>.enabled: false` in `project.yaml` — Server inaktiv (kein Artefakt, keine Tools).
2. `provider-skip: [<Provider>]` im Katalog — Server für diesen Provider nicht emittiert (explizite Server-Aussage).
3. `plugin-preference` — Server für diesen Provider nicht emittiert, **weil** das Plugin ihn liefert (erkannt, nicht deklariert).

Testfall: Server trägt `provider-skip` **und** `plugin-preferred`, Plugin aktiv → genau eine Skip-Entscheidung, genau eine Log-Zeile (die des `provider-skip`), keine Doppel-Warnung.

**Präzisierung aus der Implementierung (PR C):** Jede gewinnende Regel protokolliert genau eine INFO-Zeile — `mcp.provider-skip` bei deklariertem Skip, `mcp.plugin-preferred` bei erkannter Plugin-Aktivierung. Die Entscheidung fällt in `scripts/lib/mcp_plugin_preference.py` (`skip_decision`/`resolve_skip_decisions`) einmal je (Server, Provider); `mcp.duplicate-plugin` bleibt ausschließlich für Einträge ohne `plugin-preferred`, die weiterhin neben ihrem Plugin emittiert werden.

Warum **nicht** `config/provider-capabilities.yaml`: dessen Keys sind provider-skopiert und werden per Invariant-Test auf Vollständigkeit je Provider geprüft (`config/provider-capabilities.yaml:89-129`); ein server-skopierter Schalter gehört dort nicht hin.

**Bekannte Grenze (Review-Major F3):** Der Plugin-Pfad bindet die Tool-Oberfläche serverweit (das Plugin registriert den MCP-Server für die Session, nicht pro Agent-Frontmatter). Für Plugin-Nutzer gilt daher **kein** Rollen-Narrowing; Domänen-Opt-in wirkt nur auf dem Katalog-Pfad. Das ist eine bewusste Entscheidung (Plugin bevorzugt) und wird im Guide und in den Risiken (R4) ausgewiesen, nicht versteckt.

### IC-8: `--validate`-Findings (Severity, Meldung, Ort)

| Check-ID | Severity | Bedingung |
|---|---|---|
| `mcp.manifest-missing` | ERROR | Snapshot fehlt/unlesbar **und** ein Server deklariert Domänen |
| `mcp.manifest-integrity` | ERROR | `snapshot.tool_count != len(tools)`, doppelte Namen, Tool ohne `prefix`, leeres `server_version`/`source_commit` |
| `mcp.domain-unknown` | ERROR | deklarierte Domäne hat 0 Manifest-Tools (Meldung nennt Domäne **und** die bekannten) |
| `mcp.tool-unknown` | ERROR | `blocked_tools`/`allowed_tools`-Eintrag nicht im Manifest |
| `mcp.role-domains-missing` | ERROR | Rolle hat `mcp-servers: [reqogniloom]`, aber keine Domänen |
| `mcp.legacy-tool-keys` | WARNING / ERROR | WARNING: Eintrag hat nur die Legacy-Form (`tools.blocked`/`tools.allowed` ohne `*_tools`) — Consumer-Kataloge bleiben funktionsfähig, die Sperre greift weiter. ERROR: beide Schlüsselformen im selben Eintrag (mehrdeutig, kein stiller Vorrang) |
| `mcp.secret-deprecated` | WARNING | nur `secrets-deprecated`-Variable gesetzt |
| `mcp.connection-header` | ERROR | Server deklariert `connection.auth-contract: single-credential` **und** `connection.headers` trägt mehr als eine Credential oder einen `X-*-ID`-Header |
| `mcp.plugin-preferred` | INFO | Katalog-Server wegen aktivem Plugin übersprungen |
| `mcp.provider-skip` | INFO | Katalog-Server wegen `provider-skip` nicht emittiert (genau eine Entscheidung je Server/Provider) |

Alle Checks strukturell, ohne Netzwerk, ohne Secret-Echo — im Stil von `validate_mcp_health` (`scripts/lib/mcp_health.py:436-527`). Katalogwerte ohne JSON-Schema werden über `scripts/lib/consistency/artifact_contracts.py` geprüft (Präzedenz: `check_mcp_connection_keys`, `:95`).

### IC-9: Secret-Kanonisierung im Emitter (Review-Major F5)

`scripts/lib/mcp_provider_config.py:55-68` (`_subst_with_placeholder`) ersetzt nur exakte Variablennamen. Damit `AC-13` überhaupt erreichbar ist:

- Der Emitter löst `secrets-deprecated` beim Schreiben der Provider-Config auf: fehlt der kanonische Name, wird der Alias aus `secrets.local.yaml`/ENV gelesen und als `${REQOGNILOOM_API_KEY}`-Referenz emittiert (nie der Wert, nie ein zweiter Platzhalter im Artefakt).
- Fehlt beides, bleibt der Platzhalter stehen (heutiges Verhalten) und `mcp.secret-empty` warnt.
- Kanonisierung ist **Emitter-Sache**, nicht Loader-Sache: `secrets.local.yaml` bleibt unverändert, die Botschaft ist `mcp.secret-deprecated` mit dem Zielnamen.
- Test prüft die **emittierte** Datei (nicht nur das Warn-Log): Alias gesetzt → Provider-Config referenziert den kanonischen Namen.

### IC-10: Doc-Consistency (Guide ↔ Katalog ↔ Manifest)

Neuer Test `tests/test_reqogniloom_setup_guide_consistency.py` (Severity ERROR). Sechs Assertions, verteilt über die PRs (F4):

1. Mengen-Gleichheit: die im Guide genannten Variablen == `secrets` des Katalogs (keine fehlende, keine überzählige im Guide-Codeblock). *(PR A)*
2. Verbotene Namen: `MCP_REQOGNILOOM_{PROJECT,USER,WORKSPACE}_ID` kommen in `docs/`, `rules/`, `templates/`, `config/` nicht mehr vor (Ausnahme: `CHANGELOG.md`, `knowledge/sources/**` als Historie). *(PR A)*
3. Auth: Guide nennt `X-API-Key` und **nicht** `Authorization: Bearer`; Schlüsselpräfix ist `reqlo_`, nicht `rf_`. *(PR A)*
4. Endpoint: Guide nennt `{Basis-URL}/mcp/sse/` (nicht `/mcp/` allein als SSE). *(PR A)*
5. Domänen: die Guide-Tool-Tabelle nennt exakt die Domänen der sechs Rollen-Sets, keine Einzeltools. *(PR B — Domänen existieren erst dort)*
6. Secrets-Template: `templates/configs/mcp-secrets.local-template.yaml` enthält einen ReqogniLoom-Abschnitt mit genau diesen zwei Namen (heute fehlt er vollständig). *(PR A)*

## Datenfluss

```
vendor snapshot (IC-3) ──► mcp_manifest.expand (IC-6) ──► effective_tools(role)
                                   ▲                            │
role-defaults (IC-4) ──────────────┘                            ▼
catalog blocked_tools (IC-1) ──────────────────────► agent_sync.resolve_mcp_tools_for_role
                                                                │
                                                                ├─► Agent-Frontmatter tools: [...]
                                                                ├─► mcp_deny.build_mcp_deny_rules (permissions.deny)
                                                                ├─► registry_query.build_mcp_guardrails_list
                                                                └─► mcp.py Skill-Body (agent-hint)

catalog connection (IC-1) + Emitter-Alias (IC-9) ─► Provider-MCP-Config (X-API-Key, URL+/mcp/sse/) ─► Server
plugin erkannt (IC-7) ────────────────────────────► Katalog-Eintrag für diesen Provider übersprungen (INFO)
```

## Migration des bestehenden 54-Tool-`allowed`-Blocks

Der Block `config/plugin-catalog.yaml:161-215` wird vollständig durch Rollen-Domänen ersetzt. Jeder heutige Eintrag verschwindet als Einzelzeile, weil seine Domäne ihn abdeckt:

| Domäne | heutige Einträge (entfallen als Einzelzeile) | Tools im Manifest |
|---|---:|---:|
| `requirement` | 8 | 15 |
| `architecture` | 7 | 9 |
| `test` | 9 | 14 |
| `needs` | 5 | 8 |
| `adr` | 4 | 7 |
| `risk` | 4 | 7 |
| `issue` | 4 | 7 |
| `glossary` | 4 | 7 |
| `ai_derivation` | 3 | 6 |
| `artifact` | 2 | 6 |
| `traceability` | 2 | 7 |
| `prompt_template` | 1 | 4 |
| `workspace` | 1 | 8 |
| **Summe** | **54** | **105** |

Der `blocked`-Block (`:216-234`, 18 Einträge) wird zu `tools.blocked_tools` und bleibt inhaltlich vollständig:

- **notwendig:** `workspace.close`, `workspace.reactivate`, `workspace.delete`.
- **strukturell von keiner Rolle erreichbar, dennoch geführt** (Defense-in-Depth, Test erlaubt Redundanz): `permissions.*` (4), `admin.*` (3), `audit.query`, `audit.ai_review`, `events.*` (2), `user.create`, `user.assign_role`, `user.list`, `user.deactivate`.

**Konsequenz, die im Plan nicht verloren gehen darf:** Domänen sind gröber als die 54er-Liste. Allein `requirement` liefert 15 statt 8 Tools; Rollen-Sets mit 3 Domänen liegen bei 30–40 gebundenen Tools. Von den 13 geprüften Default-Sperren existiert am gepinnten Tag nur `workspace.llm_system_prompt`; die übrigen 12 sind HEAD-only und entfallen ersatzlos. `workspace.llm_system_prompt` wird deshalb zusätzlich **server-weit gesperrt** (war nicht in der 54er-Liste).

Bewusst weiterhin erlaubt (waren es heute schon und existieren am Tag): `adr.delete`, `risk.delete`, `issue.delete`, `glossary.delete`, `requirement.outdate`, `requirement.reactivate`. Außerhalb jeder Rollen-Domäne (Beispiel für rollenspezifische Sperre): `baseline.rollback_apply`.

Rollen-Defaults (Vorschlag, bewusst schmal — Q4):

| Rolle | Domänen | `allow_write` | gebundene Tools (abgeleitet, nicht handgepflegt) |
|---|---|---|---|
| `requirements` | requirement, needs, traceability | true | 30 |
| `validator` | requirement, traceability, test | **false** | 11 (nur `is_write: false`) |
| `planner` | requirement, architecture, work_item, milestone | true | 40 |
| `concept-specifier` | requirement, architecture, glossary | true | 31 |
| `concept-architect` | architecture, requirement, adr, risk | true | 38 |
| `knowledge-querier` | artifact, requirement, glossary, summary | **false** | 10 |

Die Zahlen in der letzten Spalte sind **Näherungen aus dem Manifest** und werden im Test berechnet, nicht in der Spec gepflegt (AC-2 prüft die Ableitung, keine Konstante).

## Acceptance Criteria

- **AC-1** `config/plugin-catalog.yaml` enthält für `reqogniloom` genau zwei Secrets (`MCP_REQOGNILOOM_URL`, `REQOGNILOOM_API_KEY`), genau einen Credential-Header (`X-API-Key`), keinen `Authorization`-Header und keinen `X-{Project,User,Workspace}-ID`-Header.
- **AC-2** Kein `tools.allowed`/`tools.blocked`/`allowed_domains` mehr im Katalog-Eintrag; `tools.blocked_tools` vorhanden. Die Zahl der von den sechs Rollen erreichbaren Tools wird im Test aus dem Snapshot berechnet und gegen ein gepflegtes Erwartungsintervall geprüft (Change-Detector, kein Blocker bei Server-Updates).
- **AC-3** Setup-Guide nennt `reqlo_`-Präfix, `X-API-Key`, `{URL}/mcp/sse/`, genau die zwei Secrets und keine Identitäts-Header; `templates/configs/mcp-secrets.local-template.yaml` hat den ReqogniLoom-Abschnitt mit denselben zwei Namen.
- **AC-4** Der Doc-Consistency-Test (IC-10) schlägt fehl, wenn im Guide eine Variable fehlt/überzählig ist, ein verbotener Header oder das falsche Präfix genannt wird — nachgewiesen durch einen Negativtest (Fixture mutieren, Erwartung: ERROR).
- **AC-5** `config/mcp-manifests/reqogniloom.tool-manifest.json` enthält 318 Tools, 50 Präfixe, `snapshot.server_version` und `snapshot.source_commit` **nicht leer**; `snapshot.tool_count == len(tools)`; die `tools`-Liste ist **semantisch** gleich dem Upstream-Manifest (`json.load`-Vergleich der Objekte, kein Byte-Vergleich nach Reserialisierung).
- **AC-6** `expand()` ist deterministisch (zweifacher Aufruf, gleiche Reihenfolge) und fail-closed: unbekannte Domäne → `ManifestDomainError` mit Domänenname und bekannter Liste; `--validate` meldet `mcp.domain-unknown` (ERROR).
- **AC-7** `blocked_tools` überschreibt eine erlaubte Domäne (`workspace.delete` bleibt trotz `workspace`-Domäne gesperrt); `allowed_tools` ergänzt eine nicht erlaubte Domäne; `mcp-allow-write: false` liefert ausschließlich `is_write: false`-Tools; alle drei Verhalten sind getestet.
- **AC-8** Jeder `blocked_tools`/`allowed_tools`-Eintrag existiert im Manifest; ein Tippfehler ist `mcp.tool-unknown` (ERROR).
- **AC-9** Rolle mit `mcp-servers: [reqogniloom]` ohne `mcp-tool-domains` ist ERROR (`mcp.role-domains-missing`); die Präzedenzmatrix aus IC-4 ist zeilenweise getestet (Projekt-Deaktivierung > Tool-Override > Server-Override > Rollen-Default > Server-Sperre).
- **AC-10** Die sechs Kernrollen tragen `mcp-servers: [reqogniloom]` + `mcp-tool-domains`; generierte Frontmatter enthalten ausschließlich `mcp__reqogniloom__<tool>`-Namen aus ihrer effektiven Menge (Drift-Test über alle generierten Agenten).
- **AC-11** `build_mcp_deny_rules` und `build_mcp_guardrails_list` enthalten nach dem Umbau weiterhin **jedes** gesperrte Tool (mindestens `admin.*`, `permissions.*`, `user.*`, `audit.*`, `events.*`, `workspace.close|reactivate|delete`); der Skill-Body (IC-2) ebenso — drei getrennte Assertions.
- **AC-12** Ist das Plugin für einen Provider nachweislich aktiv, wird der Katalog-Server für diesen Provider nicht emittiert und `mcp.plugin-preferred` (INFO) geloggt; ist es nicht nachweisbar, bleibt es beim heutigen Verhalten (WARN `mcp.duplicate-plugin`, Eintrag emittiert). Die Präzedenz `plugins.enabled` > `provider-skip` > `plugin-preferred` ist getestet (Server mit `provider-skip` **und** `plugin-preferred` → genau eine Entscheidung, genau eine Log-Zeile).
- **AC-13** Kein Provider-Name im Syncer-Code: die Auswahl ist ausschließlich aus `external_plugins_file`, `external-plugin-id-prefix`, `provider-skip` und dem Aktivierungs-Dict abgeleitet (Test mit zwei synthetischen Providern).
- **AC-14** Ein Consumer mit nur `MCP_REQOGNILOOM_API_KEY` erhält eine **emittierte** Provider-Config, die den kanonischen Namen referenziert (IC-9), plus `mcp.secret-deprecated` (WARNING); ohne beide Variablen bleibt der Platzhalter stehen und `mcp.secret-empty` warnt. Kein stiller Bruch.
- **AC-15** `--validate` bleibt netzwerkfrei und gibt bei fehlendem Manifest (nur für Domänen-Server), ungültigen Domänen und fehlenden Rollen-Domänen ERRORs statt Exceptions aus; Server ohne Manifest (`playwright`, `honcho`) erzeugen **keinen** `mcp.manifest-missing`-Fehler.
- **AC-16** Der Lazy-Skill-Pfad bleibt lazy: `rules/1-generic/use-lazy-rules.md:20` behält die Zeile `mcp-reqogniloom`; der generierte Skill-Body (aus dem Katalog-`agent-hint`, `scripts/lib/mcp.py:84`) enthält keine Einzeltool-Tabelle, und jede genannte Domäne existiert im Manifest (Test).
- **AC-17** `docs/INDEX.md` listet diese Spec; `sync.py --validate` und `--validate-spec-plan` sind grün; `sync.py --check` erzeugt auf `main`-Basis keinen unerwarteten Drift (agent-meta selbst hat ReqogniLoom deaktiviert: `.meta-config/project.yaml:89-90`).

### Threat-Model-Kurzfassung (Review-Info F11)

1. **Was bauen wir?** Eine Domänen-Allowlist mit Manifest als Beweisquelle, einheitlicher Credential und Plugin/Katalog-Auswahl.
2. **Was kann schiefgehen?** (a) Domänen sind gröber als die 54er-Liste → neue Schreib-/Löschpfade in Rollen (R1); (b) der Katalog-Eintrag ist ein `reqlo_*`-Key mit Workspace-Rechten — ein Leak ist heute schon der Worst Case, wird durch genau eine Credential aber *einfacher* zu handhaben und *leichter* zu teilen (Mitigation: `chmod`/gitignore unverändert, Guide nennt Viewer-Key für Lese-Rollen); (c) Plugin-Pfad umgeht jedes Rollen-Narrowing (IC-7, R4); (d) ein veraltetes Manifest lässt Domänen stillschweigend schrumpfen (R3 — Update-Prozedur + Integritätstest).
3. **Mitigationen?** Default-Blockliste (13 neue Sperren), `mcp-allow-write: false` für Lese-Rollen, Deny-Regeln/Guardrails bleiben (IC-2), fail-closed Validierung, keine `admin.*`/`user.*`-Domäne in irgendeinem Rollen-Set.
4. **Konsequenzen bei Fehlbedienung?** Schlimmstenfalls ein Rollen-Set, das Schreib-Tools erreicht, die es heute nicht hat — sichtbar im Diff der generierten Frontmatter, blockierbar per `blocked_tools` ohne Codeänderung; serverseitige RBAC bleibt die letzte Grenze.

## Risiken

- **R1 — Expansion weitet Rechte.** Domänen sind gröber als Einzelnamen: `requirement` 15 statt 8, `test` 14 statt 9. Gegenmittel: schmale Rollen-Sets, `mcp-allow-write: false`, die tag-verfügbare Default-Sperre `workspace.llm_system_prompt`, AC-11.
- **R2 — Frontmatter-Wachstum.** 6 Rollen × 10–40 Tools; Kontextbudget und Tool-Auswahlqualität sinken. Gegenmittel: 3–4 Domänen je Rolle, Read-Filter, Messung im Plan; hartes Cap pro Rolle als Option (Q9).
- **R3 — Manifest rot.** Snapshot ist eine Kopie; ohne Update-Prozedur veraltet er leise. Gegenmittel: Header mit Version/Commit (nicht `null`), Integritätstest, Update-Schritt im Guide.
- **R4 — Plugin-Pfad umgeht das Rollen-Ceiling.** Bewusst (Plugin bevorzugt), aber es ist ein Sicherheits- und Erwartungsbruch: Plugin-Nutzer bekommen alle 318 Tools. Gegenmittel: im Guide und in `mcp.plugin-preferred` sichtbar, Risiko akzeptiert (Q3a).
- **R5 — Durchsetzung.** Sperren wirken über Frontmatter, `permissions.deny` und Guardrails; ein Agent mit Shell könnte MCP-Tools anders erreichen. Serverseitige RBAC bleibt die Grenze (Nicht-Ziel).
- **R6 — Test-Brüchigkeit.** Goldens/Hashes mit Tool-Namen und die drei Konsumenten-Assertions müssen mitgeführt werden; Rebaseline je PR.
- **R7 — `generated_from: reqogniloom==unknown`.** Upstream liefert keine Version; unsere Version stammt aus dem Checkout. `source_commit` ist die belastbare Angabe.

## Offene Fragen

| # | Frage | Default (falls keine Antwort) |
|---|---|---|
| Q1 | URL-Var: `MCP_REQOGNILOOM_URL` behalten (kein Bruch, 4 von 5 Altnamen entfallen) oder auf Plugin-Namen `REQOGNILOOM_MCP_URL` vereinheitlichen? | **Behalten** (`MCP_REQOGNILOOM_URL`); Plugin-Var bleibt plugin-eigen, wird nur dokumentiert |
| Q2 | Wie lange bleibt `MCP_REQOGNILOOM_API_KEY` als Alias lesbar (Emitter-Alias, IC-9)? | Ein Minor-Zyklus, WARN; Entfernen im nächsten Major |
| Q3 | Ist der Verlust des Rollen-Narrowings auf dem Plugin-Pfad akzeptiert (IC-7, R4)? | Ja, Plugin bleibt bevorzugt; im Guide als Grenze benannt |
| Q3a | Falls nein: `plugin-preferred` herabstufen, sobald eine Rolle ein Domänen-Set deklariert? | Nein (würde die Nutzerentscheidung „Plugin bevorzugt" aushebeln) |
| Q4 | Sind die sechs Rollen-Sets (3–4 Domänen, zwei Rollen read-only) richtig geschnitten? | Wie vorgeschlagen; reine Datenänderung später |
| Q5 | Manifest-Namensschema `config/mcp-manifests/<server>.tool-manifest.json` für alle Server? | Ja, Schema generisch; Pflicht erst, wenn ein Server Domänen deklariert |
| Q6 | Wo lebt die Secret-Kanonisierung? | Emitter (`mcp_provider_config`, IC-9); Loader und `secrets.local.yaml` bleiben unverändert |
| Q7 | Läuft `expand()` je Sync oder je Provider? | Einmal je Sync, Manifest geparst, je Rolle expandiert (IC-5) |
| Q8 | Reicht das Kontextbudget für 6 Rollen × 10–40 Tools, oder braucht es ein hartes Cap? | Messen im Plan; Cap nur bei Überschreitung des Rollen-Budgets |
| Q9 | Soll `MCP-SURFACE.md`-Drift als Issue an ReqogniLoom gemeldet werden? | Ja, `feedback`-Issue, nicht in diesem Scope |
| Q10 | Sollen die drei Identitäts-Variablen repo-weit (inkl. `CHANGELOG`-Historie) verboten werden? | Nein: Verbot gilt für `docs/`, `rules/`, `templates/`, `config/`; Historie bleibt |

## PR-Split (3 PRs)

| PR | Inhalt | Issues | Abhängigkeit |
|---|---|---|---|
| **A — Contract** | IC-1 (Katalog: ein Secret, ein URL-Var, `X-API-Key`, Header raus, `secrets-deprecated`), IC-9 Emitter-Alias, IC-8-Teilmenge (`legacy-tool-keys`, `connection-header`, `secret-deprecated`), Guide-Teile Auth/Secrets/Endpoint, Secrets-Template, Doc-Test-Teile 1–4 + 6, `docs/INDEX.md` | #1261 (Contract-Hälfte) | — |
| **B — Manifest + Domänen** | IC-3 Snapshot, IC-6 Modul, IC-4 Rollen (6), IC-5 Generator, IC-2 Deny-/Guardrail-/Skill-Konsumenten, Migration `allowed`→Rollen-Domänen + `blocked_tools`, IC-8-Rest, Doc-Test-Teil 5 (Guide-Domänentabelle), Konsistenz-/Drift-Tests, Rebaseline | #1264 | A (Katalogform) |
| **C — Plugin bevorzugt + Lazy** | IC-7 Skip-Pfad inkl. `provider-skip`-Präzedenz + INFO, `mcp.duplicate-plugin`-Botschaft, `agent-hint`-Rewrite (Domänen), Lazy-Skill-Entscheidung AC-16, Guide-Nachtrag Plugin-Pfad + Grenze (R4) | #1265 | A, B |

Begründung: A ist ohne Domänenmodell reviewbar (Contract/Security) und für sich grün; B ist der Datenmodell-PR mit Rebaseline und den drei Sperr-Konsumenten; C ist Verhaltensänderung (Render-Skip) und Doku. Die Guide-Domänentabelle wandert bewusst nach B (Review-Major F4) — in A gibt es noch keine Domänen.

## Lazy-Skill-Entscheidung

`rules/1-generic/use-lazy-rules.md:20` (`mcp-reqogniloom`) **bleibt lazy**: 318 Tools/50 Domänen gehören nicht ins always-on-Kontextfenster. Der Body stammt aus dem Katalog-`agent-hint` (`scripts/lib/mcp.py:84`, Preset `config/rules-presets.yaml:147-149`). Inhalt wird auf Domänen-Leitfaden umgestellt (keine Tool-Tabellen), damit er nicht mit dem Manifest driftet; AC-16 prüft die Domänennamen gegen den Snapshot. Der Doppel-Einbindungs-Absatz entfällt aus dem Skill (er wird jetzt technisch behandelt).

## Review Runde 1 (concept-reviewer, 2026-12-07)

`VERDICT: CHANGES_REQUESTED` — zwei Blocker, fünf Major, fünf Minor/Info. Einarbeitung in Rev. 2:

| Finding | Schwere | Auflösung |
|---|---|---|
| F1 Server-Ceiling (13) vs. Rollen-Domänen (24) widersprüchlich | BLOCKER | Server-Ceiling **gestrichen** (IC-1); Rollen-Domänen sind die einzige Erlaubnisquelle, AC-9/AC-10 umgestellt, Zahlen nicht mehr handgepflegt (AC-2) |
| F2 `tools.blocked`-Konsumenten (Deny, Guardrails, Skill) unerwähnt | BLOCKER | IC-2 + AC-11 (drei Assertions) |
| F3 Plugin-Pfad umgeht Rollen-Narrowing | MAJOR | IC-7 „Bekannte Grenze" + R4 + Q3/Q3a |
| F4 PR A enthält Domänen-Doku, ist nicht eigenständig grün | MAJOR | IC-10.5 + AC-4-Domänenteil nach PR B, AC-17 aufgeteilt |
| F5 AC-14 ohne Emitter-Alias nicht erreichbar | MAJOR | IC-9 (Emitter-Kanonisierung) + AC-14 prüft die emittierte Datei |
| F6 `provider-skip` als dritte Skip-Quelle fehlt | MAJOR | IC-7 Präzedenz + AC-12 Testfall „beides gesetzt" |
| F7 `mcp.manifest-missing` unscoped | MINOR | IC-3/IC-8: nur für Server mit Domänen; AC-15 |
| F8 Anker (`docs/agent-templates/…` liegt im ReqogniLoom-Checkout), INVALID_CONFIG-Behauptung | MINOR | Pfade präfixiert, Aussage auf belegten Workaround (`:52-54`) umgestellt |
| F9 AC-5 Byte- vs. Semantik-Vergleich, `<hash>`-Platzhalter | MINOR | Semantik-Vergleich, `source_commit: null` als Pflichtfeld mit AC |
| F10 Präzedenz über vier Ebenen undefiniert | MINOR | IC-4-Präzedenzmatrix + AC-9 zeilenweise |
| F11 kein Threat-Model, kein AC gegen destruktive Tools | INFO | Threat-Model-Kurzfassung + Default-Blockliste + AC-2/AC-7/AC-11 |

## Trace-Anker

spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07
