# Analyse: MCP-/Tool-Bedarf — Bedarfsentscheidung je Item (F-4)

> Status: FINAL (Datum 2026-12-13)
>
> Spec: `spec-id: SPEC-cross-cutting-778-rest` (IC-9)
> Issue: #778 — Finding F-4

## Kontext

Fundstelle D5 aus `docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md:366-375`
wörtlich:

```
### D5 — #778-F4 MCP-/Tool-Bedarf

- **Optionen:** (a) neue MCP-Server sofort einführen; (b) pro Item dokumentierten manuellen Pfad ergänzen, MCP später; → **Empfehlung (b)**.
- **Empfehlung:** In diesem Batch **keine** neuen MCP-Server. Vier Items aus F-4:
  1. Observability/Tracing (OpenTelemetry GenAI) → Doku-Hinweis, optional.
  2. RAG/Vector-Retrieval → über bestehendes Knowledge-Wiki abbilden, kein neuer MCP.
  3. Confluence/Jira/Notion (export-manager) → manueller Pfad + Idempotenz/Vaildierung (siehe #770).
  4. Provider-Gateways (OpenRouter/LiteLLM) → out of scope, späteres Design-Issue.
- **Auswirkung:** F-4 wird `modify` (Doku statt Infrastruktur); keine Änderung an `config/skills-registry.yaml`.
- **User-Entscheidung (D5, bestätigt 2026-09-13):** Ein **separates MCP-Design-Issue** wird eröffnet (Folge-Issue). Im Plan als **Deliverable/Follow-up** verankert (WP13).
```

Feststellung für diesen Batch: **kein neuer MCP-Server in diesem Batch**. F-4 wird als
Doku-Deliverable umgesetzt. `config/skills-registry.yaml` bleibt in diesem Slice unverändert —
kein neuer MCP-Eintrag, keine Tool-Domäne.

Die vier F-4-Items werden in `## Items` je einzeln mit Entscheidung, manuellem Pfad und
Folge-Issue-Aussage geführt.

## Items

| Item | Entscheidung | Manueller Pfad | Folge-Issue |
|---|---|---|---|
| OpenTelemetry GenAI (Observability) | kein neuer MCP-Server in diesem Batch | Doku-Hinweis, optional (kein Tool-Eingriff) | separates MCP-Design-Issue (WP13) |
| RAG/Embedding-Retrieval (über das Knowledge-Wiki) | kein neuer MCP-Server in diesem Batch | über bestehendes Knowledge-Wiki (`knowledge/wiki/index.md`) abbilden | separates MCP-Design-Issue (WP13) |
| Confluence/Jira/Notion (`export-manager`, manuell + Idempotenz) | kein neuer MCP-Server in diesem Batch | manueller Pfad im `export-manager` inkl. Idempotenz/Validierung (siehe #770) | #770 |
| LiteLLM/OpenRouter (out of scope, späteres Design) | kein neuer MCP-Server in diesem Batch | — (out of scope) | späteres Design-Issue (separates MCP-Design-Issue, WP13) |

## Nicht-Entschieden

Vier Entscheidungsfelder bleiben zurückgestellt und ausschließlich einem separaten
MCP-Design-Issue vorbehalten:

- **Server-Auswahl** — welche MCP-Server (falls überhaupt) später eingeführt werden.
- **Auth** — Authentifizierung und Credential-Handling dieser Server.
- **Tool-Domänen** — Zuordnung und Abgrenzung der Tool-Domänen je Rolle.
- **Änderungen an `config/skills-registry.yaml`** — Einträge und Pinning externer Skills/Server.

## Trace

- `spec-id: SPEC-cross-cutting-778-rest` (IC-9)
- D5 (`docs/plans/2026-09-12-literature-anchored-agent-improvements-plan.md:366-375`)
- WP13 (Follow-up: separates MCP-Design-Issue)

## Nicht geprüft

- Keine Prüfung eines MCP-Server-Bedarfs im Betrieb (keine Server-Auswahl, keine Auth- oder
  Tool-Domänen-Bewertung in diesem Slice — siehe `## Nicht-Entschieden`).
- Keine Änderung und keine Prüfung von `config/skills-registry.yaml` über die Feststellung
  „unverändert in diesem Slice" hinaus.
- Die manuellen Pfade sind dokumentiert, nicht end-to-end ausgeführt (Erprobung obliegt den
  Folge-Issues).
