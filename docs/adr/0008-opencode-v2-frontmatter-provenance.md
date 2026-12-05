# ADR 0008: OpenCode-v2-Frontmatter — Metadaten in den Provenance-Kommentar, surface-scoped gestrippt

- Status: Accepted
- Datum: 2026-12-05
- Bezug: #1464, Spec `docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md` (Rev 1.4, APPROVED), Plan `docs/plans/2026-12-05-opencode-v2-frontmatter-plan.md`, Vorgänger #1429 (`docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md`) und #1418 (ADR 0004)

## Kontext

Der OpenCode-v2-Render trug drei agent-meta-Buchhaltungs-Keys im Frontmatter:
`version`, `generated-from` und `prompt_mode`. Keiner davon ist ein OpenCode-Feld:

- Die offizielle V2-Doku (`https://opencode.ai/docs/agents/`, abgerufen 2026-12-05) dokumentiert
  `name`, `description`, `mode`, `model`, `system`, `permissions`, `steps`, `hidden`, `color`,
  `disabled`, `request` — `prompt_mode` kommt dort nicht vor, auch nicht in der
  Migrationsliste von V1 (`https://opencode.ai/docs/migrate-v1`).
- `prompt_mode` ist ein agent-meta-Template-Key ohne Sync-Semantik (der Resolver liest
  `prompt-mode` aus der **Projekt-Config**, nicht aus dem Frontmatter).

Gleichzeitig gingen zwei Keys **still verloren**: der v2-Builder entfernt `hint` und `based-on`
(`provider_transform.py:1310-1329`), aber der Provenance-Kommentar wurde nur aus `strip_fields`
gespeist — und Opencode deklarierte keine. Für 2-platform-Rollen mit `based-on` verschwand damit
die Herkunft aus dem Render.

Die naheliegende Lösung — `Opencode.frontmatter_strip_fields` — ist falsch: der Resolver
(`providers.resolve_frontmatter_strip_fields`) ist **surface-unabhängig** und würde die
v1-Surface mitverändern, die byte-frozen ist.

## Optionen

- **(a)** Entry-Ebene `Opencode.frontmatter_strip_fields` erweitern. Pro: vorhandener Kanal, ein
  Key. Contra: bricht die v1-Freeze-Zusage (OQ-8, `ai-providers.yaml:434-438`/`:548-550`).
- **(b)** Nur Projekt-Config (`provider-options.Opencode.frontmatter-strip-fields`). Pro: null
  Code, nachweislich korrekt. Contra: rein lokal — jeder v2-Konsument müsste dieselben fünf Keys
  wiederholen; der Framework-Default bliebe falsch.
- **(c)** Builder-seitig hart strippen (`_V2_OPENCODE_REMOVE_FIELDS` erweitern). Pro: kein neuer
  Config-Key. Contra: die Werte wären dann **nicht** mehr im Kommentar (der Builder parst bereits
  gestripptes Frontmatter) — Traceability-Verlust statt -Gewinn.
- **(d)** **Surface-scoped Map** `agent-transform.surface-provenance-strip-fields`, aufgelöst in
  `frontmatter_strip_fields`, plus Dedup-Guard im v2-Builder. Pro: v1 bleibt beweisbar unverändert,
  Writer bleibt provider-agnostisch, Konsumenten erben den korrekten Default. Contra: ein neuer
  Registry-Key, eine Schema-Deklaration, ein Guard.

## Entscheidung

Option **(d)** (Nutzer-Freigabe 2026-12-05, Q1/Q2/Q3).

- `config/ai-providers.yaml`, `Opencode.agent-transform.surface-provenance-strip-fields`:
  `v2: [version, hint, prompt_mode, generated-from, based-on]`. Nur `Opencode` deklariert den Key.
- `providers._apply_surface_aux_selection` löst die Map **per Wert-Lookup** auf `surface-version`
  auf und **unioniert** sie in `entry["frontmatter_strip_fields"]` — deklarierte Keys zuerst, keine
  Duplikate. Der Einschub liegt **vor** dem `surface-model-patterns`-Block, dessen `continue` sonst
  überspringt.
- **Beide** Strip-Konsumenten sehen die Keys; der v2-Builder hängt seinen eigenen (partiellen)
  Kommentar **nicht** an, wenn der Body bereits einen trägt
  (`provider_transform._has_provenance_comment`). Ergebnis: genau **eine** Kommentarzeile.
- Ein mehrzeiliger Wert (YAML-Block-Skalar, z. B. `hint: |` in
  `agents/1-generic/se-developer.md`) wird von `_collapse_provenance_comment` auf eine Zeile
  kollabiert — strikt begrenzt auf den Kommentar, jede andere Body-Zeile bleibt byte-identisch.
- **Kein `quiet_fields`-Threading**, keine Signaturänderung an `_apply_agent_transform`, und
  `scripts/lib/frontmatter.py` bleibt byte-gleich (der Kollaps sitzt deshalb im Builder).
- **v1 bleibt unverändert**, ausdrücklich inklusive des vorbestehenden Doppelkommentars, den ein
  projektseitiges `frontmatter-strip-fields` auf v1 erzeugt. Reparatur wäre ein eigener Change.
- **Claude bleibt unverändert**: Claude Code ignoriert unbekannte Felder ohne Fehler
  (`https://docs.claude.com/en/docs/claude-code/sub-agents`), es gibt dort keinen Defekt — der
  Umzug wäre ein Rebaseline ohne Funktionsgewinn.

## Konsequenzen

- **Delta:** 58 `.opencode/agents/*.md` (Self-Host), alle getrackt nur über
  `.meta-config/generated-file-hashes.json` (`.opencode/` ist gitignored, `.gitignore:32`); plus
  zwei Topology-Goldens (`tests/fixtures/topology-golden/*.opencode.md`). Die ac01-Matrix rendert
  **v1** und bewegt sich nicht — `tests/fixtures/ac01-baseline/hashes.json` bleibt byte-gleich.
- **Allowlists unverändert:** die fünf Keys bleiben in
  `Opencode.agent-transform.validate-allowed-keys` (23) und `allowed-fields` (16). Der Render ist
  danach eine **Teilmenge** beider Listen — `--validate` bleibt bei 0 `foreign-frontmatter-key`.
- **Reader unverändert:** `agent_sync._agent_has_provenance` und
  `_agent_provenance_is_external_skill` lesen Frontmatter **oder** Kommentar; der Mention-Scan
  (`consistency/active_set_refs.py`) erkennt die Kommentarzeile als Provenance.
- **Konsumenten-Grenze:** wer `version:` im OpenCode-Frontmatter gelesen hat, findet den Wert nur
  noch im Kommentar. Das ist die dokumentierte Grenze (CHANGELOG-Migrationshinweis).
- **Neue Render-Keys fallen auf:** der Shape-Test
  `tests/test_opencode_v2_frontmatter_shape.py` lässt jeden undokumentierten Key rot werden — der
  Fix ist „Key dokumentieren und in die Allowlist", nicht „Test lockern".
- **Merge-Mechanik (Betriebsregel, aus zwei Cross-Track-Vorfällen):** PRs werden bevorzugt über die
  REST-API gemergt (`gh api -X PUT …/pulls/<N>/merge`), weil `gh pr merge` lokal den Base-Branch
  auscheckt — unabhängig von `--delete-branch`. Alle Git-Schreiboperationen laufen in einem
  dedizierten Worktree, nie im geteilten Haupt-Checkout.
