# Umsetzungsplan — Hermes-Plugin-Härtung & repo-gebundene agent-meta-Abarbeitung (v0.1 draft)

Datum: 2026-12-28 · Status: Arbeits-/Umsetzungsplan zur gemeinsamen Review; noch kein gemergter Code, **keine Installation im Produktiv-Profil**, keine Config-/Backend-Änderung, kein öffentliches Issue/PR.
Zugehörige Spec: `hermes-plugin-haertung-spec-v0.1-draft.md`.
Öffentlich-tauglich: keine internen Hosts/Domains/IPs/Modell-IDs; Platzhalter `<QS-HOST>`, `<SANDBOX-HOST>`, `<TEST-HOME>`.
Format-Vorbild: die fleet-host-connector-Drafts (`fleet-host-connector-umsetzungsplan-v1.0.md`) und der Hermes-`plan`-Skill (Ziel, Bausteine, überprüfbare Arbeitspakete, V&V, Risiken).

---

## 0. Ziel & Definition of Done

**Ziel:** Hermes arbeitet ein wegwerfbares QS-/Sandbox-Repo mit agent-meta-Submodul (beta.20) **sauber nach agent-meta-Vorgabe** ab — projekt-generierte Skills/Routen/Manifest, isolierte Installation in ein Test-`HERMES_HOME`, gehärteter Loader/Guard/Installer, rollen-/tier-gerechte Delegation mit fail-closed und ein nachgewiesener Orchestrator-first-Ablauf — ohne das echte Benutzerprofil oder Produktiv-Repos anzufassen.

**DoD H1 (Mindestumfang Sandbox/QS):**

1. Sandbox-Repo mit gepinntem agent-meta `v2.0.0-beta.20`-Submodul und `.meta-config/project.yaml` (Hermes-Provider + Opt-in-Capabilities); `sync.py` erzeugt `.hermes/plugins/agent-meta/` + Rollen-Skills + `hermes-plugin-manifest.json` ohne Platzhalterlücken.
2. Installer läuft gegen ein isoliertes `<TEST-HOME>` (nicht `$HERMES_HOME` produktiv): `--dry-run`, `installed/unchanged`, sha256/Marker, Fremd-/Symlink-Fehlerpfade rc 1; kein Schreibzugriff auf das echte Profil.
3. Plugin lädt im Test-HOME (`plugins.enabled`, Projekt-Pfad optional mit `HERMES_ENABLE_PROJECT_PLUGINS=1`); `hermes plugins validate/doctor/list` grün bzw. erwartete Warnungen dokumentiert; Version-/Seam-/Manifest-Guard und Failure-Isolation/Staleness belegt.
4. Delegation: `agent-meta`-Provider registriert, `agent_role`-Enum, `ROUTE_KEYS`-konforme Antworten, unbekannte Rolle/Backend fail-closed (`DelegationRouteError`, kein Kind); nur abstrakte Tiers, keine Modell-/Secret-Leaks; Tier→Modell-/Profil-Abbildung über Test-Profil-Config oder Muster B.
5. End-to-End-ConOps: eine Mini-Entwicklungsaufgabe wird Orchestrator-first mit Research-Briefing, Arbeiter-Rollen und Review/Validator-Gates nach agent-meta abgearbeitet; strukturierte Berichte; Evidence mit Kommando + beobachteter Ausgabe; REQ↔Test↔Evidence-Matrix vollständig; keine offenen P0/P1.
6. Offene Entscheidungen (OQ-1…OQ-6) sind reviewt; insbesondere **OQ-3 Modi A/B/C** bestätigt (Empfehlung gestuft A/B→C) oder bewusst offen gelassen; `delegation.backend` bleibt bis zu einer expliziten, freigegebenen Produktiv-Umschaltung unverändert.

## 1. Annahmen & Leitentscheidungen

- **E1 Architektur (2026-12-28, beantwortet):** gestuft — Sync/Manifest/Installer-Pfad zuerst härten (H1); repo-live Meta-Router (Muster C) als eigene H2-Phase mit ADR/Spec, nicht sofort bauen.
- **E2 Pilot (2026-12-28, beantwortet):** wegwerfbares Sandbox-/QS-Repo, agent-meta beta.20, plus isoliertes Test-`HERMES_HOME`; kein PROD-, Kunden- oder bestehendes Repo-Risiko.
- **E3/OQ-3 Delegation/Modus (offen, Empfehlung):** Muster A (Projekt-Plugin + expliziter `/delegation`-Wechsel) und B (eigenes Hermes-Profil pro Repo, `-p`/`HERMES_HOME`, optional `profile_routes`) in H1 härten; Muster C (repo-bewusster Router) als H2-Entwurf. Die clarify-Auswahl war abgelaufen; Bestätigung per Review/Freitext, keine erzwungene Karte.
- **Runtime:** Hermes 1.1.1 (`4f198968`); agent-meta beta.20; PyYAML wird für Sync-/Export-Skripte benötigt — `uv run --with pyyaml python3 …` oder ein vorbereitetes, dokumentiertes Python-Venv nutzen (siehe agent-meta-Integrations-/Howto-Doku). Keine host-spezifischen absoluten Pfade oder lokalen Tool-Annahmen im Repo festschreiben.
- **Keine Geheimnisse/Modell-IDs** in Manifest, Skills, Routen, Evidence, Spec oder Plan; Credentials nur Hermes `.env`/Auth-/Provider-Store. Drafts öffentlich-tauglich mit Platzhaltern.
- **QS/PROD-Trennung:** alle Läufe in Sandbox/Test-HOME; echtes `~/.hermes/config.yaml` und produktive Repos bleiben unangetastet. Git: Feature-Branch + PR, nie direkt auf Default-Branch; kein autonomer Push; kein öffentliches Issue/PR ohne Freigabe.
- **Bestehende Referenzen:** O19-Runbook/Evidence (`TEILWEISE`, K1–K10), ADR 0016–0020, Howtos `hermes-plugin.md`/`hermes-skill-pack.md`, Spec/Plan `hermes-plugin-and-provider` (W0b umgesetzt, W1/W2 gesperrt), delegation-first-orchestrator Spec (APPROVED 2026-12-17).

## 2. Architekturbausteine (Ziel H1)

1. **Sandbox-Repo (wegwerfbar):** minimaler Git-/Projektkontext, `.agent-meta/` als Submodul auf `v2.0.0-beta.20`, `.meta-config/project.yaml` (Hermes `ai-providers` + `provider-options.Hermes.capabilities`), Scratch-Arbeitsbereich.
2. **agent-meta Generator/Manifest (bestehend beta.20):** `scripts/lib/hermes_plugin.py` (`desired_hermes_plugin_files`, `sync_hermes_plugin`, Manifest/`files[]`/Hashes, Routen/Tiers, Plugin-Shell), Sync-Hook in `sync_pipeline.py`, Capability-Gates in `config/provider-capabilities.yaml` + Projekt-Overlay; `scripts/hermes_plugin_install.py` + `scripts/lib/hermes_plugin_install.py` für den Profil-Kopier-Schritt.
3. **Hermes Runtime:** User-/Projekt-Plugin-Loader (`source=user|project`, `HERMES_ENABLE_PROJECT_PLUGINS`, `plugins.enabled`, Präzedenz project>user), `register(ctx)`-Seams (`register_skill`, `register_delegation_provider`; Commands/Dashboard erst W1), Delegation-Registry/`get_active_provider` fail-closed, `ROUTE_KEYS`/`task_parameters`/`DelegationRouteError`, `/delegation` (next-session/`--now`), Profile und `profile_routes`.
4. **Methodik/Personas:** projekt-generierte `roles/agent-meta-*/SKILL.md` + `references/persona.md` (oder frischer Skill-Export), delegation-first-orchestrator (Research Briefing, `explorer`/Arbeiter, Reviewer/Validator/Test-Executor, strukturierte Berichte).
5. **Evidence/V&V:** isolierte Subprozess-Loader-Proben, `hermes plugins validate/doctor/list`, Installer-/Hash-/Staleness-/Fail-closed-Proben, e2e-Transkript, Evidence-Ordner im O19-Muster, REQ↔Test↔Evidence-Matrix.

## 3. Arbeitspakete

> Dateipfade sind Vorschläge (final im Sandbox-/Framework-Kontext zu fixieren). QS-/Integrationsarbeit ist keine 2–5-Minuten-Code-Task-Zerlegung; jedes WP hat ein überprüfbares Ziel, Schritte und Akzeptanz. Framework-Änderungen (falls im beta.20-Stand nötig) nur Feature-Branch + PR nach Freigabe.

### H0 — Spec/Plan-Review & Sandbox-Vorbereitung (keine Produktiv-Wirkung)

- **Ziel:** Drafts gemeinsam reviewen, OQ-1…OQ-6 entscheiden; wegwerfbaren Sandbox-/Test-HOME-Bereich anlegen.
- **Schritte:** Spec + Plan lesen/kommentieren; OQ-3 (A/B/C) und OQ-1/2/4/5/6 klären; Sandbox-Verzeichnis unter dem Scratch-/QS-Bereich anlegen; beta.20-Klon/Submodul bereitstellen (Referenz-Klon liegt ggf. schon im Scratch, sonst frisch klonen); Test-`HERMES_HOME` als Fake-Home innerhalb des Sandbox-Ordners strukturieren (`plugins/`, minimale `config.yaml` mit `plugins.enabled`).
- **Akzeptanz:** Drafts v0.1 reviewt, OQ-Stand dokumentiert; Sandbox ist wegwerfbar und für das echte `$HERMES_HOME` unsichtbar (Fake-Home-Rekursion endet am Plugin-Ordner); kein Schreibzugriff außerhalb Sandbox/Test-HOME.

### H1 — Härtung & End-to-End im isolierten Test-HOME (Kern)

**WP1.1 — Projekt-Instanzierung & Plugin-Generierung**

- `.meta-config/project.yaml` im Sandbox-Repo: `Hermes` unter `ai-providers`, Opt-in `provider-options.Hermes.capabilities.hermes-plugin-export/-skills/-routes: true` (weitere Flags `-rules/-hooks/-mcp/-project-config` nur bei Bedarf, Default aus).
- `python3 .agent-meta/scripts/sync.py --config .meta-config/project.yaml --dry-run`, dann `--init` (zentrales venv-Python mit PyYAML).
- Prüfen: `.hermes/plugins/agent-meta/plugin.yaml`, `__init__.py`, `hermes-plugin-manifest.json`, `.agent-meta-managed`, `roles/agent-meta-*/SKILL.md` + `references/persona.md`; `files[]`/sha256/`content-hash`; `grep -rl '{{[A-Z_]*}}'` ohne echte Lücken (Doku-Beispiele `{{A}}` etc. sind harmlos).
- **Akzeptanz:** Dry-Run schreibt nichts; echter Sync erzeugt den Plugin-Baum byte-deterministisch; bei allen Flags `false` existiert `.hermes/plugins/agent-meta/` nicht (AC-1/AC-18).

**WP1.2 — Installer in die Profil-Kopie (nur Test-HOME)**

- `python3 scripts/hermes_plugin_install.py --config <sandbox>/.meta-config/project.yaml --hermes-home <TEST-HOME> --dry-run [--json]`, dann echter Lauf gegen `<TEST-HOME>`.
- Belege: `would-install`→`installed`, zweiter Lauf `unchanged`, Manifest-/Marker-Datei `.agent-meta-install.json`, sha256-Verifikation; Fehlerpfade: fremder Ordner ohne Marker rc 1 (nur `--force` übernimmt mit Warnung), Symlink im Zielpfad/Elternteil rc 1 auch mit `--force`, Pfad-Escape in `files[]` abgelehnt, Hash-Mismatch bricht unverändert ab.
- **Akzeptanz:** kein Schreibzugriff auf das echte `$HERMES_HOME`; Ziel bleibt bei Fehlern unverändert/rollt zurück; Trust-Hinweis auf stderr, keine automatische Enable-/Config-Schreibung.

**WP1.3 — Laden, Guard, Failure-Isolation, Staleness**

- Test-HOME `config.yaml`: `plugins.enabled: [agent-meta]` (User-Kopie im Test-HOME); für den Projekt-Pfad zusätzlich `HERMES_ENABLE_PROJECT_PLUGINS=1` und separater Projekt-Enable-Eintrag; `source=project` vs. `user` getrennt prüfen.
- Loader-Probe in frischem Subprozess (`discover_plugins(force=True)`, Plugin-Manager, Delegation-Registry), `hermes plugins validate agent-meta`, `hermes plugins doctor agent-meta`, `hermes plugins list`; Warnung „private core imports" (K1) als bekannt/notiert, kein Fehler.
- Guard-Proben (Fixture-/Stub-ctx oder isolierte Varianten): zu alte/`unknown`/unparsebare Version, fehlender `register_delegation_provider`-Seam, korruptes Manifest/Hash → fail-loud, null Registrierungen; `register_then_raise`/`hang` → keine Teilregistrierung, Hermes startet weiter; Staleness: veraltete Profil-Kopie vs. neuer Manifest-Hash → Marker-/Hash-Warnung.
- **Akzeptanz:** P1–P8-/K1–K10-äquivalente Belege auf Hermes 1.1.1 im Test-HOME; Projekt-Plugin ohne Env/Enable lädt nicht; Projekt-Dashboard-API wird nicht importiert (404/Marker).

**WP1.4 — Delegation/Routen & Tier-Mapping**

- `agent-meta`-Provider über `ctx.register_delegation_provider` registriert; `delegation.backend` im **Test-Profil** auf `agent-meta` (nicht im Produktiv-Profil); `task_parameters` deklariert `agent_role` (Enum aktiver Rollen), `description()` ergänzt Routenhinweise.
- `route_task`-Proben: bekannte Rolle → `ROUTE_KEYS`-Teilmenge (`label`, optional `instructions`/`toolsets`, Tier-/Modell-/Profil-Auflösung über `delegation.backends.agent-meta.tiers.*` oder Muster-B-Profil-Routen); unbekannte Rolle/fehlender Backend → `DelegationRouteError`, kein Kind; fehlende `agent_role` → Default-Route; Leak-Test keine Modell-IDs/Keys/URLs; `toolsets` nur wegnehmend, leere Menge lehnt ab.
- Koexistenz: `model_map`/`profile_routes` bleiben registriert; `/delegation`-Wechsel wirkt ab neuer Session (`/new`), `--now` nur mit explizitem Rebuild-Wunsch; altes Session-Schema wird bis dahin fail-closed verweigert, nie falsch geroutet.
- **Akzeptanz:** Contract-Tests gegen `ROUTE_KEYS`/`RESERVED_TASK_PARAMETERS`; fail-closed belegt; Tier→Modell-/Profil-Abbildung nur Test-/QS-Credentials; keine gleichzeitige Doppel-Backend-Erwartung.

**WP1.5 — End-to-End-ConOps im Sandbox-Repo**

- Kleine, wegwerfbare Entwicklungsaufgabe im Sandbox-Repo nach agent-meta: Orchestrator-first; Recherche/Fan-out an `explorer`/Arbeiter mit Research Briefing (TASK/CONTEXT/SCOPE/QUESTIONS/EXPECTED_OUTPUT/STOP_CONDITIONS/FOLLOW_UP); Implementierung in disjunkten Dateimengen; Gates über `code-reviewer`/`validator`/`test-executor`; Berichte `STATUS/RESULT/ARTIFACTS/TESTS/DEVIATIONS`; Controller zieht projektweite Prüfung/Tests selbst nach („Kind-grün" ist Behauptung, kein Beleg).
- Nachweis der Hermes-Grenze: Orchestrierungs-/Branch-/Containment-Vorgaben sind hier Prompt-/Plugin-Konvention, keine geladene Hermes-Security-Boundary — wird in Howto/Evidence explizit gesagt, nicht als erzwungen ausgegeben.
- **Akzeptanz:** e2e-Transkript/Evidence zeigt Delegation statt Direkt-Recherche im Main-Chat und die Gate-/Berichtskette; Abweichungen werden als Findings/OQ dokumentiert, nicht stillschweigend gefixt.

**WP1.6 — Evidence, V&V-Matrix, 1.1.1-Nachlauf**

- Evidence-Ordner im Sandbox (O19-Muster): `install-*.out`, `loader-*.json`, `validate.out`, `doctor.out`, `plugins-list.out`, `delegation-probe.json`, `project-on/off.json`, `staleness-*.json`, `e2e-transcript.*`, `fixture-sha256.txt`; Logs über `hermes_cli.plugins`-Handler, keine Secrets.
- REQ↔Test↔Evidence-Matrix zu Spec §6 (INST/LOAD/ROUTE/REPO/METHOD/OBS); K1–K10 gegen Hermes 1.1.1 nachlaufen; „Nicht geprüft"-Restpunkte (echter Hauptprofil-Gateway-Restart, Dashboard HTTP/Cookie, `isolation: host`, Katalog-Install) als H3/Fremdfreigabe listen.
- **Akzeptanz:** Matrix vollständig, jede Behauptung durch Kommando + beobachtete Ausgabe belegt; H1-Abnahme nur ohne offene P0/P1.

### H2 — Repo-live/Mehrprojekt & Modi C (Entwurf + optionaler Prototyp, eigene Freigabe)

- **Ziel:** den repo-bewussten Meta-Router (Muster C) als ADR/Spec ergänzen und optional als Prototyp testen: ein globaler Router-Backend erkennt pro cwd agent-meta-Repos (`.agent-meta/` + `.meta-config/project.yaml` + gültiges Manifest) und löst Routen/Tiers/Personas repo-gebunden auf, sonst global `default`/`model_map`.
- **Leitplanken:** H1 bleibt Manifest-only (ADR 0017); Laufzeit-Lesen von `project.yaml` statt Manifest ist eine eigene ADR wert (OQ-4); lesend, Containment/realpath, Untrusted-Checkout-Gate, Secret-/Allowlist-Auflösung, keine Cross-Root-Schreib-/Netzwerkausweitung; Profil-Routen/Muster B als native Alternative dokumentieren.
- **Akzeptanz (Entwurf):** Bedrohungsmodell, Zwei-Ebenen-/Profil-/Router-Vergleich, ADR-Entwurf, optionaler Prototyp nur im Test-HOME; keine Produktiv-Aktivierung.

### H3 — W1-Features & Rollout (gesperrt bis H1-Abnahme + explizite Freigabe)

- Commands 1:1 (`register_command`/`register_cli_command`), Dashboard read-only (`/api/plugins/agent-meta/`, GET-only, Auth-/Origin-Grenzen), A2A-/Subagent-Permissions, Manifest-Minor 1.1.0; `plugins.isolation: host`; Katalog-/Netzwerk-Install/Update.
- Danach Batch-Rollout bestehender Repos: Submodul-Upgrade beta.1/beta.2 → beta.20, Opt-in-Flags, Sync, Installer, Enable/Trust — nur mit Batch-Freigabe, QS vor PROD, ein Repo nach dem anderen, keine autonome Massen-Operation.

## 4. Test- & Qualitätsstrategie

- **Isolation:** Test-`HERMES_HOME`/Fake-Home innerhalb des Sandbox-Ordners; Parent-Discovery rekursiert nicht in einen Ordner mit eigenem `plugin.yaml`; alle Schreibzugriffe unter Sandbox/Test-HOME; keine echte `config.yaml`-Änderung.
- **Werkzeuge:** frische Subprozess-Loader-Proben, `hermes plugins validate/doctor/list`, `--dry-run`/Test-HOME-Installer, Manifest-/Hash-/Staleness-/Symlink-/Guard-/Fail-closed-Proben; Log-Mitschnitt über Root-`logging`-Handler (`hermes_cli.plugins`), nicht nur stderr.
- **Bestehende beta.20-Referenzsuiten** (nur im Sandbox-Klon ausführen): `test_hermes_plugin_export.py`, `test_hermes_plugin_install.py`, `test_hermes_plugin_features.py`, `test_hermes_plugin_shell.py`, `test_hermes_plugin_determinism.py`, `test_hermes_plugin_fleet_and_legacy.py`, `test_hermes_w0b_writer_isolation.py`, `test_local_model_routing_delegation_config.py`, `test_local_model_routing_delegation_syntax.py`, `test_orchestrator_delegation_first.py`, Szenarien 116–120.
- **Off-Nominal/Validierung:** altes/`unknown` Hermes, fehlender Seam, unbekannte Rolle/Backend, deaktiviertes Plugin, veraltete Kopie, Projekt-Plugin ohne Env/Enable, Fremdordner/Symlink, fehlende Route; e2e auf Hermes 1.1.1.
- **Ehrlichkeitsregel:** „N tests passing"/„grün" nur mit selbst ausgeführtem Kommando + Summary-Zeile; Kind-/Subagent-Erfolgsmeldungen sind Behauptungen, kein Beleg; Evidence mit Datum, Version, Kommando, Ausgabe.

## 5. Rollout-Reihenfolge

1. **H0/H1 Sandbox + Test-HOME (QS):** Instanzierung, Installer, Laden, Routen, e2e-ConOps, Evidence — kein Produktiv-Eingriff.
2. **Review/Freigabe:** Spec/Plan + OQ-1…OQ-6; insbesondere OQ-3 (A/B/C) und jede produktive Backend-/Profil-Umschaltung (`model_map` → `agent-meta`, `/delegation`, `-p`/`HERMES_HOME`) mit Config-Backup und Hinweis auf next-session/`--now`.
3. **H2** nur als Entwurf/ADR + optionaler isolierter Prototyp (Repo-Live-Modus).
4. **H3/W1 + Batch-Rollout** bestehender Repos erst nach H1-Abnahme, W1-Restpunkt-Freigabe und expliziter Batch-Freigabe; QS vor PROD, ein Repo nach dem anderen.

## 6. Risiken & Minderungen

| Risiko | Minderung |
|---|---|
| Ein `delegation.backend`-Platz; `model_map` aktiv aber leer; `agent-meta` kann nicht parallel aktiv sein | Muster A (expliziter `/delegation`-Wechsel) / B (eigenes Profil) in H1; Router C nur H2-Entwurf; unbekannter Backend fail-closed statt stiller Falschroute; keine heimliche Umschaltung |
| Hermes 1.1.1 vs. O19-Messung 1.0.6 Drift | H1-e2e im isolierten Test-HOME auf 1.1.1; Seam-/Guard-/Contract-Proben; Abweichungen als Findings/OQ, nicht als „verifiziert" übernehmen |
| Projekt-Plugin lädt nicht (Env/Enable/Trust) oder zu früh | `HERMES_ENABLE_PROJECT_PLUGINS=1` + separater Enable-Eintrag + `hermes skills trust`; On/Off-Proben; Doku-Hinweis; User-Kopie getrennt (`source=user/project`) |
| Stale Profil-Kopie wird von Hermes still geladen | agent-meta Marker-/`content-hash`-Guard zur Ladepflicht (O19 K5); Installer-Idempotenz/`unchanged`; Howto-Hinweis auf Sync→Install-Zweischritt |
| Thin-Plugin (Manifest-only) vs. Live-Repo-Lesen Spannung (ADR 0017) | H1 bleibt Manifest-only; Live-Lesen `project.yaml` erst mit H2-eigener ADR + Untrusted-/Containment-/Secret-Gates (OQ-4) |
| Alte Submodul-Stände (beta.1/beta.2) in vielen Repos | Pilot nur mit frischem Sandbox beta.20; Rollout bestehender Repos als eigenes Batch-Freigabe-Gate, QS vor PROD, keine autonome Massen-Operation |
| Orchestrierung/Branch-Guards in Hermes nicht technisch erzwungen | als Konventions-/Prompt-Ebene + Plugin-/Skill-Vorgaben dokumentiert (REQ-METHOD-02), keine falsche Security-Boundary-Behauptung; echte Hooks bleiben den provider-nativen Repo-Agenten vorbehalten |
| Secrets/Modell-IDs im Export/Evidence/Config | abstrakte Tiers + Allowlist-/Secret-bereinigter Export; Credentials nur `.env`/Auth-Store; Leak-Tests; Evidence-Redaktion; Drafts öffentlich-tauglich mit Platzhaltern |
| Autonome Git-/PR-/Upstream-Aktionen | keine Commits/Pushes auf Default; Framework-Änderungen Feature-Branch + PR nach Freigabe; kein öffentliches Issue/PR ohne ausdrückliche Freigabe; lokale Drafts bleiben intern |

## 7. Aufwand (indikativ, Einzelperson)

H0 0,5–1 T · H1 WP1.1–1.6 ca. 4–7 T (QS-/e2e-lastig) · H2 Entwurf/ADR + optionaler Prototyp 3–6 T (eigene Freigabe) · H3/W1 + Rollout später und separat freizugeben. Grobe Schätzung gegen den Sandbox-Befund nach H1-Beginn nachschärfen.

## 8. Nächste konkrete Schritte

1. Daniel reviewt `hermes-plugin-haertung-spec-v0.1-draft.md` und diesen Plan; OQ-1…OQ-6 entscheiden — insbesondere **OQ-3 Modi A/B/C** (Empfehlung gestuft A/B→C). Keine erzwungene Fragekarte; Freitext/Review im Chat oder an den Drafts.
2. Erst nach Freigabe: H0/H1 im Wegwerf-Sandbox-Repo + Test-`HERMES_HOME` aufbauen und die WP1.x-Proben fahren — **keine** Produktiv-Installation, keine `delegation.backend`-Umschaltung im echten Profil.
3. Drafts bei Bedarf in das Hermes-Plan-Verzeichnis `.hermes/plans/` spiegeln; kein öffentliches Issue/PR/Upstream-Post ohne ausdrückliche Freigabe.
