# Lazy-Loaded Rules

> Nicht immer geladen — bei Bedarf per `Read` öffnen: `{{SKILLS_DIR}}/<skill>/SKILL.md` (jeweils).

| Skill | Wann |
|---|---|
| sync-interface | sync.py, Templates/Rules ändern |
| admin-ui | Admin-Server/UI betreiben (Lifecycle, Token, Ports) |
| architecture | Templates/Overrides/Placeholder ändern |
| artifact-locations | Artefakt-Ausgabeorte: 23 Klassen, Modi, Variablen (bis #1180 manuell) |
| ask-user-default | Rückfragen an den Nutzer: natives Frage-Tool zuerst, Plain-Text nur als Fallback |
| doc-index-freshness | docs/-Index pflegen: neue Seite → Index-Zeile, Politik pro Verzeichnis |
| report-contract | Berichte: Status, Pflichtsektion, Zitat-Lint |
| worker-liveness | Langlebige Subagent-Dispatches: Stall erkennen, Recovery |
| worker-shell-hygiene | Shell-Probes in Worker-Dispatches: gezielte Pfade, -m/timeout, keine unbounded grep-Pipes |
| conventions | Vor Commits in agents/, config/, scripts/lib |
| submodule-protection | .agent-meta/, external/, .gitmodules |
| a2a-delegation-gates | A2A-Delegation an Subagenten |
| issue-lifecycle | GitHub-Issue |
| lifecycle-tasks | Session-Start, pending-tasks.md vorhanden |
| session-conclusion | Feature-Abschluss |
| provider-agnostic | agents/1-generic editieren |
| mcp-home-assistant | HA-Gerätestatus/Sensoren/Datetime lesen (read-only) |
| mcp-influxdb | Historische Zeitreihen/Flux-Trends abfragen |
| mcp-reqogniloom | ReqogniLoom-MCP-Tools |
| mcp-honcho | Honcho-MCP-Memory-Tools |
| mcp-playwright | Playwright-MCP-Browser-Tools |
| mcp-projectatlas | Repo-Wissensgraph über Projekte traversieren |
| mcp-viz-logger | viz-logger Event-Logging |
| mcp-headroom | Große Tool-Outputs/Logs komprimieren und wiederherstellen |
| tool-graphify | Architektur-/Datei-Fragen mit graphify |
| se-cascade-adr-standard | ADRs in aktiver SE-Kaskade |
| se-cascade-artifact-taxonomy | SE-Artefakte, Ablageorte, Namensregeln |
| se-cascade-review-lifecycle | Reviews in aktiver SE-Kaskade |

Harte MCP-Tool-Verbote: siehe `mcp-guardrails.md` (always-on).
