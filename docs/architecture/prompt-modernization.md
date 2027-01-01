# Architektur: Prompt-Modernisierung (XML-Struktur)

> Status: **Aktiv** (Konsolidiert in v0.70.0)

---

## Übersicht

agent-meta verwendet für reguläre Rollen-Templates eine 6-Block-XML-Architektur als Default. Die Struktur ist klassenabhängig (D1/D2, siehe Spec #1859):

| Klasse | Gilt für | Form | Status |
|---|---|---|---|
| `xml-6block` | reguläre Rollen-Templates (`prompt_mode: modern`) | `<persona> → <workflow> → <context> → <tools> → <output_contract> → <constraints>` | Default |
| `markdown-se` | `se-*.md` SE-Kaskade | Markdown/Prosa; kann einzelne XML-Blöcke tragen | bewusste Ausnahme, keine Migrationslücke |
| `markdown-legacy` | non-SE ohne xml-6block-Signal | Markdown-Legacy | transitional, bei Touch opportunistisch konvertieren |

**SE-Kaskade (bewusste Ausnahme):** Die ~14 `se-*.md`-Templates in `agents/1-generic/`
folgen nicht dem xml-6block-Default. Sie sind ein eigenständiges Sub-Framework mit eigenen,
INCOSE-orientierten Konventionen (Details: `docs/architecture/07-se-cascade.md`). Diese
Trennung ist beabsichtigt; eine Migration ist nicht ausgeschlossen, aber kein aktuelles
Pflichtpaket. Die Cascade ist zusätzlich per `quality-pipelines.overrides.se-cascade.enabled: false`
deaktiviert (unabhängig vom Schema-Status).

**Semantische Slots (D2):** Die 9 kanonischen Namen sind semantische Slots, keine
zweite widersprüchliche Schema-Definition: `Purpose`, `Boundaries`, `Parse input`,
`Workflow`, `Output contract`, `Don'ts`, `Escalation`, `Project context`, `Language`.
Bei `xml-6block` werden sie als XML-Container/definierte Positionen ausgedrückt (kein
Pflicht-`##`-Heading pro Slot); bei `markdown-*` als Markdown-Headings. Normatives
Slot-Mapping: `docs/guides/features/agent-composition.md`. Class-aware Lint: `scripts/lib/consistency/template_rubric.py`.

---

## 6-Block XML-Format

Alle Agenten-Templates (`agents/1-generic/*.md`) verwenden exakt 6 XML-Blöcke in fester Reihenfolge:

```xml
<persona>       Rolle, Verhalten, Singleton-Regeln
<workflow>      Schritt-für-Schritt-Prozess (nummeriert)
<context>       Projektkontext, DoD-Flags, Agenten-Tabelle, Env-Vars
<tools>         Erlaubte Tools mit Kurzbeschreibung
<output_contract> Rückgabe-Format, Tracker, Eskalation
<constraints>   Harte Regeln — zuletzt (Recency Bias)
```

**Recency Bias:** `<constraints>` steht absichtlich am Ende — modernste LLMs (Claude 3.5, Gemini 1.5, GPT-4o) befolgen letzte Instruktionen in langen Prompts am zuverlässigsten.

---

## Pre-resolved Block-Variablen

Um die Template-Größe zu minimieren und unnötige Tokens zu sparen, werden dynamische Blöcke im Backend (`scripts/lib/config.py`) "pre-resolved":

| Variable | Inhalt wenn aktiv | Leer wenn |
|----------|-------------------|-----------|
| `{{DOD_REQ_BLOCK}}` | REQ-ID-Pflicht-Hinweis | req-traceability: false |
| `{{DOD_TESTS_BLOCK}}` | Test-Pflicht-Hinweis | tests-required: false |
| `{{A2A_HANDOFF_BLOCK}}` | A2A-Contract-Kurzreferenz | A2A deaktiviert |
| `{{ANTI_RECURSION_BLOCK}}` | Anti-Recursion-Regel | nie leer |

---

## TypeScript Interfaces (A2A Handoff Contracts)

Das A2A-Protokoll basiert auf strikten JSON-Typ-Definitionen:

```typescript
interface IPayload { t, ctx?, con?, refs?, pri?, dep? }
interface IEnvelope { protocol_version, handoff_id, source_agent, target_agent, schema_ref, payload }
interface IResult { status, result, artifacts?, errors? }
interface IEscalation extends IResult { escalate_reason, recommended_tier, partial_work, next_steps }
interface IBatchPayload { batch: true, payload: IPayload[] }
```

---

## Validierung

Die XML-Struktur der Agenten wird automatisch bei jedem Run von `sync.py --validate` durch den Consistency-Check (`scripts/consistency-check.py`) sichergestellt.
