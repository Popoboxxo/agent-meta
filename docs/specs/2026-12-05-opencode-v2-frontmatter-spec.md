# OpenCode-V2-Frontmatter-Shape + Metadaten in den Provenance-Kommentar (#1464) — Spec

> Status: APPROVED (2026-12-05)

> **Revision:** 1.4 (2026-12-05) — **Freigabe.** Nutzer-Entscheidung 2026-12-05:
> Q1 = `surface-provenance-strip-fields`; Q2 = Claude unverändert; Q3 = Guard im
> v2-Builder (kein `quiet_fields`-Threading). Status von Entwurf auf APPROVED;
> kein inhaltlicher Change an Problem, ICs, ACs, Risiken oder PR-Split.
> **Umsetzung:** keine; reine Lese-Recherche.
> **Nicht in diesem Dokument:** Implementierung, Testcode, Plan
> (`docs/plans/…`), Issue-Änderungen, Commits.

## Änderungslog

| Rev. | Datum | Änderung | Grund |
|---|---|---|---|
| 1.0 | 2026-12-05 | Erstfassung: 3 Präzisierungen, Evidence, surface-scoped Map, 13 ACs, 2-PR-Split. | Issue #1464 + Messung + S1–S3. |
| 1.1 | 2026-12-05 | F1–F13: Kanal-Trennung (eigener Key), ac01/gitignore-Korrektur, Topology-Goldens, 19 ACs. | Review-Runde 1. |
| 1.2 | 2026-12-05 | **N1 (BLOCKER):** eigener Key `provenance_strip_fields` + „Builder-vorbeiführen" liefert **gar keinen** Kommentar (`reference_standards` ist quiet, `frontmatter.py:48`) → zurück auf den Rev-1.0-Kanal (Union in `frontmatter_strip_fields`), Dedup als Guard im v2-Builder. **N2:** `tests/test_orchestrator_topology_docs.py` als 15. Datei + `_body_diff`-Maskierung. **N3:** `_VOLATILE_FRONTMATTER_KEYS` **nicht** erweitern (`:540` fordert exakte Gleichheit). **N4:** E22/IC-3/AC-17 invertiert. **N5–N8:** `system`-Doppelnennung, R8→AC-5(b), ADR 0008 + `docs/providers/multi-provider.md`, CI-frei. | Review-Runde 2. |
| 1.3 | 2026-12-05 | Nachverifikation Runde 3: Rev-1.2-Fix **PROVEN** (Belegkette `frontmatter.py:285-323` → `provider_transform.py:1465-1515` → Guard); „heilt Projekt-Fall" **PROVEN**, nur v2. **N3-1:** AC-19 auf `surface-version: v2` gepinnt, v1-Verhalten (Doppelkommentar bleibt) dokumentiert. **N3-2/N3-3:** R8-Anker (`frontmatter.py:296-298` primär) und Dangling-Mention-Zusatzrisiko. Kein Kanalwechsel. | Gezielte Nachverifikation. |
| 1.4 | 2026-12-05 | **APPROVED.** Q1/Q2/Q3 mit Defaults angenommen (siehe „Freigabe"); Status-Marker gesetzt. Kein inhaltlicher Change. | Approval-Gate. |

## Problem

### Ausgangslage — was der OpenCode-Render heute wirklich enthält

Gemessen an allen 58 `.opencode/agents/*.md` (Union; die Dateien sind
**gitignored**, `.gitignore:15`/`:32` — Arbeitsbaum-Artefakte, kein PR-Inhalt):

| Provider | Keys im Render (Union) | Quelle |
|---|---|---|
| `Opencode` (surface v2) | `name`, `description`, `mode`, `permissions`, **`version`** (58/58), **`generated-from`** (58/58), **`prompt_mode`** (45/58) | `.opencode/agents/`, z. B. `orchestrator.md:1-25`; ohne `prompt_mode`: `knowledge-querier.md:1-8` |
| `Claude` | `name`, `version`, `description`, `based-on`, `prompt_mode`, `tools`, `generated-from`, `model`, `memory`, `permissionMode`, `hint` | #1429 (`docs/specs/2026-12-05-foreign-frontmatter-allowlists-spec.md:68-74`) |

Der v2-Builder `_transform_frontmatter_for_opencode_v2`
(`scripts/lib/provider_transform.py:1417-1515`) emittiert die dokumentierte
V2-Form: `mode` (`:1474`), `permissions` als geordnete
`{action, resource, effect}`-Liste (`:1495-1503`), `model` inkl. `#variant`
(`:1480-1487`), `steps` (`:1488-1493`). `_V2_OPENCODE_REMOVE_FIELDS`
(`:1310-1329`) entfernt **explizit**: `tools`, `permission`, `maxSteps`,
`subagent_depth`, `temperature`, `max_tokens`, `top_p`, `top_k`,
`stop_sequences`, `max_output_tokens`, `system`, `generated_from`,
`permissionMode`, `alwaysApply`, `hint`, `based-on`, `based_on`, `memory`.

**F5-Präzisierung:** `prompt`, `disable` und `subagent` stehen **nicht** in
dieser Liste; sie fehlen heute nur, weil kein Template sie setzt (`grep` über
`agents/` leer). Der Schutz entsteht erst durch AC-4/den Shape-Test.

Nicht entfernt werden die Buchhaltungs-Keys: `version` (`:1476-1477`),
`generated-from` (`:1478-1479`) und `prompt_mode`, den der Builder durchreicht
(`:1505-1509`).

### Drei Präzisierungen der Issue-Behauptungen

1. **„OpenCode renders use the deprecated V1 shape"** trifft nur eingeschränkt
   zu: `permission`, `tools`, `temperature`, `top_p`, `maxSteps` werden auf v2
   nachweislich nicht emittiert (`:1310-1329`); `prompt`, `disable`, `subagent`
   fehlen ungeschützt. Die #1429-„Legacy-V1"-Keys beschreiben den
   **v1**-Surface, nicht diesen Render (`.meta-config/project.yaml:170-171`).
2. **`prompt_mode` ist kein OpenCode-V1-Feld.** Weder S1 noch S2 nennen ihn. Er
   ist ein agent-meta-Template-Key (`agents/1-generic/orchestrator.md:6`) ohne
   Sync-Semantik (`context.py:3703` liest `prompt-mode` aus der
   **Projekt-Config**). #1429 klassifiziert ihn falsch
   (`foreign-frontmatter-allowlists-spec.md:164`); die Allowlist bleibt korrekt.
3. **Der Defekt ist Metadaten-Rauschen plus stiller Traceability-Verlust.**
   Drei Nicht-Provider-Keys stehen in jedem Render; `hint`
   (`agents/1-generic/orchestrator.md:5`) und `based-on`
   (`agents/2-platform/agent-meta-developer.md:4`) werden dagegen **still
   verworfen** — der Builder entfernt sie (`:1310-1329`), aber der Kommentar
   wird nur aus `strip_fields` gespeist (`:1332-1363`), und OpenCode deklariert
   keine `frontmatter_strip_fields` (`config/ai-providers.yaml:430-631`).
   #1418 hat das für Gemini geschlossen (`config/ai-providers.yaml:382-387`,
   `docs/adr/0004-gemini-frontmatter-foreign-keys.md:30-35`).

### Der entscheidende Mechanismus (F1 + N1)

`strip_fields` hat **zwei** Konsumenten — und beide müssen zusammenpassen:

1. `transform_agent_content_for_provider` ruft **zuerst**
   `build_frontmatter(..., strip_fields=_strip_fields)`
   (`provider_transform.py:913-914`). `build_frontmatter` baut den Kommentar aus
   dem **vollständigen** Original-Frontmatter (`frontmatter.py:281-298`),
   entfernt danach die Keys (`:315-321`) und hängt den Kommentar als erste
   Body-Zeile an (`:322-323`).
2. **Danach** ruft der v2-Builder `_opencode_provenance_comment(template_fm, …)`
   auf `template_fm = _parse_frontmatter_yaml(content)` — auf dem **bereits
   gestrippten** Frontmatter (`:1465-1469`). `version`/`hint`/`prompt_mode`
   sind dort weg; nur `generated-from` wird rekonstruiert (`:1354-1359`).
3. Diesen Teil-Kommentar schreibt der Builder **vor** den vorhandenen
   (`_reassemble_body(content, comment + body)`, `:1512-1515`).

**Daraus folgen zwei Fehlwege, beide verifiziert:**

- **Rev 1.0 (Union in `frontmatter_strip_fields`):** erzeugt **zwei**
  Kommentarzeilen, die erste unvollständig. (F1)
- **Rev 1.1 (eigener Key, nur zum Builder):** erzeugt **gar keinen** Kommentar.
  `build_frontmatter` sieht dann nur `strip_fields = ["reference_standards"]`,
  und `reference_standards` ist **quiet** (`frontmatter.py:48`) → `preserved`
  leer → kein Kommentar. Der Builder strippt `version`/`generated-from` nicht
  (`:1476-1479`, Bedingung `not in strip_fields`) und `prompt_mode` gar nicht
  (`:1505-1509`) — der Defekt bliebe inhaltlich bestehen. (N1)

**Korrekt ist die Kombination:** die fünf Keys gehen in das **Laufzeit**-
`strip_fields`, das **beide** Konsumenten sehen (Kanal aus Rev 1.0), **und** der
Builder fügt keine zweite Zeile hinzu (Dedup, IC-2b). Dann schreibt
`build_frontmatter` die einzige, vollständige Zeile, und der Builder schweigt.

**Vorbestehender Bug, den der Dedup mit schließt:** derselbe Doppelkommentar
entsteht heute schon für ein Projekt, das
`provider-options.Opencode.frontmatter-strip-fields` setzt (Fixture
`tests/test_agents_frontmatter.py:161-182` prüft nur „enthält einen Kommentar",
nicht die Anzahl). Der Guard heilt beide Fälle mit einer Bedingung.

### Warum ein Daten-only-Fix nicht reicht

`resolve_frontmatter_strip_fields` (`providers.py:1382-1428`) ist
surface-unabhängig (`:1414`, `:1415`) und gilt für v1 **und** v2. Ein
Entry-Eintrag `Opencode.frontmatter_strip_fields` würde den v1-Render
mitverändern und die Freeze-Zusage brechen (`config/ai-providers.yaml:434-438`,
`:548-550`). Eine reine Projekt-Config-Lösung
(`provider-options.Opencode.frontmatter-strip-fields`) ist korrekt, aber lokal:
jeder v2-Konsument müsste die fünf Keys wiederholen. Deshalb eine
**surface-scoped** Registry-Map wie `surface-mechanisms` /
`surface-v2-fields` / `surface-model-patterns` (`:551-560`,
`providers.py:176-241`).

## Ziel

1. `version`, `generated-from`, `prompt_mode` verlassen das OpenCode-Frontmatter
   und landen — zusammen mit den heute still verlorenen `hint`/`based-on` — in
   **genau einer** `<!-- agent-meta-provenance: … -->`-Zeile.
2. Der Strip ist **surface-scoped**: v1 bleibt byte-frozen; kein
   Provider-Name-Literal, kein `surface-version`-Vergleich im Writer.
3. V2-Shape **pinnen, nicht bauen** — sie ist da; der Shape-Test deckt auch
   `prompt`/`disable`/`subagent` ab (F5).
4. `--validate` und `--check` bleiben Exit 0; die #1429-Allowlists unverändert.

## Nicht-Ziele

- **Claude unverändert.** S3: „unknown fields are ignored without error" — kein
  Defekt (ADR-5).
- **Keine V1-Änderung.** Kein v1-Render, kein `Mammouth` (`opencode-native`,
  keine `surface-mechanisms` — die existiert nur bei `Opencode`, `:551`), kein
  `.claude/`, kein `.gemini/`.
- **Kein Eingriff in die Shape-Erzeugung.** `updates`/`removes` des v2-Builders
  bleiben; geändert wird **nur** das Hinzufügen des Kommentars (IC-2b).
- **Keine Allowlist-Änderung** (23 / 16 bleiben byte-gleich).
- **Kein `config/project-config.schema.json`-Change** (E23).

## Sources

Alle abgerufen am **2026-12-05** (Doku-Stand, keine Runtime-Verifikation).

| # | Provider | URL | Abschnitt | Kernaussage |
|---|---|---|---|---|
| S1 | OpenCode | https://opencode.ai/docs/agents/ | „Agents" → Frontmatter (V2) | Dokumentiert: `name`, `description`, `mode`, `model`, `system`, `permissions`, `steps`, `hidden`, `color`, `disabled`, `request`. „Do not use legacy top-level fields such as `temperature`, `top_p`, `prompt`, `permission`, `tools`, `disable`, or `maxSteps`". **`prompt_mode` fehlt.** |
| S2 | OpenCode | https://opencode.ai/docs/migrate-v1 | „Agent files" | „A file that uses any of `permissions`, `request`, `system`, or `disabled` is read as V2, and V1 fields in it … are ignored with a warning in the log." Body = System-Prompt. |
| S3 | Claude Code | https://docs.claude.com/en/docs/claude-code/sub-agents | „Frontmatter reference" | „unknown fields are ignored without error" — Claude bleibt draußen. |

**Doku-Lücke (bewusst):** S1/S2 schweigen über *nicht als V1 deklarierte
unbekannte* Keys in V2-Dateien. Restrisiko R5.

## Evidence-Tabelle (vor jedem Commit per V0 zu bestätigen)

| # | Behauptung | Beleg (Datei:Zeile) |
|---|---|---|
| E1 | v2-Builder entfernt die 18 gelisteten V1-Felder | `provider_transform.py:1310-1329`, angewendet `:1505-1509` |
| E2 | `version` wird emittiert, solange nicht gestrippt | `provider_transform.py:1476-1477` |
| E3 | `generated-from` wird emittiert, solange nicht gestrippt | `provider_transform.py:1478-1479` |
| E4 | `prompt_mode` überlebt (in keiner Remove-Liste) | `provider_transform.py:1310-1329` + `:1505-1509` |
| E5 | Builder-Kommentar wird nur aus `strip_fields` gebaut | `provider_transform.py:1332-1363`, Aufruf `:1467-1469` |
| E6 | Strip-Quelle ist surface-unabhängig | `providers.py:1382-1428` (`:1414`, `:1415`) |
| E7 | `strip_fields` hat **zwei** Konsumenten | `provider_transform.py:913-914` + `:678`/`:1465-1469` |
| E8 | `build_frontmatter` baut Kommentar aus dem **Original**-Frontmatter, dann Strip, dann Insert | `frontmatter.py:281-298`, `:315-323` |
| E9 | `reference_standards` ist **quiet** → ohne laute Keys entsteht **kein** Kommentar | `frontmatter.py:42-48` |
| E10 | `_quiet_field_set` **ersetzt**, unioniert nicht | `frontmatter.py:240-253` |
| E11 | Projekt-Surface-Overrides werden vor der Auflösung kopiert | `providers.py:265-311`, Typ-Map `:247-250` |
| E12 | Dieses Repo rendert OpenCode auf v2 | `.meta-config/project.yaml:170-171` |
| E13 | v1 ist byte-frozen (Zusage) | `config/ai-providers.yaml:434-438`, `:548-550` |
| E14 | Gemini-Präzedenz: 5 Keys via `frontmatter_strip_fields` | `config/ai-providers.yaml:382-387`, ADR `docs/adr/0004-gemini-frontmatter-foreign-keys.md:30-35` |
| E15 | #1429-Allowlists vorhanden, bleiben Superset | `config/ai-providers.yaml:602-630` (23), `:569-601` (16) |
| E16 | AC-D1 pinnt die V2-Shape und ihre Ausschlussliste | `tests/test_opencode_v2_surface.py:3984-4018` |
| E17 | Byte-Contract normalisiert bisher nur Gemini | `tests/test_opencode_dispatch_form_1344.py:298-340` |
| E18 | `version`/`generated-from` in `allowed-fields` separat gepinnt | `tests/test_opencode_options_passthrough_note.py:53-55` |
| E19 | Frontmatter-Checks scannen Template-Quellen | `consistency-check.py:159-172` |
| E20 | Provenance-Reader sind provider-agnostisch | `agent_sync.py:1542-1562`, `:1569-1600` |
| E21 | Mention-Scan erkennt den Kommentar als Provenance-Zeile | `consistency/active_set_refs.py:76-77`, `:295-299`, `:371` |
| E22 | Render-Menge: 58 Dateien; `prompt_mode` 45 | `.opencode/agents/*.md` (`^version:` 58, `^prompt_mode:` 45) |
| E23 | Hash-Store führt einen Key pro Render | `.meta-config/generated-file-hashes.json:334` ff. |
| E24 | **`additionalProperties: false` steht auf `agentTransform`** → ein neuer Schlüssel ist ohne Deklaration ein Schema-Fehler | `schemas/provider-entry.schema.json:85-89` (`:88`), Surface-Keys `:151-178` |
| E25 | Projekt-Config kennt `frontmatter-strip-fields` für Opencode | `config/project-config.schema.json:1112-1130` |
| E26 | `.opencode/` ist gitignored | `.gitignore:15`, `:32` |
| E27 | ac01-Matrix rendert **v1** (kein `provider-options` im Scratch-Config) | `tests/test_ac01_render_identity.py:1292-1305` + Default `config/ai-providers.yaml:438` |
| E28 | Zwei getrackte Topology-Goldens tragen die Metadaten im Frontmatter; eines pinnt 8.11.1 | `tests/fixtures/topology-golden/orchestrator.derived-primary.opencode.md:1-8`, `orchestrator.unset-derived-subagent.opencode.md:3` |
| E29 | Golden-Vergleich ist string-exakt; `_body_diff` zählt Zeilen (`== 2`) | `tests/test_orchestrator_topology_docs.py:1212-1241`, `_body_diff` `:1196-1209` |
| E30 | Effektiv-Flags fordert **exakte** Key-Gleichheit | `tests/test_orchestrator_topology_effective_flags.py:539-543`; `_provenance_pins` `:502-518` |
| E31 | Der v2-Builder erreicht `quiet_fields` heute **nicht** | `provider_transform.py:675-684` (kein `quiet_fields`-Argument) |

## Interface Contracts

### IC-1 — `config/ai-providers.yaml` → `Opencode.agent-transform`: surface-scoped Map

Neben den Surface-Maps (`:551-560`), **vor** `allowed-fields` (`:569`):

```yaml
    agent-transform:
      # ... surface-mechanisms / surface-model-patterns / surface-v2-fields unverändert ...
      # #1464: agent-meta bookkeeping keys leave the v2 provider frontmatter and
      # move into the single agent-meta-provenance comment (values preserved).
      # v2-scoped so the v1 surface keeps its byte-frozen shape (OQ-8 / v1 Freeze).
      surface-provenance-strip-fields:
        v2: [version, hint, prompt_mode, generated-from, based-on]
      allowed-fields:
      # ... 16 Einträge unverändert ...
```

- **Nicht** `agent-transform.strip-fields` (harter Strip ohne Erhalt,
  `:391-398`) und **nicht** Entry-Ebene (surface-unabhängig, E6).
- **Fehlerpfad:** fehlt der Map-Eintrag für die aktive Surface, ändert sich
  nichts (fail-safe wie `:165-169`). Ein Key, den das Template nicht trägt, ist
  ein No-op.

### IC-2 — Auflösung + Dedup (der Kern)

**(a) `providers.py` — `_apply_surface_aux_selection`:** die Map wird aufgelöst
und **in `entry["frontmatter_strip_fields"]` unioniert** (Union, deklarierte
Keys zuerst, keine Duplikate):

```python
# surface-provenance-strip-fields[<surface-version>] -> UNION in
# entry["frontmatter_strip_fields"]. Beide Konsumenten (build_frontmatter UND
# der v2-Builder) müssen die Keys sehen; sonst entsteht kein Kommentar (E9/N1).
```

- **Reihenfolge:** vor dem `model-patterns`-Block, dessen `continue`
  (`:236-237`) den Rest der Schleife überspringt (R4).
- **Kein Name, keine Version im Writer:** liest nur `surface-version` und die
  Map. `resolve_frontmatter_strip_fields` bleibt byte-gleich (E6).
- **`keep` gewinnt weiterhin:** der Resolver subtrahiert
  `frontmatter-keep-fields` nach der Union (`providers.py:1421-1428`, AC-16).

**(b) `provider_transform.py` — Dedup im v2-Builder:** `_transform_frontmatter_for_opencode_v2`
hängt seinen Kommentar **nur** an, wenn der Body noch keinen trägt:

```python
# build_frontmatter hat den vollständigen Kommentar bereits geschrieben
# (E8). Ein zweiter würde die Zeile verdoppeln und den ersten, vollständigen
# ergänzen statt ersetzen (F1). Guard statt Parameter-Threading: deckt auch den
# vorbestehenden Projekt-Fall (provider-options) mit ab.
if provenance_comment and not _has_provenance_comment(body):
    new_body = f"{provenance_comment}\n{new_body}"
```

- `_has_provenance_comment` prüft den **Body**-Anfang auf
  `<!-- agent-meta-provenance:` (dieselbe Zeile, die
  `_PROVENANCE_COMMENT_RE` in `consistency/active_set_refs.py:77` erkennt).
- **Kein neuer Parameter** an `_apply_agent_transform`; `build_frontmatter` und
  `frontmatter.py` bleiben **byte-gleich** (E31 wird damit gegenstandslos).
- **Fehlerpfad:** existiert kein Kommentar (z. B. Template ohne die fünf Keys),
  verhält sich der Builder wie heute. Kein Provider-Name, keine
  Surface-Version im Guard.

### IC-3 — `schemas/provider-entry.schema.json`: **Pflicht**-Deklaration

`agentTransform` trägt `additionalProperties: false` (E24) — ohne Deklaration
wäre `--validate` sofort rot (`unknown key
'agent-transform.surface-provenance-strip-fields'`). Neben `surface-v2-fields`
(`:165-167`):

```json
"surface-provenance-strip-fields": {
  "type": "object",
  "description": "surface-version value -> frontmatter keys moved into the single agent-meta-provenance comment on that surface (#1464). Unioned into frontmatter_strip_fields at load.",
  "additionalProperties": { "$ref": "#/definitions/stringList" }
}
```

### IC-4 — Render-Shape vorher/nachher (`orchestrator`)

```
vorher                                    nachher
---                                       ---
name: orchestrator                        name: orchestrator
version: 8.12.6                    ✗      description: '…'
description: '…'                   ✓      mode: subagent
prompt_mode: modern                ✗      permissions:
generated-from: 1-generic/…@8.12.6 ✗      - action: edit
mode: subagent                     ✓        resource: '*'
permissions:                       ✓        effect: deny
…                                        ---
---                                       <!-- agent-meta-provenance: version=8.12.6 hint="Entry point for ALL …" prompt_mode=modern generated-from=1-generic/orchestrator.md@8.12.6 -->
                                          > **Extension:** … (Body sonst unverändert)
```

**Genau eine** Zeile, **alle** vorhandenen Werte. Reihenfolge:
`FRONTMATTER_STRIP_DEFAULTS` (`providers.py:1350`) → Projekt → Map;
`generated-from` ans Ende (Sonderfall `:1354-1359`). `based-on`/`hint` werden
**erstmals** erhalten.

### IC-5 — Testkontrakte

- `tests/test_opencode_v2_surface.py:4011-4015`: `for legacy in (…)` bekommt
  `version`, `generated-from`, `prompt_mode`, `based-on`, `hint`.
- `tests/test_opencode_dispatch_form_1344.py:298-340`:
  `_strip_gemini_bookkeeping` → `_strip_bookkeeping(provider)`; `Opencode` wie
  `Gemini`, alle anderen byte-exakt.
- `tests/test_orchestrator_topology_effective_flags.py`:
  `_VOLATILE_FRONTMATTER_KEYS` (`:357`) bleibt **unverändert** — `:540` fordert
  exakte Gleichheit, und `prompt_mode` steht nach dem Umzug in **keinem**
  Frontmatter mehr (N3). Nötig ist nur, dass `_provenance_pins` (`:502-518`)
  weiterhin greift; sie maskiert bereits `version=`/`generated-from=` in der
  Kommentarzeile.
- `tests/test_orchestrator_topology_docs.py:` `_body_diff` (`:1196-1209`) muss
  die Provenance-Pins im Body maskieren (analog `_provenance_pins`), sonst
  zählt `test_derived_primary_render_matches_intentional_golden:1236`
  `len(diff) == 4` statt `== 2` (Golden pinnt 8.11.1, Render 8.12.6, E28/N2).
- **Neu** `tests/test_opencode_v2_frontmatter_shape.py` (Vorbild
  `tests/test_gemini_frontmatter_strip.py:44`), **in-process** über die
  ac01-Matrix-Helfer gerendert (kein Subprozess → keine CI-/README-Registrierung,
  N8): (a) keiner der fünf Keys im Frontmatter, (b) **genau eine**
  Kommentarzeile mit allen Werten inkl. `hint=`, (c) Key-Menge ⊆ 11
  dokumentierte V2-Keys ∪ `{name}`, (d) `_agent_has_provenance` true,
  (e) `prompt`/`disable`/`subagent` ebenfalls absent.

## Datenfluss

```
config/ai-providers.yaml
  Opencode.agent-transform.surface-provenance-strip-fields{v2: [5 keys]}
        │
        ├─ .meta-config/project.yaml: surface-version = v2          [unverändert]
        ▼
providers.load_providers_config()
  _apply_surface_mechanism_selection()  → opencode-native-v2
  _apply_surface_aux_selection()        → entry["frontmatter_strip_fields"] ∪= map[v2]   (IC-2a)
        ▼
provider_transform.transform_agent_content_for_provider()
  _strip_fields = resolve_frontmatter_strip_fields(…)            [unverändert, v1+v2]
  build_frontmatter(strip_fields=_strip_fields)                  [unverändert]
        → EINE vollständige Kommentarzeile, fünf Keys entfernt   (E8)
  _apply_agent_transform(…, strip_fields)                        [unverändert]
        ▼
_transform_frontmatter_for_opencode_v2()
  updates/removes  = unverändert (V2-Shape)
  comment          = Dedup-Guard: Body trägt schon einen → nichts anhängen  (IC-2b)
        ▼
.opencode/agents/<role>.md   [gitignored, kein PR-Inhalt]
.meta-config/generated-file-hashes.json   [einziger getrackter Render-Zeuge, E23]
topology-golden/*.opencode.md (2) + topology_docs-Test   [getrackt, E28/N2]
        ▼
sync.py --check / --validate → 0 Findings
```

v1-Zweig (unberührt): `opencode-native` → `_transform_frontmatter_for_opencode`
(`:1140-1304`); ohne v1-Map-Eintrag bleibt `strip_fields` dort unverändert.

## Acceptance Criteria (nummeriert, testbar)

- **AC-1** *(Registry, PR-1)* Given `config/ai-providers.yaml`, When ein Test
  `load_providers_config(REPO_ROOT)["Opencode"]["agent-transform"]["surface-provenance-strip-fields"]`
  liest, Then ist es exakt
  `{"v2": ["version", "hint", "prompt_mode", "generated-from", "based-on"]}` —
  und der Key existiert für **keinen** anderen Provider. *(In PR-1 zunächst mit
  `v2: []` als „Key existiert, Liste leer" geprüft, in PR-2 verschärft.)*
- **AC-2** *(Auflösung, PR-1)* Given ein Fixture mit `surface-version: v2`, When
  `load_providers_config` läuft, Then enthält
  `registry["Opencode"]["frontmatter_strip_fields"]` die fünf Keys **zusätzlich**
  zu einem vorher deklarierten Eintrag (Union, deklarierte zuerst, keine
  Duplikate) — die Keys müssen **beide** Konsumenten erreichen (E7/E9).
- **AC-3** *(v1-No-op, PR-1)* Given dasselbe Fixture mit `surface-version: v1`,
  Then sind die fünf Keys **nicht** in `frontmatter_strip_fields` und
  `provenance`-bezogene Keys unverändert.
- **AC-4** *(Render-Shape, PR-2)* Given die gerenderten `.opencode/agents/*.md`,
  When je Datei das Frontmatter geparst wird, Then fehlt jeder der Keys
  `version`, `generated-from`, `prompt_mode`, `based-on`, `hint`, `permission`,
  `tools`, `temperature`, `top_p`, `disable`, `maxSteps`, `subagent`, `prompt`,
  `subagent_depth`; die Key-Menge ist Teilmenge von `{name, description, mode,
  model, system, permissions, steps, hidden, color, disabled, request}`.
  **`variant`** ist bewusst nicht dabei: `surface-v2-fields`
  (`config/ai-providers.yaml:560`) listet es, der Builder emittiert es nur als
  `#variant`-**Suffix** (`provider_transform.py:1483-1487`), nie als Key —
  der Test darf nicht strenger sein als der Renderer. **`system`** ist
  ausgeschlossen, weil der Body der System-Prompt ist (S2); es steht deshalb
  **nicht** in der erlaubten Menge (N5).
- **AC-5** *(Provenance, genau eine Zeile, PR-2)* Given dieselben Dateien, When
  der Body gelesen wird, Then gilt **für jede**:
  (a) **genau eine** Zeile beginnt mit `<!-- agent-meta-provenance:`
  (F1/N1-Regressionspin);
  (b) diese Zeile endet mit `-->` und enthält `version=` **und**
  `generated-from=` **und** — sofern das Template den Key trägt — `hint=`
  und/oder `based-on=`;
  (c) `prompt_mode=` genau bei den Rollen mit Template-Key (V0: 45/58,
  dynamisch abgeleitet);
  (d) die Zeile steht vor der ersten Body-Zeile.
- **AC-6** *(v1 byte-frozen, PR-2)* Given ein Fixture-Render mit
  `surface-version: v1` für eine Rolle mit `version`/`prompt_mode`, When gegen
  den Basis-Commit verglichen, Then **byte-identisch**.
- **AC-7** *(Kanal-Umfang, PR-1/PR-2)* Given der Branch, When `git diff` gegen
  den Basis-Commit geprüft wird, Then sind in `scripts/lib` **genau** diese
  Stellen geändert: `providers._apply_surface_aux_selection` und der
  Kommentar-Anhänge-Guard in `_transform_frontmatter_for_opencode_v2` —
  **`scripts/lib/frontmatter.py` ist byte-gleich**, und
  `resolve_frontmatter_strip_fields` ist byte-gleich *(Rev 1.1 verlangte
  „Builder byte-gleich"; das ist nach F1/N1 durch den Guard ersetzt.)*
- **AC-8** *(`--validate`, PR-2)* Given der Branch, When
  `python3 scripts/sync.py --validate` läuft, Then Exit 0 mit **0**
  `foreign-frontmatter-key`- und **0** `frontmatter.*`-Findings; die
  `hooks.unknown-tool-name`-Zahl ist unverändert.
- **AC-9** *(Allowlists unverändert, PR-2)* Given die Registry, When
  `validate-allowed-keys` (23) und `allowed-fields` (16) gegen den Basis-Commit
  verglichen werden, Then byte-gleich; die Render-Menge ist Teilmenge beider.
- **AC-10** *(Rebaseline-Delta, getrackte Pfade, PR-2)* Given der Branch, When
  `python3 scripts/sync.py --check` läuft, Then Exit 0; und
  `git diff --name-only` enthält **ausschließlich**: die authored Dateien,
  `.meta-config/generated-file-hashes.json`,
  `tests/fixtures/topology-golden/*.opencode.md` (2),
  `tests/test_orchestrator_topology_effective_flags.py`,
  `tests/test_orchestrator_topology_docs.py`,
  `.meta-config/rebaseline-log.jsonl`, `CHANGELOG.md`. **Nicht** enthalten:
  `.opencode/**` (gitignored, E26), `tests/fixtures/ac01-baseline/hashes.json`
  und `.meta-config/context-hashes.json` (ac01 rendert v1, E27),
  `.claude/**`, `.gemini/**`, `standalone/**`, `.mammouth/**`.
- **AC-11** *(ac01-Negativ-Pin, PR-2)* Given der Branch, When
  `pytest -q tests/test_ac01_render_identity.py` und
  `tests/test_opencode_v2_surface.py::test_fixture_tree_digests_consistent`
  laufen, Then grün **ohne** Rebaseline.
- **AC-12** *(Byte-Contract, PR-2)* Given der Branch, When
  `pytest -q tests/test_opencode_dispatch_form_1344.py` läuft, Then grün.
- **AC-13** *(Shape-Pins, PR-2)* Given der Branch, When
  `pytest -q tests/test_opencode_v2_surface.py
  tests/test_opencode_v2_frontmatter_shape.py tests/test_surface_version_selection.py`
  läuft, Then grün; AC-D1 (`:3984-4018`) listet die fünf Metadaten-Keys.
- **AC-14** *(Topology-Goldens, PR-2)* Given der Branch, When
  `pytest -q tests/test_orchestrator_topology_docs.py
  tests/test_orchestrator_topology_effective_flags.py` läuft, Then grün — beide
  `*.opencode.md`-Goldens sind neu gepinnt, `_body_diff` maskiert die
  Provenance-Pins (N2), `_VOLATILE_FRONTMATTER_KEYS` ist **unverändert** (N3).
- **AC-15** *(Reader: Provenance + External Skill, PR-2)* Given dieselben
  Renders, When `_agent_has_provenance` **und** — für einen
  External-Skill-Wrapper — `_agent_provenance_is_external_skill` aufgerufen
  werden, Then `True` für alle (Vorbild
  `tests/test_gemini_provenance_readers.py:87-100`).
- **AC-16** *(keep gewinnt, PR-1)* Given ein Fixture mit
  `provider-options.Opencode.frontmatter-keep-fields: [version]` **und**
  `surface-version: v2`, When gerendert wird, Then steht `version:` im
  Frontmatter und **nicht** im Kommentar (`providers.py:1421-1428`).
- **AC-17** *(Schema-Pflicht, PR-1)* Given der Branch, When
  `python3 scripts/sync.py --validate` **ohne** die IC-3-Deklaration läuft,
  Then Exit ≠ 0 mit einem `unknown key`-Finding auf
  `agent-transform.surface-provenance-strip-fields`; **mit** Deklaration Exit 0
  (E24 — die Deklaration ist Pflicht, nicht Doku).
- **AC-18** *(Konsumenten-v1-Regression, PR-2)* Given ein Fixture-Projekt mit
  `surface-version: v1` **ohne** Projekt-Overrides, When `sync --init` +
  `--validate` laufen, Then Exit 0 und `version`/`prompt_mode` stehen unverändert
  im Frontmatter (kein Surface-Leak).
- **AC-19** *(Projekt-getriebener Strip bleibt einfach, **nur v2**, PR-2)* Given
  ein Fixture mit `surface-version: v2` **und**
  `provider-options.Opencode.frontmatter-strip-fields:
  [version, prompt_mode, generated-from]` (heutiger Projekt-Fall,
  `tests/test_agents_frontmatter.py:161-182`), When gerendert wird, Then enthält
  der Body **genau eine** Provenance-Zeile — der Dedup heilt den vorbestehenden
  Doppelkommentar (Problem-Abschnitt). **Surface-Pin ist Pflicht:** auf v1 greift
  der Guard nicht (der v1-Builder `provider_transform.py:1200-1216` hat denselben
  Doppelkommentar-Pfad und bleibt byte-frozen, E13); das v1-Verhalten ist
  ausdrücklich als *unverändert* — inklusive Doppelkommentar — zu dokumentieren.
- **AC-20** *(Doku, PR-2)* Given der Branch, When die Doku geprüft wird, Then
  existiert `docs/adr/0008-opencode-v2-frontmatter-provenance.md` (Accepted,
  Bezug #1464, Kanäle wie ADR 0004) und
  `docs/providers/multi-provider.md` nennt den neuen surface-scoped Kanal.
- **AC-21** *(Migrationshinweis, PR-2)* Given der Branch, When `CHANGELOG.md`
  geprüft wird, Then nennt der Eintrag die fünf entfernten Keys, den neuen
  Fundort (Provenance-Kommentar) und „v1-Konsumenten sind nicht betroffen".

## Dateiliste

**Authored (7):**

1. `config/ai-providers.yaml` — `surface-provenance-strip-fields` (IC-1).
2. `scripts/lib/providers.py` — `_apply_surface_aux_selection` (IC-2a, ~10 Z.).
3. `scripts/lib/provider_transform.py` — Dedup-Guard + `_has_provenance_comment`
   (IC-2b, ~8 Z.).
4. `schemas/provider-entry.schema.json` — Pflicht-Deklaration (IC-3).
5. `tests/test_surface_version_selection.py` — AC-1/2/3/16/17.
6. `tests/test_opencode_v2_surface.py` — AC-D1-Liste, Shape-Pins.
7. `tests/test_opencode_v2_frontmatter_shape.py` — neu, AC-4/5/6/15/19.

**Angepasst (5):** `tests/test_opencode_dispatch_form_1344.py`,
`tests/test_orchestrator_topology_effective_flags.py`,
`tests/test_orchestrator_topology_docs.py` (N2),
`tests/test_agents_frontmatter.py` (AC-19: „genau eine Kommentarzeile" statt nur
„enthält einen Kommentar", `:161-182`), `CHANGELOG.md`.

**Rebaseline (4):** `tests/fixtures/topology-golden/*.opencode.md` (2),
`.meta-config/generated-file-hashes.json`, `.meta-config/rebaseline-log.jsonl`.

**Doku (2, N7):** `docs/adr/0008-opencode-v2-frontmatter-provenance.md` (neu),
`docs/providers/multi-provider.md`.

**Gesamt getrackt: 18 Dateien.** Die 58 `.opencode/agents/*.md` sind
**gitignored** (E26) und zählen nicht; der PR zeigt sie nur über
`generated-file-hashes.json` (E23).

**Klassifikation:** **L (9–20 Dateien)** — 18 getrackte Dateien, **ein**
Subsystem (Provider-Registry-Auflösung + ein Builder-Guard), **keine**
öffentliche Schnittstelle, **kein** Schema-/Datenmodell-Bruch, v1 unverändert.
L mit Review-Loop; die XL-Herleitung aus Rev 1.0 zählte untrackte Artefakte.

## Risiken

- **R1 — Shape-Pin blockiert künftige Keys (gewollt).** Fix-Hinweis im Test
  nennt S1 und `validate-allowed-keys`.
- **R2 — Rebaseline-Drift.** Ein Hash-Store (`rebaseline.py:179-180` deckt ihn
  ab) plus **zwei** Goldens und ihre zwei Testdateien als Hand-Pins → AC-10/AC-14.
- **R3 — Surface-Leak.** Wird die Map auch für v1 aufgelöst, bricht die
  Freeze-Zusage (E13). Mitigation: AC-3, AC-6, AC-18.
- **R4 — Reihenfolge-Falle im Resolver.** `_apply_surface_aux_selection` hat
  einen `continue`-Guard auf `model-patterns` (`providers.py:236-237`);
  Einschub davor ist Pflicht, AC-2 prüft die Wirkung.
- **R5 — Doku-Lücke.** S1/S2 schweigen über nicht als V1 deklarierte Fremd-Keys.
  Ein Konsument, der `version:` im OpenCode-Frontmatter las, verliert den Key —
  dokumentierte Grenze (AC-21).
- **R6 — Reader-Pfade.** Der `foreign-frontmatter-key`-Check scannt **Renders**;
  die fünf Keys bleiben in der 23er-Allowlist → 0 Findings. Die
  *Template*-Checks scannen nur `agents/` (E19), wo `version` bleibt.
- **R7 — `prompt_mode`-Einordnung.** Nicht in S1/S2; die Zuordnung ist eine
  Interpretation aus dem Repo-Code (E4). ADR-2.
- **R8 — Mehrzeilige Werte.** Zwei Templates tragen `hint: |`
  (`agents/1-generic/se-developer.md:5`,
  `agents/1-generic/se-junior-developer.md:5`). Unter Rev 1.2 entsteht der
  Kommentar primär in `frontmatter.py:296-298` (`f"{k}={v}"`); der
  Sonderfall-Formatter `provider_transform.py:1362` ist nur noch sekundär. Ein
  Block-Skalar ergäbe einen **mehrzeiligen** Kommentar und bräche AC-5(b) („endet
  mit `-->`"), nicht AC-5(a) (nur die erste Zeile trägt das Präfix).
  **Zusatzrisiko:** die Folgezeilen sind für `_is_provenance_comment`
  (`consistency/active_set_refs.py:295-299`) kein Kommentar mehr und würden als
  Body-Text gescannt (Dangling-Mention). Beide Rollen sind heute **nicht** im
  aktiven Set (`.meta-config/project.yaml:95-154` listet
  `se-component-requirements`, nicht `se-developer`/`se-junior-developer`;
  0 Treffer unter `.opencode/agents/`). Bei Aktivierung ist der
  Whitespace-Kollaps im Formatter Pflicht, nicht optional.
- **R9 — Zwei-Konsumenten-Schnittstelle.** Jeder neue Strip-Key ist ein
  Doppelkommentar-Risiko, solange beide Konsumenten ihn sehen — genau deshalb
  ist der Guard die Lösung und nicht ein zweiter Kanal (F1/N1). AC-5(a) und
  AC-19 pinnen beide Fälle.

## Offene Fragen (je genau ein Default)

- **Q1 — Kanalname `surface-provenance-strip-fields`?**
  *Default:* **ja** — benennt den Effekt und vermeidet die Verwechslung mit dem
  harten `agent-transform.strip-fields` (`:391-398`). Trade-off: längerer Name.
- **Q2 — Claude im selben Change?**
  *Default:* **nein** (ADR-5). S3 garantiert „ignored without error". Trade-off:
  zwei Metadaten-Strategien, dokumentiert.
- **Q3 — Dedup als Guard im Builder (Default) oder als `quiet_fields`-Threading?**
  *Default:* **Guard** (IC-2b). Er braucht **keinen** neuen Parameter (E31 bleibt
  unberührt), heilt zusätzlich den vorbestehenden Projekt-Fall (AC-19) und lässt
  `frontmatter.py` byte-gleich. Trade-off: `quiet_fields` wäre expliziter, müsste
  aber durch zwei Signaturen gereicht werden und würde den Projekt-Fall nicht
  heilen.

## Freigabe

**Nutzer-Entscheidung 2026-12-05 — APPROVED mit Defaults:**

| Frage | Entscheidung | Konsequenz im Plan |
|---|---|---|
| **Q1** Kanalname | **`surface-provenance-strip-fields`** | Registry-Key und Schema-Deklaration (IC-1/IC-3) exakt so benennen |
| **Q2** Claude | **unverändert** | Kein Claude-Render, kein Claude-Hash-Delta; ADR-5 bleibt gültig |
| **Q3** Dedup | **Guard im v2-Builder** | Kein `quiet_fields`-Threading, kein neuer Parameter an `_apply_agent_transform`; `frontmatter.py` bleibt byte-gleich (IC-2b, AC-7) |

**Bindende Auflagen aus der Nachverifikation:** AC-19 wird **nur** auf
`surface-version: v2` geprüft; das v1-Verhalten (Doppelkommentar bleibt,
byte-frozen) ist im Test als Negativ-Aussage zu dokumentieren. Der R8-Fall
(`hint: |`, Block-Skalar) ist abzudecken: der Shape-Test muss einen
mehrzeiligen `hint` als **Fehler** erkennen, nicht still durchlassen.

## ADRs

| ADR | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **ADR-1** | #1464 | Strip **surface-scoped** über eine Registry-Map | v1-Freeze beweisbar (AC-3/6/18); ein neuer Config-Key + Pflicht-Deklaration |
| **ADR-2** | #1464 | `prompt_mode` ist **agent-meta-Metadatum** | Doku-konform; #1429-Kommentar wird in der Sache korrigiert |
| **ADR-3** | #1464 (Rev 1.2) | Die Map wird in **das Laufzeit-`strip_fields` beider Konsumenten** aufgelöst; die Doppelzeile verhindert ein **Guard im v2-Builder** | Kein neuer Parameter, `frontmatter.py` byte-gleich; AC-5(a)/AC-7/AC-19 pinnen es |
| **ADR-4** | #1464 | V2-Shape **pinnen, nicht bauen**; Test deckt `prompt`/`disable`/`subagent` | Kleiner Diff, Regressionsschutz |
| **ADR-5** | #1464 | **Claude bleibt außen vor** (Q2) | Dokumentierter Zustand statt doppeltem Diff |
| **ADR-6** | #1464 | Rebaseline zählt nur **getrackte** Pfade; `.opencode/**` ist gitignored | Ehrliche Klassifikation (L), Hash-Store als einziger Render-Zeuge |

## V0 — Preflight (vor dem ersten Commit)

1. `git rev-parse HEAD` + `git status --short`; parallele Welle #1461 darf keine
   der 17 Dateien halten (sonst Branch neu aufsetzen).
2. `python3 scripts/sync.py --validate` → Exit 0, Zahlen wörtlich (AC-8).
3. `python3 scripts/sync.py --check` → Summary-Zeile wörtlich (AC-10).
4. Render-Union messen: **genau** `name`, `description`, `mode`, `permissions`,
   `version` (58), `generated-from` (58), `prompt_mode` (45). **Ausdrücklich**
   feststellen, mit welcher `surface-version` die ac01-Matrix rendert
   (Erwartung v1, E27) — das entscheidet AC-10/AC-11.
5. `load_providers_config` prüfen: `frontmatter-mechanism ==
   "opencode-native-v2"`, `frontmatter_strip_fields` **nicht** gesetzt,
   `surface-provenance-strip-fields` **nicht** vorhanden (Pre-Change).
6. S1/S2 erneut abrufen, 11 V2-Felder gegen AC-4 abgleichen; Drift in den
   PR-Body.
7. `--validate` mit **entfernter** IC-3-Deklaration laufen lassen und den
   `unknown key`-Fehler wörtlich notieren (Beleg für AC-17).
8. `grep -c 'agent-meta-provenance' .opencode/agents/*.md` → heute **0**
   (Gegenprobe für AC-5).
9. Beide `topology-golden/*.opencode.md` prüfen: Metadaten im Frontmatter, eines
   pinnt 8.11.1 (E28) — sonst AC-14 anders formulieren.

## Trace-Anker

`spec-id: SPEC-opencode-v2-frontmatter-2026-12-05`

Plan-Referenz (reiner Pfad):
`**Spec:** docs/specs/2026-12-05-opencode-v2-frontmatter-spec.md`
(Validator prüft `(project_root / ref).exists()`, `spec_plan.py:409-431`).

## PR-Split

| PR | Inhalt | Getrackte Dateien | ACs | Klasse | Render-Effekt |
|---|---|---|---|---|---|
| **PR-1** | Kanal **einführen, nicht aktivieren**: IC-1 mit `v2: []`, IC-2a-Gerüst, IC-2b-Guard, IC-3 | 5 (`config/ai-providers.yaml`, `providers.py`, `provider_transform.py`, Schema, `test_surface_version_selection.py`) | AC-1*, 2, 3, 7, 16, 17 | **M** | **keiner** (`--check` byte-identical) |
| **PR-2** | **Aktivieren + Rebaseline**: fünf Keys, IC-4/IC-5, Shape-Test, Goldens, Hash-Store, ADR/Doku, CHANGELOG | 14 (Rest) | AC-1 (verschärft), 4–6, 8–15, 18–21 | **L** | Renders + Goldens + Hash-Store |

\* AC-1 wird in PR-1 als „Key existiert, Liste leer" geprüft und in PR-2 auf die
fünf Keys verschärft. `config/ai-providers.yaml` erscheint in beiden PRs
(verschiedene Zeilen) — Split-Punkt, keine Doppelzählung derselben Änderung.

PR-1 ist reviewbar wie #1429 („byte-identischer Default-Output"), PR-2 ist der
mechanische, durch `scripts/rebaseline.py` plus Hand-Pins erzwungene Teil.
