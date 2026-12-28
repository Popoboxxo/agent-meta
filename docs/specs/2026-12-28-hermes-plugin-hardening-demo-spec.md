# Hermes-Plugin-Härtung & repo-gebundene agent-meta-Abarbeitung — Specification (draft v0.1)

Status: **DRAFT for joint review** (2026-12-28). Noch kein gemergter Code, keine Installation im Produktiv-Profil, kein öffentliches Issue/PR.
Grundlage: Analyse vom 2026-12-28 an Hermes **1.1.1** (`4f198968`) und agent-meta **v2.0.0-beta.20** (main/Tag), O19-Runtime-Evidenz `Status: TEILWEISE` (gemessen auf 1.0.6), ADR 0016–0020, Spec/Plan `hermes-plugin-and-provider` (APPROVED 2026-12-20) und `delegation-first-orchestrator` (APPROVED 2026-12-17).
Zugehöriger Plan: `hermes-plugin-haertung-umsetzungsplan-v0.1-draft.md`.
Öffentlich-tauglich: keine internen Hosts/Domains/IPs/Provider-/Modell-IDs; Platzhalter `<QS-HOST>`, `<SANDBOX-HOST>`, `<TEST-HOME>`.

---

## 1. Summary & Vision

Hermes soll ein Entwicklungsrepo, das agent-meta als **Submodul instanziiert** hat (`.agent-meta/` + `.meta-config/project.yaml` + generierte Provider-Artefakte), sauber und nachweisbar **nach dem agent-meta-Vorgehen** abarbeiten: Orchestrator-first-Delegation, rollen- und tier-gerechte Subagenten, Research-Briefing, Review-/Validator-/DoD-/Traceability-Gates und die repo-spezifischen Config-, Tier-, MCP- und Rollen-Vorgaben — ohne dafür das Hermes-Benutzerprofil global umkrempeln zu müssen.

Dazu wird das agent-meta Hermes-Plugin (Stand W0b/MVP, beta.20) **gehärtet** und die Lücke zwischen dem profil-weiten Delegation-Backend und den repo-lokalen Plugin-/Skill-Ebenen geschlossen. Leitentscheidung E1 (2026-12-28): **gestuft** — erst den belegten Sync/Manifest/Installer-Pfad auf der aktuellen Hermes-Version end-to-end belastbar machen (H1), dann den repo-bewussten Live-Modus als eigene Phase mit eigener ADR/Spec entwerfen (H2).

## 2. Motivation, Ziele, Nicht-Ziele

### Ist-Befund (belegt, Analyse 2026-12-28)

| Thema | Befund | Quelle/Beleg |
|---|---|---|
| Plugin-Reife | W0b (MVP) umgesetzt + Tests + Installer, in beta.20 enthalten; **W1 gesperrt** (Commands 1:1, Dashboard read-only, A2A-/Subagent-Permissions, `isolation: host`, Katalog-/Netzwerk-Install; Blocker: echter Gateway-Load, Dashboard-Port/Cookie-Origin, Host-Isolation) | Plan `hermes-plugin-and-provider` Gate 2; Howto `hermes-plugin.md`; ADR 0017/0020 |
| Runtime-Drift | O19-Messung auf Hermes 1.0.6 (`bfc3c81c`), `Status: TEILWEISE`, W0b-Freigabe `ja`, Korrekturen K1–K10 eingearbeitet; aktuelle Laufzeit **1.1.1** — das echte generierte Plugin (nicht das Fixture) wurde hier noch nie im laufenden Gateway/e2e geladen | O19-Evidence `2026-12-15-hermes-runtime-probe.md`; `hermes --version` |
| Lokales Fixture | `agent-meta-o19-probe` v0.1.0, `not enabled`, Source `user`, reines Test-Fixture ohne Produktrollen; Rohbelege `o19-evidence/` liegen darin; bleibt liegen (Entscheidung 2026-12-28) | `hermes plugins list/show`; Fixture `plugin.yaml`, `SKILL.md` |
| Delegation aktiv | `delegation.backend: model_map` (Plugin `advanced-delegation` v1.3.0, enabled), aber **0 Routen** (`none yet`); `delegation.model/provider` in diesem Modus inaktiv | `hermes delegation config --show`; `hermes config get delegation` |
| Ein Backend-Platz | Genau ein aktiver Delegation-Provider über `delegation.backend`; unbekannter/nicht verfügbarer Backend läuft **fail-closed** (`DelegationRouteError`, „No subagent was started"), keine stille Ersatzroute; `delegation.backends.<name>` sind die eigenen Settings-Blöcke | `agent/delegation_registry.py`, `agent/delegation_provider.py` (ROUTE_KEYS, `settings()`) |
| Repo-Ebene | Projekt-Plugins unter `<cwd>/.hermes/plugins` nur mit `HERMES_ENABLE_PROJECT_PLUGINS=1`, eigener `plugins.enabled`-Eintrag, `source=project`, Präzedenz `project > user > bundled`; Projekt-Dashboard-API wird nie importiert; Projekt-Skills `./.hermes/skills` per `hermes skills trust` | Plugin-Seams-Referenz; O19 K6; `plugins_discovery.py` |
| Kein repo-lokaler Backend-Wechsel | `delegation.*` kommt aus der einen Profil-config (`get_config_path()`/`_load_config()`); `set_global_backend` schreibt genau diese eine Datei. Ein Projekt-Plugin kann einen Provider registrieren — aktiv wird er nur über den **profil-globalen** Wert `delegation.backend`. Kein nativer Config-Merge aus dem Repo, keine cwd-Auto-Umschaltung | `agent/delegation_backends.py` (`set_global_backend`, `get_config_path`); `agent/subagents/config.py::_load_config` |
| Zwei native Ebenen + Profile | Profil/„ganz Hermes" (`$HERMES_HOME`, ein Backend, User-Plugins) vs. Repo (`.hermes/plugins` + `.hermes/skills`, env-gated/trust) vs. stärkste Isolation: Hermes-Profile (`-p`/`HERMES_HOME`, eigenes Modell/Credentials/Skills/SOUL) — aber expliziter Start, keine Repo-Auto-Erkennung | `advanced-delegation` README/model_map/profile_routes; `delegation_provider.py` (`profile`-Route) |
| Projekt-Instanziierung | Viele Repos haben `.agent-meta/`-Submodule, aber alte Stände (beta.1/beta.2); kein einziges generiertes `.hermes/plugins/agent-meta`; Installer-Code nur in QA-Arbeitskopien | lokaler Checkout-/Repo-Scan 2026-12-28 |
| Skill-Alternative | Legacy-Export `scripts/hermes_export.py` läuft auf beta.20: 99 Rollen, keine Platzhalter, abstrakte Tiers, keine Modell-IDs; Offline-Pack für `~/.hermes/skills` | Export-Lauf im Scratch `pack-beta20-*`, Howto `hermes-skill-pack.md` |

### Ziele

- **Z1 — Härtung/e2e:** Der agent-meta Plugin-/Installer-/Routen-Pfad läuft auf Hermes 1.1.1 in einer isolierten Sandbox/QS-Umgebung nachweisbar (Laden, Guard, Manifest/Hashes, Routen, fail-closed, Staleness, Trust).
- **Z2 — Repo-gebundenes Vorgehen:** Ein instanziiertes agent-meta-Repo wird von Hermes erkennbar nach dem agent-meta-Orchestrator-/Rollen-/Gates-/Tier-Modell bearbeitet — mit den projekt-generierten Skills/Routen und dem delegation-first-Verhalten.
- **Z3 — Koexistente Delegation:** globaler Default/model_map-Betrieb und agent-meta-Routing sind klar getrennt, umschaltbar und fail-closed; keine stillen Falschrouten, kein gleichzeitiger Doppel-Backend-Anspruch.
- **Z4 — Sicherheit/Containment:** untrusted-Kopie, opt-in Enable/Trust, keine Secrets/Modell-IDs im Plugin/Manifest, Symlink-/Pfad-Escape-Ablehnung, Marker-/Hash-Staleness, keine autonomen Git-Mutationen/PRs auf Default-Branches.
- **Z5 — Nachweisbare V&V:** jede Anforderung hat einen Test/Demo-/Inspektionsbeleg mit Kommando + beobachteter Ausgabe; Verifikation und Validierung werden getrennt; QS- und Produktiv-Betrieb bleiben getrennt.

### Nicht-Ziele (v1/H1)

- Kein autonomer Rollout auf bestehende Produktiv-/Kunden-Repos, keine Massen-Submodul-Upgrades ohne Batch-Freigabe.
- Kein öffentliches Issue/PR/Upstream-Post ohne ausdrückliche Freigabe; keine direkten Commits auf Default-Branches (Feature-Branch + PR).
- Kein Laufzeit-Lesen von Repo-Secrets, kein MCP-/Credential-Export mit Schlüsseln/Headern/`env`.
- Kein erzwungener Hermes-Core-Umbau in H1; der repo-live Meta-Router (Muster C) ist H2/Entwurf, nicht H1-Implementierung.
- Keine Modell-/Anbieter-IDs oder Schlüssel in Manifest, Skills, Routen, Logs oder dieser Spec.
- Orchestrierungs-/Delegation-first-Treue ist auf Hermes-Ebene **Prompt-/Plugin-Konvention**, keine technische Security-Boundary (anders als die agent-meta-Hooks in Claude/OpenCode) — diese Grenze wird dokumentiert, nicht stillschweigend als erzwungen behauptet.

## 3. Terminologie

- **Profil / `HERMES_HOME`:** eine Hermes-Instanz mit eigener `config.yaml`, Skills, Plugins, Credentials; Standard `~/.hermes`. Profile (`~/.hermes/profiles/<name>`) sind weitere getrennte Instanzen (`hermes -p <name>`).
- **User-Plugin:** unter `$HERMES_HOME/plugins/<name>`, `source=user`, opt-in über `plugins.enabled`.
- **Projekt-/Repo-Plugin:** unter `<repo>/.hermes/plugins/<name>`, `source=project`; Scan nur mit `HERMES_ENABLE_PROJECT_PLUGINS=1`, eigener Enable-Eintrag, Präzedenz `project > user > bundled`; keine Projekt-Dashboard-API.
- **DelegationProvider / Backend:** registrierte Strategie, die pro `delegate_task` beantwortet „welche Route nimmt dieses Kind"; `delegation.backend` wählt genau einen aktiven (`default`, `model_map`, `profile_routes`, zukünftig `agent-meta`). Einstellungen unter `delegation.backends.<name>`.
- **model_map / profile_routes:** die beiden Modi des offiziellen Plugins `advanced-delegation` (benannte Modell-Routen bzw. Subagent als Hermes-Profil).
- **agent-meta-Backend:** der vom generierten Plugin bereitgestellte Provider (Rollen-Enum `agent_role`, abstrakte Tiers `nano…max`, `model_range`-Klemme, `DelegationRouteError` bei unbekannter Rolle/Route).
- **ActiveSet / Manifest:** die im Projekt aktiven Rollen (`compute_active_set`) bzw. die einzige Datenquelle des dünnen Plugins (`hermes-plugin-manifest.json`, `files[]` mit sha256/bytes, `content-hash`, `skills`, `routes`, `flags`).
- **Installer / Marker:** `scripts/hermes_plugin_install.py` kopiert den geprüften Projekt-Stand nach `$HERMES_HOME/plugins/agent-meta`; `.agent-meta-install.json` ist der agent-meta-eigene Provenienz-/Staleness-Marker (Hermes' `.install-metadata.json` ist etwas anderes).
- **Muster A / B / C:** die drei Modi der repo-/profil-gebundenen Delegation (siehe §5).
- **Sandbox / QS / PROD:** wegwerfbare Testumgebung (Scratch-Repo + Test-`HERMES_HOME`) / Qualitäts-Sicherung auf `<QS-HOST>` oder isoliertem Test-Profil / produktives Benutzerprofil und echte Repos — streng getrennt.

## 4. Zielarchitektur & Modi-Modell

### 4.1 Drei Schichten, die zusammenwirken müssen

1. **Methodik/Personas (L1):** agent-meta-Rollen + Orchestrator-/Delegation-first-/Review-/DoD-/Traceability-Regeln. Lieferung über Skill-Pack (`hermes_export.py`) und/oder projekt-generierte Plugin-Skills (`roles/agent-meta-<rolle>/SKILL.md` + `references/persona.md`) sowie die delegation-first-Orchestrierungsvorgaben (Research-Briefing, `explorer-output-v1`, Reviewer/Validator-Gates).
2. **Laufzeit/Routing (L2):** Hermes-DelegationProvider, `ROUTE_KEYS`, `task_parameters` (`agent_role`), `delegation.backend`/`backends`, `model_range`-geklemmte abstrakte Tiers; Abbildung Tier→konkretes Modell/Profil bleibt Hermes-/Profil-Konfiguration (keine IDs im Framework).
3. **Projekt-Instanzierung (L3):** `.agent-meta/`-Submodul (gepinnt), `.meta-config/project.yaml` (inkl. Opt-in `provider-options.Hermes.capabilities` und aktivem `Hermes`-Provider), `sync.py` erzeugt `.hermes/plugins/agent-meta/` + Skills + Manifest; separater Installer in die Profil-Kopie; Trust/Enable/Staleness/Containment.

### 4.2 Die zwei nativen Ebenen und die eine Lücke

- **Profil-Ebene („ganz Hermes"):** ein `delegation.backend` + `delegation.backends.*`, User-Plugins und Routen gelten für alle Repos/cwds dieses Profils.
- **Repo-Ebene („einzelnes Repo"):** `.hermes/plugins` + `.hermes/skills` (env-gated, trust, `source=project`, Präzedenz project>user) liefern repo-lokalen Code, Skills und Routen-Lieferanten — aber **keine eigene Backend-Auswahl und keinen Config-Merge**. Die Backend-Wahl bleibt profil-global; ein `/delegation agent-meta` im Repo schreibt den globalen Profil-Wert für künftige Sessions (Wirkung ab `/new`, `--now` baut die laufende Session einmalig neu).
- **Stärkste native Trennung:** ein eigenes Hermes-Profil pro agent-meta-Kontext (`hermes -p <profil>` / eigenes `HERMES_HOME`) mit eigenem Backend, Plugin, Tier-Mapping und Credentials; `profile_routes` kann Kinder in solche Profile schicken. Keine automatische cwd-Erkennung.

### 4.3 Drei Modi-Muster

- **Muster A — Projekt-Plugin + expliziter Wechsel (heute nativ, kein Core-Umbau):** globaler Default-/`model_map`-Betrieb; ein agent-meta-Repo bringt `.hermes/plugins/agent-meta` (Skills, Manifest, `agent-meta`-Provider, Routen mit `instructions`/`toolsets`); Umschalten im Repo per `/delegation agent-meta` (neue Session) oder Profil-Config. Kein Automatismus, aber H1-härtbar.
- **Muster B — Eigenes Hermes-Profil pro agent-meta-Repo (heute nativ, stärkste Isolation):** Start mit `-p agent-meta` (oder `HERMES_HOME=<TEST-HOME>`/Profil), dort `delegation.backend: agent-meta`, Plugin, Tier→Modell-/Profil-Mapping; andere Repos bleiben im Default-/model_map-Profil; optional `profile_routes` für spezialisierte Kinder. „Zwei Modi" über Profil-Start, ohne Core-Umbau.
- **Muster C — Repo-bewusster Meta-Router (echter Automatismus, H2/upstream):** ein global aktiver Router-Backend, der pro cwd/Aufgabe erkennt, ob ein agent-meta-Repo vorliegt (`.agent-meta/` + `.meta-config/project.yaml` + gültiges Manifest) und dann repo-Routen/Tiers/Personas auflöst — lesend, Manifest/Allowlist zuerst, mit Untrusted-/Containment-/Hash-/Secrets-Gate; außerhalb auf den globalen Default/`model_map` delegiert. Das löst „ein globaler Modus + ein Repo-Modus" als **einen Router mit repo-bewusster Auflösung**, braucht aber Neuentwicklung + eigene ADR und berührt die Thin-Plugin-Entscheidung (ADR 0017: Manifest als einzige Datenquelle, kein Laufzeit-Lesen der Repo-Config).

**Leitentscheidung E1 (2026-12-28):** gestuft — **H1 härtet A und B** (belegter Sync/Manifest/Installer + native Profil-/Projekt-/Profil-Routen), **C wird als H2 entworfen** (eigene Spec/ADR, optionaler Prototyp, separate Freigabe).
**Offen OQ-3:** endgültige Ziel-Modus-Wahl / ob C überhaupt gebaut wird; Empfehlung ist die gestufte A/B→C-Linie. Bis zu deren Bestätigung bleibt C reiner Entwurf.

## 5. End-to-End ConOps (Sandbox-Pilot, Entscheidung E2)

Pilot ist ein **wegwerfbares Sandbox-/QS-Repo** mit agent-meta **beta.20**-Submodul plus isoliertem Test-`HERMES_HOME` (`<TEST-HOME>`), ohne Änderung am echten `~/.hermes` und ohne Produktiv-/Kunden-Repos. Referenzablauf (Soll-Verhalten, nicht bereits ausgeführt):

1. Sandbox-Repo anlegen, minimales Testprojekt, `.agent-meta/` auf `v2.0.0-beta.20` pinnen; `.meta-config/project.yaml` (Vorlage: agent-meta-Eigenconfig) mit `Hermes` unter `ai-providers` und Opt-in `provider-options.Hermes.capabilities.hermes-plugin-export/-skills/-routes: true`.
2. `sync.py --config .meta-config/project.yaml --dry-run`, dann `--init`; Nachweis: `.hermes/plugins/agent-meta/` (`plugin.yaml`, `__init__.py`, `hermes-plugin-manifest.json`, `.agent-meta-managed`, `roles/agent-meta-*/…`), `files[]`/`content-hash`, keine unaufgelösten Platzhalter.
3. Installer `scripts/hermes_plugin_install.py --config … --hermes-home <TEST-HOME> --dry-run`, dann echter Lauf **nur** gegen `<TEST-HOME>`; sha256-/Marker-Prüfung, `installed`/`unchanged`/`updated`, Fremdordner-/Symlink-Fehlerpfade rc 1; kein Schreibzugriff auf das echte Profil.
4. Test-HOME: `plugins.enabled: [agent-meta]`, für den Projekt-Pfad zusätzlich `HERMES_ENABLE_PROJECT_PLUGINS=1`; Loader-Probe in frischem Subprozess; `hermes plugins validate agent-meta` / `doctor` / `list`; Guard-, Failure-Isolations- und Staleness-Proben.
5. Delegation/Routen: `agent-meta`-Provider registriert; `task_parameters` deklariert `agent_role` (Enum der aktiven Rollen); `route_task` liefert nur `ROUTE_KEYS`-Teilmengen (`label`, `instructions`, `toolsets`, Tier-/Modell-/Profil-Auflösung über Test-Profil-Config); unbekannte Rolle/Backend → `DelegationRouteError`, kein Kind gestartet; Leak-Test: keine Modell-IDs/Keys/URLs in Manifest/Skills/Routen.
6. Methodik e2e: eine kleine Entwicklungsaufgabe im Sandbox-Repo nach agent-meta — Orchestrator-first, Recherche an `explorer` (Research Briefing), Implementierung an Entwickler-Rolle, Gate über `code-reviewer`/`validator`/`test-executor`; strukturierte Berichte `STATUS/RESULT/ARTIFACTS/TESTS/DEVIATIONS`; Nachweis, dass der Main-Chat nicht selbst recherchiert/editiert, soweit die agent-meta-Vorgaben es vorsehen.
7. Evidence + V&V-Matrix: alle Kommandos mit beobachteter Ausgabe unter einem Sandbox-Evidence-Ordner (O19-Muster), REQ↔Test↔Evidence, Abweichungen und K1–K10-Nachlauf gegen Hermes 1.1.1.

## 6. Anforderungen (atomar, testbar)

> Schreibweise „Das System muss …", jede mit Abnahmekriterium (AC) und Verifikationsart. IDs sind stabil für die Traceability REQ→Test→Evidence.

### INST — Installation, Trust, Containment

- **REQ-INST-01 (Installer-Ziel & Hashes):** Der Installer muss ausschließlich nach `<HERMES_HOME>/plugins/agent-meta` schreiben, jede Zieldatei gegen den Manifest-sha256 prüfen und `.agent-meta-install.json` (`plugin`, `format-version`, `version`, `content-hash`, ohne Zeitstempel) schreiben. AC: `--dry-run` schreibt nichts; echter Lauf meldet `installed`/`unchanged`/`updated`; zweiter Lauf ist `unchanged`; Hash-Mismatch bricht unverändert ab (nur `--force` repariert). Verifikation: isolierter Test-HOME-Lauf + Ausgabe/Datei-Hashes.
- **REQ-INST-02 (Fremdschutz & Symlink-Ablehnung):** Ein fremder Zielordner ohne gültigen Marker muss rc 1 liefern (nur `--force` übernimmt mit Warnung); ein Symlink im Zielpfad oder eine Symlink-Komponente (inkl. `$HERMES_HOME`-Eltern) muss **immer** rc 1 liefern, auch mit `--force`; Quell-Symlinks werden nicht gefolgt/kopiert. AC: alle Fehlerpfade lassen das Ziel unverändert. Verifikation: Installer-Fehlerpfad-Tests + realpath-Containment-Probe.
- **REQ-INST-03 (Trust/Enable bleibt Nutzer-Schritt):** Der Installer muss die Kopie als untrusted ausweisen (stderr-Hinweis), keine Hermes-Config schreiben und nicht automatisch enablen. AC: nach Lauf ist das Plugin `not enabled`; erst `hermes plugins enable agent-meta` (+ Projekt-Env/Trust) lädt es. Verifikation: `plugins list/show`, Config-Diff leer.

### LOAD — Laden, Guard, Staleness

- **REQ-LOAD-01 (Fail-loud-Guard):** `register(ctx)` muss vor jeder Registrierung Hermes-Version (`>=0.23.6`; `unknown`/unparsebar/zu alt → `HermesPluginGuardError` über `plugins_manifest.running_hermes_version()` mit Fallback), benötigte `ctx`-Seams (callable) und Manifest (Format, Major-Version, Name, Pflichtfelder, `files[]`-Hashes, `content-hash`, Pfad-Containment) prüfen. AC: zu alte/unknown Version, fehlender Seam und korruptes Manifest registrieren null Skills/Routen und melden sichtbar. Verifikation: Fake-ctx-/Fixture-Proben im Test-HOME (O19 P3/P4-Muster).
- **REQ-LOAD-02 (Failure-Isolation & Deadline):** Eine Exception oder Timeout (Default 10 s) in `register()` darf keine Teilregistrierung hinterlassen und den Hermes-Prozess nicht abbrechen; der Hermes-Start läuft weiter, der Plugin-Fehler wird geloggt. AC: `register_then_raise`/`hang`-Fixture → `load_failed`, keine registrierten Commands/Skills/Provider. Verifikation: Loader-Subprozess-Proben.
- **REQ-LOAD-03 (Staleness-Eigenverantwortung):** Da Hermes Projekt- und Profil-Kopie nicht vergleicht, muss die Profil-Kopie beim Laden den Marker-/`content-hash`-Abgleich gegen das Manifest führen und bei Drift warnen/den Laden verweigern; ein Projekt-Plugin ohne Marker prüft `content-hash` + `files[]`-Hashes. AC: veraltete Kopie (Quelle neuer als installiert) wird erkannt, nicht still geladen. Verifikation: Staleness-Vorher/Nachher-Probe (O19 K5).

### ROUTE — Delegation, Tiers, Fail-closed

- **REQ-ROUTE-01 (Rollen-Enum & Fail-closed):** Der Provider muss den nicht-reservierten Parameter `agent_role` (Enum der aktiven Rollen) deklarieren; unbekannte/fehlende explizite Rolle oder unbekannter Backend/Route-Key muss `DelegationRouteError` werfen („No subagent was started"), ohne still auf eine andere Rolle/Route zu fallen. Fehlt `agent_role` ganz, ist die Default-Route (`dict(config)` auf `ROUTE_KEYS` gefiltert) zulässig. AC: `unknown-role`/fehlender Backend → Tool-Fehler, kein Kind. Verifikation: Delegation-Provider-Probe im Test-HOME (O19 P6).
- **REQ-ROUTE-02 (Nur abstrakte Tiers, keine IDs):** Manifest, Skills und Routen dürfen nur Rollenname, abstrakten Tier (`nano|fast|balanced|powerful|max`), Beschreibung und `instructions`/`toolsets` tragen — keine Modell-IDs, Provider-Modellnamen, URLs, Keys. AC: Leak-Musterprüfung über alle exportierten/generierten Dateien leer. Verifikation: Regex-/Leak-Test (AC-8).
- **REQ-ROUTE-03 (model_range-Klemme & Overrides):** Die Tier-Auflösung muss die bestehende `model_range`-Klemme (ADR 0010) sowie `tier-overrides`/`model-overrides`/`ignore-tiers` nutzen; eine XL-Aufgabe landet nicht auf einem durch die Projekt-Policy untersagten Tier. Die Tier→Modell-/Profil-Abbildung bleibt Hermes-Profil-Config (`delegation.backends.agent-meta.tiers.*`, Modell- oder Profil-Routen) bzw. Muster B. AC: geklemmte/overridete Tiers in der Route nachvollziehbar. Verifikation: Route-Unit-/Contract-Test mit Test-Config.
- **REQ-ROUTE-04 (ROUTE_KEYS-Teilmenge & Spezialisierung):** `route_task` darf nur Hermes-belegte Schlüssel zurückgeben (`label`, `instructions`, `toolsets`, Modell-/Profil-Felder); `toolsets` darf nur Werkzeuge wegnehmen, nie hinzufügen; eine leere Werkzeugmenge lehnt die Aufgabe ab. AC: Vertragstest gegen `ROUTE_KEYS`/`RESERVED_TASK_PARAMETERS`. Verifikation: Provider-Contract-Test.

### REPO — Projekt-Bezug, Containment, Secrets

- **REQ-REPO-01 (Projekt-Plugin-Gate):** `.hermes/plugins/agent-meta` lädt nur mit `HERMES_ENABLE_PROJECT_PLUGINS=1` **und** eigenem `plugins.enabled`-Eintrag, getrennt als `source=project` neben einer User-Kopie; die Projekt-Dashboard-API wird nicht importiert. AC: ohne Env/Enable kein Scan/keine Route; mit beiden geladen, getrennte Keys. Verifikation: Projekt-On/Off-Loader-Probe (O19 P5/K6).
- **REQ-REPO-02 (Manifest-only in H1, kein Laufzeit-Config-Lesen):** In H1 liest das Plugin ausschließlich das geprüfte `hermes-plugin-manifest.json` innerhalb des Plugin-Roots — keine `project.yaml`/Templates, kein `sync.py`-Aufruf, kein Netzwerk, keine Schreibzugriffe, kein Cross-Root-Lesen. AC: Code-/Import-Grenze + Sentinel-Test (kein Schreibzugriff außerhalb Plugin-/Test-HOME). Verifikation: Writer-Isolation-/Sentinel-Tests (vgl. `test_hermes_w0b_writer_isolation.py`, AC-13).
- **REQ-REPO-03 (Keine Secrets im Export):** MCP-/Config-/Referenz-Exporte dürfen keine Tokens, Header, `env`-Werte oder Zugangsdaten enthalten; das MCP-`references/mcp.json` ist bereinigt, Projekt-Config nur Allowlist-Subset. AC: Secret-/Leak-Scan über Referenzen und Manifest leer. Verifikation: Export-Feature-Tests + Scan.
- **REQ-REPO-04 (H2-Live-Lesen nur mit eigener Freigabe/ADR):** Ein zukünftiger repo-bewusster Router (Muster C) darf zur Laufzeit repo-fremde Pfade nur lesend, innerhalb von Containment-/realpath-Grenzen, gegen ein Untrusted-Checkout-Gate und eine Manifest-/Allowlist-Auflösung prüfen; ein Laufzeit-Lesen von `.meta-config/project.yaml` (statt Manifest) bricht die Thin-Plugin-Entscheidung ADR 0017 und braucht eine eigene ADR + Sicherheitsfreigabe. AC (H2-Entwurf): Bedrohungsmodell, Cross-Root-/Untrusted-/Secret-Gates, keine Schreib-/Netzwerkausweitung. Verifikation: H2-Spec/ADR + optionaler Prototyp-Test, nicht Teil H1.

### METHOD — agent-meta-Vorgehen & Grenzen

- **REQ-METHOD-01 (Orchestrator-first & Briefing):** Im Pilot-Ablauf muss die Recherche/das Fan-out nach den agent-meta-Regeln an `explorer`/Arbeiter-Rollen delegiert werden (Research Briefing: TASK/CONTEXT/SCOPE/QUESTIONS/EXPECTED_OUTPUT/STOP_CONDITIONS/FOLLOW_UP), mit strukturierten Berichten (`STATUS/RESULT/ARTIFACTS/TESTS/DEVIATIONS`) und den Review-/Validator-Gates vor Abschluss. AC: e2e-Transkript/Ablauf zeigt Delegation statt Direkt-Recherche im Main-Chat und die Gate-Kette. Verifikation: validierter Sandbox-Durchlauf (Validierung, nicht nur Unit).
- **REQ-METHOD-02 (Keine erzwungene Hermes-Security-Boundary):** Soweit agent-meta-Hooks/Guards in Hermes nicht technisch durchgesetzt sind, muss das als Konventions-/Prompt-Ebene dokumentiert sein; die Spec/Howto darf keine erzwungene Branch-/Containment-/Secret-Wache behaupten, die Hermes nicht lädt. AC: Doku-Grenze explizit; keine falsche „erzwungen"-Aussage. Verifikation: Doku-Review + Abgleich mit geladenen Hermes-Seams.

### OBS — Beobachtbarkeit & Evidence

- **REQ-OBS-01 (Logs/Marker/Evidence):** Lade-, Guard-, Routen- und Installationsereignisse müssen über Hermes-Logging (`hermes_cli.plugins`) bzw. CLI-Ausgabe/Marker nachvollziehbar sein; Evidence wird mit Kommando + beobachteter Ausgabe in einem Sandbox-Ordner gesammelt (O19-Muster), keine Secrets im Log. AC: Evidence-Index mit loader/install/validate/doctor/delegation/e2e-Belegen. Verifikation: Evidence-Review + REQ↔Test-Matrix.

## 7. Verifikation & Validierung (V&V)

**Verifikation („richtig gebaut?") — isoliert, kein Produktiv-Eingriff:**

- Test-`HERMES_HOME` innerhalb des Sandbox-/Fixture-Pfads (eigene `plugins.enabled`, Fake-Home für die Parent-Discovery unsichtbar); alle Schreibzugriffe unter `<SANDBOX>`/`<TEST-HOME>`.
- Loader-Proben in frischen Subprozessen (`discover_plugins(force=True)`, `get_plugin_manager()`, Delegation-Registry), `hermes plugins validate/doctor/list`, Installer `--dry-run`/Test-HOME-Lauf, Manifest-/Hash-/Staleness-/Symlink-/Guard-/Fail-closed-Proben.
- Bestehende beta.20-Suiten als Referenz/Ausführung nur im Sandbox-Klon: `test_hermes_plugin_export/install/features/shell/determinism/fleet_and_legacy`, `test_hermes_w0b_writer_isolation`, `test_local_model_routing_delegation_*`, `test_orchestrator_delegation_first`, Szenarien 116–120. „Grün" ist nur ein Beleg, wenn Kommando + Summary-Zeile wirklich ausgeführt wurden.

**Validierung („das richtige Produkt?") — End-to-End im Wegwerf-Sandbox-Repo auf Hermes 1.1.1:**

- Echte Mini-Entwicklungsaufgabe nach agent-meta: Projekt-Instanzierung → Sync → Plugin/Install → Routen → Orchestrator-first-Delegation → Review/Validator-Gates → strukturierter Abschluss.
- Off-Nominal: zu altes/`unknown` Hermes, fehlender Seam, unbekannte Rolle/Backend, deaktiviertes Plugin, veraltete Profil-Kopie, Projekt-Plugin ohne Env/Enable, Fremdordner/Symlink im Installer, fehlende Route/Default.
- Getrennt halten: **H1-Abnahme** = Sandbox/QS e2e grün + keine offenen P0/P1 + Evidence vollständig. **Nicht Teil von H1** (eigene Freigabe): Restpunkte aus O19 „Nicht geprüft" — Laden im echten laufenden Gateway/Hauptprofil, echter Dashboard-HTTP-/Cookie-/OAuth-Pfad, `plugins.isolation: host`, Katalog-/Netzwerk-Install; sowie jede produktive Backend-Umschaltung (`model_map` → `agent-meta` oder Profil `-p`) mit Config-Backup und `/delegation`-/`--now`-Hinweis.

**Traceability:** jede REQ (INST/LOAD/ROUTE/REPO/METHOD/OBS) ↔ Test/Probe ↔ Evidence-Datei; offene Punkte als OQ, nicht als stillschweigend erfüllt.

## 8. Sicherheit, Trust, Containment

- Plugin-/Projekt-Kopien sind **untrusted**; Enable + `hermes skills trust`/Projekt-Env bleiben ausdrückliche Nutzer-/Betreiber-Schritte; der Installer schreibt keine Hermes-Config und vertraut nichts automatisch an.
- Keine Tokens/Keys/Header/`env`/Modell-IDs/URLs in Manifest, Skills, Routen, Logs, Evidence oder dieser Spec; Credentials bleiben in Hermes `.env`/Auth-/Provider-Store.
- Strikte Pfad-Containment: Symlink-/realpath-Prüfung auf unaufgelöstem Pfad, keine Pfad-Escape in `files[]`, keine Cross-Root-Schreibzugriffe; Projekt-Plugins env- und enable-gated.
- Keine autonomen Git-Mutationen (add/commit/push) auf Default-Branches durch Plugin/Installer/QS; Framework-Änderungen nur Feature-Branch + PR nach Freigabe; QS/PROD- und Repo-/Profil-Trennung.
- H2-Router (Muster C) erbt zusätzlich: Untrusted-Checkout-Behandlung, lesende Cross-Root-Grenzen, Secret-/Allowlist-Auflösung, keine Schreib-/Netzwerkausweitung, eigene ADR.

## 9. Offene Details / Entscheidungen (OQ)

- **OQ-3 — Delegation/Modus (offen, Empfehlung gestuft):** Bestätigung der Linie **A/B in H1 härten, Router C als H2-Entwurf**; Alternative „sofort C (Repo-Auto-Erkennung)" oder „nur A/B (kein Router)". Die clarify-Auswahl war am 2026-12-28 abgelaufen; bis zur Freitext-/Review-Bestätigung bleibt C Entwurf und `delegation.backend` unverändert `model_map` (leere Routen).
- **OQ-1 — Sandbox-Ort/Name & Test-HOME:** Wegwerf-Repo + `<TEST-HOME>` unter dem Scratch-/QS-Bereich (Empfehlung: wie O19 in einem Fixture-/Sandbox-Ordner mit eigenem Fake-HOME, unsichtbar für das echte `$HERMES_HOME`).
- **OQ-2 — Tier→Modell-/Profil-Mapping im Test-Profil:** welche Routen für H1 genutzt werden (agent-meta-`tiers.*`-Modellrouten, `model_map`-Leiter oder `profile_routes`); nur Test-/QS-Credentials, keine Produktiv-Schlüssel im Draft/Evidence.
- **OQ-4 — H2-Live-Lesen:** darf der Router zur Laufzeit `.meta-config/project.yaml` lesen (Abweichung ADR 0017) oder bleibt es bei Manifest/Allowlist? Eigene ADR + Sicherheitsfreigabe nötig.
- **OQ-5 — W1-Features & Katalog:** Commands/Dashboard/A2A/Subagent-Permissions, `isolation: host`, Katalog-/Netzwerk-Install erst nach H1-Abnahme und expliziter Freigabe.
- **OQ-6 — Rollout bestehender Repos:** Submodul-Upgrade beta.1/beta.2 → beta.20, Opt-in-Flags, Sync, Installer, Enable pro Repo — eigenes Batch-Freigabe-Gate, QS vor PROD, keine autonome Massen-Operation.

## 10. Referenzen (öffentlich)

- agent-meta ADR 0016 (Provider-Target), 0017 (Thin Plugin/JSON-Manifest/Fail-loud), 0018 (Fleet-Speaker-Grenze), 0019 (model-range-Routing/abstrakte Tiers/`agent-meta`-Backend), 0020 (Plugin-Install-Contract/`$HERMES_HOME/plugins/agent-meta`).
- `docs/howto/hermes-plugin.md`, `docs/howto/hermes-skill-pack.md`; Spec/Plan `2026-12-15-hermes-plugin-and-provider-*`; `2026-12-16-delegation-first-orchestrator-*`.
- Evidence `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` (O19, `TEILWEISE`, K1–K10); Runbook `docs/analysis/runbooks/hermes-o19-runtime-probe.md`.
- Hermes Core: `agent/delegation_registry.py`, `agent/delegation_provider.py`, `agent/delegation_backends.py`; Plugin `advanced-delegation` (`model_map.py`, `profile_routes.py`, README); Hermes-Plugin-Seams-Referenz (`plugin-seams-runtime.md`).

---

## Anhang A: Hermes-Integrations-Funktionsmatrix (Follow-up Härtung/QS/Demo)

Stand: agent-meta v2.0.0-beta.20 / `main` @ 2026-12-28; Hermes 1.1.1. Die Matrix bündelt den in `docs/howto/hermes-plugin.md`, `docs/howto/hermes-skill-pack.md`, ADR 0016–0020 sowie der Spec/Plan `2026-12-15-hermes-plugin-and-provider` belegten Stand und ordnet ihn den H1-Demo-/QS-Prüfungen dieses Follow-up zu. Sie ersetzt nicht die dortigen Verträge; maßgeblich sind Spec, Plan, ADR und Code. „Vorhanden" bedeutet: im Framework-Stand beta.20 als Code/Testdateien belegt — **nicht**, dass jeder Pfad auf Hermes 1.1.1 bereits end-to-end verifiziert ist; genau das ist Zweck des H1-/Demo-Blocks und wird im Plan nicht vorweggenommen.

| Fähigkeit | Stand beta.20 (Framework) | H1-Demo-/QS-Bezug (isoliert, Wegwerf-Repo + Test-`HERMES_HOME`) |
|---|---|---|
| Opt-in Provider `Hermes`; Capabilities alle Default `false`: Master `hermes-plugin-export`, `hermes-plugin-skills`, `-routes`, `-rules`, `-hooks`, `-mcp`, `-project-config`; Projekt-Overlay `provider-options.Hermes.capabilities`, Allowlist, unbekannte Keys Warnung | W0b vorhanden | Sandbox-`project.yaml`: Flags an/aus; ohne Master/Export-Flag kein Plugin-Baum (Byte-Invarianz, AC-1) |
| Projekt-Plugin-Generator `.hermes/plugins/agent-meta/`: `plugin.yaml`, `__init__.py` (dünne `register(ctx)`-Shell), `hermes-plugin-manifest.json` (Datenvertrag, `files[]` path/sha256/bytes, `content-hash`, skills/routes/flags), `.agent-meta-managed`, `roles/agent-meta-<rolle>/SKILL.md` + `references/persona.md` | W0b vorhanden | Sync `--dry-run`/`--init`; Layout, Hashes, Manifest-Felder, keine unaufgelösten Platzhalter |
| Rollen-Skills aus dem aktiven `ActiveSet`; Persona byte-gleich zur Standalone-Renderung (`render_standalone_agent`) | W0b vorhanden | Rollenzahl/ActiveSet-Auswahl, Platzhalter-Check, Dual-Render-/Golden-Gleichheit |
| Delegation-Provider `agent-meta`: `task_parameters` `agent_role` (Enum aktiver Rollen), Rolle→abstrakter Tier (`nano/fast/balanced/powerful/max`), `model_range`-Klemme + `tier-overrides`/`ignore-tiers`, Antwort nur in `ROUTE_KEYS` (`label`/`instructions`/`toolsets`/Modell-/Profil-Felder), Default-Route ohne Rolle, `DelegationRouteError` fail-closed bei unbekannter Rolle/Backend | W0b Vertrag vorhanden; e2e auf Hermes 1.1.1 offen (O19 `TEILWEISE`, P6/K9) | Loader- + `route_task`-Proben im Test-HOME: bekannte/unbekannte Rolle, fehlender Backend, Default-Fall, Leak-Test (keine Modell-IDs/Keys/URLs), Tier→Modell-/Profil-Abbildung über Test-Profil-Config oder Profil-Muster B |
| Fail-loud-Guard in `register(ctx)`: Hermes-Version (`>=0.23.6`, `unknown`/unparsebar/zu alt), benötigte `ctx`-Seams, Manifest-Format/Major/Name/Pflichtfelder/Hashes/`content-hash`/Pfad-Containment; Failure-Isolation (keine Teilregistrierung), Lade-Deadline 10 s | W0b vorhanden; O19 K1/K3/K5/K8 | Fake-ctx-/Fixture-Proben: alt/`unknown`/unparsebar, fehlender Seam, korruptes Manifest, `register_then_raise`, `hang`, Staleness Vorher/Nachher |
| Installer `scripts/hermes_plugin_install.py` → `$HERMES_HOME/plugins/agent-meta`; sha256-Verifikation, `.agent-meta-install.json` (agent-meta-eigener Marker, ohne Zeitstempel), Fremdordner-Schutz, Symlink-/Pfad-Escape immer rc 1 (auch `--force`), `--dry-run`/`--force`/`--json`; Trust/Enable bleibt Hermes-/Nutzer-Schritt; Sync schreibt nie ins Profil (O2-Grenze) | W0b vorhanden | Lauf gegen `<TEST-HOME>` (nie Produktiv-`HERMES_HOME`): `would-install/installed/unchanged/updated`, Hash-/Fremd-/Symlink-Fehlerpfade, kein Schreibzugriff auf das echte Profil |
| Projekt-Plugin `.hermes/plugins`: Scan nur mit `HERMES_ENABLE_PROJECT_PLUGINS=1`, eigener `plugins.enabled`-Eintrag, `source=project`, Präzedenz `project > user > bundled`, getrennter Enable-Eintrag; Projekt-Dashboard-API wird nie importiert | Hermes-Seite belegt (1.0.6/1.1.1, O19 P5/K6) | Projekt-On/Off-Loader-Probe, getrennte User-/Projekt-Keys, Env + Enable + `hermes skills trust` |
| Datenexporte W0b: Rules/Hooks als Referenzdaten (keine Hook-Registrierung im Plugin), `references/mcp.json` ohne Secrets/Header/`env`, Projekt-Config als Allowlist-Subset | W0b vorhanden | Export-Feature-Tests + Secret-/Leak-Scan über Referenzen/Manifest |
| Commands/CLI (`register_command`/`register_cli_command`), Dashboard read-only `/api/plugins/agent-meta/` (GET-only, Auth 401, unbekanntes Profil 404, Origin nur Cookie/OAuth-Pfad), A2A-/Subagent-Permissions, Manifest-Minor `1.1.0` | **W1 gesperrt** (O19-Restpunkte: Laden im echten Gateway-Prozess, echter Dashboard-Port/Cookie-Origin, `plugins.isolation: host`, Katalog-/Netzwerk-Install) | nicht Teil H1; eigene Freigabe nach H1-Abnahme und Nachzug der Runtime-Restpunkte |
| Fleet-Grenze: Hermes erscheint als `providers`-String im Heartbeat; kein Plugin-Netzwerk-Client; `put-config` berührt `plugins`/`hermes`/`hermes-plugin` nie; Admin-Server-Client einziger Fleet-Sprecher (ADR 0018) | W0b-Grenze vorhanden | keine Fleet-/Netzwerk-/Config-Schreibausweitung im Demo-Container |
| Delegation-first-Orchestrierung `orchestrator.delegation-first` (Default `true`, `false` = Legacy); Research Briefing (TASK/CONTEXT/SCOPE/QUESTIONS/EXPECTED_OUTPUT/STOP_CONDITIONS/FOLLOW_UP), `explorer` + `explorer-output-v1`, Direct-Read-Policy | Spec/Plan APPROVED 2026-12-17; Template-/Config-/Szenario-Umsetzung im Framework | e2e-ConOps im Sandbox-Repo (Orchestrator→explorer/Arbeiter→Reviewer/Validator); Hinweis: in Hermes Prompt-/Plugin-Konvention, keine erzwungene Security-Boundary (REQ-METHOD-02) |
| Legacy Skill-Pack `scripts/hermes_export.py` (`manifest.yaml` `hermes-skillpack` `0.1.0`, `roles/agent-meta-*/SKILL.md` + Persona, optionale `--config` ActiveSet-Auswahl, abstrakte Tiers ohne Modell-IDs); Installation über `~/.hermes/skills/agent-meta` oder `skills.external_dirs`, `hermes skills trust` | vorhanden, additiv unverändert | alternativer Offline-Weg; Export beta.20 liefert 99 Rollen, Platzhalter-frei belegt |
| Staleness Projekt↔Profil | Hermes vergleicht nicht und lädt veraltete Kopie still; agent-meta Marker-/`content-hash`-Guard ist Pflicht (O19 K5) | Vorher/Nachher-Hash-/Versionsprobe; Installer-Idempotenz `unchanged` |
