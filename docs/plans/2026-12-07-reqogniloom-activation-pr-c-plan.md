---
pipeline_stages:
  implement: 1
---

# ReqogniLoom Activation — PR C (Plugin Preferred + Lazy) Implementation Plan

> Status: APPROVED (2026-12-07)
>
> **Freigabe:** Nutzerfreigabe der Spec Rev. 2 am 2026-12-07. Outline für den dritten PR; die Detail-Tasks entstehen beim Start von PR C auf dem gemergten PR-B-Stand.

**Goal:** Den Plugin-Pfad capability-getrieben bevorzugen (`mcp.plugin-preferred`, genau eine Skip-Entscheidung), den `agent-hint` auf den Domänen-Leitfaden umschreiben und die Lazy-Skill-Entscheidung absichern — ohne Provider-Literal im Syncer.
**Architecture:** Die Auswahl leitet sich ausschließlich aus vorhandenen Capability-Daten ab (`external_plugins_file`, `external-plugin-id-prefix`, `provider-skip`, Aktivierungs-Dict). Präzedenz stark nach schwach: `plugins.<server>.enabled: false` > `provider-skip` > `plugin-preference`. Ist das Plugin nicht nachweisbar aktiv, bleibt es beim heutigen Verhalten (Katalog wird emittiert, `mcp.duplicate-plugin` bleibt WARN). Der Katalog-`agent-hint` wird auf Domänen-Leitfaden umgestellt; `rules/1-generic/use-lazy-rules.md` behält die `mcp-reqogniloom`-Zeile.
**Tech Stack:** Python 3.9+ (Stdlib, PyYAML), pytest, YAML/Markdown, `scripts/sync.py` (`--validate`, `--check`), Provider-Plugin-Dateien (`~/.claude/settings.json` u. a.).
**Spec:** `docs/specs/2026-12-07-reqogniloom-activation-spec.md`
**Spec-ID:** `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
**Vorbedingung:** PR A und PR B gemergt (Contract, Domänenmodell, Manifest).

## Global Constraints

- **Kein Provider-Literal:** Auswahl nur über `external_plugins_file`, `external-plugin-id-prefix`, `provider-skip` und das Aktivierungs-Dict; AC-13-Test mit zwei synthetischen Providern.
- **Genau eine Entscheidung:** Server mit `provider-skip` **und** `plugin-preferred` bei aktivem Plugin erzeugt genau eine Skip-Entscheidung und genau eine Log-Zeile (`provider-skip`), keine Doppel-Warnung (F6).
- **Bekannte Grenze bleibt sichtbar:** Der Plugin-Pfad bindet die Tool-Oberfläche serverweit; kein Rollen-Narrowing. Das steht im Guide und in der Risiko-Sektion (R4, Q3).
- **Lazy bleibt lazy:** `rules/1-generic/use-lazy-rules.md` behält die `mcp-reqogniloom`-Zeile; der generierte Skill-Body enthält keine Einzeltool-Tabelle, und jede genannte Domäne existiert im Manifest (AC-16).
- **Kein zweiter VERSION-Bump:** Release-Einträge erfolgen in PR A; PR C ergänzt nur den CHANGELOG-Abschnitt ohne Versionswechsel, falls nötig.
- **Provider-Agnostik, Netzwerkfreiheit und keine Server-Änderung** gelten unverändert.

## Scope (aus dem PR-Split der Spec)

| Spec-Baustein | Inhalt |
|---|---|
| IC-7 | Skip-Pfad `plugin-preferred` inkl. Präzedenz und INFO `mcp.plugin-preferred` |
| IC-8 | `mcp.plugin-preferred` (INFO) im Validate-/Sync-Wiring |
| IC-2/IC-1 | `agent-hint`-Rewrite auf Domänen-Leitfaden (keine Tool-Tabellen, kein Doppel-Einbindungs-Absatz) |
| Lazy-Skill | `use-lazy-rules.md`-Zeile bleibt; Skill-Body driftet nicht gegen das Manifest |
| Guide | Plugin-Pfad-Nachtrag inkl. Grenze (R4) und Ein-Pfad-Aktivierung |

## File Structure (Voraussicht)

**Create:**
- `tests/test_mcp_plugin_preferred.py` — Skip-Präzedenz, genau eine Entscheidung, zwei synthetische Provider
- `tests/test_mcp_plugin_preferred_docs.py` — Guide-/Hint-Konsistenz, Lazy-Zeile, Domänen im Skill-Body

**Modify:**
- `scripts/lib/mcp_provider_config.py` — `plugin-preferred`-Skip, INFO
- `scripts/lib/mcp_health.py` — `mcp.duplicate-plugin`-Botschaft an den neuen Pfad anpassen
- `config/plugin-catalog.yaml` — `plugin-preferred: true`, `agent-hint`-Domänen-Leitfaden
- `scripts/lib/rules.py` / `scripts/lib/mcp.py` — Hint-Rendering ohne Tool-Tabellen
- `docs/guides/mcp/reqogniloom-setup.md` — Plugin-Pfad und Grenze
- `tests/test_reqogniloom_setup_guide_consistency.py` — ggf. Plugin-Aussagen pinnen

## Trace-Anker

- `spec-id: SPEC-REQOGNILOOM-ACTIVATION-2026-12-07` (Rev. 2, APPROVED 2026-12-07)
- IC-7 → Skip-Pfad · IC-8 (`plugin-preferred`) → Validate/Sync · `agent-hint` → Domänen-Leitfaden · AC-12/AC-13/AC-16 → PR-C-Tests
- Abhängigkeit: PR A und PR B.
