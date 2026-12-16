# Template-Audit — Rest-Scope #885 (2026-12-14)

> Status: ABGESCHLOSSEN

> **Datum:** 2026-12-14 · **Rolle:** `template-auditor` (read-only) · **Issue:** #885
> **Scope:** `agents/1-generic` (98 Templates + 3 `_`-Dateien), `agents/2-platform` (18 Dateien),
> `rules/**`, `snippets/**`, `config/role-defaults.yaml` — der gemessene Guard-Stand nach S1–S5.

<!-- template-audit: corpus=sha256:d42055d3307f6051a729810c49e652ea38ca881ce19f881f93b66ae069f511e0 templates=98 roles=98 date=2026-12-14 auditor=template-auditor -->

## Report (Drei-Partie-Kontrakt)

- **Report:** `docs/audits/template-2026-12-14-885-residual.md` (kind: template) — dieser Pfad ist
  der einzige Rückkanal.
- **Roh-Evidenz:** Command-Outputs, Logs und Zwischenstände bleiben außerhalb des Reports (tmp sink),
  nicht im Report-Text.
- **Ergebnis:** 0 P0 / 0 P1 / 0 P2 / 0 offene automatisierte Findings; Dimension C (Präzision) bleibt
  als einziges offenes Feld beim Folge-Issue.

## Gate-Liste (gemessen)

| Gate | Ergebnis |
|---|---|
| `python3 scripts/sync.py --validate` | rc 0 (0 Aktionen, 5 Warnungen) |
| `python3 scripts/consistency-check.py --json` | rc 0, 0 Errors; Warnings siehe unten |
| `python3 -m pytest tests/test_template_*.py tests/test_consistency_runner_parity.py tests/test_template_auditor_role.py -q` | grün (siehe Abschlusslauf) |

## Dimensionsstatus (A–D)

| Dim | Inhalt | Status | Beleg (Check-IDs) |
|---|---|---|---|
| **A** | Implizite Delegation / Rollen-Routing | **abgedeckt** | `tests/test_no_role_routes_in_templates.py` (`_SCOPE_GLOBS` inkl. 2-platform; deutsche Phrasen aus `config/active-set-references.yaml`), `active-set.dangling-dispatch`, `handoff.target-role-missing` |
| **B** | Provider-Leaks in generischen Templates | **abgedeckt außer F-06** | `templates.provider-literal`, `templates.provider-literal-allow-dead` (beide im Runner), F-06 (`mammouth-expert.md`) bewusst toleriert |
| **C** | Präzision (Wortschärfe, Redundanz, Abschnittsdisziplin) | **teilweise — offen** | `templates.rubric` ist rotfähig gegen die gemessene Baseline; Text-Präzision jenseits der sechs Regeln bleibt offen (Folge-Issue) |
| **D** | Kompression / Progressive Disclosure | **abgedeckt (Detektion)** | Duplikat-Ratchet (`tests/test_template_line_duplication.py`), `context.{over-hard-cap,over-soft-cap,near-hard-cap,agent-description-budget}`, `model-routing.prompt-budget`, `templates.size-lines` / `templates.size-bytes` |

**Offen:** Dimension **C** (Präzision) — kein Tooling vorhanden, Folge-Issue.

## Sweep-Befund

- **Inventar:** 98 Rollen-Templates, 98 Rollen-Stems (keine Duplikate), 18 `2-platform`-Dateien;
  Korpus-Digest `sha256:d42055d3307f6051a729810c49e652ea38ca881ce19f881f93b66ae069f511e0`.
- **Echte Grenzen (unverändert dokumentiert):** Text- statt Semantikprüfung, report-only/fail-soft am
  Sync-Ende, `RUNTIME_EXEMPT`-Module nur in Tests.
- **Sofortmaßnahmen:** keine P0/P1/P2-Findings; Dimension C (Präzision) ist ein Folge-Issue.

## Nicht geprüft

- Dimension **C / Präzision** jenseits der sechs Rubrik-Regeln (Wortschärfe, Redundanz-Semantik,
  Abschnittsreihenfolge) — kein Tooling, Folge-Issue.
- Inhaltliche Prüfung fremder Provider-Experten (`agents/2-platform/*-expert.md`, `mammouth-expert.md`).
- Vollständige Doc↔Code-Parität der Check-Tabelle in `docs/guides/features/consistency-check.md` (R7).
