# Harness-Kompatibilitäts-Welle (Audit #1409-#1420, #1256-Kommentar) — Spec
> Status: APPROVED (2026-12-01)
> Revision: rev 3.7 (APPROVED, 2026-12-01; Amendement 2026-12-18 (#1593): IC-1415 erweitert auf alle agent-schreibbaren Pfade — Projekt-Wurzel, System-Temp/Scratchpad und Zusatzwurzeln, Sync-Validator + Hook; Errata rev 3.7 vom 2026-12-02: User-Entscheidungen #1416 9c zurückgestellt (Option C), 9e nur Profil `gemini-cli`, 9b `omit-type`-Leak-Guard, #1412 Gemini `runtime-gate-by-surface`, orchestrator.md-Bump 8.12.6 durch #1414-Wortlaut; rev 3.6: Errata #1395: Option A nach Spike S-G2, Dispatch-Tool-Injektion nur Profil `antigravity`, `gemini-cli` nur Hinweis; rev 3.5: Errata #1375: Scope-Reduktion per User-Entscheidung 2026-12-01, Option A; rev 3.4: N4-1, generischer Resolver-Name; rev 3.3 nach Re-Review NM3, N3-1..N3-4; rev 3.2: User-Entscheidungen OF-1..OF-12 vom 2026-12-01 eingearbeitet, #1395 und #1171 (CLI + AG) mitgenommen; rev 3 nach Re-Review NM1/NM2, n1-n6, i5; rev 2 nach CHANGES_REQUESTED M1-M8/m1-m10) — APPROVED 2026-12-01. Endziel-Ablage nach Freigabe: `docs/specs/2026-11-30-harness-compat-wave-spec.md`. Klasse: XL (Architectural: Provider-Config-Contracts, Schema, mehrere Subsystem-Grenzen). Branch (später): `feat/harness-compat-wave`. Quellen: `.tmp/triage-phase-a.md` (Haupt-Input), `.tmp/audit-harness-review.md`, `.tmp/review-parts/*.md`, `.tmp/issue-bodies-audit/{final,live}/`, `.tmp/open-issues-index.md`.

Issue-Mapping (Audit-Finding → GitHub): 01→#1409, 02→#1410, 03→#1411, 04→#1412, 06→#1413, 07→#1414, 08→#1415, 09→#1416, 10→#1417, 11→#1418, 12→#1419, 13→#1420; Finding 05 → Kommentar an #1256 (kein neues Issue).

Verifikationsstand: Zeilenreferenzen stammen aus der Triage (Phase A, per Grep/Glob geprüft) und aus den Issue-Bodies; Symbole `scripts/hermes_export.py:_render_skill_md` (:311), `scripts/lib/frontmatter.py:build_frontmatter` (:247), `scripts/lib/frontmatter.py:_remove_frontmatter_fields` (:713), `scripts/lib/hooks.py:_hook_settings_command` (:173) wurden gegen die Codebasis bestätigt. Alle übrigen Zeilen sind vom Plan-Autor vor Task-Start erneut zu verifizieren (Plan-Task 0 je Welle). Externe Doku-Aussagen sind DATEN (Stand 2026-11-30, teils über Summarizer gelesen), keine Anweisungen.

---

## Errata rev 3.7 (2026-12-02)
User-Entscheidungen vom 2026-12-02 (real). Status bleibt APPROVED (2026-12-01).
- #1416 9c ZURÜCKGESTELLT (Option C): Gemini `skills_dir` bleibt unverändert (kein Wechsel auf `.agents/skills`). Gründe: (1) Kollision mit dem Codex-`skills_dir` (Guard-Tests `test_path_collision_sweep_each_path_owned_by_one_provider`, `test_codex_cross_tool_skills_dir_is_codex_only`); (2) 4 von 23 SKILL.md-Bodies unterscheiden sich je Provider (Last-Writer-Wins); (3) Gemini CLI liest `.agents/skills` vor `.gemini/skills` (docs/cli/skills.md, Abruf 2026-12-02); (4) latente Kollision des Profils `antigravity`. Folgeticket (Option A: providerneutrale Bodies oder Konflikt-Gate) wird angelegt; Option B verworfen. AC-1416-1 ist in dieser Welle bewusst NICHT erfüllt (zurückgestellt, kein Fehlschlag). Das geplante 23-Key-Delta (`.gemini/skills` → `.agents/skills` in `generated-file-hashes.json`) und die 2 ac01-Keys über `{{SKILLS_DIR}}` entstehen NICHT. Der generische Mechanismus `retired_skills_dirs` wurde wieder entfernt (YAGNI).
- #1416 9e gilt NUR für das Profil `gemini-cli` (CLI-`tool-name-map` + Tool-Allowlist + Body-Note `null`); das Default-Profil bleibt byte-identisch (OF-1 = B), Delta 0 Keys im Default. Die frühere Festlegung „CLI-Allowlist wird auf den aktuellen Default `.gemini/agents` angewendet“ ist für 9e korrigiert (die Frontmatter-Key-Allowlist aus IC-1418 bleibt davon unberührt). Antigravity-Allowlist offen mangels Evidenz [LIVE-OFFEN], #860. R-14: nur dort aufgelöst, wo Evidenz existiert (`model: inherit` ist CLI-Default; `define_subagent`-Note entfällt nur in `gemini-cli`).
- #1416 9b: `mcp-entry.omit-type: true` im Gemini-MCP-Config-Block, explizit `false` in `discovery.mcp-config` (Shallow-Merge-Leak-Guard für das Antigravity-MCP-Dokument), siehe IC-1416 9b.
- #1412 Gemini-Teil: Datenmodell `runtime-gate-by-surface` {antigravity: hook (UNVERIFIED), gemini-cli: advisory} wird in Task 24 umgesetzt. Bekannte Lücke: Konsumenten sehen unter `gemini-cli` weiterhin die Hook-Stufe → Folgeticket.
- #1414/#1411: Der #1414-Wortlaut macht den Versions-Bump `orchestrator.md` auf 8.12.6 notwendig (User-Entscheidung 2026-12-02); Ausführung in Wave 3 vor dem einmaligen Rebaseline. Das Wave-3-Soll-Delta enthält daher zusätzlich die orchestrator.md-Render-Keys ALLER Provider (Version im Frontmatter) plus `standalone`; die bisher beobachteten 94 Keys bleiben als Vor-Bump-Baseline.
- Betroffen: IC-1416 (9b, 9c, 9e), IC-1418-Abhängigkeitstext (Zeile OF-1-Abhängigkeit), IC-1412, IC-1414, IC-1411, AC-1416-1/-3, Wave-2-Test-Gate, Rebaseline-Tabelle (Zeilen 1, 5, 7), R-6/R-14, Mitnahme-Liste.

## Errata rev 3.6 (2026-12-01)
- #1395: Option A per User-Entscheidung 2026-12-01 (real). Anlass: Spike S-G2 (Evidenz `.tmp/spike-s-g2-evidence.md`) — Gemini CLI `packages/core/src/agents/local-executor.ts:206-210`: „We do not allow agents to call other agents“; ein Subagent (`.gemini/agents/*.md`) kann `invoke_agent` nie aufrufen, Gemini hat Subagent-only-Topologie. Die IC-1395-Prämisse (Dispatch-Tool in `tools:` des gerenderten Orchestrators) trägt für das Profil `gemini-cli` nicht.
- Entscheidung: Profil `gemini-cli` injiziert KEIN Dispatch-Tool; `--validate` gibt stattdessen den Hinweis „Main-Session dispatcht“ aus (informativ, kein Finding, kein Exit-Code-Effekt, je Profil). `native-dispatch-tool: inject` gilt NUR für Profil `antigravity` (Name `invoke_subagent` [LIVE-OFFEN]/UNVERIFIED bis #860), NICHT für das Default-Profil (Default-Output unverändert).
- Betroffen: IC-1395, AC-1395-1..7, Regel `fanout.dispatch-tool-missing` (nur Provider/Profile mit `inject`), S-G2-Ergebnis, R-17..R-20, Delta-Keys/Test-Gate Wave 2, Aufwandsschätzung (reduziert), Mitnahme-Liste, OF-7-Vermerk. Status bleibt APPROVED (2026-12-01).

## Errata rev 3.5 (2026-12-01)
- #1375: Scope-Reduktion per User-Entscheidung (Option A). Anlass: Task-1-Befund — `_FIXTURE_TREES` enthält 3 Baum-Digests, `hashes.json` ist Teil des ac01-Digests (Ableitung zirkulär), ein Doppelpin existiert nicht, Tooling hängt am Literalformat. Ersetzt: IC-Wave0 #1375 und AC-W0-2 (jetzt AC-1375). Status bleibt APPROVED (2026-12-01).

## Amendement IC-1415 (2026-12-18, Audit #1593/61)

User-Entscheidung zu Audit-Befund #1593/61 (`scripts/lib/containment_extra_roots.py` prüfte nur Repo-Lokalität, nicht allgemein Agent-schreibbare Pfade): Der IC-1415-Security-Contract wird auf **alle agent-schreibbaren Pfade unter Containment** erweitert. Status bleibt APPROVED; die folgenden Punkte ersetzen/ergänzen IC-1415 und AC-1415-11.

- **Agent-schreibbar unter Containment:** Projekt-Wurzel (inklusive tmp-sink), Harness-Scratchpad (strikt unterhalb System-Temp) und akzeptierte `additionalDirectories`-Zusatzwurzeln (strikt unterhalb System-Temp).
- **Sync-Validator** (`scripts/lib/containment_extra_roots.py::extra_roots_config_error`, optionaler `environ`-Parameter; Helfer `system_temp_roots`): `repo_containment.extra-roots-sources`-Einträge müssen absolut sein und dürfen nach `~`-Expansion und `realpath` (komponentenweiser `commonpath`, nie String-Präfix; Symlinks damit aufgelöst) NICHT liegen in: (a) der Projekt-Wurzel (bestehend), (b) einer System-Temp-Wurzel (`/tmp`, `/var/tmp`, `$TMPDIR`; Sicherheitsfilter wie `hook_containment_path.system_temp_roots`: `/`, `$HOME` und HOME-Vorfahren werden als Temp-Wurzel ignoriert), (c) einer `additionalDirectories`-Zusatzwurzel aus den gelisteten Quellen (Selbst-Erweiterungsschutz; fehlende/unlesbare/nicht-JSON-Quellen liefern keine Kandidaten, wie zur Laufzeit). Verstöße sind ein harter Validierungsfehler (Exit ≠ 0).
- **Hook-Laufzeit** (`hooks/1-generic/lib/hook_containment_config.py::extra_root_entries`, `hook_containment_path.py::accepted_extra_roots`): ignoriert Quellen mit stderr-Warnung, wenn sie repo-lokal sind, nach `realpath` unter System-Temp liegen oder innerhalb einer Kandidaten-Zusatzwurzel (inkl. Payload-Scratchpad) liegen; sie liefern keine Zusatzwurzel und blocken nicht global (Exit 2 nur für Writes in deren Verzeichnisse). `allow-harness-scratchpad: false` deaktiviert nur die Scratchpad-Wurzel; `additionalDirectories` unter System-Temp bleiben gültig. Die Sync-Ablehnung von System-Temp-Quellen bleibt konservativ bestehen, weil der Scratchpad-Ort Runtime-Payload ist und zusätzliche Wurzeln weiterhin strikt unter Temp liegen.
- **Ehrliche Grenze unverändert:** Convention boundary, keine Security boundary; die Quellenliste liegt in `.meta-config/project.yaml` und ist selbst agent-schreibbar (Selbst-Deaktivierung des Guards), Bash-Indirektion bleibt unbegrenzt. `~/.claude/settings.json` ist für den OS-User schreibbar; „nicht durch containment-konforme Schreibzugriffe erreichbar“ gilt nur, solange Containment greift.


## Problem / Ziel / Nicht-Ziele

### Problem
Das Harness-Kompatibilitäts-Audit (2026-11-30) fand 12 Lücken zwischen den gerenderten Agent-/Hook-/Config-Artefakten und den dokumentierten Schemata der Ziel-Harnesses. Schwerster Befund: #1418 — der Gemini-CLI-Loader (`agentLoader.ts`, `localAgentSchema ... .strict()`, code-hergeleitet, nicht live getestet) lehnt vermutlich alle 58 gerenderten `.gemini/agents/*.md` wegen Fremd-Keys (`version`, `hint`, `prompt_mode`, `generated-from`, `based-on`) ab. Weitere Befunde: wirkungsloser PostToolUse-Erfolgs-Gate (#1410), falsche Gate-Status-Daten (#1412), veraltete OpenCode-Background-Semantik (#1414), Containment blockiert Harness-Scratchpad (#1415), Gemini-/Antigravity-Detailfehler (#1411, #1416), Codex/Mammouth-Inkonsistenz (#1417), Hermes-Exporter-Doku-Lücken (#1409), V1-SDK-Pin (#1413), Hygiene (#1420).

### Ziel
1. Gemini-Default-Output (`.gemini/agents`) wird bezüglich der Frontmatter-Keys loader-konform (#1418, **Priorität 1**). Eingegrenzt: Tool-Namen, `define_subagent`-Body-Note und `model: inherit` sind Annahme/Risiko R-14 (→ #1416 9e, Live-AC offen); Profil-Modell hängt an OF-1.
2. Alle in Scope liegenden Audit-Issues werden gemäß ihren Akzeptanzkriterien (AC) geschlossen; nicht live prüfbare AC (blockiert durch #860, pclmul-Host) werden als „offen, nicht merge-blockierend“ deklariert.
3. Test-Infrastruktur-Fallen (Zeilen-Pins, Doppel-Pin ac01, `_changed_keys`-Bug) werden VOR den Render-Änderungen entschärft (Wave 0).
4. Genau EIN Rebaseline am Ende (Wave 3).

### Scope (in)
- #1418 (nur Gemini-Render; Claude/OpenCode-Allowlist ausgegliedert, siehe OF-10), #1409, #1410, #1412 (Claude/OpenCode-Teil; Gemini-Teil nach #1411-Profilen), #1413, #1414, #1415, #1416 (9a, 9b, 9e, 9f; 9c zurückgestellt, rev 3.7), #1417, #1420 (13a, 13b).
- Mitgenommen per User-Entscheidung 2026-12-01 (OF-1 = B, OF-7, OF-8): #1411 inkl. ADR-B (zwei Profile `gemini-cli` / `antigravity` per Config-Key, Default unverändert bis #860-Probe), #1395 (Gemini-Dispatch-Tool im gerenderten Orchestrator; rev 3.6: Injektion nur Profil `antigravity`, `gemini-cli` nur `--validate`-Hinweis „Main-Session dispatcht“) und #1171 (Gemini `code_execution`-Vokabular, CLI- UND Antigravity-Teil; AG-Teil [LIVE-OFFEN] wegen #860, blockiert den Merge nicht).
- #1256: nur Kommentar-Posting (`comment-1256-audit05.md`) + Probe S-O4. KEIN Enforce-Mode.
- Wave-0-Mitnahmen: #1376, #1375, #1353 (nach OF-3).
- Keine bedingten Mitnahmen mehr: #1171 und #1395 sind entschieden und mitgenommen (siehe oben); Live-Teile bleiben [LIVE-OFFEN].
- Posten des Textes `comment-800-1z.md` als Kommentar an #800 (nach OF-4).

### Out-of-scope (explizit)
- #1419 (ungenutzte Mechaniken, L) und #1420 13c (lazy Rules `paths:`), 13d (Backup-Retention) — ausgegliedert (OF-5).
- #800 Hermes-Vollprovider; #1257 Hook-Kernel-Epic; #1256 Enforce-Plugin (nur Probe + Kommentar).
- #1390 Version-SSOT (Template-`version` bleibt; nur Render-Strip in #1418).
- #1273 Monolith-Split (frühestens nach Wave 3), #1176 (gleiche Template-Datei wie #1414, andere Mechanik — nicht mitnehmen, Konfliktgefahr), #1354 (Budget-Fix; nur Prüfung der Reserve), #946, #977.
- Nutzer-Entscheidungs-Issues (D9): #1113, #1202, #1201, #1211, #1244, #1306, #1305, #1337, #1278, #1279, #1314, #1349, #1273, #548, #885, #1014, #1106.
- Live-Verifikation auf Antigravity/Gemini (#860 blockiert), MCP-`protocol`/SSE-Befund für reqogniloom (S-O3 nur Befund, kein Fix).
- Schreiben nach `~/.gemini/antigravity-cli/` (verstößt gegen Repo-Containment; #1416 9a = nur Doku).

### Nicht-Ziele
- Keine `if provider == "..."`-Verzweigungen im Syncer-Code; Provider-Unterschiede nur über Config-Keys/Capability-Flags (Skill `provider-agnostic`).
- Keine Änderung der Default-Ausgabe anderer Provider, sofern ein neues Flag nicht gesetzt ist (Byte-Identität, siehe AC je Issue).
- Keine neuen Python-Dependencies (Stdlib; PyYAML-Ausnahme nach ADR 0001).

### Betroffene Subsysteme
Frontmatter-Rendering (`scripts/lib/frontmatter.py`, `agent_sync.py`, `agent_toml.py`), Provider-Config (`config/ai-providers.yaml`, `config/provider-capabilities.yaml`, `config/project-config.schema.json`, `config/delegation-syntax.yaml`), Hooks (`hooks/1-generic/*`, `scripts/lib/hooks.py`), Exporter (`scripts/hermes_export.py`), Gitignore-Generator (`scripts/lib/gitignore.py`), Orchestrator-Template (`agents/1-generic/orchestrator.md`), Test-Infrastruktur (Fixtures, `scripts/rebaseline.py`).

### ADRs (zu erstellen, Kontext / Entscheidung / Konsequenz)
- ADR-A (#1418): Mechanismus zur Entfernung von Fremd-Keys im Gemini-Render. Kontext: Gemini-CLI-Loader strict; `strip-fields` (Gemini `ai-providers.yaml:248`) entfernt Fremd-Keys nicht; OpenCode kennt bereits `allowed-fields`/`reject-fields` (`ai-providers.yaml:405-438`, reine Validierung, enthält u.a. `version`, `generated-from`, `prompt_mode`). Optionen:
  - (a) bestehenden Strip-Kanal `frontmatter_strip_fields` (Provider-Eintrag in `config/ai-providers.yaml`; Auflösung `scripts/lib/providers.py:resolve_frontmatter_strip_fields` `:1310-1356`; Union mit Projekt-Kanal `provider-options.<P>.frontmatter-strip-fields`, minus Keep-Kanäle `frontmatter-keep-fields`/`frontmatter_keep_fields`, Keep gewinnt) für Gemini um `version, hint, prompt_mode, generated-from, based-on` erweitern. Dieser Kanal wird in `provider_transform.py:transform_agent_content_for_provider` (`:848`, `:855-856`) an `frontmatter.py:build_frontmatter(strip_fields=...)` übergeben, das die entfernten Keys einschließlich `generated-from` als `<!-- agent-meta-provenance: k=v ... -->` erhält (`frontmatter.py:273-290`, #505). Der ANDERE Kanal `agent-transform.strip-fields` (Gemini `ai-providers.yaml:248`, angewandt in `provider_transform.py:799-802` über `_remove_frontmatter_fields`) entfernt ohne Provenance-Kommentar und ist für diese Keys NICHT zu verwenden. Pro: kleinster Diff, kein neuer Key, Provenance bleibt erhalten, Byte-Identität anderer Provider trivial. Contra: Blacklist — neue Fremd-Keys im Template rutschen durch; loader-strict braucht Whitelist-Garantie (→ `validate-allowed-keys`-Check). Hinweis Keep-Kanal: Keep gewinnt; die Gemini-Keep-Listen (Provider und Projekt) dürfen keine der fünf Keys enthalten. Der Test prüft nur die agent-meta-eigene Config; Keep-Listen in Zielprojekten (`provider-options.<P>.frontmatter-keep-fields`) fängt `--validate` (Finding `foreign-frontmatter-key`).
  - (b) `allowed-fields` von Validierung auf Emission ausweiten und auf Gemini übertragen. Pro: vorhandener Key. Contra: ändert Semantik für OpenCode (v2-Output-Risiko), Allowlist dort enthält absichtlich Fremd-Keys.
  - (c) neuer Key `frontmatter-allowlist`. Pro: explizite Whitelist, `--validate`-fähig. Contra: dritter, überlappender Key.
  - Entscheidung (Empfehlung, zur Freigabe in OF-12; OF-12 wird ausdrücklich eskaliert): (a) über den Kanal `frontmatter_strip_fields` als sofortiger Fix für Gemini PLUS `--validate`-Check gegen die CLI-Allowlist (Whitelist-Garantie ohne neuen Emissions-Key); (c) nur, falls (a) abgelehnt wird. Migrationsregel: `allowed-fields` bleibt unverändert; keine Umwidmung. Konsequenz: neue Fremd-Keys werden vom `--validate`-Check gefangen statt vom Strip.
- ADR-B (#1411/#1160, OF-1 = B entschieden): Gemini/Antigravity-Surface-Profile `gemini-cli` / `antigravity` per Config-Key, Default unverändert (Legacy-Mischzustand) bis zur #860-Probe; Profile bündeln Pfade, Tool-Vokabular (`bash_tool_name`, `terminal_tool`, `tool-name-map`) und Dispatch-Tool (#1171, #1395; rev 3.6: `gemini-cli` ohne Dispatch-Tool, nur `antigravity` injiziert).
- ADR-C (#1413, OF-9): OpenCode-Default `surface-version` v1→v2 (Evaluation, kein Flip in dieser Welle ohne Freigabe).
- ADR-D (#1415, OF-6): Containment-Zusatzwurzeln (Scratchpad / `additionalDirectories`) als dokumentierte Ausnahme.

---

## Interface Contracts (Datei:Symbol, Signatur, Fehlerpfade)

Konvention: neue Config-Keys sind additiv; Fehlt der Key, gilt das bisherige Verhalten (Byte-Identität). Fehlerpfade der Validierung liefern Findings (Exit ≠ 0 bei `--validate`), nie stilles Ignorieren.

### IC-1418 Frontmatter-Allowlist (Priorität 1)
Scope-Schnitt (Review M3/M4/M5): #1418 ändert in dieser Welle NUR den Gemini-Render (`.gemini/agents`). Claude (ignoriert Fremd-Keys, nur Debug-Hinweis) und OpenCode (OF-10 = B, v2-Output-Risiko; bestehendes `allowed-fields` bleibt unangetastet) sind ausgegliedert und per Folgeticket nachzuziehen. Dadurch entfällt der Claude-/OpenCode-Blast-Radius im Rebaseline.
Abhängigkeit zu OF-1: Der heutige Default-Render `.gemini/agents` ist die CLI-Surface (Pfad) mit teils Antigravity-Vokabular (Tool-Namen `run_command`, `view_file`; Body-Note `define_subagent`; `model: inherit`). Festlegung: die Frontmatter-Key-Allowlist (`validate-allowed-keys`, nur Keys) wird auf den aktuellen Default `.gemini/agents` angewendet (unabhängig davon, ob OF-1 später Profile einführt); die CLI-Tool-Allowlist und CLI-Tool-Namen (#1416 9e) gelten dagegen NUR im Profil `gemini-cli` (rev 3.7: Default Delta 0). Ziel 1 ist damit eingegrenzt auf „Frontmatter-Keys loader-konform“; Tool-Namen, `define_subagent` und `model: inherit` sind AUSDRÜCKLICHE ANNAHME/Risiko (R-14): gegen das CLI-Schema ungeprüft, Behandlung in #1416 9e (Tool-Namen; rev 3.7: nur Profil `gemini-cli`, Default unverändert) und S-G1/Live (#860). Mit OF-1 = B wird die Allowlist später als Teil des Profils `gemini-cli` referenziert.
- `config/ai-providers.yaml` (Gemini-Provider-Eintrag): neuer Key `frontmatter_strip_fields: [version, hint, prompt_mode, generated-from, based-on]` (ADR-A Option a, Kanal-Auflösung `providers.py:resolve_frontmatter_strip_fields` `:1310-1356`). Der bestehende `agent-transform.strip-fields` (`:248`) bleibt unverändert und wird NICHT für diese Keys genutzt (er strippt ohne Provenance-Kommentar, `provider_transform.py:799-802`). Kein neuer Emissions-Key.
- Strip-/Provenance-Pfad (unverändert zu nutzen, kein neuer Code erwartet): `scripts/lib/provider_transform.py:transform_agent_content_for_provider` (`:848` Auflösung, `:855-856` Übergabe `build_frontmatter(..., strip_fields=_strip_fields)`) → `scripts/lib/frontmatter.py:build_frontmatter` (`:247`, Provenance-Kommentar `:273-290`, `_remove_frontmatter_fields` `:713` für das Entfernen). Die OpenCode-spezifische Variante (`provider_transform.py:1110-1171`, `_opencode_provenance_comment` `:1274-1305`, `:1409-1420`) ist für Gemini NICHT relevant. Fehlerpfad: `generated-from` oder andere Keys sind nach dem Strip weder im Frontmatter noch im Provenance-Kommentar auffindbar → AC-1418-3 schlägt fehl (Test), kein stilles Verlieren. Keep-Kanal siehe ADR-A (Keep gewinnt).
- Plan-Task 0 (Key-Inventar, n5): Inventar aller Frontmatter-Keys über alle `.gemini/agents/*.md` und Templates gegen `validate-allowed-keys`; zusätzlich Inhalt `FRONTMATTER_STRIP_DEFAULTS` und Gemini-Keep-Listen prüfen. Ergebnis fließt in die Strip-Liste ein, AC-1418-1 fängt Restfälle ab.
- Validierungs-Allowlist (nur Check, keine Emission): `config/ai-providers.yaml` Gemini neuer Key `agent-transform.validate-allowed-keys: list[str]` = `kind, name, description, display_name, tools, mcp_servers, model, temperature, max_turns, timeout_mins` (Quelle: `google-gemini/gemini-cli` `packages/core/src/agents/agentLoader.ts`, main, Stand 2026-11-30; code-hergeleitet, nicht live getestet). Schema-Eintrag in `config/project-config.schema.json` (`:1002-1162`, Array von Strings, `uniqueItems`). Bei Ablehnung von ADR-A(a) durch OF-12 wird dieser Key zum Emissions-Key `frontmatter-allowlist` (Option c).
- `scripts/lib/agent_toml.py:13-75`: TOML-Pfad nutzt dieselbe Strip-Liste, falls Gemini-TOML-Agents gerendert werden (im Plan-Task 0 prüfen; sonst nicht betroffen).
- `--validate`: neues Finding `foreign-frontmatter-key` (Datei, Key, Provider) mit Exit ≠ 0, aktiv nur für Provider mit `validate-allowed-keys`.
- Leser von `version` und `generated-from` (Review m3, S-G1): `scripts/lib/agent_sync.py:_agent_has_provenance` (`:1535-1559`, bereits ODER-verknüpft: Frontmatter ODER HTML-Kommentar → keine Reihenfolge-Änderung nötig), `_agent_provenance_is_external_skill` (`:1562-1585`) und ALLE weiteren Leser von `version` (Version-Bump-Enforcement, Hard Invariant #2) sind im Plan-Task 0 per Grep aufzulisten; jeder Leser muss ohne Frontmatter-`version`/`generated-from` im Gemini-Render funktionieren (Test je Leser). Fehlerpfad bleibt „unknown provenance“, kein Crash.
- Template-`version` im Quell-Frontmatter bleibt (Konflikt #1390); nur der Render-Output wird gefiltert.

### IC-1409 Hermes-Exporter
- `scripts/hermes_export.py:_render_skill_md(role: str, meta: dict, version: str) -> str` (`:311`): zusätzlich `metadata.hermes.category: agent-meta-roles` und `metadata.hermes.tags: [agent-meta, <role>, ...]` neben `metadata.agent-meta`. Voraussetzung: Frontmatter-Emitter unterstützt verschachtelte Collections (Tests `tests/test_hermes_export.py:187-199` prüfen); sonst Emitter minimal erweitern.
- Modul-Docstring, `--help` und Doku: Abschnitt „Install“ (`~/.hermes/skills/agent-meta`, `skills.external_dirs`, `hermes skills trust` für Projekt-Skills). Optional: Install-Hinweis am Laufende.
- Description-Cap: nur wenn S-H1 eine Quelle belegt; sonst keiner. Quelle als URL im Code-Kommentar.
- `manifest` unverändert; PyYAML-Hard-Fail (`:507-511`) unverändert.

### IC-1410 PostToolUse-Payload
- `hooks/1-generic/lifecycle-check.sh` (`:35`, `:43-48`) und `sync-on-config-change.sh` (`:8`, `:46-47`, `:60-67`): Feldpfad aus `tool_response` (Claude-Doku). Erfolgs-Kriterium: `tool_response` ist ein Objekt UND `interrupted != true`; String-`tool_response` = Fehlschlag → Hook beendet ohne Task/Sync (Exit 0, kein Output).
- Entscheidung gemäß Triage: Payload-Key fest im Claude-Hook (kein neuer Capability-Key), `tool_result` nur als dokumentierter Legacy-Zweig, falls nicht entfernbar. Header-Kommentar `sync-on-config-change.sh:8` korrigieren.
- Tests: `tests/test_hook_mod_lifecycle.py:113`, `tests/test_hook_sync_on_config_change.py:123-169`, `tests/test_hook_smoke_optin.py:69-70` (neu gefunden; pinnt `tool_result.exit_code`) auf Doku-Payloads umstellen; mindestens eine Payload 1:1 aus den Hooks-Docs.

### IC-1412 Gate-Status-Wahrhaftigkeit
- `config/provider-capabilities.yaml:151-152`: Claude `subagent-shell: true`, `subagent-shell-verified-state: VERIFIED-DOCS` + Kommentar mit URL und Datum. NICHT `VERIFIED-RUNTIME` setzen (`scripts/lib/provider_transform.py:919` `_SHELL_VERIFIED_STATE`, `:922-933` würden den Grant aktivieren → Render-Änderung). Erwartung: Render-Output byte-identisch.
- `:209-214` OpenCode: PARTIAL dokumentieren (Kommentar).
- `:280-283` Gemini: `runtime_gate` je Surface (Antigravity: hook; CLI: none/advisory) — nur nach OF-1. Datenmodell: additiver Key `runtime-gate-by-surface` (Map Surface→Wert), Konsumenten fallen ohne Key auf `runtime_gate` zurück. Rev 3.7: Wert `runtime-gate-by-surface: {antigravity: hook (UNVERIFIED), gemini-cli: advisory}` wird in Task 24 umgesetzt; bekannte Lücke: Konsumenten sehen unter `gemini-cli` weiterhin die Hook-Stufe (Folgeticket).
- `--validate`: je Provider eine Zeile `<Provider>: <runtime_gate> (<state>)`; Ort der bestehenden Enforcement-Ausgabe per S-C1 (Grep „enforcement“) ermitteln.

### IC-1413 OpenCode-SDK-Pin
- Paketname UNVERIFIED (Review M8): Der Issue-Body (#1413) nennt `@opencode/plugin` (npm `latest 2.4.3`); die offizielle OpenCode-v2-Doku (https://opencode.ai/v2/docs/build/plugins/, https://opencode.ai/v2/docs/build/plugins/migrate-v1, Stand 2026-11-30) importiert laut Review aus `@opencode-ai/plugin/v2` und installiert für die Beta `@opencode-ai/plugin@next`; nur ein Drittanbieter-Tutorial nennt `@opencode/plugin`. Bis S-O1 den Namen gegen npm-Registry UND offizielle Doku (Quell-URL + Abrufdatum ins Ergebnis) belegt, wird KEIN Paketname in Specs/Code geschrieben; Subpfad (`/v2`) und Versionsbereich werden aus dem Beleg abgeleitet.
- Generator für `.opencode/package.json` per S-O1 suchen. Nicht gefunden → KEIN Generator-Fix; Specs (`docs/specs/2026-09-13-opencode-runtime-gate-design.md:665`, `...-system-design.md:399`) erhalten den belegten Namen samt Beleg-URL, Hinweis im Issue. Gefunden → belegter Name/Version oder Dependency droppen (Plugin-JS importiert nichts).
- ADR-C: Evaluierung `config/ai-providers.yaml:274` `surface-version: "v1"`; Flip nur nach OF-9.

### IC-1414 OpenCode Background-Subagents
- `config/provider-capabilities.yaml`: neues Flag `subagent-background: always | never` (Default `never` = bisheriges Verhalten; OpenCode ≥ v2.3 setzt `always`).
- `config/delegation-syntax.yaml:83` (`parallel_pattern`) und `:55-59`: OpenCode-Block ohne „BARRIER automatisch“; stattdessen „Reports abwarten“.
- `agents/1-generic/orchestrator.md:241, 283`: Sync-Call-Absatz bedingt auf Flag (Template-Mechanik wie bestehende Capability-Switches, kein Provider-Name). Abgrenzung #1176: nicht ändern.
- Text-Fix erst NACH S-O2.
- Rev 3.7: Der #1414-Wortlaut (Änderung am Template-Text von `agents/1-generic/orchestrator.md`) macht den Versions-Bump von `orchestrator.md` auf 8.12.6 notwendig (User-Entscheidung 2026-12-02); Ausführung in Wave 3 vor dem einmaligen Rebaseline (Delta siehe Rebaseline-Plan).

### IC-1415 Containment-Zusatzwurzeln
Security-Contract (Review M6; Convention boundary, keine Security boundary):
- Definitionen: **System-Temp** = Menge {`/tmp`, `/var/tmp`, `$TMPDIR` (realpath)}, jeweils nur UNTERHALB der Wurzel (die Wurzel selbst nie erlaubt). Der Prefix-Vergleich erfolgt komponentenweise (Pfad == Wurzel ODER Pfad beginnt mit `<Wurzel>/`), nie per String-Präfix.
- `hooks/1-generic/repo-containment-impl.sh:572-631` (Config `:572-605`, Verdikt `:610-631`): zusätzliche erlaubte Wurzeln: (a) `scratchpad_dir` aus dem Hook-Payload (Claude ≥ 2.1.257; vom Harness, nicht vom Agenten kontrolliert); muss nach `realpath` unter System-Temp liegen und darf weder `/`, noch `$HOME`, noch eine System-Temp-Wurzel selbst sein. (b) `permissions.additionalDirectories` NUR aus nicht vom Agenten beschreibbaren Quellen: erlaubt sind User-Level- und Managed-Settings außerhalb der Projektwurzel, außerhalb von System-Temp/Scratchpad-Bereich und außerhalb jeder `additionalDirectories`-Zusatzwurzel (Amendement 2026-12-18/#1593); repo-lokale `.claude/settings.json` und `.claude/settings.local.json` sind KEINE Quelle (Selbst-Erweiterungs-Schutz). Für (b) gilt dieselbe Bereichsbeschränkung wie für (a) (unter System-Temp, nie `/`/`$HOME`/Wurzel selbst). Konfigurierbare Quellenliste: Key `repo_containment.extra-roots-sources` (kein Providername im Code).
- Abgrenzung zu `repo_containment.tmp-sink.system-temp-exception` (`.meta-config/project.yaml:395-400`, `temp-root: /var/tmp`; Auswertung laut Review in `scripts/lib/hook_containment_path.py:118-139` und `hook_containment_config.py:240-251/315-318`, im Plan-Task 0 gegen den Code zu bestätigen): Diese Ausnahme ist KEINE Schreibwurzel des Hooks, sondern nur die Konvention für `pytest --basetemp` (Ort des Temp-Sinks unter System-Temp). Es gibt daher keine Union-Semantik: die neuen Zusatzwurzeln (Scratchpad, `additionalDirectories`) sind der einzige zusätzliche Hook-Erlaubnispfad; `system-temp-exception` bleibt unverändert und wird weder erweitert noch ausgewertet. AC-1415-3 testet Pfade außerhalb der Zusatzwurzeln.
- Wirkung der Ausnahme (ehrlich, getrennt vom Escape): (1) Die neue Zusatzwurzel erlaubt dem Agenten legitimes Schreiben (Hook-Verdikt) NUR in System-Temp-Unterverzeichnisse; das erweitert die Schreibfläche außerhalb des Repos, ist aber auf System-Temp begrenzt (kein `$HOME`, kein `/`). (2) Davon unabhängig ist der Bash-Indirektions-Escape (Variablen-/Indirektionsziele, `eval`, `bash -c`, `xargs`; Tokenizer-Grenze, `.claude/rules/repo-containment.md`): er ist bereits heute NICHT auf System-Temp begrenzt und wird durch diese Ausnahme weder vergrößert noch verkleinert. Ein Escape-Schutz entsteht durch die Ausnahme nicht.
- Quellenliste hart eingeschränkt (n2; Amendement 2026-12-18/#1593): `repo_containment.extra-roots-sources` darf nur Quellen enthalten, die nicht durch containment-konforme Schreibzugriffe erreichbar sind — außerhalb der Projektwurzel (inkl. tmp-sink), außerhalb von System-Temp (`/tmp`, `/var/tmp`, `$TMPDIR`, deckt Scratchpad und Zusatzwurzeln ab) und außerhalb jeder `additionalDirectories`-Zusatzwurzel aus den gelisteten Quellen (Selbst-Erweiterung); `~`-Expansion + `realpath`, komponentenweiser Vergleich. Der Config-Validator lehnt Verstöße ab (Exit ≠ 0). Der Hook ignoriert einen solchen Quelleneintrag, schreibt eine Warnung auf stderr und blockt nur Writes in dessen Verzeichnisse (rc=2); es gibt KEIN Exit 2 für alle Writes. Die Quellenliste liegt in `.meta-config/project.yaml` und ist damit selbst agent-beschreibbar → bekannte Grenze „Selbst-Deaktivierung des Guards“ (Convention boundary, nicht Security boundary). Formulierung (n3): User-Level- und Managed-Settings sind „nicht durch containment-konforme Schreibzugriffe erreichbar“; `~/.claude/settings.json` ist für den OS-User schreibbar, die Aussage gilt nur, solange Containment greift.
- Opt-out: `repo_containment.allow-harness-scratchpad` (Default `true`, OF-6) in `.meta-config/project.yaml` (Block `repo_containment:` ab `:388`; bestehender Block `system-temp-exception` `:395-400` bleibt unverändert) + `config/project-config.schema.json`. Einheitlicher Namespace: alle neuen Keys unter `repo_containment.*` (nicht `containment.*`).
- `.claude/rules/repo-containment.md` aktualisieren (Convention boundary bleibt).
- Zeilen-Pin: `tests/test_hook_mod_gates.py:49` pinnt `repo-containment-impl.sh:335`; Änderungen oberhalb 335 brechen den Test → #1376 (Wave 0) macht den Pin robust (Pattern statt Zeilennummer) VOR #1415. Zusätzlich `:44` (`auto-github-release.sh:48`).

### IC-1416 Antigravity-/Gemini-Detail
- 9a: nur Doku in `config/provider-capabilities.yaml:285-287` („permissions: global/UI only“ + URL); Sync schreibt nie nach `~/.gemini/antigravity-cli/`.
- 9b: `scripts/lib/mcp_provider_config.py` (`gemini-settings`-Format-Doku `:229-238`; Writer ist generisch `_json_key_writer("mcpServers")` `:1003`): kein `type`-Feld für stdio. Umsetzung ohne Providernamen-Zweig über ein Format-Flag im Format-Eintrag des Providers (`config/ai-providers.yaml`, MCP-Format-Block): `mcp-entry.omit-type: true`; Default `false` (unverändert). Remote `url`/`httpUrl`/`serverUrl` je Format per Format-Eintrag. Rev 3.7: `mcp-entry.omit-type: true` wird im Gemini-MCP-Config-Block (`gemini-settings`) gesetzt und in `discovery.mcp-config` explizit auf `false` gestellt (Shallow-Merge-Leak-Guard: das Antigravity-MCP-Dokument darf `omit-type: true` nicht erben).
- 9c (rev 3.7: ZURÜCKGESTELLT, Option C): Gemini `skills_dir` bleibt unverändert (`config/ai-providers.yaml:185/:228` nicht ändern; keine `skills_discovery_dirs`-Änderung, kein `retired_skills_dirs`, kein `{{SKILLS_DIR}}`-Umbau). Begründung siehe Errata rev 3.7 (Codex-Kollision und Guard-Tests, 4 von 23 SKILL.md-Bodies je Provider verschieden, Gemini CLI liest `.agents/skills` vor `.gemini/skills`, latente Kollision Profil `antigravity`). Folgeticket (Option A: providerneutrale Bodies oder Konflikt-Gate); Option B verworfen. Pfad-Teil des Profils `antigravity` (IC-1411) bleibt davon getrennt zu prüfen (kein Skills-Pfadwechsel in dieser Welle).
- 9e (rev 3.7: NUR Profil `gemini-cli`): CLI-`tool-name-map` (`:248-258`; `TodoWrite → write_todos`), CLI-Tool-Allowlist und Body-Note `null` (keine `define_subagent`-Note) werden ausschließlich im Profil-Override `surface-profiles.gemini-cli` gesetzt; unmapped Namen nicht durchreichen; `--validate` schlägt bei unmapped fehl (nur Profil `gemini-cli`). Default-Profil byte-identisch (OF-1 = B): Delta 0 Keys. Antigravity-Allowlist offen mangels Evidenz [LIVE-OFFEN], #860 (AG-Namen UNVERIFIED). Gemeinsames Arbeitspaket „Gemini-Tool-Vokabular“ mit IC-1395/IC-1171 (gleiche Dateien, ein Owner).
- 9f: `hooks/1-generic/antigravity-json-adapter.sh` Header: aktuelle Decision-Liste (`allow, auto_approve, deny, ask, force_ask, deny_unless_prior_grant`) + Datum; Adapter-Verhalten unverändert (Exit 2 → `{"decision":"deny"}`, Exit 0 → leer).

### IC-1417 Codex/Mammouth
- `config/ai-providers.yaml:643-644` (Mammouth): `has_hooks: false` / `hooks_dir` entfernen, falls S-M1 keinen Pfad belegt; sonst Annotation „UNVERIFIED, nothing deployed“ plus `hooks_unmirrored_reason`.
- `:754-755` (Codex) und `config/provider-capabilities.yaml:547-553`: Kommentar auffrischen (URL, Datum, aktuelle Event-Liste, Flag `hooks` statt deprecated `codex_hooks`); `hooks: false` bleibt. Kein Codex-Adapter in dieser Welle.
- `scripts/lib/providers.py:1099-1108` (`provider_hooks_supported`): unverändert; neuer Konsistenz-Test: jeder Provider mit `has_hooks: true` hat `hook_protocol` ODER `hooks_unmirrored_reason`.

### IC-1411 Gemini-Surface-Profile (OF-1 = B; Basis für IC-1395/IC-1171)
- Code-Befund (geprüft): Gemini-Provider-Block `config/ai-providers.yaml` (`bash_tool_name: code_execution` `:218`, `agent-transform.tool-name-map` mit `Bash: run_command` `:260-264`, `tools-format: filter` `:257`); `config/provider-tools.yaml:145-154` `terminal_tool.Gemini: code_execution`; Capabilities `config/provider-capabilities.yaml:286` `native_agent_tools: [define_subagent, send_message, invoke_subagent]`. Heute drei verschiedene Schreibweisen für Bash (Mischzustand).
- Neuer, additiver Config-Key `surface-profiles` im Gemini-Block von `config/ai-providers.yaml`: Map `gemini-cli` / `antigravity` → Overrides für `bash_tool_name`, `terminal_tool`, `agent-transform.tool-name-map`, `dispatch_tool`, Pfade (agents/skills/mcp; Pfad-Teil siehe IC-1416 9c). Auswahl-Key: `provider-options.Gemini.surface-profile` (Projekt-Config, Schema-Eintrag in `config/project-config.schema.json`; Enum `gemini-cli | antigravity`). Fehlt der Key → bisheriges Verhalten (Default unverändert, Byte-Identität); unbekannter Wert → Sync-Fehler (kein stilles Fallback). Auflösung in einer Stelle (Provider-agnostisch, Muster wie `providers.py:resolve_frontmatter_strip_fields`), KEIN `if provider == ...`.
- Vorrang und „unset“ (N3-1): Auflösungsreihenfolge je Wert = Profil-Override (`surface-profiles.<profil>`) > Provider-Datei (`provider-tools.yaml` `terminal_tool`, `provider-capabilities.yaml` `dispatch_tool`/Capabilities) > Provider-Block-Default (`ai-providers.yaml` `bash_tool_name`). Ein Profil entfernt einen provider-weit gesetzten Wert nur durch explizites `null` (z.B. `dispatch_tool: null` im Profil `gemini-cli`); ein fehlender Profil-Key bedeutet „erbt“. Die aufgelöste Sicht liefert EINE Funktion (`scripts/lib/providers.py:resolve_surface_profile_view(provider, config, provider_config, tools_config, capabilities) -> dict`; generischer Name ohne Providername, liest `surface-profiles` jedes Providers; Plan-Task 0 prüft Namenskonventionen); alle Konsumenten (Transform, `viz`, Tests, `--validate`) lesen NUR diese Sicht.
- `agent-discovery` (N3-3): bestehender Bool-Key im Gemini-Block von `config/ai-providers.yaml` (`:153-173`, Default `false` = CLI-Pfade `.gemini/*`; `true` = `.agents/agents/*.md` + `.agents/mcp_config.json`, Format `antigravity-mcp-json`). Das Profil `antigravity` setzt `agent-discovery: true`, das Profil `gemini-cli` `false`; ohne Profil gilt der Block-Wert unverändert.
- Byte-Identität (N3-4): Vergleichsstand „Default-Output unverändert“ = Output direkt VOR dem jeweiligen Task, nicht vor der Welle (#1418 in Wave 1 und #1395 in Wave 2 ändern den Gemini-Default legitim). #1411/#1171 erzeugen KEIN zusätzliches Delta gegenüber diesem Stand.
- `--validate`: Profil-Konsistenz je Profil (siehe IC-1171 AC).
- Rev 3.7: Die Versionsanhebung `orchestrator.md` auf 8.12.6 (Folge des #1414-Wortlauts, User-Entscheidung 2026-12-02) erfolgt in Wave 3 vor dem Rebaseline; sie erzeugt kein Profil-Delta, aber im Rebaseline die orchestrator.md-Render-Keys aller Provider.

### IC-1395 Gemini-Dispatch-Tool im gerenderten Orchestrator (P1; OF-7 mitgenommen; rev 3.6: Option A, Scope auf Profil `antigravity` reduziert)
- Entscheidung rev 3.6 (Option A, 2026-12-01; Spike S-G2): Profil `gemini-cli` erhält KEIN Dispatch-Tool in `tools:` (Gemini CLI verbietet Agent-zu-Agent-Aufrufe, `local-executor.ts:206-210`; Orchestrator dispatcht dort als Main-Session). `--validate` gibt für `gemini-cli` den rein informativen Hinweis „Main-Session dispatcht“ aus (kein Finding, keine Exit-Code-Änderung, nur wenn Profil `gemini-cli` gewählt ist). Die Injektion (`native-dispatch-tool: inject`, siehe unten) wirkt NUR für das Profil `antigravity` und NICHT für das Default-Profil. Die nachfolgenden Beschreibungen sind in diesem Sinn zu lesen; wo sie Gemini allgemein nennen, gilt: nur Profil `antigravity`.
- Code-Befund (geprüft): `.gemini/agents/orchestrator.md` trägt `tools: [TodoWrite, view_file, replace_file_content, send_message]` ohne Dispatch-Tool, obwohl der Prompt `invoke_subagent` nutzt (`config/delegation-syntax.yaml:88-119`, „verified runtime API“ #674). Ursachen: (1) `scripts/lib/provider_transform.py:_apply_agent_transform` (`:745-752`, `:779-788`) fügt `native_agent_tools` nur ein, wenn `_emit_dispatch` (Spec-Key `subagents-allowlist` UND Capability `subagent_allowlist_required`, nur Kimi) gilt; (2) `config/provider-tools.yaml:52-57` (`gemini-silent: Agent` „Gemini has no subagent dispatch tool“) widerspricht `subagent_dispatch: true`; (3) `scripts/lib/consistency/fanout_contracts.py:239` prüft nur `tool-mediated`/`swarm`, nicht `native-batch` (Gemini `fanout_mechanism: native-batch`, `provider-capabilities.yaml:294`).
- `config/provider-capabilities.yaml` (Gemini-Block): Nutzung des bereits für OpenCode vorhandenen Capability-Keys `dispatch_tool` (`:219`; bisher nur Datenkey, im Code nicht ausgewertet — im Plan-Task 0 per Grep bestätigen) mit Wert `"invoke_subagent"` (nur im `surface-profiles.antigravity`-Override, UNVERIFIED/[LIVE-OFFEN] bis #860; NICHT im provider-weiten Default-Wert, damit das Default-Profil unverändert bleibt) und `dispatch_signature_verified_state`. Profil `gemini-cli`: `dispatch_tool: null` (explizites `null` gemäß N3-1; Name `invoke_agent` aus S-G2 wird nur als Kommentar mit Quelle/Datum dokumentiert, NICHT injiziert) + `--validate`-Hinweis „Main-Session dispatcht“ (informativ).
- `config/ai-providers.yaml` Gemini `agent-transform`: neuer Spec-Key `native-dispatch-tool: inject` (entkoppelt von `subagents-allowlist`); `scripts/lib/provider_transform.py:_apply_agent_transform` fügt für die Primärrolle (`role == _primary_role`) den Wert der aufgelösten Capability `dispatch_tool` in die gemappte Tool-Liste ein (via `_with_native_tools`, `:117-131`: Reihenfolge erhalten, Duplikate verworfen). Der Spec-Key `native-dispatch-tool: inject` wird ausschließlich im Profil-Override `surface-profiles.antigravity` gesetzt (nicht im Provider-Block-Default, nicht im Profil `gemini-cli`). Gate: Spec-Key + aufgelöstes `dispatch_tool`, kein Providername. Ohne Spec-Key (Default-Profil, `gemini-cli`, Claude/OpenCode/Kimi): Output byte-identisch bzw. ohne Injektion.
- `config/provider-tools.yaml:37-57`: `invoke_subagent` in die Gemini-Whitelist aufnehmen (wie `send_message`, `:50`); Kommentar `:54-55` korrigieren („Gemini has no subagent dispatch tool“ gilt nur für das Claude-Template-Token `Agent`, nicht für die Runtime).
- `scripts/lib/consistency/fanout_contracts.py` (neue Regel `fanout.dispatch-tool-missing`, ergänzt `:238-248`; Severity ERROR wie das Nachbar-Finding `fanout.tool-surface-missing`): Die Regel greift AUSSCHLIESSLICH für Provider bzw. aufgelöste Profile, deren `agent-transform` den Spec-Key `native-dispatch-tool: inject` setzt (in der echten Config nur Gemini-Profil `antigravity`; nicht Default-Profil, nicht `gemini-cli`). Für diese gilt: `dispatch_tool` ist nicht-leer, ist in `native_agent_tools` enthalten UND in der Tool-Whitelist des Providers (`provider-tools.yaml`); sonst Finding mit Provider, fehlendem/abweichendem Key. KEIN neues Finding und keine Datenänderung für Claude, Codex, Kimi, das Gemini-Default-Profil und das Profil `gemini-cli` (setzen den Spec-Key nicht; Byte-Identität AC-1395-3). Das Prädikat „Dispatch-Tool“ ist damit definiert als der Wert des Capability-Keys `dispatch_tool`, nicht „irgendein Eintrag von `native_agent_tools`“.
- Abgrenzung: Body-Note `define_subagent` (Bootstrap) bleibt unverändert; `invoke_subagent` ist das Dispatch-Tool danach (`delegation-syntax.yaml:100-107`) — gültig nur für Antigravity.
- Hinweis `gemini-cli` (rev 3.6): `--validate` (Ausgabestelle im Plan-Task 0 per Grep der bestehenden Info-/Hinweis-Ausgabe festlegen) gibt je gewähltem Profil `gemini-cli` genau den Hinweis „Main-Session dispatcht“ aus; Hinweis ist kein Finding (kein ERROR/WARNING, Exit-Code unverändert).

### IC-1171 Gemini Bash-/Terminal-Vokabular (OF-8: CLI + Antigravity)
- Code-Befund (geprüft): `tests/test_gemini_tool_vocabulary_consistency.py:26-37` pinnt `bash_tool_name == terminal_tool == tool-name-map["Bash"]` als `xfail(strict=True)` („#1171 pending #1160“); zweiter Test (`:40-55`) ist datengetrieben. Konsumenten: `scripts/lib/viz.py:689-712` (`_get_terminal_tool`, liest `terminal_tool` aus `provider-tools.yaml`, Fallback `bash_tool_name`), `scripts/lib/config_audit_providers.py:83`, `scripts/lib/consistency/hook_known_tool_names.py:37`.
- Profil-Werte (in `surface-profiles`, IC-1411): `gemini-cli`: Bash = `run_shell_command` (Quelle: `google-gemini/gemini-cli` `packages/core/src/tools/tool-names.ts`, main, Stand 2026-11-30, nicht auf installierte Version gepinnt → Retrieval-Datum im Kommentar); `antigravity`: Bash = `run_command` (Antigravity-Doku-Beispiel, https://antigravity.google/docs/tools; UNVERIFIED live, #860). Je Profil muss `bash_tool_name == terminal_tool == tool-name-map["Bash"]` gelten. `code_execution` ist in keiner der beiden Quellen als Shell-Tool belegt → bleibt nur im Default-Profil (unverändert).
- Default-Profil (Key fehlt): Werte unverändert (`code_execution` / `code_execution` / `run_command`); der bestehende `xfail(strict=True)`-Test bleibt für das Default-Profil bestehen (Grund aktualisiert auf „Default-Profil, Flip nach #860“); für die expliziten Profile entsteht ein parametrisierter, nicht-xfail-Test.
- `scripts/lib/viz.py:_get_terminal_tool(provider: str, agent_meta_root: Path | None = None, config: dict | None = None) -> str | None` (`:689`; neuer optionaler Parameter `config` = Projekt-Config für `provider-options.<P>.surface-profile`; ohne `config` bisheriges Verhalten). Einziger Aufrufer: `viz.py:inject_viz_prompt_block` (`:754`, `terminal_tool = _get_terminal_tool(provider, agent_meta_root)`); dessen Signatur (`:740-741`) erhält ebenfalls `config: dict | None = None`, und die Aufrufer von `inject_viz_prompt_block` im Sync-Pfad reichen `config` durch (Plan-Task 0: Aufrufer per Grep auflisten). Die Funktion nutzt die aufgelöste Sicht aus IC-1411 (Profil > Provider-Datei > Block-Default). Fehlerpfad: Profil unbekannt → Fehler wie IC-1411.
- Aufgelöste Guards: `hook_known_tool_names.py` (`_CAPABILITY_TOOL_KEYS`) kennt beide Profil-Namen als gültig (Plan-Task 0: Test).

### IC-1420 Hygiene (13a, 13b)
- 13a `scripts/lib/hooks.py:_hook_settings_command` (`:173`, Generator `:186-190`) und Parser-Regex (`:166-170`): Output `AM_PROJECT_DIR="${CLAUDE_PROJECT_DIR}" bash "${CLAUDE_PROJECT_DIR}"/.claude/hooks/<x>.sh`; Parser akzeptiert Legacy (unquoted) UND quoted/exec-Form → kein Duplikat bei Re-Sync. Betroffen: gerenderte `.claude/settings.json` (`:21, 30, 39, 48, 56`).
- 13b `scripts/lib/gitignore.py:285-297` (`gitignore.keep`, #746): sobald ein Agent `memory: project` nutzt, wird `.claude/agent-memory/` automatisch in `keep` aufgenommen (Provider-Level-Default-Key). Projekte ohne `memory: project`: `.gitignore`-Block unverändert. `.meta-config/project.yaml:284-285` ggf. angepasst (nach #1415 serialisieren).

### IC-Wave0
- #1376: `tests/test_hook_mod_gates.py:44, :49` Zeilen-Pins → Pattern-basierte Assertion (kein Zeilen-Literal).
- #1375 (Option A, rev 3.5): `_FIXTURE_TREES` bleibt als Literal in `tests/test_opencode_v2_surface.py` (Tooling-Format unverändert: `scripts/lib/rebaseline.py:360`, `scripts/lib/rebaseline_pipeline.py:230-235`, `tests/test_rebaseline_helper.py:351/596/616`). NEU: Konsistenztest vergleicht die 3 Digests (ac01-baseline, slimming-golden, compact-golden) mit dem berechneten Baum-Digest (`_fixture_tree_sha256`); Fehlerpfad: Mismatch → klare Meldung mit Verweis auf `scripts/rebaseline.py`. KEINE Ableitung aus `hashes.json` (zirkulär: `hashes.json` ist Teil des ac01-Baum-Digests).
- #1353: `scripts/lib/rebaseline_pipeline.py:459 _changed_keys` Bugfix (CLI-Flag `--expect-key` in `scripts/rebaseline.py:36`); Test `tests/test_rebaseline_helper.py`; `--expect-key`-Gate darf nicht mehr rc=3 fälschlich liefern.

---

## Datenfluss

1. **Render-Pipeline (#1418, #1416, #1411, #1417)**: Template-Frontmatter (`agents/1-generic/*.md`) → `build_frontmatter` (Merge + Platzhalter) → `provider_transform.py` (`agent-transform.strip-fields`; `validate-allowed-keys` nur im Check) → Serialisierung + Provenance-Kommentar → `.gemini/agents/*.md` | `.claude/agents/*.md` | `.opencode/agents/*.md` → `.meta-config/generated-file-hashes.json` (Drift-Erkennung) → `--validate` (Allowlist-Check, Tool-Name-Check, Enforcement-Status-Zeile).
2. **Provenance-Lesepfad**: gerenderte Datei → `agent_sync._agent_has_provenance` (Frontmatter ODER Kommentar; kein Reihenfolgewechsel) → Quell-Template-Zuordnung → Drift-Entscheidung.
3. **Hook-Pipeline (#1410, #1415, #1420 13a)**: Claude Harness → Hook-stdin-JSON (`tool_response`, `scratchpad_dir`, `agent_id`) → Hook-Script → Exit 0/2 bzw. JSON-Verdikt; `scripts/lib/hooks.py` erzeugt `.claude/settings.json`-Commands (quoted).
4. **Exporter (#1409)**: Rollen-Templates + Meta → `_render_skill_md` → `<out>/roles/agent-meta-<role>/SKILL.md` + `manifest`; keine Persistenz außerhalb `--output`.
5. **Test/Rebaseline (Wave 0 → Wave 3)**: Wave 0 stabilisiert Pins; Waves 1/2 ändern Renders; Wave 3 führt einmaliges Rebaseline aus (siehe Rebaseline-Plan).
6. **Persistenz**: `.meta-config/generated-file-hashes.json`, `.meta-config/rebaseline-log.jsonl` (Append), `tests/fixtures/ac01-baseline/hashes.json`, ADR-Dateien unter `docs/adr/`.

### Wellen- und Datei-Ownership
- **Wave 0 (seriell)**: #1376, #1375, #1353 (nach OF-3). Dateien: `tests/test_hook_mod_gates.py`, `tests/test_opencode_v2_surface.py`, `tests/fixtures/ac01-baseline/hashes.json`, `scripts/lib/rebaseline_pipeline.py` (`_changed_keys` `:459`), `scripts/rebaseline.py` (nur CLI), `tests/test_rebaseline_helper.py`.
- **Wave 1 (parallel, disjunkte Dateien)**:
  - Dev A (Prio 1): #1418; Owner `config/ai-providers.yaml` in Wave 1 (zusätzlich #1417, #1416-Config).
  - Dev B: #1409 (`scripts/hermes_export.py`, `tests/test_hermes_export.py`).
  - Dev C: #1410 (Hook-Scripts + Hook-Tests inkl. `test_hook_smoke_optin.py`).
  - Dev D: #1415 (nach Wave 0; `.meta-config/project.yaml` Block `repo_containment:` ab `:388` mit Dev E abstimmen).
  - Dev E: #1420 13a/13b (`scripts/lib/hooks.py`, `gitignore.py`, `.gitignore`; `project.yaml:284` nach Dev D).
  - Dev F: Owner `config/provider-capabilities.yaml`: #1412 Claude/OpenCode-Teil, #1417-Kommentar; keine weiteren Owner dieser Datei.
  - Dev G: #1413 (Spec-Korrektur, S-O1).
- **Wave 2 (seriell, nach Spikes/Entscheidungen)**: #1414 (nach S-O2), #1256 Kommentar + S-O4; Arbeitspaket „Gemini-Profile + Tool-Vokabular“ (Dev A als Owner von `config/ai-providers.yaml`, `provider_transform.py`; nach #1418 aus Wave 1): #1411 (IC-1411) → #1395 (IC-1395) → #1171 (IC-1171) → #1416 9b/9c/9e → #1412 Gemini-Teil. Zusätzliche Dateien: `config/provider-tools.yaml`, `config/provider-capabilities.yaml` (Dev F vorher fertig; Übergabe), `scripts/lib/consistency/fanout_contracts.py`, `scripts/lib/viz.py`, `tests/test_gemini_tool_vocabulary_consistency.py` und neue Tests. Reihenfolge-Begründung: Profil-Modell vor Dispatch-/Vokabular-Werten; #1418 (Frontmatter-Strip) im Gemini-Block vorher abgeschlossen, damit kein Merge-Konflikt im selben YAML-Block entsteht.
- **Wave 3 (seriell, ein Owner)**: einmaliges Rebaseline + `python3 scripts/sync.py --validate`.
- Reihenfolge-Kopplungen: #1418 (nur Gemini) ist von #1413/#1414 entkoppelt (OpenCode ausgegliedert, OF-10 = B); #1418 hängt für das Profil-Modell an OF-1, nicht für den Frontmatter-Fix; Entry-File-Budget (`tests/test_context_budgets.py`, #1354 mit 1 Byte Reserve) vor Wave 2 prüfen.

---

## Acceptance Criteria (nummeriert, testbar)

Format Given/When/Then, verkürzt; „IC“ = Interface Contract. Live-AC sind mit [LIVE-OFFEN] markiert: nicht merge-blockierend, Verifikation nach Entsperrung von #860 bzw. durch Spike.

### #1418 (IC-1418)
- AC-1418-1: Given Sync mit dem Gemini-Default-Render (`.gemini/agents`), When Render, Then jede gerenderte `.gemini/agents/*.md` (Anzahl aus dem aktiven Rollen-Set abgeleitet, nicht hart 58) enthält im Frontmatter ausschließlich Keys aus `validate-allowed-keys` (Test iteriert alle Dateien).
- AC-1418-2: Given Claude- und OpenCode-Provider, Then deren Render ist byte-identisch zum Stand vor der Änderung (Golden-Vergleich; Claude/OpenCode-Allowlist ausgegliedert, OF-10).
- AC-1418-3: Given alle gerenderten Gemini-Agenten, When `agent_sync._agent_has_provenance`/`_agent_provenance_is_external_skill` und alle weiteren Leser von `version`/`generated-from` laufen, Then Quell-Template für jede Datei erkannt (Kommentarpfad); Legacy-Frontmatter-Pfad weiterhin lesbar (Test mit Legacy-Fixture); Version-Bump-Enforcement unverändert grün.
- AC-1418-4: Given eine gerenderte Gemini-Datei mit Fremd-Key, When `--validate`, Then Exit ≠ 0 und Finding `foreign-frontmatter-key`.
- AC-1418-5: Given Provider ohne `validate-allowed-keys`, Then kein neues Finding und Output byte-identisch (Golden-Vergleich).
- Evidenz-Notiz (kein AC, Plan-Ledger-Eintrag): `claude --debug` (lokal, Claude 2.1.332) zeigt für den unveränderten Claude-Render weiter den Hinweis „does not recognize or apply“ (Ist-Zustand, Folgeticket OF-10).
- AC-1418-6 [LIVE-OFFEN]: nach #860: `gemini` lädt mindestens einen generierten Agent ohne Validation-Error.
- AC-1418-7: Template-Quell-Frontmatter behält `version` (Test: Quelle unverändert).

### #1409 (IC-1409)
- AC-1409-1: `--help` und Doku nennen beide Install-Routen und `hermes skills trust`; Docs-Test greppt `external_dirs`.
- AC-1409-2: Test baut ein Pack und prüft `roles/agent-meta-*/SKILL.md` je Rolle.
- AC-1409-3: Jede SKILL.md parst mit `metadata.hermes.category == "agent-meta-roles"` und nicht-leerer `tags`-Liste, die die Rolle enthält.
- AC-1409-4: Bestehende Exporter-Tests grün (keine Modell-IDs, Verzeichnisname == `name`, `manifest` unverändert).
- AC-1409-5: Falls eine Description-Cap-Konstante existiert, enthält die Zeile davor einen `https://`-Quell-URL-Kommentar (Test grept die Konstante und den Kommentar); existiert keine Konstante, ist der Test trivial grün.

### #1410 (IC-1410)
- AC-1410-1: Given String-`tool_response` (Fehler), When PostToolUse-Hook, Then kein Lifecycle-Task, kein Sync.
- AC-1410-2: Given `tool_response.interrupted=true`, Then kein Task/Sync.
- AC-1410-3: Given erfolgreiches Bash-Payload (`git push --tags`, Objekt-`tool_response`), Then Task entsteht.
- AC-1410-4: `grep -rn tool_result hooks/1-generic/*.sh` ohne Treffer außerhalb eines dokumentierten Legacy-Zweigs.
- AC-1410-5: Mindestens ein Test-Payload 1:1 aus den Hooks-Docs.
- AC-1410-6: `tests/test_hook_smoke_optin.py:69-70` pinnt nicht mehr `tool_result.exit_code`.

### #1412 (IC-1412)
- AC-1412-1: Claude-Capability-Eintrag nennt Docs-URL und Abrufdatum im Kommentar; `subagent-shell: true`, `VERIFIED-DOCS`.
- AC-1412-2: Given Sync vor/nach Änderung, Then Claude-Render byte-identisch (Hash-Vergleich ohne Rebaseline-Delta aus diesem Issue).
- AC-1412-3: Gemini-Capability-Daten unterscheiden Antigravity und CLI (Test); nach OF-1.
- AC-1412-4: `--validate` listet eine Enforcement-Zeile je Provider und bleibt grün.
- AC-1412-5 [LIVE-OFFEN]: Probe-Hook im Subagent schreibt `agent_id`/`agent_type` in `.tmp/`-Log (nicht leer); `orchestrator-guard`/`repo-containment` blocken Subagent-Bash-Write außerhalb des Repos (Exit 2).

### #1413 (IC-1413)
- AC-1413-1 (UNVERIFIED bis S-O1): Specs (`...runtime-gate-design.md:665`, `...system-design.md:399`) nennen den durch S-O1 belegten Paketnamen samt Quell-URL und Abrufdatum (Registry + offizielle v2-Doku; Widerspruch `@opencode/plugin` vs. `@opencode-ai/plugin/v2` ist im S-O1-Ergebnis aufgelöst).
- AC-1413-2: Ergebnis S-O1 dokumentiert: Generator gefunden (dann: generiertes `package.json` trägt den belegten Namen, Offline-Fixture-Test) ODER nicht gefunden (dann Issue-Kommentar, kein Code).
- AC-1413-3: ADR-C vorhanden mit Referenz auf `config/ai-providers.yaml:274`.
- AC-1413-4: Zeilenreferenzen in Audit-Notizen korrigiert (`:274` statt `:10/:161`).
- AC-1413-5 [LIVE-OFFEN]: Plugin lädt unter OpenCode v2.4.x (`opencode debug config`) ohne Fehler.

### #1414 (IC-1414)
- AC-1414-1: Generierte OpenCode-Orchestrator-Doku enthält weder „BARRIER automatisch“ noch „Antwort erst wenn alle fertig“ (grep-Test).
- AC-1414-2: Flag `subagent-background` steuert den Text; Provider-Agnostik-Test grün; Provider ohne Flag: Text unverändert.
- AC-1414-3: S-O2-Evidenzdatei zeigt unter v2.4.x: sofortige Session-ID, späterer Report; Orchestrator wartet auf beide vor Hand-back.
- AC-1414-4: `experimental.subagent_depth`-Konsistenztest (`scripts/lib/consistency/depth_coherence.py`) grün.
- AC-1414-5: `tests/test_context_budgets.py` grün (Reserve laut #1354 nicht negativ).

### #1415 (IC-1415)
- AC-1415-1: Write auf `<scratchpad_dir>/f` bei passendem Payload-`scratchpad_dir` unter System-Temp → rc=0.
- AC-1415-2: Gleicher Pfad ohne `scratchpad_dir` im Payload → rc=2.
- AC-1415-3: Pfad unter einem in User-Level-Settings gelisteten `additionalDirectories`-Eintrag (unter System-Temp) → rc=0; nicht gelisteter `/var/tmp`-Pfad außerhalb der Zusatzwurzeln → rc=2.
- AC-1415-4: `scratchpad_dir: "/"`, `$HOME`, eine System-Temp-Wurzel selbst oder Symlink-Escape → rc=2.
- AC-1415-5: Mit `repo_containment.allow-harness-scratchpad: false` → Scratchpad-Write rc=2.
- AC-1415-6: Bestehende Containment-Tests und `tests/test_hook_mod_gates.py` grün; `.claude/rules/repo-containment.md` aktualisiert.
- AC-1415-7 (Quellen-Einschränkung): Eintrag in repo-lokaler `.claude/settings.local.json` oder `.claude/settings.json` unter `permissions.additionalDirectories` erweitert die Wurzeln NICHT → Write dorthin rc=2.
- AC-1415-8 (Präfix): `scratchpad_dir=/tmp/claude-1001`, Ziel `/tmp/claude-1001-evil/x` → rc=2; Ziel `/tmp/claude-1001/x` → rc=0.
- AC-1415-9 (Redirect): Bash-Redirect `echo x > <scratchpad_dir>/f` → rc=0; `echo x > /tmp/other/f` → rc=2.
- AC-1415-11 (Quellenliste; Amendement 2026-12-18/#1593): `repo_containment.extra-roots-sources` mit (a) repo-lokalem Pfad (z.B. `.claude/settings.local.json`), (b) nach `~`-Expansion/`realpath` in System-Temp (`/tmp`, `/var/tmp`, `$TMPDIR`) auflösendem Pfad (auch via Symlink) oder (c) in einer `additionalDirectories`-Zusatzwurzel der gelisteten Quellen liegendem Pfad (Selbst-Erweiterung) → Config-Validierung schlägt fehl (Exit ≠ 0) mit Meldung zum Key `extra-roots-sources`; im Hook wird der Eintrag mit stderr-Warnung ignoriert und ein Write in dessen `additionalDirectories` → rc=2 (kein globales Exit 2). User-Level-/Managed-Quellen außerhalb Projekt und System-Temp bleiben gültig. `allow-harness-scratchpad: false` ändert die konservative System-Temp-Quellenablehnung nicht.
- AC-1415-10 (pytest-Smoke): Given `pytest --basetemp=<Pfad unter System-Temp gemäß `system-temp-exception`>` mit `allow-harness-scratchpad: false` und ohne `scratchpad_dir`, When ein repo-externer Test den Temp-Sink-Konventionspfad nutzt, Then verhält sich der Lauf wie vor der Änderung (bestehende Containment- und Temp-Pfad-Tests grün: `tests/test_repo_containment_hook.py`, tmp-sink-Tests). Der Test belegt NICHT, dass der Hook dort schreiben erlaubt (er tut es nicht, siehe Abgrenzung), sondern dass #1415 die pytest-`--basetemp`-Konvention nicht verändert.

### #1416 (IC-1416)
- AC-1416-1 [ZURÜCKGESTELLT, rev 3.7, kein Fehlschlag; nicht erfüllt in dieser Welle]: (ursprünglich) Skills landen in `.agents/skills/<name>/SKILL.md`, `.gemini/skills` via Managed-Index bereinigt (9c). Ersatzprüfung in dieser Welle: Gemini `skills_dir` unverändert, Output der Skills byte-identisch (Golden-Vergleich), Guard-Tests `test_path_collision_sweep_each_path_owned_by_one_provider` und `test_codex_cross_tool_skills_dir_is_codex_only` grün. Umsetzung im Folgeticket.
- AC-1416-2: `gemini-settings`-stdio-Einträge enthalten nur `command/args/env` (Golden-Test); remote nach Format (9b). Zusätzlich: `discovery.mcp-config` setzt `mcp-entry.omit-type` explizit `false` und erbt `true` nicht (Test: Antigravity-MCP-Dokument enthält `type` weiterhin wie vor der Änderung).
- AC-1416-3: Given Profil `gemini-cli`, Then ist jeder `tools:`-Eintrag in den gerenderten Agents in der CLI-Allowlist/`tool-name-map`, `define_subagent`-Note fehlt, und `--validate` schlägt bei unmapped Namen fehl (9e). Given Default-Profil, Then Output byte-identisch (Delta 0 Keys). Antigravity-Allowlist [LIVE-OFFEN] (#860), nicht Teil dieses AC.
- AC-1416-4: Capability-Daten sagen „permissions: global/UI only“ mit URL; Test: Sync schreibt nie unter `~/.gemini/antigravity-cli/` (9a).
- AC-1416-5: Adapter-Tests: Exit 2 → `{"decision":"deny"}`, Exit 0 → leere Ausgabe, nie `allow`/`auto_approve`; Header nennt Decision-Liste mit Datum (9f).
- AC-1416-6 [LIVE-OFFEN]: AG-Tool-Namen (`TodoWrite`, `send_message`, `invoke_subagent`) nach #860 verifiziert.

### #1417 (IC-1417)
- AC-1417-1: Codex-Capability-Kommentar nennt Docs-URL, Abrufdatum, aktuelle Event-Liste.
- AC-1417-2: Test: jeder Provider mit `has_hooks: true` hat `hook_protocol` oder `hooks_unmirrored_reason`.
- AC-1417-3: Sync für Mammouth legt kein `.mammouth/hooks` an.
- AC-1417-4: Claude-/Antigravity-Hook-Tests unverändert grün; `tests/test_antigravity_hooks_registration.py` grün.

### #1411 (OF-1 = B entschieden; ADR-B; IC-1411)
- AC-1411-0: Given `provider-options.Gemini.surface-profile` unbekannt, Then Sync-Fehler; Given Key fehlt, Then Output byte-identisch gegenüber dem Stand direkt vor dem Task #1411 (Golden-Vergleich; deckt AC-1411-6).
- AC-1411-1: Given explizites Profil `antigravity`, Then erzeugt Sync Agents/Skills/MCP an den Antigravity-Pfaden (`.agents/agents/*.md`, `.agents/skills`, `.agents/mcp_config.json`); Given explizites Profil `gemini-cli`, Then an den CLI-Pfaden (`.gemini/agents`, `.gemini/skills` (unverändert, 9c zurückgestellt, rev 3.7), `.gemini/settings.json`) (je ein Test).
- AC-1411-2: Mit `agent-discovery: true` (bestehender Key, IC-1411; auch durch Profil `antigravity` gesetzt) emittiert Sync `.agents/agents/*.md` + `.agents/mcp_config.json`; `--validate` grün.
- AC-1411-3: Capability-Kommentare verweisen auf #1411 statt #854.
- AC-1411-4: ADR-B enthält Doku-URLs + Abrufdatum.
- AC-1411-5: Keine Providername-Verzweigungen (Provider-agnostic-Test grün).
- AC-1411-6: Default-Output unverändert, solange OF-1 = Option B und keine #860-Probe (Golden-Vergleich).

### #1395 (IC-1395)
- AC-1395-1 [UNVERIFIED]: Given Profil `antigravity` (Fixture/Test-Config mit `surface-profile: antigravity`), When Render, Then enthält der gerenderte Orchestrator im `tools:`-Frontmatter `invoke_subagent` (Test liest gerenderte Datei; Primärrolle aus `primary-role`; Name als UNVERIFIED markiert bis #860, Quelle `delegation-syntax.yaml:100-107`).
- AC-1395-2: Given Nicht-Primärrollen (z.B. `developer`) im Profil `antigravity`, Then `invoke_subagent` NICHT in `tools:` (Test).
- AC-1395-3: Given Claude-, OpenCode-, Kimi-Render UND Gemini-Default-Profil (ohne `surface-profile`), Then byte-identisch zum Stand direkt vor dem Task (Golden-Vergleich; Spec-Key `native-dispatch-tool` nur im Profil `antigravity` gesetzt).
- AC-1395-4: Given Fixture-Provider (synthetische Capabilities/Provider-Config im Test, nicht Gemini), der `native-dispatch-tool: inject` setzt, When `dispatch_tool` fehlt, nicht in `native_agent_tools` steht oder nicht in der Whitelist steht, Then Finding `fanout.dispatch-tool-missing` mit Severity ERROR (Negativfall, je Bedingung ein Test); Given derselbe Fixture-Provider mit vollständigem `dispatch_tool`, Then kein Finding; Given Claude, Codex und Kimi aus der echten Config, Then KEIN neues Finding (Regressionstest über die Konsistenzprüfung).
- AC-1395-5: `provider-tools.yaml` Gemini-Whitelist enthält `invoke_subagent`; Sync meldet im Profil `antigravity` für den Orchestrator keine WARNING „unknown tool“; die Whitelist-Aufnahme erzeugt im Default-Profil kein Render-Delta (Test).
- AC-1395-6: Given Profil `gemini-cli`, When Render, Then enthält `tools:` des Orchestrators KEIN Dispatch-Tool (weder `invoke_agent` noch `invoke_subagent`; Test liest gerenderte Datei); When `--validate`, Then erscheint der Hinweis „Main-Session dispatcht“ (Test auf Ausgabe), ohne Finding und mit unverändertem Exit-Code (Test: Exit-Code gleich wie ohne Profil). Given Profil `antigravity`, Then Injektion gemäß AC-1395-1 mit UNVERIFIED-Markierung des Namens (Fixture-Test; Kommentar im Profil nennt Quelle und #860). Given Default-Profil, Then Output byte-identisch (AC-1395-3) und kein Hinweis.
- AC-1395-7 [LIVE-OFFEN]: nach #860: Orchestrator ruft `invoke_subagent` unter Antigravity erfolgreich auf (inkl. Klärung, ob Antigravity dieselbe Agent-zu-Agent-Sperre wie die Gemini CLI hat, S-AG3).

### #1171 (IC-1171)
- AC-1171-1: Given Profil `gemini-cli`, Then `bash_tool_name == terminal_tool == tool-name-map["Bash"]`, jeweils gelesen aus der AUFGELÖSTEN Sicht (IC-1411: Profil > Provider-Datei > Block-Default; parametrisierter Test über die Profile aus `surface-profiles`, kein Providername im Test).
- AC-1171-2 [AG-Teil, LIVE-OFFEN für die Namens-Wahrheit]: Given Profil `antigravity`, Then dieselbe Gleichheit gilt (`run_command`); Live-Verifikation des Namens nach #860, blockiert Merge nicht.
- AC-1171-3: Given Default-Profil (Key fehlt), Then Werte und Render byte-identisch gegenüber dem Stand direkt vor diesem Task (N3-4); der `xfail(strict=True)`-Test für das Default-Profil bleibt und schlägt weiter wie erwartet fehl (Test grün durch xfail).
- AC-1171-4: `viz._get_terminal_tool(provider, agent_meta_root, config)` liefert je Profil den aufgelösten Namen; ohne `config` bleibt das Verhalten unverändert (Unit-Tests je Profil und ohne Config; `inject_viz_prompt_block` reicht `config` durch).
- AC-1171-5: Guard-Check dokumentiert: `hook_known_tool_names`-Konsistenztest bleibt grün, beide Profilnamen akzeptiert.
- AC-1171-6: Runtime-Aussagen im Kommentar je Name als verifiziert/UNVERIFIED markiert (Quelle + Datum), AC aus dem Issue.

### #1420 13a/13b (IC-1420)
- AC-1420-1: Alle generierten Hook-Commands quoten jeden Platzhalter; Re-Sync über alte Settings erzeugt keine Duplikate; Smoke-Test in Projektpfad mit Leerzeichen grün.
- AC-1420-2: Parser-Unit-Test deckt Legacy, unquoted und quoted/exec ab.
- AC-1420-3: Mit `memory: project` liefert `git check-ignore .claude/agent-memory/<agent>/MEMORY.md` rc=1; `.claude/agents/`, `settings.json`, `.claude/agent-memory-local/` bleiben ignoriert.
- AC-1420-4: Projekte ohne `memory: project`: `.gitignore`-Block unverändert.

### #1256 (Kommentar + S-O4)
- AC-1256-1: Kommentar `comment-1256-audit05.md` an #1256 gepostet (Nachweis: Kommentar-URL im Plan-Ledger).
- AC-1256-2: S-O4-Ergebnis dokumentiert (Felder + Throw-Semantik). Plugin `MODE` bleibt `observe` (Test: `runtime_gate.py`-Output unverändert).

### Wave 0
- AC-W0-1 (#1376): `tests/test_hook_mod_gates.py` enthält kein Zeilen-Literal für `repo-containment-impl.sh:335` / `auto-github-release.sh:48`; Test bleibt grün nach Einfügen einer Zeile oberhalb 335 (Mutationstest).
- AC-W0-2 / AC-1375 (#1375, Option A): (a) Der neue Konsistenztest vergleicht die 3 `_FIXTURE_TREES`-Digests mit `_fixture_tree_sha256` und ist auf den aktuellen Fixtures grün; (b) bei Mismatch nennt die Fehlermeldung `scripts/rebaseline.py`; (c) das `_FIXTURE_TREES`-Literalformat ist unverändert (`tests/test_rebaseline_helper.py` bleibt ohne Änderung grün; `hashes.json` unverändert).
- AC-W0-3 (#1353): `_changed_keys` liefert korrekte Schlüssel; `tests/test_rebaseline_helper.py` enthält Regressionstest; `--expect-key` liefert kein falsches rc=3.

### Querschnitt
- AC-X-1: Nach Wave 3: `python3 scripts/sync.py --validate` grün; Gesamt-Testsuite grün (Ausführung nur durch Orchestrator-Freigabe).
- AC-X-2: Pro Issue ein Konventions-Commit; Commit-Messages Englisch, ≤ 72 Zeichen.
- AC-X-3: Keine neuen `if provider ==`-Treffer in `scripts/` (grep-Check).

---

## Offene Fragen + Risiken

### Offene Fragen (einzeln entscheidbar; jede mit Empfehlung)

Entscheidungsstand: **User-Entscheidungen vom 2026-12-01.** OF-1 B, OF-2 B, OF-3 A, OF-4 A, OF-5 A, OF-6 A, OF-9 A, OF-10 B, OF-11 A, OF-12 a — ENTSCHIEDEN wie jeweils empfohlen. Abweichungen: OF-7 und OF-8 (siehe dort). Es bleibt keine offene, blockierende Entscheidung.

- **OF-1 [ENTSCHIEDEN 2026-12-01: B] (D1; #1411 + #1160) Gemini/Antigravity Default-Surface.** Optionen: A) Default-Flip auf Antigravity-Surface; B) zwei Profile per Config-Key (`gemini-cli` / `antigravity`), Default unverändert bis #860-Probe; C) Status quo + nur Referenzkorrektur. **Empfehlung: B.** Begründung: Live-Verhalten unbewiesen (#860 blockiert); Flip wäre unbelegt und würde die volle Gemini-Render-Basis (58 Agenten) ändern. Blockiert: #1411, #1412-Gemini-Teil, #1416 9b/9c.
- **OF-2 [ENTSCHIEDEN 2026-12-01: B] (D2; #1256 Audit-05 + #1257) OpenCode-Enforce via Hook-Kernel.** Optionen: A) Enforce jetzt im Plugin; B) nur Probe S-O4 + Kommentar, Enforce später (ggf. via #1257-Kernel); C) Kernel-Epic vorziehen. **Empfehlung: B.** Per-Provider-Fixes so schneiden, dass spätere Kernel-Migration nicht blockiert wird.
- **OF-3 [ENTSCHIEDEN 2026-12-01: A] (D3; #1353) `_changed_keys`-Bugfix als Wave-0-Vorbedingung.** Optionen: A) mitnehmen; B) separat. **Empfehlung: A** (klein, Bugfix, Werkzeug der Rebaseline-Welle; User-Bestätigung nötig).
- **OF-4 [ENTSCHIEDEN 2026-12-01: A] (D4; #800) Hermes-Vollprovider.** Optionen: A) nicht mitnehmen, nur Kommentar `comment-800-1z.md` posten; B) Provider-Eintrag jetzt. **Empfehlung: A** (Vollprovider braucht skills-only-Modus; Schema nimmt `agents_dir` an).
- **OF-5 [ENTSCHIEDEN 2026-12-01: A] (D5; #1419 + #1420 13c/13d) Ausgliederung.** Optionen: A) alles ausgliedern; B) 13c/13d mitnehmen. **Empfehlung: A**; 13d nur umsetzen, wenn S-H2 Backup-Discovery in Claude belegt. 13c läuft mit #1419 zusammen (lazy Rules, `paths:`).
- **OF-6 [ENTSCHIEDEN 2026-12-01: A] (D6; #1415) Scratchpad/`additionalDirectories` als Schreibwurzel (sicherheitsrelevant).** Optionen: A) Default `true` (wie Issue), nur unter System-Temp, mit Escape-Tests (`/`, `$HOME`, Symlink); B) Default `false` (opt-in); C) nur Scratchpad, keine `additionalDirectories`. **Empfehlung: A**, User-OK nötig (Sicherheitsgrenze, Convention boundary).
- **OF-7 [ENTSCHIEDEN 2026-12-01: MITNAHME — Abweichung von der Empfehlung A] (D7; #1395 P1) Gemini-Dispatch-Tool im gerenderten Orchestrator.** Ursprüngliche Empfehlung war A (eigenes Ticket). Entscheidung: #1395 wird in diese Welle genommen (IC-1395). Umsetzung stützt sich auf das Antigravity-Dispatch-Tool `invoke_subagent` (`delegation-syntax.yaml:100-107`, #674; UNVERIFIED bis #860). **Rev 3.6 (Option A, 2026-12-01, nach Spike S-G2):** weiterhin mitgenommen, Scope für `gemini-cli` reduziert — keine Injektion (Gemini CLI verbietet Agent-zu-Agent-Aufrufe, Subagent-only-Topologie), nur `--validate`-Hinweis „Main-Session dispatcht“; Injektion nur Profil `antigravity`, Default-Profil unverändert.
- **OF-8 [ENTSCHIEDEN 2026-12-01: CLI + Antigravity — Abweichung von der Empfehlung A] (D8; #1171) `provider-tools.yaml:142` Gemini code_execution.** Ursprüngliche Empfehlung war „nur CLI-Teil“. Entscheidung: CLI- UND Antigravity-Teil (IC-1171); der AG-Teil ist wegen #860 [LIVE-OFFEN] und blockiert den Merge nicht. Kopplung an OF-1 B über die Profile.
- **OF-9 [ENTSCHIEDEN 2026-12-01: A] (#1413) Default `surface-version` v1→v2 für OpenCode.** Optionen: A) nur ADR (Evaluierung), kein Flip; B) Flip in dieser Welle. **Empfehlung: A** (OpenCode 1.x maintenance-only, aber Flip ändert alle Zielprojekte; eigene Freigabe).
- **OF-10 [ENTSCHIEDEN 2026-12-01: B] (#1418) Claude-/OpenCode-Frontmatter-Bereinigung in dieser Welle?** Optionen: A) auch Claude und OpenCode (OpenCode: `temperature`, `max_tokens`, `permission` entfernen; Claude: Fremd-Keys strippen), serialisiert mit #1413/#1414, größerer Rebaseline-Radius; B) nur Gemini (Claude ignoriert Fremd-Keys, OpenCode lädt lenient). **Empfehlung: B** (IC/AC sind bereits darauf geschnitten); Folgeticket für A nach Probe `opencode debug agents`. Bei A müssen IC-1418 und AC-1418-2 um die konkrete Claude-Key-Liste (Quell-URL + Datum) erweitert werden.
- **OF-12 [ENTSCHIEDEN 2026-12-01: a] (#1418, ADR-A) Mechanismus.** Optionen: a) Kanal `frontmatter_strip_fields` (Provider-Eintrag) erweitern + `validate-allowed-keys`-Check; b) `allowed-fields` zur Emission ausweiten; c) neuer Emissions-Key `frontmatter-allowlist`. **Empfehlung: a** (kleinster Diff, kein dritter Key, Whitelist-Garantie über `--validate`).
- **OF-11 [ENTSCHIEDEN 2026-12-01: A] (#1418) Provenance-Format für `.md`.** Optionen: A) HTML-Kommentar `<!-- agent-meta-provenance -->` (bestehender Leser `agent_sync.py:1568`); B) neuer Marker. **Empfehlung: A**, S-G1 bestätigt per AC-1418-3. (Bestehender Leser: `agent_sync._agent_has_provenance` `:1535-1559`, ODER-verknüpft Frontmatter/HTML-Kommentar; für den Gemini-Render entsteht der Kommentar über `build_frontmatter` `frontmatter.py:273-290`.)

### Spike-Tasks (Entscheidungskriterium)

| Spike | Issue | Frage | Methode | Entscheidungskriterium |
|---|---|---|---|---|
| S-O1 | #1413 | (1) Wo wird `.opencode/package.json` erzeugt? (2) Korrekter Paketname/Subpfad/Version: `@opencode/plugin` vs. `@opencode-ai/plugin/v2` | (1) Grep/Glob in `scripts/`, `templates/`, `.gitignore:34`-Quelle; (2) npm-Registry + https://opencode.ai/v2/docs/build/plugins/ (Quell-URL + Abrufdatum) | (1) Generator gefunden → Namen/Version dort fixen; nicht gefunden → nur Spec-Korrektur + Issue-Hinweis. (2) Name nur bei Übereinstimmung von Registry und offizieller Doku; bei Widerspruch offizielle Doku gewinnt, Abweichung im Issue vermerken |
| S-O2 | #1414 | Wie/wann kommen Subagent-Reports im Orchestrator an? | Live-Dispatch zweier Worker im Wegwerf-Projekt (lokal `opencode` v2.4.2), Session-ID-Rückgabe und Report-Zeitpunkt loggen | Report kommt als neuer Turn → Text „auf Reports warten“; sonst Hand-back-Vertrag ändern. Vorbedingung für Text-Fix |
| S-O4 | #1256 | `ctx.permission.hook("evaluate")`: Felder und Throw-Semantik in `execute.before`? | Lokal `opencode` v2.4.2, Wegwerf-Plugin | Felder belegt + Throw blockt → Enforce-Task (M) als Folgeticket; sonst bleibt `observe`, #1256 offen |
| S-G1 | #1418 | Alle Leser von `version`/`generated-from` (Provenance, Version-Bump-Enforcement) funktionieren ohne Frontmatter-Keys im Gemini-Render | Grep aller Leser; Code-Analyse `agent_sync.py:1535-1585`, `provider_transform.py:1110-1171/1274-1305` | Jeder Leser mit Test grün (AC-1418-3) → Herleitung akzeptiert; Live-AC bleibt offen (#860) |
| S-H1 | #1409 | Hermes-Limits für Name/Description | Docs/Probe | Quelle vorhanden → Cap + Test; sonst weglassen |
| S-H2 | #1420 13d | Entdeckt Claude `*.md.sync-backup-*`? | Doku/Probe in Wegwerf-Projekt | Nicht belegt → 13d nicht umsetzen |
| S-M1 | #1417 | Mammouth-Hook-Pfade | Docs/Repo `mammouth-ai/code` | Nicht belegbar → `has_hooks: false`; Codex-`codex_hooks`-Referenz per Grep prüfen (kein Spike) |
| S-G2 | #1395 (CLI-Profil) | Dispatch-Tool-Name der Gemini CLI | Code/Doku `google-gemini/gemini-cli` (`tool-names.ts`, Agent-Doku), Abrufdatum festhalten; Live erst nach #860 | **ERGEBNIS 2026-12-01:** Name belegt = `invoke_agent` (`AGENT_TOOL_NAME`, `packages/core/src/tools/tool-names.ts:191`, `google-gemini/gemini-cli` `main` @ `60f8082b`/`v0.71.1`, Abruf 2026-12-01, https://raw.githubusercontent.com/google-gemini/gemini-cli/main/packages/core/src/tools/tool-names.ts; Live UNVERIFIED-RUNTIME bis #860). Befund: `packages/core/src/agents/local-executor.ts:206-210` „We do not allow agents to call other agents“ — Subagenten registrieren `Kind.Agent`-Tools nie; Gemini = Subagent-only-Topologie. Konsequenz (Option A): KEINE Injektion für `gemini-cli`, nur `--validate`-Hinweis „Main-Session dispatcht“ (AC-1395-6); Injektion nur `antigravity`. Evidenz: `.tmp/spike-s-g2-evidence.md` |
| S-AG3 | #1171/#1395 (AG-Teil) | Heißt die AG-Shell `run_command` und das Dispatch-Tool `invoke_subagent` live? | Nur nach #860 (Probe) | Bestätigt → `VERIFIED-RUNTIME` im Kommentar; sonst UNVERIFIED belassen; blockiert Merge nicht |
| S-C1 | #1412 | Ort der `--validate`-Enforcement-Ausgabe | Grep „enforcement“ in `scripts/` | Fundstelle gefunden → Zeile je Provider dort ergänzen; Render-Output byte-identisch |

Weitere (nicht im Fix, nur Befund): S-O3 (reqogniloom `protocol`, #1414), S-AG1/S-AG2 (AG-Live, #860 blockiert; ohne #860 bleiben Live-AC offen). S-G2 und S-AG3 sind jetzt Teil des Fixes (siehe Tabelle).

### Risiken

| ID | Risiko | Wahrscheinlichkeit/Schaden | Mitigation |
|---|---|---|---|
| R-1 | #1418 ändert den gesamten Gemini-Render (alle Gemini-Agenten, Review: 58 Dateien) → Drift-/Provenance-Brüche; Claude/OpenCode bewusst nicht betroffen (OF-10 = B) | mittel / hoch | AC-1418-2/-3/-5; Legacy-Leser behalten; Rebaseline erst in Wave 3 |
| R-2 | Zeilen-Pin `test_hook_mod_gates.py:49` bricht bei Änderungen oberhalb `repo-containment-impl.sh:335` (#1415) | hoch / mittel | #1376 in Wave 0 vor #1415 |
| R-3 | #1415 erweitert Schreibwurzeln (Sicherheitsgrenze); Symlink/TOCTOU nur per `realpath` gemildert; repo-lokale Settings sind agent-beschreibbar; Bash-Indirektion bleibt unabgedeckt. Wirkung getrennt: die Ausnahme erlaubt legitimes Schreiben nur in System-Temp; der Bash-Indirektions-Escape ist unabhängig davon bereits heute unbegrenzt und wird nicht verändert | mittel / hoch | AC-1415-4/-7/-8/-9/-11, Quellenbeschränkung auf nicht-agent-beschreibbare Settings, OF-6-Freigabe, Convention-boundary-Doku |
| R-4 | Frühes Rebaseline überschreibt Zwischenstände bzw. maskiert Regressionen | mittel / mittel | Genau ein Rebaseline in Wave 3; vorher Einzel-Tests ohne Hash-Update |
| R-5 | `_changed_keys`-Bug (#1353) lässt `--expect-key`-Gate fälschlich rc=3 liefern | mittel / mittel | Wave 0 |
| R-6 | Entry-File-Budget (#1354, 1 Byte Reserve) kippt durch #1414/#1416 | hoch / mittel | AC-1414-5, Budget-Check vor Wave 2 |
| R-7 | #1412: `VERIFIED-RUNTIME` statt `VERIFIED-DOCS` aktiviert Grant (`provider_transform.py:919/:922-933`) | niedrig / mittel | AC-1412-2 (Byte-Identität) |
| R-8 | Gemini-Allowlist ist code-hergeleitet (UNVERIFIED live); Loader kann sich ändern | mittel / mittel | Live-AC offen deklariert; `--validate`-Allowlist zentral pflegbar |
| R-9 | #1420 13a ändert gerenderte Hook-Commands aller Claude-Projekte (Re-Sync-Duplikate) | mittel / mittel | AC-1420-1/-2, Parser akzeptiert Legacy |
| R-10 | Verdeckte Konflikte in `config/ai-providers.yaml` / `provider-capabilities.yaml` bei Parallel-Devs | hoch / mittel | Ownership: Dev A / Dev F; keine Dritt-Edits |
| R-11 | Nicht-Audit-Konflikte: #1176 (Orchestrator-Template), #1273 (Monolith-Split) | mittel / mittel | Nicht mitnehmen; #1273 nach Wave 3 |
| R-12 | Neue Pins in Tests/Nicht-erfasste Tests (z.B. `test-env-baseline`) | mittel / niedrig | Plan-Task: `tests/fixtures/test-env-baseline/hashes.json` auf Betroffenheit prüfen |
| R-13 | Audit-Zeilenreferenzen teils veraltet | hoch / niedrig | Plan-Task 0 je Welle: Referenzen neu verifizieren |
| R-14 | #1418 macht Frontmatter loader-konform, aber Gemini-Default-Render nutzt Antigravity-Tool-Namen (`run_command`, `view_file`), `define_subagent`-Body-Note und `model: inherit` — gegen das CLI-Schema ungeprüft; Agenten können trotz konformer Keys nicht laden/funktionieren | mittel / hoch | Ziel 1 auf „Frontmatter-Keys konform“ eingegrenzt; Tool-Namen in #1416 9e (OF-1/OF-7); Live-AC AC-1418-6 offen (#860). Rev 3.7 Status: nur dort aufgelöst, wo Evidenz existiert (`model: inherit` = CLI-Default; `define_subagent`-Note nur im Profil `gemini-cli` entfallen, 9e nur `gemini-cli`); Default-Profil und Antigravity bleiben Restrisiko ([LIVE-OFFEN], #860) |
| R-21 | Rev 3.7: #1416 9c zurückgestellt — Skills-Pfad-Kollision Gemini/Codex (`.agents/skills`), providerabhängige SKILL.md-Bodies (4 von 23), Lesereihenfolge der Gemini CLI und latente Kollision im Profil `antigravity` bleiben ungelöst | mittel / niedrig | Gemini `skills_dir` unverändert; Guard-Tests bleiben grün; Folgeticket (Option A: providerneutrale Bodies oder Konflikt-Gate) |
| R-15 | Paketname `@opencode/plugin` vs. `@opencode-ai/plugin/v2` ungeklärt (#1413) | mittel / niedrig | S-O1 mit Registry + offizieller Doku; AC-1413-1 UNVERIFIED bis dahin |
| R-16 | Hash-Pin-Tests sind in Wave 1/2 teilweise rot (M7) | hoch / mittel | Test-Gate je Welle, Integrationsbranch, kein Merge nach `main` vor Wave 3 |
| R-17 | #1395 (rev 3.6): Dispatch-Tool-Injektion ändert `tools:` des Orchestrators nur im Profil `antigravity` (Rebaseline nur bei gewähltem Profil, Default 0); Fehlinjektion in Default-Profil, `gemini-cli` oder Nicht-Gemini-Provider durch falsches Gate | niedrig / mittel | Spec-Key nur im Profil-Override `antigravity` + aufgelöstes `dispatch_tool` als Gate, AC-1395-2/-3/-6 (Byte-Identität Default und anderer Provider; keine Injektion `gemini-cli`) |
| R-18 | #1171/#1395: Namen `run_shell_command` (CLI, aus Quellcode `main`) und `run_command`/`invoke_subagent` (AG) sind nicht live verifiziert; CLI-Dispatch-Name `invoke_agent` per S-G2 belegt (Quelle+Datum 2026-12-01), aber wegen `local-executor.ts:206-210` für Subagenten wirkungslos und daher nicht injiziert | hoch / mittel | Namen im Profil mit Quelle+Datum, [LIVE-OFFEN]-ACs, Default-Profil unverändert; `gemini-cli`: nur Hinweis „Main-Session dispatcht“; AG-Name UNVERIFIED bis #860 (inkl. Frage nach derselben Agent-zu-Agent-Sperre, S-AG3) |
| R-19 | Profil-Modell (IC-1411) vergrößert die Konfig-Oberfläche des Gemini-Blocks und kollidiert mit #1418-Änderungen im selben YAML-Block | mittel / mittel | Serialisierung #1418 (Wave 1) → Profile (Wave 2), ein Owner (Dev A); rev 3.6: Profil `gemini-cli` setzt nur `dispatch_tool: null` (keine Injektionslogik), Oberfläche für #1395 damit kleiner |
| R-20 | Default-Profil bleibt Mischzustand (Antigravity-Vokabular, CLI-Pfade); die Profil-Einführung behebt ihn erst bei Nutzung eines expliziten Profils | hoch / niedrig | Dokumentiert in ADR-B; `xfail(strict=True)` bleibt für Default und markiert Flip nach #860; rev 3.6: Default-Profil erhält bewusst KEINE Dispatch-Tool-Injektion (bekannte Lücke bis #860-Probe, in ADR-B vermerken) |

### Eskalation
Eskalationsliste leer: alle OF-1..OF-12 sind am 2026-12-01 vom User entschieden (OF-7 und OF-8 abweichend von der Empfehlung, siehe dort). Neue offene Punkte entstehen nur durch Spikes (S-G2) und sind keine Entscheidungsfragen, sondern Befund-Ergebnisse.

---

## Rebaseline-Plan (einmalig in der letzten Welle)

Grundsatz: Waves 0-2 aktualisieren und COMMITTEN KEINE Hash-Artefakte (`.meta-config/generated-file-hashes.json`, gerenderte Outputs) außer den in Wave 0 beschriebenen Single-Source-Umbauten. Ein `sync.py`-Lauf für Tests/`--validate` in Wave 1-2 schreibt diese Dateien; er läuft daher in einer Temp-Kopie des Repos unter dem pytest-`tmp_path` (bzw. `--basetemp` gemäß `system-temp-exception`; der Hook erlaubt dort KEINE Schreibzugriffe über `system-temp-exception`, die Kopie wird daher von pytest/Tests selbst angelegt) oder die Änderungen werden vor dem Commit vom `git`-Agenten verworfen (Plan-Task 0 legt eines der beiden Verfahren fest und prüft `sync_pipeline.py:1625`, `generated_file_drift.py:51`). Ein einziger Rebaseline-Lauf in Wave 3 durch EINEN Owner, nach Abschluss aller Render-Änderungen und nach Bestätigung des Entry-File-Budgets. Werkzeug: `scripts/rebaseline.py` (inkl. #1353-Fix, `--expect-key`-Gate).

| # | Artefakt | Ort | Auslöser in dieser Welle |
|---|---|---|---|
| 1 | ac01-Fixture-Hashes | `tests/fixtures/ac01-baseline/hashes.json` | #1395 (Gemini-Orchestrator-`tools:`, nur falls Profil `antigravity` in einer ac01-erfassten Konfiguration gewählt wird; Default 0), #1414, #1418 (nur Gemini), (#1416 9c zurückgestellt, rev 3.7: kein Pfadwechsel, keine ac01-Keys über `{{SKILLS_DIR}}`), #1410/#1420 13a (nur falls ac01 Hook-Renders erfasst, Prüfpunkt) |
| 2 | `_FIXTURE_TREES` | `tests/test_opencode_v2_surface.py:5602-5633` | Literal bleibt (#1375 Option A); Konsistenztest prüft gegen berechneten Digest → Rebaseline-Prüfpunkt |
| 3 | `_GOLDEN_CORPUS_SHA256` | `tests/test_project_context_injection_render.py:950` (Assert `:990`) | #1414 (Delegation-Text), #1354-nahe Entry-File-Änderungen |
| 4 | Fixture-Baselines `standalone/` | Verzeichnis `standalone/` im Repo-Root (Existenz bestätigt im Review; erfasste Dateien im Plan-Task 0 auflisten) | Render-Änderungen mit Standalone-Erfassung (#1418, #1414) |
| 5 | Generated-Hashes | `.meta-config/generated-file-hashes.json` | #1418 (alle Gemini-Agenten), #1416 (Gemini-Settings 9b; Skills unverändert, 9c zurückgestellt: kein 23-Key-Delta `.gemini/skills` → `.agents/skills`), #1420 13a (Settings), #1417; rev 3.7: zusätzlich orchestrator.md-Render-Keys aller Provider durch den Bump 8.12.6 (#1414-Wortlaut) |
| 6 | Rebaseline-Log | `.meta-config/rebaseline-log.jsonl` (Append, einmalig) | jeder Rebaseline-Lauf |
| 7 | Version-Pins | Release-/Framework-Version (`CLAUDE.md`-Header „v2.0.0“; Kommentare in `tests/test_ac01_render_identity.py`); Template-Versionen betroffener Agenten | Nur falls Template-Versionen bumpen (Release-Bump re-pinnt ac01); #1390-SSOT offen → kein Bump in dieser Welle ohne Entscheidung. Rev 3.7: Ausnahme per User-Entscheidung 2026-12-02: `orchestrator.md` wird auf 8.12.6 gebumpt (#1414-Wortlaut), Ausführung in Wave 3 vor dem Rebaseline; erwartetes Delta = orchestrator.md-Render-Keys ALLER Provider (Version im Frontmatter) plus `standalone`; die bisher beobachteten 94 Keys bleiben als Vor-Bump-Baseline |
| 8 | test-env-baseline | `tests/fixtures/test-env-baseline/hashes.json` | nur bei Test-Env-Template-Änderung (nicht erwartet; prüfen) |

Gepinnte Tests mit Sonderbehandlung (NICHT per Hash-Rebaseline, sondern per Code-Änderung):
- `tests/test_hook_mod_gates.py:49` (Pin `repo-containment-impl.sh:335`) und `:44` (`auto-github-release.sh:48`) — Wave 0 (#1376), VOR #1415.
- `tests/test_hook_smoke_optin.py:69-70` (pinnt `tool_result.exit_code`) — Wave 1 (#1410, Dev C).
- `tests/test_hook_mod_lifecycle.py:113`, `tests/test_hook_sync_on_config_change.py:123-169` — Wave 1 (#1410).
- `tests/test_antigravity_hooks_registration.py` — Prüfpunkt bei #1416/#1417.
- `tests/test_context_budgets.py` — Budget-Check vor Wave 2.

### Test-Gate je Welle und Merge-Strategie (Review M7)
- Merge-Strategie: alle Wave-1/2-Arbeit landet auf dem Integrationsbranch `feat/harness-compat-wave`; KEIN Merge nach `main` vor Abschluss von Wave 3 (hash-gepinnte Tests sind bis dahin teilweise rot). Task-Boundary-Commits auf dem Integrationsbranch verlangen: alle Tests grün AUSSER der unten je Welle erlaubten Liste.
- Gate je Welle (erwartete Hash-Keys für `--expect-key` und erlaubte rote Tests; Selektor `pytest -k` = Testdateien):
  - Wave 0: erwartete Keys: keine (reine Test-/Tool-Änderung; neuer Konsistenztest erhält die Hashes). Erlaubt rot: keine.
  - Wave 1 (#1418 Gemini, #1417, #1410, #1420 13a/13b, #1415, #1409, #1412-Claude/OpenCode, #1413): erwartete Delta-Keys: Gemini-Agent-Dateien (`generated-file-hashes.json`, ac01-Gemini-Einträge) durch #1418; `.claude/settings.json` + ac01-Hook-Render (falls erfasst, Prüfpunkt) durch #1420 13a; Hooks/Rule-Dateien durch #1415/#1410. Erlaubt rot (nur Hash-Pins): `tests/test_ac01_render_identity.py`, ac01-Teil von `tests/test_opencode_v2_surface.py`, `tests/test_project_context_injection_render.py` (`_GOLDEN_CORPUS_SHA256`) — und nur wenn das jeweilige Issue den Delta tatsächlich verursacht. #1412 und #1417 müssen Claude-/Mammouth-Render byte-identisch halten (kein Delta erlaubt; Test-Gate bleibt dafür grün).
  - Wave 2 (#1414, #1416, #1412-Gemini, #1411, #1395, #1171): zusätzlich Delta-Keys: OpenCode-Orchestrator (Entry-File, `_GOLDEN_CORPUS_SHA256`), Gemini-Settings (#1416 9b; 9c zurückgestellt, rev 3.7: kein Skills-Pfadwechsel, 0 Keys), Gemini-Agent-Tools (9e nur Profil `gemini-cli`: Delta 0 Keys im Default; Antigravity-Allowlist offen [LIVE-OFFEN], #860) und — nur falls Profil `antigravity` gewählt ist (Default 0, `gemini-cli` 0) — `tools:` des Gemini-Orchestrators durch `invoke_subagent` (#1395; nur Primärrolle; dann `generated-file-hashes.json`-Eintrag `.gemini/agents/orchestrator.md` bzw. Antigravity-Pfad, ac01-Gemini-Eintrag). Ohne gewähltes Profil erzeugt #1395 KEIN Delta; Delta-Zuordnung (Wave-3-Schritt 2) führt #1395 mit leerer Key-Liste. #1171 und #1411 erzeugen im Default-Profil KEIN Delta (Byte-Identität, AC-1171-3, AC-1411-0); Deltas entstehen nur in Fixtures/Tests mit explizitem Profil. Erlaubt rot zusätzlich: `tests/test_gemini_tool_vocabulary_consistency.py` bleibt grün (xfail strict für Default; Profil-Tests grün, kein Hash-Pin). Erlaubte rote Tests wie Wave 1 plus Budget-Test nur, wenn Reserve nicht negativ (sonst Stopp).
  - Wave 3: Rebaseline; danach KEIN Test rot.
- Delta-Zuordnung (Wave-3-Schritt 2): vor Wave 3 führt jedes Issue seine erwarteten Delta-Keys in der Plan-Ledger-Zeile; der Dry-run-Diff wird gegen die Vereinigung der Listen geprüft. Ein Claude-Render-Delta ist immer unerwartet (weder #1418 noch #1412 dürfen es erzeugen).
- Prüfpunkte (m8): ob ac01 Hook-Renders erfasst (#1410, #1420) und ob #1416 9c (Skill-Pfadwechsel) ac01-/Generated-Hash-Keys berührt, ist in Plan-Task 0 zu klären und in die Key-Listen einzutragen.

Ablauf Wave 3:
1. Alle Wave-1/2-Arbeit auf dem Integrationsbranch; Render-Stand eingefroren.
2. Dry-run-Diff der Hash-Artefakte; unerwartete Deltas (nicht in der Vereinigung der Issue-Key-Listen) → Fehler, nicht rebaselinen.
3. `scripts/rebaseline.py` (Pipeline `scripts/lib/rebaseline_pipeline.py`) mit `--expect-key` je erwartetem Schlüssel; ein Log-Eintrag in `rebaseline-log.jsonl`.
   Rev 3.7: Vor Schritt 2 (Dry-run) wird `orchestrator.md` auf 8.12.6 gebumpt; die Vereinigung der Soll-Keys enthält zusätzlich die orchestrator.md-Render-Keys aller Provider plus `standalone` (Pre-Bump-Baseline: 94 Keys).
4. `python3 scripts/sync.py --validate` + Tests (Freigabe Orchestrator).
5. Commit der Hash-Artefakte separat (`chore: rebaseline ...`).

---

## Mitnahme-Liste (Zusammenfassung)

| Gruppe | Issues | Status |
|---|---|---|
| Wave 0 (Pflicht) | #1376, #1375, #1353 (OF-3) | mitnehmen |
| Kern | #1418 (nur Gemini), #1409, #1410, #1412, #1413, #1414, #1415, #1416 (rev 3.7: 9a, 9b, 9e nur `gemini-cli`, 9f; 9c zurückgestellt), #1417, #1420 (13a/13b), #1256 (nur Kommentar + S-O4) | mitnehmen (Teile nach OF-1/6/7/8) |
| Mitgenommen per Entscheidung 2026-12-01 | #1411 (OF-1 B, Profile), #1395 (OF-7; rev 3.6 Option A: Injektion nur `antigravity`, `gemini-cli` nur Hinweis „Main-Session dispatcht“), #1171 (OF-8, CLI + AG; AG-Teil [LIVE-OFFEN]) | Wave 2, Arbeitspaket „Gemini-Profile + Tool-Vokabular“ |

**Aufwandsschätzung (neu, rev 3.2):** Gesamtklasse bleibt XL. Neu gegenüber rev 3: #1411 L (Profil-Modell, Schema, ADR-B), #1395 S-M (rev 3.6, reduziert von M: Spec-Key nur im Profil `antigravity` + Capability + Whitelist + Konsistenzregel + `--validate`-Hinweis `gemini-cli` + 4-5 Tests; ca. 5-6 Dateien; kein Rebaseline-Delta im Default), #1171 S-M (Profil-Werte, `viz.py`, Test-Umbau; ca. 4 Dateien, AG-Teil nur Daten). Zusatz ca. 12-15 Dateien und ca. 15 neue/angepasste Tests; Arbeitspaket in Wave 2 seriell durch Dev A. Übrige Schätzungen unverändert (siehe Triage Abschnitt 4: #1418 M, #1415 M, #1414 M, #1416 M, übrige S).
| Ausgegliedert | #1419, #1420 13c/13d, #800, #1257, #1390, #1273, #1176, #1354, D9-Liste | nicht in dieser Welle |

Plan-Hinweise: Plan wird erst nach `Status: APPROVED` erstellt; Ausführung taskweise nach `plan-ledger`; Orchestrator führt Wave-Reihenfolge, Dev-Zuteilung und Test-Freigaben.

## Trace-Anker: spec-id: SPEC-harness-compat-wave-2026-11-30
