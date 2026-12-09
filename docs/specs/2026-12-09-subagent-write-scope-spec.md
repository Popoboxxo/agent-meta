# Subagent-Schreibbereiche (Permission-Profil) — Spec

> Status: APPROVED (2026-12-09)
> **Issue:** #1383
> **spec-id:** SPEC-subagent-write-scope-2026-12-09
> **Basis:** Soll-Basis `origin/main` @ `9e3d41b6`. Verifiziert am Arbeitsbaum 2026-12-09
> (Branch `feat/orchestrator-model-routing` @ `f124ccdd`, nicht `main`) — Zeilennummern
> können auf `origin/main` abweichen.
> **Klassifikation:** S (~2 Dateien) / **Bounded** (Doku-Slice; keine Code-Änderung).
> **Batch:** Config & Prozess 2026-12-09.

## Problem / Ziel / Nicht-Ziele

### Problem (verifiziert)

Der Issue beobachtet, dass Orchestrator-/Worker-Sessions auf Repo-Pfade
`permission.rejected` erhalten und nur `.tmp/` beschreibbar sei. Gegen den aktuellen
Code reproduziert das **nicht** als agent-meta-Verhalten:

| Behauptung | Verifizierter Stand |
|---|---|
| „Subagents dürfen nur `.tmp` schreiben" | **Nicht reproduziert.** Die einzige agent-meta-eigene Schreibgrenze ist der Repo-Containment-Hook, und der **erlaubt** Schreiben überall innerhalb der Projekt-Wurzel (plus tmp-sink und Harness-Temp-Wurzeln): `hooks/1-generic/repo-containment-impl.sh:633-730` (Write/Edit), `:745-797` (Bash), Block nur außerhalb `:789-793`. |
| Projekt-Gate in `opencode.json` | **Reproduziert (Code).** Bei effektivem Gate schreibt der Sync edit/shell-`deny`-Tripel mit `resource: "**"` ans Listenende von `permissions[]` (`scripts/lib/isolation.py:1288-1293`, `:2025-2028`, `:2105-2107`; dokumentiert `docs/providers/opencode.md:112`, `:225-226`). Das ist ein globales Gate, **kein** pfadbasiertes Worker-Deny. |
| Orchestrator-Schreibsperre | **Reproduziert, aber absichtlich.** Unter aktivem Opencode-Runtime-Gate ist `permission.edit` für die Primary-/Orchestrator-Rolle `*`-deny mit Allow nur für `opencode_primary_edit_allow` (`.meta-viz/**`, `config/provider-tools.yaml:67-74`) plus den aus dem tmp-sink abgeleiteten Glob (`scripts/lib/provider_transform.py:310-341`, Aufruf `:654-670`). Die Sperre hängt an `mode == primary or role in {'orchestrator'}` (`provider_transform.py:344-368`) — „Router, not Worker". |
| Worker-Sperre | **Nicht als agent-meta-Verhalten belegt.** Worker-Subagenten erhalten ihre Permission-Liste geschlossen aus ihren Template-Tools (`provider_transform.py:1093-1138`); z. B. `developer` bekommt `edit: {resource: "*", effect: allow}` (`docs/providers/opencode.md:203-226`). Ein pfadbasiertes Worker-Deny ist in diesem Repo **nicht** konfiguriert; das Projekt-Gate ist ein globaler `**`-Deny ohne Rollenbezug. |
| „Es gibt keinen dokumentierten Ort für das Profil" | **Reproduziert.** `grep -rn "Permission-Profil\|permission profile\|Schreibbereich\|write scope"` über `docs/` und `rules/` liefert 0 Treffer. |

**Konsequenz:** Der Orchestrator-Teil ist durch das Gate erklärt (Agent-Ebene plus
Projekt-Ebene, siehe Profil) und durch `rules/1-generic/repo-containment.md:1-10` als
äußere Grenze ergänzt. Der Worker-Teil ist Harness-Verhalten außerhalb dieses Repos und
**UNVERIFIED**; er kann hier weder reproduziert noch behoben werden.

### Ziel

Das Permission-Profil an **einer** dokumentierten Stelle beschreiben (Rollen ×
Schreibbereiche × erzwingende Stelle × Grenze), inklusive der ehrlichen Einordnung, welche
Beobachtung agent-meta-eigen und welche Harness-Ebene ist. Damit ist die zusätzliche
Delegation als erwartetes Verhalten erkennbar und wird nicht als Defekt gesucht
(Issue-Variante 1).

### Nicht-Ziele

1. Keine Erweiterung der Orchestrator-Schreibrechte (siehe Entscheidung unten).
2. Keine Änderung an `repo_containment` oder am Containment-Hook.
3. Keine Änderung an `subagent_permissions` (das ist eine Tool-/Rückgabe-Policy,
   `config/project-config.schema.json:1927-1963`, keine Pfad-Policy).
4. Keine Aussage über Claude-Code-Permissions/Classifier (anderer Mechanismus, eigenes
   Issue; `settings.json`-Permissions belegt durch
   `docs/testing/manual-test-scenarios.md:821`,
   `docs/analysis/2026-09-30-provider-audit-docs-part1.md:47`).
5. Keine Behauptung, die Worker-Restriktion sei ein agent-meta-Defekt.

### Entscheidung: Dokumentation statt Enforcement

Gewählt wird **Variante 1 (Dokumentieren)**:

- Der Orchestrator ist per Vertrag Router, nicht Worker; die Schreibsperre ist die
  Umsetzung dieses Vertrags (`provider_transform.py:344-350`).
- Eine Freigabe von `docs/specs/**`/`docs/plans/**` für den Orchestrator würde ihm erlauben,
  seine eigenen Specs auf `Status: APPROVED` zu setzen und damit das Approval-Gate aus
  #1337 auszuhöhlen.
- Die Worker-Restriktion ist extern und nicht verifizierbar; eine „Enforcement"-Änderung
  hier könnte nur die Orchestrator-Seite treffen und wäre am beobachteten Worker-Problem
  wirkungslos.

## Interface Contracts

### IC-1 Dokumentations-Vertrag `docs/providers/opencode.md`

Neue H3 am Ende der Sektion „Sub-Agenten in opencode": nach `:230` (letzter Absatz) und
vor dem Separator `---` (`:232`); `:234` beginnt bereits die nächste H2
(„Kontextdatei und Rules"). Kein Text zwischen `:231` (leer) und `:232` einfügen:

`### Schreibbereiche pro Rolle (Permission-Profil)`

Pflicht: eine Tabelle mit den Spalten
`Ebene | Rolle | Schreibbereich | erzwungen durch | Grenze` und **genau diesen Zeilen**:

| Ebene | Rolle | Schreibbereich | erzwungen durch | Grenze |
|---|---|---|---|---|
| Projekt-Ebene (`opencode.json`, Gate aktiv) | alle Agenten | `permissions[]`: edit + shell je `resource: "**"`, `effect: deny`, ans Listenende angehängt | `scripts/lib/isolation.py:1288-1293` (`_V2_GATE_ACTIONS`, `_V2_GATE_RESOURCE`, `_V2_GATE_EFFECT`), Builder `:1543-1546`, Aufruf `:2025-2028`, Writer `:2105-2107`; dokumentiert `docs/providers/opencode.md:112`, `:225-226` | Override-Kette: Agent-Level-Allows stehen am Listenende und überstimmen den globalen Deny bei last-match-wins (`provider_transform.py:610-617`); die Runtime-Merge-Reihenfolge Projekt-`permissions[]` vs. Agent-`permissions[]` ist **UNVERIFIED**. Wird nur bei effektivem Gate und gültigem `default_agent` geschrieben (D1a, `isolation.py:2030-2035`). |
| Agent-Ebene (Gate aktiv) | Primary / `orchestrator` | edit: nur `.meta-viz/**` + `<tmp-sink>/**`; alles andere deny; shell/subagent unverändert | `provider_transform.py:344-368`, `:310-341`, `:654-670`; `config/provider-tools.yaml:73-74`; `scripts/lib/isolation.py:1594` (`_sync_opencode_v2_gate_permissions`) | Agent-Permission-Liste, last-match-wins; `**`-Pfad-Semantik ist laut `docs/specs/2026-10-22-opencode-entrypoint-1006-spec.md:568-574` nicht belegt |
| Agent-Ebene (Gate inaktiv) | Primary / `orchestrator` | edit allow aus den Template-Tools | `provider_transform.py:1093-1138` | immer noch durch den Containment-Hook begrenzt |
| Agent-Ebene | Worker-Subagent (z. B. `developer`) | edit allow `*`, wenn das Template `Write`/`Edit` deklariert; sonst deny | `provider_transform.py:1093-1138` | **kein pfadbasiertes Worker-Deny** durch agent-meta; Containment-Hook bleibt äußere Grenze |
| Hook-Ebene (alle Agenten) | Container | innerhalb Projekt-Wurzel + tmp-sink + Harness-Temp-Wurzeln; außerhalb blockiert | `hooks/1-generic/repo-containment-impl.sh:633-730`, `:789-793`; `rules/1-generic/repo-containment.md:1-10` | Convention boundary, Bash-Indirektion bleibt möglich |
| Harness-Ebene (außerhalb des Repos) | Session-Permissions | beobachtetes `permission.rejected` auf Repo-Pfade, `.tmp` erlaubt | kein pfadbasiertes Worker-Deny konfiguriert (agent-meta) | **UNVERIFIED**; vom Harness/Runtime gesetzt, nicht von agent-meta |

Zusätzlich ein kurzer Absatz:

> `.tmp` ist nicht der einzige Schreibbereich von Subagenten. Innerhalb der Projekt-Wurzel
> schreiben Worker in jeden Pfad, den ihre Rolle per Tools erlaubt; der Containment-Hook
> blockiert nur außerhalb. Die einzige `.tmp`-nahe Sperre ist die Agent-Ebene des
> Orchestrators unter aktivem Gate (`.meta-viz/**` + tmp-sink); zusätzlich hängt das
> Projekt-Gate einen globalen `**`-Deny an, dessen Überlagerung durch Agent-Level-Allows
> von der unverifizierten Merge-Reihenfolge abhängt. Wird eine Session über die
> Harness-Ebene restringiert, ist das eine Runtime-Permission, keine agent-meta-Regel.

### IC-2 Cross-Reference `docs/concepts/repo-containment-prison-mode.md`

In §4.5 („Prompt-/Template-Ebene (Convention)", `:334`) oder §6 („Threat Model & bekannte
Grenzen", `:488`): ein Absatz mit dem Satz

> Repo-Containment ist eine **äußere** Grenze: es erlaubt Schreiben innerhalb der
> Projekt-Wurzel und blockiert außerhalb. Es ist **nicht** die Ursache von
> `.tmp`-only-Beschränkungen einzelner Rollen oder Subagenten-Sessions; die Rolle-×-Pfad
> Matrix steht in `../providers/opencode.md#schreibbereiche-pro-rolle-permission-profil`.

(Relativer Pfad aus `docs/concepts/` — eine Ebene tiefer als `docs/providers/opencode.md`.)

### IC-3 Keine Code- oder Config-Änderung

Der Slice ändert ausschließlich Markdown. Kein `scripts/`-, `hooks/`-, `config/` oder
`tests/`-Diff. `docs/INDEX.md` bleibt unverändert, weil keine neue Datei entsteht.

### Fehlerpfade

Keine Laufzeit-Fehlerpfade (Doku). Der Vertrag ist verletzt, wenn die Tabelle eine Zeile
ohne `file:line`-Anker oder eine Behauptung enthält, die als agent-meta-Verhalten
formuliert ist, obwohl sie Harness-Ebene ist.

## Datenfluss

Kein Datenfluss im Code. Lese-Datenfluss der Doku:

```
generierte Agent-Frontmatter (permissions[]) ─┐
globales Gate (opencode.json permissions[])  ─┼─► docs/providers/opencode.md (Profil-Tabelle)
repo-containment Hook-Verdikt                ─┤
Harness-Permission (extern, unverifiziert)   ─┘
```

## Acceptance Criteria

1. **AC-1383-1:** `docs/providers/opencode.md` enthält die H3-Sektion aus IC-1 mit der vollständigen 6-Zeilen-Tabelle und der Spaltenüberschrift `Ebene | Rolle | Schreibbereich | erzwungen durch | Grenze`.
2. **AC-1383-2:** Die Tabelle enthält für jede agent-meta-eigene Zeile mindestens einen `file:line`- bzw. Datei-Anker; die Harness-Zeile trägt explizit `UNVERIFIED`.
3. **AC-1383-3:** Die Doku sagt explizit, dass Worker-Subagenten **nicht** durch agent-meta auf `.tmp` beschränkt sind (`grep` auf den Satz aus IC-1).
4. **AC-1383-4:** `docs/concepts/repo-containment-prison-mode.md` enthält den Cross-Reference-Absatz aus IC-2; der Link zeigt auf `../providers/opencode.md#schreibbereiche-pro-rolle-permission-profil`, das Zieldokument existiert und der Anker entspricht dem Slug der H3 aus IC-1.
5. **AC-1383-5:** `git diff --name-only origin/main...HEAD` (vor dem Commit: `git diff --cached --name-only`) enthält ausschließlich `docs/providers/opencode.md` und `docs/concepts/repo-containment-prison-mode.md` (kein Code, kein Config, kein Test, kein Hook).
6. **AC-1383-6:** `docs/INDEX.md` ist in derselben Diff-Basis wie AC-1383-5 unverändert (keine neue Datei); falls im Review doch eine neue Datei beschlossen wird, enthält derselbe PR die Index-Zeile.
7. **AC-1383-7:** Die Doku enthält die ehrliche Einordnung, dass die Orchestrator-Sperre dem „Router, not Worker"-Vertrag folgt und eine Freigabe von `docs/specs/**`/`docs/plans/**` bewusst **abgelehnt** wird, weil sie Self-Approval gegen #1337 ermöglichen würde.
8. **AC-1383-8:** Keine Formulierung behauptet, `repo_containment` oder `subagent_permissions` seien die Ursache der `.tmp`-Beobachtung; `subagent_permissions` wird als Tool-/Rückgabe-Policy (nicht Pfad-Policy) eingeordnet.
9. **AC-1383-9:** Die Profil-Tabelle enthält die Projekt-Ebene-Zeile mit den Ankern `isolation.py:1288-1293`, `:2025-2028`, `:2105`, erklärt die Override-Kette aus `provider_transform.py:610-617` und markiert die Runtime-Merge-Reihenfolge als `UNVERIFIED`; die Formulierung „nicht in diesem Repo konfiguriert" kommt für das Worker-Deny nicht mehr vor (`grep`), stattdessen „kein pfadbasiertes Worker-Deny konfiguriert".

## Offene Fragen + Risiken

| # | Frage | Default bis zur Entscheidung |
|---|---|---|
| OQ-1 | Dokumentieren oder erzwingen? | **Dokumentieren** (Entscheidung oben); Enforcement ist verworfen, nicht nur verschoben. |
| OQ-2 | Soll der Orchestrator seine Artefakt-Pfade direkt schreiben dürfen? | **Nein.** Der einzige denkbare Seam wäre ein Geschwister von `_tmp_sink_edit_allow_paths` (`provider_transform.py:310-341`). Failure Mode: ein aufgelöster Artefakt-Pfad `""`, `"."`, `"/"` oder gleich der Projekt-Wurzel erzeugt `/**`-Allow-Einträge **nach** dem `*`-Deny → last-match-wins öffnet das Gate vollständig; zusätzlich Self-Approval. Beides müsste hart abgelehnt werden. |
| OQ-3 | Gilt das Profil auch für Claude Code? | **Nein, out of scope**; dort gelten `settings.json`-Permissions (`docs/testing/manual-test-scenarios.md:821`, `docs/analysis/2026-09-30-provider-audit-docs-part1.md:47`) und der Harness-Classifier (hier nicht untersucht), ein eigenes Issue. |
| OQ-4 | Woher kommt das beobachtete Worker-`permission.rejected`? | **UNVERIFIED, Harness-Ebene.** Ohne reproduzierbare Umgebung wird keine Ursache behauptet. Gleiches gilt für die Merge-Reihenfolge Projekt-`permissions[]` vs. Agent-`permissions[]`. |
| OQ-5 | Soll ein Doku-Drift-Test die Anker prüfen? | Optional als Folge-Slice (M statt S); dieser Slice bleibt bei grep-fähigen ACs. |

| # | Risiko | Gegenmaßnahme |
|---|---|---|
| R-1 | Doku driftet, wenn sich Permissions ändern. | Symbolische Anker (`provider_transform.py:344-368`) statt einer Zustandsbeschreibung; optionaler Folge-Test (OQ-5). |
| R-2 | Die Doku wird als Rechtfertigung für eine echte `.tmp`-Restriktion gelesen. | AC-1383-3/8 verlangen die explizite Richtigstellung. |
| R-3 | Jemand „fixt" die Orchestrator-Sperre später doch per Allowlist. | AC-1383-7 dokumentiert die Ablehnung samt Self-Approval-Risiko; #1337 bleibt die Autorität für Approval. |
| R-4 | Harness-Verhalten ändert sich, die Doku nicht. | Harness-Zeile ist als extern/UNVERIFIED markiert und darf nicht als Repo-Vertrag gelesen werden. |
| R-5 | Die Doku behauptet eine Merge-Reihenfolge, die nicht belegt ist. | Projekt-Ebene-Zeile und OQ-4 markieren die Runtime-Merge-Reihenfolge explizit als `UNVERIFIED`; die Override-Kette ist nur als Code-Kommentar (`provider_transform.py:610-617`) belegt. |

## Revisionen

| Rev | Datum | Änderung | Review-Befunde |
|---|---|---|---|
| 1 | 2026-12-09 | Erstfassung | 1 major / 5 minor |
| 2 | 2026-12-09 | Gruppe A (B-1): Projekt-Ebene des Gates als eigene Profilzeile samt Ankern, Override-Kette `provider_transform.py:610-617`, Merge-Reihenfolge `UNVERIFIED`, „nicht in diesem Repo konfiguriert" → „kein pfadbasiertes Worker-Deny konfiguriert". Gruppe B (B-2..B-6): relativer Link `../providers/...`, Einfügestelle nach `:230`, Diff-Basis in AC-5/6, Claude-Code-Belege, grep-Klammer entfernt. | 6/6 geschlossen (0 major / 0 minor offen) |

## Trace-Anker

spec-id: SPEC-subagent-write-scope-2026-12-09
