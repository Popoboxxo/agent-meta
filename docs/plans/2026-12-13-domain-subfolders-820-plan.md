# Domänen-Unterordner unter `agents/1-generic` (#820) Implementation Plan

> Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.
> Rev. 1 (2026-12-13): Ersterstellung; Task-Schnitt gegen die Spec (9 ICs, 16 ACs, D1–D12) gelegt.
> Rev. 2 (2026-12-14): OQ-1 und OQ-3 entschieden (Gate 2 und Gate 4 erfüllt), Freigabe erteilt;
> Task-Blöcke und Task-Nummern unverändert.
> Rev.: 2 · Issue: #820 · Datum: 2026-12-13
> Klassifikation: **XL** — 37 handgeschriebene Dateien, davon **12 neu**; **0 physisch verschobene Templates**.
> Ausgeliefert in **6 Scheiben**: S1 6 · S2 6 · S3 6 · S4 8 · S5 4 · S6 7 → **5 × M + 1 × L** (S6 = L), alle
> Scheiben zusammen XL. S2–S5 setzen S1 voraus.
> Basis: `agent-meta` v2.0.0-beta.17 (`README.md:3`); Arbeitsbaum-Stand 2026-12-13. Keine Git-Werkzeuge in
> dieser Plan-Runtime — alle Zeilenanker sind Spec-Anhang A entnommen und wurden hier nicht neu gemessen.
> **Trace-Anker:** `spec-id: SPEC-domain-subfolders-820`

**Goal:** Die Fähigkeit „Domänen-Unterordner unter `agents/1-generic`" als additiven, provider-agnostischen
Contract einziehen — genau **ein** Discovery-Helper (`iter_role_templates`) als einzige Rollen-Wahrheit,
Verankerung im zentralen Gate `collect_sources()`, laut werdende Eindeutigkeit, subpath-fähige
`based-on:`-Pins, flach bleibende Exporte und `domain/role`-Adressierbarkeit in der Admin-UI.
**Keine Datei wird verschoben** (D10) — der Slice macht #820 „fähig", nicht „angewendet".

**Architecture:** Neues stdlib-only Modul `scripts/lib/discovery.py` (IC-1) trägt `RoleTemplate`,
`iter_role_templates`, `role_path`, `validate_role_id`, `domain_of_rel`, `find_duplicate_stems`,
`load_domains` und `resolve_extends_path`. `frontmatter.collect_sources` bleibt das **einzige** Gate
(IC-2) und konsumiert nur noch — die 12 Aufrufstellen (Anhang A) laufen unverändert mit. Alle übrigen
Konsumenten (`standalone`, `hermes_export`, `auto_commit`, `config_audit`, `consistency/*`, `admin-server`)
ersetzen ihren eigenen Pfadbau durch `role_path`/`iter_role_templates`; kein sechster Varianten-Glob.

**Tech Stack:** Python 3 (Stdlib, `pathlib`/`re`/`dataclasses`/`typing`), PyYAML (einzige dokumentierte
Runtime-Ausnahme), pytest, `sync.py` (dry-run/validate), `scripts/consistency-check.py`, Markdown/YAML
(ADR, Docs, Rule).

**Spec:** `docs/specs/2026-12-13-domain-subfolders-820-spec.md` — `spec-id: SPEC-domain-subfolders-820`

## Ausführungs-Gate (bindend, vor jedem Task)

- **Gate 1 — Spec + Plan `APPROVED`: erfüllt (2026-12-14).** Spec und Plan tragen `Status: APPROVED
  (2026-12-14)`; die Freigabe hat der User am 2026-12-14 erteilt. Kein weiterer Schritt offen — `S1-T1`
  ist startfähig.
- **Gate 2 — OQ-1 (Startinhalt `config/domains.yaml`) vor S1: entschieden (2026-12-14).** Der User hat
  `[se, knowledge]` festgelegt (nicht leer; Beleg: `config/role-defaults.yaml` 14× `group: se`, 7×
  `group: knowledge`). Verbindlich für `S1-T2` und für die Fixture-Daten in `S1-T1`/`S4-T1`; die
  Alternative „leer" ist damit abgelehnt und kehrt den Default von `discovery.unknown-domain-folder`
  nicht mehr um.
- **Gate 3 — OQ-2 ist *kein* Gate dieses Plans:** Zeitpunkt und Zuschnitt der physischen Neu-Clusterung
  (eigene Migrations-Spec vs. Sammel-PR) sind **außerhalb** dieses Plans (D10) — vom User bestätigt
  (2026-12-14) als Nicht-Ziel. OQ-2 wird hier nur als Nicht-Ziel zitiert, nie als Vorbedingung geprüft.
- **Gate 4 — OQ-3 (Bedarf für Tiefe 2) vor S1: entschieden (2026-12-14).** Der User hat **genau eine
  Ebene** festgelegt: `MAX_DEPTH = 1`, `max_depth > 1` ist ungültig, Tiefe 2 (`se/backend/…`) ist nicht
  unterstützt und wird bei Fund als Validierungsfehler gemeldet (D1). Die Helper-Signatur bleibt damit
  schlank (`max_depth: int = MAX_DEPTH`) und die Admin-UI-ID-Grammatik (`validate_role_id`) unverändert;
  `S1-T1` schreibt seinen Testtext gegen diesen Contract.

## Global Constraints

- **Provider-agnostisch:** kein `if provider ==`-Vergleich, keine provider-spezifische Verzweigung; Änderungen
  wirken über alle Provider gleich (N9, `provider-agnostic`-Skill).
- **Keine Datei verschieben (D10, N5):** kein `git mv` unterhalb `agents/1-generic/`, kein Rename/Delete
  dort; `based-on`-Zeilen in `agents/2-platform/*.md` bleiben byte-gleich (AC-16).
- **Genau ein Discovery-Helper:** `iter_role_templates` ist die einzige Stelle mit einem Rollen-Glob; kein
  sechster Varianten-Glob, kein `"1-generic"/f"{role}.md"`-Pfadbau außerhalb von `discovery.py` (AC-14).
- **Verankerung statt Consumer-Umbau:** die 12 Aufrufstellen von `collect_sources()` bleiben unverändert;
  Änderungen an `collect_sources` beschränken sich auf Schritt 1 (`setdefault`, Determinismus, IC-2).
- **`stem` bleibt Rollenidentität (D2):** `role == f.stem`, global eindeutig über alle Domänen; keine
  qualifizierten Rollennamen in Prompts, Configs oder Pins; `domain/role` ist nur Adressform.
- **Flache Ausgabedateinamen bleiben (D8):** `standalone/agents/<role>.md`, `roles/agent-meta-<role>/SKILL.md`,
  `manifest.yaml` → `roles.<role>`; `rel_source` erscheint nur in Meldungen/Metadaten.
- **Keine neuen Always-on-Platzhalter:** kein neuer Platzhalter in doppelten geschweiften Klammern, kein neuer Key in
  `platform-configs/*`, `config/project-config.schema.json` oder `config/role-defaults.yaml` (N11).
- **Kein Golden-Churn (AC-15):** `tests/fixtures/topology-golden/**`, `slimming-golden/**`,
  `compact-golden/**`, `standalone/agents/**`, `tests/fixtures/ac01-baseline/**` bleiben byte-identisch.
- **Fail-closed statt still:** ein unlesbares Rollenverzeichnis wirft `DiscoveryError`; kein leeres
  Ergebnis, kein `continue` ohne Finding (IC-1, IC-3, IC-4).
- **Ein Commit pro Task**, Conventional Commits, Englisch, erste Zeile ≤ 72 Zeichen, kein BOM; Tests grün
  vor dem Commit. pytest mit `--basetemp=/var/tmp/agent-meta-pytest`.
- **Ownership:** parallel laufende #676-P3-Arbeit an `rules/2-platform/hacs-*.md`, `agents/2-platform/hacs-*.md` und
  `tests/test_platform_hacs_preset.py` wird von keinem Task berührt; gemeinsame Berührungspunkte sind nur
  `docs/INDEX.md` und `CHANGELOG.md` (S6, zuletzt).

## File Structure

Zählung: **37 Dateien** = 6 + 6 + 6 + 8 + 4 + 7; **12 neu** (`scripts/lib/discovery.py`,
`config/domains.yaml`, `scripts/lib/consistency/discovery.py`, `docs/adr/0009-domain-subfolders.md`,
8 Testdateien), 25 geändert, 0 verschoben.

**S1 — Discovery-Kern und Allowlist (6)**

- Create `scripts/lib/discovery.py` — IC-1/IC-5/IC-9: `RoleTemplate`, `iter_role_templates`,
  `role_path`, `validate_role_id`, `domain_of_rel`, `find_duplicate_stems`, `load_domains`,
  `resolve_extends_path`, `DiscoveryError`, `MAX_DEPTH=1`. → AC-1, AC-2, AC-3
- Create `config/domains.yaml` — IC-9: Allowlist mit `domains: [se, knowledge]` (Startinhalt per Gate 2
  entschieden, 2026-12-14). → AC-13
- Modify `scripts/lib/frontmatter.py` — IC-2: Schritt 1 in `collect_sources` (`:648-654`) delegiert an
  `iter_role_templates`, `setdefault`, WRAPPER-Skip bleibt. → AC-1, AC-4
- Create `tests/test_discovery_helper.py` — IC-1: Depth 0/1 plus Ablehnung von Tiefe 2, `_`-Skip, Symlink-Skip, Dot-Ordner,
  `DiscoveryError`, `validate_role_id`-Matrix, Determinismus. → AC-1, AC-2, AC-3
- Create `tests/test_collect_sources_parity.py` — IC-2: Mengengleichheit alt/neu auf dem echten Repo und
  auf Fixture-Baum inkl. Render-Fall. → AC-1, AC-4, AC-5
- Create `tests/test_config_domains_allowlist.py` — IC-9: `load_domains`-Fehlerpfade, leer = fail-closed.
  → AC-13

**S2 — Pin- und Auflösungs-Contract (6)**

- Modify `scripts/lib/config_audit.py` — IC-4: `_BASED_ON_RE` mit optionalem `domain/`-Präfix, `_stem_of`
  (`:408`), `based-on.unresolved`/`based-on.invalid` statt der beiden stillen `continue` (`:406-407`,
  `:412-415`); **derselbe** Task zieht die IC-8-Zeilen dieser Datei nach (`_template_path_for_role`
  `:69-71`, `_collect_template_files` `:189-196`, `templates_without_default` `:327-341`), weil die Spec
  die Datei nur in S2 führt und `tests/test_discovery_single_source.py` (S4) sie sonst rot sieht.
  → AC-6, AC-7, AC-12
- Modify `scripts/lib/subagent_permissions.py` — IC-5: `agent_meta_root / extends` (`:142-144`) durch
  `resolve_extends_path` ersetzen (Behebung K5). → AC-8
- Modify `tests/test_conventions_platform_cascade.py` — IC-4: `_BASED_ON_RE`-Duplikat (`:71-73`) durch
  Import aus `config_audit` ersetzen. → AC-6
- Create `tests/test_based_on_subpath.py` — IC-4: Subpath-Pin matcht/stale/unresolved/invalid; die 18
  flachen Bestands-Pins liefern identischen Stem/Version. → AC-6, AC-7
- Create `tests/test_extends_nested_parity.py` — IC-5: gleicher `Path` aus `agent_sync` und
  `subagent_permissions`, Fixture-Basis unter `agents/1-generic/<domain>/`, Traversal-Fall. → AC-8
- Modify `tests/test_config_audit.py` — additiv: verschachtelte Rolle erzeugt **kein**
  `templates_without_default`; Domänen-Rolle ohne Entry genau ein INFO. → AC-12

**S3 — Export, Standalone, Commit-Authority (6)**

- Modify `scripts/lib/standalone.py` — IC-6: `discover_standalone_roles` über `iter_role_templates`,
  `render_standalone_agent`/`_template_source` über `role_path`. → AC-9
- Modify `scripts/hermes_export.py` — IC-6: `_role_description`, `_skip_reason`, `source`-Feld und
  Kopfzeile nennen `rel_source`; Ausgabenamen bleiben flach. → AC-9
- Modify `scripts/lib/auto_commit.py` — IC-6-nah: `_template_path` (`:140-150`) über `role_path`. → AC-9
- Modify `tests/test_hermes_export.py` — additiv: Domänen-Rolle landet flach im Manifest. → AC-9
- Modify `tests/test_standalone_export_in_sync.py` — additiv: flache Ausgabenamen für Domänen-Rolle.
  → AC-9
- Modify `tests/test_auto_commit_authority_grants.py` — K6: `_DEPLOYABLE` (`:39-41`) über den Helper
  ableiten statt flachem Glob (`:53`), Zahl bleibt **98**. → AC-15

**S4 — Scanner und Einzigkeit (8)**

- Create `scripts/lib/consistency/discovery.py` — IC-3: vier Checks mit eigenen Finding-IDs
  (`discovery.duplicate-role-stem`, `-unknown-domain-folder`, `-domains-unreadable`, `-domain-inventory`).
  → AC-5, AC-12, AC-13
- Modify `scripts/lib/consistency/provider_literals.py` — IC-8: `_SCAN_GLOBS` um
  `"agents/1-generic/*/*.md"` erweitern, Doku-Kommentar `:3` nachziehen. → AC-11
- Modify `scripts/lib/consistency/issue_labels.py` — IC-8: Pfadauflösung über `role_path`, Meldung über
  `rel_source`. → AC-11
- Modify `scripts/lib/consistency/project_context_injection.py` — IC-8: dito, Artefakt-Liste (`:143`)
  über `iter_role_templates`. → AC-11
- Modify `scripts/lib/consistency/crossrefs.py` — IC-8: Coverage/Orphan über den Helper, Existenzprüfung
  `:211` → `role_path(agent_meta_root, role) is not None`. → AC-12
- Modify `scripts/consistency-check.py` — IC-3: Registrierung im Import-Block (`:47-86`); IC-8:
  `collect_agent_files` (`:170-183`) = `iter_role_templates` + flacher 2-platform-Glob, `only`-Filter
  über `rel_source`. → AC-5, AC-11
- Create `tests/test_consistency_nested_templates.py` — IC-8/IC-3: jeder Scanner sieht die Fixture-Rolle,
  Duplikat = ERROR, keine falschen Orphans. → AC-5, AC-11, AC-12
- Create `tests/test_discovery_single_source.py` — IC-8/IC-1: Grep-Guard gegen eigene Rollen-Globs und
  `"1-generic"/f"{role}.md"`-Pfadbau in den acht IC-8-Dateien. → AC-14

**S5 — Admin-UI-Adressierbarkeit (4)**

- Modify `scripts/admin-server.py` — IC-7: `template_path` (`:2621-2652`) über `validate_role_id` +
  `role_path`, `/`-`SecurityError` (`:2631-2635`) entfällt, `list_agent_templates` (`:2677-2687`) liefert
  `domain`, `write_template` schreibt an `role_path`; `build_agent_hierarchy` samt `group` (`:2732`)
  unverändert. → AC-10
- Modify `tests/test_admin_server.py` — additiv: Liste mit `domain/role`, PUT auf `domain/role`, vier
  Ablehnungsfälle. → AC-10
- Create `tests/test_admin_templates_nested.py` — ID-Kontrakt flach vs. verschachtelt, HTTP-Codes 400/404.
  → AC-10
- Modify `docs/api/admin-ui-reference.md` — `help-id` für das Feld „Domain" in der Templates-Ansicht;
  keine API-Formänderung. → AC-10

**S6 — Doku, ADR, Goldens-Nachweis (7)**

- Create `docs/adr/0009-domain-subfolders.md` — D1–D12 als MADR-minimal; benennt Blast Radius der späteren
  Migration (18 Pins, ~150 Literale ab `tests/test_template_slimming_equivalence.py:536`, 26 Worktrees)
  und verweist auf die separate Migrations-Spec. → AC-16
- Modify `docs/architecture/01-layer-model.md` — Ordner-Tiefe vs. Layer-Priorität (`:5-15` ergänzen, nicht
  umschreiben). → AC-16
- Modify `rules/2-platform/agent-meta-conventions.md` — Change-Checklist (`:38`, `:52`, `:80`, `:132`):
  „neue Rolle in einer Domäne", „`domains.yaml` deklarieren".
- Modify `README.md` — Layout (`:48`), Rollen-Layout (`:107`, `:262`), Neue-Rolle-Rezept (`:790`).
- Modify `CHANGELOG.md` — Fähigkeit + Nicht-Migration (D10).
- Modify `docs/INDEX.md` — genau eine Zeile für diese Spec, `## specs (n)`-Zähler konsistent.
- Modify `docs/guides/framework-reference.md` — Discovery als Bezugspunkt (`:4`).

---
pipeline_stages:
  implement: 1
---

Stage-Zuordnung: `implement` startet bei `S1-T1`; alle Tasks laufen im selben Implement-Slot, sequenziell
je Scheibe (Reihenfolge in `Depends on:`, Ownership-Disziplin in der Self-Review). Der Agent-Tier je Task
steht in der Tabelle „Agent-Tier je Task".

## Agent-Tier je Task

| Task | Umfang | Tier | Agent |
|---|---|---|---|
| S1-T1 | Discovery-Kern + Helper-Tests (Depth, Skip, Fehlerpfad) | L | `senior-developer` |
| S1-T2 | Allowlist-Datei + Loader-Tests | M | `developer` |
| S1-T3 | Gate-Verankerung `collect_sources` + Paritätstest | L | `senior-developer` |
| S2-T1 | Pin-Contract `config_audit` + IC-8-Zeilen derselben Datei | L | `senior-developer` |
| S2-T2 | `extends`-Resolver-Anschluss (K5) + Paritätstest | L | `senior-developer` |
| S2-T3 | Regex-Import im Bestandstest + `test_config_audit` additiv | M | `developer` |
| S3-T1 | `standalone`-Discovery + Renderpfad | M | `developer` |
| S3-T2 | Hermes-Export-Metadaten (flache Ausgaben) | M | `developer` |
| S3-T3 | `auto_commit`-Pfad + 98-Rollen-Pin | L | `senior-developer` |
| S4-T1 | Consistency-Modul `discovery` + Registrierung + Scanner-Test | L | `senior-developer` |
| S4-T2 | drei Scanner auf `role_path`/`rel_source` | M | `developer` |
| S4-T3 | `crossrefs` + Ein-Quellen-Guard | L | `senior-developer` |
| S5-T1 | verschachtelte ID-/HTTP-Kontrakttests | M | `developer` |
| S5-T2 | `admin-server` Adressierbarkeit | L | `senior-developer` |
| S5-T3 | `api/admin-ui-reference` help-id | S | `junior-developer` |
| S6-T1 | ADR 0009 (D1–D12, Blast Radius) | L | `senior-developer` |
| S6-T2 | Layer-Model + Framework-Reference | M | `developer` |
| S6-T3 | Conventions-Checklist + README | M | `developer` |
| S6-T4 | CHANGELOG, INDEX, Abschlussverifikation | S | `junior-developer` |

---

### Task S1-T1: Discovery-Helper `scripts/lib/discovery.py` (IC-1, K5-Resolve)

**Files:** Create `scripts/lib/discovery.py`; Create `tests/test_discovery_helper.py`
**Interfaces:** IC-1, IC-5. **Produces:** `MAX_DEPTH = 1`; `class DiscoveryError(RuntimeError)`;
`@dataclass(frozen=True) class RoleTemplate(path: Path, role: str, domain: str | None, rel_source: str)`;
`iter_role_templates(agent_meta_root: Path, *, max_depth: int = MAX_DEPTH, include_reserved: bool = False)
-> Iterator[RoleTemplate]`; `role_path(agent_meta_root: Path, role_id: str) -> Path | None`;
`validate_role_id(role_id: str) -> str`; `domain_of_rel(rel_source: str) -> str | None`;
`find_duplicate_stems(agent_meta_root: Path) -> dict[str, tuple[RoleTemplate, ...]]`;
`load_domains(agent_meta_root: Path) -> frozenset[str]`;
`resolve_extends_path(agent_meta_root: Path, extends_value: str) -> Path`. Nur Stdlib-Importe
(`pathlib`, `re`, `dataclasses`, `typing`).
**Consumes:** `agents/1-generic` als Verzeichnisbaum, `config/domains.yaml` (für `load_domains`, kommt in
S1-T2 — bis dahin lädt der Test eine Fixture-Datei); Gate 4 (OQ-3) ist entschieden: `MAX_DEPTH = 1`,
Tiefe 2 nicht unterstützt.
**Depends on:** Gate 1 (erfüllt 2026-12-14), Gate 4 (OQ-3 entschieden) · **Parallel:** —

- [ ] Step 1: `tests/test_discovery_helper.py` schreiben: Depth-Matrix (`max_depth=0` nur flach,
  `=1` zusätzlich `agents/1-generic/<domain>/*.md`, `=2` → `ValueError`, Tiefe 2 ist nicht unterstützt und
  `agents/1-generic/se/backend/deep.md` bleibt unentdeckt);
  `_README.md`/`_reference-agent.md`/`_wf-orchestrator-reference.md` fehlen bei `include_reserved=False`
  und erscheinen bei `True`; Dot-Ordner (`.git`, `.ipynb_checkpoints`, `__pycache__`) und Nicht-`.md`-
  Dateien werden übersprungen; Sortierung `(domain is None, rel_source)`; `role == path.stem`;
  `domain_of_rel("agents/1-generic/knowledge/x.md") == "knowledge"` und `agents/1-generic/x.md → None`.
- [ ] Step 2: Negativ-/Fehlerpfad-Tests ergänzen: unlesbarer Domänenordner (`chmod 000`, Fixture mit
  `pytest.raises(DiscoveryError)` und Pfad in der Meldung — kein leeres Ergebnis); Symlink
  `agents/1-generic/linked -> /tmp` wird übersprungen und genau **einmal** gewarnt (Muster
  `log.seen_collisions`); `validate_role_id`-Matrix: gültig `developer`, `knowledge/knowledge-ingestor`;
  `ValueError` für `Knowledge/x`, `a//b`, `../x`, `a/B`, `-x`, `x `.
- [ ] Step 3: `iter_role_templates` implementieren (0/1/2 Ebenen, `_`-Skip, Symlink-Skip, deterministische
  Sortierung, `OSError` → `DiscoveryError`); Duplikate werden vollständig geliefert, `find_duplicate_stems`
  gruppiert ohne Bewertung.
- [ ] Step 4: `role_path` (Reihenfolge flach → Domain, `None` bei Nicht-Existenz, `ValueError` bei
  ungültiger ID), `domain_of_rel`, `validate_role_id`
  (`^(?:[a-z][a-z0-9-]*/)?[a-z][a-z0-9-]*$`) und `resolve_extends_path`
  (`agents/<extends_value>`, normalisiert, `ValueError` bei Traversal) implementieren.
- [ ] Step 5: `python3 -m pytest tests/test_discovery_helper.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; `python3 -c "import scripts.lib.discovery"` im Repo-Root importfehlerfrei.
- [ ] Step 6: Commit `feat: add role discovery helper for domain subfolders`.

**Acceptance:** AC-1 (Helper-Anteil: 98 Einträge, `domain is None`), AC-2 (verschachteltes Template,
`rel_source`, `role_path` inkl. `None`-Fall), AC-3 (`DiscoveryError`, Symlink-Warnung genau einmal,
`ValueError`-Matrix).

### Task S1-T2: Allowlist `config/domains.yaml` und `load_domains` (IC-9)

**Files:** Create `config/domains.yaml`; Create `tests/test_config_domains_allowlist.py`
**Interfaces:** IC-9. **Produces:** YAML-Datei mit `domains:`-Liste (Startinhalt `[se, knowledge]`, Gate 2
entschieden 2026-12-14) und
`load_domains(agent_meta_root: Path) -> frozenset[str]` (in `discovery.py` implementiert, hier
spezifiziert und gepinnt). **Consumes:** `scripts/lib/discovery.py` aus S1-T1, keine
`project-config.schema.json`-Registrierung (D3, Framework-Config-Muster `role-defaults.yaml`).
**Depends on:** S1-T1, Gate 2 (OQ-1 entschieden) · **Parallel:** —

- [ ] Step 1: `tests/test_config_domains_allowlist.py` schreiben: gültige Datei → `frozenset` mit exakt
  dem Startinhalt; fehlende Datei → `DiscoveryError`; Top-Level kein Mapping und `domains` keine Liste aus
  Strings → `DiscoveryError`; leere Liste → `frozenset()` und **kein** Domänenordner ist erlaubt
  (fail-closed); YAML-Syntaxfehler → `DiscoveryError` mit Ursache.
- [ ] Step 2: `config/domains.yaml` anlegen — Kommentarkopf aus IC-9 („Eine Deklaration ohne Ordner ist
  erlaubt, ein Ordner ohne Deklaration ist ein ERROR") plus die per Gate 2 entschiedene Liste
  (`[se, knowledge]`, 2026-12-14).
- [ ] Step 3: `load_domains` in `discovery.py` an die Tests anpassen (falls S1-T1 nur den Fixture-Pfad
  bediente): `DiscoveryError` statt stillem `frozenset()`.
- [ ] Step 4: `python3 -m pytest tests/test_config_domains_allowlist.py tests/test_discovery_helper.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: `python3 scripts/consistency-check.py` läuft weiter ohne `discovery.domains-unreadable`
  (das Finding entsteht erst in S4-T1 — heute muss der Lauf unverändert sein).
- [ ] Step 6: Commit `feat: add domain allowlist config`.

**Acceptance:** AC-13 (Datei-/Format-Fehlerpfade und fail-closed-Semantik; die drei Findings selbst
entstehen in S4-T1).

### Task S1-T3: `collect_sources` delegiert an den Helper (IC-2)

**Files:** Modify `scripts/lib/frontmatter.py`; Create `tests/test_collect_sources_parity.py`
**Interfaces:** IC-2. **Produces:** Schritt 1 von `collect_sources` (`:648-654`) als
`sorted(iter_role_templates(agent_meta_root, max_depth=MAX_DEPTH), key=lambda t: (t.domain is not None,
t.rel_source))` mit `overrides.setdefault(tpl.role, tpl.path)`, WRAPPER-Skip (`provider-expert` bleibt
base-only) und unverändertem `_`-Skip; `DiscoveryError` propagiert.
**Consumes:** `iter_role_templates`, `MAX_DEPTH` aus S1-T1; kein Consumer wird geändert.
**Depends on:** S1-T1, S1-T2 · **Parallel:** —

- [ ] Step 1: `tests/test_collect_sources_parity.py` schreiben: (a) auf dem echten Repo ist
  `set(collect_sources(root, [])[0])` **mengengleich** zu
  `{f.stem: f for f in (root/"agents"/"1-generic").glob("*.md") if not f.name.startswith("_") and
  f.stem not in WRAPPER_TEMPLATES}` → 98 Rollen; (b) auf einem Fixture-Baum mit
  `agents/1-generic/knowledge/knowledge-ingestor.md` enthält das Ergebnis die Rolle mit
  `domain == "knowledge"`; (c) Duplikat-Fixture: bei gleichem Stem gewinnt die **flache** Datei
  (`setdefault`-Reihenfolge), reproduzierbar über zwei Läufe.
- [ ] Step 2: Render-Fall ergänzen (AC-4): Fixture-Projekt mit Domänen-Rolle und `role-defaults`-Entry —
  `sync.py` erzeugt `.claude/agents/<role>.md` mit `name`/`version` der Domänen-Rolle, die Rolle erscheint
  in der gerenderten Rollentabelle (`context.py`-Pfad) und in den `viz`-Daten, **ohne** Änderung einer der
  12 Aufrufstellen (Assertion: `grep`-basiert auf unverändertem Quelltext der Aufrufer).
- [ ] Step 3: `frontmatter.py:648-654` auf den Helper umstellen; `WRAPPER_TEMPLATES`-Konstante (`:58`) und
  deprecated-Filter (`:690-698`) unverändert lassen.
- [ ] Step 4: `python3 -m pytest tests/test_collect_sources_parity.py tests/test_discovery_helper.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` fehlerfrei.
- [ ] Step 5: Commit `feat: anchor role discovery in collect_sources`.

**Acceptance:** AC-1 (Mengengleichheit), AC-4 (gerendert ohne Consumer-Umbau), AC-5 (dokumentierte
Gewinner-Datei bei Duplikat).

### Task S2-T1: `based-on`-Subpath-Contract und Pfadauflösung in `config_audit` (IC-4, IC-8)

**Files:** Modify `scripts/lib/config_audit.py`; Create `tests/test_based_on_subpath.py`
**Interfaces:** IC-4, IC-8. **Produces:** `_BASED_ON_RE =
re.compile(r"^1-generic/(?P<path>(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9_-]+)\.md@(?P<version>[\w.\-]+)$")`;
`_stem_of(match) = match.group("path").rsplit("/", 1)[-1]` an der Aufrufstelle `:408`; Findings
`based-on.unresolved` (WARNING) und `based-on.invalid` (WARNING) mit Pin-Wert und erwartetem Pfad;
`_template_path_for_role` (`:69-71`) → `role_path`, `_collect_template_files` (`:189-196`) → Helper für
`1-generic`, `templates_without_default` (`:327-341`) iteriert `iter_role_templates` (Filter
`_is_role_template`). **Consumes:** `role_path`, `iter_role_templates` (S1-T1); 18 Bestands-Pins in
`agents/2-platform/*.md` (`:4`/`:15`) bleiben byte-gleich.
**Depends on:** S1-T3 · **Parallel:** —

- [ ] Step 1: `tests/test_based_on_subpath.py` schreiben — Subpath-Match:
  `"1-generic/knowledge/knowledge-ingestor.md@2.1.0"` → `path == "knowledge/knowledge-ingestor"`,
  `version == "2.1.0"`, `stem == "knowledge-ingestor"`; Stale-Vergleich gegen die Datei unter
  `agents/1-generic/knowledge/`; Rückwärtskompatibilität: alle 18 flachen Bestands-Pins liefern
  **identischen** Stem/Version wie vor der Änderung.
- [ ] Step 2: Findings-Tests ergänzen: `"1-generic/knowledge/gone.md@1.0.0"` ohne Datei →
  `based-on.unresolved` mit Pin-Wert und erwartetem Pfad, **kein** stilles `continue`;
  `"developer.md@1.0.0"` und ein Pin ohne `@version` → `based-on.invalid`.
- [ ] Step 3: Regex + `_stem_of` implementieren; die beiden `continue`-Zweige (`:406-407`, `:412-415`)
  durch die Findings ersetzen — Severity WARNING, Report bleibt rc-neutral außer bei ERROR.
- [ ] Step 4: IC-8-Zeilen derselben Datei umsetzen (Pfadauflösung über `role_path`, 1-generic-Anteil von
  `_collect_template_files` über den Helper) und mit einem Fall in `tests/test_based_on_subpath.py`
  belegen: eine Domänen-Rolle wird in `templates_without_default` **gesehen**.
- [ ] Step 5: `python3 -m pytest tests/test_based_on_subpath.py tests/test_config_audit.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --validate` rc 0
  (`config-audit.*`-Findings für den Bestand unverändert).
- [ ] Step 6: Commit `feat: resolve based-on subpaths and report unresolved pins`.

**Acceptance:** AC-6 (Subpath-Pin inkl. 18 Bestands-Pins), AC-7 (`based-on.unresolved` /
`based-on.invalid` statt stillem `continue`), AC-12 (Vorstufe: Domänen-Rolle wird vom Audit gesehen).

### Task S2-T2: `extends`-Resolver-Anschluss in `subagent_permissions` (IC-5, K5)

**Files:** Modify `scripts/lib/subagent_permissions.py`; Create `tests/test_extends_nested_parity.py`
**Interfaces:** IC-5, D11. **Produces:** `subagent_permissions.py:142-144` nutzt
`resolve_extends_path(agent_meta_root, extends_value)` statt `agent_meta_root / extends`; der bisher tote
`if base_path.exists()`-Zweig (`:145`) wird erreichbar; Traversal (`../etc/passwd`) → `ValueError`/`SecurityError`
ohne Dateizugriff außerhalb `agents/`. **Consumes:** `resolve_extends_path` aus `scripts/lib/discovery.py`
(S1-T1); `agent_sync.py:1162-1169` und `consistency/frontmatter.py:156-166` bleiben unverändert
(Semantik-Invariante, N10).
**Depends on:** S1-T3 · **Parallel:** PG-S2-A (mit S2-T3)

- [ ] Step 1: `tests/test_extends_nested_parity.py` **rot** schreiben: für denselben `extends`-Wert
  (`"1-generic/knowledge/knowledge-ingestor.md"`) liefern `agent_sync`-Pfadauflösung und
  `subagent_permissions` denselben `Path`; beide finden die Fixture-Basisdatei unter
  `agents/1-generic/<domain>/`; die `tools:`-Komposition findet statt (heute nicht — der Test ist der
  Nachweis für K5); `extends: "../etc/passwd"` → `ValueError` ohne Dateizugriff.
- [ ] Step 2: Zusatz-Assertion für die 10 `extends`-Stellen in `agents/2-platform/*.md`: jede
  Override-Datei deklariert `tools:` explizit (R6-Minderung der Spec), damit die nun lebendige Komposition
  keine Tool-Menge erweitert.
- [ ] Step 3: `subagent_permissions.py:141-150` auf `resolve_extends_path` umstellen; die
  `collect_sources`-Aufrufe (`:171`, `:184`) und den Permissions-Merge unverändert lassen.
- [ ] Step 4: `python3 -m pytest tests/test_extends_nested_parity.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; `python3 scripts/sync.py --dry-run` fehlerfrei (Rendered Diff für `agents/2-platform/**` leer).
- [ ] Step 5: Commit `fix: resolve extends against agents directory`.

**Acceptance:** AC-8 (Parität beider Leser, lebendige Komposition, Traversal-`ValueError`).

### Task S2-T3: Regex-Import im Bestandstest und `templates_without_default`-Schärfung

**Files:** Modify `tests/test_conventions_platform_cascade.py`; Modify `tests/test_config_audit.py`
**Interfaces:** IC-4, IC-8. **Produces:** `test_conventions_platform_cascade.py:71-73` importiert
`_BASED_ON_RE` aus `config_audit` statt sie zu duplizieren; `test_config_audit.py` erhält additive Fälle
für `templates_without_default` mit verschachtelter Rolle. **Consumes:** Regex aus S2-T1, Helper aus S1-T1.
**Depends on:** S2-T1 · **Parallel:** PG-S2-A (mit S2-T2)

- [ ] Step 1: In `tests/test_config_audit.py` die zwei additiven Fälle **rot** schreiben: Domänen-Rolle
  **mit** `role-defaults`-Entry → **kein** `templates_without_default`; Domänen-Rolle **ohne** Entry →
  genau ein `templates_without_default` (INFO) — die Prüfung ist scharf, nicht still.
- [ ] Step 2: `tests/test_conventions_platform_cascade.py:71-73` durch
  `from scripts.lib.config_audit import _BASED_ON_RE` ersetzen; die Testfälle selbst unverändert.
- [ ] Step 3: `python3 -m pytest tests/test_config_audit.py tests/test_conventions_platform_cascade.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; kein Test importiert die Regex mehr lokal.
- [ ] Step 4: Commit `test: import based-on regex from config_audit`.

**Acceptance:** AC-12 (kein falsches `templates_without_default`, scharfer Gegenfall), AC-6 (nur ein
Regex-Leser im Testbestand).

### Task S3-T1: Standalone-Export über den Helper (IC-6)

**Files:** Modify `scripts/lib/standalone.py`; Modify `tests/test_standalone_export_in_sync.py`
**Interfaces:** IC-6. **Produces:** `discover_standalone_roles(agent_meta_root) -> tuple[str, ...]` gibt
`tuple(t.role for t in iter_role_templates(agent_meta_root) if not is_deprecated_template(
t.path.read_text(encoding="utf-8")))` zurück (Signatur/Rückgabetyp unverändert, damit
`hermes_export.py:547` weiterläuft); `render_standalone_agent` (`:455-458`) und `_template_source`
(`:532`) nutzen `role_path`; `None` → heutiger `FileNotFoundError`-Pfad. **Consumes:**
`iter_role_templates`, `role_path` (S1-T1); `standalone/agents/**` bleibt byte-identisch.
**Depends on:** S1-T3 · **Parallel:** PG-S3-A (mit S3-T3)

- [ ] Step 1: In `tests/test_standalone_export_in_sync.py` additiv **rot**: Fixture-Baum mit
  `agents/1-generic/knowledge/knowledge-ingestor.md` → `standalone/agents/knowledge-ingestor.md`
  (ohne Domänenordner) entsteht; `discover_standalone_roles` enthält den Stem genau einmal; deprecated
  Templates bleiben ausgeschlossen.
- [ ] Step 2: `discover_standalone_roles` (`:39-53`) auf `iter_role_templates` umstellen; flacher Glob
  entfällt.
- [ ] Step 3: `render_standalone_agent` und `_template_source` auf `role_path` umstellen; `None`-Zweig
  behält den bestehenden `FileNotFoundError`-Text.
- [ ] Step 4: `python3 -m pytest tests/test_standalone_export_in_sync.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --render-standalone
  --dry-run` (bzw. das bestehende Standalone-Kommando) erzeugt keinen Diff unter `standalone/agents/`.
- [ ] Step 5: Commit `feat: discover standalone roles through role templates`.

**Acceptance:** AC-9 (flacher Ausgabenname für Domänen-Rolle).

### Task S3-T2: Hermes-Export-Metadaten mit `rel_source` (IC-6)

**Files:** Modify `scripts/hermes_export.py`; Modify `tests/test_hermes_export.py`
**Interfaces:** IC-6, D8. **Produces:** `_role_description` (`:270`) und `_skip_reason` (`:420-427`)
nutzen `role_path`; `metadata.agent-meta.source` (`:338`) und die Kopfzeile (`:396`) nennen `rel_source`
(`agents/1-generic/<domain>/<role>.md`); Ausgabenamen bleiben flach
(`roles/agent-meta-<role>/SKILL.md`, `references/persona.md`, `manifest.yaml` → `roles.<role>`).
**Consumes:** `discover_standalone_roles` aus S3-T1 (Rollenliste), `role_path` aus S1-T1.
**Depends on:** S3-T1 · **Parallel:** —

- [ ] Step 1: In `tests/test_hermes_export.py` additiv **rot**: Domänen-Rolle erscheint als
  `roles.<role>` im `manifest.yaml`, `roles/agent-meta-<role>/SKILL.md` liegt flach, und
  `metadata.agent-meta.source` lautet `agents/1-generic/knowledge/knowledge-ingestor.md`.
- [ ] Step 2: `_role_description`, `_skip_reason`, `source`-Feld und Kopfzeile auf `role_path`/
  `rel_source` umstellen; `_SKILL_DIR = "agent-meta-{role}"` (`:135`) unverändert.
- [ ] Step 3: `python3 -m pytest tests/test_hermes_export.py -q --basetemp=/var/tmp/agent-meta-pytest`
  → grün; kein `domain/` in einem erzeugten Ausgabepfad (Assertion im Test).
- [ ] Step 4: Commit `feat: report role source path in hermes export metadata`.

**Acceptance:** AC-9 (Manifest-Eintrag, flacher Skill-Ordner, `source` = `rel_source`).

### Task S3-T3: `auto_commit`-Pfadauflösung und 98-Rollen-Pin (IC-6-nah, K6)

**Files:** Modify `scripts/lib/auto_commit.py`; Modify `tests/test_auto_commit_authority_grants.py`
**Interfaces:** IC-6 (analog). **Produces:** `_template_path` (`:140-150`) nutzt `role_path`; in
`tests/test_auto_commit_authority_grants.py` wird `_DEPLOYABLE` (`:39-41`) über `iter_role_templates`
abgeleitet (flacher Glob `:53` entfällt), die Zählung bleibt **98**. **Consumes:** `role_path`,
`iter_role_templates` (S1-T1).
**Depends on:** S1-T3 · **Parallel:** PG-S3-A (mit S3-T1)

- [ ] Step 1: In `tests/test_auto_commit_authority_grants.py` den Pin auf den Helper umstellen und **rot**
  belegen, dass ein Fixture mit Domänen-Rolle mitgezählt wird (ohne die Zahl im Bestand zu ändern).
- [ ] Step 2: `assert len(_DEPLOYABLE) == 98` unverändert lassen; die Ableitung läuft über
  `iter_role_templates` (deprecated-Filter wie heute).
- [ ] Step 3: `auto_commit.py:140-150` auf `role_path` umstellen; `:173`/`:210` unverändert.
- [ ] Step 4: `python3 -m pytest tests/test_auto_commit_authority_grants.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün, `98` als Assertion bestätigt.
- [ ] Step 5: Commit `refactor: derive deployable templates from discovery helper`.

**Acceptance:** AC-15 (Bestand grün, Zahl 98 unverändert — Pin bleibt scharf statt abgeschwächt).

### Task S4-T1: Consistency-Modul `discovery` und Registrierung (IC-3)

**Files:** Create `scripts/lib/consistency/discovery.py`; Modify `scripts/consistency-check.py`;
Create `tests/test_consistency_nested_templates.py`
**Interfaces:** IC-3. **Produces:** vier Checks mit eigenen Finding-IDs:
`discovery.duplicate-role-stem` (ERROR, Meldung nennt beide `rel_source`),
`discovery.unknown-domain-folder` (ERROR, Ordnername), `discovery.domains-unreadable` (ERROR, Ursache),
`discovery.domain-inventory` (INFO, ein Finding je Domäne mit Rollenzahl); Registrierung im Import-Block
von `consistency-check.py` (`:47-86`) und `collect_agent_files` (`:170-183`) = `iter_role_templates` +
flacher 2-platform-Glob mit `only`-Filter auf `rel_source`. **Consumes:** `find_duplicate_stems`,
`iter_role_templates`, `load_domains` (S1-T1/S1-T2); `DiscoveryError` wird **nicht** gefangen (Abbruch mit
Traceback ist gewollt laut).
**Depends on:** S1-T3, S2-T1 · **Parallel:** —

- [ ] Step 1: `tests/test_consistency_nested_templates.py` **rot** schreiben: Duplikat-Fixture
  (`agents/1-generic/knowledge/deployer.md` + `agents/1-generic/governance/deployer.md`, beide Domänen
  deklariert) → `sync.py --validate` rc 1 und genau **ein** `discovery.duplicate-role-stem` mit beiden
  Pfaden; unbekannter Ordner → `discovery.unknown-domain-folder` (ERROR); fehlende/kaputte
  `config/domains.yaml` → `discovery.domains-unreadable` (ERROR), rc 1; deklariert-aber-unbenutzt → nur
  `discovery.domain-inventory` (INFO), rc 0.
- [ ] Step 2: Weitere Assertions: `collect_agent_files` enthält die Domänen-Rolle über `rel_source`;
  `--strict` macht WARNING zu rc 1 (`consistency-check.py:425-428` bleibt unverändert); ein Duplikat
  blockiert den **Render** nicht (Sync läuft mit der flachen Gewinner-Datei).
- [ ] Step 3: `scripts/lib/consistency/discovery.py` implementieren (vier Checks, Severity-Matrix aus
  IC-3), Registrierung in `consistency-check.py` ergänzen.
- [ ] Step 4: `python3 -m pytest tests/test_consistency_nested_templates.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` auf dem Bestand
  ohne neue Findings; `discovery.domain-inventory` erscheint nur, wenn ein Domänenordner existiert (AC-13).
- [ ] Step 5: Commit `feat: add discovery consistency checks`.

**Acceptance:** AC-5 (Duplikat = ERROR, rc 1, beide Pfade), AC-12 (keine falschen
`role-defaults`-Meldungen), AC-13 (Allowlist-Findings mit korrekter Severity).

### Task S4-T2: Drei Scanner auf `role_path`/`rel_source` (IC-8)

**Files:** Modify `scripts/lib/consistency/provider_literals.py`; Modify
`scripts/lib/consistency/issue_labels.py`; Modify `scripts/lib/consistency/project_context_injection.py`
**Interfaces:** IC-8. **Produces:** `provider_literals._SCAN_GLOBS = ("agents/1-generic/*.md",
"agents/1-generic/*/*.md")` mit nachgezogenem Doku-Kommentar (`:3`); `issue_labels` löst Pfade über
`role_path` und meldet `rel_source` statt `f"{_TEMPLATE_DIR}/{role}.md"` (`:51`, `:113`, `:180`, `:211`);
`project_context_injection` dito, Artefakt-Liste (`:143`) über `iter_role_templates`. Check-Logik,
Severities und Meldungstexte bleiben inhaltlich unverändert. **Consumes:** `role_path`,
`iter_role_templates` (S1-T1); Fixture-Rolle aus S4-T1.
**Depends on:** S4-T1 · **Parallel:** PG-S4-A (mit S4-T3)

- [ ] Step 1: In `tests/test_consistency_nested_templates.py` (Ownership S4-T1, **hier nur lesend
  referenziert**) sind die drei Scanner-Fälle aus AC-11 bereits angelegt; für diesen Task einen lokalen
  Rot-Beleg über die Fixture-Ausführung erzeugen: `provider_literals` meldet das Literal aus der
  Domänen-Rolle, `issue_labels` und `project_context_injection` lösen die Rolle auf.
- [ ] Step 2: `_SCAN_GLOBS` erweitern und den Kommentar „not recursive" (`:3`) ersetzen; die
  Scan-Schleife (`:69-70`) unverändert.
- [ ] Step 3: `issue_labels.py` an den vier genannten Stellen auf `role_path`/`rel_source` umstellen; der
  `_TEMPLATE_DIR`-Konstante bleibt als Präfix für `rel_source`-Vergleiche nutzbar.
- [ ] Step 4: `project_context_injection.py` an `:29`, `:52`, `:61`, `:143` umstellen.
- [ ] Step 5: `python3 -m pytest tests/test_consistency_nested_templates.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/consistency-check.py` ohne neue
  Findings auf dem Bestand.
- [ ] Step 6: Commit `fix: let consistency scanners see nested role templates`.

**Acceptance:** AC-11 (kein Scanner überspringt die Domänen-Rolle still).

### Task S4-T3: `crossrefs` über den Helper und Ein-Quellen-Guard (IC-8, IC-1)

**Files:** Modify `scripts/lib/consistency/crossrefs.py`; Create `tests/test_discovery_single_source.py`
**Interfaces:** IC-8. **Produces:** `check_role_defaults_coverage` (`:97-110`) und
`check_role_defaults_orphan` (`:205-223`) nutzen den Helper; die Existenzprüfung `:211` wird
`role_path(agent_meta_root, role) is not None`; `tests/test_discovery_single_source.py` liest die acht in
der IC-8-Tabelle genannten Dateien und schlägt fehl, wenn dort ein Rollen-Glob (`glob("*.md")` bzw.
`glob(f"{platform}-*.md")` außerhalb der 2-platform-Zeile) oder ein `"1-generic" / f"{role}.md"`-Pfadbau
stehen bleibt. **Consumes:** `iter_role_templates`, `role_path` (S1-T1); `consistency/discovery.py`
(S4-T1) für die Orphan-Bewertung.
**Depends on:** S4-T1, S2-T1 (config_audit-IC-8-Zeilen) · **Parallel:** PG-S4-A (mit S4-T2)

- [ ] Step 1: `tests/test_discovery_single_source.py` **rot** schreiben: Guard über die acht IC-8-Dateien
  (`provider_literals.py`, `issue_labels.py`, `project_context_injection.py`, `crossrefs.py`,
  `consistency-check.py`, `config_audit.py`, `standalone.py`-1-generic-Anteil wird ausgenommen, weil S3
  den Pfadbau schon ersetzt hat, `discovery.py` als **erlaubte** Stelle) — Assertion: genau eine Datei
  (`scripts/lib/discovery.py`) enthält den Rollen-Glob.
- [ ] Step 2: `crossrefs.py:97` und `:205-223` auf den Helper umstellen; die Stem-Extraktion über
  `Path(...).stem` (`:35-41`) bleibt.
- [ ] Step 3: Zusatzfall in `tests/test_discovery_single_source.py`: Domänen-Rolle **mit**
  `role-defaults`-Entry erzeugt weder `crossrefs.role-defaults-orphan` noch `roles_without_template`.
- [ ] Step 4: `python3 -m pytest tests/test_discovery_single_source.py
  tests/test_consistency_nested_templates.py -q --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 5: Commit `fix: resolve role existence through the discovery helper`.

**Acceptance:** AC-14 (Ein-Quellen-Guard), AC-12 (keine falschen Orphans/Negative).

### Task S5-T1: Verschlüsselte ID- und HTTP-Kontrakttests (Red-Phase, IC-7)

**Files:** Create `tests/test_admin_templates_nested.py`
**Interfaces:** IC-7. **Produces:** Testkontrakt für
`list_agent_templates()` (Liste enthält `"developer"` **und** `"knowledge/knowledge-ingestor"`, je
Eintrag `domain` bzw. `None`), `PUT`/`write_template` auf `domain/role` (schreibt genau diese Datei),
Ablehnungsfälle `"../etc/passwd"`, `"a//b"`, `"Knowledge/role"`, absoluter Pfad → `SecurityError`
(HTTP 400) ohne Dateizugriff außerhalb `agents/1-generic`, unbekannte Domäne → HTTP 400 (nicht 500),
unbekannte Rolle beim Schreiben → HTTP 404. **Consumes:** Fixture-Baum aus S1-T3-Muster,
`validate_role_id` (S1-T1); Implementierung folgt in S5-T2.
**Depends on:** S1-T3 · **Parallel:** —

- [ ] Step 1: Fixture-Baum und Testfälle für `list_agent_templates` schreiben (flache ID bleibt flach,
  verschachtelte ID erscheint, `domain`-Feld gesetzt) — **rot** gegen den heutigen Code.
- [ ] Step 2: `PUT`-Erfolgsfall auf `knowledge/knowledge-ingestor` schreiben (Datei entsteht am
  `role_path`) — **rot**, weil heute der `/`-`SecurityError` greift.
- [ ] Step 3: Die vier Ablehnungsfälle plus unbekannte Domäne (400) und unbekannte Rolle (404) schreiben;
  je Fall Assertion „keine Datei außerhalb `agents/1-generic` angelegt" — **rot** für die
  Domänen-Fälle, **grün** für die Traversal-Fälle (heutiges Verhalten bleibt korrekt).
- [ ] Step 4: `python3 -m pytest tests/test_admin_templates_nested.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → rot in genau den Domänen-Fällen, Bestand grün; Commit
  `test: pin nested template ids for admin ui`.

**Acceptance:** AC-10 (Testanteil: Liste, PUT, vier Ablehnungsfälle, 400 statt 500).

### Task S5-T2: `domain/role`-Adressierbarkeit in `admin-server` (IC-7)

**Files:** Modify `scripts/admin-server.py`; Modify `tests/test_admin_server.py`
**Interfaces:** IC-7, D9. **Produces:** `template_path(role_id)` = `validate_role_id` (→ `SecurityError`
bei `ValueError`) → `role = role_id.rsplit("/", 1)[-1]` → `collect_sources`-Treffer → `role_path` →
heutiger flacher Kandidat (`:2637`) als Fallback-Objekt; `list_agent_templates` (`:2677-2687`) liefert
IDs plus `domain`; `write_template` schreibt an `role_path`, Schreibziel außerhalb `agents/1-generic`
bleibt `SecurityError`. Unverändert: `build_agent_hierarchy` samt `group` (`:2732`), das 400-Mapping
(`:4281-4358`), der `except Exception`-Fallback (`:2648-2651`).
**Consumes:** `validate_role_id`, `role_path` (S1-T1), Testkontrakt aus S5-T1.
**Depends on:** S5-T1 · **Parallel:** PG-S5-A (mit S5-T3)

- [ ] Step 1: `template_path` gemäß Kontrakt umbauen; die `/`-Ablehnung (`:2631-2635`) entfällt, der
  Traversal-Schutz kommt aus der Allowlist-Regex.
- [ ] Step 2: `list_agent_templates` auf `iter_role_templates`/`role_path` umstellen; flache IDs bleiben
  unverändert (Client-Kompatibilität).
- [ ] Step 3: `write_template` (ab `:2736`) auf dieselben IDs umstellen; unbekannte Domäne → HTTP 400 mit
  `discovery.unknown-domain-folder`-Text, unbekannte Rolle → 404.
- [ ] Step 4: In `tests/test_admin_server.py` additiv: Liste mit `domain/role`, PUT auf `domain/role`,
  vier Ablehnungsfälle — keine bestehenden Fälle umschreiben.
- [ ] Step 5: `python3 -m pytest tests/test_admin_templates_nested.py tests/test_admin_server.py -q
  --basetemp=/var/tmp/agent-meta-pytest` → grün.
- [ ] Step 6: Commit `feat: address domain role templates in admin ui`.

**Acceptance:** AC-10 (Adressierbarkeit und Ablehnungsverhalten inkl. bestehender Fälle).

### Task S5-T3: Domain-Feld in der Admin-UI-Referenz (IC-7)

**Files:** Modify `docs/api/admin-ui-reference.md`
**Interfaces:** IC-7. **Produces:** `help-id` für das Feld „Domain" in der Templates-Ansicht; beschreibt
ID-Form `role` vs. `domain/role`, das `domain`-Feld der Liste und die 400/404-Semantik. Keine
API-Formänderung, kein neuer Endpunkt. **Consumes:** finaler Kontrakt aus S5-T2.
**Depends on:** S5-T1 · **Parallel:** PG-S5-A (mit S5-T2)

- [ ] Step 1: Abschnitt „Templates" um die ID-Form und das `domain`-Feld ergänzen; bestehende
  Feldbeschreibungen und `help-id`-Konvention der Datei übernehmen.
- [ ] Step 2: Fehlerfälle als Tabelle (400 für Regex-/Traversal-Verstoß und unbekannte Domäne, 404 für
  unbekannte Rolle) dokumentieren — die Werte stammen aus IC-7, nicht aus einer Messung.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine neuen Findings für
  `docs/api/` (Verzeichnispolitik unverändert).
- [ ] Step 4: Commit `docs: document domain role addressing in admin ui`.

**Acceptance:** AC-10 (Dokumentationsanteil; keine Aussage, die S5-T2 nicht deckt).

### Task S6-T1: ADR 0009 — Domänen-Unterordner (D1–D12)

**Files:** Create `docs/adr/0009-domain-subfolders.md`
**Interfaces:** D1–D12, AC-16. **Produces:** MADR-minimales ADR mit Kontext (flacher Baum, 12
Aufrufstellen), Entscheidungen D1–D12, Konsequenzen (NC-Discovery, keine Migration), Blast Radius der
**späteren** Migration (18 `based-on`-Pins, ~150 Pfad-Literale ab
`tests/test_template_slimming_equivalence.py:536`, 26 registrierte Worktrees) und Verweis auf die separate
Migrations-Spec (OQ-2). **Consumes:** alle Scheiben S1–S5 als Beleg; `docs/adr/0008-opencode-v2-frontmatter-provenance.md` als Nummern-Vorgänger.
**Depends on:** S4-T3, S5-T2 · **Parallel:** —

- [ ] Step 1: Nummer und Form gegen die bestehenden ADRs (`0001`–`0008`) prüfen; Frontmatter/Status-Konvention
  übernehmen.
- [ ] Step 2: D1–D12 je als Entscheidung mit Kontext/Konsequenz schreiben (Quelle: Spec-Abschnitt
  „Entscheidungen"); keine neue Entscheidung erfinden.
- [ ] Step 3: Blast-Radius-Abschnitt mit den drei Zahlen und dem Hinweis „nicht Teil dieses Slices (D10)"
  schreiben; Verweis auf OQ-2 als eigene Spec.
- [ ] Step 4: `grep -c "^## " docs/adr/0009-domain-subfolders.md` ≥ 4 (Kontext, Entscheidungen,
  Konsequenzen, Alternativen); Commit `docs: add adr for domain subfolders`.

**Acceptance:** AC-16 (ADR benennt Blast Radius und verweist auf die Migrations-Spec).

### Task S6-T2: Layer-Model und Framework-Reference (Ordner-Tiefe)

**Files:** Modify `docs/architecture/01-layer-model.md`; Modify `docs/guides/framework-reference.md`
**Interfaces:** D12, N2. **Produces:** `01-layer-model.md:5-15` ergänzt eine Aussage „Ordner-Tiefe ist
keine Layer-Frage; Domänen sind Ordner **innerhalb** von `agents/1-generic`" (bestehende Prioritätstabelle
0 < 1 < 2 < 3 bleibt wörtlich); `framework-reference.md:4` nennt `scripts/lib/discovery.py` als
Bezugspunkt für Rollen-Discovery. **Consumes:** ADR 0009-Text aus S6-T1.
**Depends on:** S6-T1 · **Parallel:** PG-S6-A (mit S6-T3)

- [ ] Step 1: `01-layer-model.md` ergänzen (kein Umschreiben von `:5-15`); keine vierte Layer-Zeile.
- [ ] Step 2: `framework-reference.md` um die Discovery-Referenz ergänzen; bestehende Bezugspunkte
  unverändert.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → unverändert grün
  (`docs/architecture/`-Politik unberührt).
- [ ] Step 4: Commit `docs: note domain folders in layer model`.

**Acceptance:** AC-16 (Dokumentation nennt die Struktur, ohne ein neues Layer zu behaupten).

### Task S6-T3: Conventions-Checklist und README-Layout

**Files:** Modify `rules/2-platform/agent-meta-conventions.md`; Modify `README.md`
**Interfaces:** D3, D10. **Produces:** Conventions-Checklist (`:38`, `:52`, `:80`, `:132`) erhält
„neue Rolle in einer Domäne: `agents/1-generic/<domain>/<role>.md`, Stem bleibt global eindeutig" und
„neue Domäne: zuerst `config/domains.yaml` deklarieren"; `README.md` beschreibt Layout (`:48`),
Rollen-Layout (`:107`, `:262`) und Neue-Rolle-Rezept (`:790`) mit dem Domänenpfad und dem ausdrücklichen
Hinweis „Bestand bleibt flach, Migration separat (D10)". **Consumes:** ADR 0009, IC-9-Format.
**Depends on:** S6-T1 · **Parallel:** PG-S6-A (mit S6-T2)

- [ ] Step 1: Conventions-Checklist um die zwei Zeilen ergänzen; bestehende Punkte und Nummerierung
  unverändert.
- [ ] Step 2: `README.md` an den vier Stellen ergänzen; kein Beispiel, das einen verschobenen Bestand
  suggeriert.
- [ ] Step 3: `python3 scripts/sync.py --dry-run` fehlerfrei (Rule-Text ist lazy geladen, kein
  Always-on-Zuwachs).
- [ ] Step 4: Commit `docs: document domain folder conventions`.

**Acceptance:** AC-16 (dieselbe Struktur in Checkliste und README; Nicht-Migration benannt).

### Task S6-T4: CHANGELOG, Doku-Index und Abschlussverifikation

**S6 Status (2026-12-14):** S6 abgeschlossen — ADR 0009, Layer-Model/Framework-Reference,
Conventions-Checklist + README, CHANGELOG und Doku-Index liegen vor; ein Regressionsfund aus S1-T1 ist
behoben (`scripts/lib/discovery.py` parste die Allowlist mit `_yaml.safe_load` statt über den zentralen
Loader — jetzt `yaml_safe_load`; `tests/test_yaml_loader_parity.py`: 92 passed). Echter Sync-Lauf statt
dry-run: 17 Aktionen, davon 3 × `conventions/SKILL.md` aus der S6-T3-Regeländerung und 12
Drift-Reparaturen stale generierter Agenten (`2.0.0-beta.17` → `2.0.0-beta.16`, gitignored); als getrackte
Datei ändert sich nur `.meta-config/generated-file-hashes.json` (3 Hash-Zeilen). Verifikation:
`--validate` rc 0, `--check` rc 0 (0 Aktionen), `consistency-check.py` rc 0 (39 vorbestehende WARN),
`doc-index-check.py` rc 1 ausschließlich mit dem fremden, untracked Finding
`docs/reviews/concept-review-routing-language-779-780.md`; Tests 82 passed (Role-Routes/Auto-Commit),
1870 passed / 16 skipped / 313 xfailed / 294 xpassed (`-k "admin or template or discover or domain or
based_on or consistency or agents"`), 104 passed (Discovery/Allowlist/Azyklizität). AC-15/AC-16 belegt:
Golden-Fixtures und `standalone/agents` ohne Diff, kein Rename/Delete unter `agents/1-generic`, keine
`based-on`-Änderung in `agents/2-platform`.

**Files:** Modify `CHANGELOG.md`; Modify `docs/INDEX.md`; Modify
`docs/plans/2026-12-13-domain-subfolders-820-plan.md` (Statuszeile; **nicht** Teil der 37 Dateien)
**Interfaces:** AC-15, AC-16. **Produces:** CHANGELOG-Eintrag „Fähigkeit: Domänen-Unterordner (keine
Migration)"; `docs/INDEX.md` mit genau einer Zeile je Dokument (beide existieren seit 2026-12-14 mit
Status `APPROVED (2026-12-14)`, Zähler unverändert) und konsistentem `## specs (n)`/`## plans (n)`-Zähler;
Plan-Status `complete` (bzw. `IN PROGRESS` je Scheibe). **Consumes:** alle Tasks S1–S6.
**Depends on:** S6-T2, S6-T3 · **Parallel:** —

- [ ] Step 1: CHANGELOG-Eintrag schreiben — Fähigkeit, Nicht-Migration (D10), Verweis auf ADR 0009.
- [ ] Step 2: In `docs/INDEX.md` nur den Status der beiden bestehenden Zeilen fortschreiben (`complete`
  bzw. Datum) — **keine** neue Zeile, keine Zähleränderung.
- [ ] Step 3: `python3 scripts/doc-index-check.py --index docs/INDEX.md` → keine
  `doc-index.missing-entry`-Findings für Spec und Plan.
- [ ] Step 4: `python3 -m pytest tests/ -q -k "template or discovery or based_on or hermes or admin"
  --basetemp=/var/tmp/agent-meta-pytest` → grün; `python3 scripts/sync.py --dry-run` und
  `python3 scripts/sync.py --validate` → rc 0; `python3 scripts/consistency-check.py` → rc 0.
- [ ] Step 5: AC-15/AC-16 belegen: `git diff --stat -- tests/fixtures/topology-golden
  tests/fixtures/slimming-golden tests/fixtures/compact-golden standalone/agents
  tests/fixtures/ac01-baseline` ist leer; `git diff --diff-filter=RD --name-only -- agents/1-generic`
  ist leer; `git diff -- agents/2-platform` zeigt keine `based-on`-Zeile. (Ausführung durch den
  Orchestrator/`git`-Rolle — der Planer führt kein Git aus.)
- [ ] Step 6: Plan-Status setzen; Commit `docs: index domain subfolders spec and plan`.

**Acceptance:** AC-15 (Bestand grün ohne Golden-Churn), AC-16 (kein Rename/Delete, keine
`based-on`-Änderung, ADR/CHANGELOG nennen den Blast Radius).

## Verifikations-Kommandos je Scheibe

Grundlauf je Scheibe (alle fünf):

`python3 -m pytest tests/ -q -k "template or discovery or based_on or hermes or admin"
--basetemp=/var/tmp/agent-meta-pytest` · `python3 scripts/sync.py --dry-run` ·
`python3 scripts/sync.py --validate` · `python3 scripts/consistency-check.py` ·
`python3 -m pytest tests/test_template_slimming_equivalence.py -q --basetemp=/var/tmp/agent-meta-pytest`

- **S1:** `python3 -m pytest tests/test_discovery_helper.py tests/test_collect_sources_parity.py
  tests/test_config_domains_allowlist.py -q --basetemp=/var/tmp/agent-meta-pytest`
- **S2:** `python3 -m pytest tests/test_based_on_subpath.py tests/test_extends_nested_parity.py
  tests/test_config_audit.py tests/test_conventions_platform_cascade.py -q
  --basetemp=/var/tmp/agent-meta-pytest`
- **S3:** `python3 -m pytest tests/test_hermes_export.py tests/test_standalone_export_in_sync.py
  tests/test_auto_commit_authority_grants.py -q --basetemp=/var/tmp/agent-meta-pytest`
- **S4:** `python3 -m pytest tests/test_consistency_nested_templates.py
  tests/test_discovery_single_source.py -q --basetemp=/var/tmp/agent-meta-pytest` ·
  `python3 scripts/consistency-check.py --strict` (rc 0 auf dem Bestand erwartet)
- **S5:** `python3 -m pytest tests/test_admin_templates_nested.py tests/test_admin_server.py -q
  --basetemp=/var/tmp/agent-meta-pytest`
- **S6:** `python3 scripts/doc-index-check.py --index docs/INDEX.md` · Gesamtlauf
  `python3 -m pytest -q --basetemp=/var/tmp/agent-meta-pytest`

## Risiko- und Blast-Radius

- **R-1 (26 registrierte Worktrees):** Ein Umzug invalidiert fremde Worktrees. Dieser Plan verschiebt
  nichts (D10); jeder Task mit `agents/1-generic`-Bezug ist rein lesend. Minderung: `S6-T4` Schritt 5
  belegt `git diff --diff-filter=RD -- agents/1-generic` = leer.
- **R-2 (~150 Pfad-Literale):** `tests/test_template_slimming_equivalence.py:536-1118` listet Rollenpfade
  wörtlich in `paths=(...)`-Tupeln. Unberührt (D10); die Golden-Suiten laufen je Scheibe mit, damit ein
  versehentlicher Pfadbau sofort auffällt.
- **R-3 (stille False-Negatives der vier Scanner):** `provider_literals`, `issue_labels`,
  `project_context_injection`, `consistency-check.collect_agent_files` überspringen verschachtelte
  Templates heute ohne Warnung. Minderung: IC-8-Tabelle als geschlossene Liste (S4-T2), AC-11 je Scanner
  beobachtbar, AC-14-Grep-Guard (S4-T3); `config_audit`-IC-8-Zeilen landen bewusst in S2-T1, damit der
  Guard in S4 keine offene Datei meldet.
- **R-4 (`admin-server.py:2631-2635` `SecurityError` auf `/`):** Die heutige „Validierung" ist eine
  Blocklist. Wird sie nur entfernt, öffnet sich Traversal. Minderung: `validate_role_id` als Allowlist
  (IC-1), vier Negativfälle in AC-10/S5-T1, unveränderter Schreibpfad außerhalb `agents/1-generic`.
- **R-5 (`config_audit.py:39-41` strikter `_BASED_ON_RE`):** Der strengere der zwei Leser ist heute der
  blinde (`continue` ohne Meldung). Minderung: Regex-Erweiterung plus die zwei Findings; der Test importiert
  die Regex künftig (S2-T3), damit sie nicht mehr auseinanderläuft (Spec-R11).
- **R-6 (18 `based-on`-Pins):** Jede Änderung an `agents/2-platform/*.md` würde 18 Pins berühren.
  Minderung: kein Task schreibt in `agents/2-platform/**`; AC-16 prüft die Unverändertheit, S2-T1 belegt
  die Rückwärtskompatibilität der Regex gegen alle 18 Pins.
- **R-7 (Golden-Churn):** Neue Renderpfade könnten `topology-golden`/`slimming-golden`/`compact-golden`/
  `standalone/agents` verschieben. Minderung: AC-15 verlangt byte-identische Fixtures **ohne**
  Golden-Update; jede Scheibe endet mit dem Golden-Lauf; S6-T4 belegt den leeren `git diff --stat`.
- **R-8 (K5-Nebenwirkung):** Die `extends`-Korrektur macht einen toten Kompositionspfad lebendig; Rollen
  könnten andere `tools:` sehen. Minderung: eigener Test (AC-8), ADR-Nennung in D11, Prüfung der 10
  `extends`-Stellen auf explizite `tools:`-Deklaration (S2-T2 Schritt 2).
- **R-9 (Parallelarbeit #676):** `rules/2-platform/**`, `agents/2-platform/hacs-*` und
  `tests/test_platform_hacs_preset.py` laufen parallel. Minderung: kein Task berührt diese Pfade;
  gemeinsame Berührungspunkte `docs/INDEX.md`/`CHANGELOG.md` liegen ausschließlich in S6 (zuletzt mergen).

## Offene Punkte

1. **OQ-1 ✔ ENTSCHIEDEN (2026-12-14, Gate 2 erfüllt):** Startinhalt `config/domains.yaml` =
   **`[se, knowledge]`**, nicht leer. Beleg: `config/role-defaults.yaml` trägt 14× `group: se` und 7×
   `group: knowledge` (21 Rollen). Verbindlich für S1-T2 und alle Fixtures mit Domänenordner; eine weitere
   Domäne ist später ein Allowlist-Eintrag, keine Code-Änderung.
2. **OQ-3 ✔ ENTSCHIEDEN (2026-12-14, Gate 4 erfüllt):** Tiefe 2 (`se/backend/<role>.md`) wird **nicht**
   unterstützt. `MAX_DEPTH = 1`, `max_depth > 1` ist ungültig; ein Ordner unterhalb einer Domäne wird bei
   Fund als Validierungsfehler gemeldet (D1, N6). Die Helper-Signatur bleibt schlank, keine Rekursion über
   eine Ebene hinaus.
3. **OQ-2 — außerhalb dieses Plans (vom User bestätigt: nicht in diesem Slice):** Zeitpunkt und Zuschnitt
   der physischen Neu-Clusterung (eigene Migrations-Spec vs. Sammel-PR) ist nach D10 **kein** Gate und kein
   Task; S6-T1/S6-T4 zitieren nur den Blast Radius (18 Pins, ~150 Literale, 26 Worktrees).
4. **Entschieden (referenziert, nicht erneut zu klären):** OQ-4 = kein `domain:`-Feld (D4) · OQ-5 = keine
   Ordner-Spiegelung im Export (D8) · OQ-6 = Duplikat-Severity ERROR (D7) · OQ-7 = #877 wird benannt,
   nicht gebaut (N4) · OQ-8 = `group:`-vs-Domänen-Abweichung wird bewusst nicht geprüft · OQ-9 = keine
   A2A-Adressierung über `domain/role` (D2).
5. **R-4 (Spec-Traceability):** Die Spec-Warnung „spec-id ohne Plan" (`spec_plan.py:552-566`) verschwindet
   mit diesem Plan; sie ist ein WARNING und kein Task.

## Nicht-Ziele

- **Keine physische Migration** (D10, N5): kein `git mv`, kein Rename/Delete unter `agents/1-generic/`,
  keine Umstellung der 18 `based-on`-Pins und keine Berührung der ~150 Pfad-Literale.
- **Kein neues Top-Level-Layer** `3-domain/` (D12, N2): `agents/` bleibt `0-external`/`1-generic`/
  `2-platform`.
- **Keine Domain-Nesting für `rules/`, `hooks/`, `commands`** (N3): deren Discovery bleibt unverändert.
- **#877 (Subplatform-/Familien-Layer) wird nicht umgebaut** (N4): der Plan benennt nur die Schnittstelle
  (`iter_role_templates` + globale Stem-Eindeutigkeit), keine Implementierung.
- **Kein `domain:`-Feld** in `role-defaults.yaml` oder Template-Frontmatter (D4/N7); keine Änderung an
  `activation_groups` (N11).
- **Kein Ordner-Mirroring im Export** (D8/N8); keine neuen Always-on-Platzhalter, kein neuer Key in
  Schema/Platform-Configs.
- **Keine Implementierung durch diesen Plan:** der Plan ändert außer sich selbst keine Datei; kein Commit,
  kein Push, kein PR, kein `gh` im Rahmen der Planerstellung.

## Self-Review (Spec ↔ Task ↔ Acceptance)

| AC | IC | Task(s) | Nachweis |
|---|---|---|---|
| AC-1 | IC-1, IC-2 | S1-T1, S1-T3 | `tests/test_discovery_helper.py` (98, `domain is None`), `tests/test_collect_sources_parity.py` (Mengengleichheit) |
| AC-2 | IC-1 | S1-T1 | Fixture `knowledge/knowledge-ingestor.md`, `_reserved/x.md`, `se/backend/deep.md`; `role_path`-Treffer und `None` |
| AC-3 | IC-1 | S1-T1 | `DiscoveryError` bei unlesbarem Ordner, Symlink einmal gewarnt, `validate_role_id`-`ValueError`-Matrix |
| AC-4 | IC-2 | S1-T3 | Render-Fall im Paritätstest, `sync.py --check` gegen Fixture, 12 Aufrufstellen unverändert |
| AC-5 | IC-3 | S1-T3, S4-T1 | Duplikat-Fixture → rc 1, ein `discovery.duplicate-role-stem`, flache Gewinner-Datei belegt |
| AC-6 | IC-4 | S2-T1, S2-T3 | `tests/test_based_on_subpath.py` (Subpath-Match, 18 Pins identisch), Regex-Import im Bestandstest |
| AC-7 | IC-4 | S2-T1 | `based-on.unresolved` / `based-on.invalid` mit Pin-Wert und erwartetem Pfad, kein `continue` |
| AC-8 | IC-5 | S2-T2 | `tests/test_extends_nested_parity.py` (gleicher `Path`, lebendige Komposition, Traversal) |
| AC-9 | IC-6 | S3-T1, S3-T2 | `standalone/agents/<role>.md` flach, `roles.<role>` im Manifest, `source = rel_source` |
| AC-10 | IC-7 | S5-T1, S5-T2, S5-T3 | Liste mit `domain/role`, PUT auf Domänen-ID, vier Ablehnungsfälle, 400 statt 500 |
| AC-11 | IC-8 | S4-T2 | drei Scanner sehen die Fixture-Domänen-Rolle (Literal, Issue-Label, `{{PROJECT_CONTEXT}}`) |
| AC-12 | IC-8, IC-3 | S2-T3, S4-T1, S4-T3 | kein `templates_without_default` mit Entry, genau eins ohne Entry, keine falschen Orphans |
| AC-13 | IC-9 | S1-T2, S4-T1 | `load_domains`-Fehlerpfade, leer = fail-closed; Findings in S4-T1 |
| AC-14 | IC-8, IC-1 | S4-T3 | `tests/test_discovery_single_source.py` (nur `discovery.py` globbt Rollen) |
| AC-15 | alle | S3-T3, S6-T4 | 98-Pin grün; Golden-Pfade byte-identisch (`git diff --stat` leer) |
| AC-16 | D10, N5 | S6-T1, S6-T4 | ADR 0009 + CHANGELOG nennen Blast Radius; kein Rename/Delete, keine `based-on`-Änderung |

**Datei-Abdeckung (37/37).** S1: `scripts/lib/discovery.py` (S1-T1), `config/domains.yaml` (S1-T2),
`scripts/lib/frontmatter.py` (S1-T3), `tests/test_discovery_helper.py` (S1-T1),
`tests/test_collect_sources_parity.py` (S1-T3), `tests/test_config_domains_allowlist.py` (S1-T2).
S2: `scripts/lib/config_audit.py` (S2-T1), `scripts/lib/subagent_permissions.py` (S2-T2),
`tests/test_conventions_platform_cascade.py` (S2-T3), `tests/test_based_on_subpath.py` (S2-T1),
`tests/test_extends_nested_parity.py` (S2-T2), `tests/test_config_audit.py` (S2-T3).
S3: `scripts/lib/standalone.py` (S3-T1), `scripts/hermes_export.py` (S3-T2),
`scripts/lib/auto_commit.py` (S3-T3), `tests/test_hermes_export.py` (S3-T2),
`tests/test_standalone_export_in_sync.py` (S3-T1), `tests/test_auto_commit_authority_grants.py` (S3-T3).
S4: `scripts/lib/consistency/discovery.py` (S4-T1), `scripts/lib/consistency/provider_literals.py` (S4-T2),
`scripts/lib/consistency/issue_labels.py` (S4-T2), `scripts/lib/consistency/project_context_injection.py`
(S4-T2), `scripts/lib/consistency/crossrefs.py` (S4-T3), `scripts/consistency-check.py` (S4-T1),
`tests/test_consistency_nested_templates.py` (S4-T1), `tests/test_discovery_single_source.py` (S4-T3).
S5: `scripts/admin-server.py` (S5-T2), `tests/test_admin_server.py` (S5-T2),
`tests/test_admin_templates_nested.py` (S5-T1), `docs/api/admin-ui-reference.md` (S5-T3).
S6: `docs/adr/0009-domain-subfolders.md` (S6-T1), `docs/architecture/01-layer-model.md` (S6-T2),
`rules/2-platform/agent-meta-conventions.md` (S6-T3), `README.md` (S6-T3), `CHANGELOG.md` (S6-T4),
`docs/INDEX.md` (S6-T4), `docs/guides/framework-reference.md` (S6-T2).

**Ownership-Disziplin.** `scripts/lib/config_audit.py` gehört S2-T1 (beide Änderungsgruppen IC-4 und
IC-8 derselben Datei in einem Task, weil die Spec die Datei nur in S2 führt — sonst wäre
`tests/test_discovery_single_source.py` beim Start von S4 sofort rot). `tests/test_consistency_nested_templates.py`
gehört S4-T1; S4-T2 liest ihn und belegt dort nur seine drei Scanner-Fälle. Parallel-Gruppen nur bei
disjunkter Dateiliste: **PG-S2-A** {S2-T2, S2-T3}, **PG-S3-A** {S3-T1, S3-T3}, **PG-S4-A** {S4-T2,
S4-T3}, **PG-S5-A** {S5-T2, S5-T3}, **PG-S6-A** {S6-T2, S6-T3}.

**Verbleibende Vorbehalte.** Gate 1 (Spec + Plan `APPROVED`), Gate 2 (OQ-1 `[se, knowledge]`) und Gate 4
(OQ-3 „genau eine Ebene") sind am **2026-12-14 erfüllt** — `S1-T1` ist startfähig. OQ-2 wird von keinem Task
behandelt und ist Nicht-Ziel (D10). Kein Task fasst
`agents/2-platform/**`, `rules/2-platform/hacs-*`-Regeln oder `tests/test_platform_hacs_preset.py` an.
