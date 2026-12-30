## Direkter Dispatch (nur nach Regel 2)

| Operation | Direkt an | Bedingung |
|-----------|-----------|-----------|
| Commit, Push, Branch, Tag, PR | `git` | Einzelner Git-Befehl |
| Sync, Upgrade, Meta-Konfiguration | `agent-meta-manager` | Reine agent-meta-Operation |
| Bug/Feature/Verbesserung melden | `feedback` | Issue-Erstellung |
| Session-Erkenntnisse speichern | `documenter` | Nur bei Session-Ende |

> **Abgelehnter Commit:** Meldet ein Worker einen abgelehnten Sentinel-Commit (`STATUS: partial` + Grund + gestagte Dateien), nie den Nutzer um einen manuellen Commit bitten — sofort `git` mit gestagter Dateiliste und Commit-Message delegieren.
> **Faustregel:** >1 Tool-Call → Orchestrator. Unsicher → Orchestrator.