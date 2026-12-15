# Analyse: Review-Provenienz — Quellklassen und Prüfstatus der Review-Rollen (F-5)

> Status: FINAL (Datum 2026-12-13)
>
> Spec: `spec-id: SPEC-cross-cutting-778-rest` (IC-10)
> Issue: #778 — Finding F-5

## Quellklassen und Prüfstatus

Die Spalten `Quellklasse` und `Prüfstatus` der Rollentabelle verwenden ausschließlich die
folgenden zwei Wertebereiche. Eine dritte Klasse gibt es nicht.

**Quellklasse**

| Wert | Bedeutung |
|---|---|
| `a` | Interner Literatur-Index (Chunks/Score, `docs/plans/2026-10-04-oreilly-cybersecurity-2026-role-enrichment.md:12-13`) |
| `b` | Verifizierter Online-Standard mit URL/Version |

**Prüfstatus**

| Wert | Bedeutung |
|---|---|
| `übernommen (nicht erneut geprüft)` | Anker aus bestehender Rollen-/Literaturbasis übernommen, ohne erneute Nachprüfung |
| `online verifiziert (<Datum>)` | Anker gegen die Online-Quelle geprüft, mit Prüfdatum |

## Umfang

Die Provenienz-Tabelle erfasst zehn Rollen:

- `code-reviewer`
- `concept-reviewer`
- `frontend-reviewer`
- `backend-reviewer`
- `database-reviewer`
- `ui-reviewer`
- `security-auditor`
- `ai-security-guardian`
- `dependency-auditor`
- `accessibility-specialist`

Die Literatur-/Standard-Anker in der Tabelle stammen aus dem `reference_standards`-Frontmatter
der jeweiligen Rollendatei; es wird keine neue Semantik an F-1 eingeführt.

## Provenienz-Tabelle

| Rolle | Domäne/Regeldatei | Literatur-/Standard-Anker | Quellklasse | Prüfstatus |
|---|---|---|---|---|
| `code-reviewer` | `code.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `concept-reviewer` | `concept.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `frontend-reviewer` | `frontend.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `backend-reviewer` | `backend.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `database-reviewer` | `database.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `ui-reviewer` | `ui.yaml` | — | `a` | `übernommen (nicht erneut geprüft)` |
| `security-auditor` | `security.yaml` | `OWASP ASVS 5.0#L1`, `OWASP ASVS 5.0#L2`, `OWASP ASVS 5.0#L3`, `OWASP Top 10 (2025)`; Regeldatei: `OWASP ASVS 5.0` | `a` | `übernommen (nicht erneut geprüft)` |
| `ai-security-guardian` | `ai.yaml` | `OWASP GenAI Security Project (LLM Top 10)`, `arXiv 2406.10279 (Package Hallucination)`, `arXiv 2302.12173 (Indirect Prompt Injection)` | `a` | `übernommen (nicht erneut geprüft)` |
| `dependency-auditor` | `dependency.yaml` | `CycloneDX SBOM`, `SPDX (ISO/IEC 5962)`, `OSV schema` | `a` | `übernommen (nicht erneut geprüft)` |
| `accessibility-specialist` | `accessibility.yaml` | `WCAG 2.2`, `WAI-ARIA 1.2`, `EN 301 549` | `a` | `übernommen (nicht erneut geprüft)` |

## Nicht geprüft

- Keine HTTP-Nachprüfung der Standard-Anker in diesem Slice (Grenze aus IC-10).
- Rollenzeilen der Provenienz-Tabelle in den Plan-Tasks S4-T2 (Teil 1) und S4-T3 (Teil 2) ergänzt;
  alle Einträge tragen `Prüfstatus` `übernommen (nicht erneut geprüft)`.
