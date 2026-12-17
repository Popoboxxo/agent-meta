---
spec-id: SPEC-PR-TEMPLATES-2026-10-11
title: PR-Templates (generic / platform / project, mit Variablen) — Feature-Spezifikation
status: APPROVED
revision: 3
revised: 2026-12-16
related-spec: SPEC-CONTEXT-FILE-MODES-2026-09-13
related-issue: "#957"
---

# PR-Templates für agent-meta — Spec

> Status: **APPROVED (2026-12-16, Rev. 3)** — Freigabe durch den User (Welle B, 2026-12-15); F-1…F-5 entschieden.
> Diese Datei ist eine Spezifikation: sie definiert Interface-Contracts und
> Akzeptanzkriterien, enthält keine Implementierung und keinen Plan.
> Trace-Anker: `spec-id: SPEC-PR-TEMPLATES-2026-10-11` (unverändert gegenüber Rev. 1).
>
> Rev. 3 (2026-12-16): Nutzerentscheidungen F-1…F-5 eingetragen (Welle B, 2026-12-15) — F-1 = Option (b),
> F-2 = zwei getrennte Sidecars, F-3 = `default`/`bugfix`/`release`, F-4 = #548, F-5 = `pr-templates/`.
>
> Rev. 2 (2026-12-14) korrigiert drei Sachstände, die Rev. 1 falsch annahm: (a) die
> Platzhalter-Grace ist **nicht** das Zielverhalten (Fail-fast ab `2.1.0`), (b) die
> Issue-Templates-Familie existiert bereits (`scripts/lib/issue_conventions.py`) und wird
> wiederverwendet statt neu erfunden, (c) die offenen Fragen Q1–Q5 sind durch
> **Entscheidung 32** beantwortet. Details: §10.
>
> **Kein Plan:** es gibt keine Plandatei für #957 (die `#957`-Treffer unter `docs/plans/` sind
> Verweise aus Nachbarplänen, z. B. `2026-11-09-issue-label-taxonomy-plan.md`). Diese Spec ersetzt
> keinen Plan; sie ist Eingabe für einen eigenen Umsetzungsplan nach Freigabe.
>
> Provider-/Host-agnostisch ist Pflicht: Unterschiede (GitHub, GitLab, …) werden über
> Capability-Flags und Daten-Maps im Adapter-Registry ausgedrückt, nie über
> `if host == "GitHub"` im Code (Skill `provider-agnostic`,
> `tests/test_provider_agnostic_dispatch.py:363`).

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

- Agent-generierte Pull Requests haben keine einheitliche Struktur. Der `git`-Agent formuliert den
  PR-Body frei (`gh pr create --title … --body …`, `agents/1-generic/git.md:80`), der `release`-Agent
  ebenso. Reviewer bekommen mal Test-Plan, mal nicht; DoD-Gates (`dod-presets`), REQ-Traceability und
  Issue-Verknüpfung (`Closes #n`) hängen von der Tagesform des Agenten ab.
- Projekte, die ein PR-Template brauchen, pflegen es von Hand in `.github/` — ohne Anbindung an
  `project.yaml`, DoD-Preset, Plattform-Preset oder Sprache. Neue Projekte starten ohne Template.
- Gute Projekt-Templates bleiben im Projekt hängen. Es gibt keinen definierten Weg, ein Template
  als Vorschlag ins Framework zurückzugeben (analog zu `new-agent` / `new-platform-agent`).
- Die **Schwester-Familie existiert inzwischen**: Issue-Templates werden seit #1188 generiert
  (`issue-conventions.templates`, `scripts/lib/issue_conventions.py:1342`). Die PR-Seite derselben
  `.github/`-Ausgabefamilie hat keine Entsprechung — und darf keine **zweite** Infrastruktur
  daneben aufbauen (§3.5, §3.6).

### 1.2 Ziel

1. agent-meta liefert **PR-Templates in drei Schichten**, die denselben Vorrang haben wie Agenten und Rules:
   `1-generic` < `2-platform` < **Projekt-Override** (Projekt gewinnt).
2. Templates sind **parametrisierbar**: `{{VARIABLE}}`, `{{platform.<p>.<key>}}` und
   `{{#if FLAG}}…{{/if}}` werden zur Sync-Zeit aufgelöst (bestehende Substitution, kein neuer Dialekt).
3. `sync.py` schreibt das **wirksame** Template in den host-nativen Pfad (GitHub:
   `.github/pull_request_template.md` und `.github/PULL_REQUEST_TEMPLATE/<name>.md`), sodass Web-UI,
   `gh pr create` und Agenten dasselbe Template sehen.
4. Der **`agent-meta-manager`** kann Projekt-Templates als **globale (generic) oder Plattform-Vorschläge**
   zurückmelden und den Abstand zwischen Projekt-Override und Framework-Template anzeigen.
5. Default **aus**: ohne `pr-templates`-Block ist die Ausgabe byte-identisch zum Ist-Zustand.
6. **Wiederverwendung statt Neubau:** Host-Auflösung, Ownership-Marker, `off|scaffold|manage|force`-Semantik
   und Capability-Mapping der Issue-Templates-Familie gelten unverändert auch für PR-Templates
   (§3.5). Ein zweiter Satz Pfad-Maps, ein zweites Modus-Vokabular oder eine zweite
   Marker-Konvention ist ein Fehler, kein Feature.

### 1.3 Nicht-Ziele

- Keine automatische PR-Erstellung, kein Review-Bot, keine CI-/Actions-Generierung.
- **Keine Issue-Templates in dieser Spec.** Sie sind nicht mehr „Folge-Request" (das war Phase 3 in
  Rev. 1), sondern seit #1188 umgesetzt (`issue-conventions.templates.mode|force`). Diese Spec
  benutzt sie als Vorbild und Abgrenzung, ändert sie aber nicht.
- Kein eigener Template-Dialekt: es gibt keine Schleifen/Includes jenseits der bestehenden
  `{{VAR}}` / `{{#if}}`-Substitution.
- Kein Überschreiben nutzereigener Dateien außer über `force` (IC-06).
- Kein Ersatz für einen Umsetzungsplan: Reihenfolge, Tasks und Tests legt der Plan fest.

## 2. Ist-Zustand (verifiziert am Repo-Stand `main` @ `1998619e`, 2026-12-14)

| Baustein | Fundort | Relevanz |
|---|---|---|
| 3-Ebenen-Vorrang Agents/Rules | `docs/architecture/01-layer-model.md`, `agents/1-generic` → `agents/2-platform` → Extension | Vorbild für die Schichtung |
| Plattform-Variablen | `platform-configs/<platform>.defaults.yaml`, `.claude/platform-config.yaml`, `{{platform.<p>.<key>}}` | Quelle der Plattform-Variablen |
| Substitution + Conditionals | `scripts/lib/variables.py::substitute` (`:1074`), `strip_inactive_conditional_blocks`, `build_variables` | wird wiederverwendet |
| **Platzhalter-Vertrag** | `scripts/lib/variables.py:204` (`_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL = (2,1,0)`), `:228-244` (`grace_window_active`), `:274-295` (`_placeholder_keep`: `strict` oder Grace vorbei → `SyncError`) | **Fail-fast ist das Zielverhalten** |
| Grace-Fenster heute | `VERSION` = `2.0.0-beta.16`; `CHANGELOG.md:1455-1462` (#983) | Grace ist **noch offen**, kippt mit dem `2.1.0`-Release (§3.2) |
| **Issue-Templates-Familie** | `scripts/lib/issue_conventions.py:46` (`ISSUE_TEMPLATE_MODES = ("off","scaffold","manage")`), `:43`/`:51-54` (Ownership-Marker HTML/YAML), `:60-64` (Adapter-id → Verzeichnis/Suffix/Format), `:69-72` (Capability → Default-Familie), `:1183` (`carries_generated_marker`), `:1192` (`template_marker`), `:1197` (`issue_template_targets`), `:1342` (`write_issue_templates`) | **wird erweitert, nicht dupliziert** |
| Adapter-Registry | `config/issue-adapters.yaml:16-17` (Capabilities `labels`, `issue-forms`, `issue-templates`, …), `:59-63` (github), `:96-100` (gitlab); `scripts/lib/issue_adapters.py:490-511` (`inherit` → `git.platform` + Alias-Tabelle) | Host-Auflösung ohne Namens-Literal |
| `git.platform` | `config/project-config.schema.json:2248-2262` (Enum GitHub/GitLab/Gitea/Codeberg) | kanonische Host-Quelle (nicht `GIT_PLATFORM` lesen, IC-03) |
| Template-Sektion im Schema | `config/project-config.schema.json:770` (`issue-conventions`), `:919-937` (`templates.mode|force`) | Muster für den `pr-templates`-Block |
| Drift-Anbindung | `scripts/lib/generated_file_drift.py:41-46` (Import aus `issue_conventions`), `:63` (`issue_template_rel_paths`), `:727`/`:945` (Registrierung in Scan/Resolve) | Drift-Mechanik der Familie |
| Sync-Stage | `scripts/lib/cli_commands.py:2239-2265` (`_sync_issue_templates`, „Stage 12a2"), Aufruf `:2367` | Position der neuen Stage (12a3) |
| Atomares Schreiben | `scripts/lib/io.py:603` (`write_checked`, Secret-Scan, `--dry-run`/`--check`) | Schreibpfad |
| Placeholder-Builtins | `scripts/lib/consistency/placeholders.py:12` (`_BUILTIN_VARS`), `:329` (Familien-Regexe, z. B. `PAL_`) | Registrierung neuer Variablen |
| Preset-Muster | `config/rules-presets.yaml:321` (`rule-gates`), `config/dod-presets.yaml`, `config/conventions-presets.yaml` | Vorbild für Default-Verhalten und Gates |
| Release-Kopplung | `scripts/lib/release_scaffold.py:65-83` (`release.distribution` → `RELEASE_PROCESS.<distribution>.md`, sonst `log.skip`) | Vorbild für Entscheidung 32 Q5 |
| Rückmeldeweg ins Framework | `agents/1-generic/meta-feedback.md` (Labels `new-agent`, `new-platform-agent`), Manager §7 | Vorbild für Template-Vorschläge |
| PR-Erstellung heute | `agents/1-generic/git.md:80` (`gh pr create --title … --body …`) | Konsument des Templates |
| Klassifikation | `docs/superpowers/plans/2026-11-10-backlog-roadmap.md:69` (`957 | ECHT_OFFEN | L`), `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:190` (`#957 (L)`) | Größenordnung **L** |
| Entscheidungen | `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:269` (Entscheidung 32, Q1–Q5) | ersetzt Q1–Q5 aus Rev. 1 |

Nicht vorhanden: `pull_request_template` im Framework-Code, ein `pr-templates/`-Quellverzeichnis, ein
#957-Plan, eine PR-Template-Familie im Adapter-Registry.

## 3. Konzept

### 3.1 Schichten und Auflösung

```
pr-templates/1-generic/<name>.md                 # Framework, für alle Projekte
pr-templates/2-platform/<platform>-<name>.md     # Framework, nur für aktive Plattform(en)
<projekt>/.meta-config/pr-templates/<name>.md    # Projekt-Override, vom Projekt besessen
```

Auflösung je Name `N`: **Projekt** > **Plattform** > **Generic**. Bei mehreren aktiven Plattformen
gewinnt die Reihenfolge in `platforms:`; existiert `<platform>-N.md` für mehrere aktive Plattformen,
wird gewarnt (§7, Entscheidung 32 Q4). Ein Name ohne Datei in irgendeiner Schicht ist ein
Konfigurationsfehler (IC-02).

Mitgelieferte Generic-Namen: `default` (Standard-PR), `bugfix`, `release` (variantenabhängig, Q5),
`docs`; der exakte MVP-Schnitt ist offen (§7, F-3).

Der Ablageort der Framework-Quellen (`pr-templates/` an der Repo-Wurzel vs. `templates/pr-templates/`)
und der Override-Pfad `.meta-config/pr-templates/` müssen mit der Artefakt-Locations-Matrix (#1186)
deckungsgleich sein; die Abweichung ist als offene Frage F-5 markiert, nicht stillschweigend entschieden.

### 3.2 Variablen

Auflösung zur Sync-Zeit mit der bestehenden Substitution (`variables.substitute`, Conditionals vor
Variablen). Verfügbar:

| Variable | Quelle | Status |
|---|---|---|
| `{{PROJECT_NAME}}`, `{{GIT_MAIN_BRANCH}}`, `{{GIT_PLATFORM}}`, `{{CODE_LANGUAGE}}`, `{{DOCS_LANGUAGE}}` | `build_variables` | vorhanden |
| `{{platform.<p>.<key>}}` | Platform-Config, Projekt-Override gewinnt | vorhanden |
| `{{DOD_*}}`-Flags (`DOD_REQ_TRACEABILITY`, `DOD_TESTS_REQUIRED`, `DOD_CODEBASE_OVERVIEW`, …) für `{{#if}}` | `scripts/lib/config.py:4291-4336` | vorhanden |
| `{{PR_TEMPLATE_NAME}}` | Name des gerade gerenderten Templates | **neu** |
| `{{DOD_CHECKLIST_BLOCK}}` | Checkbox-Liste der aktiven DoD-Gates, abgeleitet aus **derselben** aufgelösten DoD-Menge wie die `DOD_*`-Flags (keine zweite DoD-Auflösung) | **neu** |
| `{{PR_VARS.<key>}}` | projektlokale Werte aus `pr-templates.variables` | **neu** (dynamische Familie) |

Zwei Phasen, strikt getrennt:

- **Sync-Zeit** (`{{…}}`): wird beim Sync ersetzt.
- **PR-Zeit** (`<!-- fill: … -->`): Hinweis-Kommentare für den PR-Autor bzw. den `git`-Agenten, bleiben
  unverändert im Template und werden beim Erstellen des PR ausgefüllt.

**Platzhalter-Vertrag (Rev. 2, korrigiert).** Ein nicht auflösbarer Platzhalter ist **kein**
Durchreichen mit Warnung, sondern ein Fehler:

- Ab `VERSION >= 2.1.0` bricht der Sync mit `SyncError` ab
  (`scripts/lib/variables.py:274-295`; `_UNRESOLVED_PLACEHOLDER_GRACE_UNTIL = (2,1,0)`, `:204`).
- Bis dahin gilt die angekündigte Grace: Warnung, Token bleibt stehen
  (`variables.py:261-271`); sie ist **kein** unterstütztes Verhalten dieser Spec.
- Nur Tokens, die den Conditional-Strip überleben, werden bewertet: ein Token in einem inaktiven
  `{{#if}}`/`{{#unless}}`-Zweig warnt und bricht nie ab.
- `strict=True`-Aufrufer (`variables.substitute(..., strict=...)`) brechen unabhängig von der Grace ab.
- Für PR-Templates gilt **keine** Sonderregel: jede hier eingeführte Variable wird in
  `_BUILTIN_VARS` bzw. als Familie registriert (IC-04), damit ein korrekt konfiguriertes Projekt den
  Fehlerpfad nie erreicht.
- `PR_VARS`-Schlüssel sind gewöhnliche Variablen: ein fehlender Schlüssel läuft durch denselben
  `_placeholder_keep`-Pfad (Warnung bis `2.1.0`, danach `SyncError`) — die Rev.-1-Aussage
  „fehlender Key warnt dauerhaft" ist damit **superseded**.

### 3.3 Konfiguration (`project.yaml`)

```yaml
pr-templates:
  enabled: false                # Master-Schalter; Default false -> keine Ausgabe, keine Rule, byte-stabil
  mode: off                     # off | scaffold | manage  (Vokabular der Issue-Familie, IC-06)
  force: false                  # nur mode: manage; überschreibt auch markerlose Dateien
  default: default              # Name für pull_request_template.md
  templates: [default, bugfix, release]   # zusätzlich benannte Dateien (Q2: Default UND benannt)
  variables:                    # -> {{PR_VARS.<key>}}
    ticket_prefix: "PROJ"
    reviewers_hint: "@team-backend"
```

- `config/project-config.schema.json` erhält einen geschlossenen Block (`additionalProperties: false`):
  `mode` als Enum aus `ISSUE_TEMPLATE_MODES`, `force` bool, `default`/`templates` string-Listen,
  `variables` als offene Map.
- `enabled: false` oder `mode: off` ⇒ keine Ausgabe. Beide existieren, weil `rule-gates` eine
  Dot-Path-Bedingung auf einen bool braucht (`requires: pr-templates.enabled`) und weil das
  Modus-Vokabular der Familie wiederverwendet werden soll.
- `release`-Template (Entscheidung 32 Q5): ist `release` in `templates:`, wird die Variante zu
  `release.distribution` gewählt (`pr-templates/1-generic/release.<distribution>.md`), analog
  `release_scaffold.py:65-83`. Fehlt `release.distribution` → `log.skip`; existiert die Variante
  nicht → Warnung mit Pfad und Skip (kein Abbruch).
- Template-Inhalte sind **Englisch**; jedes Template trägt eine Fill-Hinweis-Zeile
  `<!-- fill: write the PR body in the language configured in {{DOCS_LANGUAGE}} -->`
  (Entscheidung 32 Q3). Projekt-Overrides dürfen davon abweichen.

### 3.4 Host-Mapping: capability-getrieben, keine zweite Pfad-Datei

Rev. 1 schlug `config/pr-template-hosts.yaml` vor. Das ist **verworfen** (Duplikat der
Adapter-Registry). Stattdessen:

1. `config/issue-adapters.yaml` erhält je Adapter genau eine zusätzliche Capability — `pull-request-templates`
   (GitHub) bzw. `merge-request-templates` (GitLab). Kein Adapter-Name im Code.
2. Die Pfad-Daten liegen als **Daten-Map** neben der bestehenden Issue-Map im selben Modul, dessen
   Form `_ISSUE_TEMPLATE_FAMILIES` gespiegelt wird (`issue_conventions.py:60-64`):

```python
# Daten, kein Control-Flow: (capability, default_rel, named_dir, suffix, format)
_PR_TEMPLATE_FAMILIES = {
    "github": (("pull-request-templates", ".github/pull_request_template.md",
                ".github/PULL_REQUEST_TEMPLATE", ".md", "markdown"),),
    "gitlab": (("merge-request-templates", ".gitlab/merge_request_templates/Default.md",
                ".gitlab/merge_request_templates", ".md", "markdown"),),
}
```

3. Ein Adapter ohne die Capability erzeugt **keine** Ziele (Capability-Gate). Aufgelöst wird über
   `git.platform` + Alias-Tabelle (`issue_adapters.py:490-511`), nicht über `GIT_PLATFORM`.
4. Pfade laufen durch `safe_path`; Schreiben nur über `write_checked` (`io.py:603`).

### 3.5 Verhältnis zur Issue-Templates-Familie

| Aspekt | bereits vorhanden (`issue_conventions.py` / Registry) | zusätzlich für PR-Templates nötig |
|---|---|---|
| Host-/Adapter-Auflösung | `inherit` → `git.platform`, Alias-Tabelle, Capabilities (`issue_adapters.py:490-511`) | neue Capabilities `pull-request-templates` / `merge-request-templates`; Capability-Gate auf die PR-Familie |
| Pfad-Mapping | `_ISSUE_TEMPLATE_FAMILIES` (Adapter-id) + `_CAPABILITY_TEMPLATE_FAMILIES` (Fallback), `issue_conventions.py:60-72` | zweite **Daten**-Map `_PR_TEMPLATE_FAMILIES` (§3.4); Named-Templates `.github/PULL_REQUEST_TEMPLATE/<name>.md` (die Issue-Familie kennt keine Named-Varianten) |
| Modi | `ISSUE_TEMPLATE_MODES = ("off","scaffold","manage")` + `force` (`:46`, `:1362-1399`) | nichts Neues: Vokabular und Semantik werden übernommen (IC-06) |
| Ownership | Marker-Kern `generated by agent-meta: …; do not edit`, `GENERATED_MARKER`, `template_marker(fmt)`, `carries_generated_marker` (`:39-54`, `:1183-1194`) | PR-spezifischer Marker-Kern (`…: pr-template; do not edit`) und dieselbe Framing-Regel (HTML-Kommentar, da Markdown) |
| Drift | `issue_template_rel_paths` (`generated_file_drift.py:63`), Registrierung `:727`/`:945`, `generated-file-hashes.json` | Entscheidung 32 Q1: **eigener Index** (`.meta-config/pr-template-index.json`, IC-12) — bewusst abweichend von D11/#1188, Konflikt siehe F-2 |
| Sync-Stage | `_sync_issue_templates` „Stage 12a2", `cli_commands.py:2239-2265`, Aufruf `:2367` | Stage 12a3 direkt danach (gleiche Positionsregel: nach Drift-Scan, vor Hash-Capture) |
| Schema | `issue-conventions.templates` (`schema:919-937`) | eigener `pr-templates`-Block (§3.3) mit demselben Modus-Enum |
| Zusätzliche PR-Belange | — | Named-Template-Auswahl (Web-UI `?template=`, CLI-Flag), `{{PR_TEMPLATE_NAME}}` / `{{DOD_CHECKLIST_BLOCK}}` / `{{PR_VARS.*}}`, Drei-Schichten-Auflösung mit Projekt-Override, Manager-Vorschläge, Rule + Verweise in `git.md`/`release.md` |

Beide Familien schreiben unter `.github/`; ihre Erzeugung bleibt **seriell** (Stage 12a2 vor 12a3), damit
der Marker-Vertrag nur einmal definiert wird (#1188-Entscheidung, dort Zeile 973).

### 3.6 Konsolidierung: drei Optionen (F-1 entschieden: Option (b))

| Option | Was entsteht | Pro | Contra |
|---|---|---|---|
| **(a)** eigenes Modul `scripts/lib/pr_templates.py` **mit eigener Host-Config** (`config/pr-template-hosts.yaml`) | vollständig getrennte Familie | maximale Isolation, kein Eingriff in freigegebenen #1188-Code; Modulname passt | dupliziert Pfad-Map, Modus-Vokabular, Marker-Konvention, Capability-Gate; dritte Stelle, an der Adapter-Namen als Literal auftauchen können (AC-18-Risiko); zwei Wahrheiten für `.github/`-Ownership; widerspricht §1.2 Ziel 6 |
| **(b)** zweite Ausgabefamilie **in `issue_conventions.py`** (geteilte Host-Map, Ownership, Modi, Capability-Map; Drift-Basis bleibt getrennt, Q1/F-2) | eine Datei, zwei Familien | ein Marker-Vertrag, ein Modus-Vokabular, **eine** Capability-Map; Stage-/Schema-Muster identisch; wenigster neuer Code; AC-20 direkt erfüllbar | Modul wächst (heute ~1500 Zeilen); der Name `issue_conventions` wird zum Misnomer (Umbenennung/Split als Folgeaufgabe); Änderung an freigegebenem #1188-Code; Gefahr, PR-Ausgabe an `issue-conventions.enabled` zu koppeln (muss ausdrücklich entkoppelt bleiben) |
| **(c)** eigenes Modul `scripts/lib/pr_templates.py`, das Bausteine aus `issue_conventions` **importiert** (`ISSUE_TEMPLATE_MODES` → `TEMPLATE_MODES`, `carries_generated_marker`, `template_marker`, Capability-Helper) | Trennung + Wiederverwendung | kein Duplikat, Modulname passt, `issue_conventions.py` bleibt schlank | Bausteine müssen extrahiert/umbenannt werden (ebenfalls Eingriff in #1188-Code); geteilte Konstanten behalten Issue-Namen oder brauchen eine dritte gemeinsame Ablage; mehr Import-Kanten |

**Empfehlung:** Option **(b)** — ein Marker-Vertrag und ein Modus-Vokabular für beide `.github/`-Familien
ist der einzige Weg, AC-20 („genau eine Pfad-Quelle") belastbar zu testen. Fällt im Plan auf, dass
`issue_conventions.py` die Größenordnung sprengt, ist **(c)** der Rückfallweg (Extraktion statt Duplikat);
**(a)** wird nicht empfohlen.

**Gewählt (2026-12-16): Option (b)** — die Wahl ist damit keine offene Frage mehr (§7, F-1).

## 4. Interface-Contracts

### IC-01 Dateilayout und Quellen
- Neue Quellverzeichnisse `pr-templates/1-generic/` (MVP) und `pr-templates/2-platform/` (Phase 1);
  Ablageort gegen #1186 abzugleichen (F-5).
- Jede Template-Datei hat YAML-Frontmatter: `name`, `version`, `description`, `required-sections`
  (Liste von Überschriften), optional `platform`, `based-on`, `distribution` (nur `release`). Frontmatter
  wird **nicht** in die Ausgabe übernommen.
- Gerenderte Datei beginnt mit dem PR-Ownership-Marker (§3.5, HTML-Kommentar), gefolgt vom
  Fill-Hinweis zur Sprache (`{{DOCS_LANGUAGE}}`, §3.3).
- Version-Bump bei Inhaltsänderung gemäß `rules/2-platform/agent-meta-conventions.md`.
- Neue Namen, die in `templates:` referenziert werden, müssen in mindestens einer Schicht existieren
  (sonst IC-02-Fehler).

### IC-02 Kern-API (optionsunabhängig)
Die Umsetzung lebt je nach F-1 in `issue_conventions.py` (b) oder `pr_templates.py` (a/c). Die
Signaturen sind davon unabhängig:

```python
@dataclass(frozen=True)
class ResolvedPrTemplate:
    name: str
    layer: Literal["generic", "platform", "project"]
    source: Path
    required_sections: tuple[str, ...]
    distribution: str | None          # nur release-Varianten

def resolve_pr_templates(agent_meta_root: Path, project_root: Path, config: dict,
                         *, platforms: Sequence[str]) -> dict[str, ResolvedPrTemplate]
def render_pr_template(resolved: ResolvedPrTemplate, variables: dict, log: SyncLog) -> str
def sync_pr_templates(agent_meta_root: Path, project_root: Path, config: dict,
                      variables: dict, log: SyncLog, *, dry_run: bool) -> list[str]
def pr_template_status(agent_meta_root: Path, project_root: Path, config: dict) -> list[PrTemplateStatus]  # Phase 2
```

- `resolve_*`: unbekannter Name in `templates:`/`default:` → `SyncError` mit Liste verfügbarer Namen
  (`SyncError` aus `scripts/lib/errors.py:22`).
- `sync_pr_templates` ist Stage **12a3** in `_handle_sync`, direkt nach `_sync_issue_templates`
  (`cli_commands.py:2367`) und vor dem Hash-/Index-Capture; `enabled: false`/`mode: off` → `log.skip`,
  kein Schreibzugriff.
- Schreiben ausschließlich über `write_checked` (`io.py:603`), `dry_run` durchgereicht.
- Fail-soft für Betriebsfehler: `OSError` auf einer Zieldatei → Warnung, Sync läuft weiter
  (gleiche Regel wie `issue_conventions.py:1358-1360`). Konfigurationsfehler (IC-02, IC-03
  Namensauflösung) sind dagegen hart.

### IC-03 Host-/Adapter-Auflösung
Auflösung ausschließlich über das Adapter-Registry: `git.platform` → Alias-Tabelle → Adapter →
Capability der PR-Familie (`issue_adapters.py:490-511`, `issue_conventions.py:1229-1243` als Muster).
Kein `GIT_PLATFORM`-Env-Lesen, kein Host-Name im Control-Flow. Unbekannter/leerer `git.platform`,
fehlender Adapter oder fehlende Capability → Warnung `pr-templates.unknown-host`, kein Schreiben,
Sync-Exit 0 (Unterschied zur Issue-Familie, die still `[]` liefert — bewusst, weil hier der Nutzer
eine Datei erwartet). Pfade durch `safe_path` (kein Traversal).

### IC-04 Variablen
- `build_variables` ergänzt `PR_TEMPLATE_NAME`, `DOD_CHECKLIST_BLOCK` und je konfiguriertem Schlüssel
  `PR_VARS.<key>`.
- `scripts/lib/consistency/placeholders.py`: beide neuen Einzelvariablen in `_BUILTIN_VARS` (`:12`),
  die Familie `PR_VARS.<key>` als Regex neben `PAL_` (`:329`), sonst meldet `--validate` Fehlalarme.
- `DOD_CHECKLIST_BLOCK` wird aus der bereits aufgelösten DoD-Menge gebildet (`config.py:4291-4336`),
  nicht aus einer zweiten Auflösung; Reihenfolge ist die Preset-Reihenfolge (deterministisch).
- Fehlender Variablenwert folgt dem allgemeinen Platzhalter-Vertrag (§3.2): Warnung bis `2.1.0`,
  danach `SyncError`. Keine Sonderbehandlung für `PR_VARS`.

### IC-05 CLI
| Flag | Verhalten |
|---|---|
| `--create-pr-template NAME` | kopiert das **wirksame** Template (aktuelle Auflösung) als Projekt-Override nach `.meta-config/pr-templates/NAME.md`; überschreibt nie |
| `--pr-template-status` | Tabelle: Name, wirksame Schicht, Quelle, Version, Index-Status/Divergenz (Phase 2) |
| `--pr-template-diff NAME` | Unified-Diff Projekt-Override gegen Framework-Template (Phase 2) |

Alle Flags in `docs/api/cli-reference.md` und im Admin-UI-Referenzdokument. `--dry-run`/`--check`
schreiben weder Zieldatei noch Index.

### IC-06 Besitz, Adoption, Konflikte
Modi und Semantik werden **wörtlich** von `write_issue_templates` übernommen
(`issue_conventions.py:1342-1399`); ein zweites Modus-Vokabular ist unzulässig:

| `mode` | fehlende Datei | vorhandene Datei mit Marker | vorhandene Datei ohne Marker |
|---|---|---|---|
| `off` | nichts | nichts | nichts; Sync byte-identisch |
| `scaffold` | schreiben | **nie** anfassen (kein Backup, keine Warnung) | **nie** anfassen |
| `manage` | schreiben | überschreiben | unangetastet + Warnung `pr-templates.foreign-file` |
| `manage` + `force: true` | schreiben | überschreiben | überschreiben |

Zusätzlich:
- Eine von agent-meta geschriebene Datei, deren Inhalt vom Index-Eintrag abweicht (Hash-Abweichung):
  nicht überschreiben, Warnung `pr-templates.diverged`, `.sync-backup-*`; mit `force` überschreiben
  (IC-12).
- Löschen aus `templates:` entfernt die zuvor geschriebene, unveränderte Named-Datei (Stale-Cleanup
  wie bei Agents) — in `manage`, nicht in `scaffold`.
- `--create-pr-template` überschreibt nie, unabhängig von `force`.

### IC-07 Rule und Agenten
- Neue Rule `rules/1-generic/pr-template.md`: vor `gh pr create`/`glab mr create` das wirksame Template
  lesen, **jeden** Abschnitt ausfüllen, Checkboxen nicht löschen, Issue mit `Closes #n` verknüpfen,
  Body per `--body-file` übergeben. Kein Heredoc-Body.
- Gating über `config/rules-presets.yaml` (`rule-gates`, `:321`) mit `requires: pr-templates.enabled`;
  fail-closed wie die übrigen Gates.
- `agents/1-generic/git.md:80` und `release.md` verweisen auf die Rule statt auf einen freien Body
  (Version-Bump, `based-on`-Ketten prüfen).

### IC-08 Manager-Workflow (Vorschläge ins Framework)
Neuer Abschnitt im `agent-meta-manager` (neben §7 „Propose a new agent"):

| Scope | Aktion |
|---|---|
| Template ist projektübergreifend nützlich | `meta-feedback`, Label `new-pr-template` |
| Nur für eine Plattform | `meta-feedback`, Label `new-platform-pr-template` |
| Nur dieses Projekt | bleibt Projekt-Override |

Pflichtschritte: (1) `--pr-template-status`/`--pr-template-diff` auslesen, (2) Projektbezüge
(Namen, URLs, Ticket-Präfixe) durch Variablen ersetzen (`{{PROJECT_NAME}}`, `{{PR_VARS.…}}`),
(3) **Nutzerbestätigung vor dem Anlegen des Issues** (bestehende Manager-Regel §3), (4) Issue enthält
Template-Text, benutzte Variablen, Begründung, Plattform-Bezug. Umgekehrt: weicht das
Framework-Template von einem unveränderten Projekt-Override ab, schlägt der Manager
`adopt framework version` vor. `meta-feedback.md`: `ISSUE_TYPE`-Enum und Label-Tabelle um die zwei
Labels erweitern.

### IC-09 Validierung / Consistency-Check
Neue Checks (`scripts/lib/consistency/pr_templates.py`, Findings über `consistency/report.py`):
`pr-templates.missing-required-section` (Error), `pr-templates.unknown-placeholder` (Error),
`pr-templates.unknown-host` (Warning), `pr-templates.foreign-file` / `.diverged` (Warning),
`pr-templates.frontmatter` (Error: fehlende `name`/`version`/`required-sections`),
`pr-templates.index-missing` (Warning: generierte Datei ohne Index-Eintrag).
Nur aktiv, wenn `pr-templates.enabled`.

### IC-10 Gitignore / Standalone / Provider
- Zieldateien sind **versioniert** (nicht gitignoriert); kein Eintrag im Managed-Block.
- Der Schritt hängt am Git-Host, nicht am KI-Provider; `--render-standalone` bleibt unberührt
  (neue Variablen werden dort mit Defaults belegt, `scripts/lib/standalone.py:135-136` als Muster).

### IC-11 Doku und Szenarien
`docs/api/cli-reference.md`, `docs/guides/features/pr-templates.md` (neu),
`config/project-config.schema.json`, `howto/configs/project.yaml.example` **und**
`templates/configs/project.yaml.example` (beide, `tests/test_issue_conventions_schema.py:37-38`),
`tests/scenarios/registry.md` (neues Szenario `NN-pr-templates`), `CHANGELOG.md`.
`docs/architecture/01-layer-model.md` erhält einen Verweis nur, wenn die Family-Doku dort zentral ist
(optional, nicht AC-relevant).

### IC-12 Index und Drift (Entscheidung 32 Q1)
- Eigener Index `.meta-config/pr-template-index.json` (Sidecar, versioniert):
  `{"version": 1, "entries": {"<rel_path>": {"hash": "...", "name": "...", "layer": "...", "source": "..."}}}`.
- Er wird in derselben Stage geschrieben wie die Dateien (12a3) und nur, wenn die Datei geschrieben
  oder unverändert bestätigt wurde; `--dry-run`/`--check` schreiben ihn nicht.
- PR-Templates werden **nicht** in `generated-file-hashes.json` registriert und **nicht** in
  `issue_template_rel_paths` aufgenommen (Q1).
- Abwesenheit eines Index-Eintrags bei vorhandener Datei ⇒ Datei gilt als fremd (IC-06
  `foreign-file`/`scaffold`-Regel), bis `--create-pr-template` oder `force` sie übernimmt.
- Der Zielkonflikt mit D11 (#1188: `generated-file-hashes.json` für die Issue-Familie) ist als F-2
  offen, nicht stillschweigend aufgelöst.

## 5. Datenfluss

```
project.yaml pr-templates ─┐
platforms: [p]             ─┤
pr-templates/1-generic     ─┼─ resolve (Projekt > Plattform > Generic; Namen prüfen)
pr-templates/2-platform    ─┤
.meta-config/pr-templates  ─┘
          │
          ▼  build_variables (+ PR_TEMPLATE_NAME, DOD_CHECKLIST_BLOCK, PR_VARS.*)
     substitute + strip_inactive_conditional_blocks   (Fail-fast-Vertrag, §3.2)
          │
          ▼  Adapter-Registry: git.platform -> adapter -> capability -> _PR_TEMPLATE_FAMILIES
   mode/force + Index-Abgleich (.meta-config/pr-template-index.json)
          │
          ▼  write_checked -> .github/pull_request_template.md
                            + .github/PULL_REQUEST_TEMPLATE/<name>.md
          │
          ├─► Index-Update (Stage 12a3, vor Hash-Capture)
          ├─► GitHub-Web-UI / gh pr create (nativ)
          └─► git-/release-Agent via Rule pr-template (Body ausfüllen, --body-file)
```

Reihenfolge im Sync: Drift-Scan → Stage 12a (Issue-Doku) → Stage 12a2 (Issue-Templates) →
**Stage 12a3 (PR-Templates + Index)** → Hash-Capture.

## 6. Akzeptanzkriterien

Phase 0 (MVP: Generic + Projekt, GitHub, Sync, Rule):
1. **AC-01** Ohne `pr-templates`-Block, mit `enabled: false` oder `mode: off` ist die Sync-Ausgabe
   byte-identisch zum Stand vor dem Feature, es entsteht **kein** Index und **keine** `.github/`-Datei
   (Test: Vorher/Nachher über die Provider-Matrix, Muster von AC-9/#1188).
2. **AC-02** Mit `enabled: true`, `mode: scaffold`, `default: default` entsteht
   `.github/pull_request_template.md` mit aufgelösten Variablen; der Body ist Englisch und enthält den
   `{{DOCS_LANGUAGE}}`-Fill-Hinweis (Q3); ein Folgelauf ist idempotent und `sync.py --check` grün.
3. **AC-03** `templates: [default, bugfix, release]` erzeugt zusätzlich
   `.github/PULL_REQUEST_TEMPLATE/default.md` und `bugfix.md`; mit gesetztem `release.distribution`
   wird `release` aus `release.<distribution>.md` gerendert (Q5), ohne `release.distribution` wird
   `release` geskippt (`log.skip`) und der Sync bleibt erfolgreich.
4. **AC-04** Ein Projekt-Override `.meta-config/pr-templates/default.md` gewinnt gegen die
   Generic-Variante; die Ausgabe enthält den Override-Inhalt.
5. **AC-05** Die Modus-Semantik entspricht `write_issue_templates`
   (`issue_conventions.py:1342-1399`): in `scaffold` bleibt eine vorhandene Datei byte-identisch
   (kein Backup, keine Warnung); in `manage` bleibt eine markerlose Datei unangetastet und erzeugt
   `pr-templates.foreign-file`; `manage` + `force: true` überschreibt sie. Der Test benennt
   ausdrücklich, dass es **dieselbe** Mechanik ist und keine zweite.
6. **AC-06** Eine index-tragende, lokal geänderte Datei (Hash-Abweichung, IC-12) wird nicht
   überschrieben, erzeugt `pr-templates.diverged` plus `.sync-backup-*`; mit `force: true` wird sie
   überschrieben und der Index aktualisiert.
7. **AC-07** `--create-pr-template NAME` legt den Override aus dem wirksamen Template an und
   überschreibt nie eine vorhandene Datei (Exit 0 mit Hinweis).
8. **AC-08** `{{#if DOD_REQ_TRACEABILITY}}` / `{{#if DOD_TESTS_REQUIRED}}` schalten Abschnitte korrekt;
   `{{DOD_CHECKLIST_BLOCK}}` listet genau die im `dod-preset` aktiven Gates in Preset-Reihenfolge
   (Test vergleicht gegen die aufgelöste DoD-Menge, nicht gegen einen hartkodierten Text).
9. **AC-09** Unbekannter Name in `default:`/`templates:` bricht den Sync mit `SyncError` und Liste der
   verfügbaren Namen ab.
10. **AC-10** Rule `pr-template` ist nur bei `pr-templates.enabled: true` im Kontext aller Provider
    enthalten (`rule-gates`-Eintrag vorhanden); `agents/1-generic/git.md` verweist darauf.

Phase 1 (Plattform + Variablen + Validierung):
11. **AC-11** Platzhalter-Vertrag (§3.2) gilt unverändert: ein nicht auflösbarer Platzhalter in einem
    PR-Template erzeugt `pr-templates.unknown-placeholder` in `--validate` und bricht den Sync ab,
    sobald `VERSION >= 2.1.0` ist (`variables.py:204/274-295`); vorher warnt er und nennt den
    künftigen `SyncError` wörtlich. Ein Token in einem inaktiven Conditional-Zweig tut beides nicht.
    Alle von dieser Spec eingeführten Variablen sind registriert (IC-04), sodass ein korrekt
    konfiguriertes Projekt den Fehlerpfad nie erreicht.
12. **AC-12** Aktive Plattform mit `pr-templates/2-platform/<platform>-default.md` überschreibt
    Generic; `{{platform.<p>.<key>}}` wird mit dem Projekt-Override-Wert substituiert. Bei mehreren
    aktiven Plattformen entscheidet die Reihenfolge in `platforms:`; ein Namenskonflikt erzeugt eine
    Warnung (Q4).
13. **AC-13** Fehlender Pflicht-Abschnitt aus `required-sections` im Projekt-Override → Fehler
    `pr-templates.missing-required-section`.
14. **AC-14** Nicht auflösbarer Host (`git.platform` leer/unbekannt, Adapter fehlt oder trägt die
    PR-Capability nicht) → Warnung `pr-templates.unknown-host`, kein Schreiben, Sync-Exit 0.

Phase 2 (Manager):
15. **AC-15** `--pr-template-status` zeigt je Name Schicht, Quelle, Version und Index-/Divergenz-Status;
    `--pr-template-diff NAME` liefert einen Diff Override↔Framework.
16. **AC-16** `meta-feedback` kennt die Labels `new-pr-template` und `new-platform-pr-template`
    (`ISSUE_TYPE`-Enum, Label-Tabelle); das Manager-Template enthält den Abschnitt inklusive Pflicht
    zur Nutzerbestätigung und zur Variablisierung von Projektbezügen.
17. **AC-17** Szenario `NN-pr-templates` in `tests/scenarios/registry.md` mit ≥ 6 Asserts;
    `consistency-check.py` ist grün.

Quer (alle Phasen):
18. **AC-18** Kein Provider-/Host-/Adapter-Literal im Control-Flow: `test_no_provider_literal_usage_in_lib`
    (`tests/test_provider_agnostic_dispatch.py:363`) bleibt grün; neuer Test: die PR-Zielpfade werden
    ausschließlich aus dem Adapter-Registry plus `_PR_TEMPLATE_FAMILIES` (Daten) abgeleitet, ein
    Literal in einer Verzweigung schlägt fehl.
19. **AC-19** Läuft auf der CI-Matrix (Python 3.11, `.github/workflows/validate.yml:103/125/195`);
    nur Stdlib + PyYAML (`docs/adr/0001-pyyaml-runtime-ausnahme.md`).
20. **AC-20** (neu, Rev. 2) **Eine** Pfad-Quelle: das Repo enthält genau eine PR-Template-Pfad-Map
    (Daten-Map im Familienmodul), keine `config/pr-template-hosts.yaml` und keine zweite
    Adapter-Liste; ein Test leitet PR- und Issue-Ziele aus demselben Registry ab und schlägt fehl,
    wenn ein zweiter Mapping-Ort existiert.
21. **AC-21** (neu, Rev. 2) Eigener Index (Q1): `.meta-config/pr-template-index.json` wird in Stage 12a3
    geschrieben und gelesen; `--check`/`--dry-run` schreiben ihn nicht; PR-Templates erscheinen
    **nicht** in `generated-file-hashes.json` und nicht in `issue_template_rel_paths`; eine generierte
    Datei ohne Index-Eintrag gilt als fremd (kein Überschreiben ohne `force`).

## 7. Offene Fragen und Risiken

### Entschieden (Entscheidung 32, `phase-i-features-concept.md:269`)

| # | Entscheidung | Niederschlag |
|---|---|---|
| Q1 | **Eigener Index** für PR-Templates, **nicht** `generated-file-hashes.json` (Abweichung von der Rev.-1-Empfehlung) | IC-12, IC-06, AC-21; Zielkonflikt mit D11 → F-2 |
| Q2 | **Default-Template UND benannte Templates** | §3.3, §3.1, AC-02, AC-03 |
| Q3 | Templates **Englisch**, mit `DOCS_LANGUAGE`-Hinweis | §3.3, IC-01, AC-02 |
| Q4 | Schichtreihenfolge bei mehreren Plattformen = Reihenfolge in `platforms:` **plus Warnung** | §3.1, AC-12 |
| Q5 | `release`-Template **von Beginn an** an `release.distribution` gekoppelt | §3.3, IC-01 (`distribution`), AC-03 |

### Verbleibende offene Fragen (neu numeriert; F-1…F-5 entschieden 2026-12-16)

| # | Frage | Empfehlung / Eskalation |
|---|---|---|
| F-1 | **Konsolidierung** (§3.6): (a) eigenes Modul mit eigener Host-Config, (b) zweite Familie in `issue_conventions.py`, (c) eigenes Modul mit Import der Familien-Bausteine? | Empfehlung **(b)**, Rückfallweg (c); **(a)** nicht empfohlen. **Nutzerentscheidung vor Planerstellung** — blockiert die Dateiliste (§8: ±1 Modul) und AC-20. **Entschieden (2026-12-16): Option (b)** — zweite Ausgabefamilie in `issue_conventions.py` (geteilte Host-Map/Ownership/Modi/Capability-Map; kein Doppelbau) |
| F-2 | Entscheidung 32 Q1 (eigener Index) steht gegen D11 aus #1188 (`generated-file-hashes.json` für die Issue-Familie). Bei Option (b) teilen beide Familien Modul und Stage. | Vorschlag: **zwei getrennte Sidecars** (Q1 gilt), gemeinsame Schreib-API; D11 bleibt für die Issue-Familie unverändert. Bestätigung durch Nutzer nötig, weil es eine dokumentierte #1188-Entscheidung berührt. **Entschieden (2026-12-16): zwei getrennte Sidecars** — eigener PR-Template-Index (`.meta-config/pr-template-index.json`); `generated-file-hashes.json` (D11/#1188) bleibt für die Issue-Familie unverändert; gemeinsame Schreib-API |
| F-3 | Feinschnitt des MVP-Sets (Vorschlag `default/bugfix/release/docs`; `docs` ist fraglich, weil PR-Typ selten) | `default/bugfix/release` im MVP, `docs` in Phase 1; Entscheidung im Plan, nicht hier. **Entschieden (2026-12-16): MVP-Set `default`/`bugfix`/`release`**; `docs` erst Phase 1 |
| F-4 | Manager-Rückmeldung an das Framework: eigener Weg oder Anschluss an #548 (RFC-Themenquelle)? | #548 als Themenquelle nutzen, kein eigener RFC; im Plan verlinken. **Entschieden (2026-12-16): #548 als Themenquelle**, kein eigener RFC |
| F-5 | Ablageort der Framework-Quellen (`pr-templates/` vs. `templates/pr-templates/`) und des Override-Pfads gegen die Artefakt-Locations-Matrix (#1186, Prüf-Task P3) | Vor Planbeginn gegen #1186 abgleichen; bis dahin sind die Pfade in §3.1 vorläufig. **Entschieden (2026-12-16): `pr-templates/`** — gegen #1186/artifact-locations-Matrix geprüft; die Matrix regelt Framework-Template-Quellen nicht, die kleinste konforme Wahl bleibt `pr-templates/` (im Plan dokumentiert) |

### Risiken

| # | Risiko | Mitigation |
|---|---|---|
| R1 | Template-Drift durch manuelle Edits | IC-12/IC-06: Index-Hash, `.sync-backup-*`, `force` |
| R2 | Vertrauliche Projektinhalte im Upstream-Vorschlag | IC-08 Schritt 2+3 (Variablisierung, Nutzerbestätigung) |
| R3 | Zusätzliche Sync-Laufzeit | vernachlässigbar (Textdateien); AC-01 beweist Null-Effekt im Default |
| R4 | Zwei Familien schreiben unter `.github/` | serielle Stages 12a2 → 12a3, ein Marker-Vertrag (§3.5) |
| R5 | Der `2.1.0`-Flip macht jeden Template-Tippfehler zum Sync-Abbruch in **allen** Projekten | IC-04-Registrierung, AC-11, `--validate`-Finding; Release-Notiz im `CHANGELOG` |
| R6 | `issue_conventions.py` wächst über die Wartungsgrenze (Option b) | F-1: Rückfallweg (c) mit Extraktion; Split-Aufgabe im Plan |

## 8. Betroffene Dateien (Schätzung: 26 = 7 neu + 1 bedingt + 18 geändert; Klasse L)

**Neu (7, +1 bedingt):**

| Datei | Zweck |
|---|---|
| `pr-templates/1-generic/default.md` | Standard-PR |
| `pr-templates/1-generic/bugfix.md` | Bugfix-PR |
| `pr-templates/1-generic/release.<distribution>.md` | Release-PR (Q5) |
| `rules/1-generic/pr-template.md` | Master-Rule (IC-07) |
| `scripts/lib/consistency/pr_templates.py` | Findings (IC-09) |
| `tests/test_pr_templates.py` | AC-01…AC-11, AC-20, AC-21 |
| `docs/guides/features/pr-templates.md` | Nutzer-Guide |
| *(bedingt)* `scripts/lib/pr_templates.py` | nur Option (a)/(c) — bei (b) entfällt sie |
| *(Phase 1, nicht in der Summe)* `pr-templates/2-platform/<platform>-default.md` | Plattform-Schicht |

**Geändert (18):**

| Datei | Änderung |
|---|---|
| `scripts/lib/issue_conventions.py` | PR-Familie: Daten-Map, Render/Write, Marker (Option b) |
| `scripts/lib/generated_file_drift.py` | keine PR-Registrierung (Q1); nur Berührung, falls F-2 anders entscheidet |
| `scripts/lib/cli_commands.py` | Stage 12a3 + CLI-Handler (Muster `:2239-2265`, `:2367`) |
| `scripts/sync.py` | Flags `--create-pr-template`, `--pr-template-status`, `--pr-template-diff` |
| `scripts/lib/config.py` | `PR_TEMPLATE_NAME`, `DOD_CHECKLIST_BLOCK`, `PR_VARS.*` |
| `scripts/lib/consistency/placeholders.py` | Built-ins + Familien-Regex (§IC-04) |
| `config/project-config.schema.json` | `pr-templates`-Block (§3.3) |
| `config/issue-adapters.yaml` | Capabilities `pull-request-templates` / `merge-request-templates` |
| `config/rules-presets.yaml` | Rule-Eintrag + `rule-gates: pr-templates.enabled` |
| `howto/configs/project.yaml.example` | Abschnitt dokumentieren |
| `templates/configs/project.yaml.example` | dito (Schema-Test verlangt beide) |
| `agents/1-generic/git.md` | PR-Zeile verweist auf Rule, `--body-file` |
| `agents/1-generic/release.md` | dito |
| `agents/1-generic/agent-meta-manager.md` | Vorschlags-Abschnitt (IC-08) |
| `agents/1-generic/meta-feedback.md` | zwei Labels |
| `docs/api/cli-reference.md` | drei Flags |
| `tests/scenarios/registry.md` | Szenario `NN-pr-templates` |
| `CHANGELOG.md` | Feature-Eintrag inkl. 2.1.0-Hinweis (R5) |

Klassifikation **L** (bestätigt: `backlog-roadmap.md:69`, `phase-i-features-concept.md:190`), Status **DRAFT**.

## 9. Phasen

| Phase | Inhalt | Ergebnis |
|---|---|---|
| 0 | Generic + Projekt-Override, GitHub-Capability, Sync-Stage, Modus/Force, Index, `--create-pr-template`, Rule, AC-01…AC-10 | nutzbares MVP, Default aus |
| 1 | Plattform-Schicht, `PR_VARS`, Validierung/Consistency, `release`-Varianten vollständig, AC-11…AC-14 | volle Schichtung |
| 2 | Manager-Workflow (Status/Diff/Vorschlag), Labels, Szenario, AC-15…AC-17 | Rückfluss ins Framework |
| 3 | Weitere Hosts (GitLab-Capability ist vorbereitet, Pfade Phase 3), Admin-UI-Bereich | Ausbau |

Quer über alle Phasen: AC-18…AC-21.

## 10. Revisionen

| Datum | Revision | Änderung |
|---|---|---|
| 2026-10-11 | Rev. 1 | Erstentwurf |
| 2026-12-14 | Rev. 2 | Korrektur der Grace-Annahme, Einarbeitung der Issue-Templates-Familie, Entscheidung 32, Konsolidierungs-Optionen |

**Rev. 2 im Detail (2026-12-14):**

- **§3.2 / IC-04 / AC-11 — Platzhalter-Mechanik superseded.** Rev. 1 beschrieb „nicht auflösbarer
  Platzhalter bleibt stehen und warnt" als Verhalten. Korrekt ist: ab `VERSION >= 2.1.0` bricht der
  Sync mit `SyncError` ab (`variables.py:204/274-295`); bis dahin läuft die angekündigte Grace
  (`CHANGELOG.md:1455-1462`). `VERSION` steht heute auf `2.0.0-beta.16`, die Grace ist also **noch
  offen** und kippt mit dem `2.1.0`-Release — die Formulierung ist deshalb versionsunabhängig gefasst.
  Die Rev.-1-Superseded-Notiz in §3.2 bleibt inhaltlich gültig und ist in den Fließtext überführt.
  Betroffen: §3.2, IC-04, AC-11; `PR_VARS`-Sonderfall gestrichen.
- **Neu §3.5 — Verhältnis zur Issue-Templates-Familie.** `issue_conventions.py` (Modi, Marker,
  Capability-Map, Targets, Writer), `issue_adapters.py` (`git.platform`-Auflösung), Stage 12a2,
  Schema-Block und Drift-Anbindung sind vorhanden; die Spec erfindet sie nicht neu.
- **§3.4 — `config/pr-template-hosts.yaml` verworfen.** Host-Mapping läuft über Adapter-Capabilities
  plus eine Daten-Map, gespiegelt von `_ISSUE_TEMPLATE_FAMILIES`; IC-03 liest `git.platform` statt
  `GIT_PLATFORM`.
- **Neu §3.6 / F-1 — Konsolidierung als Optionsvergleich** (a), (b), (c) mit Pro/Contra und Empfehlung
  (b); **nicht entschieden**, Nutzerentscheidung.
- **§7 — Q1–Q5 ersetzt** durch „Entschieden (Entscheidung 32)"; verbleibende Fragen neu als F-1…F-5
  numeriert (neu hinzugekommen: F-1 Konsolidierung, F-2 Index vs. D11, F-5 Ablageort vs. #1186).
  Risiken um R4 (Familien-Kollision), R5 (2.1.0-Flip), R6 (Modulwachstum) ergänzt.
- **ACs nachgezogen, Nummern unverändert:** AC-01 (Default-aus explizit inkl. „kein Index"),
  AC-02 (Englisch/`DOCS_LANGUAGE`, Idempotenz), AC-03 (`release.distribution`-Variante),
  AC-05 (Modus/Force-Semantik = Familienmechanik, ausdrücklich benannt), AC-06 (Index statt
  Hash-Store), AC-08 (Checklist gegen aufgelöste DoD-Menge), AC-11 (Fail-fast), AC-12 (Q4-Warnung),
  AC-14 (Adapter/Capability statt Host-String), AC-18 (Capability-/Daten-Map statt Literal),
  AC-19 (Python 3.11 = CI-Matrix; Rev. 1 behauptete 3.9). **Neu:** AC-20 (eine Pfad-Quelle),
  AC-21 (eigener Index, Q1). Keine AC wurde umnumeriert; inhaltlich ersetzt wurde nur die
  Rev.-1-Aussage „fehlender `PR_VARS`-Key warnt dauerhaft" (jetzt Teil von AC-11).
- **§2 Ist-Zustand neu belegt** (Zeilenanker statt Prosa), **§8 auf 26 Dateien geschätzt**
  (7 neu + 1 bedingtes Modul bei Option (a)/(c) + 18 geändert), **§9 Phase 3 korrigiert**
  (Issue-Templates existieren bereits in #1188, kein Folge-Request mehr).
- **Status bleibt DRAFT.** Keine Freigabe erteilt; kein Plan ersetzt.
