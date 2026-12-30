# ADR 0005: OpenCode-Default `surface-version` bleibt v1 — SDK-Paketnamen V1 vs. V2

- Status: Superseded by ADR 0024 (`docs/adr/0024-opencode-default-surface-version-v2.md`, 2026-12-30)
- Datum: 2026-12-01
- Bezug: #1413, Spec `docs/specs/2026-11-30-harness-compat-wave-spec.md` (ADR-C, IC-1413, AC-1413-1..5, OF-9 = A, S-O1, R-15), Plan `docs/plans/2026-11-30-harness-compat-wave-plan.md` (Task 6 Befund S-O1, Task 11)

## Kontext

- `config/ai-providers.yaml` führt für OpenCode `surface-version: "v1"` (`:298`, `:274` vor #1418; Kommentar `:294-297`); v2 ist opt-in und wählt `frontmatter-mechanism: opencode-native-v2` sowie `mcp-config.format: opencode-json-v2`.
- Zwei npm-Pakete existieren (Registry und offizielle Doku, Abruf 2026-12-01):
  - `@opencode-ai/plugin` — V1-SDK, latest 1.19.6 (2026-11-17); lokal gepinnt in `.opencode/package.json` (1.19.3). Enthält zusätzlich Subpfade `./v2/effect`, `./v2/promise`, die die Doku nicht empfiehlt.
  - `@opencode/plugin` — V2-Plugin-API, latest 2.4.3 (2026-11-29). Doku: `import { Plugin } from "@opencode/plugin"`, `"dependencies": {"@opencode/plugin": "latest"}`.
  - Quellen: https://registry.npmjs.org/@opencode%2Fplugin, https://opencode.ai/docs/build/plugins/ (Redirect von `/v2/docs/build/plugins/`), `/migrate-v1`.
- S-O1: Es gibt keinen agent-meta-Generator für `.opencode/package.json` (Datei ist gitignored, von OpenCode angelegt). Die Specs nennen `@opencode-ai/plugin` korrekt als Beschreibung dieses lokalen V1-Pakets.
- Die Behauptung `@opencode-ai/plugin/v2` + `@next` (Review M8) ist durch die offizielle Doku nicht gedeckt; bei Widerspruch gewinnt die offizielle Doku.

## Optionen

- **A** — nur Evaluierung (diese ADR), Default bleibt v1.
- **B** — Default in dieser Welle auf v2 flippen. Contra: ändert die Ausgabe für alle Zielprojekte; braucht eigene Freigabe.

## Entscheidung

Option **A** (OF-9 = A, 2026-12-01): kein Flip. `surface-version` bleibt `"v1"`; v2 bleibt opt-in. Specs erhalten eine klarstellende Ergänzung (V1 lokal vs. V2 `@opencode/plugin`), kein Paketname-Austausch. Kein Code, kein Generator, keine Config-Änderung.

## Konsequenzen

- Delta-Keys: keine (nur Doku).
- Ein Flip erfordert ein eigenes Issue mit Rebaseline und Migrationshinweis für Zielprojekte.
- AC-1413-5 [LIVE-OFFEN]: Laden des Plugins unter OpenCode v2.4.x (`opencode debug config`) ist nicht live nachgewiesen.

## Risiken

- **R-15:** Paketnamen-Drift bei weiteren OpenCode-Releases; Quellen (Registry + offizielle Doku) bei Änderung neu prüfen.
