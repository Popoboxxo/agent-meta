# Doc-Index-Freshness

> Lazy-Regel: `{{SKILLS_DIR}}/doc-index-freshness/SKILL.md`.

Seiten unter `docs/` müssen aus einem Index erreichbar sein. Guard:
`scripts/lib/consistency/doc_index.py`; CLI: `scripts/doc-index-check.py
[--root PATH] [--index PATH] [--json]` (0 = ok, 1 = ERROR, 2 = CLI-Fehler;
`--index` erzwingt die Prüfung).

## Politik-Tabelle

| Verzeichnis | Politik |
|---|---|
| adr | indexed |
| analysis | indexed |
| api | indexed |
| architecture | aggregate:overview docs |
| audits | exempt:generated audit snapshots |
| concepts | indexed |
| conclusions | aggregate:one-shot reports |
| guides | indexed |
| howto | aggregate:task recipes |
| issues | aggregate:issue notes |
| plans | indexed |
| providers | aggregate:provider notes |
| reports | exempt:generated reports |
| reviews | indexed |
| runbooks | aggregate:runbooks |
| se-cascade | aggregate:SE artifacts |
| specs | indexed |
| spikes | aggregate:spike results |
| superpowers | aggregate:bulk imported |
| testing | aggregate:test docs |
| traceability | exempt:generated matrices |
| ui | aggregate:UI assets |

`aggregate:<Grund>` = eine Zeile mit Link und Zahl (`## spikes (4)` oder
`| [spikes/](spikes/) | 4 |`); `exempt:<Grund>` = generiert/historisch, kein
Index-Zwang. Unbekanntes Verzeichnis = `doc-index.unlisted-dir`.
