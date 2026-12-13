# Projekt-eigene Rules/Konventionen (#1349) — Spec

> Status: APPROVED (2026-12-11)
> Rev.: 2 (2026-12-11) · Freigabe durch User (main_chat), 2026-12-11
> Issue: #1349
> spec-id: SPEC-project-owned-rules-2026-12-11
> Basis: Arbeits-Checkout 2026-12-11 (Zeilenangaben in diesem Checkout verifiziert)
> Klassifikation: **L / Bounded mit Review-Loop** (§4)
> Verwandt: #1113 (Ask-User-Tool), #1514 (Codex-32-KiB-Cap), `docs/guides/features/rules.md`
> Ablage: `docs/specs/2026-12-11-project-rules-1349-spec.md` (matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:75`)
> Pflichtsektionen: `REQUIRED_SPEC_SECTIONS` (`scripts/lib/consistency/spec_plan.py:39-43`) prüft per Substring. Die geforderten H2s stehen wörtlich; die numerierten Unterabschnitte (§1.3, §4, §6.3) bleiben für Querverweise erhalten.

## Problem

### 1.1 Problem

Projekt-eigene Rules haben heute keinen offiziellen, provider-neutralen und
sync-verwalteten Ort:

- Die Doku erklärt `.claude/rules/` zum Projekt-Ort und zugleich „nie von sync.py
  berührt" (`docs/guides/features/rules.md:29-37`, `:117-130`). Das ist Claude-spezifisch
  und umgeht jeden Managed-Artifact-Vertrag.
- Der `rules:`-Block in `project.yaml` ist heute nur ein Options-Override für
  Framework-Rules (`scripts/lib/rules.py:88-122`); er kann keine eigene Rule
  deklarieren. Das Schema modelliert `rules` überhaupt nicht.
- `collect_rule_sources` liest nur `0-external`, `1-generic` und `2-platform`
  (`rules.py:192-237`). Eine Projekt-Rule erreicht damit weder den embedded Managed
  Block noch native Rules-Verzeichnisse oder Skill-Kanäle als deklarierter Artefakt.
- Es gibt keine Pfadvalidierung, keine Namenskollisionsprüfung und keinen
  `gitignore.keep`-Schutz für ein Projekt-Rule-Verzeichnis.
- Ein Handedit am Managed Block oder eine Datei in `.claude/rules/` wird beim nächsten
  Provider-Wechsel nicht mitgenommen und kann still verloren gehen.

## Ziel

### 1.2 Ziel

Eine deklarative, provider-agnostische Projekt-Rule-Quelle mit einem einzigen
Managed-Artifact-Pfad:

1. `project.yaml: rules:` unterstützt **inline** `text:` und **dateibasiert**
   `source:`/`path:`.
2. `sync.py` rendert den Inhalt als Managed Artifact und speist ihn in **alle**
   Provider-Kanäle ein (embedded, native rules dir, skills).
3. Das Schema validiert Form, Pfad und Namen; ungültige Deklarationen sind harte Fehler.
4. Das Projekt-Rule-Verzeichnis wird automatisch in `gitignore.keep` aufgenommen,
   sobald eine Projekt-Rule deklariert ist.
5. Zwei aufeinanderfolgende Syncs erhalten den Inhalt (idempotent, kein Datenverlust).

## Nicht-Ziele

### 1.3 Nicht-Ziele

- Keine Änderung an `0-external`/`1-generic`/`2-platform`-Inhalten oder deren
  Override-Priorität.
- Kein Handedit am Managed Block; kein Schreiben in `.claude/rules/` als Quelle.
- Keine neue Agenten-Rolle und kein neues Tool.
- Keine Admin-UI für Projekt-Rules.
- Kein provider-spezifisches `skip` für Projekt-Rules in v1 (dokumentierte Grenze; die
  bestehenden Provider-Kanäle entscheiden über die Ausgabeform).
- Keine Override-Semantik gegen Framework-Rules: gleicher Name ist ein Fehler, kein
  stilles Überschreiben.

## 2. Bestandsaufnahme (verifiziert)

| # | Fakt | Beleg |
|---|---|---|
| E1 | `rules`-Override hat Vorrang vor dem Preset, aber nur als Options-Objekt | `scripts/lib/rules.py:88-122`; `config/rules-presets.yaml:1-4` |
| E2 | Quellen sind ausschließlich 0-external/1-generic/2-platform | `rules.py:192-237` |
| E3 | Native Rules haben einen Managed Index und Stale-Cleanup | `rules.py:773-996` (Index `:836-851`, Cleanup `:968-978`) |
| E4 | Nicht-embedded Rules laufen über den Skill-Kanal | `rules.py:688-770`; `rule_opts_lazy_channel:429-439` |
| E5 | Der Managed Block iteriert über dieselben Quellen | `scripts/lib/context.py:2962-3089` (Schleife `:3019-3089`) |
| E6 | `gitignore.keep` ist für projekt-eigene Pfade unter ignorierten Provider-Roots gedacht | `scripts/lib/gitignore.py:166-220`, `:325-341` |
| E7 | Es gibt bereits einen In-Memory-Keep-Injektor als Muster | `gitignore.py:239-250` (`with_agent_memory_keep`) |
| E8 | Das Schema hat keine `rules`-Property | `git grep '"rules"' config/project-config.schema.json` → 0 Treffer |
| E9 | Die Doku nennt `.claude/rules/` als Projekt-Ort | `docs/guides/features/rules.md:29-37`, `:117-130` |
| E10 | Der Admin-Server kennt einen Projekt-Override unter `rules/3-project/` (Legacy) | `scripts/admin-server.py:4677`, `:6964` |
| E11 | `extension_dir` ist provider-spezifisch | `config/ai-providers.yaml:123`, `:397`, `:572`, … |
| E12 | Generierte `rules_dir`s werden ggf. per `gitignore.generated` ignoriert | `gitignore.py:352-365` |

## 3. Ablage-Entscheidung (warum `.claude/3-project/rules/`)

**D4 wörtlich (§5):** „Projekt-Rule-Verzeichnis wird automatisch in `gitignore.keep`
eingetragen, sobald eine Projekt-Rule deklariert wird."

Was D4 für den Ort ableitbar erzwingt, ist genau eines: **Der Pfad muss committbar
sein** (Projektinhalt, versioniert, nicht ignoriert). `gitignore.keep` ist das Mittel
dafür und wirkt nur für Pfade unter einem **ignorierten Provider-Root**
(`gitignore.py:208-220`, `:325-341`). `rules/3-project/` ist kein Provider-Root und
heute nicht ignoriert; `keep` wäre dort wirkungslos. Das ist ein Nachteil von Option A,
aber **nicht der Grund** für die Wahl von B: B liegt im bestehenden Projekt-Layer
`3-project`, ist kein Render-Ziel und wird für alle Provider gerendert. D4 ist die
Absicherung für den Fall `ignore-provider-dirs: true` (`.claude/` wird ignoriert),
nicht die Begründung für den Ort.

| Option | Vorteile | Nachteile | Verdict |
|---|---|---|---|
| **A: `rules/3-project/`** (Projektwurzel) | Passt zum Schichtenmodell; vollständig provider-neutral | Kein Provider-Root: D4-`keep` ist wirkungslos, wenn ein Provider-Root ignoriert wird; Admin-Server kennt den Pfad nur als Legacy (E10); kein Projekt-Layer-Bezug | verworfen |
| **B: `.claude/3-project/rules/`** (Projekt-Layer) | Liegt im bestehenden Projekt-Layer (`3-project`); kein Render-Ziel und kein `.claude/rules/`; `keep` kann den Pfad re-includieren, wenn `.claude/` ignoriert wird; Inhalt wird für alle Provider gerendert | Physischer Host ist der historische Projekt-Layer unter `.claude/`; andere Provider haben eigene `3-project`-Verzeichnisse (E11); der Admin-Server kennt heute nur `rules/3-project/` (E10) → Legacy-Ablösung nötig (OQ-3) | **gewählt** |
| **C: `.meta-config/rules/`** | Config-owned, provider-neutral | Kein Rules-Layer, kein `keep`-Bezug, vermischt Config mit Inhalten | verworfen |

**Entscheidung B** mit der logischen Bezeichnung „Projekt-Rule-Layer (3-project)" und dem
kanonischen Pfad `PROJECT_RULES_DIR = ".claude/3-project/rules"` (§6.5). Das Verzeichnis
ist **kein Claude-Render-Kanal**: `sync.py` liest es provider-neutral und schreibt die
Inhalte in die Kanäle jedes aktiven Providers. Weil B unter dem potenziell ignorierten
`.claude/`-Root liegt, ist der `keep`-Eintrag aus D4 hier wirksam.

## 4. Klassifikation (F7)

| Kriterium | Befund |
|---|---|
| Dateizahl | ~16–20: `rules.py`, `config.py`, `gitignore.py`, Schema, `project.yaml`-Beispiel, Doku, Tests, Golden-Rebaselines |
| Contract | ja: neue `rules:`-Eingabeform, neue Quelle im Rules-Layer, Managed-Artifact-Vertrag |
| Subsysteme | drei: Config/Schema, Rules-Sync, Gitignore |

**Entscheidung: L / Bounded mit Review-Loop.** Die Änderung ist additiv, bricht keinen
bestehenden Rule-Namen und hält die bestehende Options-Präzedenz. Kein Datenmodell und
keine öffentliche API im engeren Sinn; die Mehr-Subsystem-Berührung ist über einen
einzigen deklarativen Eingang verbunden. `concept-driven-dev` mit Review-Loop ist
angemessen.

## 5. Entscheidungen (User, verbindlich)

| # | Entscheidung |
|---|---|
| D1 | **Offizieller Pfad:** neue provider-agnostische, sync-verwaltete Projekt-Quelle — nicht `.claude/rules/`, kein Handedit am Managed Block, nicht upstream-only. |
| D2 | **Inhalt als Managed Artifact:** `sync.py` rendert den Inhalt und erreicht alle Provider-Kanäle (embedded, native-rules-dir, skills); zwei Syncs müssen den Inhalt erhalten. |
| D3 | **`project.yaml: rules:`** unterstützt inline `text:` **und** `source:`/`path:`; Schema mit `additionalProperties: false` und Pfadvalidierung; Präzedenz zu `rules-preset`; Interaktion mit `embed`/`channel`/`alwaysApply`; Namenskollisionen. |
| D4 | **Projekt-Rule-Verzeichnis** wird automatisch in `gitignore.keep` eingetragen, sobald eine Projekt-Rule deklariert wird. |
| D5 | **Schema-Mindeständerung:** `rules:`-Property mit Beschreibung; Validierungsfehler bei nicht erfüllbarem Rule-Namen; Doku-Abschnitt „Project-owned rules". |
| D6 | Konstanten: `.agent-meta/` ist Submodule (nie beschreiben); `.claude/rules/` ist Claude-only. |

## Interface Contracts

### 6.1 IC-1 — `project.yaml: rules:` Eingabeform

Ein Eintrag im `rules`-Map ist **entweder** ein bestehendes Options-Objekt **oder** eine
Projekt-Rule-Deklaration:

```yaml
rules:
  # A) bestehendes Options-Override bleibt unverändert
  sync-interface:
    channel: skill

  # B) Projekt-Rule inline
  house-style:
    text: |
      Jede öffentliche Funktion bekommt einen Docstring.

  # C) Projekt-Rule aus Datei
  api-conventions:
    source: docs/team/api-conventions.md

  # D) Alias für C
  legacy-note:
    path: docs/team/legacy-note.md
    embed: false
```

Regeln:

- Ein Eintrag mit `text`, `source` oder `path` ist eine Projekt-Rule; genau **einer**
  dieser drei Keys ist erlaubt. `source` und `path` sind Synonyme (`source` ist der
  bevorzugte Name, `path` bleibt für UI/Kompatibilität).
- Erlaubte Zusatz-Keys einer Projekt-Rule: `description`, `channel`, `embed`,
  `alwaysApply`. Jeder andere Key ist ein Schema-Fehler (`additionalProperties: false`).
- Ein Options-Override hat keinen dieser drei Content-Keys. Die Options-Semantik
  (`channel`, `embed`, `alwaysApply`, `skill-description`, Provider-Keys) bleibt
  unverändert.
- Der Map-Key ist der Rule-Name und der Output-Stem.
- **Namensregeln gelten nur für Deklarationen** (F-10): Ein Eintrag ist genau dann eine
  Deklaration, wenn sein Wert ein Mapping mit mindestens einem von `text`/`source`/`path`
  ist. Options-Overrides wie `mcp-<server>: {channel: skill}` oder
  `speech-mode: {alwaysApply: true}` bleiben unverändert akzeptiert; die
  Namens-/Reserved-Prefix-Regeln aus §6.3 Nr. 1 gelten für sie nicht.
- `rule: null` bleibt eine gültige Legacy-Optionsangabe und wird wie `{}` behandelt
  (`resolve_rules`, `rules.py:118`; F-25).

### 6.2 IC-2 — Schema (`config/project-config.schema.json`)

Minimum (D5):

```json
"rules": {
  "type": "object",
  "description": "Rule options and project-owned rules keyed by rule name. An entry with text/source/path declares a project rule rendered as a managed artifact into every provider channel; any other entry overrides options of an existing rule (project > rules-preset > default).",
  "propertyNames": {"pattern": "^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$"},
  "additionalProperties": {
    "oneOf": [
      {"type": "null"},
      {"$ref": "#/$defs/ruleOptionsLegacy"},
      {"$ref": "#/$defs/projectRule"}
    ]
  }
}
```

- `projectRule`: `type: object`, `additionalProperties: false`, Properties
  `text` (string, `minLength: 1`), `source` (string, Pfad-Muster), `path` (dasselbe
  Muster), `description` (string), `channel` (`enum: [rule, skill]`), `embed` (boolean),
  `alwaysApply` (boolean); `oneOf: [{required: [text]}, {required: [source]},
  {required: [path]}]`. Ein zusätzliches `not` ist **nicht** nötig: `oneOf` mit drei
  `required`-Subschemas schließt „mehr als einer gesetzt" bereits aus (F-27).
- `ruleOptionsLegacy`: das heutige Options-Objekt (offen für Provider-Keys,
  `additionalProperties: true`) mit
  `not: {anyOf: [{required: [text]}, {required: [source]}, {required: [path]}]}`.
  Dieses `not` bleibt: ohne es würde ein `{text: ...}`-Objekt beide Zweige treffen und
  das äußere `oneOf` würde rot.
- `null` ist als Legacy-Option ausdrücklich erlaubt (`{"type": "null"}` im äußeren
  `oneOf`, F-25).
- **`propertyNames` bewusst permissiv** (F-18): Das Schema kann Deklaration und
  Options-Override nicht unterscheiden; ein striktes Muster würde bestehende Overrides
  (`mcp-<server>`, Skill-IDs, Provider-Keys) treffen. Die strikte Namensregel
  `^[a-z0-9][a-z0-9._-]{0,63}$` erzwingt ausschließlich der semantische Validator
  (§6.3) für Deklarationen. Kompatibilität der heutigen Stems: die lokalen Overrides
  `threat-model-4-questions`, `security-paved-roads`
  (`.meta-config/project.yaml:377-386`), `mcp-playwright`,
  `mcp-repowise-reqogniloom`, `tool-*`, Framework-Stems wie `speech-mode` und
  `branch-guard` matchen alle `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$`.
- **Pfad-Muster** (F-17), konkret:
  `^(?!/)(?!.*//)(?!.*\\)(?!.*(?:^|/)\.{1,2}/).+\.md$`
  — relativ (kein führendes `/`), kein `//`, kein `\`, kein Segment `.` oder `..`,
  endet auf `.md`. Existenz, Symlink-Containment und Lesbarkeit prüft der
  Python-Validator (Schema kann kein Dateisystem).
- Das Schema beschreibt die Form; semantische Fehler (§6.3) sind harte Sync-Fehler.

### 6.3 IC-3 — Semantischer Validator (`scripts/lib/rules.py`)

Neue Funktion, aufgerufen in der Config-Validierung vor jedem Sync-Write:

```python
def validate_project_rules(
    config: dict,
    project_root: Path,
    agent_meta_root: Path,
    *,
    active_set: set[str] | None = None,
    provider_config: dict | None = None,
) -> list[str]:
    """Return hard-error messages for project rule declarations (empty = valid)."""
```

**Kontextauflösung im Validator (F-05):**

- `agent_meta_root` ist explizit, weil es aus `config`/`project_root` nicht ableitbar ist.
- `provider_config`: die aufgelöste Provider-Config (`ai-providers.yaml` +
  `provider-capabilities.yaml`); `None` lädt denselben Stand wie `sync.py`.
- `active_set`: aktive Provider; `None` = alle aktiven Provider aus `config`.
- **`skills_dir`-Werte:** alle aufgelösten `skills_dir`-Pfade **aller aktiven Provider**
  plus shared Verzeichnisse, dedupliziert nach aufgelöstem Projekt-relativem Pfad
  (analog `resolve_skills_targets`, `shared_skills.py`). Beispiel Claude
  `.claude/skills` (`ai-providers.yaml:120`), Opencode `.opencode/skills` (`:569`),
  Continue `.continue/skills` (`:767`), ein shared Verzeichnis nur einmal.
- **Framework-Namespace:** Output-Stems aus
  `collect_rule_sources(agent_meta_root, platforms, config=config, project_root=project_root)`
  (voller Namespace inkl. gestripptem `2-platform`-Präfix), plus aktive
  `mcp-<server>` (Registry), `tool-<name>` (External-Tools-Registry) und externe
  Skill-IDs.

Fehlerfälle (jeweils harter Fehler, Exit ungleich 0, keine teilweisen Writes):

1. **Name ungültig (nur Deklarationen):** nicht `^[a-z0-9][a-z0-9._-]{0,63}$`,
   führendes `_`, reservierter Präfix `mcp-`/`tool-`, oder Name `speech-mode`.
   Options-Overrides sind ausgenommen (§6.1, F-10).
2. **Namenskollision:** gleicher Stem wie eine Framework-Rule aus dem vollen
   Namespace, wie eine aktive MCP-Server-Rule (`mcp-<server>`), eine aktive
   External-Tool-Rule (`tool-<name>`) oder eine aktive externe Skill-ID in einem der
   gemergten `skills_dir`-Verzeichnisse.
3. **Doppelte Quelle:** derselbe Name aus Deklaration und vorhandener, nicht
   verwalteter Datei im Projekt-Rule-Verzeichnis. **Loader-Grenze (F-02):**
   `yaml_safe_load` (`yaml_cache.py:64-74`) nutzt ein normales `yaml.load` mit
   SafeLoader und erkennt **keine** doppelten YAML-Keys; zwei gleiche Keys in
   `project.yaml` kollabieren still auf den letzten Wert. „Zwei Deklarationen mit
   gleichem Namen" ist daher ohne Loader-Änderung nicht durchsetzbar (OQ-2).
4. **Pfad ungültig:** `source`/`path` ist absolut, verlässt nach `Path.resolve()` die
   Projektwurzel (Symlink-Escape), existiert nicht, ist kein reguläres `.md`-File, ist
   nicht UTF-8 lesbar oder überschreitet `MAX_PROJECT_RULE_BYTES`. Dasselbe Limit gilt
   für `text:` (UTF-8-Bytes), F-12.
5. **Selbstreferenz:** `source`/`path` liegt im Projekt-Rule-Verzeichnis (§6.4).
6. **Unbefriedigbarer Options-Eintrag (F-07):** Ein Options-Only-Eintrag, dessen Name
   weder im Framework-Namespace noch in aktiven MCP-/Tool-/Skill-IDs vorkommt, erzeugt
   eine **WARNUNG** mit Migrationshinweis („declare it with text/source/path or remove
   it") statt eines stillen No-ops. `--validate` berichtet sie; ein normaler Sync loggt
   sie. Kein harter Fehler in v1 (kein Bestandsbruch).

Die Meldung nennt immer Rule-Name und Pfad („project-rule 'house-style': source path
'docs/x.md' escapes project root"). Wie die übrigen Validatoren: `--validate` berichtet
alle Fehler gesammelt; ein normaler Sync bricht bei den Fehlerfällen 1–5 vor dem ersten
Write ab. Fehlerfall 6 ist eine Warnung und bricht nicht ab.

`MAX_PROJECT_RULE_BYTES = 32 * 1024` (F-12): Codex liest das Always-on-Dokument nur bis
`project_doc_max_bytes` = 32 KiB (#1514); eine einzelne Projekt-Rule darf diesen Deckel
nicht allein ausschöpfen und bleibt deshalb bei 32 KiB als harter Obergrenze (nicht
Zielgröße). Kleinere Provider-Caps (Gemini 12000 Zeichen, Copilot 4000 Zeichen,
`provider-capabilities.yaml:402`, `:556`) werden weiterhin über die bestehende
Soft-Cap-Berichterstattung (`context_soft_cap_*`) und Lazy-Routing adressiert. Das Limit
gilt für `source`/`path` **und** `text:` (UTF-8-Bytes).

### 6.4 IC-4 — Deklarationsauflösung und Materialisierung

`PROJECT_RULES_DIR = ".claude/3-project/rules"` ist die **einzige** Pfadkonstante; sie
liegt in `rules.py` (§6.7, F-16).

```python
@dataclass(frozen=True)
class ProjectRule:
    name: str          # Deklarations-Key = Output-Stem
    content: str       # aufgelöster Inhalt, garantiert finales Newline
    origin: str        # "text" | "source:<posix-rel>" | "path:<posix-rel>"
    options: dict      # channel/embed/alwaysApply/description/...

def resolve_project_rules(config: dict, project_root: Path) -> list[ProjectRule]:
    """Resolve every project-rule declaration, sorted by name (F-14)."""
```

- `text:` → Inhalt exakt, mit garantiertem finalen Newline.
- `source:`/`path:` → Dateiinhalt verbatim (UTF-8), mit garantiertem finalen Newline.
- **Sortierung nach Deklarationsnamen** (F-14): YAML-Dict-Reihenfolge ist keine stabile
  Ordnung; nur `sorted()` garantiert „zwei Syncs byte-identisch".
- Ein führender UTF-8-BOM wird **gestrippt** und als WARNUNG geloggt (F-15).
- `sync_project_rules(project_root, rules, log, dry_run)` materialisiert
  `<PROJECT_RULES_DIR>/<name>.md` und den Managed Index (`.agent-meta-managed`, gleiches
  Muster wie `rules.py:836-851`). Nicht mehr deklarierte, ehemals verwaltete Dateien
  werden entfernt; fremde Dateien bleiben unangetastet und erzeugen eine Warnung.
- **Materialisierung ist ein Managed Artifact/Cache, nicht die Quelle** (F-03/F-08):
  - Die Verteilung liest **nie** das Verzeichnis per Glob. Quelle ist ausschließlich die
    aufgelöste Deklarationsliste (`resolve_project_rules`) bzw. der Managed Index.
    Fremde `.md`-Dateien im Verzeichnis werden **nie** verteilt.
  - **Konsistenzcheck:** SHA-256 des materialisierten Inhalts == SHA-256 von
    `ProjectRule.content`; fehlt die Datei oder weicht sie ab, ist das Drift.
  - `--dry-run` schreibt nichts; ausstehende Materialisierungen und Index-Inhalte werden
    über `record_pending` (#1475, `io.dry_run_overlay`) vermerkt.
  - `--check`/`--validate` schreiben nichts, sehen aber neue Deklarationen: eine
    Deklaration ohne materialisierte Datei (oder mit abweichendem Hash) meldet Drift.
  - Ein normaler Sync materialisiert **vor** dem ersten Kanal-Write.

### 6.5 IC-5 — `collect_rule_sources` und `RuleSource`

```python
@dataclass(frozen=True)
class RuleSource:
    output_name: str     # z. B. "house-style.md"
    layer: str           # "0-external" | "1-generic" | "2-platform" | "3-project"
    path: Path | None    # Framework-Layer und dateibasierte Projekt-Rules
    content: str | None  # voraufgelöster Inhalt (inline text, Dry-Run-Overlay)

    def read_text(self, encoding: str = "utf-8") -> str:
        """Return content if set, else path.read_text(encoding)."""

def collect_rule_sources(
    agent_meta_root: Path,
    platforms: list[str],
    *,
    config: dict | None,
    project_root: Path,
) -> list[RuleSource]:
    """Collect rule sources from 0-external, 1-generic, 2-platform and the project layer."""
```

- **`project_root` ist required keyword-only** (F-06). Fehlt es, schlägt der Aufruf mit
  `TypeError` fehl (fail-closed, genau wie `config`); es gibt keinen Default.
- Die Projekt-Schicht wird **nach** `2-platform` angehängt, aus
  `resolve_project_rules(config, project_root)`, in sortierter Reihenfolge, mit
  `layer="3-project"` und `output_name=f"{name}.md"`.
- Da Namen kollisionsgeprüft sind (§6.3 Nr. 2), gibt es keinen Override zwischen den
  Schichten.
- **Call-Sites, die auf `RuleSource`/`project_root` umgestellt werden müssen** (alle):
  - `rules.py:525` (`routed_rule_stems`), `rules.py:667`
    (`render_skill_channel_bodies`), `rules.py:732` (`sync_embedded_rule_files`),
    `rules.py:814` (`sync_rules`)
  - `context.py:2372` (Gate-Card), `context.py:2528` (Compact-Reference-Skills),
    `context.py:2973` (Managed Block)
  - `agent_sync.py:382` (Critical-Rules-Footer), `agent_sync.py:443` (Path-Rules)
  - `sync_pipeline.py:1334` (`_skill_channel_universe`)
  - `consistency/shared_skills.py:188` (Unreadable-Rule-Gate)
  - zusätzlich Tests und `scratch/modify_context.py:53` (nicht produktiv).
- **Kritisch (F-06):** `sync_pipeline.py:1334` speist `_skill_channel_universe`, das
  den Shared-Skill-Channel-Stale-Cleanup
  (`cleanup_stale_skill_channel_rules`/`sweep_orphan_skill_channel_rules`) begrenzt.
  Fehlt dort die Projekt-Schicht, kann die `SKILL.md` einer Projekt-Rule als Waise
  gelöscht werden → verbotener Content-Loss. AC-16 testet: Projekt-Rule mit
  `channel: skill` überlebt zwei Syncs, keine DELETE-Zeile.
- **Layer-Label (F-19):** `RuleSource.layer` ist die einzige Quelle für
  `rel_source`/`src_label` (`rules/{layer}/{name}`), z. B.
  `rules/3-project/house-style.md`. `source_path.parts[-2]` darf dafür nicht mehr
  verwendet werden (ergäbe `rules/rules/house-style.md`).

### 6.6 IC-6 — Kanäle, Optionen und Fehlerverhalten

- **Options-Präzedenz (F-31):** `rules.<name>` (Projekt) > `rules-preset` > Default
  (`resolve_rules`, `rules.py:94-97`). Der Override **ersetzt den ganzen
  Options-Dict** der Rule, nicht einzelne Optionen: `resolved[rule] =
  dict(project_overrides[rule] or {})` (`rules.py:115-121`). Beispiel: Preset
  `{channel: skill, alwaysApply: false}` + Projekt `{channel: rule}` → resolved
  `{channel: rule}`; `alwaysApply` fällt auf den Default zurück.
- **Content-Präzedenz** gibt es nicht: Projekt-Rule-Namen sind eindeutig (§6.3 Nr. 2).
  Ein Projekt kann eine Framework-Rule nicht per Content überschreiben; es kann nur ihre
  Optionen (Kanal, Embedding, Frontmatter) ändern.
- **`embed: false` / `channel: skill`:** identische Routing-Entscheidung wie bei
  Framework-Rules (`rule_opts_lazy_channel`, `rules.py:429-439`). Ohne Skills-Kanal wird
  die Rule eingebettet statt verworfen (kein Content-Loss, `context.py:3016-3046`).
- **`alwaysApply`:** wirkt wie heute nur auf Provider mit `rules-always-apply`
  (Continue); explizites `true` gewinnt (`rules.py:942-947`).
- **Description-Präzedenz (F-13):**
  `skill-description` > `description` > erste Body-Zeile nach der H1.
  `resolve_skill_description` (`skill_channel.py:73-82`) wird um den
  `description`-Fall erweitert; die H1-Fallback-Funktion
  (`first_body_line_after_h1`) bleibt unverändert.
- **Transformationen (F-15):** Projekt-Inhalte durchlaufen dieselben Renderer wie
  Framework-Rules:
  - `substitute`: `{{VAR}}` wird ersetzt; literale Klammern werden mit der bestehenden
    Escape-Syntax `{{%VAR%}}` geschrieben (`variables.py:1078`).
  - `strip_inactive_conditional_blocks`: wie heute.
  - `filter_skill_tables`: Für Projekt-Rules darf eine Skill-Tabelle die Rule **nie
    still verwerfen**. Liefert der Filter `None`, wird das Original eingebettet und eine
    WARNUNG geloggt (Framework-Rules behalten ihr bestehendes Skip-Verhalten).
  - Frontmatter-Injektion (`alwaysApply`, Copilot `applyTo`/`description`) wie heute.
  - BOM: gestrippt mit Warnung (§6.4).
- **Provider-Matrix (F-09):** Das erwartete Artefakt folgt ausschließlich
  `rules_read_channels` (`config/provider-capabilities.yaml`):
  - Claude (`:207`, `[native-rules-dir, path-scoped]`): native Datei
    `.claude/rules/<name>.md`; **kein** Embedded-Block (Claude hat `has_rules`).
  - Opencode (`:302`, `[embedded, skills]`): Managed Block in `AGENTS.md`;
    `SKILL.md` nur bei `channel: skill`/`embed: false`.
  - Continue (`:488`, `[native-rules-dir, skills]`): `.continue/rules/<name>.md`.
  - Copilot (`:560`, `[path-scoped, skills]`):
    `.github/instructions/<name>.instructions.md` mit `applyTo`/`description`.
  - Gemini, Mammouth, ZCode, KimiCode (`[embedded, skills]`): Managed Block.
  - Allgemeine Regel: genau das Artefakt, das `rules_read_channels` impliziert. Ein
    Provider kann nie gleichzeitig Embedded-Block und native Rules-Ausgabe erhalten
    (`has_native_rules`-Kurzschluss, `context.py:2747`, `:2970`).
- **Fremdbesitz (F-20):** Existiert in einem Provider-Rules-Verzeichnis bereits eine
  **nicht verwaltete** Datei gleichen Namens, wird sie nie überschrieben;
  `sync_rules` meldet ERROR und überspringt sie für diesen Provider. Die übrigen
  Provider schreiben weiter. **Exit-Code:** Der Prozess endet nach allen Providern mit
  Exit 1, wenn mindestens ein Provider-ERROR aufgetreten ist (der Fehlschlag darf nicht
  still grün sein, weil eine deklarierte Rule nicht ausgeliefert wurde). `--check`
  endet ebenfalls 1.

### 6.7 IC-7 — `gitignore.keep`-Injektion

Analogie zu `with_agent_memory_keep` (`gitignore.py:239-250`):

```python
# rules.py (einzige Quelle, F-16)
PROJECT_RULES_DIR = ".claude/3-project/rules"

# gitignore.py
from .rules import PROJECT_RULES_DIR
PROJECT_RULES_KEEP_PATH = f"{PROJECT_RULES_DIR}/"

def with_project_rules_keep(gitignore_cfg: dict, has_project_rules: bool) -> dict:
    """Add the project rule dir to keep when at least one rule is declared."""
```

- **Eine Pfadkonstante (F-16):** `PROJECT_RULES_DIR` lebt in `rules.py`; `gitignore.py`
  importiert sie und bildet den Keep-Pfad mit Trailing-Slash. Keine zweite,
  abweichende Konstante.
- Injektion ist **in-memory** für die Managed-Block-Berechnung; `project.yaml` wird
  nicht mutiert.
- Ohne Projekt-Rules bleibt die Config byte-identisch (AC-11).
- Mit Projekt-Rules und `ignore-provider-dirs: true` erzeugt der Block die vorhandene
  Re-Include-Kette (`/.claude/*` + `!/.claude/3-project/` + `/.claude/3-project/*` +
  `!/.claude/3-project/rules/`, Muster `_keep_reinclude_entries`, `:166-205`).
- **Ancestor-Keep-Dedupe (F-04):** Vor der Gruppierung werden Keep-Pfade verworfen, die
  von einem Ancestor-Keep abgedeckt sind (`_drop_covered_keep_paths`, aufgerufen in
  `_group_keep_paths_by_root`). Beispiel: ist `.claude/3-project/` bereits in
  `keep` (Szenario 74, `tests/scenarios/configs/74-gitignore-keep.project.yaml:16-18`),
  wird das abgeleitete `.claude/3-project/rules/` verworfen. Sonst erzeugte
  `_keep_reinclude_entries(".claude/", ".claude/3-project/rules/")` ein
  `/.claude/3-project/*`, das gekeep-te Geschwister (z. B. `NEW.md`) wieder ignoriert.
- **Claude inaktiv (F-24):** `_group_keep_paths_by_root` verwirft Keep-Pfade ohne
  aktiven Provider-Root (`gitignore.py:208-220`). Ist Claude nicht aktiv, hat der
  Projekt-Rule-Keep keine Wirkung; das ist dokumentiert und getestet. Wird `.claude/`
  trotzdem durch einen fremden/user-Eintrag ignoriert, kann `keep` nicht re-includieren
  (dokumentierte Grenze).
- Ohne `ignore-provider-dirs` ist der Keep-Eintrag wirkungslos, aber harmlos; der Block
  bleibt unverändert.
- Wird die letzte Projekt-Rule entfernt, verschwindet der abgeleitete Keep-Eintrag; der
  Managed-Index räumt die verwalteten Dateien auf. **Bleiben fremde Dateien im
  Projekt-Rule-Verzeichnis, warnt der Sync vor dem Ende des Schutzes** (F-21,
  `sync_project_rules` listet die betroffenen Dateien).

### 6.8 IC-8 — Doku

- `docs/guides/features/rules.md` erhält den Abschnitt **„Project-owned rules"** und
  grenzt die drei „Projekt-Rule"-Orte ab (F-11):
  - `.claude/rules/` = Claude-only native Ausgabe, unmanaged, **nie** Quelle;
  - `.claude/3-project/rules/` = **Managed Source** dieser Spec;
  - `rules/3-project/` = Admin-Server-Legacy (`admin-server.py:4677`, `:6964`),
    **deprecated** (Migration: OQ-3).
- `docs/guides/project.yaml.example` erhält ein kommentiertes `rules:`-Beispiel mit
  `text:`, `source:`/`path:` und Optionen.
- `docs/INDEX.md` erhält die Zeile für diese Spec (doc-index-freshness).

## 7. Anforderungen (nummeriert)

- **REQ-1349-01 (Deklarationsform):** `rules.<name>` akzeptiert genau eines von
  `text`, `source`, `path`; `source`/`path` sind Synonyme.
- **REQ-1349-02 (Optionen):** Projekt-Rule-Einträge akzeptieren zusätzlich
  `description`, `channel`, `embed`, `alwaysApply`; jeder andere Key ist ein Schema-Fehler.
- **REQ-1349-03 (Options-Präzedenz):** Für alle Rules bleibt Projekt-Options-Override
  vor `rules-preset` vor Default; der Override ersetzt den ganzen Options-Dict.
- **REQ-1349-04 (Eindeutigkeit):** Ein Projekt-Rule-Name ist eindeutig über Framework-
  Schichten, MCP-/Tool-Rules, externe Skills, Deklarationen und das Projekt-Rule-Verzeichnis.
- **REQ-1349-05 (Namensregel):** Der Name einer **Deklaration** matcht
  `^[a-z0-9][a-z0-9._-]{0,63}$`, hat kein führendes `_`, keinen reservierten Präfix
  `mcp-`/`tool-` und ist nicht `speech-mode`.
- **REQ-1349-06 (Pfadvalidierung):** `source`/`path` ist relativ, enthalten in der
  Projektwurzel, existiert, ist ein reguläres UTF-8-`.md`-File und liegt nicht im
  Projekt-Rule-Verzeichnis.
- **REQ-1349-07 (Harter Fehler):** Jeder Verstoß aus §6.3 Nr. 1–5 ist ein harter Fehler
  vor jedem Write; keine stillen Skips, keine teilweisen Syncs.
- **REQ-1349-08 (Managed Artifact):** Jede deklarierte Rule wird als
  `<PROJECT_RULES_DIR>/<name>.md` materialisiert; ein Managed Index verfolgt sie.
- **REQ-1349-09 (Stale-Cleanup):** Nicht mehr deklarierte, ehemals verwaltete Dateien
  werden entfernt; fremde Dateien nie.
- **REQ-1349-10 (Alle Kanäle):** Projekt-Rules durchlaufen denselben Satz Renderer wie
  Framework-Rules: Managed Block, native Rules, Skill-Kanal.
- **REQ-1349-11 (Idempotenz):** Zwei Syncs hintereinander erzeugen byte-identische
  Ergebnisse; der zweite Sync ändert keine Datei, und `--check` ist sauber.
- **REQ-1349-12 (Kein Content-Loss):** `embed: false`/`channel: skill` ohne Skill-Kanal
  bettet ein, statt zu verwerfen; `filter_skill_tables` verwirft nie eine Projekt-Rule.
- **REQ-1349-13 (Kein Überschreiben fremder Dateien):** Ein unmanaged Ziel im
  Provider-Rules-Verzeichnis wird nie überschrieben; ERROR + Skip nur für diesen Provider.
- **REQ-1349-14 (gitignore.keep):** Bei mindestens einer Projekt-Rule wird
  `.claude/3-project/rules/` in-memory in `gitignore.keep` injiziert, idempotent, ohne
  `project.yaml` zu mutieren; ohne Projekt-Rules bleibt die Config unverändert.
- **REQ-1349-15 (Schema):** `rules` ist eine explizite Schema-Property mit Beschreibung,
  strikter Projekt-Rule-Form und Pfad-Muster.
- **REQ-1349-16 (Doku):** Der Abschnitt „Project-owned rules" dokumentiert Pfad,
  Deklarationsformen, Kanäle, Validierung, `gitignore.keep` und die drei Orte.
- **REQ-1349-17 (Options-Only-Warnung):** Ein Options-Only-Eintrag ohne auflösbare Rule
  erzeugt eine WARNUNG mit Migrationshinweis.
- **REQ-1349-18 (Namensregeln nur für Deklarationen):** Options-Overrides bleiben von
  Namens-/Reserved-Prefix-Regeln unberührt.
- **REQ-1349-19 (Deklarationsquelle statt Glob):** Die Verteilung liest ausschließlich
  die aufgelöste Deklarationsliste bzw. den Managed Index; fremde Dateien werden nie
  verteilt; materialisierter Inhalt wird per Hash gegen die Deklaration geprüft.
- **REQ-1349-20 (Eine Pfadkonstante):** `PROJECT_RULES_DIR` existiert genau einmal
  (`rules.py`); `gitignore.py` importiert sie.
- **REQ-1349-21 (Ancestor-Keep):** Keep-Pfade, die von einem Ancestor-Keep abgedeckt
  sind, werden vor der Ketten-Erzeugung verworfen.
- **REQ-1349-22 (Exit-Code):** Ein Provider-ERROR (Fremdbesitz) führt am Ende zu
  Exit 1, während andere Provider weiter schreiben.
- **REQ-1349-23 (Description-Präzedenz):** `skill-description` > `description` >
  erste Body-Zeile nach der H1.
- **REQ-1349-24 (Skill-Channel-Überleben):** Eine Projekt-Rule mit `channel: skill`
  wird vom Stale-Cleanup nicht als Waise gelöscht (Universe enthält die Projekt-Schicht).
- **REQ-1349-25 (Transformationen):** BOM wird gestrippt (Warnung), Skill-Tabellen
  verwerfen keine Projekt-Rule (Warnung), Platzhalter-Escape `{{%VAR%}}` ist dokumentiert.

## Acceptance Criteria

- **AC-1349-1 (Inline-Rule/Provider-Matrix):** Given `rules: {house-style: {text: "A\n"}}`
  und aktive Provider Claude + Opencode; When sync läuft; Then existiert
  `.claude/3-project/rules/house-style.md` mit `"A\n"`, Claude erhält die native Datei
  `.claude/rules/house-style.md`, Opencode den Eintrag im Managed Block (kein zweites
  Artefakt für denselben Provider). (REQ-01/08/10)
- **AC-1349-2 (Source/Alias):** Given `source: docs/x.md` bzw. `path: docs/x.md`; Then
  ist der materialisierte Inhalt in beiden Fällen byte-identisch zur Quelle. (REQ-01)
- **AC-1349-3 (Schema-Striktheit/Legacy):** Given ein Projekt-Rule-Eintrag mit `foo: bar`
  oder mit `text` **und** `source`; Then ist die Schema-Validierung rot und der Validator
  nennt den Rule-Namen. Given `rules: {x: null}`; Then ist das Schema grün und `x`
  verhält sich wie `{}`. (REQ-02/07/15)
- **AC-1349-4 (Name/Kollision):** Given Namen `bad name`, `_x`, `speech-mode` oder eine
  Framework-Rule-Stem-Kollision als **Deklaration**; Then harter Fehler mit Namen und
  Grund, kein Write. (REQ-04/05/07)
- **AC-1349-5 (Pfad/Größe):** Given `source: ../x.md`, `/etc/x.md`, `docs/x.txt`, einen
  fehlenden Pfad, ein Symlink aus der Projektwurzel heraus, eine Datei im
  Projekt-Rule-Verzeichnis oder > 32 KiB (source und inline `text:`); Then jeweils
  harter Fehler mit Rule-Name und Pfad. (REQ-06/07)
- **AC-1349-6 (Idempotenz/zwei Syncs):** Given eine Inline- und eine Source-Rule; When
  sync zweimal läuft; Then ist der zweite Lauf ohne Diff, **verglichen werden
  Inhalt/Hash, nicht mtime** (der Managed Index wird jeden Sync neu geschrieben,
  `rule_index.py:212-220`), und `--check` ist sauber; kein DELETE im Log. (REQ-09/11)
- **AC-1349-7 (Kanäle):** Given Provider mit native-rules-dir, embedded und skill-Kanal;
  Then erscheint dieselbe Projekt-Rule in genau dem Artefakt, das
  `rules_read_channels` erwartet (native Regel-Datei, Managed Block oder `SKILL.md`),
  und mit `embed: false`/`channel: skill` nicht doppelt. (REQ-10/12)
- **AC-1349-8 (Options-Präzedenz, ganzer Dict):** Given Preset
  `{channel: skill, alwaysApply: false}` und Projekt-Override `{channel: rule}`; Then
  ist resolved `{channel: rule}` (kein Merge, `alwaysApply` fällt auf Default) und die
  Rule wird als native Rule geschrieben. (REQ-03)
- **AC-1349-9 (Fremdbesitz):** Given eine nicht verwaltete `.claude/rules/house-style.md`;
  Then bleibt sie unverändert, der Sync meldet ERROR und überspringt nur diesen Provider.
  (REQ-13)
- **AC-1349-10 (gitignore.keep-Matrix):** Given `ignore-provider-dirs: true` und eine
  Projekt-Rule; Then enthält der Managed Block die Re-Include-Kette für
  `.claude/3-project/rules/`. Given keine Projekt-Rule; Then ist der Block
  byte-identisch zum Baseline. Matrix zusätzlich: (a) Ancestor-Keep
  `.claude/3-project/` vorhanden → nur die Ancestor-Kette, kein
  `/.claude/3-project/*`; (b) `ignore-provider-dirs: false` → Block unverändert;
  (c) Claude inaktiv → kein Keep-Eintrag, kein Fehler. (REQ-14/21)
- **AC-1349-11 (Keine Mutation):** Given eine Projekt-Rule; Then ist
  `.meta-config/project.yaml` nach dem Sync unverändert (Keep-Injektion nur in-memory).
  (REQ-14)
- **AC-1349-12 (Doku/Index):** Given die Doku; Then existieren der Abschnitt
  „Project-owned rules", die Abgrenzung der drei Orte und die Index-Zeile dieser Spec.
  (REQ-16)
- **AC-1349-13 (YAML-Doppelkey-Grenze):** Given `rules: {x: {text: A}, x: {text: B}}`;
  Then lädt der Loader still `{x: {text: B}}` (kein Fehler) und die Spec-Grenze ist im
  Doku-Abschnitt erklärt; Given `rules: {x: {text: A}}` und eine vorhandene fremde
  `x.md` im Projekt-Rule-Verzeichnis; Then harter Fehler (Deklaration vs. Datei).
  (REQ-04/07, OQ-2)
- **AC-1349-14 (Dry-Run/Check sehen Deklarationen):** Given eine neue Deklaration ohne
  materialisierte Datei; When `--check`; Then wird Drift gemeldet; When `--dry-run`;
  Then wird nichts geschrieben, aber die Wirkung (Materialisierung + Kanal-Output) ist
  im Overlay/Log sichtbar. (REQ-08/19)
- **AC-1349-15 (Ancestor-Keep real geprüft):** Given Szenario 74 mit zusätzlichem
  `.claude/3-project/NEW.md` (oder einer Projekt-Rule) und dem echten `git check-ignore`;
  Then ist die Datei **nicht** ignoriert. (REQ-21)
- **AC-1349-16 (Skill-Channel überlebt):** Given eine Projekt-Rule mit
  `channel: skill`; When sync zweimal läuft; Then existiert die `SKILL.md` nach beiden
  Läufen und das Log enthält keine DELETE-Zeile für ihren Stem. (REQ-24)
- **AC-1349-17 (Options-Only-Warnung):** Given `rules: {typo-name: {channel: skill}}`
  ohne auflösbare Rule; Then WARNUNG mit Migrationshinweis, kein harter Fehler. Given
  `rules: {mcp-playwright: {channel: skill}}` bei aktivem Server; Then keine Warnung.
  (REQ-17)
- **AC-1349-18 (Namensregel-Scope):** Given `mcp-x: {channel: skill}` als Override;
  Then grün. Given `mcp-x: {text: ...}` als Deklaration; Then harter Fehler.
  (REQ-05/18)
- **AC-1349-19 (Description-Präzedenz):** Given `skill-description` + `description`;
  Then gewinnt `skill-description`; ohne sie gewinnt `description`; ohne beide die
  erste Body-Zeile nach der H1. (REQ-23)
- **AC-1349-20 (Exit-Code):** Given zwei Provider, einer mit fremder Zieldatei; Then
  schreibt der andere Provider seine Rule und der Prozess endet mit Exit 1.
  (REQ-22)
- **AC-1349-21 (Keep-Ende-Warnung):** Given die letzte Projekt-Rule wird entfernt und
  fremde Dateien liegen im Projekt-Rule-Verzeichnis; Then warnt der Sync vor dem Ende
  des Keep-Schutzes und nennt die Dateien. (REQ-14)
- **AC-1349-22 (Claude inaktiv):** Given nur Opencode aktiv; Then wird der
  Projekt-Rule-Keep verworfen (kein Crash) und die Grenze ist dokumentiert.
  (REQ-14)
- **AC-1349-23 (BOM/Skill-Tabelle):** Given eine Source-Datei mit UTF-8-BOM; Then ist
  der materialisierte Inhalt BOM-frei und eine WARNUNG geloggt. Given Projekt-Inhalt mit
  nicht auflösbarer Skill-Tabelle; Then bleibt die Rule erhalten und eine WARNUNG wird
  geloggt. (REQ-25)

## Datenfluss

```text
.meta-config/project.yaml
  rules:
    house-style: {text: ...}          ─┐
    api-conventions: {source: ...}     ├─ resolve_project_rules()  (in-memory, sortiert)
    sync-interface: {channel: skill}  ─┘        │
                                               ├─ validate_project_rules()  (harte Fehler)
                                               ▼
                     ProjektRule(name, content, origin, options)
                                               │
            ┌──────────────────────────────────┼───────────────────────────────┐
            ▼                                  ▼                               ▼
  <PROJECT_RULES_DIR>/<name>.md      collect_rule_sources(...)        gitignore.keep
  Managed Artifact/Cache             RuleSource(layer="3-project")    (in-memory,
  + Managed Index + Hash-Check               │                        nur bei Deklaration,
            │                               │                        Ancestor-dedupe)
            │              ┌────────────────┼────────────────┐
            │              ▼                ▼                ▼
            │        Managed Block      native rules_dir   skills_dir/SKILL.md
            │        context.py          rules.py::sync_rules  rules.py::sync_embedded_rule_files
            │              │                │                │
            └──────────────┴──── alle Provider, ein Inhalt ─┴──────────────┘

--dry-run:  record_pending-Overlay statt Writes
--check:    Hash(Deklaration) vs. Hash(materialisierte Datei) → Drift
--validate: Validator-Fehler gesammelt, keine Writes
```

## 10. Teststrategie

| Ebene | Test | Deckt |
|---|---|---|
| Schema | `tests/test_project_rules_schema.py`: gültige/ungültige Deklarationen, `additionalProperties`, Pfad-Muster, `null`, permissives `propertyNames` | AC-3, 11 |
| Validator | `tests/test_project_rules_validation.py`: Namen (nur Deklarationen), Kollisionen, Pfad-Escape, Symlink, Größe (source + text), Doppelquelle, Options-Only-Warnung | AC-4, 5, 13, 17, 18 |
| Artifact | `tests/test_project_rules_artifact.py`: Materialisierung, Managed Index, Hash-Konsistenz, Stale-Cleanup, zweiter Sync (Hash statt mtime), Dry-Run/Check ohne Datei | AC-1, 2, 6, 14 |
| Kanäle | `tests/test_project_rules_channels.py`: Provider-Matrix (Claude native, Opencode embedded), `embed:false`-Fallback, Options-Präzedenz (ganzer Dict), Description-Präzedenz, Skill-Channel-Überleben über zwei Syncs | AC-1, 7, 8, 16, 19 |
| Ownership | Target mit fremder Datei; ERROR + Skip; Exit-Code | AC-9, 20 |
| Gitignore | `with_project_rules_keep` Unit + Managed-Block-Render (toggle an/aus, Ancestor-Keep, Claude inaktiv) + Szenario 74 mit echtem `git check-ignore` | AC-10, 15, 21, 22 |
| Transformation | BOM-Strip, Skill-Tabelle behält Projekt-Rule, Platzhalter-Escape | AC-23 |
| Loader | Doppelkey-Verhalten dokumentieren (last wins) | AC-13 |
| Doku | Abschnitt und Index-Zeile vorhanden | AC-12 |

Keine Live-Provider nötig; die Kanal-Tests nutzen die bestehenden Test-Provider-Harnesses.

## Offene Fragen

| ID | Frage | Status / Default |
|---|---|---|
| OQ-1 | Soll es künftig ein provider-spezifisches `skip` in Projekt-Rule-Einträgen geben? | **Default: nein in v1** (Nicht-Ziel). Optionen: `options:`-Subobjekt oder `skip-for: [provider]`. Kein Blocker; die bestehenden Kanäle decken v1 ab. |
| OQ-2 | Soll der YAML-Loader doppelte Keys in `project.yaml` erkennen? | **Default: a) kein Loader-Eingriff.** Optionen: (a) keine Änderung — Fehlerfall 3 bleibt auf „Deklaration vs. vorhandene Datei" beschränkt, die Loader-Grenze ist dokumentiert; (b) eigener `construct_mapping` für `project.yaml`, der doppelte Keys als Fehler meldet. Default a; b ist ein separates Follow-up. |
| OQ-3 | Wie wird der Admin-Server-Legacy-Pfad `rules/3-project/` abgelöst? | **Default: a) nur als deprecated dokumentieren.** Optionen: (a) Doku markiert `rules/3-project/` als Legacy (E10), keine Code-Änderung; (b) Admin-Server liest/schreibt in einem Folge-Issue `PROJECT_RULES_DIR`. Default a. |

### Risiken

- **R1 (Doppelquelle):** Deklaration und manuell angelegte Datei im Projekt-Rule-Verzeichnis
  können kollidieren. Mitigation: §6.3 Nr. 3 (harter Fehler), Managed Index.
- **R2 (Provider-Root nicht aktiv):** `gitignore.keep` greift nur, wenn der Provider-Root
  tatsächlich ignoriert wird, und wird bei inaktivem Provider verworfen. Mitigation:
  dokumentiert und getestet (AC-22); ohne Ignore ist der Pfad ohnehin versionierbar.
- **R3 (Kontext-Budget):** Projekt-Rules landen im always-on Managed Block, wenn sie nicht
  lazy geroutet werden. Mitigation: `embed: false`/`channel: skill`; Größenlimit
  `MAX_PROJECT_RULE_BYTES` (§6.3); bestehende Codex-Cap-Hinweise (#1514).
- **R4 (Stale-Cleanup löscht zu viel):** Nur im Managed Index gelistete Dateien werden
  entfernt; fremde Dateien nie (AC-9). Der Skill-Channel-Cleanup ist durch die
  Projekt-Schicht im Universe abgedeckt (AC-16).
- **R5 (Schema-Warnung statt Fehler):** `config.py` behandelt Schema-Verletzungen heute als
  Warnung; Mitigation: der semantische Validator (§6.3) macht die relevanten Fälle hart.
- **R6 (YAML-Doppelkeys):** Ohne Loader-Änderung nicht erkennbar (OQ-2); dokumentiert.
- **R7 (Admin-Legacy-Drift):** Zwei Orte (`rules/3-project/` vs.
  `.claude/3-project/rules/`) bis OQ-3 entschieden ist; Doku grenzt sie ab (§6.8).

## 12. PR-Aufteilung

| PR | Inhalt | Größe |
|---|---|---|
| **PR 1** `feat: add project-owned rule source with managed artifacts` | `rules.py` (Validator, `ProjectRule`/`RuleSource`, Materialisierung, `collect_rule_sources`-Projektlayer), `gitignore.py` Keep-Injektor + Ancestor-Dedupe, `config.py`-Verdrahtung des Validators, Tests | L |
| **PR 2** `feat: validate project rules in project config schema` | `project-config.schema.json`, Beispiel-Config, Schema-Tests | M |
| **PR 3** `docs: document project-owned rules` | `docs/guides/features/rules.md`, `docs/guides/project.yaml.example`, `docs/INDEX.md`, CHANGELOG/VERSION | S |

PR 1 und PR 2 sind **sequenziell mergebar**, nicht unabhängig funktional: PR 2
(Schema) ergänzt PR 1, dessen Validator die harten Fehler bereits in PR 1 verdrahtet.
PR 3 hängt von beiden ab. Keine Implementierung ohne `Status: APPROVED`.

## Review-Auflösung (Rev 2)

| Finding | Status | Auflösung | Ort |
|---|---|---|---|
| F-01 | Behoben | H2s wörtlich auf `## Problem`, `## Ziel`, `## Nicht-Ziele`, `## Interface Contracts`, `## Datenfluss`, `## Acceptance Criteria`, `## Offene Fragen`, `## Trace-Anker` umgestellt; numerierte Unterabschnitte bleiben. | Kopf, gesamte H2-Struktur |
| F-02 | Behoben + OQ-2 | Loader erkennt keine Doppelkeys (`yaml_cache.py:64-74`); Fehlerfall 3 auf „Deklaration vs. Datei" beschränkt; Grenze dokumentiert; OQ-2 mit Default a. | §6.3, AC-13, OQ-2 |
| F-03 | Behoben | Materialisierung = Managed Artifact/Cache; Verteilung aus der In-Memory-Deklarationsliste; Dry-Run/Check schreiben nichts, sehen Deklarationen; AC-14. | §6.4, AC-14 |
| F-04 | Behoben | `_drop_covered_keep_paths` vor der Gruppierung; Szenario 74 mit echtem `git check-ignore`; AC-15. | §6.7, AC-10/15 |
| F-05 | Behoben | Signatur um `agent_meta_root`, `active_set`, `provider_config` erweitert; `skills_dir`-Merge dokumentiert. | §6.3 |
| F-06 | Behoben | `project_root` required keyword-only; alle Call-Sites gelistet; Skill-Channel-Löschrisiko benannt; AC-16. | §6.5, AC-16 |
| F-07 | Behoben | Options-Only-Eintrag ohne auflösbare Rule → WARNUNG mit Migrationshinweis; REQ-17/AC-17. | §6.3 Nr. 6, AC-17 |
| F-08 | Behoben | Quelle = Deklarationsliste/Managed Index, nie Glob; fremde Dateien nie verteilt; Hash-Konsistenzcheck. | §6.4, REQ-19 |
| F-09 | Behoben | AC-1 als Provider-Matrix (Claude native, Opencode embedded) plus allgemeine `rules_read_channels`-Regel. | §6.6, AC-1 |
| F-10 | Behoben | Namensregeln nur für Deklarationen; Overrides unverändert; `mcp-x`-Test; AC-18. | §6.1, §6.3, AC-18 |
| F-11 | Behoben + OQ-3 | Drei Orte abgegrenzt; `rules/3-project/` als Admin-Legacy deprecated; Migration OQ-3. | §6.8, OQ-3 |
| F-12 | Behoben | `MAX_PROJECT_RULE_BYTES = 32 KiB` aus Codex' `project_doc_max_bytes` (#1514) hergeleitet; gilt auch für inline `text:`. | §6.3, AC-5 |
| F-13 | Behoben | Präzedenz `skill-description` > `description` > erste Body-Zeile; AC-19. | §6.6, AC-19 |
| F-14 | Behoben | Projekt-Schicht wird nach Deklarationsnamen sortiert. | §6.4, §6.5 |
| F-15 | Behoben | BOM-Strip mit Warnung; Skill-Tabellen verwerfen Projekt-Rules nie (Warnung); `{{%VAR%}}`-Escape dokumentiert; AC-23. | §6.4, §6.6, AC-23 |
| F-16 | Behoben | `PROJECT_RULES_DIR` nur in `rules.py`; `gitignore.py` importiert sie. | §6.7 |
| F-17 | Behoben | Konkreter Regex-String angegeben. | §6.2 |
| F-18 | Behoben | `propertyNames` permissiv; strikte Namensregel nur im Validator für Deklarationen; bestehende Stems dokumentiert. | §6.2, §6.3 |
| F-19 | Behoben | `RuleSource.layer = "3-project"` statt `parts[-2]`. | §6.5 |
| F-20 | Behoben | Provider-ERROR + Skip; andere Provider schreiben; Exit 1 am Ende; AC-20. | §6.6, AC-20 |
| F-21 | Behoben | `sync_project_rules` warnt bei fremden Dateien, bevor der Keep-Schutz endet; AC-21. | §6.7, AC-21 |
| F-22 | Behoben | PR 1/PR 2 sind sequenziell mergebar, nicht unabhängig funktional. | §12 |
| F-23 | Behoben | D4 zitiert; Ableitung „Pfad muss committbar sein"; `rules/3-project/` ist nicht ignoriert, `keep` ist nicht der Grund für B. | §3 |
| F-24 | Behoben | Claude-inaktiv-Verhalten dokumentiert und getestet (Keep-Pfad wird verworfen). | §6.7, AC-22 |
| F-25 | Behoben | `null` ist im Schema erlaubt und verhält sich wie `{}`. | §6.2, AC-3 |
| F-26 | Behoben | AC-10 um Ancestor-Keep, `ignore-provider-dirs: false` und Claude inaktiv erweitert. | AC-10 |
| F-27 | Behoben | Redundantes `not` im `projectRule`-`oneOf` entfernt; das `not` im Legacy-Zweig bleibt nötig. | §6.2 |
| F-28 | Behoben | OQ-1 als „Default" statt „Entschieden" formuliert. | OQ-1 |
| F-29 | Behoben | E10 aus den Vorteilen von A entfernt und als Nachteil von B geführt. | §3 |
| F-30 | Behoben | `Status: Entwurf` (Template-Enum). | Kopf |
| F-31 | Behoben | Präzedenz ersetzt den ganzen Options-Dict pro Rule (`rules.py:115-121`). | §6.6, AC-8 |
| F-32 | Behoben | AC-6 vergleicht Inhalt/Hash, nicht mtime. | AC-6 |

## Trace-Anker

`spec-id: SPEC-project-owned-rules-2026-12-11`

Verwandt, nicht ersetzend:
- `docs/guides/features/rules.md` (bestehendes Rules-System)
- `config/rules-presets.yaml` (Preset-/Options-Präzedenz)
- `SPEC-ask-user-tool-2026-12-11` (Parallel-Spec, gleiche Welle)
