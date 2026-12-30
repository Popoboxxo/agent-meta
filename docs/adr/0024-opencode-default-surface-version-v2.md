# ADR 0024: OpenCode-Default `surface-version` v2 — v1 bleibt expliziter Opt-in

- Status: Accepted
- Datum: 2026-12-30
- Bezug: #1727, löst ADR 0005 ab (`docs/adr/0005-opencode-surface-version-default.md`), verwandt #1413, #1190

## Kontext

- OpenCode v1 wird nicht mehr gepflegt; Fehlerberichte gegen v1 werden nicht mehr behoben. Der bisherige Default `surface-version: "v1"` lieferte Zielprojekten ohne explizite Auswahl die tote Oberfläche (ADR 0005, 2026-12-01).
- Der Maintainer hat am 2026-12-24 entschieden, den Default von v1 auf v2 zu ändern. v1 bleibt vollständig unterstützt, nur der Default wechselt.
- v1 und v2 unterscheiden sich in den aufgelösten Oberflächenwerten: v2 wählt `mcp-config.format: opencode-json-v2` (nested `mcp.servers`), `agent-transform.frontmatter-mechanism: opencode-native-v2` (`permissions[]`, Provenance-Kommentar), `cli_file: cli.json`, `model-pattern` und die Plugin-Tier (`has_plugins: true`, `plugin_protocol: opencode-plugin-v2-js`). v1 bleibt byte-stabil.
- Offen war die Wirkung auf Bestandsprojekte ohne explizites `surface-version` (Migrationshinweis, einmalige Sync-Warnung oder Beibehalten von v1 bei vorhandener `opencode.json`).

## Optionen

- **A — Default-Flip mit Migrationshinweis und explizitem v1-Opt-out.** Pro: ein einziger Default, keine Zustandsheuristik, v1 bleibt reproduzierbar. Contra: Bestandsprojekte ohne Pin wechseln beim nächsten Sync auf v2.
- **B — Default-Flip plus einmalige Sync-Warnung.** Pro: sichtbarer Hinweis. Contra: braucht Zustand/Tracking im Projekt, um „einmalig" zuverlässig zu sein; Sync bleibt sonst zustandslos.
- **C — v1 beibehalten, solange eine `opencode.json` existiert.** Pro: bestehende Projekte bleiben unverändert. Contra: versteckte Dateisystem-Heuristik, Default hängt vom Projektzustand ab und widerspricht der Single-Default-Zusage; ein frischer Klon und ein Bestandscheckout können sich unterscheiden.

## Entscheidung

Option **A** wird umgesetzt.

- **Default = v2.** `config/ai-providers.yaml` (`providers.Opencode.surface-version: "v2"`), der Code-Fallback in `scripts/lib/providers.py`, `scripts/lib/artifact_validate.py` und `scripts/admin-server.py` sowie der Admin-UI-Options-Fallback lösen einen Eintrag ohne explizites `surface-version` auf v2 auf. Alle Provider-Einträge deklarieren denselben Default `v2`; nur Opencode besitzt Surface-Maps, für die übrigen Provider ist der Wechsel ein No-op. Die Auflösung bleibt provider-agnostisch über die Datenmaps (`surface-formats`, `surface-mechanisms`, `cli-files`, `surface-plugin-protocols`, `surface-has-plugins`, `surface-model-patterns`, `surface-provenance-strip-fields`), ohne Provider-Namen-Branch.
- **v1 bleibt expliziter Opt-in und byte-stabil.** `provider-options.Opencode.surface-version: v1` (oder `surface-version: "v1"` auf dem Registry-Eintrag) wählt unverändert die v1-Maps (`opencode-json`, `opencode-native`); die bestehenden v1-Tests und die v1-Writer bleiben unverändert.
- **Migration der Bestandsprojekte:** dokumentiert, nicht automatisiert. Projekte ohne explizites `surface-version` erhalten beim nächsten Sync v2. Wer bei v1 bleiben will, setzt vor dem Upgrade:
  ```yaml
  provider-options:
    Opencode:
      surface-version: v1
  ```
  Automatische Erkennung bestehender `opencode.json` (Option C) und eine einmalige Sync-Warnung (Option B) werden **explizit zurückgestellt**: der Sync bleibt zustandslos, der Default ist einheitlich, und die Umstellung ist über den expliziten Pin reversibel. Der Hinweis steht in `docs/providers/opencode.md`, im Upgrade-Guide und im CHANGELOG.
- **ADR 0005** wird auf Superseded gesetzt; die dortige Paketnamen-Klarstellung bleibt historisch gültig.

## Konsequenzen

- **Render-Delta:** Die AC-01-Matrix (Projekt ohne `provider-options`) rendert Opencode jetzt auf v2: `opencode.json` (`mcp.servers`, `permissions`, `experimental.subagent_depth`), Agent-Frontmatter (`permissions[]`, Provenance-Kommentar), Plugin-Artefakt und `agent-state` ändern sich; Baseline `tests/fixtures/ac01-baseline/hashes.json` und die AC-T4-Digests werden nachvollziehbar neu gepinnt. Selbst gehostete Projekte mit explizitem `surface-version: v2` bleiben unberührt; explizite v1-Projekte bleiben byte-identisch.
- **Dokumentation:** `docs/providers/opencode.md`, `docs/process-capability-gaps.md` (Default v2 = Plugin-Tier, v1 = `permission` als Opt-in), Schema-Beschreibungen, Admin-UI-Fallback und `CHANGELOG.md` nennen den neuen Default und den v1-Pin.
- **Risiko:** Bestandsprojekte ohne Pin wechseln unbeabsichtigt auf v2 und damit auf Plugin-Tier/`permissions[]`/`mcp.servers`; der dokumentierte v1-Pin ist der Rollback. Die Managed-State-Mechanik (`opencode_v2_config`) trägt die Umstellung mit Backup-/Rollback-Pfaden.
- **Risiko:** Ein Projekt mit v1-eigenen `opencode.json`-Schlüsseln wird beim Wechsel auf v2 durch den Managed-Merge verarbeitet; der v1-Pin vermeidet die Umstellung vollständig.
