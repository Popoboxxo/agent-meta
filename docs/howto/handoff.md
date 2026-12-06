# `/handoff` — Arbeitszustand als wiederaufnehmbarer Prompt

> **Zweck:** Diese Howto beschreibt den Slash-Command `/handoff` (Issue #1405, Spec
> `SPEC-handoff-command-2026-12-06`): was er liest, was er schreibt, welche sechs
> Sektionen der Block hat und wie man ihn an einen frischen Agenten übergibt.
> **Quelle der Wahrheit:** `commands/1-generic/handoff.md`.

## Wann

Wenn eine Session endet, bevor die Arbeit fertig ist, und die nächste Person (oder der
nächste Agent) ohne Rückfragen weiterarbeiten soll. Typische Fälle: Credit-Erschöpfung,
Kontextwechsel, Übergabe an eine andere Rolle.

## Aufruf

```
/handoff                 # vollständiger Zustand
/handoff rebalancing     # Fokus: nur Work state und Next steps werden geschärft
```

Der Command läuft prompt-only: er startet **keinen** Agenten (`allowed-tools` enthält
kein `Agent`, kein `requires_roles`).

## Was er liest

Read-only: `git status`, `git log`, `git branch --show-current`, `gh pr list`,
`gh issue list` und Datei-Lesezugriffe. Aktiver Plan und Spec kommen aus
`{{ARTIFACT_PLANS_DIR}}` und `{{ARTIFACT_SPECS_DIR}}`.

## Was er schreibt

Genau eine Datei: `{{ARTIFACT_SCRATCH_DIR}}/handoff-<YYYY-MM-DD>.md`. Denselben Block
gibt er im Chat aus, damit er kopiert werden kann. Ist `scratch` im Projekt ohne Pfad
(`docs-only`-Preset), bleibt nur die Chat-Ausgabe — der Command meldet das unter
`## Gaps` statt zu schreiben.

Verboten: `git commit`, `git push`, `git branch <name>`, `git checkout -b`,
`gh pr create` und jeder Schreibzugriff auf `.meta-viz/`.

## Die sechs Sektionen

| Sektion | Inhalt |
|---|---|
| `## Repo state` | Branch, HEAD, Abstand zum Default-Branch, geänderte/untracked Dateien, „nicht anfassen"-Bereiche |
| `## Work state` | Offene PRs (Nummer, Titel, CI), getriebene Issues, letzte Merges |
| `## Plan state` | Aktiver Plan + Revision + Status, geltende Spec, offene Tasks |
| `## Framework obligations` | Pfade statt Prosa: `AGENTS.md`, zutreffende `rules/`-Dateien, nötige Skills, `commit.trailers` verbatim im Footer |
| `## Next steps` | 3–5 Schritte mit Stop-Bedingung oder benötigter Freigabe |
| `## Gaps` | Alles, was nicht gelesen werden konnte, mit Grund — `unknown` statt Schätzung |

## Gaps-Semantik

Fehlende Daten werden benannt, nie erfunden. Kein `gh`, kein Netz, kein offener PR, kein
Plan-Ledger, `scratch` ohne Pfad: jeweils ein Satz unter `## Gaps`. Ein Handoff mit
Gaps ist brauchbar; ein Handoff mit geratenen Werten ist schädlich.

## Abgrenzung zu `/checkpoint`

| Werkzeug | Zweck | Ablage |
|---|---|---|
| `/checkpoint` | Orchestrator-Checkpoints einer **laufenden** Session verwalten (list/resume/clear) | `.meta-viz/` |
| `/handoff` | Zustand für einen **frischen** Agenten lesbar serialisieren | `{{ARTIFACT_SCRATCH_DIR}}` |
| `session-conclusion` (Rule) | **Abgeschlossene** Arbeit zusammenfassen | — |

`/handoff` ersetzt keinen der beiden und schreibt bewusst nicht nach `.meta-viz/`.

## Weitergeben

Block kopieren und als erste Nachricht an den neuen Agenten senden. Der Block verweist
auf `AGENTS.md` und `rules/` statt sie zu wiederholen — der neue Agent liest sie selbst.

## Bekannte Grenzen

Der Command ist ein Prompt, kein Skript: Er deterministisch zu testen geht nur über die
Datei-Struktur (`tests/test_handoff_command.py`), nicht über einen Laufzeit-Block — der
bräuchte `gh`, Netz und ein Repo-Layout.
