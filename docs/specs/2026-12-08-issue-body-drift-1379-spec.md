# Issue-Body-Drift: Checkbox-Sync-Konvention + mechanischer Check (#1379) — Spec

> Status: APPROVED (2026-12-08)
> Issue: [#1379](https://github.com/Popoboxxo/agent-meta/issues/1379) (offen)
> Basis: `main` `032bdf9b` (dieser Checkout: Branch `feat/orchestrator-model-routing`; vor dem ersten Commit gegen den PR-Basis-Commit neu verifizieren)
> Klassifikation: **M / Bounded** (5–6 Dateien). Kein Schema-/Datenmodell-Eingriff; das Skript ist ein Projekt-Helper wie `scripts/lifecycle_check.py`.
> Autor: Orchestrator (Phase 1) · Review: ausstehend
> Nicht in diesem Dokument: Implementierung, Testcode, Plan, Commits, Branch.

## Problem / Ziel / Nicht-Ziele

### Problem

Issue-Bodies verlieren den Anschluss an den realen Stand: Arbeiten werden per PR gemergt, die Checkboxen im Issue bleiben offen. Ein Issue mit `0/x` signalisiert „nicht begonnen", obwohl der Fix auf `main` liegt. Das verfälscht Priorisierung und kostet bei jeder Bestandsaufnahme eine manuelle Gegenprüfung. Heute gibt es weder eine Prozesspflicht noch einen mechanischen Check dafür.

### Ist-Stand (am Code/Repository verifiziert, 2026-12-08)

| Issue-Aussage | Heute | Beleg |
|---|---|---|
| „Kein Schritt in der PR-/Merge-Konvention verlangt das Nachziehen der Checkboxen" | reproduziert | `rules/1-generic/issue-lifecycle.md:3` nennt nur Referenzieren, Schließen per Keyword, Kommentieren; `commit-conventions.md` und `.github/` enthalten keine Checkbox-Regel |
| „Optional: ein Check (CI oder Pre-Merge-Skript) meldet Issues, die per Closing-Keyword referenziert werden, aber noch offene Checkboxen haben" | reproduziert: kein solcher Check | `.github/workflows/` (4 Workflows) hat keinen Issue-Hygiene-Job; Grep `Closes\|Fixes\|Resolves` in `.github/`: 0 Treffer |
| „#1199: 0/x Checkboxen, obwohl PR #1340 gemergt" | **stale:** #1199 ist seit 2026-11-29 geschlossen; der Owner-Kommentar nennt PR #1340 (`91ef72e`) | GitHub #1199 (Stand 2026-12-08) |
| „#1181: 0/x Checkboxen, obwohl PR #1336 gemergt" | **stale:** #1181 ist seit 2026-11-29 geschlossen; der Owner-Kommentar nennt PR #1336 (`8756495`) | GitHub #1181 (Stand 2026-12-08) |
| Grundproblem „Bodies driften" | reproduziert, aber nicht durch diese zwei Beispiele belegt | offene Issues mit Task-Listen im Repo; jede Bestandsaufnahme prüft manuell |

**Konsequenz:** Die zwei Belege sind erledigt; der allgemeine Befund bleibt. Der Fix soll deshalb die **wiederkehrende** Ursache adressieren, nicht die zwei Issues erneut anfassen.

### Ziel

1. Eine verbindliche Konvention: beim Merge mit Closing-Keyword werden die Checkboxen im selben Arbeitsgang synchronisiert (abhaken, Rest explizit offen markieren oder mit Begründung schließen).
2. Ein mechanischer Check, der genau das meldet: geschlossene oder per Closing-Keyword referenzierte Issues mit offenen Checkboxen.
3. Ein optionaler Citation-Modus, der `path:line`-Angaben aus Issue-Bodies gegen das Repo auflöst und veraltete Pfade/Zeilen meldet (die vom Parent genannte „issue-referenced paths exist"-Prüfung).
4. Keine Illusion von Enforcement: der Check ist offline testbar und in CI nur aktiv, wenn ein PR ein Closing-Keyword trägt.

### Nicht-Ziele

- Kein automatisches Editieren von Issue-Bodies (der Check meldet, er schreibt nicht).
- Kein Erzwingen von Checkboxen in Issues ohne Task-Liste.
- Keine Änderung an #1199/#1181 (bereits geschlossen).
- Keine semantische Prüfung, ob ein Zitat die Behauptung stützt (nur Existenz/Range, wie #1278).
- Kein GitHub-API-Zugriff in Tests (Fixtures/offline-JSON).

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

### IC-1379-1 — `rules/1-generic/issue-lifecycle.md` (Prozessvertrag)

Der Regeltext wird um drei Fälle ergänzt (Deutsch, imperative Form):

1. **Vollfix:** Wird ein Issue per Closing-Keyword geschlossen, müssen alle Checkboxen abgehakt oder das Issue mit einem Kommentar geschlossen werden, der jede nicht erledigte Checkbox begründet.
2. **Teilfix:** Erledigte Checkboxen abhaken, verbleibende Punkte als „Rest offen: …" kommentieren; Issue bleibt offen.
3. **Nach dem Merge:** Kommentar mit PR/Commit und aktuellem Stand; ein geschlossenes Issue darf keine offenen Checkboxen behalten.

Zusätzlich: `path:line`-Referenzen in Issue-Bodies sind repo-relativ (ab Projektwurzel) und vor dem Bearbeiten zu verifizieren; Shorthand ist zu vermeiden.

### IC-1379-2 — `scripts/issue_hygiene_check.py` (neues CLI, Projekt-Helper)

```text
python3 scripts/issue_hygiene_check.py --issue N [--issue N ...] [--repo OWNER/NAME]
       [--check-citations] [--offline-json FILE]
python3 scripts/issue_hygiene_check.py --pr-body FILE|-
```

- Datenquelle online: `gh issue view <N> --repo <OWNER/NAME> --json number,title,state,body,url` (bzw. `gh pr view` für den PR-Body). `gh` liegt ggf. unter `$HOME/.local/bin` → Aufrufer setzt `PATH="$HOME/.local/bin:$PATH"`; das Skript prüft `shutil.which("gh")` und meldet das sauber.
- Datenquelle offline: `--offline-json FILE` mit einer Liste von `{number,title,state,body,url}`-Objekten (Tests, reproduzierbar ohne Netz).
- Checkbox-Parsing: `^\s*[-*] \[( |x|X)\]` (markdown task list); zählt `total`, `open`, `checked`.
- Finding-Ausgabe auf stdout, eine Zeile je Issue:
  `issue #<n> [<state>]: <open>/<total> open checkbox(es) — <url>`
- Exit-Codes: `0` = kein Drift, `1` = Drift (`open-checkbox` bei geschlossenem Issue oder bei Closing-Keyword-Referenz), `2` = Nutzungs-/Netz-/Auth-Fehler (klare Meldung, kein Traceback).
- Closing-Keyword-Erkennung im PR-Body: Fenced Code Blocks und Blockquote-Zitate werden vorher entfernt; pro Keyword-Zeile werden **alle** `#N` erfasst: `(?i)^.*?\b(close[sd]?|fix(?:e[sd])?|resolve[sd]?)\b.*$` → `re.findall(r"#(\d+)", line)`. Dokumentierte Grenze: `Refs #N` schließt nichts, ein Keyword in Prosa ohne `#` zählt nicht.
- Citation-Modus (`--check-citations`, opt-in, WARN-only): Inline-Code-Token `path:line`/`path:start-end`; Datei muss relativ zur Projektwurzel existieren, Range im File liegen; Shorthand (Pfad ohne `/`) wird gemeldet. **Prüfreihenfolge je Token:** (1) Shorthand? → `shorthand`-WARN und Stop; (2) Existenz → `unresolved`-WARN; (3) Range → `range`-WARN. Exit-Code bleibt davon unberührt (0/1 unverändert).

### IC-1379-3 — CI-Verdrahtung (`.github/workflows/validate.yml`)

Neuer Job `issue-hygiene` (nur `pull_request`), exakt:

```yaml
permissions:
  contents: read
  issues: read
  pull-requests: read
env:
  GH_TOKEN: ${{ github.token }}
steps:
  - id: detect
    # schreibt has_closing=true|false nach $GITHUB_OUTPUT
  - if: steps.detect.outputs.has_closing == 'true'
    # ruft das Skript auf und mappt Exit-Codes:
    #   0 -> success
    #   1 -> exit 1 (Drift, Job rot)
    #   2 -> ::notice:: + exit 0 (API-/Auth-/Netzfehler blockieren nicht)
```

- `gh` braucht `GH_TOKEN` in der Umgebung und `pull-requests: read` für `gh pr view`; ohne beides scheitert der Job mit Auth-Fehler statt zu prüfen.
- Kein Closing-Keyword → Detect-Schritt setzt `has_closing=false`, der Prüf-Schritt wird geskippt, der Job ist grün (kein „Job-skip mit Notice", das ist von einem Schritt aus nicht erreichbar).
- Exit 2 wird bewusst auf grün gemappt, aber als `::notice::` sichtbar; Drift (Exit 1) ist rot.
- Kein neuer Trigger, keine Schreibrechte, kein Issue-Edit.

### IC-1379-4 — Tests (`tests/test_issue_hygiene_check.py`)

- Reine Parser-/Formatter-Tests gegen `--offline-json`-Fixtures; keine Netzwerkaufrufe.
- `gh`-Aufruf per `monkeypatch` auf `subprocess.run`/`shutil.which` gefaked (Fehlerfall Exit 2).

## Datenfluss

```
PR-Body ──► Closing-Keywords ──► Issue-Nummern
                                   │
gh issue view / offline-json ──► {state, body}
                                   │
                          Task-List-Parser
                                   │
                ┌──────────────────┴──────────────────┐
                │                                     │
   issue closed && open > 0            referenced && open > 0
        → Exit 1 (Drift)                     → Exit 1 (Drift)
                │
   --check-citations: Inline-Code path:line ──► existiert? Range gültig? → WARN (Exit unverändert)
```

## Acceptance Criteria (nummeriert, testbar)

- **AC-1379.1** Given `rules/1-generic/issue-lifecycle.md`, Then enthält sie die drei Fälle aus IC-1379-1 (Vollfix, Teilfix, Nach-dem-Merge) und die Pflicht zur repo-relativen Citation.
- **AC-1379.2** Given ein Issue mit 4 Checkboxen, 1 abgehakt, When der Check läuft, Then ist die Ausgabe `3/4 open checkbox(es)` mit Issue-Nummer und URL.
- **AC-1379.3** Given ein **geschlossenes** Issue mit offenen Checkboxen, Then Exit 1 und ein Drift-Finding.
- **AC-1379.4** Given ein offenes Issue mit offenen Checkboxen, das im PR-Body per `Closes #N` referenziert wird, Then Exit 1.
- **AC-1379.5** Given ein Issue mit allen Checkboxen abgehakt **oder** ohne Checkboxen, Then Exit 0 und keine Drift-Meldung.
- **AC-1379.6** Given `--offline-json`-Fixtures, Then laufen alle Checks ohne Netz und ohne `gh`-Binary deterministisch.
- **AC-1379.7** Given `gh` fehlt oder ist nicht authentifiziert, Then Exit 2 mit einer Meldung, die `PATH`/`gh auth login` nennt, und kein Traceback.
- **AC-1379.8** Given `--check-citations` und Fixture-Dateien `tests/fixtures/issue-hygiene/a.py` (10 Zeilen) und `b.md` (3 Zeilen), Then: `` `tests/fixtures/issue-hygiene/a.py:3` `` → kein Finding; `` `tests/fixtures/issue-hygiene/gibtsnicht.py:3` `` → `unresolved`; `` `tests/fixtures/issue-hygiene/a.py:999` `` → `range`; `` `a.py:3` `` → `shorthand` (und keine weitere Meldung für dieses Token). Exit bleibt 0.
- **AC-1379.9** Given ein PR ohne Closing-Keyword, Then wird der Prüf-Schritt geskippt und der Job ist grün; mit Closing-Keyword und offenen Checkboxen → Job rot; mit sauberem Issue → grün. Given `gh`-Auth-/Rate-Limit-Fehler (Exit 2), Then ist der Job grün mit sichtbarer `::notice::`.
- **AC-1379.10** Given ein Issue-Body mit `- [ ]` **innerhalb eines Fenced Code Blocks** und einer echten offenen Checkbox, Then zählt der Parser genau 1 Checkbox (Fenced Blocks werden vor dem Parsen entfernt).
- **AC-1379.11** Given der Branch, When `python3 scripts/sync.py` läuft, Then sind die regenerierten Provider-Dateien gitignored oder als gewollte Änderung committet, und `git status --porcelain` zeigt keine unerwarteten tracked Änderungen; `python3 scripts/sync.py --validate` ist grün; keine neue Python-Dependency (stdlib + vorhandene `gh`-CLI).
- **AC-1379.12** Given `python -m pytest -q tests/test_issue_hygiene_check.py`, Then grün.

## Offene Fragen + Risiken

**Berichtspflicht (kein Test-AC):** #1199 und #1181 wurden am 2026-11-29 mit Beleg-Kommentar geschlossen (PR #1340 / #1336). Die Issue-Evidenz ist damit stale; keine weitere Aktion nötig, außer einem Hinweis im PR-Body, falls die Issues wieder geöffnet werden.

**Offene Fragen (mit Default):**

- **Q1 (Enforcement-Härte):** Soll der CI-Job den PR blockieren oder nur kommentieren? **Default:** blockieren bei Drift (sonst ist es keine Konvention), `neutral` bei API-Fehlern.
- **Q2 (Citation-Modus in CI):** im selben Job oder nur lokal? **Default:** derselbe Job, WARN-only (Exit unberührt), damit es nie blockiert.
- **Q3 (Checkbox-Semantik):** Sind `- [ ]` nur in der Issue-Beschreibung oder auch in Kommentaren relevant? **Default:** nur der Body (Kommentare sind Historie).
- **Q4 (Alt-Issues):** Sollen alle offenen Issues rückwirkend geprüft werden? **Default:** nein, nur PR-referenzierte; ein separater Sweep ist eine einmalige manuelle Aktion.
- **Q5 (Schließen ohne Keyword):** Der frühere Hygiene-Plan verbot Closing-Keywords bewusst. **Default:** die Regel erlaubt sie weiter (bestehende `issue-lifecycle.md`), verlangt aber Checkbox-Sync; ein Verbot wäre eine eigene Entscheidung.

**Risiken:**

- **R1 GitHub-API-Abhängigkeit:** Rate-Limits/Token fehlen in Forks. Mitigation: nur PR-referenzierte Issues, ein Request je Issue, API-Fehler `neutral` mit Notice.
- **R2 False positives bei Issues ohne echte Task-Liste:** Checkboxen in Codeblöcken (`- [ ]` als Beispiel) würden mitgezählt. Mitigation: Fenced Code Blocks vor dem Parsen entfernen; Test-Fixture dafür.
- **R3 Konvention ohne Zähne:** wenn der Job nur auf manchen PRs läuft. Mitigation: Closing-Keyword-Erkennung im Job selbst, AC-1379.9.
- **R4 Citation-Lint-Rauschen:** viele Shorthand-Zitate in Alt-Issues. Mitigation: opt-in, WARN-only, nur Body.
- **R5 Netz in Tests:** Mitigation: `--offline-json`-Fixtures, `gh` gefaked (IC-1379-4).

## Trace-Anker: spec-id: SPEC-issue-body-drift-1379
