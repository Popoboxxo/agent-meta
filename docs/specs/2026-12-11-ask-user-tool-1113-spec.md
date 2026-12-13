# Provider-portables Ask-User-Tool (#1113) — Spec

> Status: APPROVED (2026-12-11)
> Rev.: 2 (2026-12-11) · Freigabe durch User (main_chat), 2026-12-11
> Issue: #1113
> spec-id: SPEC-ask-user-tool-2026-12-11
> Basis: Arbeits-Checkout 2026-12-11 (Zeilenangaben in diesem Checkout verifiziert)
> Review: `.tmp/reviews/1113-spec-review.md` (2 BLOCKER, 7 MAJOR, 4 MINOR, 3 NIT) → Auflösung in §14
> Klassifikation: **L / Bounded mit Review-Loop** (F7-Abwägung in §4)
> Verwandt: #1176 (Handback), #681 (Liveness), #1349 (projekt-eigene Rules), #264 (`route_intent`-Präzedenz)
> Ablage: `docs/specs/2026-12-11-ask-user-tool-1113-spec.md` (matcht `_SPEC_RE`, `scripts/lib/consistency/spec_plan.py:75`)

## Problem

Der Orchestrator darf den Nutzer heute nur über Prosa oder über `main_chat` fragen. Es gibt
keinen provider-agnostischen Vertrag dafür, ob und wie ein Agent eine strukturierte Frage
stellen darf:

- Es existiert kein Capability-Flag `ask_user_tool` und kein Resolver dafür. `git grep`
  findet den Namen nur in Plan-/Roadmap-Notizen (`docs/superpowers/plans/2026-11-10-backlog-roadmap.md:81`,
  `docs/superpowers/plans/2026-11-11-plan-review.md:838`,
  `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:213,286`) — keinen Code.
- §11 des Orchestrators hat zwei Fallback-Branches (`agents/1-generic/orchestrator.md:335-342`),
  aber keine Aussage darüber, ob ein natives Frage-Tool vorhanden ist oder was bei
  Nicht-Verfügbarkeit passiert.
- Die Provider unterscheiden sich real: Claude Code hat `AskUserQuestion`, Opencode hat
  `question`, Gemini CLI hat `ask_user`; in nicht-interaktiven Läufen werden diese Tools
  jeweils anders verweigert oder entfernt (§3).
- Ohne Vertrag kann ein Modell ein nicht existierendes Tool aufrufen, auf eine nie
  kommende Antwort warten oder eine Antwort erfinden. `**Erfinde keinen Tool-Aufruf.**`
  steht bereits als Invariante im Template (`orchestrator.md:108`) und bleibt unverändert.

## Ziel

Ein provider-neutraler Ask-User-Vertrag mit genau einer geordneten Kanal-Kette:

1. **Natives Frage-Tool**, wenn der Provider es deklariert und die Session es anbietet.
2. **`main_chat`-Relay** als strukturierter Textblock, wenn kein natives Tool verfügbar ist.
3. **Prosa-Rückfrage** als klar gelabelter letzter Ausweg.

Die Kette ist eine Verhaltenskonvention im Template plus Capability-Daten; sie ist kein
neues Tool, kein Hook und keine Provider-Implementierung. Der Relay-Kanal existiert
unabhängig von einem nativen Tool (§6.3, §6.5).

## Nicht-Ziele

- Keine Implementierung der nativen Tools und keine Änderung an deren Schemas.
- Keine UI, kein Dialog-Design, keine Multi-Question-Batches.
- Keine Änderung an der Struktur von §11 (bleibt bei zwei Branches, §6.3).
- Kein neuer Policy-Wert unter `orchestrator.unknown-fallback` (§6.5).
- Keine Änderung an `**Erfinde keinen Tool-Aufruf.**` (Problem, oben).
- Keine Shell-/Hook-/Permission-Änderung; `AskUserQuestion` bleibt im Hook-Kernel ein
  bekanntes Tool (`hooks/1-generic/lib/hook_common.sh:271`).

## 2. Bestandsaufnahme (verifiziert)

| # | Fakt | Beleg |
|---|---|---|
| E1 | `ask_user_tool` existiert nicht als Capability/Config-Key; alle Treffer sind Plan-/Roadmap-Notizen | `git grep`: `docs/superpowers/plans/2026-11-10-backlog-roadmap.md:81`, `docs/superpowers/plans/2026-11-11-plan-review.md:838`, `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:213,286` |
| E2 | §11 hat genau zwei Fallback-Branches | `agents/1-generic/orchestrator.md:335-342` |
| E3 | Die Mode-Zeile zeigt `ask-user={{UNKNOWN_FALLBACK_ASK_USER}}` | `orchestrator.md:22` |
| E4 | Das Orchestrator-Frontmatter deklariert nur `TodoWrite`, `Agent`, `Read`, `Write` | `orchestrator.md:7-12` |
| E5 | Die Tool-Whitelist kennt kein `AskUserQuestion` | `config/provider-tools.yaml:7-51` |
| E6 | Der Gemini-Hook-Adapter mappt `ask_user` auf `AskUserQuestion` | `hooks/1-generic/gemini-cli-json-adapter.sh:102` |
| E7 | Die Gemini-Tool-Allowlist enthält `ask_user` | `config/ai-providers.yaml:296` |
| E8 | `route_intent_tool` ist das Muster für eine „Harness registriert Tool X"-Capability | `config/provider-capabilities.yaml:77-87`, `:181` |
| E9 | Resolver-Muster `has_route_intent_tool` | `scripts/lib/delegation_syntax.py:1221-1230` |
| E10 | Template-Flag-Muster `ROUTE_INTENT_CALLABLE` | `scripts/lib/agent_sync.py:834-838` |
| E11 | Bedingte Variablen werden in `variables.py` registriert | `scripts/lib/variables.py:912` |
| E12 | Platzhalter werden in einer Allowlist geführt | `scripts/lib/consistency/placeholders.py:110` |
| E13 | `unknown-fallback.ask-user` ist ein Policy-Boolean, kein Tool-Flag | `config/project-config.schema.json:3078-3105`; `.meta-config/project.yaml:304-307` |
| E14 | `AskUserQuestion` ist im Hook-Kernel ein bekanntes, erlaubtes Tool | `hooks/1-generic/lib/hook_common.sh:271` |
| E15 | `tools: keep` erhält die Original-Tool-Liste; nur `filter`/`map` ersetzen sie durch die Whitelist | `scripts/lib/provider_transform.py:873-897` |
| E16 | Gemini-CLI rendert Tools über `tool-name-map` + `tool-allowlist`; `AskUserQuestion` fehlt in der Map | `config/ai-providers.yaml:274-283`, `:284-297` |
| E17 | Opencode-Permissions kommen aus einem hartkodierten Dict ohne `AskUserQuestion` | `scripts/lib/provider_transform.py:1087-1098` (Aufruf `:1283-1308`) |
| E18 | `_FALSE_DEFAULT_CONDITIONALS` registriert bedingte Flags mit False-Default | `scripts/lib/variables.py:104-136` |
| E19 | Standalone setzt Provider-Flags explizit | `scripts/lib/standalone.py:207-211` |

## 3. Best-Practice-Analyse der Provider (User-Entscheidung 7)

Recherche am 2026-12-11. Die Analyse belegt Toolnamen und das Verhalten in
nicht-interaktiven Kontexten, bevor ein Capability-Wert auf `true` gesetzt wird.
Grundsatz: **Capability heißt „das Tool kann existieren", nicht „es ist immer aufrufbar".**

| Provider | Nativer Toolname | Interaktiv | Nicht-interaktiv (belegt) | Capability |
|---|---|---|---|---|
| **Claude Code** | `AskUserQuestion` | Verfügbar; die Frage wird als strukturiertes Multiple-Choice-Event an den Client gegeben (`canUseTool`-Callback). | Unter `claude -p` ist das Tool **versteckt, wenn nichts die Frage beantworten kann**; `--permission-prompts none` entfernt es ganz. Ohne Antwortkanal wird der Aufruf auto-dismissed; er blockiert nicht. Mit Permission-Host/`canUseTool` ist es aufrufbar. | `true` (mit Degradation) |
| **Opencode** | `question` | Permission-Action `question`; `build`/`plan` erlauben Fragen, `general`/`explore` verweigern sie. | `opencode run` hat keinen Antwortenden: Requests, die auf `ask` fallen, werden automatisch abgelehnt; das Modell bekommt „continue without this action". Kein Hängen. | `true` (mit Degradation) |
| **Gemini CLI** | `ask_user` | Frage-Dialog mit choice/text/yesno, optional Multi-Select; 1–4 Fragen, 2–4 Optionen je Choice. | Headless (`-p`) verweigert die Policy-Engine `ask_user` per Default (`non-interactive.toml`, Priorität 1.999). Kein Hängen. | `true` (mit Degradation) |
| **KimiCode** | `AskUserQuestion` ist im Built-in-Katalog gelistet | Katalog-Eintrag, Verhalten nicht belegt. | Nicht belegt. | `false` bis Verhaltens-Evidenz existiert |
| **Continue / Copilot / Mammouth / Codex / ZCode** | kein verifiziertes Frage-Tool | — | — | `false` |

Zusatzbefunde:

- **Native Header-Limits:** Claude verlangt `header` (max. 12 Zeichen), Gemini verlangt
  `header` (max. 16). Der kanonische Vertrag ist deshalb konservativ auf **12** begrenzt
  (M3, §6.4).
- **Zwei Gemini-Surfaces:** `gemini-cli` (`ai-providers.yaml:272-297`, mit Allowlist) und
  `antigravity` (`:298+`, ohne Allowlist). `ask_user` ist nur für `gemini-cli` belegt;
  die Antigravity-Surface ist `[LIVE-OFFEN]`, Default ist dort der Relay (B2, OQ-4).
- **Rollen-Dimension:** In via Agent-Tool gespawnten Subagenten (Claude Agent SDK) ist
  `AskUserQuestion` nicht verfügbar. `ask_user_tool` beschreibt die Provider-Surface,
  nicht die Rolle; in Subagent-Position wird das native Tool nie versucht → sofortiger
  Relay (M2, OQ-3).

Quellen:

- Claude Code: `code.claude.com/docs/en/headless`, `code.claude.com/docs/en/agent-sdk/user-input`;
  GitHub `anthropics/claude-code` #77994, #64265, #50728, #112385.
- Opencode: `opencode.ai/docs/permissions`; GitHub `anomalyco/opencode` #10411 (geschlossen durch
  PR #11814), #11899, PR #14607.
- Gemini CLI: `geminicli.com/docs/tools/ask-user`, `geminicli.com/docs/reference/policy-engine`;
  GitHub `google-gemini/gemini-cli` PR #18154, PR #23668.

**Konsequenz:** Die drei Erstwerte `true` sind belegt, aber alle drei degradieren in
nicht-interaktiven Läufen. Das Template muss deshalb nach einem fehlgeschlagenen,
verweigerten oder leeren nativen Aufruf **einmal** degradieren und darf nie warten
(§6.4). KimiCode bleibt `false`, obwohl der Katalog das Tool nennt: ein Katalog-Eintrag
ist keine Verhaltens-Evidenz.

## 4. Klassifikation (F7)

| Kriterium | Befund |
|---|---|
| Dateizahl | ~15–17: `provider-capabilities.yaml`, `provider-tools.yaml`, `ai-providers.yaml`, `delegation_syntax.py`, `agent_sync.py`, `variables.py`, `standalone.py`, `placeholders.py`, `provider_transform.py`, `hook_known_tool_names.py`, `ask_user.py`, `orchestrator.md`, Tests, Doku, CHANGELOG |
| Contract | ja: neuer Capability-Key, neues Template-Flag, neuer Relay-Textvertrag; additiv und fail-safe |
| Subsysteme | zwei: Provider-Capability/Registry und Orchestrator-Template |

**Entscheidung: L / Bounded mit Review-Loop.** Die Änderung bricht kein öffentliches
Interface, ändert kein Datenmodell und bleibt auf zwei Subsysteme begrenzt; die
Dateizahl kommt aus Test- und Doku-Rebaselines. `concept-driven-dev` mit
`specify → review → approve → plan` ist angemessen.

## 5. Entscheidungen (User, verbindlich)

Alle Entscheidungen sind vom User getroffen und in dieser Spec bindend:

| # | Entscheidung |
|---|---|
| D1 | **Reihenfolge:** native Tool → `main_chat`-Relay → Prosa. Prosa ist klar als letzter Ausweg gelabelt. |
| D2 | **MVP-Contract voll:** `question`, 2–5 Optionen (`label` + `description`), `recommended`, `abort`. `multi_select` und `allow_free_text` sind opt-in, Default `false`. |
| D3 | **Capability separat:** `ask_user_tool: <bool>` je Provider (Default `false`), via `has_ask_user_tool()` → `agent_sync.py` → Template-Conditional. |
| D4 | **Template-Toolname** `AskUserQuestion` + Provider-Mapping in `config/provider-tools.yaml`. |
| D5 | **Relay-Format:** fenced Block, Frage, nummerierte Optionen, `recommended:`-Marker. |
| D6 | **Policy-Wert** `ask-user` unter `orchestrator.unknown-fallback` bleibt; nur die Doku wird geschärft (Policy ≠ Capability). |
| D7 | **Initial `ask_user_tool: true`** für Claude Code, Opencode und Gemini — nach der Best-Practice-Analyse (§3). |
| D8 | **§11 bekommt KEINEN dritten Branch** (bleibt bei zwei Branches). Die Ask-User-Guidance ist ein separater, gegateter Absatz nach der Liste; die Fallback-Policy-Branches bleiben unverändert. |

## Interface Contracts

### 6.1 IC-1 — Capability-Daten und Tool-Übersetzung

**Capability** (`config/provider-capabilities.yaml`, alle neun Provider explizit):

```yaml
ask_user_tool: false      # Default; true nur für Claude, Opencode, Gemini (D7)
```

Kommentarblock (Muster `route_intent_tool`, `:77-87`): Capability = die Harness bietet
ein natives Frage-Tool an; `true` nur nach dokumentierter Best-Practice-Analyse und
Toolnamen-Mapping; fehlender Key = `false`; **nicht** identisch mit der Policy
`orchestrator.unknown-fallback.ask-user`. Die Capability beschreibt die
**Provider-Surface, nicht die Rolle** (M2): in Subagent-Position wird das native Tool
nie versucht (sofortiger Relay); eine unverifizierte Surface degradiert zum Relay.

**Mapping** (`config/provider-tools.yaml`, Muster `terminal_tool`, `:148`):

```yaml
ask_user_tool:
  Claude:   {name: AskUserQuestion, max_options: 4, multi_select: null, free_text: null}
  Opencode: {name: question,        max_options: 4, multi_select: null, free_text: null}
  Gemini:   {name: ask_user,        max_options: 4, multi_select: true, free_text: true}
```

Regeln:

- `name` ist der native Toolname; `max_options` das Provider-Limit; `multi_select`/
  `free_text` sind `true` | `false` | `null` (m2):
  - `true` = unterstützt; `false` = nicht unterstützt → auf `false` degradieren und die
    Einschränkung im Fragetext nennen;
  - `null` = unbekannt → Feld versuchen, bei Tool-Fehler **einmal** degradieren (gleiche
    Einmal-Regel wie beim nativen Aufruf).
  - `free_text` entspricht dem kanonischen Feld `allow_free_text`.
- Kanonisch erlaubt sind 2–5 Optionen; effektiv gilt
  `ASK_USER_MAX_OPTIONS = min(5, max_options)`. Fehlt `max_options`, gilt **4** (m1).
  Alle drei Startwerte sind 4; Opencode bleibt bei 4, bis OQ-1/OQ-2 aufgelöst sind.
- **Whitelist (B1):** `AskUserQuestion` wird nur in die Whitelists von Claude, Opencode
  und Gemini aufgenommen (`provider-tools.yaml:7-51`). Kein anderer Provider erhält den
  Token. Kein Provider-Literal im generischen Template.
- **Gemini-CLI (B2):** `AskUserQuestion: ask_user` wird in die `tool-name-map` von
  `gemini-cli` aufgenommen (`ai-providers.yaml:274-283`); die `tool-allowlist` enthält
  `ask_user` bereits (`:296`). Antigravity (`:298+`) hat keine Allowlist und `ask_user`
  ist dort unverifiziert → `[LIVE-OFFEN]`, Default Relay (OQ-4).
- **Opencode-Permission (M7):** `"AskUserQuestion": "question"` wird in das Dict in
  `provider_transform.py:1087-1098` aufgenommen (Aufruf `:1283-1308`). Die heutige
  Funktion beruht auf der Basis-Policy `*: allow` der Harness; das ist **kein Contract**
  und wird durch den Mapping-Eintrag ersetzt.
- **Capability-Strip (B1):** In `provider_transform.py` wird `AskUserQuestion` nach dem
  tools-Mode-Block (`:850-899`) und vor dem strip-fields-Block (`:901-904`) aus der
  finalen Frontmatter-Tool-Liste entfernt, wenn `ask_user_tool` false ist. Der Strip ist
  **modus-unabhängig** (keep/skip/filter/map/remove) und **stumm** (kein WARNING):
  bei false-Capability wird der Token schon vor der Whitelist-Validierung (`:870`) aus
  der Validierungs-Eingabe herausgehalten (er ist capability-gated, nicht unbekannt);
  true-Provider führen ihn in der Whitelist, daher warnt dort ebenfalls nichts. Für
  `keep`-Provider ohne Capability (z. B. KimiCode, `ai-providers.yaml:1220-1221`) ist
  der Strip der einzige Grund, warum der Token nicht im Output landet.

### 6.2 IC-2 — Resolver und Template-Flags

```python
# scripts/lib/delegation_syntax.py
def has_ask_user_tool(self, provider: str) -> bool:
    """Fail-safe False: missing capability entry/key means no verified native ask tool."""
```

```python
# scripts/lib/agent_sync.py -> provider_vars
ASK_USER_TOOL_ENABLED  = 'true' if has_ask_user_tool(provider) else 'false'
ASK_USER_TOOL_NAME     = mapping.get(provider, {}).get('name') or ''
ASK_USER_MAX_OPTIONS   = str(min(5, mapping.get(provider, {}).get('max_options', 4)))
ASK_USER_RELAY_ENABLED = 'true'   # Textkanal zum Nutzer existiert in jedem Provider-Render
```

- `ASK_USER_TOOL_ENABLED` **und** `ASK_USER_RELAY_ENABLED` werden in
  `_FALSE_DEFAULT_CONDITIONALS` registriert (`variables.py:104-136`), damit ein fehlender
  Wert fail-closed als inaktiv gilt (M1).
- `standalone.py` setzt **alle vier** Werte explizit (Muster `ROUTE_INTENT_CALLABLE`,
  `:207-211`): `ASK_USER_TOOL_ENABLED: "false"`, `ASK_USER_TOOL_NAME: ""`,
  `ASK_USER_MAX_OPTIONS: "4"`, `ASK_USER_RELAY_ENABLED: "false"` (M1).
- Alle vier Platzhalter werden in `consistency/placeholders.py` allowlisted.
- `ASK_USER_RELAY_ENABLED` heißt: ein Textkanal zum Nutzer existiert (`main_chat`-Relay
  oder direkte Prosa-Rückfrage, `orchestrator.md:20`). In jedem Provider-Render ist er
  `true`; standalone gibt es keinen Kanal → `false`. Er ist unabhängig von
  `ASK_USER_TOOL_ENABLED` (M4).
- `true` ohne nicht-leeren `name` oder ohne Whitelist-Eintrag ist ein Invarianten-Fehler
  (Test, AC-2) — kein stiller Default.

### 6.3 IC-3 — Template-Vertrag (`agents/1-generic/orchestrator.md`)

1. Frontmatter-`tools` erhält den kanonischen Token `AskUserQuestion` (IC-1 entfernt ihn
   für Provider ohne Capability).
2. §11 (`:335-342`) bleibt strukturell unverändert: derselbe `{{#if ROLE_META_FEEDBACK_ACTIVE}}`
   mit genau zwei Branches. **D8:** Kein dritter Branch.
3. Nach der nummerierten Liste folgen **zwei getrennt gegatete Absätze** (M4):

```markdown
{{#if ASK_USER_TOOL_ENABLED}}
**Frage-Tool:** Bietet die Session das native Tool `{{ASK_USER_TOOL_NAME}}`, nutze es zuerst
(max. {{ASK_USER_MAX_OPTIONS}} Optionen, genau eine Frage pro Aufruf). Wird es nicht angeboten
(z. B. in Subagent-Position), versuche es nicht, sondern nutze sofort den Relay-Block.
Antwortet es `denied`, `auto-dismissed` oder leer: genau einmal degradieren, kein Retry, kein
Warten, keine Antwort erfinden.
{{/if}}
{{#if ASK_USER_RELAY_ENABLED}}
**Frage-Guide (Relay/Prosa), wenn du den Nutzer etwas fragen musst:**
Kanonisches Frage-Objekt und Formate: siehe unten (vollständiger MVP-Contract, D2).
Genau eine Frage pro Gate. Der Relay-Block beendet den Turn mit `HANDOFF_STATE: waiting`;
die Antwort kommt als neue Nutzer-Nachricht. Nie im selben Turn auf eine Antwort warten.
Ohne Relay-Kanal: Prosa-Rückfrage, klar als LAST RESORT gelabelt.
{{/if}}
```

4. Der Relay/Prosa-Absatz enthält das Relay- und Prosa-Format aus IC-4 **wörtlich**
   (REQ-10); der Native-Absatz nennt nur Toolname, Optionslimit und Degradationsregel.
5. Der Relay-Pfad existiert ausdrücklich **auch ohne** natives Tool: die beiden Gates
   sind unabhängig (M4). Bei `ASK_USER_TOOL_ENABLED=false` enthält der Guide keinen
   Native-Schritt, aber weiterhin Relay/Prosa.
6. Die Guide-Absätze ersetzen keine Fallback-Policy und ändern die beiden Branches nicht.

**Begründung D8 (vom User entschieden):** §11 modelliert die *Policy* für unbekannte
Intents; `ask_user_tool` ist eine *Capability* der Frage-Ausführung. Beides in einem
`if/else` zu vermischen würde einen Provider ohne Tool als „kein Ask-User-Fallback"
darstellen, obwohl der Relay-Pfad weiterhin existiert. Der Guide steht deshalb als
eigene, gegatete Erläuterung hinter der Policy-Kette.

### 6.4 IC-4 — Kanonischer MVP-Contract und Formate

Kanonisches Frage-Objekt (provider-neutral, unabhängig vom nativen Schema):

```json
{
  "header": "<Kurzthema, max. 12 Zeichen>",
  "question": "<eine Frage, max. 500 Zeichen>",
  "options": [{"label": "<max. 80>", "description": "<max. 200>"}],
  "recommended": 2,
  "abort": true,
  "multi_select": false,
  "allow_free_text": false
}
```

Regeln:

- `header` ist **Pflicht** (M3): 1–12 Zeichen. 12 ist konservativ; Gemini erlaubt 16,
  Claude 12. Leerer oder fehlender Header ist ungültig.
- `question`: 1–500 Zeichen.
- `options`: 2–5; `label` 1–80, `description` 0–200. `recommended` ist ein 1-basierter
  Index in `options` oder `null`.
- `abort`: **eine** Repräsentation (m3) — Boolean `true` = der Nutzer darf abbrechen; im
  kanonischen Objekt und im Relay steht `abort: true`. Die Prosa sagt
  `Antworte mit der Nummer oder "abbrechen".` Es gibt keine zweite Schreibweise
  (`allowed` o. ä.).
- `multi_select`/`allow_free_text`: Default `false`; nur auf explizite Anforderung.
  Kann der Provider das Feld nicht (`false` im Mapping), degradiert es auf `false` und
  die Frage nennt die Einschränkung im Text; ist es `null`, wird es versucht und bei
  Tool-Fehler einmal degradiert (§6.1).
- Die Zeichenlimits 500/80/200 sind **Design-Entscheidungen** (Kontext-Budget), keine
  nativen Limits (m4). Native Grenzen (Header 12/16, 2–4 Optionen) werden getrennt über
  `ASK_USER_MAX_OPTIONS` und `header ≤ 12` berücksichtigt.
- Eine Frage pro Gate: nie ein `questions`-Array mit mehr als einem Eintrag.

Relay-Format (D5, fenced, wird in den Report an `main_chat` geschrieben):

````markdown
```ask-user
header: <max. 12>
question: <eine Zeile>
option 1: <label> :: <description>
option 2: <label> :: <description>
recommended: 2
multi_select: false
allow_free_text: false
abort: true
```
````

- Genau ein Block pro Gate; `recommended:` fehlt, wenn kein Vorschlag existiert.
- Zeilenumbrüche in Frage/Optionen werden zu Leerzeichen; Backticks im Inhalt werden
  maskiert, damit der Block nicht vorzeitig endet; keine Secrets/PII.
- Der Block ist Text; er wird nicht persistiert und nicht als Tool-Aufruf interpretiert.
- **Handoff (M6):** Der Block beendet den Turn. Der Report trägt als erste Zeile
  `HANDOFF_STATE: waiting` (#1176-Vertrag, `orchestrator.md:401-405`); die Antwort kommt
  als neue Nutzer-Nachricht. Kein Warten, Polling oder Blockieren im selben Turn.

Prosa-Format (letzter Ausweg):

```text
[ASK-USER — LAST RESORT: kein Antwortkanal verfügbar]
Kurzthema: <header>
Frage: <...>
1. <label> — <description>
2. <label> — <description>
Empfohlen: 2
Antworte mit der Nummer oder "abbrechen".
```

### 6.5 IC-5 — Policy ≠ Capability

- `orchestrator.unknown-fallback.ask-user` bleibt unverändert (Schema
  `config/project-config.schema.json:3078-3105`; Defaults `.meta-config/project.yaml:304-307`).
- Dokumentation schärfen: die Policy entscheidet, *ob* bei unbekanntem Intent an den
  Nutzer zurückgegeben wird; `ask_user_tool` entscheidet, *ob* ein natives Tool da ist;
  `ASK_USER_RELAY_ENABLED` entscheidet, *ob* ein Textkanal da ist.
- Korrigierte Kombinationen (M4) — der Guide hängt **nicht** an der Policy:

| Policy `ask-user` | Capability `ask_user_tool` | §11 Unknown-Intent | Guide-Absätze |
|---|---|---|---|
| an | an | native → Relay → Prosa | Native + Relay/Prosa |
| an | aus | Relay → Prosa | nur Relay/Prosa |
| aus | an | keine Rückfrage (Policy) | Native + Relay/Prosa (andere Gates) |
| aus | aus | keine Rückfrage (Policy) | nur Relay/Prosa (andere Gates) |

- Keine Schema-Änderung am `unknown-fallback`-Block.

### 6.6 IC-6 — Frage-Modul `scripts/lib/ask_user.py` (M5)

PR-2-Deliverable. Reine Funktionen, nur Stdlib, keine I/O, keine Provider-Namen:

```python
# scripts/lib/ask_user.py
HEADER_MAX = 12
QUESTION_MAX = 500
LABEL_MAX = 80
DESCRIPTION_MAX = 200
MIN_OPTIONS = 2
MAX_OPTIONS = 5

def normalize(question: dict) -> dict: ...
    # fuellt Defaults (abort=True, multi_select=False, allow_free_text=False,
    # recommended=None), trimmt Strings; wirft ValueError bei ungueltigem Kern.

def validate(question: dict) -> list[str]: ...
    # leere Liste == gueltig; sonst Fehlertexte fuer header/question/options/
    # recommended/abort/multi_select/allow_free_text (Limits aus IC-4).

def render_relay_block(question: dict) -> str: ...
    # exakt das fenced Format aus IC-4, ohne HANDOFF_STATE-Zeile.

def render_prose(question: dict) -> str: ...
    # exakt das Prosa-Format aus IC-4.

def parse_relay_block(text: str) -> dict | None: ...
    # None bei ungueltig/mehrdeutig; sonst normalisiertes Objekt.

def classify_native_result(result: dict | None) -> str: ...
    # "ok" | "denied" | "auto-dismissed" | "empty":
    #   ok            = mindestens eine nicht-leere Antwort
    #   denied        = Permission/Refusal
    #   auto-dismissed= kein Antwortender (Tool kehrt ohne Antwort zurueck)
    #   empty         = geantwortet, aber ohne Inhalt
```

Nur `ok` zählt als Antwort; jeder andere Wert führt zu genau einer Degradation. AC-6,
AC-7 und AC-9 testen dieses Modul, nicht einen Test-Helper.

## 7. Anforderungen (nummeriert)

- **REQ-1113-01 (Capability-Vollständigkeit):** Jeder registrierte Provider deklariert
  `ask_user_tool` explizit; fehlt der Key, gilt `false`. Invarianten-Test über alle
  Provider.
- **REQ-1113-02 (Initialmatrix):** `true` initial nur für Claude, Opencode, Gemini; alle
  anderen `false`. Jede `true`-Zeile hat einen belegten Toolnamen in §3 und einen
  nicht-leeren Mapping-Eintrag in `provider-tools.yaml`.
- **REQ-1113-03 (Resolver):** `has_ask_user_tool(provider)` liest nur die Capability und
  ist fail-safe `False`; kein Provider-Name-Branch.
- **REQ-1113-04 (Template-Flags):** `ASK_USER_TOOL_ENABLED`, `ASK_USER_TOOL_NAME`,
  `ASK_USER_MAX_OPTIONS`, `ASK_USER_RELAY_ENABLED` werden in `agent_sync.py` gesetzt, in
  `_FALSE_DEFAULT_CONDITIONALS` registriert, in `standalone.py` explizit belegt und in
  der Platzhalter-Allowlist geführt.
- **REQ-1113-05 (Template-Token):** Das Orchestrator-Frontmatter deklariert
  `AskUserQuestion`; Provider ohne Capability erhalten es in **keinem** tools-Modus im
  generierten Output, ohne WARNING (capability-abhängiger Strip, IC-1).
- **REQ-1113-06 (Kanal-Kette):** Der Guide schreibt genau die Reihenfolge D1 vor und
  nennt Prosa ausdrücklich als letzten Ausweg.
- **REQ-1113-07 (Nicht blockieren):** Ein fehlgeschlagener, verweigerter, auto-dismissed
  oder leerer nativer Aufruf führt zu genau einer Degradation, nie zu Retry, Warten,
  Polling oder einer erfundenen Antwort.
- **REQ-1113-08 (Eine Frage):** Der Guide verbietet mehr als eine Frage pro Gate.
- **REQ-1113-09 (MVP-Contract):** `header`, Frage, 2–5 Optionen mit Label+Description,
  `recommended`, `abort` sind Pflicht im Guide; `multi_select`/`allow_free_text` sind
  opt-in mit Default `false`.
- **REQ-1113-10 (Relay-Format):** Das Format aus §6.4 (fenced `ask-user`, Header, Frage,
  nummerierte Optionen, `recommended:`, `abort: true`) ist wörtlich im Guide und durch
  einen Format-Test gepinnt.
- **REQ-1113-11 (§11-Struktur):** §11 behält zwei Branches. Der Native-Guide ist an
  `ASK_USER_TOOL_ENABLED` gegatet, der Relay/Prosa-Guide unabhängig davon an
  `ASK_USER_RELAY_ENABLED`; der §11-Policy-Block selbst bleibt byte-identisch.
- **REQ-1113-12 (Invariante):** `**Erfinde keinen Tool-Aufruf.**` bleibt wörtlich im
  Template (§3, `orchestrator.md:108`).
- **REQ-1113-13 (Kein Provider-Literal):** Das generische Template nennt keinen
  Provider-Namen; die Namen kommen nur aus `provider-tools.yaml` über
  `ASK_USER_TOOL_NAME`.
- **REQ-1113-14 (Policy unverändert):** Der `unknown-fallback`-Block und seine Defaults
  bleiben unverändert; nur die Doku wird präzisiert.
- **REQ-1113-15 (Docs):** `docs/guides/project.yaml.example` (Policy-Kommentar) und die
  Provider-Capability-Doku erklären Policy vs. Capability und die Matrix aus §3.
- **REQ-1113-16 (Standalone):** Der provider-neutrale Standalone-Render hat alle vier
  Flags explizit inaktiv (Tool `false`, Relay `false`, Name leer, Max 4) und bleibt
  byte-identisch; Standalone-Golden-Test.
- **REQ-1113-17 (Header):** `header` ist Pflicht, max. 12 Zeichen, in kanonischem
  Objekt, Relay- und Prosa-Format.
- **REQ-1113-18 (Relay-Handoff):** Der Relay-Block beendet den Turn mit
  `HANDOFF_STATE: waiting`; die Antwort kommt als neue Nutzer-Nachricht; kein Blockieren
  im selben Turn.
- **REQ-1113-19 (Frage-Modul):** `scripts/lib/ask_user.py` stellt normalize, validate,
  render_relay_block, render_prose, parse_relay_block und classify_native_result bereit;
  AC-6/7/9 testen dieses Modul.
- **REQ-1113-20 (Native Namensauflösung):** Der final gerenderte Toolname entspricht dem
  nativen Namen der Surface (Gemini CLI: `ask_user` via tool-name-map + Allowlist);
  unverifizierte Surfaces (Antigravity) sind `[LIVE-OFFEN]` mit Relay-Default.
- **REQ-1113-21 (Opencode-Permission):** `AskUserQuestion` wird im Opencode-
  Permission-Mapping auf `question` abgebildet und getestet; Default-Allow ist kein
  Contract.

## Acceptance Criteria

Alle Kriterien sind ohne Live-LLM und ohne echte Harness-UI testbar.

- **AC-1113-1 (Capability-Matrix):** Given alle Provider-Registry-Einträge; When die
  Capability geprüft wird; Then deklariert jeder Provider `ask_user_tool`, Default
  `false`, und nur Claude/Opencode/Gemini sind initial `true`. (REQ-01/02)
- **AC-1113-2 (Kreuz-Invariante, alle neun Provider, alle Modi):** Given alle neun
  Provider; When jeder Provider in jedem konfigurierten tools-Modus
  (keep/skip/filter/map/remove) gerendert wird; Then gilt:
  (a) bei `ask_user_tool: true` ist `AskUserQuestion` in der Whitelist,
  `ASK_USER_TOOL_NAME`/`ASK_USER_MAX_OPTIONS` rendern nicht leer, und der final
  gerenderte Frontmatter-Toolname ist der native Name der Surface (Gemini CLI:
  `ask_user` via tool-name-map; Claude: `AskUserQuestion`; Opencode: Token bleibt
  `AskUserQuestion`, die Permission `question` deckt AC-16);
  (b) bei `ask_user_tool: false` erscheint `AskUserQuestion` in **keinem** Modus im
  Frontmatter (auch nicht bei keep) und es gibt kein WARNING für diesen Token im
  Sync-Log. (REQ-02/04/05/20/21)
- **AC-1113-3 (Resolver fail-safe):** Given ein unbekannter Provider oder ein fehlender
  Key; Then liefert `has_ask_user_tool` `False` ohne Exception. (REQ-03)
- **AC-1113-4 (§11 unverändert, zwei Gates):** Given `ASK_USER_TOOL_ENABLED=false`;
  Then ist der §11-Policy-Block (nummerierte Liste, zwei Branches) byte-identisch zur
  Baseline und enthält keinen Native-Schritt. Given `ASK_USER_RELAY_ENABLED=true`;
  Then ist der Relay/Prosa-Absatz vorhanden, unabhängig von
  `ASK_USER_TOOL_ENABLED`. Given `ASK_USER_RELAY_ENABLED=false` (standalone); Then
  fehlt der Relay/Prosa-Absatz. (REQ-11)
- **AC-1113-5 (Kanal-Reihenfolge):** Given der gerenderte Guide mit beiden Gates aktiv;
  Then steht „native" vor „relay" vor „Prosa", und Prosa trägt ein LAST-RESORT-Label.
  (REQ-06)
- **AC-1113-6 (kein Hängen, Klassifikation):** Given
  `ask_user.classify_native_result`; When `denied`, `auto-dismissed`, `empty` oder
  `None` übergeben wird; Then liefert es genau den jeweiligen Wert, und der
  Guide-Vertrag verlangt genau eine Degradation, keinen zweiten nativen Aufruf, kein
  Sleep/Wait und keine erfundene Antwort; der Relay-Block wird über
  `render_relay_block` erzeugt. Given `ok` mit leerer Antwortliste; Then `empty`.
  (REQ-07/19)
- **AC-1113-7 (eine Frage):** Given `ask_user.validate`; Then ist ein Objekt mit mehr
  als einer Frage oder ein zweiter Relay-Block ungültig; der Guide verbietet mehr als
  eine Frage pro Gate. (REQ-08/19)
- **AC-1113-8 (Contract-Felder inkl. Header):** Given der Guide und
  `ask_user.validate`; Then sind `header` (Pflicht, max. 12), `question`, 2–5 Optionen
  (Label+Description), `recommended`, `abort` vollständig dokumentiert und
  `multi_select`/`allow_free_text` mit Default `false` als opt-in markiert; ein Objekt
  ohne `header` oder mit `header` > 12 Zeichen ist ungültig; Relay- und Prosa-Format
  rendern den Header. (REQ-09/17)
- **AC-1113-9 (Relay-Parser):** Given `ask_user.parse_relay_block`; Then parst ein
  gültiger Block `header`, `question`, `n` Optionen, `recommended` und `abort`; Given
  fehlender Header oder fehlende Frage, 1 oder 6 Optionen, ungültiger
  `recommended`-Index oder ein zweiter Block; Then `None` (invalid). Given Inhalt mit
  Backticks/Zeilenumbrüchen; Then bleibt genau ein Block mit maskiertem Inhalt.
  (REQ-10/19)
- **AC-1113-10 (kein Provider-Literal):** Given der Template-Quelltext; Then enthält er
  keinen der neun Provider-Namen im Guide und kein `if provider ==`. (REQ-13)
- **AC-1113-11 (Policy unabhängig, geschärft):** Given Policy `ask-user: true` und
  Capability `false`; Then bleibt der §11-Fallbacktext der Policy erhalten, der
  Native-Schritt fehlt und der Relay/Prosa-Absatz ist vorhanden. Given Policy `false`
  und Capability `true`; Then ist der Guide vollständig vorhanden, aber §11 routet
  Unknown-Intent nicht an ask-user. Given beide `false`; Then fehlt nur der
  Native-Schritt, Relay/Prosa bleibt. (REQ-14)
- **AC-1113-12 (Invariante):** Given der gerenderte Orchestrator; Then enthält
  `**Erfinde keinen Tool-Aufruf.**` wörtlich. (REQ-12)
- **AC-1113-13 (Standalone):** Given der provider-neutrale Standalone-Render; Then ist
  er byte-identisch zur Baseline (Tool `false`, Relay `false`, Name leer, Max 4,
  registriert in `_FALSE_DEFAULT_CONDITIONALS`). Golden-Test. (REQ-16)
- **AC-1113-14 (Docs):** Given die Doku; Then erklären die aktualisierten Seiten die
  Trennung Policy/Capability und die Matrix aus §3. (REQ-15)
- **AC-1113-15 (Relay-Handoff):** Given ein Relay-Block; Then trägt der Report als
  erste Zeile `HANDOFF_STATE: waiting`, beendet den Turn, und es gibt keinen
  Wait/Poll im selben Turn; die Antwort wird als neue Nutzer-Nachricht verarbeitet.
  (REQ-18)
- **AC-1113-16 (Opencode-Permission):** Given das Orchestrator-Frontmatter mit
  `AskUserQuestion` und ein Opencode-Render; Then enthält die generierte Permission
  `question: allow` aus dem Mapping (`provider_transform.py:1087-1098`), nicht aus der
  Default-Allow-Policy. (REQ-21)
- **AC-1113-17 (Gemini-Surface):** Given ein Gemini-CLI-Render; Then ist der finale
  Toolname `ask_user` (tool-name-map + Allowlist). Given ein Antigravity-Render; Then
  ist die Surface als `[LIVE-OFFEN]` dokumentiert und der Default ist Relay.
  (REQ-20)

## Datenfluss

```text
config/provider-capabilities.yaml  ask_user_tool: bool
        │
        ▼
delegation_syntax.has_ask_user_tool(provider)          fail-safe false
        │
        ▼
agent_sync.provider_vars:
  ASK_USER_TOOL_ENABLED / _TOOL_NAME / _MAX_OPTIONS / _RELAY_ENABLED
        │
        ├──► orchestrator.md frontmatter tools: AskUserQuestion
        │         └─ provider_transform: Whitelist/Map (Gemini: ask_user)
        │              └─ Strip bei Capability false (alle Modi, stumm)
        │
        └──► orchestrator.md §11 (zwei getrennte Guide-Absätze, kein dritter Branch)
                  │
                  ├─(1) natives Tool (ASK_USER_TOOL_ENABLED) ──► ok: Antwort
                  │        └─ denied/auto-dismissed/empty ──► genau einmal degradieren
                  ├─(2) main_chat-Relay (ASK_USER_RELAY_ENABLED): fenced ask-user Block
                  │        └─ Turn endet: HANDOFF_STATE: waiting
                  │              └─ Antwort als neue Nutzer-Nachricht
                  └─(3) Prosa-Rückfrage (LAST RESORT)

parallel, unabhängig:
orchestrator.unknown-fallback.ask-user  (Policy)  ──►  §11-Branches (unverändert)
```

## 10. Teststrategie

| Ebene | Test | Deckt |
|---|---|---|
| Unit | `tests/test_ask_user_capability.py` — Matrix, Resolver fail-safe, Mapping-Invariante | AC-1..3 |
| Render | Golden-/Assertion-Test über **alle neun** Provider und alle tools-Modi: Strip bei false, nativer Name bei true, §11-Bytes, zwei Gates, zwei Branches, kein Provider-Literal | AC-2, 4, 5, 7, 8, 10, 12, 13, 17 |
| Modul | `tests/test_ask_user.py` gegen `scripts/lib/ask_user.py`: `normalize`/`validate` (Header, Optionen, abort), `classify_native_result` (ok/denied/auto-dismissed/empty), kein Sleep, genau eine Degradation | AC-6, 7, 8 |
| Parser | `tests/test_ask_user_relay.py` — `parse_relay_block`: gültige/ungültige Blöcke, Fence-Maskierung | AC-9 |
| Transform | `provider_transform`-Tests: keep-Provider ohne Capability (KimiCode) verliert den Token ohne WARNING; Opencode-Permission `question: allow` | AC-2, 16 |
| Standalone | Standalone-Golden (alle vier Flags inaktiv) | AC-13 |
| Config | Policy/Capability-Kreuzmatrix; Schema unverändert | AC-11 |
| Handoff | Report mit Relay-Block trägt `HANDOFF_STATE: waiting` als erste Zeile | AC-15 |
| Doku | Existenz und Kernaussagen der aktualisierten Seiten | AC-14 |

Keine Live-LLM-, Netzwerk- oder Harness-Abhängigkeit. Bestehende Tests
(`tests/test_orchestrator_*`, Golden-Suites) bleiben grün; die Provider-Renders für
Claude/Opencode/Gemini sowie die false-Provider (Relay-Absatz) werden einmal rebaselined,
der Standalone-Render nicht.

## Offene Fragen

| ID | Frage | Status / Default |
|---|---|---|
| OQ-1 | Exaktes Input-Schema des Opencode-`question`-Tools ist nicht öffentlich dokumentiert. | **Offen.** Optionen: (a) Modell ruft das Tool mit dem kanonischen Objekt auf, der Harness mappt; (b) best-effort einzelne Felder; (c) bei Aufruf-Fehler Relay. **Default:** (c) als Sicherheitsnetz, (a) wird zur Implementierungszeit geprobt; `max_options` bleibt bis dahin 4. Kein Blocker. |
| OQ-2 | Exakte native Options-Limits können sich mit Harness-Versionen ändern. | **Offen, datengetrieben.** Optionen: (a) `max_options` im Mapping pflegen; (b) je Release live proben. **Default:** (a), Fallback **4** bei unbekanntem Wert. |
| OQ-3 | Ist `ask_user_tool` provider-weit oder surface-/rollenabhängig? (Claude-Subagent ohne natives Tool; Gemini mit zwei Surfaces) | **Offen.** Optionen: (a) provider-weit + dokumentierte Degradation (Subagent → sofort Relay, unverifizierte Surface → Relay); (b) `by-surface`-Map wie `runtime-gate-by-surface` (`provider-capabilities.yaml:356-358`); (c) rollenbewusst (Capability je Rolle). **Default:** (a). |
| OQ-4 | Antigravity-Surface: existiert `ask_user`? | **Offen (`[LIVE-OFFEN]`, unverifiziert).** Optionen: (a) bis zur Live-Evidenz Relay als Default; (b) `ask_user` nach Probe freigeben; (c) Surface dauerhaft auf Relay. **Default:** (a) bis zur #860-Probe. |

## Risiken

- **R1 (Auto-Dismiss als „Antwort"):** Eine leere Tool-Antwort könnte als Nutzerentscheidung
  missverstanden werden. Mitigation: AC-6 verlangt Degradation statt Interpretation;
  eine leere Antwort zählt nie als Zustimmung.
- **R2 (Capability-Drift):** Harness-Tool entfernt/umbenannt, Flag bleibt `true`.
  Mitigation: Mapping plus AC-2; Degradation ist immer der Fallback.
- **R3 (KimiCode-Katalogtäuschung):** Ein gelistetes Tool ist keine Capability. Bleibt
  `false` (D7), bis Verhaltens-Evidenz existiert; der Strip hält den Token aus dem Output.
- **R4 (Kontext-Budget):** Der Guide ist kurz und ersetzt keinen bestehenden Text.
  false-Provider erhalten nur den Relay/Prosa-Absatz; der Standalone-Render bleibt
  byte-identisch.
- **R5 (Policy/Capability-Verwechslung):** Belegt durch die gemeinsame Mode-Zeile
  `orchestrator.md:22`. Mitigation: Doku und AC-11.

## 12. PR-Aufteilung

| PR | Inhalt | Größe |
|---|---|---|
| **PR 1** `feat: add ask_user_tool capability and provider mapping` | `provider-capabilities.yaml`, `provider-tools.yaml`, `delegation_syntax.py`, `agent_sync.py`, `variables.py` (`_FALSE_DEFAULT_CONDITIONALS`), `standalone.py`, `placeholders.py`, `hook_known_tool_names.py` (`ask_user_tool` in `_EXCLUDED_TOOLS_KEYS`, n3), Capability-Tests + Standalone-Golden | M |
| **PR 2** `feat: add ask-user question guide to orchestrator` | `scripts/lib/ask_user.py`, `orchestrator.md` Guide-Absätze, `provider_transform.py` (Capability-Strip, Opencode-Permission), `ai-providers.yaml` (Gemini tool-name-map), Relay-Parser-, Modul- und Adapter-Tests, Golden-Rebaseline | L |
| **PR 3** `docs: document ask-user policy versus capability` | `docs/guides/project.yaml.example`, Provider-Doku, CHANGELOG/VERSION | S |

PR 2 hängt sequentiell von PR 1 ab (gleiche Render-Flags). Keine Implementierung ohne
`Status: APPROVED`.

## Trace-Anker

`spec-id: SPEC-ask-user-tool-2026-12-11`

Verwandt, nicht ersetzend:
- `SPEC-orchestrator-handback-waiting-2026-12-08` (Report-Contract)
- `SPEC-worker-liveness-2026-12-08` (Stall-Erkennung)
- `docs/concepts/planned/orchestrator-first-architecture.md` (Policy-Modell)

## 14. Review-Auflösung (Rev 2)

Referenz: `.tmp/reviews/1113-spec-review.md`. Jede Zeile ist in Rev 2 adressiert.

| ID | Auflösung | Ort |
|---|---|---|
| B1 | Capability-abhängiger, modus-unabhängiger und stummer Strip in `provider_transform.py` nach dem tools-Block; Whitelist nur für die drei true-Provider; AC-2 rendert alle neun Provider in allen Modi und prüft die Abwesenheit | §6.1, AC-2, §10 |
| B2 | `AskUserQuestion: ask_user` in der Gemini-CLI `tool-name-map`; AC-2/AC-17 prüfen den final gerenderten Namen; Antigravity `[LIVE-OFFEN]` mit Relay-Default | §6.1, §3, AC-2, AC-17, OQ-4 |
| M1 | `ASK_USER_TOOL_ENABLED` und `ASK_USER_RELAY_ENABLED` in `_FALSE_DEFAULT_CONDITIONALS`; alle vier Werte explizit in `standalone.py`; Standalone-Golden | §6.2, AC-13, §10 |
| M2 | Capability beschreibt die Provider-Surface, nicht die Rolle; Subagent → sofortiger Relay; OQ-3 mit Optionen (a)/(b)/(c) und Default (a) | §3, §6.1, OQ-3 |
| M3 | `header` Pflicht, max. 12 (konservativ; Gemini 16), in kanonischem Objekt, Relay, Prosa und AC-8 | §6.4, AC-8, §3 |
| M4 | Zwei Gates: Native-Schritt an `ASK_USER_TOOL_ENABLED`, Relay/Prosa an `ASK_USER_RELAY_ENABLED`; §6.5-Kombinationen korrigiert; AC-11 geschärft | §6.3, §6.5, AC-4, AC-11 |
| M5 | `scripts/lib/ask_user.py` als PR-2-Deliverable mit sechs reinen Funktionen; AC-6/7/9 testen das Modul | §6.6, §10, AC-6, AC-7, AC-9 |
| M6 | Relay-Block beendet den Turn mit `HANDOFF_STATE: waiting`; Antwort als neue Nutzer-Nachricht; eigenes AC | §6.4, AC-15, §10 |
| M7 | `"AskUserQuestion": "question"` im Opencode-Permission-Mapping + Test; Default-Allow ist kein Contract | §6.1, AC-16, §10 |
| m1 | `max_options`-Fallback 4; Opencode bleibt 4 bis zur Probe | §6.1, OQ-1, OQ-2 |
| m2 | Mapping-Keys `multi_select`/`free_text` mit `true`/`false`/`null`; `null` = Versuch, bei Tool-Fehler einmal degradieren | §6.1, §6.4 |
| m3 | Eine Abort-Repräsentation: Boolean `abort: true` in Objekt und Relay; Prosa sagt „oder abbrechen" | §6.4 |
| m4 | 500/80/200 als Design-Entscheidung (Kontext-Budget) deklariert, getrennt von nativen Limits | §6.4 |
| n1 | R5 verweist auf `orchestrator.md:22` statt auf §11 | Risiken (R5) |
| n2 | E1 listet alle Plan-/Roadmap-Treffer; Schlussfolgerung unverändert | §2 (E1), Problem |
| n3 | `ask_user_tool` in `_EXCLUDED_TOOLS_KEYS` (`hook_known_tool_names.py:34-38`), PR-1-Scope | §12, §6.1 |
