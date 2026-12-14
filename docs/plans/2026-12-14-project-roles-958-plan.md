# Projektlokale Rollen aus Konsumentenprojekten (#958) Implementation Plan

> Status: PROPOSED — freigabepflichtig (Spec ist PROPOSED; keine User-Freigabe für #958)
> Rev. 1 (2026-12-14): Ersterstellung; Task-Schnitt gegen die Spec gelegt (11 ICs, 17 ACs, D1–D12,
> S1–S5, 27 Dateien). Keine Messung in dieser Runtime — alle `datei:zeile`-Anker sind aus
> Spec-Anhang A übernommen; Stichproben (`collect_sources`-Aufrufstellen, `_cached_template_roles`,
> `PROJECT_SPECIFIC_AGENTS`, `_source_layer`, Doctor-Seed, `_GOLDEN_CORPUS_SHA256`) wurden
> gegen `main @ 1998619e` gegengelesen.
> Rev.: 1 · Issue: #958 (offen) · Datum: 2026-12-14
> Klassifikation: **L** — 27 handgeschriebene Dateien, davon **9 neu** (2 Module,
> 1 Consistency-Modul, 1 ADR, 5 Testdateien), **18 geändert**; **0 generierte Artefakte**,
> **0 Framework-Templates** (`agents/**`) geändert, **0 physische Migration**.
> Scheiben: **S1 4 · S2 4 · S3 4 · S4 5 · S5 4** Tasks → **21 Tasks**; S2–S5 setzen S1 voraus.
> **Spec:** `docs/specs/2026-12-14-project-roles-958-spec.md` — `spec-id: SPEC-project-roles-958`
> **Concept (Hintergrund, nicht bindend):** `docs/concepts/2026-12-14-project-roles-958-concept.md`
> (`concept-id: CONCEPT-project-roles-958`)
> **Format-Vorbild:** `docs/plans/2026-12-13-domain-subfolders-820-plan.md`
> **Umsetzungs-Gate:** Dieser Plan ist **nicht ausführbar**, solange Gate 1–3 (unten) offen sind.

**Goal:** Eine projektlokale Rolle (Beispiel: `auditor` für genau einen projektspezifischen Vertrag)
als **zweite Rollen-Quelle** im Konsumentenprojekt deklarierbar machen — Template unter
`.meta-config/agents/<role>.md` plus Dispatch-Metadaten im Key `project-roles:` — und sie durch
**dieselbe** Kette laufen lassen wie eine Framework-Rolle: Discovery → Gate → Metadaten-Merge →
Rendering → Provider-Ausgabe → Cleanup → Prüfung. Kein zweites Rendering, kein vierter Layer,
keine stille Auslassung.

**Architecture:** Zwei neue Module tragen den Vertrag: `scripts/lib/project_roles.py` (Deklarations-Loader
+ reine Validierung, IC-3) und `scripts/lib/consistency/project_roles.py` (zehn Finding-IDs, IC-11).
`scripts/lib/discovery.py` erhält mit `iter_project_role_templates` die **flache** Projekt-Quelle
(IC-1); `frontmatter.collect_sources` bleibt das **einzige** zentrale Gate und bekommt einen zweiten
**Lese**-Root als keyword-only Parameter (IC-2). Alle stromabwärts gelegenen Konsumenten
(`role_config.build_role_map`, `roles.resolve_active_roles`, `active_set.compute_active_set`,
`delegation_table.get_routing_rules`, `agents._source_layer`, `config._build_platform_variables`,
`agent_sync`) erhalten **denselben** gemergten Definitions-Begriff — kein Sonderpfad (D6).
Schreibziele bleiben ausschließlich die bestehenden Provider-`agents_dir`-Verzeichnisse; die
Containment-Prüfung ist eine Konvention, keine Security Boundary (N11).

**Tech Stack:** Python 3 (Stdlib: `pathlib`, `re`, `dataclasses`, `typing`, `functools`), PyYAML
(einzige dokumentierte Runtime-Ausnahme, ADR 0001), `jsonschema` nur optional (Warnpfad, F-33),
pytest mit `--basetemp=/var/tmp/agent-meta-pytest`, `sync.py` (`--dry-run`/`--check`/`--validate`),
`scripts/consistency-check.py`, `scripts/doc-index-check.py`, Markdown/YAML (ADR, Rule, Command, Index).

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec `APPROVED` + Plan `APPROVED`: OFFEN.** Die Spec trägt `Status: PROPOSED`
  (`…958-spec.md:3`), dieser Plan ebenfalls. Es gibt **keine** User-Freigabe für #958. Kein Task ist
  startfähig; dieser Plan ist ein Schnitt-Vorschlag, keine Freigabe.
- **Gate 2 — B1 (Prioritäts-Doku-Widerspruch) vor S1: OFFEN.** AC-17 ist in der Spec als
  `blockiert-durch: B1` markiert (`…958-spec.md:783`). Der Plan nimmt **B1-a als Arbeitsannahme**:
  `0-external < 1-generic < 2-platform < 3-project`, wobei `0-external` eine eigenständige
  Rollen-Quelle („added to") und **keine** Override-Stufe ist — belegt durch
  `frontmatter.py:636`, `rules.py:396-446` und `docs/architecture/01-layer-model.md:11,32`.
  **Verschiebung bei Auflösung B1-b** (Regel-Doku gewinnt): `S5-T3` wäre keine reine Textkorrektur
  mehr, sondern ein Code-Schnitt (`collect_sources` müsste `0-external` lesen → neuer Render-Pfad,
  Blast Radius 12 Aufrufstellen); `S1-T3`/`S1-T4` und `S3-T2` bekämen eine zusätzliche Quelle oberhalb
  von `3-project`; AC-17-Grep-Ziel und ADR 0010 (D1/D3) müssten neu formuliert werden. **B1-b
  invalidiert diesen Plan-Schnitt** und verlangt eine Neuauflage (D3 wäre nicht mehr
  widerspruchsfrei, siehe `…958-spec.md:127`). B1-c (vertagen) ist von der Spec abgelehnt.
- **Gate 3 — B2 (globale Stem-Eindeutigkeit für die neue Quelle) vor S1: OFFEN.** AC-7 ist
  `blockiert-durch: B2` (`…958-spec.md:737`). Arbeitsannahme **B2-a**: die globale Eindeutigkeit
  (ADR 0009 D2/D7) gilt unverändert auch für Projektrollen; Stem bleibt Identität in Routing,
  A2A-Adresse, `ROLE_MAP`, `roles:`-Enum und `sources`. **Verschiebung bei B2-b** (projekt-scoped):
  D3 kippt von ERROR zu Override, `S1-T4` (Kollisions-Drop) wird zu einem Override-Merge,
  `S4-T1` verliert `project-role.stem-collision`, AC-7 und die Options-Tabelle (`…958-spec.md:633-641`)
  müssen neu geschrieben werden, und der Override von `orchestrator`/`git` inkl.
  Auto-Commit-Allowlist wird möglich. **B2-b invalidiert diesen Plan-Schnitt ebenfalls.**

**Konsequenz:** Alle 21 Tasks tragen `Depends on: Gate 1–3 (offen)`. Bis zur Freigabe ist dieser Plan
Dokumentation des Schnitts, keine Arbeitsanweisung.

## Global Constraints

- **Ein Rendering, ein Gate (D6):** kein zweiter Render- oder Metadaten-Pfad. `ROLE_MAP`,
  `ActiveSet`, `routing.rules` und `AGENT_TABLE` werden aus **derselben** gemergten Definition
  gespeist (`merge_project_role_defaults`, IC-4). Änderungen an `collect_sources` beschränken sich
  auf Signatur + Schritt 3b + Kollisions-Drop.
- **Byte-Invarianz (Z6/AC-1):** ohne `project-roles:`-Key **und** ohne `.meta-config/agents/` ist
  jede Ausgabe byte-identisch zu heute — `tests/fixtures/topology-golden/**`,
  `slimming-golden/**`, `compact-golden/**`, `tests/fixtures/ac01-baseline/**`,
  `standalone/agents/**` und `_GOLDEN_CORPUS_SHA256`
  (`tests/test_project_context_injection_render.py:950`) bleiben unverändert. Goldens sind
  Regressionsnachweis, **kein** Re-Baseline.
- **Keine Provider-Sonderlogik (N5):** kein `if provider ==`; die Ausgabe folgt ausschließlich
  `pc["agents_dir"]`/`pc["agent_ext"]` über `target_filename`. Grep-Guard in AC-12.
- **Kein neuer Layer, keine Migration (N3/N4):** `agents/` bleibt `0-external`/`1-generic`/
  `2-platform` (+ bestehendes `3-project` für Extensions). Kein `git mv`, kein Rename/Delete unter
  `agents/`, keine Berührung der 18 `based-on`-Pins in `agents/2-platform/*.md`.
- **Kein Projekt-Override (D3):** gleicher Stem wie eine Framework-Rolle = ERROR, die Projektrolle
  wird **nicht** gerendert; keine neue Prioritätsstufe; kein Override von `orchestrator`/`git`
  (Auto-Commit-Allowlist).
- **`roles:`-Enum bleibt unangetastet (D5):** keine Mutation von `config/project-config.schema.json`
  im `roles:`-Block; `schema.py:33-52` bleibt unverändert.
- **Kein Standalone-/Hermes-Export (N6/D10):** `standalone.py:40-56` und `standalone/agents/**`
  unverändert; Admin-UI v1 höchstens read-only, kein Editor, kein Endpunkt.
- **Keine projektlokalen Composition-Basen (N8/D8):** `discovery.resolve_extends_path` bleibt auf
  `agents/` beschränkt; `based-on:` in einem Projekt-Template ist verboten (v1).
- **Fail-closed statt still:** unlesbares Projekt-Rollen-Verzeichnis ⇒ `ProjectRoleError` (kein
  leeres Ergebnis); Datei ohne Eintrag / Eintrag ohne Datei / `name`-Mismatch / Pfad-Escape /
  `based-on` / projektlokale Base ⇒ Finding **plus** kein Rendern.
- **Containment als Konvention (N11):** projekt-relative Pfade + `realpath`-Prüfung unter
  `project_root`; kein absoluter Pfad, kein `..`, kein Backslash; kein Schreibziel außerhalb der
  Provider-`agents_dir`. Keine Security-Boundary-Behauptung.
- **Ein Commit pro Task**, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM; Tests
  grün vor dem Commit. Der Planer führt **kein** Git aus (Commit durch Orchestrator/`git`-Rolle).
- **Ownership:** `scripts/lib/frontmatter.py` gehört `S1-T3`/`S1-T4`; `scripts/lib/agent_sync.py`
  gehört `S3-T2`; `scripts/lib/config_audit.py` gehört `S4-T2`; `tests/test_project_role_discovery.py`
  gehört `S1-T1` (Test-Autor), `tests/test_collect_sources_project_root.py` gehört `S1-T3`,
  `tests/test_project_role_active_set.py` gehört `S2-T1`, `tests/test_project_role_render_matrix.py`
  und `tests/test_project_role_cleanup.py` gehören `S3-T1`, `tests/test_project_role_audit_doctor.py`
  gehört `S4-T1`. Kein Task schreibt in eine fremde Testdatei.

## File Structure

Zählung: **27 Dateien** = 6 + 5 + 6 + 6 + 4; **9 neu**, **18 geändert**, **0 verschoben**, **0
`agents/**`**.

**S1 — Deklaration und Discovery-Zweit-Root (6)**

- Modify `scripts/lib/discovery.py` — IC-1: `PROJECT_ROLES_RELPATH`, `PROJECT_ROLE_KEY_RE`,
  `ProjectRoleError`, `ProjectRoleTemplate`, `ProjectRoleIssue`, `iter_project_role_templates`
  (flach, `_`-/`-ext.md`-Ausschluss, Symlink-Skip, `realpath`-Containment, `template:`-Override,
  Issues statt stiller Auslassung); `iter_role_templates` bleibt unverändert. → AC-2, AC-3, AC-4
- Create `scripts/lib/project_roles.py` — IC-3: `PROJECT_ROLES_KEY`, `load_project_roles`,
  `validate_project_roles`. → AC-6, AC-8 (Validierungsanteil)
- Modify `config/project-config.schema.json` — IC-3: Root-Property `project-roles` +
  `$defs.projectRole` (`additionalProperties: false`, `template`-Pattern wörtlich wie
  `projectRule.source:4410`). → AC-6
- Modify `scripts/lib/frontmatter.py` — IC-2: keyword-only `project_root`/`project_roles`, Schritt 3b,
  Kollisions-Drop (D3), Deprecated-Filter danach unverändert. → AC-1, AC-5, AC-7 (Gate-Anteil), AC-8
- Create `tests/test_project_role_discovery.py` — Abschnitt „Deklaration" (IC-3) und
  „Discovery" (IC-1). → AC-2, AC-3, AC-4, AC-6, AC-8
- Create `tests/test_collect_sources_project_root.py` — IC-2: `project_root=None`-Guard,
  Signatur-/Aufrufstellen-Test, Kollisions-Drop. → AC-1, AC-5, AC-7

**S2 — Metadaten, Aktivmenge, Routing-Kette (5)**

- Modify `scripts/lib/role_config.py` — IC-4: `ProjectRoleCollision`, `merge_project_role_defaults`,
  `build_role_map(..., *, project_roles=None)`. → AC-9
- Modify `scripts/lib/roles.py` — IC-5: Layer 1 = `role-defaults` ∪ Projektrollen,
  Layer 2 `universe`, Warnungs-Filter, `lru_cache`-Fingerprint (`:166-174`). → AC-9, AC-10
- Modify `scripts/lib/active_set.py` — IC-5: `known` ∪ Projektrollen, `sources[role] = "project"`,
  `producers` aus `handoff.output_contract`. → AC-9, AC-10
- Modify `scripts/lib/delegation_table.py` — IC-6: `get_routing_rules(..., *, role_defs=None)`,
  `routing.rules`/`name_index` aus der gemergten Definition. → AC-11 (a)/(b)
- Create `tests/test_project_role_active_set.py` — IC-4/IC-5/IC-6: Fixture-Projekt mit
  `.meta-config/agents/auditor.md` + `project-roles:`-Eintrag. → AC-9, AC-10, AC-11 (a)/(b)

**S3 — Rendering, Provider, Cleanup (6)**

- Modify `scripts/lib/agent_sync.py` — IC-2/IC-7: `_resolve_sync_targets` reicht `project_root` +
  geladene `project_roles` durch, `_compose_role_content` pfad-relativierend,
  `expected_filenames`/Cleanup unverändert; IC-10: `extends`-Auflösung + `based-on`-Ablehnung im
  Projekt-Template. → AC-12, AC-13, AC-15 (Kompositions-Anteil), AC-16
- Modify `scripts/lib/agents.py` — IC-6: `_source_layer` ⇒ `project`, `AGENT_TABLE`-Zeile mit
  Rollen-Stem. → AC-11 (c)
- Modify `scripts/lib/config.py` — IC-6: `_build_platform_variables(..., *, project_root=None)`,
  `PROJECT_SPECIFIC_AGENTS`-Tabelle, Strict-Permission-Scan (`:2086`) mit Projekt-Kontext. → AC-11 (d)
- Modify `scripts/lib/cli_commands.py` — IC-2/IC-11: `ctx.project_role_errors`, Common-Tail-Exit
  (Muster `provider_rule_errors:529`, `:2561-2567`). → AC-7 (rc im normalen Sync)
- Create `tests/test_project_role_render_matrix.py` — IC-6/IC-7: Tabelle, Platzhalter,
  Zwei-Provider-Matrix, Idempotenz/`--check`. → AC-11 (c)/(d), AC-12, AC-16
- Create `tests/test_project_role_cleanup.py` — IC-7: symmetrisches Entfernen inkl. Backup/Index/
  Idempotenz. → AC-13

**S4 — Prüfung, Audit, Doctor, Command (6)**

- Create `scripts/lib/consistency/project_roles.py` — IC-11: zehn Finding-IDs (geschlossene Liste). →
  AC-4, AC-7, AC-8, AC-11 (Inventar), AC-15
- Modify `scripts/consistency-check.py` — IC-11: Import-Block (`:46-90`) + Aufruf. → AC-4, AC-7
- Modify `scripts/lib/config_audit.py` — IC-8: `_template_path_for_role(*, project_root=None,
  project_roles=None)`, Kategorien `project_role_without_metadata` /
  `project_role_metadata_without_template`, `project_roles_set`; IC-10: `_BASED_ON_RE`-Grenze. →
  AC-14, AC-15
- Modify `config/known-issues.yaml` — IC-9: `fixed-in` am Seed `project-role-not-generated`
  (`:345-363`), Detektor/`message` unverändert. → AC-14
- Modify `commands/1-generic/add-project-role.md` — IC-9: Override-Mode korrigiert (`:13`), Legacy-Hinweis
  `.claude/3-project/<role>.md`. → AC-14
- Create `tests/test_project_role_audit_doctor.py` — IC-8/IC-9/IC-11: Audit, Doctor, `--validate`,
  Komposition. → AC-14, AC-15, AC-7 (validate-Anteil)

**S5 — Doku und Trace (4)**

- Create `docs/adr/0010-project-roles.md` — D1–D12, IC-20-Abweichung (Override → ERROR), B1/B2-Auflösung,
  Blast Radius. → AC-17
- Modify `docs/architecture/01-layer-model.md` — Abschnitt „Projektrollen sind eine Quelle, keine
  Stufe"; Prioritätstabelle `:32` bleibt wörtlich. → AC-17
- Modify `rules/2-platform/agent-meta-architecture.md` — B1-a-Korrektur der Prioritätsaussage
  (`:9-11`, `:25-28`), **nur** nach B1-Entscheidung. → AC-17
- Modify `docs/INDEX.md` — je eine Zeile für Spec und Plan, `## specs (n)`/`## plans (n)` konsistent. →
  AC-17 (Trace)

---

pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `S1-T1`; alle Tasks laufen im selben Implement-Slot,
sequenziell je Scheibe (Reihenfolge über `Depends on:`), Parallelität ausschließlich in den unten
deklarierten disjunkten Gruppen. Der Agent-Tier je Task steht in „Agent-Tier je Task".

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | Discovery-Kern Projektrollen + Testdatei-Autor (fünf AC-Abschnitte) | L | `senior-developer` |
| S1-T2 | Deklarations-Kontrakt Loader + Schema-`$defs` | L | `senior-developer` |
| S1-T3 | Zweit-Root im zentralen Gate `collect_sources` (Signatur + Guard) | L | `senior-developer` |
| S1-T4 | Kollisions-Drop + Parität/Deprecated-Reihenfolge | L | `senior-developer` |
| S2-T1 | `ROLE_MAP`-Merge + Testdatei-Autor (drei AC-Abschnitte) | L | `senior-developer` |
| S2-T2 | Aktivmenge Layer 1/2 + `lru_cache`-Fingerprint (R10) | L | `senior-developer` |
| S2-T3 | `ActiveSet`-`sources`/`producers`/`known` | M | `developer` |
| S2-T4 | `routing.rules`/`name_index` über gemergte Definition | M | `developer` |
| S3-T1 | Render-Matrix- und Cleanup-Testautor (rot) | L | `senior-developer` |
| S3-T2 | `agent_sync` Durchreichen, `extends`/`based-on`, `expected_filenames` | L | `senior-developer` |
| S3-T3 | `AGENT_TABLE`-Layer-Label + `PROJECT_SPECIFIC_AGENTS` + Strict-Scan | L | `senior-developer` |
| S3-T4 | `ctx.project_role_errors` + Exit-Vertrag | M | `developer` |
| S4-T1 | Consistency-Modul (10 Findings) + Registrierung + Testautor | L | `senior-developer` |
| S4-T2 | `--audit-config`-Projekt-Auflösung + zwei Kategorien | L | `senior-developer` |
| S4-T3 | Doctor-Seed `fixed-in` | S | `junior-developer` |
| S4-T4 | Command-Doku `add-project-role` | S | `junior-developer` |
| S4-T5 | IC-10-Durchsetzung + Kompositions-Tests | L | `senior-developer` |
| S5-T1 | ADR 0010 (D1–D12, IC-20-Abweichung, B1/B2) | L | `senior-developer` |
| S5-T2 | Layer-Model-Abschnitt (Quelle ≠ Stufe) | M | `developer` |
| S5-T3 | B1-a-Textkorrektur der Regel-Doku | M | `developer` |
| S5-T4 | Doku-Index + Abschlussverifikation | S | `junior-developer` |

---

### Task S1-T1: Projekt-Rollen-Discovery `iter_project_role_templates` (IC-1)

**Files:** Modify `scripts/lib/discovery.py`; Create `tests/test_project_role_discovery.py`
**Interfaces:** IC-1. **Produces:** `PROJECT_ROLES_RELPATH = ".meta-config/agents"`;
`PROJECT_ROLE_KEY_RE = re.compile(r"^[a-z][a-z0-9-]*$")`;
`class ProjectRoleError(DiscoveryError)`;
`@dataclass(frozen=True) class ProjectRoleTemplate(path: Path, role: str, rel_source: str, declared: bool)`;
`@dataclass(frozen=True) class ProjectRoleIssue(kind: str, role: str | None, detail: str)`;
`iter_project_role_templates(project_root: Path, *, declared: Mapping[str, Any], log: Any | None = None)
-> tuple[list[ProjectRoleTemplate], list[ProjectRoleIssue]]`. Nur Stdlib; `iter_role_templates` bleibt
byte-gleich.
**Consumes:** `DiscoveryError`, `RESERVED_PREFIX`, `_warn_once` (Muster), `EXT_SUFFIX` aus
`frontmatter`; `declared` aus IC-3 (`S1-T2`) — bis dahin Fixture-Dict im Test.
**Depends on:** Gate 1–3 (offen; Gate 3 = B2-a-Arbeitsannahme) · **Parallel:** —

- [ ] Step 1: `tests/test_project_role_discovery.py` anlegen — Abschnitt **Discovery** zuerst **rot**:
  Fixture mit `auditor.md`, `_note.md`, `auditor-ext.md`, `sub/other.md` → genau ein Template
  (`role == "auditor"`, `declared is True`, `rel_source == ".meta-config/agents/auditor.md"`), die drei
  anderen erscheinen nicht, Sortierung deterministisch über zwei Läufe (AC-2).
- [ ] Step 2: Negativ-/Fehlerfälle **rot**: fehlendes Verzeichnis ⇒ `([], [])` **ohne** Exception;
  `chmod 000`-Verzeichnis ⇒ `ProjectRoleError` mit Pfad (kein leeres Ergebnis); Symlink auf `/tmp` ⇒
  übersprungen und genau **einmal** gewarnt; `template: "../../etc/passwd.md"` ⇒
  `ProjectRoleIssue(kind="path-escape")` und **kein** Template; Symlink, dessen `resolve()` außerhalb
  `project_root` liegt ⇒ dito; `template:`-Override auf eine legitime projekt-relative Datei ⇒ dieses
  Template statt des Default-Pfads, Reihenfolge `(rel_source)` (AC-3, AC-4).
- [ ] Step 3: Issue-Matrix **rot** für `metadata-missing` (Datei ohne Eintrag), `template-missing`
  (Eintrag ohne Datei), `name-mismatch` (Frontmatter `name: other`), `invalid-name`,
  `legacy-path` bei vorhandener `.claude/3-project/<role>.md`; jede Meldung nennt **beide** Seiten
  (AC-8 Discovery-Anteil).
- [ ] Step 4: Implementieren — flacher Scan, `_`-/`-ext.md`-Ausschluss, Symlink-Skip,
  `resolve()`-Containment, `template:`-Reihenfolge, `OSError` ⇒ `ProjectRoleError`.
  `iter_role_templates` **nicht** anfassen.
- [ ] Step 5: `python3 -m pytest tests/test_project_role_discovery.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 -m pytest tests/test_discovery_helper.py -q`
  unverändert grün (keine Signaturänderung an `iter_role_templates`).
- [ ] Step 6: Commit `feat: discover project-local role templates`.

**Acceptance:** AC-2 (genau ein Template, Ausschlüsse, Determinismus), AC-3 (No-op vs.
`ProjectRoleError` vs. einmalige Symlink-Warnung), AC-4 (Issue-Anteil: `path-escape`, kein Template),
AC-8 (Issue-Anteil: drei einseitige Deklarationen mit beiden Seiten).

### Task S1-T2: Deklarations-Kontrakt `project-roles:` (IC-3)

**Files:** Create `scripts/lib/project_roles.py`; Modify `config/project-config.schema.json`;
Modify `tests/test_project_role_discovery.py` (Abschnitt „Deklaration", append)
**Interfaces:** IC-3. **Produces:** `PROJECT_ROLES_KEY = "project-roles"`;
`load_project_roles(project_root: Path) -> dict[str, dict]`;
`validate_project_roles(declared: Mapping[str, Any], templates: Sequence[ProjectRoleTemplate])
-> list[ProjectRoleIssue]`; Schema-Root-Property `project-roles`
(`propertyNames.pattern = "^[a-z][a-z0-9-]*$"`, `additionalProperties: {$ref: "#/$defs/projectRole"}`)
und `$defs.projectRole` (`required: ["short_desc"]`, `additionalProperties: false`,
`template`-Pattern wörtlich wie `projectRule.source:4410`, `enabled` Default `true`).
**Consumes:** `ProjectRoleTemplate`/`ProjectRoleIssue`/`PROJECT_ROLE_KEY_RE` aus `S1-T1`;
`yaml_safe_load`/`SyncError` (Muster `config_audit.load_yaml_file(on_error="raise")`).
**Depends on:** S1-T1, Gate 1–3 · **Parallel:** —

- [ ] Step 1: Im Abschnitt „Deklaration" **rot**: gültiger Eintrag (`short_desc` + `model`) validiert;
  unbekannter Schlüssel im Eintrag ⇒ Fehler (`additionalProperties: false`); Key `"Contract/Auditor"`
  und `"Auditor"` ⇒ `invalid-name`; `template: "/abs/p.md"` und `"../x.md"` ⇒ Fehler (Schema **und**
  `validate_project_roles`); `enabled: "false"` (String) ⇒ `SyncError`; fehlende
  `.meta-config/project.yaml` ⇒ `{}` ohne Exception; `project-roles` kein Mapping ⇒ `SyncError`
  (AC-6).
- [ ] Step 2: Beide Richtungen der 1:1-Zuordnung **rot**: Eintrag ohne Template ⇒ `template-missing`;
  Template ohne Eintrag ⇒ `metadata-missing`; `name` ≠ Key ⇒ `name-mismatch` — dieselben `kind`-Werte
  wie IC-1 (AC-8 Validierungsanteil).
- [ ] Step 3: `scripts/lib/project_roles.py` implementieren (Loader über den zentralen YAML-Loader,
  reine Validierung, keine Dateisystem-Schreibzugriffe); `ProjectRoleTemplate` nur lesend typisiert.
- [ ] Step 4: Schema ergänzen — Root-Property **explizit** deklarieren (nicht auf
  `additionalProperties: true` `:3857` verlassen), `$defs`-Konvention der Datei übernehmen
  (`$defs:3858`, `projectRule:4397`, Referenz `:1048`), `roles:`-Block **nicht** berühren (D5).
- [ ] Step 5: `python3 -m pytest tests/test_project_role_discovery.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 -c "import scripts.lib.project_roles"`
  fehlerfrei; `python3 scripts/sync.py --validate` rc 0 (Bestand).
- [ ] Step 6: Commit `feat: declare project roles in project config`.

**Acceptance:** AC-6 (Shape-Matrix: gültig, unbekannter Schlüssel, Key-Pattern, `template`-Pattern,
fehlende `project.yaml` ⇒ `{}`), AC-8 (Validierungsanteil), D5 (kein `roles:`-Enum-Eingriff).

### Task S1-T3: Zweiter Lese-Root in `collect_sources` (IC-2)

**Files:** Modify `scripts/lib/frontmatter.py`; Create `tests/test_collect_sources_project_root.py`
**Interfaces:** IC-2. **Produces:** `collect_sources(agent_meta_root: Path, platforms: list[str],
log: "SyncLog | None" = None, *, project_root: Path | None = None,
project_roles: Mapping[str, Any] | None = None) -> tuple[dict[str, Path], set[str]]`; Schritt 3b nach
Schritt 3 (`:694-702`): `project_root is None` ⇒ Block übersprungen **vor** jedem Projekt-Pfad;
`project_roles is None` ⇒ `project_roles.load_project_roles(project_root)`; sonst
`overrides[tpl.role] = tpl.path`; `ProjectRoleError` propagiert ungefangen; `known_ext_roles` unverändert.
**Consumes:** `iter_project_role_templates` (S1-T1), `load_project_roles` (S1-T2);
`is_deprecated_template`/Deprecated-Filter `:704-712` unverändert.
**Depends on:** S1-T1, S1-T2, Gate 1–3 · **Parallel:** —

- [ ] Step 1: `tests/test_collect_sources_project_root.py` **rot**: (a) Projekt **ohne** Key und ohne
  `.meta-config/agents/` ⇒ `collect_sources(root, platforms)` und
  `collect_sources(root, platforms, project_root=p)` liefern **identische** Maps (gleiche Keys, gleiche
  Pfade) (AC-1); (b) Signatur-Test über `inspect.signature`: die zwei neuen Parameter sind
  keyword-only mit Default `None`; (c) Aufrufstellen-Guard: `git grep`-Äquivalent über
  `collect_sources(` — `project_root=` steht nur in `agent_sync._resolve_sync_targets` und im
  `config.py`-Strict-Pfad, alle anderen Aufrufe unverändert (AC-5).
- [ ] Step 2: Parität gegen den Bestand **rot**: `python3 -m pytest tests/test_collect_sources_parity.py`
  unverändert grün — die 12 Aufrufstellen in 10 Dateien (`_CALL_SITES`, `:36-47`) bleiben gezählt,
  `agent_sync.py:694` bleibt **ein** Aufruf (Mehrzeiler zulässig).
- [ ] Step 3: Projekt-Fall **rot**: Fixture-Projekt mit `.meta-config/agents/auditor.md` +
  `project-roles:`-Eintrag ⇒ `overrides["auditor"]` zeigt auf den Projektpfad außerhalb
  `agent_meta_root`; `declared`-Filter greift; `deprecated: true` im Projekt-Template entfernt die
  Rolle wieder (Filter nach dem Merge).
- [ ] Step 4: Implementieren — Signatur erweitern, Schritt 3b einfügen, `project_root is None`-Guard
  als **erste** Anweisung des Blocks; Docstring-Kontrakt („zweite QUELLE, keine vierte Stufe")
  übernehmen.
- [ ] Step 5: `python3 -m pytest tests/test_collect_sources_project_root.py
  tests/test_collect_sources_parity.py tests/test_frontmatter_collision_warning.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `feat: read project role templates in collect_sources`.

**Acceptance:** AC-1 (byte-/map-identisch ohne Projektrollen), AC-5 (keyword-only-Default, 12
Aufrufstellen unverändert, `project_root=` nur an den zwei genannten Stellen), Bestandstest
`test_collect_sources_parity.py` grün.

### Task S1-T4: Kollisions-Drop und Deprecated-Reihenfolge (IC-2, D3)

**Files:** Modify `scripts/lib/frontmatter.py`; Modify `tests/test_collect_sources_project_root.py`
**Interfaces:** IC-2. **Produces:** Kollisionszweig — `tpl.role in overrides` **oder**
`tpl.role in known_ext_roles` ⇒ Rolle **nicht** in die Map, `log.error("project-role", …)` mit
**beiden** Pfaden, kein `ValueError`, kein Abbruch mitten in der Provider-Schleife; Reihenfolge
Framework-Quellen → Projekt-Templates → Deprecated-Filter.
**Consumes:** `SyncLog.error(target, message)` (`log.py:69-78`); Signatur aus `S1-T3`.
**Depends on:** S1-T3, Gate 3 (B2-a) · **Parallel:** —

- [ ] Step 1: **Rot**: `.meta-config/agents/developer.md` **und** `agents/1-generic/developer.md` ⇒
  `overrides["developer"]` bleibt der **Framework**-Pfad (kein Override, D3), der Projektpfad
  erscheint nicht, und genau **ein** `log.error` mit Target `project-role` nennt **beide** Pfade
  (AC-7 Gate-Anteil).
- [ ] Step 2: **Rot** für die zwei Kollisionsursachen getrennt: Framework-Stem (`1-generic`,
  `2-platform`, `3-project/<role>.md`) **und** `known_ext_roles` (Extension-Signal) — beide führen
  zum Drop, nicht zum Merge.
- [ ] Step 3: **Rot** für die Reihenfolge: Projekt-Template mit `deprecated: true` entfernt die Rolle
  **nach** dem Merge; ein deprecated Projekt-Template mit Framework-Stem erzeugt **keinen**
  Kollisions-ERROR (Deprecated gewinnt, Meldungs-Hygiene).
- [ ] Step 4: Implementieren — Drop-Zweig vor dem `overrides`-Insert, Meldung über `log.error`
  (nur wenn `log` vorhanden, Muster #703-Warnung `:642-646`).
- [ ] Step 5: `python3 -m pytest tests/test_collect_sources_project_root.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` fehlerfrei
  (Framework-Repo ohne Projektrollen ⇒ keine der neuen Meldungen).
- [ ] Step 6: Commit `feat: reject project role stem collisions`.

**Acceptance:** AC-7 (Gate-Anteil: kein Override, beide Pfade in der Meldung, Rolle nicht in der
Map), D3 (ERROR statt Last-Writer), AC-8 (kein Rendern bei Kollision).

### Task S2-T1: Metadaten-Merge und `ROLE_MAP` (IC-4)

**Files:** Modify `scripts/lib/role_config.py`; Create `tests/test_project_role_active_set.py`
**Interfaces:** IC-4. **Produces:** `class ProjectRoleCollision(RuntimeError)`;
`merge_project_role_defaults(framework: Mapping[str, Mapping[str, Any]],
project: Mapping[str, Mapping[str, Any]]) -> dict[str, dict]` (reine Funktion, Kopie der Top-Map,
Kollision wirft, `enabled: false` bleibt als Metadatum erhalten);
`build_role_map(agent_meta_root: Path, *, project_roles: Mapping[str, Any] | None = None)
-> dict[str, str]` (`project_roles=None` ⇒ exakt heutige Rückgabe).
**Consumes:** `load_roles_config` (`role_config.py:30`), `build_role_map`-Bestand (`:80-87`);
`load_project_roles` (S1-T2).
**Depends on:** S1-T2, S1-T4, Gate 1–3 · **Parallel:** —

- [ ] Step 1: Testdatei anlegen und **alle drei AC-Abschnitte rot** schreiben (Test-Autor dieser
  Scheibe): (a) `merge_project_role_defaults` — Projekt-Key ergänzt, Framework-Key unverändert,
  gleicher Key ⇒ `ProjectRoleCollision` mit Stem und beiden Quellen, `enabled: false` bleibt im
  Ergebnis; (b) `build_role_map` — ohne `project_roles` byte-gleiche Rückgabe, mit Projektrolle
  Identitätsmap-Eintrag; (c) `ActiveSet`-Abschnitt (wird von S2-T2/S2-T3 grün gemacht): deklarierte
  Rolle mit `routing.addressability: keyword` ⇒ in `active`, `sources[role] == "project"`,
  `producers` enthält `handoff.output_contract`, **keine** `active-set.unknown-role`-Warnung;
  `enabled: false` ⇒ nicht in Layer 1, aber kein ERROR; `roles: [developer]`-Whitelist ⇒ Projektrolle
  bleibt aktiv (AC-9, AC-10).
- [ ] Step 2: `merge_project_role_defaults` implementieren — reine Funktion, `dict(framework)`-Kopie,
  Kollisionsprüfung **vor** dem Insert.
- [ ] Step 3: `build_role_map` um den keyword-only Parameter erweitern; die fünf Bestandsaufrufer
  (`agent_sync.py:685-692`, `agents.py:264`, `roles.py:173`, `config.py:2085`, `schema.py:20`) bleiben
  unverändert, bis ihr Task sie bewusst erweitert.
- [ ] Step 4: `python3 -m pytest tests/test_project_role_active_set.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → Teil (a)/(b) grün; `(c)` bleibt rot (S2-T2/S2-T3).
- [ ] Step 5: `python3 -m pytest tests/test_role_config.py -q` bzw. der bestehende Role-Config-Test
  → grün; `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `feat: merge project role metadata into role map`.

**Acceptance:** AC-9 (Merge-/Map-Anteil, Identitätsmap, kein Overwrite), AC-10 (Deklaration mit
`enabled: false` bleibt gültig), D3 (`ProjectRoleCollision` statt Merge).

### Task S2-T2: Aktivmenge, `universe` und Cache-Fingerprint (IC-5, R10)

**Files:** Modify `scripts/lib/roles.py`
**Interfaces:** IC-5. **Produces:** `resolve_active_roles(agent_meta_root: Path, config: dict, *,
require_template: bool = True, template_roles: set[str] | None = None,
warn_sink: list[str] | None = None, project_universe: frozenset[str] | None = None) -> list[str]`;
Layer 1 = `role-defaults`-Keys ∪ Projektrollen mit `enabled is not False` (Whitelist filtert nur
Framework-Rollen, D11); Layer 2 `universe` = `resolve_template_roles(...)` ∪ Projektrollen, ohne die
Warnung „template without role-defaults entry"; `_cached_template_roles`-Schlüssel um einen
Projekt-Fingerprint (sortierte `(role, template-pfad, enabled)`-Tupel) erweitert (`:166-174`).
**Consumes:** `ProjectRoleTemplate`/`iter_project_role_templates` (S1-T1), gemergte Definition
(S2-T1), `warn_sink`-Muster.
**Depends on:** S2-T1, Gate 1–3 · **Parallel:** PG-S2-A (mit S2-T3, S2-T4)

- [ ] Step 1: Im Abschnitt (c) der von S2-T1 angelegten Testdatei **rot** ergänzen (nur lesend
  referenziert, Ownership bleibt S2-T1): Projektrolle ohne `role-defaults`-Eintrag erscheint in
  Layer 1 **und** Layer 2 und erzeugt **keine** „template without role-defaults entry"-Warnung;
  `enabled: false` fällt aus Layer 1, bleibt aber deklariert (AC-9, AC-10).
- [ ] Step 2: **R10-Test rot**: zwei aufeinanderfolgende Läufe im **selben Prozess** mit
  unterschiedlicher Projekt-Config (einmal `auditor`, einmal ohne) liefern unterschiedliche
  Aktivmengen — heute vergiftet der `lru_cache` den zweiten Lauf.
- [ ] Step 3: Implementieren — Layer-1-Union, `project_universe`, Warnungs-Filter; Cache-Schlüssel um
  den Fingerprint erweitern (Alternative: Cache bei gesetztem Projekt-Kontext umgehen, dann im
  Docstring begründen).
- [ ] Step 4: `python3 -m pytest tests/test_project_role_active_set.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → Abschnitt (c) grün, R10-Fall grün.
- [ ] Step 5: `python3 -m pytest tests/ -q -k "active_set or role_routes or roles" 
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 6: Commit `feat: include project roles in the active set`.

**Acceptance:** AC-9 (Aktivmenge), AC-10 (`enabled: false`, Whitelist-Ausnahme), R10 (kein
Cache-Fehlzustand über zwei Läufe im selben Prozess).

### Task S2-T3: `ActiveSet` — `known`, `sources`, `producers` (IC-5)

**Files:** Modify `scripts/lib/active_set.py`
**Interfaces:** IC-5. **Produces:** `compute_active_set(config: dict, agent_meta_root: Path,
project_root: Path, *, warn_sink: list[str] | None = None,
project_roles: Mapping[str, Any] | None = None) -> ActiveSet`; `known` (`:128`) = `role-defaults` ∪
Projektrollen (kein falsches `active-set.unknown-role` `:139`); `sources[role] = "project"` mit
Vorrang **vor** dem Plattform-Test (Kommentar `:146-153` wird eingelöst); `producers` (`:164-169`)
nimmt Projektrollen mit `handoff.output_contract` auf.
**Consumes:** `merge_project_role_defaults` (S2-T1), `resolve_active_roles` (S2-T2);
`project_root` war bisher „reserved for Q16" (`:110`).
**Depends on:** S2-T1, S2-T2 · **Parallel:** PG-S2-A (mit S2-T2, S2-T4)

- [ ] Step 1: Abschnitt (c) der Testdatei **rot** ergänzen (lesend): Rolle in `active`,
  `sources[role] == "project"` (nicht `"1-generic"`), `producers[role]` enthält den
  `output_contract`, keine `unknown-role`-Warnung (AC-9).
- [ ] Step 2: **Rot** für die Contract-Kette: eine Framework-Rolle mit `input_contracts` auf den
  Projektrollen-Contract behält ihren Input (heute würde `delegation_table.py:350-356` ihn still
  entfernen).
- [ ] Step 3: Implementieren — `known`-Union, `sources`-Zuweisung vor dem Plattform-Test,
  `producers`-Erweiterung; Signatur keyword-only erweitern, `project_root` wird erstmals benutzt.
- [ ] Step 4: `python3 -m pytest tests/test_project_role_active_set.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `feat: expose project roles in the active set sources`.

**Acceptance:** AC-9 (`sources`, `producers`, keine falsche Warnung).

### Task S2-T4: Routing-Kette und unverändertes `roles:`-Enum (IC-6)

**Files:** Modify `scripts/lib/delegation_table.py`
**Interfaces:** IC-6. **Produces:** `get_routing_rules(..., *, role_defs: Mapping[str, Mapping[str,
Any]] | None = None) -> dict` — `role_defs=None` ⇒ `load_roles_config(agent_meta_root)["roles"]`
(heute, `:338`); der Sync übergibt die gemergte Definition (IC-4), sonst fehlen Projektrollen in
`routing.rules` und `name_index`, obwohl sie in `target_agents` stehen (`:349`).
**Consumes:** `merge_project_role_defaults` (S2-T1); `addressability`-Semantik `:309-315`.
**Depends on:** S2-T1, Gate 1–3 · **Parallel:** PG-S2-A (mit S2-T2, S2-T3)

- [ ] Step 1: **Rot**: Projektrolle mit `routing_patterns.keywords` erzeugt eine Regel in
  `routing.rules[].agent` und einen `name_index`-Eintrag; ohne Muster erscheint sie nur in
  `target_agents`/`name_index`; `addressability: excluded` funktioniert unverändert; `orchestrator`
  bleibt ausgeschlossen (AC-11 (a)/(b)).
- [ ] Step 2: **Rot** für D5: nach einem Sync ist das `roles:`-Enum in
  `config/project-config.schema.json` **byte-gleich** zu vorher (Projektrolle **nicht** enthalten);
  `update_roles_enum` (`schema.py:33-52`) bleibt unverändert.
- [ ] Step 3: Implementieren — keyword-only `role_defs`, Default-Pfad unverändert; keine neue
  Ablehnungslogik (ein `role_defs`-Key ohne `target_agents`-Eintrag bleibt erlaubt).
- [ ] Step 4: `python3 -m pytest tests/test_project_role_active_set.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` und
  `python3 scripts/sync.py --validate` rc 0.
- [ ] Step 5: Commit `feat: derive routing rules from merged role definitions`.

**Acceptance:** AC-11 (a) Enum byte-gleich, (b) `routing.rules`/`name_index`, D5 (keine
Enum-Mutation), Bestand `tests/`-Role-Routes grün.

### Task S3-T1: Testkontrakt Rendering, Provider, Cleanup (Testautor, rot)

**Files:** Create `tests/test_project_role_render_matrix.py`; Create
`tests/test_project_role_cleanup.py`
**Interfaces:** IC-6/IC-7. **Produces:** Roter Kontrakt für `AGENT_TABLE`-Zeile mit Layer `project`,
`PROJECT_SPECIFIC_AGENTS`-Tabelle (`| Rolle | Kurzbeschreibung | Datei |`), Zwei-Provider-Matrix über
`pc["agents_dir"]`/`pc["agent_ext"]`, Idempotenz/`--check`, symmetrisches Entfernen inkl. Backup,
Managed-Index und zweitem Lauf.
**Consumes:** Fixture-Muster aus `tests/test_collect_sources_project_root.py` (S1-T3);
`registered_provider_names` (`tests/test_collect_sources_parity.py:30`).
**Depends on:** S2-T4, Gate 1–3 · **Parallel:** —

- [ ] Step 1: `tests/test_project_role_render_matrix.py` **rot**: Fixture-Projekt mit
  `project-roles:`-Eintrag ⇒ `AGENT_TABLE` enthält eine Zeile für die Rolle, Layer-Spalte
  `project` (nicht `.meta-config`), Quelle-Spalte = Rollen-Stem; `PROJECT_SPECIFIC_AGENTS` ist nicht
  leer und nennt die Rolle; **ohne** Projektrollen ist der Wert exakt `""` (AC-11 (c)/(d)).
- [ ] Step 2: **Rot** für die Provider-Matrix: zwei aktive Provider (`claude` + `opencode`) ⇒ die Rolle
  liegt in **beiden** `agents_dir`-Verzeichnissen mit providerspezifischem Dateinamen; ein Provider
  mit `agent_ext != ".md"` erzeugt den Dateinamen über `target_filename(..., ext=pc["agent_ext"])`
  (AC-12).
- [ ] Step 3: **Rot** für Idempotenz: zwei Läufe hintereinander ⇒ byte-identische Ausgaben; `--check`
  danach rc 0; manuelles Löschen einer generierten Projektrollen-Datei ⇒ `--check` rc 1 und der
  nächste Sync stellt sie wieder her (AC-16).
- [ ] Step 4: `tests/test_project_role_cleanup.py` **rot**: Deklaration (Datei + Key) entfernen ⇒
  `--check` meldet die Löschung **vorher**, der Sync löscht die Dateien **aller** aktiven Provider,
  ein Backup entsteht, der Managed-Index enthält den Eintrag nicht mehr, ein zweiter Sync ändert
  nichts (AC-13).
- [ ] Step 5: **Rot** für den Kollisions-Cleanup: eine wegen Kollision nicht gerenderte Rolle ist
  nicht in `expected_filenames`; eine früher erzeugte Datei wird als `"role removed from config"`
  aufgeräumt (kein Waisen-Artefakt).
- [ ] Step 6: `python3 -m pytest tests/test_project_role_render_matrix.py
  tests/test_project_role_cleanup.py -q --basetemp=/var/tmp/agent-meta-pytest` → **rot** in den
  genannten Fällen, Bestand unverändert; Commit `test: pin project role render and cleanup contract`.

**Acceptance:** AC-11 (c)/(d) Testanteil, AC-12, AC-13, AC-16 (rot belegt).

### Task S3-T2: Rendering, Provider-Dateiname und Cleanup-Pfad (IC-7, IC-2, IC-10)

**Files:** Modify `scripts/lib/agent_sync.py`
**Interfaces:** IC-7/IC-10. **Produces:** `_resolve_sync_targets` (`:670-699`) übergibt `project_root`
und die geladenen `project_roles` an `collect_sources` (IC-2) und `build_role_map` (IC-4) — einzige
Aufrufstelle mit Projekt-Kontext; `_compose_role_content` und der Provenance-Kommentar arbeiten
pfad-relativierend für Quellen außerhalb `agent_meta_root`; `expected_filenames` (`:2177-2206`) nimmt
den Projektrollen-Namen über die bestehende Rollen-Schleife auf; `plan_agent_cleanup` (PURE) und
`_cleanup_stale_agents` bleiben inhaltlich unverändert; IC-10: `extends` auf Framework-Rollen
erlaubt, `based-on:` im Projekt-Template und `extends` auf eine projektlokale Datei ⇒ Rolle wird
**nicht** komponiert/gerendert.
**Consumes:** IC-1/IC-2/IC-4 aus S1/S2; `resolve_extends_path` (`discovery.py:336-363`, unverändert).
**Depends on:** S3-T1 · **Parallel:** —

- [ ] Step 1: `_resolve_sync_targets` erweitern (zwei Argumente durchreichen); Test aus S3-T1
  (Render-Matrix) wird grün.
- [ ] Step 2: Pfad-Relativierung prüfen und anpassen — `_compose_role_content` und der
  Provenance-Kommentar dürfen keinen `relative_to(agent_meta_root)`-Fehler für einen Projektpfad
  werfen; Fall im Render-Matrix-Test ist vorhanden.
- [ ] Step 3: IC-10 durchsetzen — `extends: "1-generic/developer.md"` komponiert (Tools geerbt);
  `extends: ".meta-config/agents/base.md"` und ein `based-on:` im Projekt-Template führen zum
  Nicht-Rendern (Meldung kommt aus IC-11/S4-T1, hier nur der Render-Stopp). 18 Framework-Pins
  unberührt.
- [ ] Step 4: Cleanup-Pfad nur **lesend** bestätigen: `expected_filenames`/`plan_agent_cleanup`
  unverändert; `tests/test_project_role_cleanup.py` wird grün, ohne neue Cleanup-Mechanik (D4).
- [ ] Step 5: `python3 -m pytest tests/test_project_role_render_matrix.py
  tests/test_project_role_cleanup.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/sync.py --dry-run` und `--check` rc 0 auf dem Framework-Repo.
- [ ] Step 6: Commit `feat: render project roles through the existing sync pipeline`.

**Acceptance:** AC-12 (Provider-Dateiname, beide `agents_dir`), AC-13 (Cleanup ohne neue Mechanik),
AC-16 (Idempotenz), AC-15 (Kompositions-/Ablehnungs-Anteil im Rendering).

### Task S3-T3: Agent-Tabelle, Layer-Label und `PROJECT_SPECIFIC_AGENTS` (IC-6)

**Files:** Modify `scripts/lib/agents.py`; Modify `scripts/lib/config.py`
**Interfaces:** IC-6. **Produces:** `_source_layer(source_path: Path, agent_meta_root: Path) -> str`
liefert `"project"` für einen Pfad außerhalb `agent_meta_root` (statt Elternordner `.meta-config`,
`:240/:243`); `AGENT_TABLE`-Zeile mit Rollen-Stem in der Quelle-Spalte;
`_build_platform_variables(variables: dict, unmapped: list[str], config: dict, agent_meta_root: Path,
active_set: ActiveSet | None = None, *, project_root: Path | None = None) -> None` befüllt
`PROJECT_SPECIFIC_AGENTS` aus der Overrides-Map (`:4068-4070`) und die Strict-Permission-Auflösung
(`:2086`) erhält `project_root`; ohne Projektrollen bleibt der Wert byte-gleich `""`.
**Consumes:** Overrides-Map + gemergte Definition (S1-T3/S2-T1); `AgentTable`-Bestand (`:246-281`).
**Depends on:** S3-T2 · **Parallel:** PG-S3-A (mit S3-T4)

- [ ] Step 1: **Rot** (Render-Matrix): `_source_layer` für einen Projektpfad == `"project"`, für
  `agents/1-generic/x.md` == `"1-generic"` (Bestand unverändert); Tabellenzeile enthält den Rollen-Stem,
  nicht den Projektpfad (AC-11 (c)).
- [ ] Step 2: **Rot**: `PROJECT_SPECIFIC_AGENTS` enthält die Zeile `| auditor | … | auditor.md |`;
  ohne Projektrollen exakt `""`; `tests/test_project_context_injection_render.py`
  (`_GOLDEN_CORPUS_SHA256:950`) bleibt unverändert grün (AC-11 (d), AC-1).
- [ ] Step 3: **Rot** für R11: der Strict-Permission-Scan (`config.py:2086`) sieht eine Projektrolle —
  die Token-/Permission-Sicht ist konsistent zur gerenderten Realität, keine stille Auslassung.
- [ ] Step 4: Implementieren — `_source_layer`-Sonderfall, Tabellenzeile, Platzhalter-Tabelle,
  `project_root`-Durchreichung an beiden `config.py`-Stellen.
- [ ] Step 5: `python3 -m pytest tests/test_project_role_render_matrix.py
  tests/test_project_context_injection_render.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `feat: show project roles in agent table and placeholder`.

**Acceptance:** AC-11 (c) Layer-Label/Stem, (d) Platzhalter, AC-1 (Korpus-Hash unverändert),
R11/R13 (keine stille Auslassung, kein Ordnername als Layer).

### Task S3-T4: `ctx.project_role_errors` und Exit-Vertrag (IC-2, IC-11)

**Files:** Modify `scripts/lib/cli_commands.py`
**Interfaces:** IC-2/IC-11. **Produces:** `ctx.project_role_errors` als Zähler im Sync-Kontext
(Muster `provider_rule_errors:529`), gespeist aus den `log.error("project-role", …)`-Einträgen des
Gates; Common-Tail: bei `ctx.project_role_errors > 0` endet der **normale** Sync mit rc 1
(Muster `:2561-2567`), unabhängig von `--validate`.
**Consumes:** `log.error("project-role", …)` aus S1-T4; `SyncLog`-Fehlerzählung; `--check`-Tail
`:2537-2552` unverändert.
**Depends on:** S3-T2 · **Parallel:** PG-S3-A (mit S3-T3)

- [ ] Step 1: **Rot** (Render-/Cleanup-Kontext oder `test_project_role_audit_doctor.py`-Vorlauf):
  normaler Sync mit Kollision endet rc 1, ohne dass `--validate` aufgerufen wird; ohne Projektrollen
  bleibt rc 0 (AC-7 rc-Anteil).
- [ ] Step 2: **Rot**: `--check` zählt die Kollision als offene Aktion (rc 1), führt aber nichts aus.
- [ ] Step 3: Attribut initialisieren, im Gate-Zähler hochzählen, Common-Tail um den neuen Zähler
  erweitern — Meldungstext analog „N project role error(s) recorded".
- [ ] Step 4: `python3 -m pytest tests/ -q -k "sync or check or validate" 
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0 im Bestand.
- [ ] Step 5: Commit `feat: fail the sync on project role errors`.

**Acceptance:** AC-7 (rc 1 im normalen Sync bei Kollision), Exit-Vertrag unverändert für den Bestand.

### Task S4-T1: Consistency-Modul und Finding-IDs (IC-11)

**Files:** Create `scripts/lib/consistency/project_roles.py`; Modify `scripts/consistency-check.py`;
Create `tests/test_project_role_audit_doctor.py`
**Interfaces:** IC-11. **Produces:** `check_project_roles(project_root: Path) -> list[Finding]` mit der
geschlossenen ID-Liste: `project-role.stem-collision` (ERROR), `.metadata-missing` (ERROR),
`.template-missing` (ERROR), `.invalid-name` (ERROR), `.name-mismatch` (ERROR), `.path-escape` (ERROR),
`.based-on-unsupported` (ERROR), `.project-base-unsupported` (ERROR), `.legacy-path` (WARNING),
`.inventory` (INFO); Registrierung im Import-Block (`consistency-check.py:46-90`) und Aufruf im
Check-Satz; `--root`-Semantik gilt, im Framework-Repo **null** Findings.
**Consumes:** `iter_project_role_templates`/`ProjectRoleError` (S1-T1), `validate_project_roles`
(S1-T2), `Finding`/`Severity` (`lib.consistency.report`); Muster `consistency/discovery.py:1-22`.
**Depends on:** S1-T4, S2-T1, Gate 3 (B2-a) · **Parallel:** —

- [ ] Step 1: Testdatei anlegen; **rot**: Framework-Repo ohne `.meta-config/agents/` ⇒ **null**
  Findings, rc 0 (kein Rauschen).
- [ ] Step 2: **rot**: Duplikat-Stem (`.meta-config/agents/developer.md` +
  `agents/1-generic/developer.md`) ⇒ **genau ein** `project-role.stem-collision` mit **beiden**
  Pfaden, `--validate` rc 1, und der Render läuft weiter (Kollision blockiert nicht, ADR 0009
  D7-Muster) (AC-7 Validate-Anteil).
- [ ] Step 3: **rot**: `metadata-missing`, `template-missing`, `name-mismatch` je ERROR und mit beiden
  Seiten; `invalid-name` für `Contract/Auditor`; `path-escape` für `template: "../x.md"` (AC-4
  Validate-Anteil, AC-8 Finding-Anteil).
- [ ] Step 4: **rot**: `based-on:` im Projekt-Template ⇒ `.based-on-unsupported` (ERROR), kein
  Rendern; `extends:` auf eine projektlokale Datei ⇒ `.project-base-unsupported` (ERROR), kein
  Rendern (AC-15 Finding-Anteil).
- [ ] Step 5: **rot**: `.legacy-path` (WARNING) bei vorhandener `.claude/3-project/<role>.md` ohne
  `-ext`; `.inventory` (INFO) eine Zeile je Projektrolle mit `role`/`rel_source`/`enabled`;
  `--strict` macht die WARNING zu rc 1 (`consistency-check.py:425-428` unverändert).
- [ ] Step 6: Implementieren + registrieren; `python3 -m pytest
  tests/test_project_role_audit_doctor.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün;
  `python3 scripts/consistency-check.py` auf dem Bestand ohne neue Findings; Commit
  `feat: add project role consistency checks`.

**Acceptance:** AC-4 (Validate), AC-7 (Validate), AC-8 (Findings), AC-15 (Findings), AC-11 (Inventar),
Severity-Matrix D12.

### Task S4-T2: `--audit-config` kennt Projektrollen (IC-8)

**Files:** Modify `scripts/lib/config_audit.py`
**Interfaces:** IC-8. **Produces:** `_template_path_for_role(agent_meta_root, role, *,
project_root=None, project_roles=None)` — Reihenfolge `agents/1-generic` (über `discovery.role_path`,
unverändert) → Projektrolle (IC-1); Treffer im Projekt unterdrückt den ERROR „Role '<x>' has no
generic template" (`:355-361`); neue Kategorien `project_role_without_metadata` (ERROR) und
`project_role_metadata_without_template` (ERROR) mit beiden Pfaden; `project_roles_set` (`:336`)
erweitert, damit `:429` (`input_contracts`) nicht fälschlich meldet; ohne `project_root` exakt
heutiges Verhalten.
**Consumes:** `iter_project_role_templates` (S1-T1), `load_project_roles` (S1-T2);
`_BASED_ON_RE` (`:36-41`) bleibt für Framework-Pins unverändert.
**Depends on:** S4-T1 · **Parallel:** PG-S4-B (mit S4-T5)

- [ ] Step 1: **rot**: deklarierte Projektrolle ⇒ **kein** `roles_without_template` (ERROR) für sie;
  Projekt ohne Projektrollen ⇒ Report byte-identisch zu heute (AC-14).
- [ ] Step 2: **rot**: Datei ohne Eintrag ⇒ `project_role_without_metadata`; Eintrag ohne Datei ⇒
  `project_role_metadata_without_template`; beide nennen beide Pfade.
- [ ] Step 3: **rot**: `input_contracts`-Abgleich meldet Projektrollen nicht als „nicht in `roles`";
  Framework-Aufruf ohne `project_root` erzeugt keine neuen Kategorien (Regressionstest).
- [ ] Step 4: Implementieren; Findings bleiben Bericht, der harte Gate ist `--validate` (IC-11)
  bzw. `ctx.project_role_errors` (S3-T4) — Exit-Vertrag unverändert.
- [ ] Step 5: `python3 -m pytest tests/test_config_audit.py tests/test_project_role_audit_doctor.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --audit-config` auf dem
  Bestand ohne neue Findings.
- [ ] Step 6: Commit `feat: audit project role templates`.

**Acceptance:** AC-14 (Audit-Anteil: kein falsches `roles_without_template`, byte-identischer
Bestandsreport), AC-15 (keine falsche `input_contracts`-Meldung).

### Task S4-T3: Doctor-Seed `fixed-in` (IC-9)

**Files:** Modify `config/known-issues.yaml`
**Interfaces:** IC-9. **Produces:** Seed `project-role-not-generated` (`:345-363`) erhält `fixed-in`
mit der Release-Version der Scheibe; `detector` und `message` bleiben **unverändert**, damit der
historische Befund nachvollziehbar bleibt.
**Consumes:** Release-Version aus `README.md:3`/`CHANGELOG.md`; S1–S3 als Beleg, dass der Detektor
nicht mehr feuern kann.
**Depends on:** S4-T1 · **Parallel:** PG-S4-A (mit S4-T4)

- [ ] Step 1: **rot** im Audit-/Doctor-Test: der Detektor `project-role-not-generated` feuert für ein
  Projekt **mit** Projektrolle nicht mehr und `fixed-in` ist nicht `null`.
- [ ] Step 2: `fixed-in` setzen; `detector`/`message`/`fix-hint` unangetastet lassen.
- [ ] Step 3: `python3 scripts/sync.py --validate` rc 0 (Registry bleibt konsistent);
  `python3 -m pytest tests/test_project_role_audit_doctor.py -q` → grün.
- [ ] Step 4: Commit `feat: mark project role doctor seed as fixed`.

**Acceptance:** AC-14 (Doctor-Anteil: Detektor feuert nicht mehr, `fixed-in` gesetzt).

### Task S4-T4: Command-Doku `add-project-role` (IC-9, F-25)

**Files:** Modify `commands/1-generic/add-project-role.md`
**Interfaces:** IC-9. **Produces:** Mode „Override" (`:13`) ersetzt durch die reale zweiteilige
Deklaration (Template `.meta-config/agents/<role>.md` **plus** `project-roles:`-Eintrag); die Zusage
„Sync will never overwrite it" entfällt; Mode „Extension" (`:12`) bleibt der empfohlene Weg für
**bestehende** Rollen; Legacy-Hinweis: `.claude/3-project/<role>.md` ohne `-ext` wird **nicht**
gelesen; `enabled: false` als dokumentierter Opt-out (D11).
**Consumes:** finaler Kontrakt aus S1-T2/S3-T2; IC-11-Finding-Namen für den Fehlerabschnitt.
**Depends on:** S4-T1 · **Parallel:** PG-S4-A (mit S4-T3)

- [ ] Step 1: **rot** (Grep-Guard im Audit-Test): `commands/1-generic/add-project-role.md` enthält die
  Zeichenfolge „Sync will never overwrite it" nicht mehr.
- [ ] Step 2: Override-Abschnitt auf die zweiteilige Deklaration umschreiben; bestehende Struktur und
  Frontmatter des Commands unverändert lassen.
- [ ] Step 3: Fehler-/Legacy-Abschnitt ergänzen — die zehn Finding-IDs aus IC-11 als Tabelle, plus
  Hinweis auf die erwartete `roles:`-Enum-Warnung bei installiertem `jsonschema` (O9).
- [ ] Step 4: `python3 scripts/consistency-check.py` läuft ohne neue Findings für
  `commands/1-generic/`; `python3 scripts/doc-index-check.py --index docs/INDEX.md` unverändert.
- [ ] Step 5: Commit `docs: correct project role command instructions`.

**Acceptance:** AC-14 (Command-Anteil: Grep-Guard, Legacy-Hinweis, kein Override-Versprechen).

### Task S4-T5: IC-10-Durchsetzung und Kompositions-Tests (IC-10, AC-15)

**Files:** Modify `tests/test_project_role_audit_doctor.py` (append); Modify
`scripts/lib/consistency/project_roles.py` (IC-10-Prüfzweige)
**Interfaces:** IC-10. **Produces:** vollständiger Kompositions-Kontrakt: `extends:
"1-generic/developer.md"` (auch `1-generic/<domain>/<role>.md`) komponiert und erbt `tools:`/`patches:`
ohne neue Semantik; `extends: ".meta-config/agents/base.md"` ⇒ `.project-base-unsupported` und kein
Rendern; `based-on:` im Projekt-Template ⇒ `.based-on-unsupported` und kein Rendern; die 18
Framework-Pins bleiben unverändert.
**Consumes:** `resolve_extends_path` (`discovery.py:336-363`, unverändert), Rendering-Stopp aus
S3-T2, Findings aus S4-T1.
**Depends on:** S4-T1, S3-T2 · **Parallel:** PG-S4-B (mit S4-T2)

- [ ] Step 1: **rot**: Fixture-Projektrolle mit `extends: "1-generic/developer.md"` ⇒ gerenderte Datei
  enthält die `tools:` der Framework-Rolle (Komposition findet statt).
- [ ] Step 2: **rot**: `extends: ".meta-config/agents/base.md"` ⇒ ERROR-Finding, **keine** gerenderte
  Datei; `based-on: 1-generic/developer.md@x.y.z` im Projekt-Template ⇒ ERROR-Finding, **keine**
  gerenderte Datei (fail-closed, kein halb komponierter Agent).
- [ ] Step 3: **rot**: `git grep`-Äquivalent über `agents/2-platform/*.md` — die 18 `based-on`-Zeilen
  sind unverändert (N4).
- [ ] Step 4: Fehlende Prüfzweige in `consistency/project_roles.py` ergänzen, falls S4-T1 sie nur
  deklariert hat; `discovery.resolve_extends_path` **nicht** ändern.
- [ ] Step 5: `python3 -m pytest tests/test_project_role_audit_doctor.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0.
- [ ] Step 6: Commit `test: pin project role composition contract`.

**Acceptance:** AC-15 (Komposition ja, projektlokale Base nein, `based-on` nein, 18 Pins unverändert).

### Task S5-T1: ADR 0010 — Projektrollen (D1–D12, B1/B2, IC-20-Abweichung)

**Files:** Create `docs/adr/0010-project-roles.md`
**Interfaces:** D1–D12, AC-17. **Produces:** MADR-minimales ADR mit Kontext (zweite Rollen-Quelle,
11 ICs, 27 Dateien), Entscheidungen D1–D12 (Quelle: Spec-Abschnitt „Entscheidungen", keine neue
erfinden), der **wörtlich zitierten** Abweichung von IC-20 (`…context-profiles-spec.md:1016-1017`
sagt Override, D3 sagt ERROR; Begründung Auto-Commit-Allowlist, Goldens, B1), der festgehaltenen
B1-Auflösung (`0-external` = Quelle, keine Stufe) und der B2-Entscheidung; Konsequenzen (kein
Export, keine UI-Editierbarkeit, kein Override-Bedarf in v1) und Alternativen (B1-b, B2-b, Layer
`3.5-family`).
**Consumes:** alle Scheiben S1–S4 als Beleg; `docs/adr/0009-domain-subfolders.md` als
Nummern-Vorgänger (0010 ist die nächste freie Nummer).
**Depends on:** S4-T5, Gate 2 + Gate 3 (Auflösung muss **entschieden** sein) · **Parallel:** —

- [ ] Step 1: Nummer/Form gegen `0001`–`0009` prüfen; Frontmatter-/Status-Konvention übernehmen.
- [ ] Step 2: D1–D12 je als Entscheidung mit Kontext/Konsequenz schreiben; B1 und B2 als eigene
  Abschnitte mit dem **entschiedenen** Ergebnis (bei B1-a: `0-external` nicht als Override-Stufe).
- [ ] Step 3: IC-20-Abweichung explizit zitieren (beide Stellen), damit ein Leser der alten Spec die
  Semantik nicht falsch erwartet (R12).
- [ ] Step 4: `grep -c "^## " docs/adr/0010-project-roles.md` ≥ 4 (Kontext, Entscheidungen,
  Konsequenzen, Alternativen); Commit `docs: add adr for project roles`.

**Acceptance:** AC-17 (ADR nennt B2-Entscheidung wörtlich und genau eine Override-Ordnung).

### Task S5-T2: Layer-Model — Quelle, keine Stufe

**Files:** Modify `docs/architecture/01-layer-model.md`
**Interfaces:** D1, N3, AC-17. **Produces:** ergänzter Abschnitt „Projektrollen sind eine **Quelle**,
keine Prioritätsstufe": `0-external`/`1-generic`/`2-platform`/`3-project` bleiben die Ordnung
(`:32` wörtlich unverändert), `.meta-config/agents/` ist eine zweite Rollen-Quelle **neben** der
Ordnung, nicht darüber/darunter; Verweis auf ADR 0010.
**Consumes:** ADR 0010 (S5-T1), `frontmatter.py:636`, `rules.py:396-446`.
**Depends on:** S5-T1 · **Parallel:** PG-S5-A (mit S5-T3)

- [ ] Step 1: Abschnitt ergänzen (nicht umschreiben); die bestehende Prioritätstabelle bleibt
  Zeichen für Zeichen stehen.
- [ ] Step 2: Klarstellen, dass ein Projekt-Template keinen Framework-Stem belegen darf (D3/B2-a) und
  dass ein `3-project`-Override für **Extensions** weiterhin gilt.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → unverändert grün
  (`docs/architecture/`-Politik unberührt).
- [ ] Step 4: Commit `docs: state project roles as a source not a stage`.

**Acceptance:** AC-17 (eine Ordnung; keine vierte Stufe behauptet).

### Task S5-T3: B1-a-Textkorrektur in der Regel-Doku

**Files:** Modify `rules/2-platform/agent-meta-architecture.md`
**Interfaces:** B1, AC-17. **Produces:** die Regel-Doku (`:9-11`, `:25-28`) gibt die code-gestützte
Ordnung wieder: `0-external < 1-generic < 2-platform < 3-project`, `0-external` als eigenständige
Rollen-Quelle („added to"), nicht als Override-Stufe; die Kette `… → 0-external (eigenständige
Rollen)` (`:27`) wird entsprechend umformuliert; Belege `frontmatter.py:636`, `rules.py:396-446`,
`01-layer-model.md:11,32` werden zitiert.
**Consumes:** B1-Entscheidung (Gate 2), ADR 0010 (S5-T1), S5-T2.
**Depends on:** B1-Auflösung (Gate 2), S5-T1 · **Parallel:** PG-S5-A (mit S5-T2)

- [ ] Step 1: **Grep-Nachweis zuerst**: `grep -rn "Höchste Priorität" rules/ docs/` zeigt heute die
  B1-Aussage A; der Nachweis nach der Änderung ist AC-17.
- [ ] Step 2: Textkorrektur — **nur** die Prioritätsaussage; der restliche Regeltext bleibt
  unverändert (lazy geladen, kein Always-on-Zuwachs).
- [ ] Step 3: `grep -n "Höchste Priorität" rules/2-platform/agent-meta-architecture.md` liefert keinen
  Treffer mehr; `grep -n "0-external < 1-generic" docs/architecture/01-layer-model.md` bleibt der
  einzige Ordnungs-Satz.
- [ ] Step 4: `python3 scripts/consistency-check.py` rc unverändert; Commit
  `docs: align layer priority wording with code`.

**Acceptance:** AC-17 (`git grep -n "Höchste Priorität"` findet keine zweite Aussage neben
`01-layer-model.md:32`).

### Task S5-T4: Doku-Index und Abschlussverifikation

**Files:** Modify `docs/INDEX.md`
**Interfaces:** AC-17 (Trace), Artifact-Locations. **Produces:** je eine Zeile für
`docs/specs/2026-12-14-project-roles-958-spec.md` und
`docs/plans/2026-12-14-project-roles-958-plan.md`; `## specs (n)`/`## plans (n)`-Zähler konsistent;
kein weiterer Index-Eintrag.
**Consumes:** alle Tasks S1–S5.
**Depends on:** S5-T2, S5-T3 · **Parallel:** —

- [ ] Step 1: Zeilen ergänzen, Zähler fortschreiben — keine Doppelzeile, kein Reorder.
- [ ] Step 2: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine
  `doc-index.missing-entry`-Findings für Spec und Plan.
- [ ] Step 3: Gesamtverifikation ausführen (Kommandos unten, S5-Block), inkl.
  `python3 -m pytest -q --basetemp=/var/tmp/agent-meta-pytest`.
- [ ] Step 4: Golden-/Migrationsnachweis **durch Orchestrator/`git`-Rolle** (der Planer führt kein Git
  aus): `git diff --stat -- tests/fixtures/topology-golden tests/fixtures/slimming-golden
  tests/fixtures/compact-golden tests/fixtures/ac01-baseline standalone/agents` ist leer;
  `git diff --diff-filter=RD --name-only -- agents/` ist leer; `git diff -- agents/2-platform` zeigt
  keine `based-on`-Zeile.
- [ ] Step 5: Plan-Status fortschreiben; Commit `docs: index project roles spec and plan`.

**Acceptance:** AC-17 (Trace vollständig, Framework-Repo rendert byte-identisch), AC-1 (Goldens ohne
Diff), N4 (keine `based-on`-Änderung).

## Verifikations-Kommandos je Scheibe

Grundlauf je Scheibe (alle fünf):

```
python3 scripts/sync.py --dry-run
python3 scripts/sync.py --check
python3 scripts/sync.py --validate
python3 scripts/consistency-check.py
python3 scripts/doc-index-check.py --index docs/INDEX.md
```

- **S1:** `python3 -m pytest tests/test_project_role_discovery.py
  tests/test_collect_sources_project_root.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  Regressionsanker `python3 -m pytest tests/test_collect_sources_parity.py
  tests/test_frontmatter_collision_warning.py tests/test_discovery_helper.py -q
  --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --validate` rc 0 (Framework-Repo
  ohne `.meta-config/agents/` ⇒ keine neuen Findings).
- **S2:** `python3 -m pytest tests/test_project_role_active_set.py -q
  --basetemp=/var/tmp/agent-meta-pytest` · `python3 -m pytest tests/ -q -k "active_set or role or
  routing or delegation" --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --dry-run`
  (kein Diff in generierten Agenten).
- **S3:** `python3 -m pytest tests/test_project_role_render_matrix.py
  tests/test_project_role_cleanup.py tests/test_project_context_injection_render.py -q
  --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --dry-run` und `--check` rc 0 ·
  `git diff --stat -- standalone/agents` leer (durch Orchestrator).
- **S4:** `python3 -m pytest tests/test_project_role_audit_doctor.py tests/test_config_audit.py -q
  --basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/consistency-check.py` (Bestand ohne neue
  Findings, Framework-Repo null Projektrollen-Findings) · `python3 scripts/sync.py --audit-config` ·
  Grep-Guard `grep -c "Sync will never overwrite it" commands/1-generic/add-project-role.md` == 0.
- **S5:** `python3 -m pytest -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `git grep -n "Höchste Priorität"` (genau eine Ordnung) · `git grep -c "project_role_errors"` ·
  `python3 scripts/doc-index-check.py --index docs/INDEX.md` · `git diff --stat` gegen die
  Golden-Stichproben (durch Orchestrator/`git`).

## Risiko- und Blast-Radius

- **R-P1 `lru_cache`-Vergiftung (gemessen, R10):** `_cached_template_roles` ist auf
  `(agent_meta_root, platforms)` gecacht (`roles.py:166-174`). Ein zweiter Lauf mit anderer
  Projekt-Config im selben Prozess (Admin-Server, Test-Suite) erhielte eine **veraltete** Aktivmenge —
  ein stiller Fehlzustand. Minderung: Fingerprint im Cache-Schlüssel oder Cache-Bypass bei
  Projekt-Kontext (`S2-T2`), eigener Zwei-Läufe-Test. Restrisiko: gering, aber der Fehler wäre ohne
  Test unsichtbar.
- **R-P2 Stille Auslassung in `_build_platform_variables`/Strict-Scan (R11):** `_build_platform_variables`
  hat heute **kein** `project_root` (`config.py:3971-3993`), `config.py:2086` ruft `collect_sources`
  ohne Projekt-Kontext. Ohne `S3-T3` wären Token-/Permission-Sicht und `PROJECT_SPECIFIC_AGENTS`
  inkonsistent zur gerenderten Realität — ohne Fehlermeldung. Minderung: `S3-T3` mit eigenem
  R11-Test; AC-11 (d). Restrisiko: mittel (zweiter Aufrufpfad, leicht zu übersehen).
- **R-P3 12 `collect_sources`-Aufrufstellen in 10 Modulen (R1):** jeder Aufrufer reagiert anders auf
  eine zweite Quelle; `tests/test_collect_sources_parity.py:36-47` pinnt die Zählung. Minderung:
  keyword-only Default `None`, nur `agent_sync._resolve_sync_targets` (und der Strict-Pfad) setzen die
  neuen Argumente, Guard-Test AC-1/AC-5, Bestandstest bleibt im S1-Grundlauf. Restrisiko: mittel.
- **R-P4 18 `based-on`-Pins und globale Stem-Eindeutigkeit (R2, B2):** eine Projektrolle mit
  Framework-Stem bricht die Eindeutigkeit. Minderung: D3 (ERROR) + `S1-T4` + `S4-T1` +
  `S4-T5`-Pin-Nachweis; kein Task schreibt in `agents/2-platform/**`. Restrisiko: gering, **nur bei
  B2-a gültig** — B2-b invalidiert den Schnitt.
- **R-P5 Containment durch zweiten Lese-Root (R4):** das Projekt-Root wird zweite Lese-Quelle;
  Symlinks/Traversal könnten Dateien außerhalb einziehen; Schreibziele dürfen sich nicht verschieben.
  Minderung: projekt-relative Pfade, `realpath`-Prüfung unter `project_root`, Schema-Pattern
  (`:4410`), AC-3/AC-4, Schreiben ausschließlich in bestehende Provider-`agents_dir`. Konvention,
  keine Security Boundary (N11). Restrisiko: mittel.
- **R-P6 Enum-Regeneration und Schema-Warnung (R6, D5, F-33):** `schema.py:1-52` regeneriert das
  `roles:`-Enum bei jedem Sync; Projektrollen kann es strukturell nicht enthalten. Bei installiertem
  `jsonschema` sieht der Nutzer eine Warnung für eine **korrekte** Deklaration (O9). Minderung: keine
  Enum-Mutation (AC-11 (a) als Byte-Vergleich), sync-seitige Validierung als harte Instanz, Doku nennt
  die Warnung als erwartet (`S4-T4`). Restrisiko: mittel (Irritation, kein Datenfehler).
- **R-P7 Golden-Churn inkl. `_GOLDEN_CORPUS_SHA256` (R3):** `topology-golden/`, `slimming-golden/`,
  `compact-golden/`, `standalone/agents/**` und der Korpus-Hash
  (`tests/test_project_context_injection_render.py:950`) sind der Regressionsnachweis. Minderung:
  Z6/AC-1 als Invariante, `PROJECT_SPECIFIC_AGENTS` byte-gleich `""` ohne Projektrollen (`S3-T3`),
  Golden-Lauf je Scheibe; **kein** Re-Baseline. Restrisiko: gering, sofern AC-1 existiert.
- **R-P8 Trace-Konflikt IC-20 vs. D3 (R12):** IC-20 (`…context-profiles-spec.md:1016-1017`) sieht für
  gleichen Stem **Override** vor, D3 sagt **ERROR** (Stem-Kollision). Wer die alte Spec liest,
  erwartet Override-Semantik. Minderung: `S5-T1` zitiert beide Stellen wörtlich, Spec §1.1 markiert
  die Abweichung; `S4-T1` prüft die ERROR-Variante. Restrisiko: gering.
- **R-P9 Registry-/Doku-Doppelpflege:** `config/known-issues.yaml`, `commands/1-generic/add-project-role.md`,
  `docs/INDEX.md` und ADR beschreiben denselben Zustand. Minderung: `S4-T3`/`S4-T4`/`S5-T1`/`S5-T4`
  liegen in derselben Scheibenfolge, Grep-Guards in AC-14/AC-17; kein Task ändert zwei dieser Dateien
  gleichzeitig außer `S5-T4` (nur Index).
- **R-P10 Datei-Gap `scripts/lib/consistency/frontmatter.py:111`:** IC-10 nennt diese Datei
  (`_BASED_ON_RE`-Kontext), sie steht **nicht** in der 27-Datei-Liste der Spec. Der Plan lässt sie
  unverändert (rein lesend) und legt die `based-on`-Ablehnung in `consistency/project_roles.py`
  (`S4-T1`/`S4-T5`). Bestätigt der User eine Änderung dort, ist sie eine **28.** Datei und ein eigener
  Task — siehe Offene Punkte.
- **R-P11 Provider-Matrix-Drift (R14):** ein Provider mit `agent_ext != ".md"` (z. B. `.toml`) erzeugt
  einen Dateinamen, den der Cleanup nur kennt, wenn er über `target_filename(role, role_map,
  ext=pc["agent_ext"])` gebildet wird. Minderung: `S3-T2`/AC-12 prüfen zwei Provider inkl.
  abweichender `agent_ext`; `S3-T1` pinnt den Fall.
- **R-P12 Parallelarbeit:** `S5-T3` berührt `rules/2-platform/agent-meta-architecture.md`; fremde
  Regelarbeit an `rules/2-platform/**` würde kollidieren. Minderung: `S5-T3` liegt zuletzt, ist eine
  Textkorrektur weniger Zeilen, und `S5-T4` ist der einzige `docs/INDEX.md`-Schreiber.

## Nicht-Ziele

- **Kein Familien-/Kanon-Rollen-Bau (#877):** F2/Andockpunkt/O4 sind ein eigener Schnitt; dieser Plan
  benennt nur die Schnittstelle (globale Stem-Eindeutigkeit, `sources`).
- **Kein neues Top-Level-Layer** (`3.5-family`, `2.5-subplatform`, `4-…`): durch ADR 0009 D12
  ausgeschlossen; Projektrollen sind eine **Quelle**, keine Prioritätsstufe (N3/D1).
- **Keine physische Migration** von Framework-Templates, kein `git mv`, kein Rename/Delete unter
  `agents/`, keine Änderung an `agents/2-platform/*.md` (18 Pins, N4).
- **Keine Provider-Sonderlogik:** kein `if provider ==`; Ausgabe nur über `pc["agents_dir"]`/
  `pc["agent_ext"]` (N5).
- **Kein Standalone-/Hermes-Export** von Projektrollen und **kein** Admin-UI-Editor (N6/D10);
  `standalone/agents/**` bleibt byte-identisch.
- **Keine projektlokalen Composition-Basen** und **kein** `based-on:` in Projektrollen (N8/D8).
- **Kein Projekt-Override** einer Framework-Rolle (D3/N7) und keine Änderung der Prioritäts-Tabelle
  vor dem B1-Fix.
- **Kein `role-defaults`-Overlay (#832):** der Metadaten-Merge funktioniert ohne ihn (N10); landet
  #832 vorher, ist er Transport, keine Voraussetzung.
- **Keine Mutation des `roles:`-Enums** im getrackten Framework-Schema (D5/N9).
- **Keine Implementierung durch diesen Plan:** er ändert außer sich selbst keine Datei; kein Commit,
  kein Push, kein PR, kein `gh`.

## Offene Punkte

1. **B1 — Prioritäts-Doku-Widerspruch (Gate 2, MENSCH, vor S1):** Arbeitsannahme **B1-a**
   (`0-external < 1-generic < 2-platform < 3-project`, `0-external` = Quelle, keine Stufe).
   Auflösung B1-b verschiebt `S5-T3` von Textkorrektur zu Code-Schnitt, ändert AC-17-Grep-Ziel und
   ADR 0010 (D1/D3) und **invalidiert** den Task-Schnitt von `S1-T3`/`S1-T4`/`S3-T2`. B1-c ist von
   der Spec abgelehnt.
2. **B2 — globale Stem-Eindeutigkeit für die neue Quelle (Gate 3, MENSCH, vor S1):** Arbeitsannahme
   **B2-a** (Bestätigung). B2-b (projekt-scoped) kippt D3, macht aus `S1-T4` einen Override-Merge,
   entfernt `project-role.stem-collision` aus `S4-T1`, erzwingt Override-Semantik inkl.
   Auto-Commit-Allowlist und **invalidiert** den Schnitt.
3. **O1 — Deklarationsform: entschieden (D7/IC-3),** im Plan als `S1-T2` umgesetzt; keine
   Nachfrage.
4. **O2 — Stem-Kollision: entschieden (D3),** vorbehaltlich B2-a; `S1-T4`/`S4-T1`.
5. **O3 — `extends:`/`based-on:`: entschieden (D8),** `S3-T2`/`S4-T5`.
6. **O4 — Cleanup-Ort: entschieden (D4),** `S3-T2` nutzt den bestehenden Pfad, keine neue Mechanik.
7. **O5 — `add-project-role` reparieren: entschieden (D9),** `S4-T4`.
8. **O6 — Standalone/Admin-UI: entschieden (D10),** kein Export, UI v1 read-only; kein Task.
9. **O7 — Plan-Zeilen-Verweis (offen, Doku):** `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:87`
   nennt `project-roles-958.md`, real ist `docs/concepts/2026-12-14-project-roles-958-concept.md`.
   Die Zeile ist auf den realen Pfad zu ziehen (kein Codebezug). **Dieser Plan führt sie als
   Nacharbeitspunkt außerhalb der 27 Dateien** — bewusst kein Task, weil die Datei nicht im
   Spec-Schnitt liegt; bei Freigabe entweder als zusätzliche Doku-Zeile in `S5-T4` oder als eigener
   Mini-Schnitt zu führen.
10. **O8 — filtert die `roles:`-Whitelist Projektrollen?** Default **nein** (D11/f1), umgesetzt in
    `S2-T2`, geprüft in AC-10. Offen zur Bestätigung, weil es das Aktivierungsmodell berührt.
11. **O9 — Enum-Warnung (F-33) bei korrekter Deklaration:** Default **ja und erwartet** (D5); die
    Doku (`S4-T4`) nennt sie als bekannte, harmlose Warnung; kein Suppress-Mechanismus (eigener
    Schnitt). Offen zur Bestätigung.
12. **O10 (neu, Plan) — Brücke `ctx.project_role_errors`:** IC-2 fordert den Zähler im Gate, IC-11 den
    Exit-Vertrag. Der Plan realisiert die Brücke über `log.error("project-role", …)` (S1-T4) und den
    Zähler im Sync-Tail (`S3-T4`). Bestätigt der User stattdessen einen Rückgabewert aus
    `collect_sources`, ändert sich nur `S1-T4`/`S3-T4`, nicht der Schnitt.
13. **O11 (neu, Plan) — Datei-Gap `scripts/lib/consistency/frontmatter.py:111`:** IC-10 nennt die
    Datei, die 27-Datei-Liste nicht. Der Plan lässt sie unverändert; eine Änderung wäre eine 28. Datei
    (R-P10) und braucht eine Spec-Nachbesserung oder eine ausdrückliche Freigabe.
14. **O12 (neu, Plan) — Testdatei-Zuschnitt S1:** die Spec nennt `tests/test_project_role_discovery.py`
    für AC-2/3/4; der Plan legt dort zusätzlich die IC-3-Fälle (AC-6/AC-8) ab, um bei 27 Dateien zu
    bleiben. Alternative (eigene Schema-Testdatei) wäre eine 28. Datei.

## Self-Review (AC → IC → Task)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-2 | S1-T3, S3-T3 | `tests/test_collect_sources_project_root.py` (identische Map, `project_root=None`-Guard), `test_project_context_injection_render.py` (Korpus-Hash unverändert) |
| AC-2 | IC-1 | S1-T1 | Fixture `auditor.md`/`_note.md`/`auditor-ext.md`/`sub/other.md`; genau ein Template, deterministisch |
| AC-3 | IC-1 | S1-T1 | `([], [])` ohne Verzeichnis, `ProjectRoleError` bei `chmod 000`, Symlink einmal gewarnt |
| AC-4 | IC-1, IC-11 | S1-T1, S4-T1 | `path-escape`-Issue ohne Template; `project-role.path-escape` (ERROR, rc 1) |
| AC-5 | IC-2 | S1-T3 | `inspect.signature` (keyword-only, Default `None`); `project_root=` nur in `_resolve_sync_targets` + Strict-Pfad; 12 Aufrufstellen-Pin grün |
| AC-6 | IC-3 | S1-T2 | Schema-Matrix + `load_project_roles` (fehlende Datei ⇒ `{}`); `additionalProperties: false`, Key-/`template`-Pattern |
| AC-7 | IC-2, IC-4, IC-11 | S1-T4, S4-T1, S3-T4 | Drop statt Override mit beiden Pfaden; genau ein `stem-collision`; rc 1 im normalen Sync |
| AC-8 | IC-1, IC-3, IC-11 | S1-T1, S1-T4, S4-T1 | drei einseitige Deklarationen als Issue **und** Finding, kein Rendern, beide Seiten genannt |
| AC-9 | IC-4, IC-5 | S2-T1, S2-T2, S2-T3 | `active`, `sources == "project"`, `producers`, keine `unknown-role`-Warnung |
| AC-10 | IC-4, IC-5 | S2-T1, S2-T2 | `enabled: false` ⇒ nicht Layer 1, kein ERROR; `roles: [developer]` filtert Projektrolle nicht |
| AC-11 | IC-5, IC-6 | S2-T4, S3-T1, S3-T3 | (a) Enum byte-gleich, (b) `routing.rules`/`name_index`, (c) Tabelle mit Layer `project`, (d) Platzhalter ≠ `""` |
| AC-12 | IC-7 | S3-T1, S3-T2 | zwei Provider, beide `agents_dir`, `agent_ext`-Dateiname, kein `if provider` |
| AC-13 | IC-7 | S3-T1, S3-T2 | `--check` meldet vorher, Sync löscht alle Provider-Dateien, Backup, Index, idempotent |
| AC-14 | IC-8, IC-9 | S4-T2, S4-T3, S4-T4 | kein `roles_without_template`; Detektor feuert nicht, `fixed-in` gesetzt; Grep-Guard im Command |
| AC-15 | IC-10, IC-11 | S4-T5, S4-T1, S3-T2 | Framework-`extends` komponiert; projektlokale Base und `based-on` ⇒ ERROR, kein Rendern; 18 Pins unverändert |
| AC-16 | IC-7 | S3-T1, S3-T2 | zwei Läufe byte-identisch, `--check` rc 0, Löschen + Sync stellt wieder her |
| AC-17 | B1, B2, D1 | S5-T1, S5-T2, S5-T3, S5-T4 | ADR 0010 nennt B2 wörtlich; genau eine Ordnung im Grep; Framework-Repo byte-identisch |

**Datei-Abdeckung (27/27).**
S1: `scripts/lib/discovery.py` (S1-T1), `scripts/lib/project_roles.py` (S1-T2),
`config/project-config.schema.json` (S1-T2), `scripts/lib/frontmatter.py` (S1-T3, S1-T4),
`tests/test_project_role_discovery.py` (S1-T1, S1-T2), `tests/test_collect_sources_project_root.py`
(S1-T3, S1-T4).
S2: `scripts/lib/role_config.py` (S2-T1), `scripts/lib/roles.py` (S2-T2),
`scripts/lib/active_set.py` (S2-T3), `scripts/lib/delegation_table.py` (S2-T4),
`tests/test_project_role_active_set.py` (S2-T1).
S3: `scripts/lib/agent_sync.py` (S3-T2), `scripts/lib/agents.py` (S3-T3), `scripts/lib/config.py`
(S3-T3), `scripts/lib/cli_commands.py` (S3-T4), `tests/test_project_role_render_matrix.py` (S3-T1),
`tests/test_project_role_cleanup.py` (S3-T1).
S4: `scripts/lib/consistency/project_roles.py` (S4-T1, S4-T5), `scripts/consistency-check.py` (S4-T1),
`scripts/lib/config_audit.py` (S4-T2), `config/known-issues.yaml` (S4-T3),
`commands/1-generic/add-project-role.md` (S4-T4), `tests/test_project_role_audit_doctor.py` (S4-T1,
S4-T5).
S5: `docs/adr/0010-project-roles.md` (S5-T1), `docs/architecture/01-layer-model.md` (S5-T2),
`rules/2-platform/agent-meta-architecture.md` (S5-T3), `docs/INDEX.md` (S5-T4).

**Ownership-/Barrieren-Disziplin.** Neue Testdateien haben genau einen Autor: `S1-T1`
(`test_project_role_discovery.py`), `S1-T3` (`test_collect_sources_project_root.py`), `S2-T1`
(`test_project_role_active_set.py`), `S3-T1` (beide S3-Testdateien), `S4-T1`
(`test_project_role_audit_doctor.py`). Nachfolgende Tasks lesen diese Dateien nur und belegen dort
ihre Fälle. Parallel-Gruppen ausschließlich bei disjunkter Dateiliste: **PG-S2-A** {S2-T2, S2-T3,
S2-T4} · **PG-S3-A** {S3-T3, S3-T4} · **PG-S4-A** {S4-T3, S4-T4} · **PG-S4-B** {S4-T2, S4-T5} ·
**PG-S5-A** {S5-T2, S5-T3} → **5 Gruppen, 10 Tasks**. Alle übrigen Tasks sind kettengebunden.

**Verbleibende Vorbehalte.** Gate 1 (Spec + Plan `APPROVED`), Gate 2 (B1) und Gate 3 (B2) sind
**offen**; die Arbeitsannahmen B1-a und B2-a sind im Text als solche markiert. Kippt eine der beiden
Annahmen, ist der Task-Schnitt neu zu schneiden (Abschnitte „Ausführungs-Gate"). Kein Task fasst
`agents/**`, `standalone/**`, `standalone.py`, `schema.py` oder die Golden-Fixtures an.
