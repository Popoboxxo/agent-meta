# {{PROJECT_NAME}}

> Projektbeschreibung für Claude-Agenten. Diese Datei ist die **einzige Quelle**
> für projektspezifischen Kontext — Agenten lesen sie, statt eigenen Kontext zu haben.
>
> Generiert von agent-meta v{{AGENT_META_VERSION}} — `{{AGENT_META_DATE}}`
>
> **Längenempfehlung:** ≤ 200 Zeilen (Soft-Cap; `context_file.max_lines`, Default 200).
> Über 200 Zeilen → Detailwissen in eigene Doku-Dateien (z.B. ARCHITECTURE.md, API.md)
> auslagern und manuell verlinken. Ein bewusst höheres Limit kann das Projekt über
> `context_file.max_lines` oder `context_file.soft_cap_override` (mit Grund) dokumentieren.
> Agent-spezifisches Wissen → `.claude/3-project/<rolle>-ext.md` (Extension).
>
> **CLAUDE.md Hierarchie (Claude Code lädt in dieser Reihenfolge):**
> 1. `~/.claude/CLAUDE.md` — global, alle Projekte (~50 Zeilen max, persönliche Präferenzen)
> 2. `<projekt>/CLAUDE.md` — diese Datei, projektspezifisch (von agent-meta verwaltet)
> 3. `<ordner>/CLAUDE.md` — optional in Unterordnern (z.B. `src/backend/CLAUDE.md`)

---

## Eigene Notizen

Hier kannst du eigene, projektspezifische Notizen eintragen. Dieser Bereich wird von `agent-meta` nicht überschrieben!

---

{{> project-metadata }}

{{> commands-section }}
## Agenten-Konfiguration

<!-- agent-meta:managed-begin -->
<!-- Dieser Block wird von sync.py bei jedem sync automatisch aktualisiert. -->
<!-- Manuelle Änderungen hier werden überschrieben. -->

{{PROVIDER_ROUTING}}

Generiert von agent-meta v{{AGENT_META_VERSION}} — `{{AGENT_META_DATE}}`

{{AGENT_HINTS}}
<!-- agent-meta:managed-end -->
