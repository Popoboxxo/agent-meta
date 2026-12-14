# agent-meta Hermes-Plugin + Hermes-Provider-Ausbau inkl. Fleet-Anbindung — Concept

> Status: PROPOSED
> concept-id: CONCEPT-hermes-plugin-provider
> Datum: 2026-12-14
> Rev. 2 (2026-12-14): Review CHANGES_REQUESTED (RVW-HPP-1…13) eingearbeitet — W0 in W0a/W0b geschnitten, externe Seams als unverifizierte Auftragsangabe markiert, PAL-Profil, Manifest-Pfadvertrag, Threat-Model, Plan-/Issue-Abgleich und Pflicht-ADRs ergänzt.
> Rev. 3 (2026-12-14): Re-Review Rev. 2 (RVW-HPP-14…18) eingearbeitet — PAL-Profil invariantenkonform korrigiert, Commands-/W2-Restwidersprüche aufgelöst, O13 vorbelegt, Test-Inventar erweitert.
> Arbeitsstand: `main` @ `0649b8ec`
> Trace: `concept-specifier` übernimmt bei Freigabe den Anker unverändert als `spec-id: SPEC-hermes-plugin-provider`.
> Bezug: Issues #527 (Hermes-Skill-Pack, umgesetzt), #800 (Hermes als Provider-Target, **nicht umgesetzt**), #1535 (Antigravity-Plugin-Export als Muster, umgesetzt), #820 (Domänen-Rollen, geliefert), #877 / #958 (Familien-Layer / Projektrollen, je eigenes Concept in `docs/concepts/`, beide PROPOSED und nicht gebaut), Context-Profiles-Spec Q29 (`docs/specs/2026-10-11-context-profiles-spec.md:2598`), Runtime-Evidenz-Muster #860 / #1577.
> Vorentscheidung: Phase-G-Plan G-N1 (Entscheidung 34) legt Hermes-Target **Option A** fest („dünnes Target: `hermes_export.py` bleibt Generator, Provider-Eintrag deklariert nur Ziel/Gitignore-Roots"), final erst nach Probe-Evidenz; Task 8 ist bis dahin gesperrt (`docs/superpowers/plans/2026-11-11-phase-g-provider.md:70`, `:97`, `:110`). Dieses Concept baut darauf auf und erweitert die Frage um Plugin und Fleet.
> Abgrenzung: Kein Spec, kein Plan, keine Implementierung. `#877`- und `#958`-Mechaniken werden nicht mitentschieden — ihre Concepts bleiben eigenständig.

## 1. Problem / Motivation

**Symptom.** Hermes ist heute ausschließlich über den Offline-Export `scripts/hermes_export.py` erreichbar (Issue #527). Der Exporter schreibt ein Skill-Pack aus **neutralisierten Standalone-Personas** der `1-generic`-Rollen; alles, was agent-meta sonst ausmacht, erreicht Hermes nicht. Damit entstehen fünf Defekte:

- **Kein Reconciliation.** Der Export ist additiv-only und löscht nie (`scripts/hermes_export.py:92-94`); gelöschte Rollen, umbenannte Tiers oder entfernte Skills bleiben als verwaiste Dateien im Zielverzeichnis liegen. Einen „Sync" mit Drift-Erkennung gibt es für Hermes nicht.
- **Kein Herkunfts-/Feature-Vertrag.** Der Export enthält Rollen/Personas und abstrakte Tiers, aber **keine** Rules, Hooks, Commands, Framework-Skills, MCP-Config, Delegation-/A2A-Gates, Subagent-Permissions, Projekt-Config, Domänen-/Familien-Inhalte oder Projektrollen. Die Persona ist zudem die **neutrale Solo-Variante** — Delegation, A2A, DoD, Subagent-Permissions sind dort absichtlich auf leer/false gesetzt (`scripts/lib/standalone.py:85-120`, `:134-247`).
- **Kein Provider-Status.** Hermes ist weder in `config/ai-providers.yaml` (9 Provider, Hermes fehlt) noch in `config/provider-capabilities.yaml` registriert. Die Provider-Validierung ist fail-closed (`scripts/lib/config.py:1479`) — Hermes kann also nicht als Provider gewählt werden; der Drei-Datei-Invariant verlangt für jeden neuen Provider Einträge in den drei PAL-Dateien (`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`; `tests/test_provider_three_file_invariant.py:37-41`), die zusammen mit `ai-providers.yaml` vier Dateien bilden.
- **Kein Routing.** Die Tiers im `manifest.yaml` sind beschreibend; eine Übersetzung „Rolle/Tier → Route" zur Laufzeit in Hermes (Delegation-Backend) existiert nicht. Der Konsument muss selbst mappen.
- **Keine Fleet-Sicht.** Der Fleet-Server kennt `providers` im Heartbeat (`scripts/lib/fleet_protocol.py:197`), aber Hermes erscheint dort nie; Hermes-Instanzen sind weder enrollerbar noch über `trigger-sync` / `put-config` erreichbar. Das Hermes-Plugin selbst hat keine Verbindung zum Fleet.

**Warum jetzt.** Drei Bausteine sind inzwischen vorhanden, auf denen aufgesetzt werden kann, ohne Neuland zu erfinden: (1) der Antigravity-Plugin-Export (#1535) hat das Muster **capability-gated, managed, reconcile-fähig, rollback-fähig** etabliert (`scripts/lib/plugin_export.py`); (2) Q29 der Context-Profiles-Spec (`docs/specs/2026-10-11-context-profiles-spec.md:2598`) beschreibt bereits die Anforderungen an einen Hermes-Provider-Eintrag und `ActiveSet`-Konsum; (3) **unverifizierte Auftragsangabe; Beleg = Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins), nicht im Repo belegt, Probe offen (O11):** Hermes ≥0.22.5 biete ein Plugin-Modell mit `register(ctx)`-Seams und einen Delegation-Provider-Seam. Die Phase-G-Vorentscheidung G-N1 nennt Hermes als Provider-Target Option A. Die Frage ist nicht mehr „ob Provider-Eintrag", sondern **welcher Zuschnitt** (dünnes Target + Plugin vs. großes Plugin) und **wie Fleet angebunden wird** — und vor jeder Spec-Festlegung, was die O11-Probe als tatsächliche Hermes-Seams belegt.

## 2. Ist-Zustand (verifiziert gegen `main` @ `0649b8ec`, 2026-12-14)

| Bereich | Befund | Beleg |
|---|---|---|
| Hermes-Export | Offline-CLI `scripts/hermes_export.py`, additiv-only (löscht nie), kein Aufruf aus `sync.py` | `scripts/hermes_export.py:92-94`; Grep `hermes_export` nur in Test/Doku; `sync.py:873-875` kennt nur `--render-standalone` |
| Ausgabeformat | `manifest.yaml` (`format: hermes-skillpack`, `format-version: 0.1.0`, `roles.<role>` mit tier/description/keywords/contracts/skill/persona) + `roles/agent-meta-<role>/SKILL.md` + `references/persona.md` | `scripts/hermes_export.py:124-128`, `:372-463`, `:644-656` |
| Rollenquelle | nur `agents/1-generic`, flach oder eine Domänen-Ebene tief (#820 via `role_path`); Deprecated/reserved übersprungen | `scripts/hermes_export.py:265-296`, `:610-625`; `scripts/lib/standalone.py:457-470`, `:473-522` |
| Persona & Neutralisierung | `render_standalone_agent`; Orchestration-Blöcke leer, Projekt-/DoD-/A2A-/Subagent-Flags false, Rest-Platzhalter ersetzt, Scope-Hinweis im Kopf | `scripts/lib/standalone.py:85-120`, `:134-247`, `:473-522`, `:501-504`, `:512-521` |
| Provider-Registries | `ai-providers.yaml`: 9 Provider (Claude, Gemini, Opencode, Continue, Copilot, Mammouth, Codex, ZCode, KimiCode) — **kein Hermes**; `provider-capabilities.yaml`: 9 Provider-Keys — **kein Hermes** | `config/ai-providers.yaml:2,193,518,762,847,924,1049,1146,1217`; `config/provider-capabilities.yaml:420,539,674,828,940,1060,1194,1318,1438` |
| Provider-Validierung | fail-closed gegen die Registry; Drei-Datei-Invariant fordert für jeden Provider-Eintrag zusätzlich alle drei PAL-Dateien (`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`) — mit `ai-providers.yaml` vier Dateien | `scripts/lib/config.py:1479-1509`; `scripts/lib/providers.py:919-930`; `tests/test_provider_three_file_invariant.py:37-41` |
| Provider-Test-Pins | Live-Registry-parametrisierte Tests: vollständige IC-09-Key-Menge je Provider; exaktes 9-Provider-Dict für `roster_in_harness`; `ALL_PROVIDERS` aus beiden Registries parametrisiert die Provider-Matrix | `tests/test_capability_keys_ic09.py:75-78`, `:114-132`; `tests/conftest.py:50-78` |
| ActiveSet | Q29 verlangt `ActiveSet`-Konsum und IC-09-Keys bei Hermes-Eintrag; #800 ist als „gültig — kein Hermes-Eintrag" geführt | `docs/specs/2026-10-11-context-profiles-spec.md:2598`, `:333`; Phase-G-Plan `:35`, `:97`, `:110` (Task 8 gesperrt) |
| Hermes-Plugin | keines im Repo: kein `plugin.yaml`, kein `register(ctx)`, kein Plugin-Export-Pfad | Grep `hermes` in `config/` nur ein Treffer in `config/mcp-manifests/reqogniloom.tool-manifest.json:8089` |
| Hermes-Seams (externe Referenz) | **Unverifizierte Auftragsangabe; Beleg = Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins), nicht im Repo belegt, Probe offen (O11):** `plugin.yaml` (`kind: standalone`, `requires_hermes: ">=0.22.5"`, `provides_tools`, `provides_hooks`), `register(ctx)` mit `register_delegation_provider`, `register_command`, `register_cli_command`, `register_skill`; Dashboard-Mount `/api/plugins/advanced-delegation/presets` (authentifiziert, profile-scoped); `delegation.backend` (`default`/`model_map`/`profile_routes`), Presets; Skill `model-routing` mit lokalem `route_ledger.py` unter `<HERMES_HOME>/plugin-data/…`; Plugins per Profil installiert, `hermes plugins install` aus gepinntem Katalog | Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins), extern; wörtlicher Bezug: „laut Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins), nicht im Repo belegt"; Probe-Umfang in O11 |
| Delegation/A2A (Framework) | Regeln, Syntax, Permissions, Schema existieren als Framework-Bausteine, werden aber nicht nach Hermes exportiert | `rules/1-generic/a2a-delegation-gates.md`; `config/delegation-syntax.yaml`; `scripts/lib/delegation_syntax.py`; `scripts/lib/subagent_permissions.py`; `schemas/a2a-handoff.schema.json` |
| Tiers/Modelle | Export-Tiers `nano|fast|balanced|powerful|max`, keine Modell-IDs; `tier-presets.yaml` absichtlich nicht konsultiert; `model_range` ist Projekt-Policy-Key mit bestehender Tier-Klemme | `scripts/hermes_export.py:70-85`, `:132`; `config/role-defaults.yaml:8-11`; `scripts/lib/model_resolution.py:517-621`, `:761-769`; `scripts/lib/tier_mapping.py:89-111`; `docs/adr/0010-model-range-tier-clamp.md` |
| Plugin-Export-Muster | capability-gated (strict bool), `.agent-meta-managed`-Index, Reconcile mit Löschen/Prune, Rollback bei Flag off, `safe_path`/`write_atomic`, Dry-Run; eingehängt im Sync-Provider-Loop und Test-Repo-Pfad; Rules/Hooks bewusst nicht gebündelt wegen Doppel-Ausführung | `scripts/lib/plugin_export.py:14-17`, `:32-66`, `:356-542`; `scripts/lib/providers.py:908-916`; `scripts/lib/sync_pipeline.py:1972-1980`; `scripts/lib/cli_commands.py:472-478` |
| Fleet-Server/-Client | **10 IC-7-Routen + Health-Extension E1 `/healthz` (11 Endpunkte)**; die 10 IC-7-Routen umfassen `/v1/enroll`, `/v1/heartbeat`, `/v1/poll`, `/v1/ack`, `/v1/deregister`, `/` (Dashboard), `/api/instances`, `/api/instances/<id>`, `/api/instances/<id>/commands`, `/api/commands/<command_id>`; Client läuft **im Admin-Server**, Token-Kette `AGENT_META_FLEET_TOKEN`/token-file (chmod 600), TLS-Pinning Pflicht außer Loopback, fail-closed Settings | `docs/api/fleet-api-reference.md:74-90`; `scripts/admin-server.py:7407-7420`, `:7607`, `:7656-7669`; `scripts/lib/fleet_client.py:10-15`, `:116-152` |
| Fleet-Schreibpfad | `trigger-sync`, `put-config` hinter `FLEET_WRITE_GATE` (Semaphore 1), Allowlist + Never-Writable-Liste (enthält `plugins`), Read-Handler `get-logs`/`get-config` mit Redaction; `confirm_nonce` in Dashboard-API | `scripts/lib/fleet_client.py:67`, `:76-82`, `:849-850`; `scripts/lib/fleet_protocol.py:36`, `:197-199`; `docs/api/fleet-api-reference.md:88` |
| Fleet-Status | `fleet-status-v1` trägt `providers` (String-Array ≤32), `last_sync`, `health`, `allow_remote_write`, `heartbeat_interval`; `providers` ist nur eine Namensliste (belegt weder Plugin-Installation noch Version) | `scripts/lib/fleet_protocol.py:197`; `docs/api/fleet-api-reference.md:345`, `:370` |
| Weitere Sync-Flächen | Snippets und External Skills laufen im Provider-Loop; Runtime-Gate-/Capability-abgeleitete Render-Features, Auto-Commit und Memory sind eigene Mechanismen und für Hermes nicht klassifiziert | `scripts/lib/sync_pipeline.py:1966-1971` |
| Abhängige Concepts | #958 Projektrollen und #877 Familien-Layer existieren als PROPOSED-Concepts, nicht gebaut; #820 geliefert | `docs/concepts/2026-12-14-project-roles-958-concept.md`; `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` |

## 3. Ziel / Nicht-Ziele

**Ziel**

1. **Opt-in-Provider-Target Hermes**: Hermes wird als Provider-Target registriert (Capability-Flags strikt bool, Default `false`); ohne Opt-in ist die Ausgabe **byte-identisch** zu heute. Die Registrierung erfolgt als W0b erst nach der O11-Probe-Evidenz und PAL-/IC-09-Contract-Entscheidung (W0a).
2. **Managed Reconciliation**: Der Hermes-Plugin-Export folgt dem Antigravity-Muster — `.agent-meta-managed`-Index, Löschen/Prune verwaister managed Dateien, Rollback bei Flag off, `safe_path`/`write_atomic`, Dry-Run, project-owned Dateien unangetastet.
3. **Dünnes Hermes-Plugin**: Ein Plugin-Shell registriert über die in O11 belegten Seams, was agent-meta-Sync erzeugt hat (Skills, Delegation-Routen; Commands erst W1 hinter eigenem Flag, O12); es generiert **nichts** zur Laufzeit.
4. **Feature-Ausbau in Wellen**: Rollen/Personas, Rules, Hooks, Commands, Skills, MCP-Config, Delegation-Gates/A2A, Subagent-Permissions, Tiers/`model_range`, DoD/Status-Blöcke, Projekt-Config, Domänen (#820), Familien-Layer (#877) und Projektrollen (#958) werden als exportierbare/registrierbare Klassen systematisiert — jeweils nur mit belegtem Hermes-Seam und eigenem Opt-in. Die übrigen Sync-Flächen (Snippets, External Skills, Runtime-Gate/capability-abgeleitete Render-Features, Auto-Commit, Memory) sind in der Feature-Matrix explizit als nicht zum Hermes-Plugin-Export gehörend klassifiziert.
5. **Delegation-Routing inkl. `model_range`**: Der Plugin-Delegation-Provider beantwortet „welche Route" aus generiertem Routing-Material (Rolle → abstrakter Tier → Hermes-Route); die bestehende `model_range`-Tier-Klemme wird auf die Routenableitung angewandt (DECISION H7); Modell-IDs bleiben aus agent-meta-Artefakten draußen; unbekannte Route/Profil → Fehler.
6. **Fleet-Anbindung ohne zweiten Sprecher (exakte Fähigkeit)**: Hermes erscheint in `fleet-status-v1.providers`/Sync-Status **nur** in einem als Provider genutzten, für Fleet enrolled Projekt-Checkout mit laufendem Admin-Server; **kein** Hermes-Profil-/Runtime-Config-Zugriff über Fleet; `put-config` berührt Hermes/`plugins` nicht (`REMOTE_NEVER_WRITABLE`, `scripts/lib/fleet_client.py:76-82`, `:849-850`). Secrets bleiben aus Plugin und Fleet-Payloads draußen.
7. **Rückwärtskompatibilität**: `hermes_export.py` (Inhalt, Layout, `manifest.yaml`-Format) bleibt für bestehende Aufrufer nutzbar; #800 wird über den Provider-Eintrag abgeschlossen, ohne Bestandsprojekte zu brechen.

**Nicht-Ziele**

- **Kein Generator im Plugin** — kein Rendern, kein Template-Substitutions-Code, kein Config-Validieren zur Hermes-Laufzeit.
- **Keine Modell-IDs im agent-meta-Export** — abstrakte Tiers bleiben Vertrag (`scripts/hermes_export.py:79-85`); konkrete Modell-Mappings leben in Hermes-Config (laut Referenz-Plugin `advanced-delegation`, NousResearch/hermes-official-plugins, nicht im Repo belegt, Probe offen O11: `delegation.backend` / Presets).
- **Keine erfundenen Hermes-APIs** — nur die in O11 belegten Seams (`register_delegation_provider`, `register_command`, `register_cli_command`, `register_skill`, Dashboard-Mount) — derzeit unverifizierte Auftragsangaben aus dem Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins, nicht im Repo belegt); alles andere ist offene Frage und wird vor Umsetzung geprobt.
- **Keine Änderung der `standalone.py`-Neutralisierung** — bestehende Standalone-Goldens bleiben unverändert; Hermes-Plugin-Modus ist ein getrennter Render-Kontext (R1).
- **Kein neuer Fleet-Protokoll-/Server-Endpunkt** im MVP; keine Plugin-eigene Netzwerkverbindung zum Fleet-Server; **keine Hermes-only-Fleet-Erfassung und kein Hermes-Profil-/Runtime-Config-Zugriff über Fleet** (O15).
- **Keine Secrets in generierten Artefakten**, keine Tokens in `project.yaml`, keine Keys/URLs an das Modell.
- **Keine Umsetzung von #877/#958**; nur vorwärtskompatibler Manifest-Raum (Options-/Versionsfeld) ohne Inhaltsanspruch.
- **Kein Schreiben außerhalb der Projektwurzel** (kein `~/.hermes`-Ziel durch Sync); Installation/Trust ins Hermes-Profil bleibt Nutzer-/CLI-Schritt (O13/O16).
- **Keine Snippets, External Skills, Runtime-Gate-/Capability-abgeleiteten Render-Features, Auto-Commit- oder Memory-Exporte für Hermes in v1** (`scripts/lib/sync_pipeline.py:1966-1971`; nicht Teil des Plugin-Exports; ggf. eigenes Concept später, kein versteckter Seitenkanal).

## 4. Optionen mit Trade-offs

### 4A) Baustein A — Hermes als Provider-Target

#### A1: Eigener Provider-Eintrag `Hermes` in den Provider-Registries

- **Pro:** Deckt sich mit Provider-Abstraktion und G-N1 (Option A, `docs/superpowers/plans/2026-11-11-phase-g-provider.md:97`); `resolve_providers`, fail-closed Validierung (`config.py:1479`), Schema-Enum, `ActiveSet` und Fleet-`providers`-Liste greifen ohne Sondermechanik. Q29 verlangt den Eintrag ausdrücklich (`docs/specs/2026-10-11-context-profiles-spec.md:2598`). Ein Ort für `plugin_dir`-Koordinate und Capability-Flags (Muster Antigravity, `ai-providers.yaml:400`).
- **Contra:** Berührt die globale Provider-Registry und den Drei-Datei-Invariant (drei PAL-Dateien `provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml` + `ai-providers.yaml` = vier Dateien; `tests/test_provider_three_file_invariant.py:37-41`); Hermes arbeitet profilbezogen (`~/.hermes`) und nicht wie die anderen Provider auf einem Repo-Surface — der Provider-Eintrag darf daher nicht suggerieren, Hermes lese Repo-Pfade automatisch. Zusätzliche Keys (`rules_read_channels`, `roster_in_harness`, Caps, `surface_verified_state`) sind laut Q29 Pflicht und werden in §6a als PAL-Profil mit vorhandenen Enum-Werten skizziert (O14); Test-Pins müssen explizit re-baselined werden.
- **Bewertung:** **Träger der Empfehlung** — aber als **dünnes Target**: deklariert Koordinate, Flags und Provider-Identität; der eigentliche Writer bleibt ein managed Export-Schritt. Der fehlende Hermes-Lesezugriff auf den Generatorpfad ist eine Installations-/Probe-Frage (O1, O2, O11, O13), kein Grund gegen den Eintrag.

#### A2: Eigenes Plugin-Target neben der Provider-Registry (kein Provider-Eintrag)

- **Pro:** Kein Eingriff in fünf Registries/Schema; keine Pflicht-Keys aus Q29; keine Wirkung auf Provider-Validierung oder andere Projekte; thematisch sauber getrennt („Hermes ist Profil-Runtime, kein Repo-Provider").
- **Contra:** Widerspricht G-N1 und Q29; Schema-Enum/`ActiveSet`/Fleet-`providers`/`--validate` kennen Hermes nicht; ein zweiter Mechanismus neben `ai-providers` (doppelte Flag-Quelle, doppelte Doku, Doku-Index- und Fleet-Sonderfälle). Die `#800`-Frage bliebe offen.
- **Bewertung:** **abgelehnt** als Primärweg; nur als Rückfall, falls die Probe zeigt, dass Hermes keinen sinnvollen Provider-Eintrag zulässt (dann mit ADR).

#### A3: `hermes_export.py` ersetzen vs. als Subkommando behalten

- **Ersetzen (A3a):** Ein Pfad, keine Altlast. **Contra:** bricht Aufrufer und `tests/test_hermes_export.py`, ändert CLI-Vertrag und `manifest.yaml`-Layout; Bestandsprojekte mit `--output`-Packs verlieren ihre Reproduzierbarkeit; additiv-only-Verhalten wird unerwartet gelöscht. **Bewertung: abgelehnt** ohne Deprecation-Fenster.
- **Behalten als Kompatibilitäts-CLI/Subkommando (A3b):** `scripts/hermes_export.py` bleibt als dünner Wrapper bestehen (gleiche Flags, gleiches Ausgabeformat, gleiches additiv-only-Verhalten), der die gemeinsame Writer-Logik nutzt; der neue managed Sync-Pfad ist ein zusätzlicher Modus (Provider-Sync). **Pro:** `manifest.yaml` (`hermes-skillpack`, `0.1.0`) und Golden-Tests bleiben grün; Nutzer können weiterhin in ein temporäres Verzeichnis exportieren; schrittweise Migration. **Contra:** zwei Einstiegspunkte mit unterschiedlicher Lösch-Semantik (Legacy = additiv, Sync = managed) — muss klar dokumentiert und durch getrennte Funktionen getrennt bleiben. **Bewertung: Träger der Empfehlung.**

#### A4: `model_range` im Hermes-Routing

- **Option (a) — Klemme anwenden (gewählt, DECISION H7):** Die Hermes-Routenableitung nutzt dieselbe `model_range`-Semantik wie die bestehende Modellauflösung (`scripts/lib/model_resolution.py:517-621`, `:761-769`; `scripts/lib/tier_mapping.py:89-111`; ADR 0010 P1–P5): Für aktive Rollen wird der abstrakte Tier aus `role-defaults`/Export-Tier mit `_model_range_bracket` (Projekt-`model_range` + `size_class` der Rolle) und Preset-Normalisierung nach innen geklemmt (`clamp_tier_to_range`); exportiert wird der **resultierende abstrakte Tier**, nie eine Modell-ID. Explizite `tier-overrides`/`model-overrides` bzw. eine konkrete Modell-ID bleiben ungeklemmt (ADR 0010 P5); `ignore-tiers: true` schaltet die Klemme ab. **Grenze:** Das Manifest führt **einen Tier pro Rolle** — taskgrößenabhängige Varianten derselben Rolle brauchen ein späteres Manifest-Feld (`tiers_by_size`, W2); in v1 gilt die Klemme für die aufgelöste `size_class` der Rolle, und diese Ein-Tier-pro-Rolle-Grenze ist Risiko R20 plus eigener Test.
- **Option (b) — `model_range` in Nicht-Ziele: abgelehnt**, weil der User-Scope `model_range` ausdrücklich verlangt und die bestehende Klemme ohne neue Mechanik wiederverwendbar ist.
- **Offener Rest (O14):** endgültige Bestätigung der PAL-/IC-09-Werte und ob `tiers_by_size` bereits in v1 oder W2 kommt.

### 4B) Baustein B — Hermes-Plugin `agent-meta`

#### B1: Dickes Plugin, das selbst generiert

- **Pro:** Immer frisch zur Laufzeit; ein `register(ctx)` könnte direkt Templates lesen; kein Regenerieren vor Hermes-Start; Hermes-Commands könnten on demand Rollen erkennen.
- **Contra:** Dupliziert die gesamte Render-/Substitutions-/Validierungslogik von sync.py (Frontmatter, Platzhalter, Bedingungen, Config-Auflösung) an einem zweiten Ort — genau die Drift, die agent-meta vermeiden will. Braucht agent-meta-Checkout + PyYAML in der Hermes-Runtime; bricht Determinismus/Offline-Vertrag; vergrößert den Angriffs-/Fehlerraum des Plugins; Goldens können Runtime-Ausgabe nicht absichern.
- **Bewertung:** **abgelehnt.**

#### B2: Dünnes Plugin, das nur liest/registriert, was agent-meta-Sync erzeugt

- **Pro:** Eine Wahrheit im Sync; deterministisch und offline reproduzierbar; managed Index/Rollback gilt automatisch; Plugin bleibt klein und auditierbar; Manifest trägt Version/Format und kann fail-closed gelesen werden; aktuelle Rollen-/Tier-/Routing-Quellen bleiben im Framework. Passt zur G-N1-Linie („`hermes_export.py` bleibt Generator"). Neues Manifestformat als JSON vermeidet eine YAML-Parser-Abhängigkeit in der Hermes-Runtime (legacy `manifest.yaml` bleibt YAML nur für `hermes_export.py`).
- **Contra:** Braucht ein versioniertes Manifest-/Datenformat zwischen Sync und Plugin; Plugin wirkt nur, nachdem Sync lief und Hermes neu geladen hat; installierte Profile können auseinanderlaufen (O13/R19); welcher Hermes-Seam welche Feature-Klasse trägt, ist teils ungeprüft (O11).
- **Bewertung:** **Träger der Empfehlung.**

#### B2-Feature-Matrix (was exportiert/eingebunden wird)

| Feature-Klasse | MVP (W0a/W0b) | Später (W1/W2) | Belegter Andockpunkt / Vorbehalt |
|---|---|---|---|
| Provider-Registries + PAL-Profil | **W0b** (nach W0a-Probe): `ai-providers.yaml` + drei PAL-Dateien + Schema-Enum, Flags strikt bool Default `false` | — | §6a; Test-Inventar + Pin-Rebaseline (W0b); `tests/test_capability_keys_ic09.py:75-78`, `:114-132`; `tests/conftest.py:50-78` |
| Rollen/Personas | ja (bestehende Skills, ggf. Plugin-Kontext) | — | `render_standalone_agent`-Erbe; Neutralisierung bleibt Default (R1); `register_skill` nur laut Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins, nicht im Repo belegt), O11 |
| Skills (Framework-Skills) | nein | ja, opt-in Flag | Skill-Dateien kopieren wie Antigravity-Plugin-Skills (`plugin_export.py:43-50`); QoS/Trust beachten |
| Delegation-Routing (`model_range`/Tiers/`tier-presets`) | ja: Routen aus Manifest (Rolle → abstrakter Tier, `model_range`-geklemmt nach H7) | optionaler Preset-Generator; `tiers_by_size` (W2) | `register_delegation_provider` laut Referenz-Plugin (nicht im Repo belegt, O11); Core behält Lifecycle; nur Namen/Beschreibungen ans Modell, keine Keys/URLs; unbekannte Route → Fehler |
| Delegation-Gates/A2A | Export der Regel-/Schemainhalte als managed Referenz (opt-in) | Registrierung als Command/Skill-Handler, soweit Seam belegt | `rules/1-generic/a2a-delegation-gates.md`, `schemas/a2a-handoff.schema.json`; keine erfundenen Hook-Namen |
| Subagent-Permissions | Datenexport (Policy-Abbild) opt-in | Durchsetzung über Delegation-Provider-Handler, soweit Hermes Seam-Signatur belegt | `scripts/lib/subagent_permissions.py`; Enforcement-Semantik ist OQ (O11) |
| Rules | nein | als Skill-/Referenzinhalte und/oder Plugin-gebündelt, opt-in | Hermes-Rules-Mechanik nicht belegt → OQ; Antigravity-Präzedenz trennt Rules/Hooks wegen Doppel-Ausführung (`plugin_export.py:14-17`) |
| Hooks | nein | Files exportieren; Registrierung nur nach belegtem Hook-Vertrag | `plugin.yaml` kennt `provides_hooks` laut Referenz-Plugin (nicht im Repo belegt); Event-/Payload-Vertrag nicht belegt → OQ |
| Commands | nein | `register_command` / `register_cli_command` für kuratierte agent-meta-Commands | Handler-Code muss Plugin-Code sein; welche Commands → O12; Seam unverifiziert (O11) |
| MCP-Config | nein | Export als Artefakt opt-in; Einbindung nur bei belegtem Hermes-MCP-Seam | kein belegter Seam in den vorliegenden Referenzen → OQ |
| DoD/Status-Blöcke & Projekt-Config | nein (nach W1 verschoben, deckungsgleich mit MVP-Bullets) | Metadaten-Subset im Manifest; aktivierte Blöcke in Plugin-Persona-Variante | Nur mit getrenntem Render-Kontext; `standalone.py`-Defaults unverändert; R16 Dual-Render-Drift |
| Domänen (#820) | ja (bereits über `role_path`) | — | `scripts/hermes_export.py:265-296` |
| Familien-Layer (#877) / Projektrollen (#958) | nein (nur Manifest-Reserve) | nach Freigabe der eigenen Concepts | Abhängigkeit R8 |
| Dashboard-API | nein | read-only Status/Routen (authentifiziert, profile-scoped) | Analog `/api/plugins/advanced-delegation/presets` laut Referenz-Plugin (nicht im Repo belegt); exakte Mount-API + CSRF sind OQ (O6, O11) |
| `manifest.yaml`-Kompatibilität (Legacy) | ja (altes Format bleibt) | additive Felder oder Format-Bump | `hermes_export.py:124-128`; Bestands-CLI unverändert |
| Snippets, External Skills, Runtime-Gate-/Capability-abgeleitete Render-Features, Auto-Commit, Memory | **nein — out of scope für Hermes-Plugin v1** | wenn überhaupt eigenes Concept (W2+) | `scripts/lib/sync_pipeline.py:1966-1971`; kein belegter Hermes-Seam; keine versteckte Nebenwirkung über Sync-Flags |

**Managed vs. handgeschrieben (B2-Entscheid):** Der Plugin-Shell (`plugin.yaml`, `__init__.py`, Manifest-Leser) wird wie der Antigravity-Plugin-Export **managed** erzeugt (`.agent-meta-managed`, Reconcile/Prune/Rollback). Projekt-eigene Ergänzungen im Plugin-Verzeichnis bleiben unangetastet, solange sie nicht im Index stehen (Muster `plugin_export.py:453-460`). Vorteil: Updates und Rollback sind mechanisch; Nachteil: manuelle Änderungen an generierten Dateien werden als Konflikt gemeldet/überschrieben — bewusst, weil der Shell nur Registrierungscode ist. **Achtung Profilgrenze:** Managed Reconciliation gilt ausschließlich für den projektlokalen `plugin_dir`; eine ins Hermes-Profil kopierte Runtime-Kopie liegt außerhalb des Repos und wird nicht vom Sync verwaltet (siehe §6b/O13).

### 4C) Baustein C — Fleet-Anbindung

#### C1: Admin-Server-Client bleibt der einzige Fleet-Sprecher

- **Pro:** Wiederverwendung des kompletten gehärteten Pfads: Token-Kette (nur env/token-file, chmod 600, nie in `project.yaml`), TLS-Pinning, fail-closed `load_fleet_settings` (`fleet_client.py:116-152`), `FLEET_WRITE_GATE`, Allowlist/Blocklist, Redaction (`scripts/lib/redaction.py`), Audit-/State-Dateien, `confirm_nonce` im Dashboard. Kein zweiter Netzwerk-Client im Plugin; Herzschlag trägt `providers` bereits (`fleet_protocol.py:197`) — mit Hermes-Eintrag erscheint Hermes automatisch in `fleet-status-v1.providers`, sobald der Provider im enrolled Projekt-Checkout aktiv ist. `trigger-sync` startet den Sync, der den Plugin-Export reconciled; `put-config` respektiert die Never-Writable-Liste und berührt Hermes/`plugins` nicht.
- **Contra:** Erfasst nur Hermes-Instanzen, die in einem agent-meta-Projekt-Checkout mit laufendem Admin-Server betrieben werden; reine Hermes-Profil-Installationen ohne Admin-Server sind nicht sichtbar. Laufzeitdaten des Plugins (aktive Routen, Route-Ledger) erreichen den Fleet nicht ohne Zusatzkanal. `providers` ist eine String-Liste und belegt weder Plugin-Installation noch Version.
- **Bewertung:** **Träger der Empfehlung für den MVP** — kleinster Angriffs-/Doppelungsraum, alle Sicherheitsgrenzen bereits vorhanden.

#### C2: Plugin spricht selbst mit dem Fleet

- **Pro:** Deckt Hermes-only-Umgebungen; liefert Plugin-/Profil-Laufzeitdaten direkt; kein Admin-Server nötig.
- **Contra:** Zweiter Token-Halter und zweiter TLS-/Pin-/Nonce-Implementierer in der Hermes-Runtime; Protokoll-Drift gegen `fleet_protocol.py`/`fleet_client.py`; Fleet-Server müsste Plugin als eigene Instanz-/Identitätsklasse kennen (Server-Änderung, Auth-Ladder); größere Secret-/Angriffsfläche im Plugin. Widerspricht „dünnes Plugin" und dem Nicht-Ziel „kein neuer Fleet-Endpunkt im MVP".
- **Bewertung:** **abgelehnt für den MVP**; ob C2 überhaupt Zielscope für Hermes-only-Installationen ist, entscheidet O15 (eigenes Concept/Threat-Model).

#### C3: Hybride Datei-Brücke (Plugin schreibt Read-only-Statusdatei, Admin-Server liest sie)

- **Pro:** Laufzeitdaten ohne zweiten Netzwerk-Sprecher; Datei bleibt auf dem Host; Admin-Server bleibt einziger Fleet-Client.
- **Contra:** Pfad liegt profilbezogen unter `<HERMES_HOME>/plugin-data/…` (außerhalb des Repo-Containments) — braucht Host-Grenzen- und Pfad-Allowlist-Vertrag; Staleness/Formatkontrakt; mehr bewegliche Teile für den MVP.
- **Bewertung:** **zurückgestellt** (Option für W2, Scope-Frage O15), nicht MVP.

**Welche Daten fließen (alle Optionen):** nur Status-Metadaten (`name`, `prefix`, `agent_meta_version`, `last_sync`, `health`, `providers`, `allow_remote_write`, `heartbeat_interval`; `fleet-status-v1`, `fleet_protocol.py:197`). **Keine Secrets**: keine Tokens, keine API-Keys, keine Modell-URLs; `get-config` bleibt redigiert (`redaction.py`); Log-Quellen bleiben fest (`fleet_client.py:47-49`); `put-config`-Blocklist (`REMOTE_NEVER_WRITABLE`, enthält `plugins`) und Gate gelten unverändert; eine neue Hermes-Konfigurationssektion wäre ebenfalls never-writable (O8, vorbelegt). `trigger-sync`/`put-config` nur bei `allow-remote-write: true` + Write-Token + Nonce (Dashboard-API). **Präzisierung MVP-Fähigkeit:** Hermes erscheint in `fleet-status-v1.providers`/Sync-Status nur bei als Provider genutztem, enrolled Projekt-Checkout; Fleet liest/schreibt keine Hermes-Profil-/Runtime-Config; `put-config` berührt Hermes/`plugins` nicht.

### 4D) Zentraler Optionen-Vergleich

| Kriterium | D1: Ein großes Plugin (B1 + A2) | **D2: Provider-Target + dünnes Plugin (A1 + B2 + C1)** | D3: Nur Export-Ausbau (CLI erweitern, kein Provider/Plugin) |
|---|---|---|---|
| Single Source of Truth | nein (Generator im Plugin dupliziert) | **ja** (Sync erzeugt, Plugin registriert) | teilweise (nur CLI-Aufrufzeit) |
| Deterministisch/offline | nein | **ja** | ja |
| Managed/Reconcile/Rollback | manuell | **ja** (Antigravity-Muster, auf Projekt-`plugin_dir` begrenzt) | nein (additiv-only bleibt) |
| Provider-/ActiveSet-/Fleet-Integration | nur indirekt | **ja** (Provider-Eintrag, `providers` im Heartbeat) | nein |
| Hermes-Runtime-Routing | ja | **ja**, über Delegation-Provider aus Manifest (O11-Gate) | nein |
| Blast Radius / Aufwand | hoch, viele Doppelungen | **mittel, stufenweise** | gering, aber löst Kernproblem nicht |
| Abhängigkeit von ungeprüften Hermes-APIs | hoch | **begrenzt** (O11-Probe als explizites Gate vor W0b/Plugin-Shell) | keine |
| Gesamtbewertung | abgelehnt | **Empfehlung** | abgelehnt als Zielbild (bleibt Kompatibilitätsmodus) |

```
DECISION H1
context: Hermes braucht einen Provider-Status, Q29/G-N1 verlangen Provider-Eintrag; zugleich arbeitet Hermes profilbezogen statt auf einem Repo-Surface.
choice: Provider-Eintrag Hermes in ai-providers.yaml und den drei PAL-Dateien (provider-capabilities.yaml, provider-bootstrap.yaml, delegation-syntax.yaml; zusammen vier Dateien) plus Schema-Enum, strikt opt-in über Capability-Flags (Default false), Writer bleibt ein managed Export-Schritt; PAL-/IC-09-Werte nach §6a, Test-Inventar und Pin-Rebaseline in W0b.
alternatives: eigenes Plugin-Target neben der Registry (A2: ignoriert ActiveSet/Validierung/Fleet, Widerspruch zu Q29/G-N1); kein Provider-Eintrag (D3: #800 bleibt offen).
consequences: Schema/Validierung/Fleet sehen Hermes; Drei-Datei-Invariant und fail-closed Validierung greifen; IC-09-Pins (test_capability_keys_ic09.py:114-132) und ALL_PROVIDERS-Matrix (tests/conftest.py:50-78) müssen in W0b explizit re-baselined werden; Repo-Lesezugriff über Installation/Probe geklärt (O1/O2/O11/O13).
```

```
DECISION H2
context: Soll das Plugin zur Hermes-Laufzeit generieren oder nur registrieren?
choice: Dünnes Plugin: Sync erzeugt versioniertes Plugin-Manifest (JSON, siehe O16) + Skill-/Plugin-Dateien; das Plugin liest und registriert nur; Plugin-Shell erst nach O11-Probe-Evidenz.
alternatives: dickes Plugin mit eigenem Generator (B1: dupliziert sync.py, braucht Checkout+PyYAML, bricht Determinismus).
consequences: Plugin bleibt klein und offline-deterministisch; ein Versions-/Formatvertrag zwischen Sync und Plugin wird Pflicht; Feature-Reife hängt an O11-belegten Seams; kein YAML-Parser-Zwang in der Hermes-Runtime.
```

```
DECISION H3
context: Bestehende Nutzer von hermes_export.py und das manifest.yaml-Format (hermes-skillpack 0.1.0) dürfen nicht brechen.
choice: hermes_export.py bleibt als Kompatibilitäts-CLI/Subkommando mit unverändertem Verhalten (additiv-only, gleiches Format) und wird Wrapper um gemeinsame Writer-Logik; der managed Sync-Pfad ist ein separater Provider-Modus.
alternatives: Exporter ersetzen (A3a: bricht CLI, Layout und Golden-Tests); zwei unabhängige Implementierungen (Drift).
consequences: zwei klar getrennte Lösch-Semantiken (Legacy additiv vs. Sync managed), dokumentiert und getestet; Rollback/Ablösung später eigenständig entscheidbar.
```

```
DECISION H4
context: Wer spricht mit dem Fleet-Server, wenn Hermes Teil des Setups ist?
choice: Der Admin-Server-Fleet-Client bleibt der einzige Sprecher (C1); Hermes erscheint in fleet-status-v1.providers/Sync-Status nur bei als Provider genutztem, enrolled Projekt-Checkout; kein Hermes-Profil-/Runtime-Config-Zugriff über Fleet; put-config berührt Hermes/plugins nicht (REMOTE_NEVER_WRITABLE).
alternatives: Plugin spricht selbst (C2: zweiter Token-Halter/Protokoll-Dup, Scope-Frage O15); Datei-Brücke (C3: außerhalb Repo-Containment, zurückgestellt).
consequences: keine neuen Secrets/Netzwerkpfade im Plugin; Hermes-only-Instanzen ohne Admin-Server bleiben außerhalb der Fleet-Sicht (O15); Fleet-providers ist nur eine Namensliste (R17).
```

```
DECISION H5
context: Feature-Breite vs. ungeprüfte Hermes-Seams (Rules, Hooks, MCP, Dashboard, Command-Handler).
choice: Gestufte Feature-Matrix; MVP = Provider-Eintrag/PAL-Profil (W0b), Rollen/Skills + Delegation-Routen + Fleet-Provider-Liste; alle übrigen Klassen nur als opt-in Datenexport und erst nach Runtime-Probe/belegtem Seam; Snippets, External Skills, Runtime-Gate/capability-abgeleitete Render-Features, Auto-Commit und Memory sind v1-out-of-scope.
alternatives: alles in einem Wurf (erfundene APIs, großer Blast Radius); nur Status quo (D3).
consequences: früh ein nutzbarer Hermes-Pfad; spätere Wellen hängen an Probe-Ergebnissen (O11) und eigenen Flags.
```

```
DECISION H6
context: Wie werden Plugin-Dateien besessen und aktualisiert/entfernt?
choice: Projektlokales Plugin-Verzeichnis vollständig managed über .agent-meta-managed-Index nach dem Muster plugin_export.py (Reconcile, Prune, Rollback bei Flag off, safe_path/write_atomic, Dry-Run); projekt-eigene Dateien im Verzeichnis bleiben unangetastet; Profil-Installation/Runtime-Kopie liegt außerhalb der Sync-Ownership (O13).
alternatives: handgeschriebenes Plugin-Skelett im Projekt (Drift beim Upgrade, kein Rollback); additiv-only (verwaiste Dateien wie heute).
consequences: Upgrade/Rollback mechanisch für den Projekt-Ordner; manuelle Edits an generierten Dateien sind Konflikte und werden gemeldet; Nutzer-Erweiterungen gehören in nicht-indexierte Dateien; Profil-Staleness braucht eigenen Erkennungsmechanismus (R19).
```

```
DECISION H7
context: model_range ist Projekt-Policy mit Tier-Klemme; Hermes exportiert abstrakte Routen und ein Manifest mit einem Tier pro Rolle.
choice: Hermes-Routenableitung wendet die bestehende model_range-Tier-Klemme (ADR 0010 P1–P5: Bracket je size_class, Preset-Normalisierung nach innen, clamp_tier_to_range, Overrides/ignore-tiers gewinnen) auf aktive Rollen an und exportiert den resultierenden abstrakten Tier; Modell-IDs bleiben ausgeschlossen.
alternatives: model_range für Hermes ausklammern (widerspricht User-Scope und verwirft vorhandene Mechanik); eigene Neu-Wahl-Heuristik (nicht idempotent, ADR 0010 Alternative c verworfen).
consequences: Routen respektieren Projekt-Policy ohne neue Mechanik; Manifest v1 trägt nur einen Tier je Rolle (Ein-Tier-pro-Rolle-Grenze, Risiko R20 + Test; taskgrößenabhängige Varianten erst W2 über tiers_by_size).
```

```
DECISION H8
context: Sync erzeugt das Plugin im Projekt, Hermes lädt Plugins profilbezogen; ohne Pfadvertrag sieht die Profil-Kopie ein frisch synchronisiertes Manifest nicht.
choice: Option (a) aus O13 — Plugin-Shell einmal pro Profil installieren, Manifest-Auflösung über einen expliziten Zeiger (Profil-Config/Env/plugin-data-Pointer) auf den Projekt-plugin_dir; Fallback (b) Copy pro Sync mit Version/Hash und Staleness-Erkennung, falls O11 keinen External-Path-Zeiger belegt.
alternatives: blindes Kopieren ohne Staleness-Erkennung (stale Manifest unbemerkt); Symlinks/ externe Verzeichnisse ohne Trust-Prüfung (unverifiziertes Ladeverhalten).
consequences: Runtime-Kopie ist nicht Teil der managed Reconciliation; Sync besitzt nur den Projekt-Ordner; fehlendes/veraltetes Manifest bricht fail-closed mit klarer Meldung ab; Trust/Installationsschritt bleibt explizit beim Nutzer.
```

## 5. Empfehlung, MVP und Wellen

**Empfehlung:** Option **D2** — Hermes als dünnes Provider-Target (A1) plus dünnes, managed erzeugtes Hermes-Plugin (B2) plus Fleet-Anbindung über den bestehenden Admin-Server-Client (C1); `hermes_export.py` bleibt als Kompatibilitäts-CLI/Subkommando erhalten (A3b).

**Wellenplan mit O11-Gate:** Freigabe (User) → **O11-Probe-Evidenz** (explizites Gate, inkl. `requires_hermes`-Verhalten, `register_skill`, `register_delegation_provider`, Dashboard-Mount, `/api/plugins/...`, Installations-/Trust-Schritt, `register(ctx)`/`plugin.yaml`/`delegation.backend`) → Spec-Fixierung (`SPEC-hermes-plugin-provider`) → W0b. Kein Registry-Eintrag und keine Plugin-Shell vor W0a-Evidenz; die von der Probe unabhängigen Teile (Provider-/PAL-Vertrag, managed Writer-Entwurf) werden in W0a entschieden, aber erst in W0b umgesetzt.

**W0a — Seam-/Runtime-Probe + PAL-Contract-Entscheidung (kein Registry-Eintrag):**
- O11-Probe nach #860/#1577-Muster mit Runbook + Evidenzdatei; prüft: `requires_hermes`-Verhalten, `register(ctx)`, `register_skill`, `register_delegation_provider`, Dashboard-Mount, `/api/plugins/...`, Installations-/Trust-Schritt (`hermes plugins install`/Trust), `plugin.yaml`-Keys, `delegation.backend`; dazu Manifest-Auflösung über Zeiger/Copy (O13) und Manifest-Format/Trust (O16).
- PAL-Contract-Entscheidung: §6a-Werte bestätigen/fixen (O14), inkl. Test-Inventar und Pin-Rebaseline-Umfang; ADRs für H1/H2/H4 (und H7) schreiben.

**W0b — MVP-Umsetzung (erst nach W0a):**
- **W0b-1 Provider-Registrierung:** `Hermes` in `ai-providers.yaml` und den drei PAL-Dateien (`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`; zusammen vier Dateien) plus Schema-Enum, Capability-Flags strikt bool Default `false`; ohne Opt-in byte-identische Ausgabe. Eigener Task/Slice mit **explizitem Test-Inventar + Pin-Rebaseline**:
  - `tests/test_capability_keys_ic09.py:75-78` (alle IC-09-Keys vorhanden) und `:114-132` (`test_roster_in_harness_spec_values` pinnt exaktes 9-Provider-Dict → auf Hermes-Wert erweitern/rebased);
  - `tests/conftest.py:50-78` (`ALL_PROVIDERS` aus beiden Registries → Provider-Matrix-Tests instanziieren `Hermes`);
  - `tests/test_provider_agnostic_dispatch.py:570-703` (`commands`, `runtime_gate`, `route_intent_tool`, `runtime_model_override`); `tests/test_ask_user_capability.py:21-55` (`ask_user_tool`, feste 9-Provider-Liste);
  - `tests/test_provider_config_contracts.py` (`surface-version`, `agent-discovery`, `model-format`, `agent-transform`);
  - `tests/test_claude_hook_mechanics.py:198` (Mechanics-Flags default false);
  - `tests/test_subagent_controls.py:91` (fünf Flags default false);
  - `tests/test_topology_capability_invariant.py:90-200` (AC-13/15: vier Topologie-Strukturen, Spiegelung `main_agent_selectable`/`subagent_dispatch`/`parallel_execution`, keine spekulativen `true`+`UNVERIFIED`), `:251-299` (AC-16-Zählsnapshot 40→44 Zellen, 25/15→25/19, per-axis-Split re-baselinen) und `:315-352` (`worker_control_tools`);
  - `tests/test_topology_probe_evidence.py:58-95`, `:450-508` (`PRE_P0_BASELINE` um vier Hermes-Zellen `false|UNVERIFIED` erweitern, 9-Provider-/40-Zellen-Pin auf 10/44 anpassen);
  - `tests/test_subagent_lifecycle_hooks.py:85` (drei Lifecycle-Hooks default false);
  - `tests/test_provider_three_file_invariant.py:37-41` (drei PAL-Dateien) und `:104-179` (AC-15/24/25: `skills`/`artifact-validation`/`artifact-validation-reason`/`mcp-remote-transport`, AC-25-Kopplung).
  - Pin-Rebaseline ist ein eigener Slice/Task (nicht „nebenbei"), inkl. Grep nach weiteren gepinnten Provider-Dicts.
- **W0b-2 Managed Plugin-Verzeichnis:** `plugin.yaml`, `__init__.py` (`register(ctx)`), versioniertes Plugin-Manifest **JSON** (`roles` + abstrakte `tier`/Routen-Metadaten, `model_range`-geklemmt nach H7, content-hash) und `.agent-meta-managed`-Index; Reconcile/Prune/Rollback/Dry-Run nach `plugin_export.py`-Muster; Manifest-Pfadvertrag nach §6b/H8.
- **W0b-3 Plugin-Registrierung (nur O11-belegte Seams):** registriert exportierte Rollen-Skills und Delegation-Routen (`register_skill`, `register_delegation_provider`); unbekannte Route/Profil → Fehler; keine Modell-IDs, keine Keys/URLs; Manifest-Pfadvalidierung + Failure-Isolation (§6c).
- **W0b-4 Kompatibilität und Fleet:** `hermes_export.py` unverändert nutzbar (gemeinsame Writer-Logik); Fleet: keine Plugin-Netzwerkverbindung, Hermes erscheint nur über `providers`/Sync-Status im enrolled Projekt-Checkout; `put-config` berührt Hermes/`plugins` nicht.

**Wellen (grobe Dateizahl, Schätzung):**

| Welle | Inhalt | Geschätzte Dateien |
|---|---|---|
| **W0a (Gate)** | O11-Probe (Runbook + Evidenz), PAL-/IC-09-Contract-Entscheidung, ADRs H1/H2/H4/H7 | ~4–7 |
| **W0b (MVP)** | Provider-Registries + Schema + PAL-Profil + Test-Inventar/Pin-Rebaseline (eigener Slice), Plugin-Writer/Reconcile, Plugin-Shell (`plugin.yaml`, `__init__.py`, Manifest-Leser, Delegation-Provider), Sync-/Test-Repo-Hooks, Goldens/Tests, Howto-Update | ~20–28 (davon Registry/PAL/Pins ~9–13) |
| **W1** | Feature-Breite hinter eigenen Flags: Rules-/A2A-/Subagent-Permission-/Command-/MCP-Datenexport, Plugin-Bundling von Skills/Referenzen, DoD-/Status-/Projekt-Config-Metadaten im Manifest, Dashboard-API read-only (nur nach Probe), Manifest-Schema-Erweiterung | ~12–22 |
| **W2** | Fleet-Vertiefung (optional Status-Brücke C3, Fleet-Doku/UI-Kennzeichnung der never-writable Hermes-Sektion (O8) — Scope nach O15), Preset-Generator (Tier→Route optional), `tiers_by_size` für `model_range`, Anschluss an #877/#958 nach deren Freigabe | ~8–18 |

Summe über alle Wellen: **~44–75 Dateien** (XL, ±30 %; siehe Abschnitt 10).

## 6. Bausteine und Schnittstellen (Skizze, unverbindlich — keine Implementierung)

| Baustein | Verantwortung | Berührungspunkt (heute) |
|---|---|---|
| **Provider-Registry-Eintrag** | Identität, Zielkoordinate, Capability-Flags (strict bool), Drei-Datei-Invariant | `config/ai-providers.yaml`, `config/provider-capabilities.yaml`, `config/provider-bootstrap.yaml`, `config/delegation-syntax.yaml` (drei PAL-Dateien + Registry = vier Dateien); `tests/test_provider_three_file_invariant.py:37-41`; `scripts/lib/config.py:1479` |
| **Hermes-Plugin-Writer** | Desired-Files berechnen, Manifest/Skills/Plugin-Shell rendern, managed Reconcile/Prune/Rollback | neu, Muster `scripts/lib/plugin_export.py:356-542`; Hookpoints `scripts/lib/sync_pipeline.py:1972-1980`, `scripts/lib/cli_commands.py:472-478` |
| **Hermes-Plugin-Shell** | `plugin.yaml` + `register(ctx)`; liest Manifest, registriert Skills/Routen (Commands erst W1 hinter eigenem Flag, O12), fail-closed bei fehlendem/inkompatiblem Manifest | Zielverzeichnis `plugin_dir` (Agent-meta-Koordinate, Vorschlag, exakter Name O1); Seams laut Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins, nicht im Repo belegt, O11) |
| **Delegation-Bridge** | Rolle + abstrakter Tier (inkl. `model_range`-Klemme nach H7) → Hermes-Route; Guard unbekannter Route/Profil; keine Modell-IDs/Keys/URLs | Manifest-Feld `tier`; Hermes-Config `delegation.backend`/Presets (Konsumentenseite, nicht von agent-meta erzeugt; Referenz-Plugin, nicht im Repo belegt) |
| **Manifest-Vertrag** | Versioniertes Datenformat zwischen Sync und Plugin (`format`, `format-version`, `agent-meta-version`, `content-hash`, `roles`, `routes`, später `capabilities`/`entities`); Plugin-Manifest JSON, Legacy-`manifest.yaml` bleibt YAML | Erweiterung von `manifest.yaml`-Vokabular (`hermes_export.py:453-463`) nur additiv oder mit eigenem Plugin-Manifest JSON (O16) |
| **Manifest-Pfadvertrag** | Auflösung des Manifests über Projekt ↔ Profil, Staleness, Trust, Fehlerverhalten | §6b; O13; `scripts/hermes_export.py:30-35` (Skills-Trust-Notiz als Analogie) |
| **Fleet-Anbindung** | Hermes in `providers`/Status; `trigger-sync` reconciled Plugin; `get-config` redigiert; kein Write-Pfad auf `plugins`/Hermes-Sektion | `scripts/lib/fleet_client.py:67`, `:76-82`; `scripts/lib/fleet_protocol.py:36`, `:197`; `docs/api/fleet-api-reference.md:74-90` |
| **Validierung/Doctor** | Registry-Konsistenz, Flag-Typen, Pfad-Containment, Manifest-Version | `sync.py --validate`; `scripts/lib/providers.py:908-916`, `:919-930`; Muster bestehender Consistency-Checks |

### 6a) Hermes-PAL-Profil (erwartete Werte/Semantik, RVW-HPP-1/3; vom Spec zu bestätigen — O14)

Alle Werte nutzen **vorhandene Enums/Typen**; keine erfundenen „verifiziert"-Werte. Ergänzende/provider-weite Flags werden konservativ `false`/`UNVERIFIED`/`[]` deklariert, damit Test-Pins und `ALL_PROVIDERS`-Matrix nicht mit falschen Zusicherungen grün werden. Das Profil ist gegen die Invarianten-Tests geprüft: `tests/test_topology_capability_invariant.py:90-200` (AC-13/15) und `tests/test_provider_three_file_invariant.py:104-179` (AC-15/24/25).

- **`config/provider-capabilities.yaml` → `capabilities.Hermes` (Pflichtfläche):**
  - Provider-weite Fläche: `skills: false`, `artifact-validation: true`, `artifact-validation-reason: null` (AC-24 verlangt einen nichtleeren Grund nur bei `false`; alle neun Bestandsprovider führen `true`/`null`, z. B. `config/provider-capabilities.yaml:421-423`), `mcp-remote-transport: "url"` (konservativer Enum-Default `url|transport|type`, `tests/test_provider_three_file_invariant.py:104,138-143`), `subagent_dispatch: false`, `parallel_execution: false`, `file_based_agents: false`, `text_mentions: false`, `hooks: false`, `commands: false` (explizit), `runtime_gate: advisory` (kanonischer Tier; kein belegter Hook/Plugin-Gate), `supports-permission-deny: false`, `route_intent_tool: false`, `ask_user_tool: false`, `subagent-shell: false`, `subagent-shell-verified-state: UNVERIFIED`, `worker_control_tools: []`, `fanout_mechanism: sequential-fallback`, `barrier_collect: false`, `structured_handoff: false`, `handoff_format: "json"` (nur konservativer Platzhalter, kein API-Versprechen), `runtime_model_override: {supported: false, verified_state: UNVERIFIED, tool_param: null, value_kind: null, token_map: {}, probe_ref: null}`, `topology_support: {primary: false, subagent: false, hybrid: false}` (spiegelt `main_agent_selectable: false` und `subagent_dispatch: false`; `hybrid` ist v1 überall `false`: `tests/test_topology_capability_invariant.py:173-184`), `topology_degrade: {primary: subagent, subagent: sequential-text, hybrid: subagent}` (jede `false`-Achse braucht ein Mechanismus-Wort aus `primary|subagent|sequential-text`, `tests/test_topology_capability_invariant.py:119-126,152-164`; Muster Continue `config/provider-capabilities.yaml:913-914`), `orchestrator_instances: {multiple: false, reason: "parallel_execution: false"}` (spiegelt `parallel_execution: false`, `tests/test_topology_capability_invariant.py:189-192`; Muster Copilot `config/provider-capabilities.yaml:1031`), `topology_verified_state: {primary: UNVERIFIED, subagent: UNVERIFIED, hybrid: UNVERIFIED, multiple: UNVERIFIED}` (alle vier Strukturen sind Pflicht, `tests/test_topology_capability_invariant.py:98-100,203-214`; `true`+`UNVERIFIED` ist verboten, AC-15/AC-16 `:151-157,286-299`).
  - Opt-in-Flags: `hermes-plugin-export: false` (Master-Flag: Plugin-Verzeichnis), `hermes-plugin-skills: false` (Rollen-Skills bündeln/registrieren), `hermes-plugin-routes: false` (Delegation-Routen), später `hermes-plugin-rules`, `hermes-plugin-hooks`, `hermes-plugin-mcp`, `hermes-plugin-commands` (jeweils inert ohne Master-Flag).
  - Mechanics-/Opt-in-Flags der bestehenden Tests explizit `false`: `hook-post-tool-use-failure`, `hook-file-changed`, `hook-stop`, `hook-pre-invocation`, `hook-post-invocation`, `hook-session-start`, `hook-subagent-start`, `hook-subagent-stop`, `hook-pre-compact`, `hook-config-change`, `hook-exec-args-form`, `antigravity-plugin-export`, `antigravity-plugin-skills`, `antigravity-plugin-mcp`, `antigravity-agent-main-agent`, `antigravity-agent-subagent`, `antigravity-agent-command-execution-policy`, `subagent-disallowed-tools-agent`, `subagent-max-turns`, `subagent-effort`, `subagent-skills`, `subagent-omit-claude-md`, `permissions-block-writes-outside-working-directories`, `opencode-permission-external-directory`, `opencode-plugin-hook-execute-after`, `opencode-plugin-hook-shell-create-before`, `opencode-plugin-hook-session-compaction`, `opencode-plugin-hook-session-context`, `opencode-plugin-hook-session-prompt`, `opencode-skill-autoinvoke-metadata`, `opencode-skill-disable-model-invocation`, `opencode-agent-hidden`, `opencode-agent-color`, `opencode-agent-steps`, `opencode-command-subagent`, `opencode-command-model-variant`, `opencode-config-instructions`, `opencode-mcp-protocol`.
  - IC-09-Pflichtkeys: `context_hard_cap_bytes: null`, `context_soft_cap_bytes: null`, `context_soft_cap_chars: null`, `context_soft_cap_lines: null`, `roster_in_harness: false` (konservativ, bis O11), `agents_md_visible_to_subagents: false`, `rules_read_channels: []` (kein belegter Projekt-Rules-Kanal) oder `["skills"]` (nur wenn O11 Skills als Rules-Kanal belegt — Vorschlag `[]`), `skills_discovery_dirs: ["<plugin_dir>/roles"]` (nicht leer; konkreter Name aus O1), `main_agent_selectable: false` (konservativ), `agents_md_precedence: concatenate`, `required_depth: 2` (IC-09-Minimum), `rules_required_suffix: null`, `subagent_allowlist_required: false`, `read_only_enforcement: none`, `strips_html_comments: false`, `legacy_artifacts: []`, `agent_config_format: markdown`, `surface_verified_state: {agents: UNVERIFIED, commands: UNVERIFIED, skills: UNVERIFIED, rules: UNVERIFIED, settings: UNVERIFIED, mcp: UNVERIFIED, workspace_agents_autoload: UNVERIFIED, context_file: UNVERIFIED}` (genau die vorhandenen Enum-Werte, `context_file` Pflicht).
  - Invarianten-/Pin-Hinweis: Der AC-16-Zählsnapshot (`40 Zellen = 25 derived / 15 UNVERIFIED`, `tests/test_topology_capability_invariant.py:251-283`; `tests/test_topology_probe_evidence.py:58-95,474-508`) wird in W0b mit dem zehnten Provider bewusst re-baselined (44 Zellen = 25 derived / 19 UNVERIFIED; `PRE_P0_BASELINE` um vier Hermes-Zellen `false|UNVERIFIED` erweitern, Provider-Pin 9→10).
- **`config/provider-bootstrap.yaml` → `bootstrap.Hermes`:** `mechanism: "file-based"` (vorhandener Begriff; keine neue Mechanik), `action: "none"`, `marker_id: "Hermes"`, `context_file: null`, `instructions_mode: "static"`, `description`: Registrierung erfolgt über Plugin-Laden/`register(ctx)` (laut Referenz-Plugin, nicht im Repo belegt; O11), kein Session-Bootstrap-Generator. (Muster KimiCode `:112-118`.)
- **`config/delegation-syntax.yaml` → `delegation_syntax.Hermes`:** vollständige `pipeline_notation` (`task_fmt`, `mention_fmt`, `loop_start`, `loop_item`, `parallel_start`, `parallel_item`, `fanout_start`, `fanout_item`, `conditional_start`, `conditional_item`, `sequential_start`, `sequential_item`; Muster KimiCode `:322-347`), `delegate`, `fanout`, `parallel_group`, `fallback`, `dispatch_reject_call`, `route_source_phrase`, `progress_report_baseline`, `bootstrap: "file-based"`, `tool_preamble: "false"`, `auto_parallel: false`, `parallel_pattern`, `handoff`. Wegen `parallel_execution: false`/`fanout_mechanism: sequential-fallback` müssen `parallel_start`/`fanout_start`/`fanout` **sequentielle** Formulierung tragen (kein Parallelversprechen; `delegation-syntax.yaml` Kopfregel `:9-15`, `fanout_contracts.py`); Delegationstext nennt Rolle/Task, keine Modell-IDs; `{{PAL_MODEL_SLOT}}` bleibt optional/unbenutzt.
- **`config/ai-providers.yaml` → `providers.Hermes`:** `agents_dir` = Plugin-/Rollenkoordinate (Vorschlag `plugin_dir`, O1), `agent_ext: ".md"`, `surface-version: "v1"`, `agent-discovery: false`, `model-format: "{model}"`, `agent-transform` (`tools-format` aus vorhandenem Enum, `tool-name-map: {}`, `reject-fields: []`), `plugin_dir` (Projekt-relativ, z. B. `.hermes-plugin`, O1), `has_rules: false`, `has_hooks: false`, `has_commands: false`, `has_settings: false`, `capabilities: []` (bis O11; widerspruchsfrei zu PAL-`skills: false`; AC-25 koppelt nur `skills: true` an `capabilities`/`skills_dir`, `tests/test_provider_three_file_invariant.py:154-166`), Q29-Pflichtkeys (`rules_read_channels`, `roster_in_harness`, `surface_verified_state`) wie oben belegt/`UNVERIFIED`, **keine** Modell-IDs.

### 6b) Manifest-Pfadvertrag Projekt ↔ Profil (RVW-HPP-4; O13)

**Problem:** Sync darf nur innerhalb der Projektwurzel schreiben (Nicht-Ziel) und erzeugt `plugin_dir` + Manifest dort; Hermes lädt Plugins profilbezogen. Ohne Vertrag sieht eine Profil-Installation ein frisch synchronisiertes Manifest nicht (Stale Copy) oder das Ladeverhalten eines Pfads außerhalb des Profils ist ungeprüft (`hermes_export.py:30-35` belegt nur Skills-Mechaniken `~/.hermes/skills/agent-meta`, `skills.external_dirs`, `hermes skills trust`).

**Optionen (O13):**
- **(a) Plugin-Shell einmal pro Profil + Manifest-Zeiger (Empfehlung, H8):** Die schlanke Shell wird einmal ins Profil installiert; sie löst das Manifest über einen expliziten Zeiger auf (Profil-Config/Env/`plugin-data`-Pointer auf den Projekt-`plugin_dir`). Voraussetzung: O11 belegt External-Path/Zeiger-Verhalten und Trust. Vorteil: Sync bleibt einzige Schreibinstanz, kein Kopierdrift; Nachteil: Profilabhängigkeit auf Projektpfad, Pfad-/Trust-Prüfung nötig.
- **(b) Copy pro Sync:** Shell + Manifest werden nach jedem Sync ins Profil kopiert. Vorteil: keine Pfadabhängigkeit; Nachteil: Staleness, doppelte Wahrheit, Kopier-/Trust-Schritt nach jedem Sync, „managed reconciliation" verwaltet nur die Projektquelle, nicht die Profilkopie.
- **(c) Symlink/externes Verzeichnis:** Profil verweist per Symlink auf `plugin_dir`. Vorteil: eine Quelle; Nachteil: Symlink-Ladeverhalten/Trust unbelegt, Containment-/Pfadrisiken (R18).

**Contract-Skizze (unverbindlich):**
```python
@dataclass(frozen=True)
class HermesManifestRef:
    project_root: Path        # aufgelöster Projekt-Checkout
    plugin_dir: Path          # projektrelativ; realpath muss unter project_root liegen
    manifest_name: str = "hermes-plugin-manifest.json"
    content_hash: str         # sha256 über Manifest-Rolle/Dateien
    agent_meta_version: str

def resolve_manifest(ref: HermesManifestRef) -> dict:
    """Loest den Manifest-Zeiger auf; lehnt absolute Pfade, '..' und
    Symlink-Escapes ausserhalb project_root ab (fail-closed)."""
```
- **Staleness-Erkennung:** Manifest trägt `content-hash`, `format`, `format-version`, `agent-meta-version`, `generated-at`; der Managed-Index führt denselben Hash. Bei Copy-Modus vergleicht das Plugin Manifest-Hash/Version mit der Profilkopie bzw. meldet eine sichtbare Staleness-Warnung/Fehler; bei Zeiger-Modus ist das Projekt-Manifest die einzige Quelle, Staleness entfällt (dafür Pfad-/Trust-Prüfung).
- **Fehlerverhalten:** Fehlt das Manifest, ist `format`/`format-version` unbekannt oder der Hash inkonsistent, registriert das Plugin **nichts** (kein Teilzustand) und loggt eine klare, redigierte Meldung; es versucht nicht, aus Templates zu rendern. Veraltetes Manifest im Copy-Modus wird nicht still akzeptiert (Warnung/Fehler gemäß O13).
- **Trust-Schritt:** Installation/Trust ist ein expliziter Nutzer-/CLI-Schritt; der Sync vertraut nichts automatisch an und schreibt nicht ins Profil. Ein „managed reconciliation" bezieht sich **nur auf den projektlokalen `plugin_dir`**; eine Runtime-/Profilkopie ist Installationsartefakt und wird nicht vom Sync reconciled (Update = erneuter Install/Sync-Kopie oder Neustart mit Zeiger).
- **IC-Skizze:** `plugin_dir` (Projekt) → Manifest-Ref (Pfad + Hash + Version) → Plugin-Resolver prüft Containment/Format/Hash → `register(ctx)` liest nur aufgelöste, geprüfte Pfade.

### 6c) Threat-Model (Kurzform, internes Werkzeug-Niveau; RVW-HPP-7)

1. **Was wird installiert/ausgeführt?** Der managed Plugin-Shell-Code (`__init__.py`, Manifest-Leser, `register(ctx)`) läuft mit den Privilegien des Hermes-Profils bei jedem Laden; W1 ergänzt optional Hook-/Command-Handler und einen read-only Dashboard-Endpunkt. Es gibt keinen Netzwerk-Client im MVP.
2. **Trust-Grenze/Provenienz des Plugin-Verzeichnisses:** Ein projektlokales `plugin_dir` ist standardmäßig **untrusted** (Analog `hermes skills trust`-Hinweis `scripts/hermes_export.py:30-35`); Sync markiert Herkunft über `.agent-meta-managed` + Manifest-Hash/Version, vertraut aber nichts automatisch an; der Nutzer bestätigt Trust/Installation explizit.
3. **Manifest-Pfadvalidierung auf Plugin-Seite:** Jeder Manifest-Pfad muss relativ zum aufgelösten Plugin-/Projekt-Root sein; absolute Pfade, `..`, NUL/Bytes außerhalb und Symlink-Escapes werden per `realpath`-Containment abgelehnt (Path Traversal). Nur allowlistete Dateinamen/Datentypen werden gelesen.
4. **Failure-Isolation beim Hermes-Load/`register(ctx)`:** Manifest-Parsing und jede Registrierung (Skill, Route, Command) werden einzeln gekapselt (try/except, Fehler loggen, keine Teilregistrierung); ein defektes Manifest oder eine Plugin-Exception darf Hermes-Start nicht in einen unkontrollierten Zustand bringen. Ob ein Fehler den Start abbricht oder das Plugin isoliert übersprungen wird, klärt O11 (R14).
5. **W1-Handler/Dashboard-Exposition:** nur nach Seam-Probe; Dashboard read-only, authentifiziert, profile-scoped, Origin-/CSRF-Schutz; Hooks/Rules nur mit eigenem Opt-in und nach Prüfung der Antigravity-Präzedenz, die Rules/Hooks wegen Doppel-Ausführung bewusst entbündelt (`scripts/lib/plugin_export.py:14-17`).
6. **Manifest-Format:** neues Plugin-Manifest als **JSON** (kein YAML-Parser-Zwang in der Hermes-Runtime; Legacy-`manifest.yaml` bleibt YAML nur für `hermes_export.py` im Sync-Kontext) — O16 bestätigt das endgültig.

**Vorgeschlagene Config-Keys (Default `false`, vom Spec zu bestätigen):**

- `config/provider-capabilities.yaml` → Provider-Block `Hermes`: siehe §6a (`hermes-plugin-export`, `hermes-plugin-skills`, `hermes-plugin-routes`, später Rules/Hooks/MCP/Commands).
- `config/ai-providers.yaml` → Block `Hermes`: siehe §6a (`plugin_dir`, `model-format`, Capability-Listen, Q29-Pflichtkeys belegt/`UNVERIFIED`).
- `project.yaml`: im MVP **kein** neuer Top-Level-Key; Opt-in über bestehende `ai-providers`-Auswahl + Framework-Flags. Fleet bleibt beim bestehenden `fleet:`-Block (`config/project-config.schema.json:2596-2613`); eine zukünftige Hermes-Sektion wäre never-writable.

**Sicherheits- und Verantwortungsgrenzen (Verbindungslinie):**

- **agent-meta-Sync erzeugt — Plugin konsumiert/registriert.** Das Plugin liest nur generierte Dateien im managed Verzeichnis; es rendert nicht, liest keine Templates, ruft kein `sync.py`.
- Fehlendes oder versionsinkompatibles Manifest → Plugin registriert **nichts** oder bricht mit klarer Meldung ab (kein Teilzustand); Plugin-Exceptions bei `register(ctx)` werden isoliert/logged (§6c, R14).
- Keine Secrets/Keys/URLs in generierten Artefakten; nur abstrakte Tiers; nur Routennamen + Beschreibungen erreichen das Modell.
- Schreibzugriffe des Sync ausschließlich innerhalb der Projektwurzel über `safe_path`/`write_atomic`; `<HERMES_HOME>/plugin-data/…` ist Hermes-eigener Zustand und wird vom Sync nie berührt; Profil-Installation/Runtime-Kopie bleibt außerhalb der Sync-Ownership (§6b).
- Profil-/Manifest-Pfade werden auf Plugin-Seite gegen Traversal/Symlink-Escape validiert (§6c).
- Dashboard-Endpunkte (falls W1): authentifiziert, profile-scoped, read-only, Origin-/CSRF-Schutz; exakte Mount-API ist OQ.

Schnittstellen-Skizze (Denkmodell, keine Zusage):

```python
@dataclass(frozen=True)
class HermesRoute:
    role: str
    tier: str                  # abstrakter Tier, nie Modell-ID; model_range-geklemmt (H7)
    description: str
    keywords: tuple[str, ...]

def desired_hermes_plugin_files(
    project_root: Path, config: dict, agent_meta_root: Path
) -> dict[str, bytes]:
    """Leeres Dict ohne Master-Flag; sonst Plugin-Shell + JSON-Manifest + Skills."""

def sync_hermes_plugin(
    project_root: Path, config: dict, provider_config: dict, caps: dict,
    log: SyncLog, dry_run: bool, agent_meta_root: Path,
) -> None:
    """Managed Reconcile inkl. Prune und Voll-Rollback bei Flag off."""
```

Plugin-Seite (nur Seams laut Referenz-Plugin `advanced-delegation`, NousResearch/hermes-official-plugins, nicht im Repo belegt — bis O11-Evidenz unverifiziert):

```python
def register(ctx) -> None:
    """Liest das generierte JSON-Manifest; registriert Skills/Routen (Commands optional/später W1).
    Kein Rendering, keine Template-/Config-Auswertung; Pfadvalidierung + Isolation."""
    # ctx.register_skill(name, path, description)
    # ctx.register_delegation_provider(...)  # Route-Guard: unbekannt -> Fehler
    # optional/später: ctx.register_command(...), ctx.register_cli_command(...)
```

## 7. Datenfluss

1. Ein Projekt wählt Hermes als Provider (`ai-providers`) und setzt die Hermes-Capability-Flags gezielt auf `true` (strict bool, `providers.py:908-916`) — erst nach W0a-Probe.
2. `sync.py` löst Provider und Rollen auf (Zielbild: `ActiveSet`-Konsum gemäß Q29; bis dahin bestehende Rollen-Discovery mit dokumentiertem Abweichungsrisiko R11), rendert Personas über einen Plugin-/Hermes-Kontext und baut Manifest + `HermesRoute`-Liste aus `role-defaults`/Tiers — **ohne** Modell-IDs; auf die Routen wird die `model_range`-Klemme (H7) angewandt (Rolle/size_class, Preset-Normalisierung, Overrides gewinnen).
3. Der Hermes-Plugin-Writer berechnet die gewünschten Dateien in-memory, vergleicht gegen den `.agent-meta-managed`-Index, schreibt atomar, löscht verwaiste managed Dateien und pruned leere Verzeichnisse; `--dry-run` schreibt nichts. Liegt eine projekt-eigene Datei im Weg, bleibt sie unangetastet (Warnung).
4. Installation/Trust ins Hermes-Profil erfolgt außerhalb des Sync (Katalog/`hermes plugins install` laut Referenz-Plugin — nicht im Repo belegt, O11 — bzw. Verzeichnis-/Trust-Schritt, O2/O13/O16); Profile sind getrennt (per-Profil-Installation). **Manifest-Pfadvertrag (§6b):** Entweder (a) Shell einmal pro Profil + Zeiger auf Projekt-`plugin_dir` (Empfehlung H8) oder (b) Copy pro Sync mit Hash/Version und Staleness-Erkennung; Sync reconciled nur den Projekt-`plugin_dir`, nie die Profilkopie.
5. Beim Laden ruft Hermes `register(ctx)` auf (laut Referenz-Plugin, nicht im Repo belegt, O11); das Plugin löst das Manifest gemäß Pfadvertrag auf, validiert Pfade/Format/Hash und registriert Skills und Delegation-Routen. Fehlt das Manifest, passt die Formatversion nicht oder schlägt ein Pfad-/Hash-Check fehl, bricht die Registrierung fehlgeschlossen ab (nichts registriert, klare Meldung); Plugin-Exceptions werden pro Registrierung isoliert (§6c/R14).
6. Zur Laufzeit fragt Hermes den Delegation-Provider nach der Route für Rolle/Tier; der Provider antwortet aus dem Manifest (Route/Profil), unbekannt → Fehler; die konkrete Modellwahl trifft Hermes über seine eigene Konfiguration (`delegation.backend`/Presets, laut Referenz-Plugin, nicht im Repo belegt); Lifecycle bleibt beim Hermes-Core.
7. Zustand/Besitz: generierte Artefakte + Managed-Index liegen im Projekt (agent-meta besitzt und reconciled sie); Hermes-eigene Zustände/Routen-Ledger unter `<HERMES_HOME>/plugin-data/…` gehören Hermes und werden nie vom Sync gelesen/geschrieben; Profil-/Runtime-Kopien sind Installationsartefakte außerhalb der Sync-Ownership.
8. Fleet: Der Admin-Server (separater Prozess) enrollt/heartbeated/pollt über die bestehenden `/v1/*`-Routen (10 IC-7-Routen + `/healthz`); `fleet-status-v1.providers` listet Hermes als String, sobald der Provider im enrolled Projekt-Checkout aktiv ist (belegt weder Installation noch Version, R17). `trigger-sync` löst einen Sync aus, der Schritt 3 reconciled; `get-config` liefert redigierte Konfiguration; `put-config` kann `plugins`/Hermes-Sektion nicht schreiben (Never-Writable, Gate); kein Hermes-Profil-/Runtime-Config-Zugriff über Fleet.
9. Fehlerpfade: Flag aus → keine Hermes-Datei, Ausgabe byte-identisch; Flag an + fehlendes PyYAML/ungültige Tiers → lauter Fehler wie heute (`hermes_export.py:592-596`); Registry-Lücke → `--validate`/Startfehler (fail-closed); Plugin-Manifest-Fehler/Staleness → keine Teilregistrierung; fehlendes/inkompatibles Manifest oder Pfad-Escape → fail-closed.

## 8. Offene Entscheidungen für den User

| ID | Frage | Vorschlag |
|---|---|---|
| **O1** | Zielkoordinate des Plugin-Verzeichnisses: projektrelativer Pfad (Name/Struktur) und ob er als `plugin_dir` in `ai-providers.yaml` geführt wird | **Projektrelatives, konfigurierbares `plugin_dir`** (analog Antigravity-Key, `ai-providers.yaml:400`); konkreter Default erst nach Hermes-Ladeprobe, weil Hermes primär profilbezogen arbeitet und keine Repo-Autoload-Zusage belegt ist. |
| **O2** | Verteilung/Installation ins Hermes-Profil: `hermes plugins install` aus gepinntem Katalog vs. Symlink/externes Verzeichnis; Update-/Trust-Schritt | **Sync erzeugt nur im Projekt; Installation/Update pro Profil über den dokumentierten Hermes-Weg** (`hermes plugins install` laut Referenz-Plugin, nicht im Repo belegt, O11; bzw. Trust-Befehl); kein Schreiben nach `~/.hermes` durch Sync. |
| **O3** | MVP-Featureumfang — *vorbelegt durch H5* | **Rollen-Skills + Delegation-Routen + Provider-Eintrag + Fleet-Provider-Liste**; Rules, Hooks, MCP, Dashboard, Commands erst in W1 hinter eigenen Flags und nach Probe. |
| **O4** | `hermes_export.py`-Zuschnitt und Manifest-Kompatibilität — *vorbelegt durch H3* | **Als Kompatibilitäts-CLI/Subkommando behalten** (A3b); `manifest.yaml`-Format `hermes-skillpack` `0.1.0` unverändert; Plugin-Datenformat (JSON) versioniert separat. |
| **O5** | Wo lebt das Tier→Modell-Mapping? | **In Hermes-Config** (`delegation.backend`/Presets); agent-meta liefert nur Routennamen + abstrakte Tiers; optionaler Preset-Generator erst W2. |
| **O6** | Dashboard-API: Umfang und Sicherheit | **Read-only Status/Routen in W1**, authentifiziert + profile-scoped + CSRF/Origin geschützt; exakte Mount-API erst nach Probe; keine Schreibendpunkte. |
| **O7** | Fleet-Sprecher — *vorbelegt durch H4* | **Admin-Server-Client bleibt einziger Sprecher (C1)**; Plugin-Netzwerk (C2) nur mit eigenem Concept/Threat-Model; Datei-Brücke (C3) optional W2, Scope nach O15. |
| **O8** | Fleet-Schreibpolitik für eine Hermes-Konfigurationssektion — *vorbelegt durch `REMOTE_NEVER_WRITABLE`* | **Never-writable** wie `plugins` (`fleet_client.py:79-82`); `put-config` fasst Hermes-/Plugin-Daten nicht an; `allow-remote-write` bleibt separat. |
| **O9** | Mindest-Hermes-Version und Degradation — **bedingt auf O11-Probe** | **`requires_hermes: ">=0.22.5"`** (unverifizierte Auftragsangabe aus Referenz-Plugin `advanced-delegation`, nicht im Repo belegt); ohne erfüllte Version/Seam fehlt der Plugin-Routen-Teil laut, kein stiller Fallback; Pin erst nach O11-Evidenz fixieren. |
| **O10** | `ActiveSet`-Konsum vs. #800-MVP — *vorbelegt durch Q29* | **MVP nutzt `ActiveSet` für den Hermes-Export, wenn #800-Spec ihn ohnehin verlangt** (Q29); falls nicht, Abweichung explizit dokumentieren und Rollen nur aus aktiver Menge exportieren. |
| **O11** | Runtime-/Seam-Probe vor W0b/W1 — **explizites Gate** | **Eigene Probe (Issues #860/#1577-Muster)** mit Runbook + Evidenz für: `requires_hermes`-Verhalten, `plugin.yaml`-Keys, `register(ctx)`-Signatur, `register_skill`, `register_delegation_provider`, Dashboard-Mount, `/api/plugins/...`, Installations-/Trust-Schritt, `delegation.backend`, Manifest-Zeiger/Copy-Verhalten; erst Evidenz, dann Spec-Festlegung/W0b. |
| **O12** | Command-Mapping (falls W1) | **Nur kuratierte agent-meta-Commands** mit Plugin-Handler (z. B. Status/Reconcile-Hinweis); keine 1:1-Abbildung aller Template-Commands. |
| **O13** | Manifest-/Install-Pfadvertrag Projekt ↔ Profil (RVW-HPP-4) — *vorbelegt durch H8 (bedingt auf O11)* | **Option (a): Plugin-Shell einmal pro Profil + expliziter Manifest-Zeiger auf Projekt-`plugin_dir`**; Fallback (b) Copy pro Sync mit Hash/Version + Staleness-Erkennung, wenn O11 keinen Zeiger belegt; Symlink (c) nur mit Trust-Beleg. Managed Reconciliation gilt nur für Projekt-`plugin_dir`. |
| **O14** | PAL-/IC-09-Keywerte und Pin-Rebaseline (RVW-HPP-1/3) | **§6a-Werte übernehmen** (vorhandene Enums, konservativ `false`/`UNVERIFIED`/`[]`), inklusive explizitem Test-Inventar und `test_roster_in_harness_spec_values`-Rebaseline in W0b; offene Abweichungen nur per Probe begründet. |
| **O15** | Hermes-only-Fleet-Sichtbarkeit und Scope von C2/C3 (RVW-HPP-5) | **MVP: Hermes-only = out of scope**; C2/C3 nur als späterer eigener Baustein mit eigenem Concept/Threat-Model; Entscheidung, ob überhaupt Zielscope, hier offen. |
| **O16** | Plugin-Trust/Provenienz und Manifest-Format (YAML vs. JSON) (RVW-HPP-7/8) | **Neues Plugin-Manifest als JSON** (kein YAML-Parser-Zwang in Hermes-Runtime; Legacy-`manifest.yaml` bleibt YAML für `hermes_export.py`); Trust/Installation explizit durch Nutzer (O11 prüft Trust-Verhalten); JSON endgültig bestätigen. |

## 9. Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **`standalone.py` als gemeinsame Quelle**: Erweitert man Export/Persona-Rendering, können bestehende Neutralisierungen (`_ORCHESTRATION_FALLBACKS`, `_CONDITIONAL_FALSE_FLAGS`) verloren gehen und Standalone-Ausgaben verändern | Getrennter Render-Kontext für Hermes-Plugin (Default-Fall bleibt Standalone); bestehende Goldens (`standalone/agents/**`, Fixtures) als Regressionsnachweis; keine Semantikänderung an Neutralisierungen | mittel (Kernrisiko) |
| **R2** | **Golden-Drift**: Standardausgabe oder `hermes_export.py`-Format ändert sich versehentlich | Invariante „ohne Opt-in byte-identisch"; `tests/test_hermes_export.py` und Goldens bleiben unverändert; neue Tests nur für Opt-in-Pfad | gering |
| **R3** | **Hermes-API-/Versionsdrift**: Seams/Version `>=0.22.5` und Plugin-Ladeverhalten sind nicht durch Repo-Evidenz belegt (externe Auftragsangabe Referenz-Plugin `advanced-delegation`); Hook-/MCP-/Dashboard-Verträge unbekannt | Runtime-Probe (O11) als explizites Gate vor Spec-Fix/W0b; nur belegte Seams nennen; `requires_hermes` erst nach Probe pinnen (O9); unbekannte Feature-Klassen hinter Flags/OQ | mittel |
| **R4** | **Per-Profil-Installation**: Profile laufen auseinander; Sync erzeugt Projektartefakt, installierte Kopie ist älter | Manifest-Pfadvertrag §6b (H8/O13): Zeiger-Modus empfohlen, Copy-Modus mit `content-hash`/Version + Staleness-Erkennung; sichtbare Drift-/Versionsanzeige; dokumentierter Installations-/Update-Schritt (O2/O13) | mittel |
| **R5** | **Fail-closed Provider-Validation & Drei-Datei-Invariant**: fehlende PAL-Einträge führen zu Hard-Error (gut) oder stiller PAL-Degradierung (falls Test umgangen); neue Pins brechen bestehende Tests | Alle vier Dateien im selben W0b-Slice; `tests/test_provider_three_file_invariant.py`; Test-Inventar + Pin-Rebaseline (W0b-1); Schema-Enum regenerieren; `--validate`-Tests | gering |
| **R6** | **Secrets in Fleet-/Plugin-Config**: Token/Keys/URLs könnten in Manifest, Plugin-Config oder Heartbeat lecken | Token nur env/token-file (chmod 600); Manifest ohne Secrets/Modell-IDs; nur Namen/Beschreibungen ans Modell; Fleet-Redaction; Hermes-Sektion never-writable; Review/Test auf Leckmuster | gering–mittel |
| **R7** | **Rückwärtskompatibilität `hermes_export.py`**: Format-/Layoutänderungen brechen Bestandspacks (`hermes-skillpack` `0.1.0`, `roles/agent-meta-<role>/`) | A3b: Legacy-Weg byte-gleich; format-version nur additiv/bumpen; Golden-Tests bestehen bleiben | gering |
| **R8** | **Abhängigkeiten #877/#958 und #800/ActiveSet**: ungebaute Concepts bzw. Spec-Gate; vorzeitiger Einbau erzeugt toten/falschen Vertrag | Manifest vorwärtskompatibel versionieren, aber keine Familien-/Projektrollen-Inhalte in v1; #800-Spec/Probe-Gate respektieren | mittel |
| **R9** | **Managed-Index vs. Hermes-eigene State-Dateien**: Kollision zwischen agent-meta-Ownership und `<HERMES_HOME>/plugin-data/…` | Harte Trennung: Sync schreibt nur Projekt-`plugin_dir`; Hermes-Daten nie lesen/schreiben; Containment über `safe_path` | gering |
| **R10** | **Dashboard-Auth/CSRF**: Plugin-Endpunkt könnte unauthentifiziert/CSRF-anfällig sein | Nur read-only, authentifiziert, profile-scoped, Origin-Guard; Mount-API erst nach Probe; kein Endpunkt im MVP | gering (solange W1-Probe läuft) |
| **R11** | **Inaktive Rollen im Export** (Q29/ActiveSet): Export könnte Rollen routbar machen, die im Projekt deaktiviert sind | `ActiveSet`-Konsum im Export (O10) + Test „keine Route für inaktive Rolle"; bis dahin Abweichung dokumentieren | mittel (v1) |
| **R12** | **Doppelwirkung durch Plugin-Hooks/Rules** (falls W1): zusätzlich zu Standalone-/Skill-Inhalten doppelte Ausführung/Injektion | Hooks/Rules nur nach Seam-Probe und eigenem Opt-in; Single-Source: kein zweiter Inhaltskanal für dieselbe Rolle; Antigravity-Präzedenz `plugin_export.py:14-17` | mittel (erst W1) |
| **R13** | **Runtime-Manifest-Parsing/Format**: YAML-Manifest bräuchte einen YAML-Parser in der Hermes-Runtime; fehlender Parser oder Formatdrift bricht Laden | Plugin-Manifest ist **JSON** (O16/H2), Legacy-`manifest.yaml` bleibt YAML nur im Sync-Kontext; Format-/Version-Check fail-closed; kein Parsen zur Laufzeit außer stdlib-JSON | gering |
| **R14** | **Malformed Manifest / Plugin-Exception bei `register(ctx)`**: Startup bricht statt „registriert nichts" oder hinterlässt Teilzustand | Manifest-Schema/Version/Hash zuerst prüfen; jede Registrierung einzeln kapseln (`try/except`, loggen, keine Teilregistrierung); O11 prüft Startup-Fehlerverhalten; keine Generierung/Pfadzugriffe zur Laufzeit | mittel |
| **R15** | **False-verified PAL-/IC-09-Daten**: Pflichtkeys/`surface_verified_state`/Veredicts werden zur Testbefriedigung auf „verified" gesetzt und erzeugen falsche Render-/Doctor-Aussagen | Nur vorhandene Enum-Werte (`UNVERIFIED`), explizit `false`/`[]`/`null` in §6a; Tests und Review verbieten `VERIFIED-*` ohne Probe-Evidenz; Pin-Rebaseline ändert nur Provider-Dict, nicht Semantik | gering–mittel |
| **R16** | **Dual-Render-Drift Standalone vs. Plugin-Persona**: getrennter Plugin-Render-Kontext entwickelt sich auseinander von `standalone/`-Personas (z. B. DoD/Status-Blöcke in W1) | Gemeinsamer `render_standalone_agent`-Kern; expliziter Golden-/Diff-Test zwischen Standalone- und Plugin-Persona für identische Rollen; Abweichungen nur als bewusste, dokumentierte Flags | mittel |
| **R17** | **Fleet-`providers` ist String-Liste**: belegt weder Plugin-Installation noch -Version; Fleet-Sicht kann Anwesenheit suggerieren, die keine Installation/Version garantiert | Doku/Status klar kennzeichnen (nur Provider-Auswahl im enrolled Projekt-Checkout); Version/Installation nur über Manifest/sync-Status lokal; Scope/Anbindung O15 | gering |
| **R18** | **Plugin-Trust/Code-Execution/Path-Traversal**: Projektlokales Plugin ist untrusted; Manifest-Pfade oder W1-Handler/Dashboard könnten außerhalb erlaubter Pfade lesen/ausführen; Trust-Schritt könnte umgangen werden | §6c-Threat-Model: Trust explizit durch Nutzer, Provenienz über Managed-Index/Manifest-Hash; Plugin-seitige Pfadvalidierung (relative Pfade, realpath-Containment, kein `..`/Symlink-Escape); W1-Handler nur nach Probe, Dashboard auth/CSRF/read-only; Failure-Isolation R14 | mittel |
| **R19** | **Manifest-Staleness über Projekt-/Profilgrenze**: Profilkopie sieht frisch synchronisiertes Projekt-Manifest nicht; Staleness bleibt unbemerkt oder Zeiger bricht | Pfadvertrag §6b/O13 (H8): Zeiger-Modus empfohlen, Copy-Modus mit Hash/Version-Vergleich + sichtbarer Staleness-Meldung; fehlendes/veraltetes Manifest fail-closed; Profil-Installation/Update als dokumentierter Schritt | mittel |
| **R20** | **`model_range` vs. Ein-Tier-pro-Rolle im Manifest**: Klemme je `size_class` passt nicht in einen einzigen Manifest-Tier; Taskgrößenwechsel zur Laufzeit kann außerhalb der Klammer liegen | Manifest v1 exportiert den geklemmten Tier der Rollen-`size_class` + dokumentierte Grenze; Test der Klemme für aktive Rollen und Overrides; `tiers_by_size` als W2-Erweiterung; keine Modell-IDs; ADR-0010-Vorrang (Overrides/`ignore-tiers`) wird übernommen | mittel |

## 10. Betroffene Flächen (Schätzung, nicht gemessen) und Trace/Referenzen

Die Zahlen sind **Schätzungen** aus Abschnitt 6, ±30 %; gemessene Vergleichsgrößen in Klammern.

| Fläche | Geschätzte Dateien | Anmerkung |
|---|---|---|
| Provider-Registries + Schema + PAL-Profil | 5–8 | `ai-providers.yaml`, drei PAL-Dateien (`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`; zusammen vier Dateien), Schema-Enum/Generated-Artifacts; §6a |
| Hermes-Plugin-Writer + Sync-Hooks | 5–8 | neues Writer-Modul (Muster `plugin_export.py`), `sync_pipeline.py`, `cli_commands.py` Test-Repo-Pfad, Log/Summary |
| Plugin-Shell/Datenvertrag | 4–6 | `plugin.yaml`, `__init__.py` (register, Manifest-Leser, Route-Guard, Pfadvalidierung), JSON-Manifest-Typen |
| `hermes_export.py` + Render-Kontext | 3–5 | Wrapper/Subkommando, getrennter Render-Kontext, Standalone-Golden-Schutz |
| Delegation-/Routing-Brücke | 2–5 | Manifest-Routen, `model_range`-Tier-Abbildung (H7), Guard-Tests, Ein-Tier-pro-Rolle-Test |
| Fleet | 1–3 | Provider-Liste/Sync-Status (gedeckt), ggf. Doku/Schema-Anpassung, Blocklist-Prüfung |
| Doku/Index/ADR | 8–12 | Howto `docs/howto/hermes-skill-pack.md`/neues Plugin-Howto, `docs/INDEX.md`, **Pflicht-ADRs** (mindestens H1/H2/H4, dazu H7), Fleet-Doku, Probe-Runbook/Evidenz |
| Tests/Goldens/Szenarien | 14–22 | Plugin-Writer/Reconcile, Provider-Invariant, PAL-/IC-09-Tests + Pin-Rebaseline (`tests/test_capability_keys_ic09.py`, `tests/test_provider_agnostic_dispatch.py:570-703`, `tests/test_ask_user_capability.py:21-55`, `tests/test_provider_config_contracts.py`, `tests/test_claude_hook_mechanics.py:198`, `tests/test_subagent_controls.py:91`, `tests/test_topology_capability_invariant.py:90-200`, `:251-299`, `:315-352`, `tests/test_topology_probe_evidence.py:58-95`, `:450-508`, `tests/test_subagent_lifecycle_hooks.py:85`, `tests/test_provider_three_file_invariant.py:104-179`, `tests/conftest.py:50-78`), Manifest-Kompatibilität/Pfadvertrag, Rollback/Dry-Run, Fleet-Status, Golden-Schutz (Vergleich #1535/#527) |
| **Summe** | **44–75 Dateien** | Größenklasse **XL**, Schätzung ±30 % |

**Verdikt der Größe:** XL; der W0b-Registry-Eintrag allein berührt vier Config-Dateien plus Schema und ein dokumentiertes Test-/Pin-Inventar; die Test-Inventar-Liste ist Teil des Aufwands, nicht ein Nebeneffekt.

**Trace/Referenzen:** Issues #527, #800, #958, #877, #820, #1535, #860/#1577 · `docs/specs/2026-10-11-context-profiles-spec.md:333`, `:2598` (Q29) · `docs/superpowers/plans/2026-11-11-phase-g-provider.md:35`, `:60`, `:68`, `:78`, `:97` (G-N1), `:110` (Task 8 gesperrt) · `scripts/hermes_export.py` · `scripts/lib/standalone.py:85-120`, `:134-247`, `:473-522` · `scripts/lib/plugin_export.py:14-17`, `:32-66`, `:356-542` · `scripts/lib/providers.py:908-916`, `:919-930` · `scripts/lib/config.py:1479-1509` · `scripts/lib/sync_pipeline.py:1966-1971`, `:1972-1980` · `scripts/lib/cli_commands.py:472-478` · `config/project-config.schema.json:2596-2613` · `scripts/lib/fleet_client.py:10-15`, `:67`, `:76-82`, `:116-152`, `:849-850` · `scripts/lib/fleet_protocol.py:36`, `:197-199` · `docs/api/fleet-api-reference.md:74-90` · `scripts/lib/model_resolution.py:517-621`, `:761-769` · `scripts/lib/tier_mapping.py:89-111` · `docs/adr/0010-model-range-tier-clamp.md` · `docs/howto/hermes-skill-pack.md` · `docs/concepts/2026-12-14-project-roles-958-concept.md` · `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` · Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins, extern, nicht im Repo belegt, laut Referenz-Plugin).

## 11. Migrations-Invarianten

1. **Ohne Opt-in byte-identisch**: Capability-Flags fehlen/`false` ⇒ keine Hermes-Plugin-Dateien, keine Änderung an bestehender Provider-Ausgabe und Goldens.
2. **`hermes_export.py` bleibt kompatibel**: gleiche Flags, gleiches Ausgabe-Layout (`roles/agent-meta-<role>/…`), gleiches `manifest.yaml`-Format (`hermes-skillpack` `0.1.0`), additiv-only; bestehende Tests bleiben grün.
3. **Standalone-Neutralisierung unverändert**: `standalone/agents/**`-Goldens und `_ORCHESTRATION_FALLBACKS`/`_CONDITIONAL_FALSE_FLAGS` behalten ihre Semantik; Plugin-Kontext ist ein separater Pfad.
4. **Registry-Konsistenz fail-closed**: Hermes nur vollständig registriert (`ai-providers.yaml` + drei PAL-Dateien `provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml` + Schema-Enum); unvollständig ⇒ Validierungsfehler; PAL-/IC-09-Werte nach §6a mit vorhandenen Enum-Werten (`UNVERIFIED`, explizit `false`), Pins in W0b re-baselined.
5. **Managed Rollback**: Flag aus entfernt nur indexierte managed Dateien und pruned leere Verzeichnisse; projekt-eigene Dateien bleiben; kein Schreibzugriff außerhalb der Projektwurzel; Dry-Run schreibt nichts; Profil-/Runtime-Kopien sind nicht Teil der Sync-Ownership.
6. **Keine Secrets, keine Modell-IDs**: generierte Artefakte/Manifeste/Routen enthalten nur abstrakte Tiers (ggf. `model_range`-geklemmt), Routennamen/Beschreibungen; keine Keys/URLs/Tokens.
7. **Fleet-Verhalten stabil**: ohne `fleet:`-Block unverändert; Gates (`FLEET_WRITE_GATE`), Allowlist/Blocklist, Redaction, Nonce bleiben; `plugins` und eine Hermes-Sektion werden nie remote geschrieben; Hermes erscheint in `providers` nur bei genutztem, enrolled Projekt-Checkout; kein Hermes-Profil-/Runtime-Config-Zugriff über Fleet.
8. **Plugin konsumiert nur und ist fail-closed/isoliert**: kein Generator/Renderer im Plugin; fehlendes/inkompatibles Manifest, Pfad-Escape oder Hash-Fehler ⇒ fehlgeschlossene Registrierung ohne Teilzustand; Plugin-Exceptions bei `register(ctx)` werden isoliert (§6c/R14).
9. **#877/#958 nicht vorweggenommen**: Manifest reserviert Raum versioniert, enthält aber keine Familien-/Projektrollen-Inhalte, solange deren Concepts nicht freigegeben/umgesetzt sind.
10. **`model_range`-Semantik konsistent**: Hermes-Routenableitung übernimmt die bestehende Klemme (ADR 0010 P1–P5); Overrides/`ignore-tiers` gewinnen; Modell-IDs bleiben unzulässig.

## 12. Plan-/Issue-Abgleich und Handoff (RVW-HPP-12)

**Plan-/Issue-Abgleich:**
- **Phase-G-Plan `docs/superpowers/plans/2026-11-11-phase-g-provider.md`:** G-N1 (Entscheidung 34, Option A) bleibt Basis; dieses Concept **erweitert und modifiziert** sie um PAL-Profil, dünnes Plugin, Manifest-Pfadvertrag und Fleet-Sicht (C1). Task 0b erwartete `docs/specs/2026-11-11-800-hermes-provider-target-spec.md` (`plan:70`); dieser erwartete Spec-Pfad gilt als **abgelöst** — die Spec wird unter dem Trace-Anker `spec-id: SPEC-hermes-plugin-provider` geschrieben und dokumentiert die Abweichung zu Phase-G Task 0b ausdrücklich. Task 8 ist bis O11-Probe-Evidenz gesperrt (`plan:97`, `:110`, G-O1) und wird **nicht parallel** zu W0a/W0b ausgeführt; er wird durch W0a/W0b ersetzt/aktualisiert (inkl. Test-/Pin-Inventar aus §5).
- **Issue #800:** bleibt offen; Abschluss über den Provider-Eintrag in W0b (nicht über den alten Task-8-Pfad allein). **Issue #527:** bleibt als gelieferter Legacy-Export unverändert (A3b).
- **ADR-Pflicht (verbindlich):** Vor/während der Spec sind ADRs für die bindenden Entscheidungen H1 (Provider-Target-Form), H2 (dünnes Plugin) und H4 (Fleet-Sprecher) Pflicht (ADR-Serie 0001–0010 fortschreiben, z. B. 0011 ff.); ergänzend H7 (`model_range`-Klemme) und H8 (Manifest-Pfadvertrag). Die ADRs sind kein „ggf."-Nebenprodukt.

**Handoff:** Nächster Schritt: **`concept-reviewer`** (Critic-Schleife, max. 3 Iterationen), danach **User-Freigabe**, danach zwingend **O11-Probe** (Runbook + Evidenzdatei; Umfang: `requires_hermes`-Verhalten, `plugin.yaml`-Keys, `register(ctx)`, `register_skill`, `register_delegation_provider`, Dashboard-Mount, `/api/plugins/...`, Installations-/Trust-Schritt, `delegation.backend`, Manifest-Zeiger/Copy), **erst danach** Spec-Fixierung durch **`concept-specifier`** mit `spec-id: SPEC-hermes-plugin-provider` und W0b-Freigabe. Die Pflicht-ADRs (H1/H2/H4, H7/H8) werden vor/mit der Spec geschrieben. W0b und jede Plugin-Shell-Umsetzung sind ohne O11-Evidenz gesperrt.

Nicht Teil dieses Concepts und der Spec vorbehalten: exakte Feld-/Dateinamen jenseits der O-Punkte, Schema-Fragmente, Fehlercodes, Testliste und die endgültige Wellen-Zerlegung; die Runtime-/Seam-Probe (O11) ist Vorbedingung für die Spec-Festlegung der Hermes-API-Nutzung.

## 13. Änderungslog Rev. 2 (Review-Einarbeitung)

| Finding | Severity | Disposition (übernommen/abgelehnt mit Grund) | wo geändert (Abschnitt/Zeile) |
|---|---|---|---|
| RVW-HPP-1 | blocker | **übernommen** — W0 in W0a (Probe + PAL-Contract-Entscheidung, kein Registry-Eintrag) und W0b (Registry-Eintrag, vier Dateien, Test-Inventar + Pin-Rebaseline als eigener Slice) geschnitten; kein W0-Versprechen mehr, das an den IC-09-/`ALL_PROVIDERS`-Pins scheitert | §1, §2 (Provider-Test-Pins), §3 Ziel 1, §4 A1/H1, §5 Wellen, §6a, §10, §12 |
| RVW-HPP-2 | major | **übernommen** — externe Hermes-Seam-Behauptungen konsequent als „unverifizierte Auftragsangabe; Beleg = Referenz-Plugin `advanced-delegation` (NousResearch/hermes-official-plugins), nicht im Repo belegt, Probe offen (O11)" gekennzeichnet; O11 als explizites Gate in Wellenplan + Handoff + Probe-Umfang benannt | Kopf, §1, §2 (Hermes-Seams), §3 (Nicht-Ziele), §4 B2/Matrix, §5 Wellenplan, §6, §7, §8 O2/O9/O11, §12 |
| RVW-HPP-3 | major | **übernommen** — Hermes-PAL-Profil mit erwarteten Werten/Semantik für `ai-providers.yaml`, `provider-capabilities.yaml` (IC-09, provider-weite Flags, Opt-in-Flags, Mechanics-Flags), `provider-bootstrap.yaml` und `delegation-syntax.yaml` (inkl. `pipeline_notation`, `delegate`, `fanout`, `bootstrap`, Flags) mit vorhandenen Enum-Werten (`UNVERIFIED`, explizit `false`); betroffene Testdateien aufgelistet; W0-Größenschätzung angepasst | §6a, §5 W0b-1, §8 O14, §9 R15, §10, §11 Nr. 4 |
| RVW-HPP-4 | major | **übernommen** — eigene Sektion §6b mit Manifest-Pfadvertrag, Optionen (a) Zeiger auf Projekt-`plugin_dir`, (b) Copy pro Sync, (c) Symlink, Staleness-Erkennung, Fehlerverhalten, Trust-Schritt; neue O13; H8; Datenfluss-Schritte 4–5 und R4/R19 angepasst; Klarstellung „managed reconciliation" betrifft nur Projekt-`plugin_dir` | §4 H6/H8, §5 W0b-2, §6 (Baustein + §6b), §7 Schritte 4/5/7/9, §8 O13, §9 R4/R19, §11 Nr. 5/8 |
| RVW-HPP-5 | major | **übernommen** — Ziel 6 und MVP auf exakte Fähigkeit zurückgeschrieben (Hermes in `fleet-status-v1.providers`/Sync-Status nur bei genutztem, enrolled Projekt-Checkout; kein Profil-/Runtime-Config-Zugriff; `put-config` berührt Hermes/`plugins` nicht, `fleet_client.py:76-82`, `:849-850`, `REMOTE_NEVER_WRITABLE`); neue O15 zu Hermes-only-Instanzen und C2/C3-Zielscope | §1, §3 Ziel 6/Nicht-Ziele, §4 C1/C2/C3/H4, §5 W0b-4/W2, §7 Schritt 8, §8 O7/O8/O15, §9 R17, §11 Nr. 7 |
| RVW-HPP-6 | major | **übernommen** — Option (a) gewählt und dokumentiert: `model_range`-Tier-Klemme (ADR 0010 P1–P5, `model_resolution.py:517-621`, `:761-769`, `tier_mapping.py:89-111`) wird auf die Hermes-Routenableitung angewandt, exportiert werden abstrakte, geklemmte Tiers; Ein-Tier-pro-Rolle-Grenze als R20 + Test + W2-Erweiterung `tiers_by_size` dokumentiert; H7 + Nicht-Ziel-Klarstellung Modell-IDs | §3 Ziel 5, §4 A4 + H7, §5 W0b-2/W2, §6 Delegation-Bridge, §7 Schritt 2, §9 R20, §11 Nr. 10 |
| RVW-HPP-7 | major | **übernommen** — Threat-Model §6c ergänzt (Plugin-Code/Profilprivilegien, Trust-Grenze/Provenienz projektlokaler Plugin-Ordner inkl. `hermes skills trust`-Analogie `hermes_export.py:30-35`, Manifest-Pfadvalidierung/Traversal, Failure-Isolation `register(ctx)`, W1-Handler/Dashboard, Antigravity-Präzedenz `plugin_export.py:14-17`); Risiken R18 (Trust/Code-Execution/Traversal) und R14 (Failure-Isolation) | §6c, §7 Schritte 5/9, §9 R14/R18, §11 Nr. 8, §8 O16 |
| RVW-HPP-8 | minor | **übernommen** — Plugin-Manifest als JSON entschieden (kein YAML-Parser in Hermes-Runtime; Legacy-`manifest.yaml` bleibt YAML), Risiken R13 (Runtime-Manifest-Parsing/Format), R14 (Malformed/Plugin-Exception), R15 (false-verified PAL/IC-09), R16 (Dual-Render-Drift), R17 (Fleet-`providers` String-Liste) ergänzt; Fail-closed-Verhalten in §6/§7/§11 präzisiert; O16 ergänzt | §4 B2/H2, §6 Manifest-Vertrag/§6c, §7 Schritte 5/9, §8 O16, §9 R13–R17, §11 Nr. 8 |
| RVW-HPP-9 | minor | **übernommen** — Feature-Matrix an MVP-Bullets angeglichen (DoD/Status/Projekt-Config von W0 auf W1 verschoben; Provider-Registries/PAL als W0b-Zeile ergänzt); explizite Zeile + Nicht-Ziel für Snippets, External Skills (`sync_pipeline.py:1966-1971`), Runtime-Gate/capability-abgeleitete Render-Features, Auto-Commit, Memory | §3 Ziel 4/Nicht-Ziele, §4 B2-Feature-Matrix, §5 MVP-Bullets |
| RVW-HPP-10 | minor | **übernommen** — O3/O4/O7/O8/O10 als vorbelegt markiert (H5/H3/H4/`REMOTE_NEVER_WRITABLE`/Q29); O9 bedingt auf O11; neue O13 (Manifest-/Install-Pfadvertrag), O14 (PAL/IC-09-Keywerte), O15 (Hermes-only-Fleet-Scope/C2-C3), O16 (Plugin-Trust/Manifest-Format) ergänzt; Nummern O1–O12 stabil | §8 (O3/O4/O7/O8/O9/O10 markiert, O13–O16 neu) |
| RVW-HPP-11 | minor | **übernommen** — Routenzahl korrigiert auf 10 IC-7-Routen + Health-Extension E1 `/healthz` (11 Endpunkte), `/`-Dashboard-Route ergänzt (`fleet-api-reference.md:74-90`); Terminologie durchgängig „drei PAL-Dateien (`provider-capabilities.yaml`, `provider-bootstrap.yaml`, `delegation-syntax.yaml`) + `ai-providers.yaml` = vier Dateien"; Belegstatus-Wording an RVW-HPP-2 angeglichen; ADR nicht mehr „ggf." | §1, §2, §4 A1/H1, §5, §6, §7, §10, §11, §12 |
| RVW-HPP-12 | minor | **übernommen** — neuer Abschnitt „Plan-/Issue-Abgleich" zu Phase-G Task 0b/8, erwartetem Spec-Pfad `docs/specs/2026-11-11-800-hermes-provider-target-spec.md`, #800/#527; ADR als **Pflicht** für H1/H2/H4 (plus H7/H8) formuliert; `docs/INDEX.md`-Review-Eintrag ergänzt | §12, §10 (Doku/Index/ADR), `docs/INDEX.md` |
| RVW-HPP-13 | info | **übernommen / keine inhaltliche Änderung nötig** — Anker im Review bestätigt; bestehende Anker beibehalten | — (keine Textänderung außerhalb der übrigen Findings) |

### Rev. 3 (Re-Review Rev. 2, 2026-12-14)

| Finding | Severity | Disposition (übernommen/abgelehnt mit Grund) | wo geändert (Abschnitt/Zeile) |
|---|---|---|---|
| RVW-HPP-14 | major | **übernommen** — §6a PAL-Profil invariantenkonform korrigiert: `topology_support`/`topology_degrade`/`orchestrator_instances` an `main_agent_selectable`/`subagent_dispatch`/`parallel_execution` gespiegelt (AC-13/15/16), `mcp-remote-transport: "url"`, `artifact-validation: true` + `artifact-validation-reason: null` (AC-15/24), `capabilities: []` in `ai-providers.yaml` widerspruchsfrei zu `skills: false` (AC-25); Test-Inventar um `test_topology_capability_invariant.py` AC-13/15/16 (inkl. AC-16-Rebaseline), `test_topology_probe_evidence.py` und `test_provider_three_file_invariant.py` AC-15/24/25 erweitert | §5 W0b-1, §6a, §10 |
| RVW-HPP-15 | minor | **übernommen** — Commands-Restwiderspruch aufgelöst: Ziel 3, Plugin-Shell-Baustein und `register(ctx)`-Skizze nennen Commands erst W1 hinter eigenem Flag (deckungsgleich mit Matrix, H5 und W0b-3) | §3 Ziel 3, §6 Baustein, §6 Plugin-Skizze |
| RVW-HPP-16 | minor | **übernommen** — W2-Formulierung „`put-config`-Politik" durch „Fleet-Doku/UI-Kennzeichnung der never-writable Hermes-Sektion (O8)" ersetzt; keine Schreibpolitik-Planung | §5 W2 |
| RVW-HPP-17 | minor | **übernommen** — O13 als *vorbelegt durch H8 (bedingt auf O11)* markiert; Test-Inventar `tests/test_provider_agnostic_dispatch.py:570-703` (+ `tests/test_ask_user_capability.py:21-55`) erweitert | §5 W0b-1, §8 O13, §10 |
| RVW-HPP-18 | info | **keine Änderung erforderlich** — bestätigt §13 Rev. 2 vollständig; Rev.-3-Übernahme hier dokumentiert | §13 |
