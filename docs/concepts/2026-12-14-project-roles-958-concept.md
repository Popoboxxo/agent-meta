# Projektlokale Rollen (#958) — Concept

> Status: PROPOSED
> concept-id: CONCEPT-project-roles-958
> Datum: 2026-12-14
> Block: I-958 (Phase I, `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:87`, `:166-171`; User-Freigabe I-N10 `:169`)
> Issue: #958 (offen). Der Rahmen ist bereits entschieden: „Projekt-spezifische Rollen implementieren" (Context-Profiles-Spec `docs/specs/2026-10-11-context-profiles-spec.md`, Q16 `:2585`, IC-20 `:1004-1022`, AC-53 `:2216`); IC-20 ist in der Spec als **nicht bindender Design-Input** markiert (`:1005-1008`) — Verbindlichkeit entsteht erst hier und in der Spec zu #958.
> Abgrenzung: Familien-/Kanon-Rollen sind **nicht** Gegenstand (`docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md:125`, `:162`, `:203`/O4). Ein neuer Top-Level-Layer ist ausgeschlossen (ADR 0009 D12, `docs/adr/0009-domain-subfolders.md:127-133`).
> Vorgänger-Spec: `docs/specs/2026-10-11-context-profiles-spec.md` — IC-20 (Quellpfad, Metadaten, ERROR-Verhalten) und F-25 `:274` (Ist-Defekt, gemessen).
> Trace: `concept-specifier` übernimmt bei Freigabe den Anker unverändert als `spec-id: SPEC-project-roles-958`.
> Artefaktname: Der Plan nennt `project-roles-958.md` (`:87`); dieser Text liegt konventionsgemäß als `docs/concepts/2026-12-14-project-roles-958-concept.md` (Format-Vorbild #877). Die Plan-Zeile nachzuziehen ist O7.

## 1. Problem / Motivation

**Symptom.** Eine Rolle, die **genau ein** Konsumentenprojekt braucht (Beispiel: ein Auditor für einen projektspezifischen Vertrag, der in anderen Repos kein Gegenstück hat), kann heute nicht existieren. Der Träger dafür ist ein leerer Platzhalter: `variables["PROJECT_SPECIFIC_AGENTS"] = ""` (`scripts/lib/config.py:4068-4070`, Kommentar „placeholder for future project-specific agent table injection — Currently empty"). In den Templates steht nur der Platzhalter (`agents/1-generic/orchestrator.md:417`), im Standalone-Export sogar als sichtbarer Fehlsatz `[PROJECT_SPECIFIC_AGENTS — not available outside a full agent-meta install]` (`standalone/agents/orchestrator.md:238`).

Daraus folgt eine Kette von Folge-Defekten, die alle denselben Ursprung haben — die Rolle ist der Kette unbekannt:

- **Nicht im Rollen-Enum.** Das `roles:`-Enum im Schema wird bei jedem Sync aus `config/role-defaults.yaml` regeneriert (`scripts/lib/schema.py:1-12,33-52`; Aufruf `scripts/lib/cli_commands.py:692-699`) — Projektrollen fehlen dort zwangsläufig und werden bei installiertem `jsonschema` als ungültig gemeldet (Warn-Pfad, F-33).
- **Nicht im Routing.** `routing.rules`/`name_index` entstehen aus der Metadaten-Derivation (`scripts/lib/delegation_table.py:393-433`), die nur Rollen mit `role-defaults`-Eintrag kennt.
- **Nicht in der Agent-Tabelle.** `AGENT_TABLE` überspringt Rollen ohne `ROLE_MAP`-Eintrag mit Warnung („not in ROLE_MAP — skipped in AGENT_TABLE", `scripts/lib/agents.py:254-274`).
- **Nicht im ActiveSet.** `resolve_active_roles` baut Layer 1 ausschließlich aus den `role-defaults`-Keys (`scripts/lib/roles.py:240-252`); eine Rolle mit Template, aber ohne Metadaten, wird als „template without role-defaults entry" verwarnt (`:268-270`) und fällt aus der Aktivmenge.
- **`--audit-config` meldet ERROR statt zu kennen.** `roles_without_template` wird als `severity="error"` gemeldet, weil die Template-Auflösung nur `agents/1-generic` kennt (`scripts/lib/config_audit.py:345-361`, `:81-100`).

**Warum das teuer ist.** Der Nutzer hat heute drei Auswege, alle schlecht: (i) die Rolle bleibt framework-fremd und wird nie adressiert — der Orchestrator dispatcht nicht dorthin; (ii) der Nutzer legt sie als **Extension** an — das ist per Konstruktion additiv zu einer *bestehenden* Framework-Rolle (`scripts/lib/extensions.py:157-196`, Owner-Auflösung `:167-175`), also keine neue Rolle; (iii) die Rolle wandert in `agents/1-generic/` des Frameworks — sie erscheint dann bei **allen** Konsumenten als Tabellenzeile, Routing-Ziel und ActiveSet-Mitglied. Ein lokaler Bedarf wird damit zu einem globalen Vertrag.

**Zusätzlich: die Doku verspricht bereits heute das Falsche.** `commands/1-generic/add-project-role.md:13` sagt, `.claude/3-project/<role>.md` werde „manually" angelegt und „Sync will never overwrite it" — der Sync liest diesen Pfad nie (`F-25`, `docs/specs/2026-10-11-context-profiles-spec.md:274`). Ein Nutzer, der der Anleitung folgt, erhält eine Datei ohne Wirkung.

## 2. Ist-Zustand (verifiziert gegen den Arbeitsstand 2026-12-14, `main` @ `1998619e`)

| Prüfung | Befund | Beleg (gelesen) |
|---|---|---|
| Platzhalter | hart `""`, kein Consumer außer den zwei Orchestrator-Templates | `config.py:4068-4070`; `agents/1-generic/orchestrator.md:417`; `standalone/agents/orchestrator.md:238` |
| `agents/3-project/` (Meta-Repo) | **existiert nicht**; der Slot wird als `agent_meta_root/"agents"/"3-project"` gelesen, Guard `if project_dir.exists()` ⇒ No-op | `frontmatter.py:35,694-702` |
| Prioritäts-Aussage | „1-generic < 2-platform < 3-project/<role>.md (full override)"; das Zitat „currently unused … by design" (`:638-640`) betrifft `known_ext_roles`, **nicht** Rollen | `frontmatter.py:636,638-640` |
| Rollen-Discovery | strikt `agent_meta_root`-basiert: `project_root` kommt in `frontmatter.py` **0×** vor (Grep); einziger Sync-Aufruf `collect_sources(agent_meta_root, platforms, log=log)` | `frontmatter.py:627-714`; `agent_sync.py:694` |
| Discovery-Signatur | `iter_role_templates(agent_meta_root, *, max_depth, include_reserved, log)` — **kein** Zweit-Root-Parameter; Vertrag „genau eine Domänenebene" (`MAX_DEPTH = 1`) | `discovery.py:38-42,91-98` |
| Projekt-Ebene heute | Extensions `*-ext.md` unter `.claude/3-project` für **bestehende** Framework-Rollen | `extensions.py:12,157-196` |
| Einziger Präzedenzfall für Projekt-Inhalt | `projectRule.source` — projekt-relativer `.md`-Pfad, Pattern verbietet absolute Pfade/Traversal, `additionalProperties: false`; Auflösung `project_root / rel_path`, Layer `3-project`, append last | `config/project-config.schema.json:4397-4416`; `rules.py:370-375,378-390` |
| `project-roles:`-Key | **existiert nicht** im Schema; Root hat `additionalProperties: true` ⇒ ein Key würde stillschweigend akzeptiert, aber unvalidiert | `config/project-config.schema.json:3857`; Grep über `config/` |
| ActiveSet-Quellen | Kommentar reserviert `"project"` bereits: „‚project' is reserved for deferred project-specific roles (Q16)" | `active_set.py:146-153` |
| `--audit-config` | `_template_path_for_role` löst nur über `agents/1-generic` (via `discovery.role_path`), sonst ERROR | `config_audit.py:81-100,345-361`; `discovery.py:168-204` |
| Doctor-Seed | `project-role-not-generated` (WARNING) existiert, `fix-hint` nennt #958 | `config/known-issues.yaml:345-363` |
| Composition-Basis | `extends:` wird ausschließlich **unter `agent_meta_root/agents/`** aufgelöst; absolute Pfade/`..` sind verboten | `discovery.py:336-363` |
| Doku-Defekt | `add-project-role.md:13` (Override-Versprechen) | `commands/1-generic/add-project-role.md:13`; F-25 `:274` |
| Provider-Ausgabe | 10 `agents_dir`-Definitionen (`.claude/agents`, `.gemini/agents`, `.agents/agents`, `.opencode/agents`, `.continue/agents`, `.github/agents`, `.mammouth/agents`, `.codex/agents`, `.zcode/agents`, `.kimi-code/agents`) | `config/ai-providers.yaml:3,194,212,494,737,824,899,1024,1121,1192` |
| Stale-Cleanup | existiert bereits: `plan_agent_cleanup` (pure) + `_cleanup_stale_agents`, Grund `"role removed from config"`, Backup-first, index-first | `agent_sync.py:1965-2100` |
| Standalone-Export | Rollen ausschließlich aus `iter_role_templates(agent_meta_root)` | `standalone.py:40-56` |

## 3. Ziel / Nicht-Ziele

**Ziel.**

1. Eine projektlokale Rolle wird im Konsumentenprojekt deklariert: Template als `.meta-config/agents/<role>.md` (provider-neutral, Rollen-ID-Grammatik wie Framework-Rollen, `discovery.py:54-55`), Metadaten im Key `project-roles:` (`role-defaults`-Struktur).
2. Sie tritt in **dieselbe** Kette ein wie eine Framework-Rolle: Discovery → Overrides → Rendering → Provider-Ausgabe. Kein Sonderpfad, kein zweites Rendering.
3. Sie erscheint für **jeden aktiven Provider** in dessen `agents_dir` (aktive Teilmenge der 10 gemessenen Definitionen), nicht nur für den Default-Provider.
4. Sie erscheint in Rollen-Validierung, `routing.rules`/`name_index`, `AGENT_TABLE`/`AGENT_HINTS`, `PROJECT_SPECIFIC_AGENTS` und `ActiveSet` (`sources[role] = "project"`).
5. Entfernen der Deklaration entfernt die generierten Dateien beim nächsten Sync (Stale-Cleanup, Backup-first).
6. Idempotenz und Byte-Invarianz: ohne `project-roles:`-Key und ohne Projekt-Rollen-Verzeichnis ist die Ausgabe **byte-identisch** zu heute (Golden-Korpus bleibt unverändert).
7. `--audit-config` kennt Projektrollen (kein `roles_without_template`-ERROR); der Doctor-Seed `project-role-not-generated` wird `fixed-in`.

**Nicht-Ziele.**

- **Familien-/Kanon-Rollen** — eigener Schnitt, in v1 dort ausdrücklich ausgeschlossen (#877 F2 `:125-127`, Andockpunkt `:162`, O4 `:203`).
- **Neuer Top-Level-Layer** (`3.5-family`, `2.5-subplatform`, `4-…`) — durch ADR 0009 D12 ausgeschlossen; Projektrollen sind eine **Quelle**, keine Prioritätsstufe.
- **Änderung der Prioritäts-Tabelle** vor dem Vorfeld-Fix (Abschnitt 9, Blocker b-a).
- **Projektlokale Basis-Templates für Composition** (`extends:` auf eine projekt-eigene Datei): `resolve_extends_path` ist bewusst auf `agents/` beschränkt; eine Erweiterung dieses Vertrags ist ein eigener Schnitt.
- **Projektrollen im Standalone-Export** und in der Admin-UI als *editierbare* Entität (Anzeige ist eine eigene Entscheidung, O6).
- **`based-on`-Pins** der Framework-Overrides anzufassen (18 gemessen).

## 4. Optionen

| # | Option | Pro | Contra | Bewertung |
|---|---|---|---|---|
| **a** | **Projektbaum als zweiter Rollen-Root**: `collect_sources` liest zusätzlich ein projekt-relatives Rollen-Verzeichnis (Default `.meta-config/agents/`, Alias `agents/3-project/` per O1) | Nutzt die dokumentierte `3-project`-Semantik („`<role>.md` full override"), denselben Renderer, denselben Stale-Cleanup und dieselbe Provider-Schleife; keine neue Artefaktklasse; project-relative Pfade wie beim Präzedenzfall `projectRule.source` | Signatur von `collect_sources` muss erweitert werden (12 Aufrufstellen gemessen); ein zweiter **Lese**-Root berührt das Containment; Kollisionsregel gegen Framework-Rollen nötig | **empfohlen** (mit d) |
| **b** | Rollen als **Extensions** festschreiben (`*-ext.md`) | null Discovery-Änderung; Pipeline existiert und ist getestet | Extension ist per Konstruktion **additiv zu einer bestehenden Rolle** (Owner-Auflösung gegen `build_role_map`; sonst „orphan"): eine neue Rolle ist so nicht darstellbar; kein Routing, keine Tabellenzeile, kein Enum | **verworfen** — löst das Problem nicht, sondern benennt es um |
| **c** | Rolle nur als **external skill**-Wrapper | Verteilung + Pinning existiert (`skills.py`), Wrapper-Template vorhanden (`frontmatter.py:39`) | Erzwingt ein fremdes Repo für lokalen Inhalt; Wrapper-Contract ist fix; Rolle bleibt framework-/registry-fremd im Routing; Netz-/Pin-Abhängigkeit für etwas per Definition Lokales | **verworfen** — falscher Träger, zu viel Betrieb |
| **d** | `project-roles:`-Key mit **Pfaden/Metadaten** statt Verzeichnis-Konvention | Schema-validierbar (`additionalProperties: false` im Block, Pattern wie `projectRule.source`); Config ist die einzige Wahrheit; Containment trivial (projekt-relativ); kein Discovery-Glob | Pfad-Buchhaltung pro Rolle; Dateien dürfen überall im Projekt liegen (Review-Last); Verzeichnis-Konvention fehlt als Default | **starke Zweitwahl** — als **Metadaten**-Träger zwingend, als alleiniger Quellträger zu laut |
| **e** | **Status quo + Doctor-Warnung** (Doku korrigieren, Seed behalten) | Null Risiko; ehrlich | Defekt bleibt; Nutzer baut Handarbeit; `PROJECT_SPECIFIC_AGENTS` bleibt toter Platzhalter | **Fallback**, falls der Umfang schrumpfen muss (Plan-Klasse wäre dann S–M statt L) |
| **f** | Rolle im **Projekt-`role-defaults`-Overlay** (#832) | Löst das Metadaten-Problem an der Wurzel (ActiveSet, Routing, Enum-Generierung lesen alle `role-defaults`); keine Discovery-Änderung für Metadaten | `role-defaults.yaml` ist Framework-Daten mit Version; ein Overlay macht Projekt-Config zur Rollen-Registry; **löst das Template-Problem nicht** (Metadaten ohne Template fallen aus der Aktivmenge, `roles.py:266-267`); hängt an #832 | **notwendige Ergänzung**, kein Ersatz |

**Empfehlung.** (a) + (d) + (f als Transport, falls #832 vorher landet): das **Template** kommt aus dem Projektbaum (a), die **Metadaten** aus `project-roles:` (d), und die Metadaten werden über eine gemeinsame Merge-Funktion in die Rollen-Definitionen eingespeist — die #832-Overlay-Mechanik ist dafür der natürliche Träger (f), darf aber nicht Voraussetzung sein.

### Entscheidungen

```
DECISION D1
context: Projektrollen brauchen einen Träger; ein vierter Framework-Layer ist verboten (ADR 0009 D12), Extensions können keine neue Rolle darstellen.
choice: Projektrollen sind eine zweite ROLLEN-QUELLE im Projektbaum (Option a), keine Prioritätsstufe und kein Layer.
alternatives: 4-project-Layer (kollidiert mit D12, ändert die Prioritätstabelle, trifft 12 Consumer); Extension-only (b, löst das Problem nicht); Skill-Wrapper (c, falscher Träger).
consequences: Die Prioritätstabelle bleibt wörtlich gültig; die Kollisionsfrage wird explizit entschieden (D3) statt implizit geerbt; Projektrollen erscheinen nur im Konsumentenrepo, nie im Framework.
```

```
DECISION D2
context: Eine Rolle ohne Metadaten ist im Routing/ActiveSet unsichtbar (roles.py:268-270) — ein Template allein genügt nicht.
choice: Zweiteilige Deklaration, fail-closed: Template-Datei + `project-roles:`-Eintrag. Template ohne Metadaten = ERROR (deckt sich mit IC-20 :1019), Metadaten ohne Template = ERROR.
alternatives: Nur Datei (Rolle wäre stumm — genau der heutige Defekt); nur Key mit Inline-Inhalt (verliert Frontmatter/Skills/Golden-Prüfbarkeit); Metadaten aus dem Rollen-Frontmatter ableiten (Frontmatter ist Rollen-Identität, nicht Dispatch-Metadaten — würde das Framework-Frontmatter-Schema duplizieren).
consequences: Zwei Orte pro Rolle, dafür prüfbar und erklärbar; der Fehlerpfad ist laut, nicht still (Doktrin aus #820).
```

```
DECISION D3
context: Was passiert, wenn eine Projektrolle denselben Stem trägt wie eine Framework-Rolle (z. B. `developer`, `orchestrator`)?
choice: Kollision = ERROR, kein Override. Projektrollen sind Ergänzung, nicht Ersetzung.
alternatives: Projekt gewinnt (folgt der dokumentierten 3-project-Override-Semantik, erlaubt aber das Überschreiben von `orchestrator`/`git` und unterläuft Auto-Commit-Allowlist und Goldens); stiller Last-Writer (macht den Fehler unsichtbar — das Muster, das #820 beseitigt hat).
consequences: Die Regel ist ohne neue Prioritätsstufe formulierbar und in `--validate` prüfbar; der Override-Bedarf bleibt bei Extensions (heutiger, funktionierender Weg); ein späterer Projekt-Override ist eine eigene Entscheidung.
```

```
DECISION D4
context: Wie verschwinden generierte Projektrollen, wenn die Deklaration entfernt wird?
choice: Bestehender Stale-Cleanup-Pfad: `plan_agent_cleanup` (pure Vorschau) + `_cleanup_stale_agents` (Ausführung, Backup-first, managed-index-first), Grund "role removed from config".
alternatives: Kein Cleanup (Waisen-Dateien, die der Orchestrator als Rollen sieht — schlimmer als der Ursprungsdefekt); Cleanup nur in `--check` (dann bleibt der Zustand nach einem normalen Sync falsch); Löschen ohne Backup (verliert Handanpassungen).
consequences: `--dry-run` zeigt Löschungen, `--check` meldet sie; keine neue Mechanik, kein neues Risiko.
```

```
DECISION D5
context: Der `roles:`-Enum ist generiert (schema.py) und kann Projektrollen strukturell nicht enthalten.
choice: Projektrollen werden NACH der Enum-Generierung sync-seitig validiert (IC-20 :1018), nicht über das Enum; der Key `project-roles` wird als explizite Schema-Property ergänzt statt sich auf `additionalProperties: true` zu verlassen.
alternatives: Enum pro Projekt mutieren (würde das getrackte Framework-Schema beschreiben — ausgeschlossen); Enum-Validierung abschalten (verliert den Tippfehler-Schutz für Framework-Rollen).
consequences: Zwei Validierungsorte (Schema für den Block, Sync für die Rollenliste) — dokumentiert und getestet; ohne `jsonschema` bleibt der Schema-Pfad Warnung (F-33), der Sync-Pfad ist hart.
```

## 5. Zielbild in einem Satz

Eine Rolle, die nur ein Projekt braucht, wird **im Projekt** deklariert (Template + `project-roles:`), erscheint im Projekt wie jede Framework-Rolle (Routing, Tabelle, ActiveSet, alle aktiven Provider) und verschwindet rückstandsfrei, wenn die Deklaration verschwindet — ohne dass ein Framework-Template oder eine Prioritätsstufe angefasst wird.

## 6. Bausteine und Schnittstellen (Skizze, unverbindlich — keine Implementierung)

| Baustein | Verantwortung | Berührungspunkt (heute) |
|---|---|---|
| **Deklarations-Key** `project-roles:` | Rollen-Metadaten je Rolle (`model`, `routing.addressability`, Keywords, `short_desc`, `handoff`), optional abweichender Dateipfad | `config/project-config.schema.json` (Root `:3857`; Muster `projectRule` `:4397-4416`) |
| **Projekt-Rollen-Quelle** | Projekt-relatives Verzeichnis lesen (Default `.meta-config/agents/*.md`), Reserved-Prefix `_` und `*-ext.md` ausschließen | `frontmatter.collect_sources` (`:627-714`); neuer keyword-only Parameter `project_root` |
| **Discovery-Zweit-Root** | `RoleTemplate`s aus dem Projekt lesen, **flach** (kein Domänen-Level: `config/domains.yaml` ist Framework-Config und gilt für Konsumenten nicht) | `discovery.py:91-98` (Signatur), `:44-55` (Reserved/Grammatik) |
| **Metadaten-Merge** | Framework-`role-defaults` + `project-roles` zu einer Rollen-Definition vereinigen; Kollision = Fehler (D3) | `roles.py:240-272`; `config/role-defaults.yaml` |
| **ActiveSet** | `sources[role] = "project"` (Kommentar reserviert das bereits), Rolle in Layer 1 aufnehmen | `active_set.py:146-153` |
| **Rendering/Provider** | Projektrolle in der normalen Overrides-Map ⇒ Agent-Datei je aktivem Provider | `agent_sync.py:692-699`, Provider-`agents_dir` (`ai-providers.yaml`, 10 Definitionen) |
| **Routing/Tabelle/Platzhalter** | `routing.rules`/`name_index`, `AGENT_TABLE`/`AGENT_HINTS`, `PROJECT_SPECIFIC_AGENTS` | `delegation_table.py:393-433`; `agents.py:254-274`; `config.py:4068-4070` |
| **Stale-Cleanup** | Löschen beim Entfernen, Backup-first, Preview in `--check`/`--dry-run` | `agent_sync.py:1965-2100` |
| **Audit/Doctor** | kein `roles_without_template`-ERROR; Seed `project-role-not-generated` auf `fixed-in` | `config_audit.py:345-361`; `config/known-issues.yaml:345-363` |
| **Validierung** | Kollision, fehlende Metadaten, Pfad außerhalb des Projekts, fehlende Datei | `sync.py --validate`, `--audit-config`, `consistency/` |

Schnittstellen-Skizze (Signaturen als Denkmodell, keine Zusage):

```python
def iter_project_role_templates(
    project_root: Path, *, log: SyncLog | None = None
) -> Iterator[RoleTemplate]:
    """Flach unter dem Projekt-Rollen-Verzeichnis; kein Domänen-Level."""

def collect_sources(
    agent_meta_root: Path,
    platforms: list[str],
    log: SyncLog | None = None,
    *,
    project_root: Path | None = None,
) -> tuple[dict[str, Path], set[str]]:
    """`project_root=None` ⇒ byte-identisch zu heute (Invariante, Abschnitt 12)."""

def merge_project_role_defaults(
    framework: Mapping[str, dict], project: Mapping[str, dict]
) -> dict[str, dict]:
    """Reine Funktion; Kollision wirft, statt zu überschreiben (D3)."""
```

## 7. Datenfluss

1. **Deklaration.** Konsument legt `.meta-config/agents/<role>.md` (Frontmatter wie Framework-Templates: `name`, `version`, `description`, `tools`) und einen `project-roles:`-Eintrag in `.meta-config/project.yaml` an.
2. **Discovery.** `collect_sources` liest — sobald `project_root` gesetzt ist — Framework-Quellen unverändert und ergänzt Projekt-Rollen; Gleiche-Stem-Kollision bricht ab (D3).
3. **Metadaten.** `merge_project_role_defaults` vereinigt Framework-`role-defaults` mit `project-roles`; ActiveSet-Klassifikation `sources[role] = "project"`.
4. **Render.** Die Rolle läuft durch denselben Pfad wie jede Override-Rolle: Template-Substitution, Frontmatter-Provenance, Provider-Suffixe. Die Aktivmenge filtert unverändert (Gate-Drops gelten auch für Projektrollen).
5. **Provider-Ausgabe.** Für jeden **aktiven** Provider eine Datei in `pc["agents_dir"]`; Panel-/Platzhalter-Ausgabe (`PROJECT_SPECIFIC_AGENTS`, Agent-Tabelle) wird für dieses Projekt gefüllt.
6. **Cleanup.** Fehlt die Deklaration im nächsten Lauf, plant `plan_agent_cleanup` die Datei zum Löschen, `_cleanup_stale_agents` führt aus (Backup, managed index), Grund `"role removed from config"`.
7. **Fehlerpfade.** Ohne `project-roles:` und ohne Verzeichnis: Kanal aus, Ausgabe byte-identisch (Invariante). Template ohne Metadaten oder umgekehrt: ERROR mit beiden Pfaden. Pfad außerhalb des Projekt-Roots/absolut/Traversal: ERROR (Muster `projectRule.source`-Pattern). Kollision: ERROR, kein Rendern der Projektrolle.

## 8. Offene Entscheidungen für den User

| ID | Frage | Vorschlag |
|---|---|---|
| **O1** | Deklarationsform: `project-roles:`-**Key mit Verzeichnis-Default** vs. freies Verzeichnis ohne Key vs. Key mit Inline-Pfaden je Rolle | **Key + Verzeichnis-Default** (`.meta-config/agents/`, IC-20 `:1011`). Der Key ist Pflicht (D2), das Verzeichnis liefert den Default-Pfad; Inline-Pfade bleiben als Ausnahme erlaubt. `agents/3-project/` nur als **Legacy-Pfad** lesen, mit WARN (Muster IC-20 `:1014`). |
| **O2** | Stem-Kollision: ERROR vs. Projekt gewinnt (Override) | **ERROR** (D3). Override bleibt bei Extensions; eine Projekt-Override-Semantik wäre ein eigener Schnitt, weil sie `orchestrator`/`git`/Auto-Commit-Allowlist berührt. |
| **O3** | Dürfen Projektrollen `extends:`/`based-on:` auf **Framework**-Rollen? Auf **projektlokale** Basen? | **Framework-Basen ja** (funktioniert heute schon, `resolve_extends_path` löst unter `agents/` auf), **projektlokale Basen nein** in v1 (`discovery.py:336-363` bewusst restriktiv; Erweiterung = eigener Schnitt). |
| **O4** | Ort des Cleanups: Sync vs. `--check` | **Sync führt aus** (bestehender Pfad, Backup-first), `--check`/`--dry-run` zeigen nur. Kein zweiter Löschpfad. |
| **O5** | Verhältnis zu `commands/1-generic/add-project-role.md`: reparieren oder deprecaten? | **Reparieren**: Command legt künftig Template + `project-roles:`-Eintrag an (statt der falschen Override-Zusage `:13`); die Extension-Mode bleibt der empfohlene Weg für *bestehende* Rollen. Deprecate nur, wenn O1 ohne Key entschieden wird. |
| **O6** | Verhalten von Standalone-Export und Admin-UI | **Standalone: ausgeschlossen** (Framework-Distribution, `standalone.py:40-56` bleibt unverändert); **Admin-UI: read-only Anzeige** der Projektrollen, kein Editor in v1. |
| **O7** | Plan-Zeile `:87` nennt `project-roles-958.md`, real liegt `2026-12-14-project-roles-958-concept.md` | Bei Freigabe die Plan-Zeile auf den tatsächlichen Pfad ziehen (Muster #877 O9), sonst referenziert der Plan ein nicht existierendes Dokument. |

## 9. Vorfeld-Blocker (vor einer Spec zu lösen)

| ID | Blocker | Warum er hier blockiert | Beleg |
|---|---|---|---|
| **B1** | **Prioritäts-Doku-Widerspruch**: `0-external` „Höchste Priorität", Kette `1 → 2 → 3 → 0` | Solange zwei Prioritätsordnungen dokumentiert sind, ist „wer gewinnt bei gleichem Stem?" nicht widerspruchsfrei beantwortbar — D3 hängt daran | `rules/2-platform/agent-meta-architecture.md:9-11,25-28` vs. `docs/architecture/01-layer-model.md:32` |
| **B2** | **Rollen-Stem-Eindeutigkeit ist global** (ERROR), nicht projekt-scoped | Eine Projektrolle mit Framework-Stem ist unter dieser Regel per Definition ein Verstoß; D3 macht daraus eine prüfbare Regel, braucht aber die bestätigte Rahmenregel | ADR 0009 D2 (`docs/adr/0009-domain-subfolders.md:52`), D7 `:92`; #877 F4 (`…877-concept.md:139-144`) |

Beide Blocker sind **Doku-/Rahmen-Fixes**, keine Implementierung; B1 ist eine Textkorrektur, B2 eine Bestätigung der bestehenden Regel für die neue Quelle.

## 10. Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **12 Aufrufstellen** von `collect_sources` (gemessen: 10 Module — `admin-server.py:2746`, `meta_optimizer.py:622`, `config.py:2086`, `context.py:3755`, `agent_sync.py:694`, `viz.py:76`, `agents.py:166,263`, `roles.py:172`, `active_set.py:146`, `subagent_permissions.py:184,197`) reagieren unterschiedlich auf eine zweite Quelle | Neuer Parameter ist **keyword-only mit Default `None`**; nur der Sync-Pfad setzt ihn; die übrigen Aufrufer bleiben beweisbar unverändert; Guard-Test „ohne `project_root` identische Map" | mittel |
| **R2** | **18 `based-on`-Pins** (gemessen in `agents/2-platform/*.md`) und globale Stem-Eindeutigkeit brechen, wenn eine Projektrolle einen Framework-Stem trifft | D3 (ERROR statt Override); Pins werden nicht angefasst; Projektrollen haben keine `based-on`-Pflicht | gering |
| **R3** | **Golden-Churn**: `tests/fixtures/topology-golden/`, `slimming-golden/`, `compact-golden/`, `standalone/agents/**`; zusätzlich ein **Korpus-Hash** (`_GOLDEN_CORPUS_SHA256`, `tests/test_project_context_injection_render.py:950-1059`) | Invariante: ohne `project-roles:`/Verzeichnis byte-identisch; Goldens werden als Regressionsnachweis genutzt, nicht neu baselined | gering, wenn die Invariante getestet ist |
| **R4** | **Containment**: das Projekt-Root wird zweite **Lese**-Quelle; Symlinks/Traversal könnten Dateien außerhalb einziehen; Schreibziele dürfen sich nicht verschieben | Projekt-relative Pfade, Pattern wie `projectRule.source` (keine absoluten Pfade, kein `..`, kein Backslash), `realpath`-Prüfung; Schreiben ausschließlich in bestehende Provider-`agents_dir` | mittel (Konvention, keine Security-Boundary — wie Repo-Containment selbst) |
| **R5** | **Prioritäts-Doku-Widerspruch** macht die Kollisionsregel unentscheidbar | B1 als zwingende Begleitkorrektur; ohne Korrektur keine Spec-Freigabe | gering, wenn gekoppelt |
| **R6** | **Enum-Regeneration**: das `roles:`-Enum kann Projektrollen nicht enthalten; Nutzer sehen bei installiertem `jsonschema` eine Validierungswarnung für eine korrekte Deklaration | D5: Sync-seitige Validierung als harte Instanz, Schema-Property für den Block; Doku nennt die Warnung als erwartet | mittel (Nutzer-Irritation, kein Datenfehler) |
| **R7** | **Zwei Wahrheiten**: Metadaten im Key vs. Rolle im Datei-Frontmatter (`name`/`description`) driften | Klare Rollenteilung: Frontmatter = Identität/Version/Tools, `project-roles` = Dispatch-Metadaten; Abweichung (`name` ≠ Key) = ERROR | gering |
| **R8** | **Selbstanwendung**: agent-meta hat eigene `.meta-config/`; ein zweiter Root würde auch das Framework-Repo betreffen (Selbst-Sync, Goldens) | Projekt-Rollen-Verzeichnis existiert dort nicht ⇒ No-op; zusätzlich explizite Invariante + Test „Framework-Repo rendert sich unverändert" | gering |
| **R9** | **Doku-/Command-Versprechen und Doctor-Seed**: `add-project-role.md:13` und `project-role-not-generated` beschreiben den Ist-Zustand; nach Umsetzung wäre beides falsch | O5 (Command reparieren) + `fixed-in` im Seed im selben Schnitt; Doku-Änderung ist Teil der DoD, nicht Nacharbeit | gering |

## 11. Betroffene Flächen (Schätzung, nicht gemessen)

Die Zahlen sind **Schätzungen** aus der Komponentenliste in Abschnitt 6; gemessene Vergleichsgrößen stehen in Klammern.

| Fläche | Geschätzte Dateien | Anmerkung |
|---|---|---|
| Schema + Config-Loader | 2–3 | `config/project-config.schema.json` (`project-roles`, Root-Property), `config.py`-Variablen, Beispiel-Config |
| Discovery-Zweit-Root | 2–3 | `discovery.py` (neue Funktion), `frontmatter.collect_sources` (Signatur + Kollision); 12 Aufrufstellen bleiben unverändert |
| Metadaten/ActiveSet/Routing | 3–4 | `roles.py` (Merge, Layer 1), `active_set.py` (`sources`), `delegation_table.py`/`agents.py` (Durchreichen) |
| Rendering/Provider/Cleanup | 2–3 | `agent_sync.py` (Projekt-Root durchreichen, erwartete Dateinamen), `config.py` (`PROJECT_SPECIFIC_AGENTS`) |
| Audit/Doctor | 2 | `config_audit.py` (kein ERROR), `config/known-issues.yaml` (`fixed-in`) |
| Command + Doku | 2–3 | `commands/1-generic/add-project-role.md`, agent-meta-manager-Abschnitt, `docs/INDEX.md` (concepts) |
| Tests | 6–9 | Discovery-Signatur/Invariante, Kollision (ERROR), Metadaten-Pflicht, Provider-Matrix (≥2 Provider), Cleanup, Audit, Framework-Selbstrendering |
| **Summe** | **19–27 Dateien** | Größenklasse **L** (Plan-Vorgabe `:171`), Schätzung ±30 % |

## 12. Invarianten (Migrations- und Abnahmeregeln)

1. **Ohne `project-roles:`-Key und ohne Projekt-Rollen-Verzeichnis** ist jede Ausgabe byte-identisch zu heute (Goldens, Standalone-Export, Orchestrator-Kontextdatei).
2. **Kein Framework-Template** wird für #958 geändert; `PROJECT_SPECIFIC_AGENTS` wird aus der Overrides-Map gespeist, nicht aus einer neuen Quelle.
3. **Projektrollen erscheinen nie im Framework-Repo** und nie im Standalone-Export.
4. **Jede Projektrolle erscheint bei jedem aktiven Provider** in dessen `agents_dir` — Teilmenge wäre ein Fehler, nicht ein Fallback.
5. **Entfernen ist symmetrisch zum Anlegen**: Datei + Key weg ⇒ generierte Dateien weg (Backup-first), ohne Handeingriff.
6. **Fehler sind laut** (ERROR bei Kollision, fehlender Metadaten, Pfad-Escape); es gibt keinen stillen Last-Writer.
7. **`--audit-config` und Doctor sind nach der Umsetzung grün** bzw. der Seed ist `fixed-in` — sonst bleibt der Defekt in der Anzeige.
