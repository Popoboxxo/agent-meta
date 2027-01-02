# Complexity-basiertes Tier-Routing mit Rollen-Tier-Floors, Free-Tier-Nutzung und direkter Modellwahl — Concept

> Status: PROPOSED
> concept-id: CONCEPT-complexity-tier-routing
> Revision: 3 (2026-12-15)
> Datum: 2026-12-15
> Trace-Anker: `spec-id: SPEC-complexity-tier-routing` (bei Freigabe unverändert in die Spec übernehmen)
> Vorgänger / Bezug: #960 (`model_range`, ADR 0010), #1501 (OMR — Orchestrator Model Routing), `agents/1-generic/orchestrator.md` §0/§4/§4a, `rules/1-generic/a2a-delegation-gates.md`, `docs/process-capability-gaps.md` G-15, `docs/analysis/2026-11-14-fable-concept-audit.md`, #783 (Merge-Policy-Validierungsmuster), Fleet F1/F2 (`docs/howto/fleet-server.md:918-1027`)
> Abgrenzung: Dies ist ein **Concept**, keine Spec und kein Plan. Rev. 2 ergänzt drei zwingende Anforderungen: (1) vollständige Bedienbarkeit in der Admin-UI, (2) Fleet-Server-Unterstützung für die neuen Einstellungen, (3) direkte Modellnamen je Komplexitätsstufe an den Tiers vorbei.
> **Ergänzt durch:** `docs/specs/2026-12-31-intent-routing-manifest-spec.md` (DECISION 9, IC-12, IC-17) — die Entwicklerrolle folgt aus Größe und Komplexität; Status dieses Concepts bleibt `PROPOSED`.

**Änderungslog Rev. 2 → Rev. 3 (User-Entscheidungen O1–O16 vom 2026-12-15)**

- **O3/O4 entschieden:** kein Default-Floor für alle Rollen; `min_tier`/`max_tier` nur explizit gesetzt (Framework-Defaults optional, Schutz-Floors nur als offener Vorschlag vermerkt). Fehlender/ungültiger Tier oder unranked Modell → **Fallback auf nächstniedriges verfügbares Tier** (lauffähig bleiben) statt Fehler/Skip; Ausnahme unbekannter Modellname = ERROR (O16).
- **O1, O2, O5–O16 entschieden:** Tabelle §14 vollständig auf „entschieden (2026-12-15)" gesetzt; O10 (`complexity` belassen, „Complexity gate" → „Delegation-depth gate", Legacy-`routing` ignorieren + WARN), O11 (Admin-UI alles drei inkl. `model_range`-Matrix), O14 (`routing-overrides` remote mit Guard), O15 (generischer Fleet-Editor + Fehleranzeige, kein Protokoll-/Statusfeld), O16 (unbekannt = ERROR, unranked = WARN + Fallback).
- **Konsistenz:** Abschnitte zu Zielen (§3), direkten Modellen (§5), Entscheidungen/Precedence (§7), Free-Fallback (§8), Admin-UI/Fleet (§9/§10), Bausteinen (§11), Datenfluss (§12), Durchsetzung (§13), Risiken (§15), Wellen (§16) an O3/O4/O10/O11/O14/O15 angepasst.

**Änderungslog Rev. 1 → Rev. 2**

- Neu §5: direkte Modellnamen je Komplexitätsstufe (`models`/`tiers` gemischt), Precedence, Modell-Tier-Ableitung für Floor/Cap, Validierung/Fail-closed, Free-Erkennung.
- Neu §9: Admin-UI-Integration (dedizierte Route, Save-Pfad, Server-Guard nach #783-Muster, Help-IDs).
- Neu §10: Fleet-Server-Unterstützung (`put-config`, Allowlist/Sperrliste, Voll-Dokument-Validierung, Fleet-UI, Status).
- Erweitert: §2 Ist-Zustand, §3 Ziele/Nicht-Ziele, §6 Optionen, §7 Entscheidungen (D7–D9), §11 Bausteine, §12 Datenfluss, §13 Durchsetzung, §14 OQs (O11–O16), §15 Risiken (R12–R17), §16 Wellen (Admin-UI und Fleet als eigene Arbeitspakete), §17 Quellen.
- Unverändert gültig: C1–C4-Modell, Rollen-Floors, Free-Tier als OMR-Pool, Wellenlogik 1–3.

## 1. Problem / Motivation

**Symptom 1 — Aufwand und Komplexität sind heute eine Achse.** Die Klassifikation `S/M/L/XL` ist an die **Dateizahl** gekoppelt (`agents/1-generic/orchestrator.md:41-47`, `rules/1-generic/spec-plan-workflow.md:25-52`): `S` ≤2, `M` 3–8, `L` 9–20, `XL` >20 Dateien, ergänzt um das qualitative F7-Kriterium (Contracts/Schema/Subsystemgrenze). Dieselbe Klassifikation steuert **zwei** Dinge gleichzeitig: den Prozess (Spec-/Plan-Gates, Rolle) **und** den Modell-Tier (`orchestrator.md:171-186`). Damit wird ein mechanischer 20-Dateien-Rename wie ein Architekturumbau behandelt — und ein 2-Dateien-Auth-Fix wie ein Trivialfix.

**Symptom 2 — Kein Rollen-Tier-Floor und kein -Cap.** Rollen tragen einen statischen Tier (`role-defaults.yaml` → `roles.<role>.model`), z. B. `security-auditor: powerful`, `code-reviewer: balanced`, `principal-developer: max`. `model_range` (#960) klemmt Sync-Zeit **nur** Rollen mit deklariertem `size_class` (gemessen: 4 Rollen — `git`, `feedback`, `documenter`, `agent-meta-manager`; Developer-Rollen haben keins) und ist Projekt-Policy, kein Rollen-Schutz. Ein `tier_override` kann eine Sicherheitsrolle heute nur gegen Downgrade schützen, weil sie in `tier-override-policy.security-critical-roles` steht (`role-defaults.yaml:2698-2703`); ein generelles Rollen-Minimum/Maximum fehlt.

**Symptom 3 — Free-Tier existiert als OMR-Baustein, wird aber nicht mit Komplexität gekoppelt.** OMR (#1501) liefert bereits `free-models`/`preferred-models`-Pools, die Quellentokens `free`/`preferred`, `ignore-free`/`allow-free-for-security` und 0-Preis-Einträge (`scripts/lib/model_resolution.py:32-34,87-93,142-149`, `config/ai-providers.yaml:752-767`, `config/pricing-overlay.yaml:86-161`). Diese Pools sind heute aber nur über `orchestrator.model-routing: orchestrator-decides` **advisory** wählbar (`orchestrator.md:198-216`). Eine Regel „leichte Aufgabe → Free-Pool, schwere Aufgabe → Preferred-Pool, Rollen-Floor gewinnt immer" existiert nicht.

**Symptom 4 — Konfiguration ist nicht vollständig in der Admin-UI bedienbar.** Die Admin-UI zeigt `orchestrator.model-routing`, `free-models`/`preferred-models`-Pools und `model-overrides` (Grep `docs/ui/admin-ui.html:7535-7856,9946-10032`), aber **kein** `model_range` (Grep 0 Treffer in `admin-ui.html`) und kein `complexity`. Rollen-Floors (`role-defaults.yaml → roles.<role>.routing.*`) sind nur als flache Tabelle (`admin-ui.html:2078-2164`) sichtbar; verschachtelte `routing`-Felder werden nicht editiert. Ohne UI-Integration bliebe jede neue Einstellung Hand-Edit an YAML — gegen die Admin-first-Konvention.

**Symptom 5 — Fleet kann neue Einstellungen nicht verteilen.** Fleet `put-config` schreibt ausschließlich `.meta-config/project.yaml` über eine explizite Allowlist (`scripts/lib/fleet_client.py:76-82,730-768`) und sperrt u. a. `fleet`, `admin-ui`, `hooks`, `repo_containment` (`:79-82`). `routing-overrides` und `complexity` stehen nicht in der Allowlist; Rollen-Floors in `config/role-defaults.yaml` sind Framework-Config und gar nicht über `put-config` schreibbar. Zudem validiert der Fleet-Schreibpfad das Gesamtdokument mit `_validate_project_document` (`scripts/admin-server.py:6554-6588,7686-7694`), das heute z. B. `routing-overrides` **nicht** durch `_guard_routing_overrides_write` prüft (der Guard läuft nur im Partial-Section-Pfad, `:6625`).

**Warum jetzt.** Die drei Bausteine stehen bereit und müssen nur sauber verbunden werden: die Tier-Leiter (`scripts/lib/tier_mapping.py:22-24`), die Klemme `clamp_tier_to_range` (`tier_mapping.py:48-63`), die OMR-Pools und die dormant Envelope-Overrides (`tier_override`/`model_override`, `scripts/lib/delegation_syntax.py:629-796,913-1105`). Gleichzeitig ist der Bedarf „günstiges Modell für mechanische Arbeit, starkes Modell für kritische Arbeit, explizit gesetzte Rollen-Floors respektieren, alles in der Admin-UI und per Fleet verteilbar" konkret benennbar.

## 2. Ist-Zustand (verifiziert gegen den Arbeitsstand 2026-12-15)

| Befund | Beleg |
|---|---|
| Tier-Leiter `nano < fast < balanced < powerful < max < ultra` | `scripts/lib/tier_mapping.py:22-24` |
| `TIER_RANK`, `clamp_tier_to_range(tier, lo, hi)` vorhanden; unbekannte/invertierte Grenzen → Pass-through | `tier_mapping.py:30,48-63` |
| `MODEL_RANGE_DEFAULT` S/M/L/XL→Klammer (`S[nano,balanced]` … `XL[powerful,max]`), `ultra` nie empfohlen | `tier_mapping.py:35-40`; ADR 0010 P2/P3 (`docs/adr/0010-model-range-tier-clamp.md:47-84`) |
| `model_range` klemmt nur Rollen mit `size_class`; 4 Rollen deklariert (`git` S, `feedback` S, `documenter` M, `agent-meta-manager` M) | `model_resolution.py:495-623`; `role-defaults.yaml:469,646,691,807` |
| Klemmposition: nach `tier-overrides`, vor Preset/SE-Focus; inaktiv bei `ignore-tiers`, Overrides, konkreter Modell-ID | ADR 0010 P5 (`:106-124`); `model_resolution.py:584-623` |
| S/M/L/XL = Dateizahl + F7 → Prozess und Rolle | `orchestrator.md:41-47,171-179`; `spec-plan-workflow.md:25-52` |
| OMR: `model-routing: static \| orchestrator-decides`, `ignore-tiers/-free/-preferred`, `allow-free-for-security`, Pools `free-models`/`preferred-models` | `model_resolution.py:142-184,230-262`; Schema `project-config.schema.json:3433-3580`; Defaults `ai-providers.yaml:752-767` |
| Quellentokens `free`/`preferred` sind **keine** Tiers; `free` wählt free-, dann preferred-Pool | `model_resolution.py:32-34,87-93` |
| 0-Preise für `opencode-go/*` inkl. `deepseek-v4.1-flash` und `qwen3.7-plus` | `pricing-overlay.yaml:86-161` |
| `tier_override`/`model_override` im Envelope existieren, sind **dormant** (prompt-only; Referenz-Implementierung) | `delegation_syntax.py:629-796,913-1105` (Docstrings „Dormant by design"); `schemas/a2a-handoff.schema.json:90-97,107-110` |
| OMR-Freeze: `_TIER_SEQUENCE`, `_KNOWN_TIERS`, `model-tiers`, `model-aliases`, `tier_override`-Semantik nicht ändern | ADR 0010 `:126-154` |
| `ORCH_MODEL_POOL_BLOCK` rendert den effektiven Pool nur unter `orchestrator-decides`; ohne verifizierten Runtime-Parameter degradiert | `orchestrator.md:198-216`; `scripts/lib/surface_view.py:317-341`; `scripts/lib/variables.py:682-708` |
| **Modell→Tier existiert nicht:** Resolver mappt nur Tier→Modell; `_effective_model_pool` mappt Modell→Quelle (`free`/`preferred`/`tier`); Doku: konkrete Modell-IDs tragen keine intrinsische Ordnung | `model_resolution.py:56-110`; `delegation_syntax.py:816-885,666-668` |
| Pool-Einträge (`free-models`/`preferred-models`) sind String oder `{model, best_for}`, `additionalProperties: false` (kein `tier`-Feld) | `project-config.schema.json:3521-3580` |
| SubQ Savant 1.4 Free (`opencode-go/subq-savant-1.4-free`) im Repo nicht integriert (Grep 0 Treffer) | Grep über das Repo |
| Schema-Key-Drift: Code liest `routing.roles.*` **und** `routing-overrides.roles.*`, Schema kennt nur `routing-overrides`; Legacy-`routing` wird künftig ignoriert + WARN (O10) | `model_resolution.py:495-514`; `project-config.schema.json:3245-3293` |
| Admin-UI: Orchestrator-View zeigt `model-routing`, `ignore-*`, `allow-free-for-security`, Collector-Editor (`free-models`/`preferred-models`), Provider-Overrides, `model-literal-overrides`; speichert via `saveProjectSection("orchestrator", …)` | `admin-ui.html:7535-7856`; Save-Helper `:6316-6332` |
| Admin-UI: `model-overrides`-View, `routing-overrides`-View (Default/Override-Badges), `role-defaults`-Tabelle (flach: group/model/workflow_tier/parallel/permission_mode); **kein** `model_range`-View | `admin-ui.html:2078-2164,8909-9130,9946-10032`; Grep `model_range` = 0 |
| Admin-API-Validierung: Partial-Section `PUT /api/config/project/section` ruft Guards (`_guard_model_block_write`, `_guard_orchestrator_model_routing_write`, `_guard_routing_overrides_write`, `_guard_merge_policy_write` …); Voll-Dokument `_validate_project_document` ruft nur ein Teil-Set und **nicht** `_guard_routing_overrides_write` | `admin-server.py:6547-6637,6554-6588,6647-6760,7013-7081` |
| Server-Schreibgrenzen: `PROJECT_WRITABLE_SECTIONS` (kein `complexity`); `role-defaults` nur im Super-Admin-Modus schreibbar (Framework-Layout), im Projekt-Modus read-only | `admin-server.py:257-295,1574-1575,1465-1542` |
| Fleet `put-config`: nur `key="project"`, `ops` ≤20, Allowlist `REMOTE_WRITE_ALLOWLIST` (10 Schlüssel: `dod-preset`, `rules-preset`, `conventions-preset`, `tier-preset`, `speech-mode`, `max-parallel-agents`, `ai-providers`, `platforms`, `roles`, `model-overrides`), Sperrliste `REMOTE_NEVER_WRITABLE` (13 Schlüssel inkl. `fleet`, `admin-ui`, `repo_containment`); Allowlist/Sperrliste wirken über Top-Level-Präfix | `fleet_client.py:76-82,730-735,737-768`; `docs/howto/fleet-server.md:952-967` |
| Fleet-Validierung: `_fleet_put_config_handler` prüft `base_sha256`, ruft `apply_config_ops` + `_assert_project_sections_writable` + `_validate_project_document`; Gate-Kette (Write-Token, `allow-remote-write`, Liveness, Nonce) unverändert | `admin-server.py:7656-7707`; `docs/api/fleet-api-reference.md:277-312`; `docs/howto/fleet-server.md:918-1027` |
| Fleet-UI: generischer Ops-Editor (`set`/`delete`, JSON-Wert, Pfad-Regex, ≤20 Ops), kein strukturiertes Formular; `fleet-status-v1` hat kein Komplexitäts-/Routing-Feld | `docs/ui/fleet-ui.html:1211-1334`; `docs/api/fleet-api-reference.md:338-376` |
| Hilfssystem: Help-IDs in `docs/api/admin-ui-reference.md` (`<!-- help-id: … -->`) + Route→Help-ID-Map | `admin-ui-reference.md:10,121-125`; `admin-ui.html:13221-13273` |
| Orchestrator-Templates sind in mehreren Tests gepinnt (Worker-Report, Handback, Active-Set-Prose, Dispatch, Provider-Transforms) | z. B. `tests/test_orchestrator_worker_report_contract.py:27`, `tests/test_orchestrator_handback_contract.py:69`, `tests/test_provider_agnostic_dispatch.py:983` |
| Keine Abwärts-Sperre der Klassifikation (G-15) | `docs/process-capability-gaps.md:112,130` |

**Widerspruch im Wort „complexity" (festhalten, kein Befund):** `orchestrator.md:77` nennt bereits einen „Complexity gate (simplest adequate level)" als Routing-Heuristik; das ist kein Level-System. Das neue `complexity` (C-Stufen) muss davon begrifflich getrennt werden (O10).

## 3. Ziel / Nicht-Ziele

**Ziel**

1. **Komplexität von Task-Größe trennen:** `C1–C4` beschreibt die **inhaltliche Schwierigkeit** der Aufgabe und steuert ausschließlich Modell-Tier-Kandidaten; `S/M/L/XL` bleibt Prozessgröße (Spec/Plan/Review-Gates, Rollenwahl).
2. **Rollen-Tier-Floor (und optional Cap) nur bei expliziter Angabe:** `min_tier`/`max_tier` sind optional; **kein Default-Floor für alle Rollen**. Ist ein Bound gesetzt, gewinnt es gegen Komplexität, direkte Modelle und Overrides unter den Floor; ist nichts gesetzt, gibt es keine Untergrenze.
3. **Auflösungsformel (mit Lauffähigkeits-Fallback):** `effective_tier = clamp(target_tier(complexity), role.min_tier?, role.max_tier?)` — nicht gesetzte Bounds werden ignoriert. Fehlt ein gewünschtes Tier oder ein Modell-Rang (nicht in Provider-Map/Modell unranked), gilt das **nächstniedrige verfügbare Tier** (lauffähig bleiben) statt Fehler/Skip; unbekannte Modellnamen bleiben ERROR (O16).
4. **Direkte Modellnamen je Stufe:** Eine Stufe darf statt/nach Tier-Kandidaten auch konkrete Modell-IDs nennen; direkte Modelle haben Vorrang vor Tier-Kandidaten, müssen aber denselben (expliziten) Floor-/Cap-/Security-Guards genügen; Rang über Modell→Tier-Ableitung, unranked → WARN + Fallback auf nächstniedriges verfügbares Tier.
5. **Free-Tier aus dem vorhandenen OMR-Pool** nutzbar machen: C1/C2 bevorzugen `free-models`, C3/C4 `preferred-models`; Security-Regeln (`ignore-free`, `allow-free-for-security`) und expliziter Rollen-Floor schlagen Free; Free-Modelle sind auch als direkte Modellnamen zulässig.
6. **Vollständig in der Admin-UI bedienbar:** Komplexitätsstufen, Tier-Mappings, direkte Modelllisten, Rollen-`min_tier`/`max_tier`, Free-Pool/Prefer-Free und Free-Modelle ohne Hand-Edit; serverseitige Validierung, sichtbare Fehler, Help-IDs.
7. **Fleet-fähig:** `complexity` (und die projektspezifischen Rollen-Floor-Overrides) sind über den bestehenden `put-config`-Pfad mit unveränderter Gate-Kette (Write-Token, `allow-remote-write`, Liveness, Nonce) lesbar/schreibbar und serverseitig validiert; Framework-Defaults in `role-defaults.yaml` bleiben Framework-Config.
8. **Opt-in und byte-identisch by default:** `complexity.mode` Default `off`; ohne Opt-in ändert sich kein gerendertes Artefakt.
9. **Ehrliche Durchsetzungsstufe:** Stufe 1/2 sind advisory/prompt + statisch prüfbare Validierung; harte Laufzeit-Durchsetzung erst nach `runtime_model_override: VERIFIED-RUNTIME`.

**Nicht-Ziele**

- Neue Tier-Stufe oder Änderung der Tier-Leiter (`nano…ultra`) — OMR-Freeze (ADR 0010 `:126-154`).
- Echte Laufzeit-Modellwahl ohne Provider-Capability (`runtime_model_override` bleibt Gate).
- Ersetzen der `S/M/L/XL`-Klassifikation oder der Spec/Plan-Gates.
- Automatisches Entdecken/Verifizieren von Free-Modellen oder Netzwerkzugriff beim Sync.
- Neues Admin-UI-Framework oder zweite Konfigurationsquelle neben `.meta-config/project.yaml` + Framework-Configs.
- Änderung des Fleet-Wire-Protokolls, neuer Fleet-Befehlstyp oder Aufweichen von Nonce/Write-Gate/`REMOTE_NEVER_WRITABLE`.
- Schreiben von Framework-Config (`role-defaults.yaml`) über Fleet `put-config`.
- Implementierung in diesem Dokument.

## 4. Komplexitätsmodell C1–C4 (die trennende Achse)

**Definition.** Die Komplexitätsstufe beschreibt, **wie schwierig** eine Aufgabe für ein Modell ist (Geltungssicherheit, Tragweite, Reversibilität, Semantik), nicht **wie viele** Dateien sie berühren. Sie ist damit orthogonal zur Task-Size:

| | Task-Size S/M/L/XL | Task-Complexity C1–C4 |
|---|---|---|
| Frage | Wie viel Prozess braucht die Aufgabe? | Wie schwierig ist die Aufgabe für ein Modell? |
| Quelle | Dateizahl + F7 (`spec-plan-workflow.md:25-52`) | messbare Signale + Orchestrator-Bestätigung |
| Steuert | Spec/Plan/Review-Gates, Rollenwahl (§4) | Tier-Kandidaten/Modell-Kandidaten (§5, §7), Free-Pool-Präferenz |
| Zeitpunkt | Orchestrator-Klassifikation vor Dispatch | Orchestrator-Envelope; statisch nur Floor/Cap |

**Stufen mit messbaren Definitionen:**

| Stufe | Name | Messbare Kriterien (alle zutreffend = Stufe) | Typische Beispiele | Tier-Kandidaten (Vorschlag) |
|---|---|---|---|---|
| **C1** | mechanical | lokal in einer Datei/Subsystem · vollständig reversibel · keine Verhaltens-/Vertragsänderung · keine Schema-/Security-Berührung · Lösung mechanisch ableitbar (Rename, Format, Doku, Version) — **auch bei vielen Dateien** | Tippfehler, Formatierung, COPY-Änderung, Doku-Update | `[nano, fast]` (free bevorzugt) |
| **C2** | standard | klar umgrenzt in **einem** Subsystem · bestehendes Muster wird erweitert · lokaler Test genügt · reversibel · keine öffentliche Contract-/Schema-/Security-Grenze | Bugfix mit Regressionstest, neue Option in bestehendem Modul, neue Rolle nach Vorlage | `[fast, balanced]` (free bevorzugt) |
| **C3** | complex | überschreitet die Subsystem-/Komponentengrenze **oder** nicht-triviale Logik (Nebenläufigkeit, Performance, Persistenz/Migration mit Rollback) **oder** mehrere gekoppelte Änderungen mit Designentscheidung · nicht rein lokal | neuer Config-Key über Resolver+Validator+Schema, neue Rolle mit Envelope-Vertrag, Refactoring mit Musterwechsel | `[balanced, powerful]` |
| **C4** | critical | öffentliche Schnittstelle/Contract **oder** Datenmodell/Schema **oder** Security-/Auth-/Krypto-/Secret-Grenze **oder** irreversibler Datenverlust **oder** Framework-weite Invariante | Schema-Breaking-Change, Auth-Pfad, Secret-Handling, Datenmigration ohne Undo | `[powerful, max]` |

**Messbare Signale (deterministische Vorstufe):**

| Signal | Quelle | Wirkung |
|---|---|---|
| Dateipfade enthalten `security`, `auth`, `crypto`, `secret`, `migration` | Task-Envelope `refs` / betroffene Dateiliste | mindestens C4 |
| Schema-/Contract-Datei betroffen (`*.schema.json`, `contract*`, `api*`) | Dateiliste | mindestens C4 (deckt sich mit F7, `spec-plan-workflow.md:43-52`) |
| Dateizahl / Subsystem-Anzahl | Dateiliste | C3, wenn >1 Subsystemgrenze; C1 bleibt bei „rein mechanisch + reversibel" auch bei 20 Dateien |
| Tests betroffen (Semantik, nicht nur Pfad) | Dateiliste | mindestens C2 |
| Nur Doku/Kommentar/Formatierung, ein Subsystem, reversibel | Dateiliste + Diff-Typ | C1 |
| Keine Signale erkennbar | — | Fail-safe `default_level` (Vorschlag C2) |

**Zweistufige Klassifikation (Vorschlag):**

1. **Deterministischer Vorschlag:** Der Orchestrator wertet die Signaltabelle gegen die Task-Dateiliste/Pfade aus und erhält einen **Vorschlag** `C*`.
2. **Bestätigung:** Der Orchestrator bestätigt/überschreibt die Stufe im Delegations-Envelope: `payload.complexity: C1|C2|C3|C4` plus `payload.complexity_reason: <kurz>` (Pflicht bei Abweichung vom Vorschlag).
3. **Fail-safe:** `complexity` fehlt, ist unbekannt oder `complexity_reason` fehlt bei Abweichung → `default_level` (Vorschlag **C2**, im Zweifel höher). Niemals still niedriger als der deterministische Vorschlag (deckt G-15-Forderung der Abwärts-Sperre, `process-capability-gaps.md:112`).
4. **Eskalation:** Scheitert ein Dispatch am Modell (Review rot, ESCALATE-Card `repeated_failure`, `orchestrator.md:193-197`), darf der nächste Dispatch nur **nach oben** eskalieren (C-Stufe +1 bis C4 oder `tier_override` ≥ expliziter Floor, falls gesetzt; max. 1 Eskalation/Task; `principal-developer` bleibt Last-Resort, O8).

## 5. Direkte Modellnamen je Komplexitätsstufe (an den Tiers vorbei)

**Idee.** Eine Stufe darf neben Tier-Kandidaten auch **konkrete Modell-IDs** nennen — z. B. ein Free-Modell, das in keinem Tier-Mapping auftaucht (`opencode-go/subq-savant-1.4-free`). Die Listen sind additiv, nicht exklusiv: `tiers` und `models` dürfen gemischt vorkommen.

**Format (Vorschlag):**

```yaml
complexity:
  mode: classify
  default_level: C2
  levels:
    C1:
      tiers: [nano, fast]
      models:
        - opencode-go/subq-savant-1.4-free
        - {model: opencode-go/deepseek-v4.1-flash, tier: balanced}
      prefer_free: true
    C2:
      tiers: [fast, balanced]
      models: []
      prefer_free: true
    C3:
      tiers: [balanced, powerful]
      models: [opencode-go/deepseek-v4-pro]
    C4:
      tiers: [powerful, max]
      models: []
```

- `levels.<C>.tiers`: Liste abstrakter Tier-Token (wie §7).
- `levels.<C>.models`: Liste aus String (Modell-ID) oder Objekt `{model, tier?}`; `tier` ist optionaler **Tier-Hinweis** für Floor-/Cap-Ranking (siehe unten), kein Abkürzungs-Tier.
- `prefer_free`: Free-Pool-Präferenz innerhalb der Stufe (Default true für C1/C2, false für C3/C4).
- Modell-IDs werden provider-agnostisch deklariert; **ein** Modell gilt für den Provider, in dessen effektivem Pool es auflösbar ist. Andere Provider überspringen es (Finding/Info, siehe unten). Optional kann eine Stufe später provider-gescopte Listen erhalten (O13).

**Precedence (Gesamt):**

```
direkte Modellnamen (models, in Listenreihenfolge)
  > Tier-Kandidaten (tiers, in Listenreihenfolge; Free-Präferenz bei C1/C2)
  > Rollen-Tier (role-defaults.yaml → roles.<role>.model)
```

Jeder Kandidat wird gegen **dieselben** Guards geprüft; der erste **eligible** Kandidat gewinnt. **Explizit gesetzte** Rollen-Bounds stehen über allen drei Quellen (D3/D6); ohne gesetzte Bounds gibt es keine Floor-/Cap-Beschränkung (O3/O4):

- `role_min_tier`/`role_max_tier` werden nur berücksichtigt, wenn sie explizit konfiguriert sind (Framework-Liste oder Projekt-Override); sonst bleiben sie `None`.
- **Tier-Kandidat:** Ist der gewünschte Tier nicht gesetzt/verfügbar (nicht in Provider-`model-tiers`/Preset auflösbar), wird er **nicht** zum Fehler: es gilt das **nächstniedrige verfügbare Tier** (Abwärtssuche bis ≥ expliziter `min_tier`, falls gesetzt; ohne `min_tier` bis `nano`). Ein expliziter `max_tier` kappt nach oben; `clamp_tier_to_floor_cap(kandidat, floor, cap)`.
- **Direktes Modell:** Ein konkretes Modell lässt sich nicht „klemmen" (es ist keine Stufe) — es ist eligible, wenn sein **abgeleiteter Rang** im ggf. explizit gesetzten `[floor, cap]` liegt; ist es unranked (oder außerhalb explizit gesetzter Bounds), wird es mit WARN/Audit **übersprungen** und die Auflösung fällt auf das **nächstniedrige verfügbare Tier** zurück (nie Fehler/Skip ohne Fallback; Ausnahme: unbekannter Modellname = Load-ERROR, O16). Ohne explizite Bounds ist ein bekanntes, rankbares Modell stets eligible.

**Modell→Tier-Rang (heute nicht vorhanden — neu zu definieren):**

`model_resolution` löst nur Tier→Modell auf (`model_resolution.py:56-110`); `_effective_model_pool` liefert Modell→Quelle `free`/`preferred`/`tier` (`delegation_syntax.py:816-885`), keinen Rang. Doku-Meinung: konkrete Modell-IDs tragen keine intrinsische Ordnung (`delegation_syntax.py:666-668`). Daher braucht der Floor-/Cap-Check eine **Modell-Tier-Ableitung**, in dieser Reihenfolge:

1. **Expliziter Hinweis `tier`** am Eintrag (`{model: …, tier: balanced}`) oder — für Pool-Einträge — ein künftiges optionales `tier`-Feld am Collector-Eintrag (Schemaerweiterung; O12). Der Hinweis ist eine **Deklaration**, kein Mapping; er wird gegen `_KNOWN_TIERS` validiert.
2. **Ableitung aus dem Provider-Tier-Mapping (Reverse-Lookup, wohlwollend):** Suche alle Tier-Schlüssel in `ai-providers.yaml → providers.<P>.model-tiers`, `provider-tier-overrides` und der aktiven Preset-Provider-Tiers, deren Modell nach `apply_model_format` gleich `<model>` ist; der **höchste** so erreichte Tier ist der Rang. Begründung: `opencode-go/deepseek-v4.1-flash` ist auf `nano`, `fast`, `balanced`, `powerful` gemappt (`ai-providers.yaml:740-745`) — der niedrigste Match (`nano`) würde korrekt geroutete `balanced`-Rollen fälschlich unter Floor drücken; der höchste Match bildet ab, „was der Provider mit diesem Modell in dieser Rolle ausliefert".
3. **Kein Rang ableitbar** (z. B. neues Free-Modell nicht in `model-tiers`): Modell ist **unranked**. O16: WARN `complexity.model-unranked` + Kandidat überspringen; die Auflösung fällt auf das **nächstniedrige verfügbare Tier** zurück (lauffähig bleiben, O3/O4); nur mit `tier`-Hinweis (Quelle 1) ist das Modell für Bound-Prüfungen rankbar. Kein stilles Durchwinken, kein Abbruch.

**Free-Erkennung für direkte Modelle:**

- **Autoritativ** ist die Zugehörigkeit zum effektiven `free-models`-Pool des Providers (Projekt-Override ersetzt Registry-Liste ganz, `model_resolution.py:200-227`) — dieselbe Quelle, die `_effective_model_pool` bereits als `free` labelt (`delegation_syntax.py:816-885`).
- **Bestätigung** über `config/pricing-overlay.yaml`: `input == 0` und `output == 0`; sonst `model-collector.free-priced` (vorhanden).
- **Kein** Präfix- oder Namensmuster (z. B. `-free`) als Free-Kriterium; kein 0-Preis allein ohne Pool-Mitgliedschaft (verhindert Überraschungen bei 0-Preis-Modellen außerhalb des Pools).
- Steht ein direktes Modell sowohl im `free-models`-Pool als auch in `model-tiers`, gilt die konservative Quelle `free` (wie `_effective_model_pool`).
- `ignore-free: true` blendet Pool-Mitglieder als `free` aus; ein Modell, das zusätzlich im Tier-Mapping steht, bleibt dann nur über seinen Tier-Rang erreichbar.

**Validierung (fail-closed, Server + Sync):**

| Prüfung | Ebene | Ergebnis |
|---|---|---|
| `levels.<C>.models` ist Liste; Eintrag ist nicht-leerer String oder `{model, tier?}` mit bekanntem Tier | Load/Schema | ERROR `complexity.invalid` / `complexity.tier-unknown` |
| Modell-ID ist im effektiven Pool **mindestens eines** aktiven Providers bekannt (Registry `model-tiers`/`model-aliases`/`free-models`/`preferred-models`, Projekt-Overrides `provider-tier-overrides`/`model-overrides`/`orchestrator.provider-overrides.<P>`) | Load-Validator (gegen `load_providers_config` + Projekt-Config) | ERROR `complexity.model-unknown` (unbekannte/vertippte Modellnamen fail-closed) |
| Modell ist für Ziel-Provider P nicht auflösbar (nur bei anderem Provider bekannt) | Consistency / Auflösung | INFO/WARN `complexity.model-foreign-provider`; für P übersprungen, Fallback nächstniedriges verfügbares Tier |
| Kein Rang ableitbar (weder `tier`-Hinweis noch Reverse-Lookup) | Consistency + Auflösung | WARN `complexity.model-unranked`; Kandidat übersprungen, Fallback nächstniedriges verfügbares Tier (mit `tier`-Hinweis nutzbar) |
| Rang unter explizit gesetztem `min_tier` oder über explizit gesetztem `max_tier` | Auflösung/Override-Guard | Kandidat übersprungen + Audit `complexity.model-below-floor` / `complexity.model-above-cap`; expliziter `tier_override`/`model_override` → Reject; ohne gesetzte Bounds keine Prüfung |
| Security-kritische Rolle + Free-Quelle + `allow-free-for-security: false` | Auflösung (bestehender Guard) | Kandidat übersprungen / Override-Reject `model-routing.security-free-blocked` (bzw. `complexity.security-free-blocked`) |
| `ignore-free: true` und Eintrag nur Free | Auflösung | Kandidat nicht eligible; Fallback nächster Kandidat; ggf. `complexity.free-unavailable` |
| Leere `models` + leere `tiers` einer Stufe | Load-Validator | ERROR `complexity.level-empty` |
| Fehlender/ungültiger Tier-Wert oder Modell unranked | Auflösung | **kein ERROR/Skip ohne Fallback:** nächstniedriges verfügbares Tier (lauffähig); WARN/Audit; unbekannter Modellname bleibt ERROR |

**Audit.** Jede Auflösung schreibt im Tracker: `complexity=C# candidate=<model|tier> effective=<model|tier> source=model|tier|free|preferred (fallback: next-lower-tier; skipped: <reason>)`.

**Optionen mit Trade-offs (direkte Modelle):**

- **Option A — `models`-Liste je Stufe, vor `tiers`, mit Rang-Ableitung über `tier`-Hinweis/Reverse-Lookup; unranked → WARN + Fallback auf nächstniedriges verfügbares Tier (entschieden, O12/O16 + O3/O4).**
  - **Pro:** maximale Freiheit (Free-Modell ohne Tier-Mapping direkt nutzbar), explizite Guards bleiben über Rang-Check erhalten; kein neues Tier; deterministisch; lauffähig auch bei Lücken.
  - **Contra:** Rang-Ableitung ist eine neue Regel (Reverse-Lookup mehrdeutig → wohlwollend höchster Treffer); unranked Modelle brauchen `tier`-Hinweis für Bound-Prüfung, laufen sonst per Fallback.
  - **Bewertung:** **Träger der Empfehlung.**
- **Option B — Nur direkte Modelle (Tiers abschaffen).**
  - **Pro:** ein Mechanismus.
  - **Contra:** verliert Provider-Portabilität (Modell-IDs sind provider-spezifisch), bricht `model_range`/Preset-Denken, widerspricht OMR-Freeze.
  - **Bewertung:** abgelehnt.
- **Option C — Direkte Modelle nur als `{model, tier, source}`-Objekte (expliziter Rang Pflicht).**
  - **Pro:** keine Ableitungs-Mehrdeutigkeit; Floor-Check trivial.
  - **Contra:** jeder Eintrag muss einen Tier-Rang wiederholen, der evtl. schon im Provider-Mapping steht; Pflegeaufwand; unranked Free-Modelle brauchen trotzdem eine Angabe.
  - **Bewertung:** als **Pflicht** abgelehnt, als optionaler **`tier`-Hinweis** in Option A übernommen.

## 6. Optionen mit Trade-offs

### 6a) Komplexitätsstufen: Anzahl und Benennung

- **Option A — 4 Stufen `C1 mechanical / C2 standard / C3 complex / C4 critical` (Vorschlag).**
  - **Pro:** deckt die Spanne von mechanisch bis sicherheitskritisch; C4 entspricht exakt den bereits etablierten F7-Kriterien (Contracts/Schema/Subsystemgrenze, `spec-plan-workflow.md:43-52`) und die Sicherheitskritik ist explizit; vier Stufen mappen auf 4 Tier-Paare ohne Überlappungsdruck.
  - **Contra:** Klassifikation braucht Übung; Grenze C2/C3 muss an der Subsystemgrenze sprachlich scharf bleiben.
  - **Bewertung:** **Träger der Empfehlung.**
- **Option B — 3 Stufen (low/mid/high).**
  - **Pro:** weniger Entscheidungsaufwand.
  - **Contra:** C4 (Security/Schema) fällt entweder mit „complex" zusammen (dann verliert die Security-Grenze ihre eigene Stufe) oder braucht doch eine vierte Stufe.
  - **Bewertung:** abgelehnt.
- **Option C — C-Level = S/M/L/XL (eine Achse).**
  - **Pro:** kein neues Vokabular.
  - **Contra:** reproduziert genau die Konfundierung aus Abschnitt 1; S/M/L/XL ist Dateizahl-getrieben und steuert den Prozess.
  - **Bewertung:** abgelehnt (Nicht-Ziel).

### 6b) Mapping Komplexität → Tier

- **Option A — Kandidatenliste + Präferenzreihenfolge, `ultra` zulässig aber nie empfohlen (Vorschlag).**
  - **Pro:** ein Ziel mit Fallback; Tier-Lücken pro Provider sind auflösbar (nächster Tier im Kandidaten-Set); `ultra` bleibt validierbar wie in ADR 0010 P3; Free-Pool-Präferenz passt als explizite erste Präferenz hinein.
  - **Contra:** mehr Datenstruktur (`tiers`-Liste + `prefer_free`).
  - **Bewertung:** **Empfehlung.**
- **Option B — Single-Tier-Mapping `C1→nano`, `C2→fast`, `C3→powerful`, `C4→max`.**
  - **Pro:** minimal.
  - **Contra:** kein Fallback bei Mapping-Lücken; erzwingt sofort einen Tier-Sprung; überspringt `balanced`; Free-Präferenz braucht ein Sonderfeld.
  - **Bewertung:** abgelehnt.
- **Option C — Wiederverwendung der `model_range`-Brackets (`MODEL_RANGE_DEFAULT`) als C-Mapping.**
  - **Pro:** keine zweite Tabelle; `normalize_bracket_to_preset` wiederverwendbar.
  - **Contra:** Brackets sind **Klemmen** (min..max) um einen Tier, keine Kandidatenlisten; die Semantik „Ziel mit Fallback" fehlt; S/M/L/XL-Kalibrierung ist an Developer-Rollen-Fixpunkte gebunden (ADR 0010 P2) und nicht an Modellschwierigkeit.
  - **Bewertung:** abgelehnt; **Mechanik** (`tier_rank`, `normalize_bracket_to_preset`, `clamp_tier_to_range`) wird übernommen, nicht die Tabelle.

### 6c) „Free-Tier"-Begriff

- **Option (a) — Free-Modell-Pool über OMR (`free-models`, Quellentoken `free`).**
  - **Pro:** existiert vollständig (`model_resolution.py:142-262`), provider-agnostisch, bereits mit `ignore-free`, `allow-free-for-security`, `model-collector.free-priced` und 0-Preis-Overlay ausgestattet; Project-Override pro Provider möglich; `best_for` als Entscheidungshilfe.
  - **Contra:** ist ein **Pool**, kein Rang-Tier; „free" ist keine Ordnungsstufe — Kombination mit Floor/Complexity muss explizit definiert werden.
  - **Bewertung:** **Empfehlung.**
- **Option (b) — Neue Pseudo-Tier-Stufe `free` unter `nano`.**
  - **Pro:** sichtbar in der Tier-Leiter, `clamp`-fähig mit Ranking.
  - **Contra:** bricht den OMR-Freeze (keine Änderung an `_TIER_SEQUENCE`/`_KNOWN_TIERS`, ADR 0010 `:126-154`); Quellentokens sind **absichtlich keine Tiers** (`model_resolution.py:32-34`); ein Preis-Merkmal ist kein Fähigkeits-Rang; Model-Tiers pro Provider sind statische Abbildungen, Free ist eine Pool-Eigenschaft.
  - **Bewertung:** abgelehnt.
- **Option (c) — Provider-spezifisches Free-Profil/Flag.**
  - **Pro:** maximale Kontrolle pro Provider.
  - **Contra:** verletzt `provider-agnostic` (Provider-Unterschiede nur über Config-Daten/Capabilities, nie `if provider == …`); dupliziert die OMR-Collector-Mechanik; kein Cross-Provider-Wiedergebrauch.
  - **Bewertung:** abgelehnt.

### 6d) Preis-/Kostenbegriff für Free

- **Option A — Kuratierte Liste + 0-Preis-Regel in `pricing-overlay.yaml` (Vorschlag).**
  - **Pro:** prüfbar (`model-collector.free-priced`, `model_routing.py:21,73`); kein Netz zur Sync-Zeit; deterministisch.
  - **Contra:** Pflegeaufwand bei neuen Modellen.
  - **Bewertung:** **Empfehlung.**
- **Option B — Automatische Preisabfrage zur Sync-Zeit.**
  - **Pro:** immer aktuell.
  - **Contra:** Netz-Abhängigkeit, nicht deterministisch, widerspricht Offline-/Byte-Stabilität; keine Capability/Verifikation für Runtime.
  - **Bewertung:** abgelehnt.

### 6e) Admin-UI-Integration

- **Option A — Dedizierte View `/project/complexity` + Erweiterung der bestehenden Routing-/Role-defaults-Views + `model_range`-Matrix; Roh-JSON bleibt Fallback (entschieden, O11).**
  - **Pro:** benutzbar ohne YAML-Kenntnis; nutzt bestehende Muster (`saveProjectSection`, `a11yField`, Default/Override-Badge, Dry-run); Validierung serverseitig mit klarer Fehlermeldung; Help-IDs nach etabliertem System (`docs/api/admin-ui-reference.md` + `routeMap`).
  - **Contra:** neue View + Guard + Help-Einträge (~300–500 Zeilen JS/HTML + Tests).
  - **Bewertung:** **Empfehlung.**
- **Option B — Roh-JSON-Editor für den `complexity`-Block (wie generischer Section-Editor).**
  - **Pro:** minimaler Aufwand.
  - **Contra:** „nicht alles in der Admin-UI bedienbar" im Sinne des Auftrags (Tier-/Modell-Dropdowns, Floor-Validierung, Free-Pool-Bezug fehlen); Tippfehler erzeugen erst beim Speichern/Server-Fehler; kein Help.
  - **Bewertung:** nur als Fallback, nicht als Erfüllung.
- **Option C — Neue UI-Komponente außerhalb `admin-ui.html`.**
  - **Pro:** Isolierung.
  - **Contra:** bricht Single-UI-Konvention, doppelter Auth-/API-Pfad.
  - **Bewertung:** abgelehnt.

### 6f) Fleet-Schreibbarkeit neuer Keys

- **Option A — `complexity` und `routing-overrides` über bestehenden `put-config`-Pfad erlauben, mit serverseitigem Validierungs-Guard (entschieden, O14).**
  - **Pro:** Fleet bleibt einziger Remote-Verteilkanal; Gate-Kette (Write-Token, `allow-remote-write`, Liveness, Nonce) und `base_sha256`/Roundtrip-Schutz bleiben unverändert; `_validate_project_document` ist bereits gemeinsamer Validierungspunkt von Admin-UI und Fleet (`admin-server.py:6554-6561,7690-7694`); Allowlist-Erweiterung ist explizit entworfen (`fleet_client.py:74-78`).
  - **Contra:** Remote-Schreiben sicherheitsrelevanter expliziter Floors braucht strengen Guard (Floor nicht unter explizit gesetzten Framework-Floor senkbar; unbekannte Modelle/Stufen ablehnen).
  - **Bewertung:** **Empfehlung.**
- **Option B — `complexity` remote-schreibbar, `routing-overrides` bleibt gesperrt (alternativ).**
  - **Pro:** Rolle-Floors nur lokal/Admin-UI setzbar; kleinerer Blast Radius.
  - **Contra:** Fleet kann projektspezifische Rollen-Floors nicht verteilen; Rolle-Floor-Overrides müssten dann dupliziert in `complexity` landen (schlechter Schnitt).
  - **Bewertung:** als Rückfall-Option (O14).
- **Option C — Beide `REMOTE_NEVER_WRITABLE`.**
  - **Pro:** null Remote-Risiko.
  - **Contra:** widerspricht der Fleet-Fähigkeit; jedes neue Rollen-/Tierkonfig muss manuell auf jeder Instanz gepflegt werden; Admin-UI kann es trotzdem — Sicherheitsgewinn nur relativ zum Write-Token.
  - **Bewertung:** abgelehnt.

## 7. Empfehlung und Entscheidungen

**Kernsatz.** Komplexität `C1–C4` wird eine **eigene, optionale Achse** neben `S/M/L/XL` und bestimmt eine **Kandidatenliste**: zuerst direkte Modellnamen (`models`), dann Tier-Kandidaten (`tiers`, mit Free-Präferenz bei C1/C2). Rollen tragen `min_tier`/`max_tier` **nur wo explizit gesetzt** (kein Default-Floor); gesetzte Bounds gewinnen gegen Komplexität, direkte Modelle, Free und Overrides. Fehlt ein Tier oder ist ein Modell unranked, gilt das **nächstniedrige verfügbare Tier** (lauffähig bleiben); unbekannte Modellnamen bleiben ERROR. Alles ist in der Admin-UI bedienbar (inkl. `model_range`-Matrix und Role-defaults-Spalten) und über Fleet `put-config` (mit Validierungs-Guard) verteilbar; Free-Tier heißt OMR-Pool, nicht neue Tier-Stufe.

```
DECISION D1
context: S/M/L/XL konfundiert Aufwand (Dateizahl) mit Modellschwierigkeit.
choice: Neue Achse C1–C4 (mechanical/standard/complex/critical), orthogonal zu S/M/L/XL; Complexity steuert nur Modell-Tier-/Modell-Kandidaten, Size bleibt Prozessachse.
alternatives: 3 Stufen (verliert eigene Security-/Schema-Stufe); C-Level = Size (reproduziert Konfundierung).
consequences: Orchestrator klassifiziert zwei Achsen; Templates/Envelope tragen die neue Stufe; bestehende S/M/L/XL-Gates bleiben unverändert.
```

```
DECISION D2
context: Wie wird aus C-Level ein Tier, ohne Provider-Lücken oder Tiersprünge zu erzwingen?
choice: Kandidatenliste je Stufe (Default C1 [nano,fast], C2 [fast,balanced], C3 [balanced,powerful], C4 [powerful,max]) mit Wiederverwendung von tier_rank/clamp; ultra zulässig, nie empfohlen.
alternatives: Single-Tier-Mapping (kein Fallback, überspringt balanced); Wiederverwendung der model_range-Brackets (Klemme statt Kandidatenliste, falsche Kalibrierung).
consequences: Einheiten bleiben Leiter-Token; Lücken werden deterministisch zum nächsten vorhandenen Tier aufgelöst; Tabelle in tier_mapping.py als einzige Quelle.
```

```
DECISION D3
context: Rollen-Tier-Floors/Caps sollen nur dort greifen, wo sie ausdrücklich gewünscht sind; fehlende Tier-Mappings dürfen den Betrieb nicht blockieren.
choice: roles.<role>.routing.min_tier/max_tier sind optional und nur explizit gesetzt wirksam — kein Default-Floor für alle Rollen; Framework-Defaults optional/nur explizit gelistet, die fünf Schutz-Floors (security-auditor, ai-security-guardian, se-architect, se-critic: powerful; code-reviewer: balanced) sind nur offener Vorschlag, nicht Default. Gesetzte Bounds gewinnen gegen Komplexität/direkte Modelle/Free; Overrides unter einen gesetzten Floor werden abgelehnt; min_tier <= max_tier. Fehlt ein gewünschtes Tier/Modell-Rang → nächstniedriges verfügbares Tier (lauffähig); unbekannter Modellname bleibt ERROR.
alternatives: Default-Floor für jede Rolle (vom User verworfen, blockiert unnötig); nur tier-override-policy.security-critical-roles (deckt nur zwei Rollen und nur Downgrade über tier_override); nur model_range.
consequences: Keine Rolle wird durch Framework-Default eingeschränkt (byte-identisch); Rollen ohne explizites min_tier sind nach unten offen; Rank-/Provider-Lücken führen zum Abwärts-Fallback statt Fehler/Skip.
```

```
DECISION D4
context: Free-Modelle sind vorhanden, aber weder mit Komplexität noch mit Rollen-Floors gekoppelt.
choice: Free bleibt der OMR-Pool free-models (Quellentoken free); C1/C2 bevorzugen free, C3/C4 preferred-models; Security/free-Regeln und expliziter Floor schlagen free; kein Free-Modell → Fallback auf nächsten Kandidaten (Modell/Tier), nie unter expliziten Floor, sonst nächstniedriges verfügbares Tier.
alternatives: Pseudo-Tier free unter nano (bricht OMR-Freeze, Preis != Rang); Provider-Freeprofil (provider-spezifischer Branch).
consequences: Keine Tier-Leiter-Änderung; free-Einträge werden über free-models + pricing-overlay (0/0) gepflegt; Fallback und Findings sind deterministisch.
```

```
DECISION D5
context: Sync kennt die einzelne Aufgabe nicht und kann Komplexität nicht durchsetzen.
choice: Optionale Config complexity.{mode,default_level,levels}; Default off → byte-identisch; Stufe 1/2 advisory (Envelope + Floor-Guard + Logging + statische Findings); harte Runtime-Durchsetzung erst mit runtime_model_override: VERIFIED-RUNTIME.
alternatives: Sofortige harte Durchsetzung im Sync (kennt Task nicht, müsste raten); kein Envelope-Feld (keine Nachvollziehbarkeit).
consequences: Ehrliche Erwartung: ohne Runtime-Capability ist die Wirkung Prompt-Guidance; der Runtime-Spike ist explizites Gate (O6).
```

```
DECISION D6
context: Rollen-Floors und model_range (#960) klemmen beide Tiers.
choice: Schichten klar trennen: role.min_tier/max_tier = optionaler Rollen-Schutz (nur explizit gesetzt); model_range = Projekt-Tier-Klammer je size_class (Cap/Envelope, Sync-Zeit); Komplexität = Task-Ziel (Dispatch). Reihenfolge: Ziel → explizite Rollen-Bounds → model_range-Clamp; Konflikt meldet complexity.floor-range-conflict.
alternatives: model_range in Rollen-Floor aufgehen lassen (verliert Projekt-Policy und #960-Kompatibilität); Komplexität vor explizitem Floor (Sicherheitslücke).
consequences: Bestehende model_range-Semantik bleibt; ignore-tiers deaktiviert den Tier-Pfad und damit Complexity-Tier-Effekt (Finding complexity.inert); ohne gesetzte Rollen-Bounds ist der Rollen-Schutz ein No-op.
```

```
DECISION D7
context: Manche Modelle (z. B. Free-Modelle) sollen direkt je Komplexitätsstufe wählbar sein, ohne Umweg über provider-spezifische Tier-Mappings.
choice: levels.<C>.models (String oder {model, tier?}) hat Vorrang vor levels.<C>.tiers und Rollen-Tier; Modell muss bekannt sein (sonst ERROR); Rang = tier-Hinweis > höchster Reverse-Lookup in model-tiers/Preset; unranked oder außerhalb explizit gesetzter Bounds → WARN + überspringen + Fallback auf nächstniedriges verfügbares Tier (nie Fehler/Skip ohne Fallback); Free-Erkennung über free-models-Pool + 0-Preis-Overlay, Security-Guard bleibt.
alternatives: nur Direktmodelle (bricht Portabilität/OMR-Freeze); Pflicht-{model, tier, source}-Objekte (Pflegeaufwand, keine Ableitung). 
consequences: Free-Modelle ohne Tier-Mapping brauchen einen tier-Hinweis nur für Bound-Prüfungen, laufen sonst per Fallback; Audit nennt fallback/skipped-Grund.
```

```
DECISION D8
context: Der User verlangt vollständige Bedienbarkeit in der Admin-UI; heute fehlen model_range und complexity, Rollen-routing-Felder sind flach.
choice: Neue Route /project/complexity (mode, default_level, pro Stufe tiers/models/prefer_free) + Erweiterung der Routing-View um min_tier/max_tier-Overrides (routing-overrides.roles.<role>) + role-defaults-Superadmin-Tabelle um routing.min_tier/max_tier; Saves über bestehende PUT /api/config/project/section und saveProjectSection; neuer Server-Guard _guard_complexity_write (analog #783/_guard_orchestrator_model_routing_write) in Partial- und Voll-Dokument-Pfad; Help-IDs in admin-ui-reference.md + routeMap.
alternatives: nur Roh-JSON (erfüllt Auftrag nicht, Tippfehler-Risiko); neue UI-Komponente außerhalb admin-ui.html (bricht Konvention).
consequences: Validierung serverseitig mit HTTP 400 + Feldname, UI zeigt err.message in Toast/Status (keine stillen Fehler); Help-ID-/Test-Pflichten; model_range sollte dieselbe View/Guard-Logik nutzen (sonst zweite Lücke).
```

```
DECISION D9
context: Fleet put-config kann heute weder complexity noch routing-overrides schreiben; role-defaults ist Framework-Config und nicht Teil von project.yaml.
choice: complexity und routing-overrides werden in REMOTE_WRITE_ALLOWLIST und PROJECT_WRITABLE_SECTIONS aufgenommen und über den bestehenden put-config-Pfad (unveränderte Gate-Kette) mit serverseitigem Guard validiert; role-defaults-Bounds bleiben ausschließlich Framework-/Super-Admin-Config, projektspezifische Overrides laufen über routing-overrides (validiert; nicht unter einen explizit gesetzten Framework-Floor). _validate_project_document ruft künftig auch _guard_complexity_write und _guard_routing_overrides_write (Lücke im Voll-Dokument-Pfad schließen). Fleet-UI bleibt generischer Editor + Fehleranzeige, kein neues Protokoll-/Statusfeld (O15).
alternatives: complexity remote-sperren (Widerspruch zu Fleet-Fähigkeit); role-defaults über Fleet schreibbar machen (Framework-Config, Blast Radius, nicht im put-config-Scope); neuer Fleet-Befehlstyp (Protokoll-Churn, unnötig).
consequences: Fleet-UI-Generic-Editor + Fehleranzeige funktioniert ohne Protokolländerung; Tests für Allowlist-Exaktheit/Guard müssen nachgezogen werden; ohne Guard-Erweiterung würde Fleet ungültige Floors/Modelle persistieren (deshalb Guard Pflichtteil von D9).
```

### Precedence-Tabelle

| Rang | Quelle | Wirkung | Bei Widerspruch |
|---|---|---|---|
| 1 | `model-override-all[provider]`, `model-inherit-main-chat[provider]`, Orchestrator-Pin | blasen alles andere | unverändert zu heute (`model_resolution.py:364-422,670-679`) — Floor/Cap sind hier bewusst inert (Framework-Global-/Bypass-Schalter) |
| 2 | `payload.model_override` (konkrete ID) | Einzel-Dispatch-Modell | Pool-Containment + Security-Free-Guard bestehen; Floor ist rang-basiert → konkrete ID ohne Rang, nur Security-Check |
| 3 | `payload.tier_override` | Einzel-Dispatch-Tier | nur innerhalb explizit gesetzter `[role.min_tier, role.max_tier]`, sonst Reject (`complexity.override-below-floor` / `-above-cap`); nicht gesetzte Bounds ignorieren |
| 4 | `tier-overrides.<role>` (Projekt) | statischer Rollen-Tier-Override | wird in explizit gesetzte `[min_tier, max_tier]` geklemmt; unter gesetztem Floor Reject |
| 5a | **direkte Modellnamen** `levels.<C>.models` | erste Präferenz innerhalb Complexity | Rang-Check gegen explizit gesetzte Bounds; unranked/Security-Free/außerhalb Bounds → überspringen + Fallback nächstniedriges verfügbares Tier; unbekannter Modellname = ERROR (O16) |
| 5b | **Complexity-Tier-Ziel** `target_tier(complexity)` / `tiers` | Task-Ziel aus C-Stufe | `clamp` in explizit gesetzte `[min_tier, max_tier]`; Tier nicht verfügbar → nächstniedriges verfügbares Tier (O3/O4) |
| 6 | statischer Rollen-Tier (`role-defaults.yaml` → `roles.<role>.model`, Preset/SE-Focus) | Basis, wenn Complexity `off`/fehlt | `clamp` in explizit gesetzte `[min_tier, max_tier]` (idempotent); ohne Bounds unverändert |
| — | `role.min_tier` / `role.max_tier` | **nur wenn explizit gesetzt** (Framework-Liste oder Projekt-Override); Default: kein Bound (O3/O4) | Gesetzter Floor schlägt Complexity, direkte Modelle, Free, Overrides unter Floor; gesetzter Cap kappt nach oben |
| — | **Lauffähigkeits-Fallback (O3/O4)** | wenn Ziel-Tier nicht gesetzt/verfügbar oder Modell unranked | **nächstniedriges verfügbares Tier** (bis ≥ explizitem Floor, sonst bis `nano`); Audit `fallback=next-lower`; nie Fehler/Skip ohne Fallback; unbekannter Modellname = ERROR |
| — | `model_range`-Clamp (#960) | Sync-Zeit-Projektklammer (nur Rollen mit `size_class`) | bleibt nach Rollen-Bounds; Konflikt = Finding |
| — | `ignore-tiers: true` | Tier-Pfad aus | Complexity-Tier-Ziel inaktiv → `complexity.inert` (WARNING); Floor/Cap-Validierung bleibt |

**Free-Präferenz und Auflösung (Vorschlag):**

- Stufe `C*` → Kandidatenliste: zuerst `levels[C*].models` (in Listenreihenfolge), danach `levels[C*].tiers`.
- Bei C1/C2 (oder `levels[C*].prefer_free: true`): innerhalb der Tier-Kandidaten zuerst aktive **free**-Pool-Einträge auflösen (`_active_collector_models(collectors, "free")`); ist der Pool leer, ignoriert (`ignore-free`) oder blockiert (Security ohne `allow-free-for-security`) → nächster Kandidat der Tier-Liste; **nie unter expliziten Floor**, sonst Abwärts-Fallback auf nächstniedriges verfügbares Tier (O3/O4). Direkte Modelle sind davon unberührt, unterliegen aber demselben Security-Free-Guard.
- Bei C3/C4: `preferred-models`-Pool (bzw. Tier-Kandidaten), `free` nur als letzter Fallback, wenn kein preferred/Tier auflösbar und Rolle/Floor es erlaubt.
- Kein auflösbarer Kandidat → laufzeit-advisory: `model-tier.unmapped` + Finding `complexity.free-unavailable`/`complexity.no-candidate`; statisch unverändert das geklemmte Rollen-Tier.

## 8. Free-Tier — wie man ihn konkret baut

**Bausteine (bereits vorhanden, unverändert zu nutzen):**

1. **Pool-Deklaration** pro Provider in `config/ai-providers.yaml` → `providers.<P>.free-models` (Eintrag `{model, best_for}` oder String; `best_for` ≤ 120 Zeichen, Schema `project-config.schema.json:3521-3550`). Project-Override: `orchestrator.provider-overrides.<P>.free-models` ersetzt die Registry-Liste **ganz** (`model_resolution.py:200-227`).
2. **Quellentoken `free`** (`model_resolution.py:32-34,87-93`): `free` wählt free-Pool, dann preferred; nie als Tier in die Leiter.
3. **0-Preis-Nachweis** in `config/pricing-overlay.yaml` (`input: 0.0`, `output: 0.0`); `model-collector.free-priced` meldet free-Einträge mit Preis > 0 (`model_routing.py:21,73`).
4. **Security-Schalter** `ignore-free: false`, `allow-free-for-security: false` (Default), `_security_critical_roles()` aus `tier-override-policy.security-critical-roles` (`role-defaults.yaml:2698-2703`); Free für Security-Rollen nur mit Opt-in + WARNING `model-routing.security-free-optin`.
5. **Konsistenz-Findings** in `scripts/lib/consistency/model_routing.py` (WARNING/INFO-Kanal, kein neuer ERROR-Kanal).
6. **Direkte Modellnamen** (§5) dürfen auf Free-Modelle zeigen; Free-Erkennung läuft über Pool-Mitgliedschaft + 0-Preis-Overlay, nicht über das Namenspräfix.

**Konkretes Beispiel — `opencode-go/subq-savant-1.4-free` (neu eintragen, ist heute nicht im Repo):**

```yaml
# config/ai-providers.yaml → providers.Opencode.free-models
free-models:
  - model: opencode-go/subq-savant-1.4-free
    best_for: "Einfache Routine- und Doku-Aufgaben (C1/C2)"
  - model: opencode-go/deepseek-v4.1-flash
    best_for: "Schnelle Routine-Tasks, einfache Bugfixes, Suche"
```

```yaml
# config/pricing-overlay.yaml → opencode-go
opencode-go/subq-savant-1.4-free:
  input: 0.0
  output: 0.0
```

**Hinweise/Pin-Invarianten:** Ein neuer Pool-Eintrag erscheint im gerenderten `ORCH_MODEL_POOL_BLOCK` nur unter `orchestrator.model-routing: orchestrator-decides`; Provider-Registry/Golden-Tests und `model-collector.free-priced` müssen grün bleiben. Provider-Name wird nie im Code gebrancht (`provider-agnostic`); „free" ist ausschließlich Config + 0-Preis-Overlay. Kuratierung ist Absicht: keine automatische Modell-Erkennung, kein Netz zur Sync-Zeit. Für die direkte Verwendung mit explizitem Bound entweder einen `tier`-Hinweis im `complexity`-Eintrag geben (z. B. `{model: opencode-go/subq-savant-1.4-free, tier: balanced}`) oder das unranked Modell wird mit WARN übersprungen und der Abwärts-Fallback greift (§5, O16).

**Free-Eligibility-Kriterien (Vorschlag):**

| Kriterium | Pflicht? | Beleg/Prüfung |
|---|---|---|
| 0-Preis in `pricing-overlay.yaml` (`input` + `output` = 0) | ja (für free-Pool) | `model-collector.free-priced` |
| Mitgliedschaft im effektiven `free-models`-Pool | ja (für Free-Erkennung) | `resolve_model_collectors` / `_effective_model_pool` |
| Modell im Provider-Namensraum auflösbar (Provider-Konfiguration/Modell-ID-Format) | ja | Config-Validierung / `apply_model_format` |
| Kuratiert + `best_for` dokumentiert | ja | Review/Registry |
| Nicht sicherheitskritisch ohne `allow-free-for-security` | Regel | Security-Guard |
| Rang für explizite Floor/Cap (Tier-Hinweis oder Reverse-Lookup) | nur bei explizit gesetzten Bounds | `complexity.model-unranked` (WARN + Fallback) |
| `runtime_model_override` verifiziert | nein für Pool/Advisory; **ja** für harte Runtime-Durchsetzung | `surface_view.py:317-341` |

**Fallback-Verhalten:** kein free-Eintrag / `ignore-free: true` / Security-Block → nächster Kandidat der Stufe (direktes Modell oder Tier-Mapping des Providers), danach Rollen-Tier; nie unter expliziten `min_tier`; ist kein Tier gesetzt/verfügbar, nächstniedriges verfügbares Tier (lauffähig, O3/O4). Ausgabe/Pfad ist advisory; der Sync-Render bleibt unverändert.

**Findings (Vorschlag, neue IDs):** `complexity.free-unavailable` (WARNING, Free-Präferenz aktiv, aber leer/ignoriert/blockiert), `complexity.inert` (WARNING, Complexity konfiguriert, aber `ignore-tiers: true` oder kein Runtime-Parameter), `complexity.summary` (INFO, Stufen/Rollen-Floors/Free-Pool-Abdeckung), `complexity.floor-range-conflict` (WARNING, Floor/Cap außerhalb der aktiven `model_range`-Klammer), `complexity.model-foreign-provider` (INFO), `complexity.model-unranked` (WARNING), `complexity.model-below-floor`/`complexity.model-above-cap` (Auflösungs-/Audit-Meldung).

## 9. Admin-UI — vollständige Bedienbarkeit (Rev. 2)

**Heute vorhanden (Muster, die wiederverwendet werden):**

- Projekt-Views speichern über `GET /api/config/project` + `PUT /api/config/project/section` (`saveProjectSection`, `admin-ui.html:6316-6332`); Voll-Dokument-Save `PUT /api/config/project`.
- Orchestrator-View: `selectField`, `checkboxField`, `orchestratorField`, `collectorEditorField` (Free/Preferred-Modelle mit `{model, best_for}`), `literalOverridesField`, Provider-Overrides (`admin-ui.html:7535-7856`); Save `saveProjectSection("orchestrator", orch, status)`.
- Routing-View: Default/Override-Badges aus Server-`source`-Map, Save `saveProjectSection("routing-overrides", …)` (`admin-ui.html:8909-9130`); Rolle-Felder pro Zeile.
- Role-defaults-Tabelle (nur Super-Admin schreibbar, Projekt-Modus read-only): `roles.<role>.model`, `workflow_tier`, `parallel`, `permission_mode`; `updateRole` schreibt flach (`admin-ui.html:2078-2176`).
- Model-Overrides-View mit Modell-Datalist (`admin-ui.html:9946-10032`).
- Help-System: `docs/api/admin-ui-reference.md` mit `<!-- help-id: … -->` und Route→Help-ID-Map (`admin-ui.html:13221-13273`); neue Routen brauchen Nav-Eintrag, View, `router.register`, `routeMap` und Help-Abschnitt.
- **Lücke:** `model_range` hat weder View noch Guard-Anbindung in der UI; `complexity` existiert nicht.

**Was neu gebaut wird (Vorschlag):**

1. **Route `/project/complexity`** (Nav-Eintrag neben `Model Overrides`/`Tier Overrides`, `admin-ui.html:1816-1818`), View `viewProjectComplexity`:
   - Panel „General": `mode` (`off`/`classify`), `default_level` (`C1…C4`), kurze Hilfetexte; `prefer_free` pro Stufe.
   - Panel „Levels" (4 × C1–C4): Multi-Select/Checkbox-Liste der Tier-Leiter `nano…ultra` für `tiers`; Modell-Editor für `models` (Zeile: Modell-Dropdown/Datalist aus Provider-Modellen + optionales Tier-Dropdown für `tier`-Hinweis, Inline-Warnung bei unranked/unbekannt vom Server); Anzeige der effektiven Kandidatenreihenfolge (Direktmodelle vor Tiers vor Rollen-Tier).
   - Panel „Free": Link/Absprung zum Vorhandenen Collector-Editor (`orchestrator → Provider Overrides → Free models`), Anzeige des effektiven Free-Pools/`ignore-free`/`allow-free-for-security`; kein zweiter Pool-Speicherort (project.yaml `orchestrator.provider-overrides.<P>.free-models` bleibt einzige Schreibfläche).
   - Panel „Role floors": Tabelle aller aktiven Rollen mit optionalem Framework-Wert (`role-defaults.yaml → roles.<role>.routing.min_tier/max_tier`, read-only Badge, leer = kein Bound) und Projekt-Override (`routing-overrides.roles.<role>.min_tier/max_tier`, editierbar, „Reset to default"); Validierung `min_tier <= max_tier` und Override ≥ explizit gesetztem Framework-Floor (falls vorhanden) clientseitig als Hinweis, **autoritativ** serverseitig. Kein Default-Floor (O3/O4).
   - **Pflichtteil der View (O11 entschieden):** `model_range`-Matrix (S/M/L/XL `min`/`max`) — schließt die bestehende UI-Lücke und teilt den Guard-Mechanismus.
   - Save via `saveProjectSection("complexity", complexity, status)` + `saveProjectSection("routing-overrides", overrides, status)`; Dry-run-Button vorhanden; Serverfehler erscheinen über `saveProjectSection`-Toast und Inline-Status (`admin-ui.html:6322-6331`) — **keine** Client-Validierung als Gate, keine stillen Fehler.
2. **Routing-View erweitern:** pro Rolle `min_tier`/`max_tier`-Override-Felder (gleiche Badge-Logik `source[key]`), Speichern in `routing-overrides.roles.<role>`; `_guard_routing_overrides_write` prüft Schema + unknown roles + Floor/Cap-Semantik.
3. **Role-defaults-Superadmin-View erweitern:** Spalten `min_tier`/`max_tier` (nested unter `routing`); `updateRole` muss verschachtelte Pfade (`routing.min_tier`) schreiben können, ohne bestehende `routing`-Keys zu verlieren.
4. **Server-Seite:**
   - `PROJECT_WRITABLE_SECTIONS` um `"complexity"` erweitern (`admin-server.py:257-295`).
   - Neuer Guard `_guard_complexity_write(section, data, existing)` analog `_guard_orchestrator_model_routing_write` (`admin-server.py:7013-7081`): ruft den **autoritativen** Sync-Validator (`lib.config._validate_complexity` o. ä.), fängt `SystemExit` → `ValueError` (HTTP 400) mit Feldnamen; prüft zusätzlich Schema-Subset (unknown keys fail-closed), bekannte Stufen/Tiers, `preferred`/`free`-Bool, Modell-IDs gegen Provider-Pools (unbekannt = ERROR, O16), `min_tier <= max_tier`, Override unter explizit gesetztem Framework-Floor. Keine Regel-Duplikation (ein Validator, zwei Aufrufer: Sync + Admin/Fleet).
   - Guard in **beiden** Schreibpfaden verdrahten: `_write_project_section` (`:6589-6637`) **und** `_validate_project_document` (`:6554-6588`) für Voll-Dokument-Saves und Fleet; dort ebenfalls `_guard_routing_overrides_write` nachziehen (heutige Lücke, `:6570-6587` vs. `:6625`).
   - API-Fehlerformat bleibt HTTP 400 `{error: message}`; UI zeigt `err.message`; Dry-run/Preview bleibt zusätzliches Hilfsmittel, kein Ersatz für Server-Guard.
5. **Help-IDs/Doku:** neue Help-IDs in `docs/api/admin-ui-reference.md`: `project_instance-complexity`, `field-complexity_mode`, `field-complexity_default_level`, `field-complexity_level_tiers`, `field-complexity_level_models`, `field-complexity_prefer_free`, `field-complexity_role_floors`, `field-complexity_min_tier`, `field-complexity_max_tier`, `field-complexity_free_pool`; `routeMap`-Eintrag `"project/complexity": "project_instance-complexity"` (`admin-ui.html:13221-13273`); Erweiterung von `project_instance-routing`/`framework_defaults-role_defaults`; `model_range` ggf. `project_instance-model_range`.

## 10. Fleet-Server-Unterstützung (Rev. 2)

**Heutiger Schreibpfad (verifiziert):**

- `put-config` schreibt nur `.meta-config/project.yaml` (`key == "project"`), Ops `set`/`delete` (≤20), Pfad-Regex, `base_sha256`; Gate-Kette Write-Token → `allow-remote-write` → Liveness → `confirm_nonce` bleibt unverändert (`docs/api/fleet-api-reference.md:277-312,382-397`; `docs/howto/fleet-server.md:918-1027`).
- Pfadprüfung: Top-Level-Präfix gegen `REMOTE_WRITE_ALLOWLIST`; `REMOTE_NEVER_WRITABLE` gewinnt immer (`fleet_client.py:730-735`). Aktuell enthält die Allowlist weder `complexity` noch `routing-overrides`; Sperrliste enthält weder das eine noch das andere (`:76-82`). `role-defaults` ist gar nicht Teil von `put-config`.
- Effektive Schnittmenge mit `PROJECT_WRITABLE_SECTIONS` (`admin-server.py:7691-7692`; `docs/howto/fleet-server.md:963-967`) — ein Key muss in **beiden** Sets stehen.
- Wertvalidierung: `_validate_project_document` (`admin-server.py:6554-6588`) prüft provider-options/context-profile/commit/test-environments/orchestrator, aber **nicht** `routing-overrides`; ein Fleet-Write `routing-overrides.roles.x.min_tier` würde also ohne Guard persistiert, sobald die Allowlist es öffnet.
- `role-defaults.yaml` (optionale/nur explizit gelistete `min_tier`/`max_tier`) ist Framework-Config, liegt außerhalb von `.meta-config/project.yaml` und ist im Projekt-Modus read-only (`admin-server.py:1574-1575`) — **nicht** via `put-config` verteilbar und **nicht** dafür vorgesehen. Projektspezifische Overrides gehören nach `routing-overrides.roles.<role>.min_tier/max_tier`.
- Fleet-UI: generischer Ops-Editor mit Pfad + JSON-Wert (`docs/ui/fleet-ui.html:1211-1334`); `fleet-status-v1` kennt keine Complexity/Routing-Felder (`docs/api/fleet-api-reference.md:338-376`).

**Entscheidung/Forderung (Vorschlag):**

- **`complexity` ist remote-schreibbar** (ja) über den bestehenden `put-config`-Pfad: Aufnahme in `REMOTE_WRITE_ALLOWLIST` **und** `PROJECT_WRITABLE_SECTIONS`, **nicht** in `REMOTE_NEVER_WRITABLE`; Validierung via `_guard_complexity_write` im gemeinsamen `_validate_project_document` (Schließt die Lücke, dass Fleet sonst ungültige Stufen/Modelle/Floors persistiert). Begründung: Fleet ist Verteilkanal für Projektkonfiguration; `complexity` ist unkritischer als `fleet`/`admin-ui`/`hooks` und braucht denselben #783-artigen Validierungs-Guard wie Admin-UI (keine stillen Fehler).
- **`routing-overrides` (Rollen-`min_tier`/`max_tier`-Overrides) ist remote-schreibbar mit Guard** (entschieden, O14) über denselben Pfad: Aufnahme in `REMOTE_WRITE_ALLOWLIST`; `_guard_routing_overrides_write` (erweitert um Bounds) wird in `_validate_project_document` verdrahtet. Zusatzregel: Ein Projekt-Override darf einen **explizit gesetzten Framework-Floor nicht unterschreiten** und `min_tier <= max_tier` nicht verletzen; ohne gesetzten Framework-Floor ist der Override frei (kein Default-Floor). Write-Token/Nonce/`allow-remote-write`/Liveness bleiben unverändert.
- **`role-defaults.yaml` bleibt nicht remote-schreibbar** (Framework-Config); `REMOTE_NEVER_WRITABLE` und Write-Gate/Nonce bleiben unverändert. Kein neuer Befehlstyp, keine Protokolländerung; `get-config` liefert die neuen Projekt-Keys redigiert bereits mit, sobald Schema/Validierung sie kennen.
- **Fleet-UI (entschieden, O15):** Der generische Ops-Editor bleibt (Ops `set complexity.mode "classify"`, `set complexity.levels.C1 ...`) plus Anzeige der Validierungsfehler aus `error.message` in der bestehenden Ausgabe; **kein** neues strukturiertes Panel, **kein** neues Protokoll-/Statusfeld.
- **Tests/Doku:** `tests/test_fleet_put_config.py` (Allowlist-Exaktheit, Never-Writable exakt, Pfadpfad), `tests/test_fleet_put_config_handler.py` (Admin-UI-Parität/`_validate_project_document`), `docs/api/fleet-api-reference.md`, `docs/howto/fleet-server.md` (Allowlist/Sperrliste/Validierungsliste), `docs/api/admin-ui-reference.md`.

## 11. Bausteine und Schnittstellen (Skizze, unverbindlich)

| Baustein | Verantwortung | Berührungspunkt |
|---|---|---|
| **Config `complexity`** | `mode: off \| classify`, `default_level`, `levels.<C>.{tiers, models, prefer_free}` | `.meta-config/project.yaml`; neue Property `complexity` in `config/project-config.schema.json` |
| **Rollen-Bounds** | `roles.<role>.routing.min_tier`/`max_tier` (optional, nur explizit gesetzt; kein Default-Floor, O3/O4) | `config/role-defaults.yaml`; Projekt-Override `routing-overrides.roles.<role>.min_tier/max_tier` (Schema `project-config.schema.json:3265-3281`), Legacy-`routing` ignorieren + WARN (O10) |
| **Tier-/Modell-Mathematik** | `COMPLEXITY_LEVELS = ("C1","C2","C3","C4")`, `COMPLEXITY_TIER_DEFAULT = {"C1": ("nano","fast"), …}`, `clamp_tier_to_floor_cap(tier, floor, cap) -> str`, `model_tier_rank(provider_config, provider, model, hint=None) -> str \| None` (Hinweis > höchster Reverse-Lookup) | `scripts/lib/tier_mapping.py` (neben `_TIER_SEQUENCE:22-24`, `clamp_tier_to_range:48-63`) |
| **Resolver** | liest optionale Bounds (`_role_min_tier`/`_role_max_tier`, None = kein Bound), klemmt Basis-Tier **nach** `tier-overrides` und **vor** `model_range`; fehlender/ungültiger Tier → nächstniedriges verfügbares Tier (O3/O4); Komplexitäts-Ziel/Modellkandidaten nur mit Task-Kontext (Runtime/Advisory); Rang-Check für direkte Modelle, unranked → Fallback-Tier | `scripts/lib/model_resolution.py` (`_resolve_model_raw:626-…`, `_clamp_tier_by_model_range:597-623`); Pool-Quelle via `_effective_model_pool` |
| **Envelope-Felder** | `payload.complexity` (`C1..C4`), `payload.complexity_reason` (String, kurz) | `schemas/a2a-handoff.schema.json:84-112`; `scripts/lib/delegation_syntax.py` (neben `resolve_tier_override:629-796`, `resolve_model_override:913-1105`) |
| **Override-Guards** | `tier_override` gegen `[min_tier, max_tier]` prüfen; `model_override`/direkte Modelle: Security-Free-Guard + Rang-Check; Reject auditieren | `delegation_syntax.py:767-796,1059-1080`; `rules/1-generic/a2a-delegation-gates.md:68-87` |
| **Load-Validierung** | hart: `complexity.invalid`, `complexity.level-unknown`, `complexity.tier-unknown`, `complexity.min-above-max` (Rolle), `complexity.level-empty`, `complexity.model-unknown`, `complexity.override-below-floor`, `complexity.override-above-cap` | `scripts/lib/config.py` (Muster `_validate_model_range:2558-2637`, ADR 0010 P4) |
| **Consistency-Findings** | `complexity.free-unavailable`, `complexity.inert`, `complexity.floor-range-conflict`, `complexity.model-unranked`, `complexity.model-foreign-provider`, `complexity.summary` (WARNING/INFO only) | `scripts/lib/consistency/model_routing.py` (Check-ID-Block `:13-28,67-79`) |
| **Admin-UI** | Route `/project/complexity` + Nav; Erweiterung Routing-/Role-defaults-Views; Collector-Editor/Modell-Datalist; Save via `saveProjectSection`; Help-IDs/`routeMap` | `docs/ui/admin-ui.html:1816-1818,2078-2176,6316-6332,7535-7856,8909-9130,9946-10032,13221-13273`; `docs/api/admin-ui-reference.md` |
| **Admin-Server** | `PROJECT_WRITABLE_SECTIONS += complexity`; `_guard_complexity_write` in `_write_project_section` **und** `_validate_project_document`; `_guard_routing_overrides_write` (Floors) dort nachziehen; `_guard_model_block_write`-Muster | `scripts/admin-server.py:257-295,6554-6637,6698-6760,7013-7081` |
| **Fleet** | `REMOTE_WRITE_ALLOWLIST += complexity, routing-overrides`; Sperrliste unverändert; gemeinsame `_validate_project_document`-Guards; Fleet-UI generischer Editor + Fehleranzeige, kein Protokoll-/Statusfeld (O15); Doku/Tests | `scripts/lib/fleet_client.py:76-82,730-768`; `scripts/admin-server.py:7656-7707`; `docs/howto/fleet-server.md:918-1027`; `docs/api/fleet-api-reference.md`; `docs/ui/fleet-ui.html:1211-1334` |
| **Orchestrator-Template** | §0/§4: Complexity-Klassifikation + Verweis auf optionale Rollen-Bounds + direkte Modellnamen; §1 „Complexity gate" → „Delegation-depth gate" (O10); §4a: Free-Präferenz/Fallback; Audit-Zeile `complexity=C# tier=…` | `agents/1-generic/orchestrator.md:41-52,77,138-216`; Golden-/Pin-Rebaseline (`tests/test_orchestrator_worker_report_contract.py:27`, `tests/test_orchestrator_handback_contract.py:69`, `tests/test_provider_agnostic_dispatch.py:983` u. a.) |
| **Runtime-Gate** | `runtime_model_override` als harte Voraussetzung | `scripts/lib/surface_view.py:317-341`; `scripts/lib/variables.py:682-708` |

**Signatur-Skizze (Denkmodell, keine Implementierung):**

```python
# scripts/lib/tier_mapping.py
COMPLEXITY_LEVELS: tuple[str, ...] = ("C1", "C2", "C3", "C4")
COMPLEXITY_TIER_DEFAULT: dict[str, tuple[str, str]] = {
    "C1": ("nano", "fast"),
    "C2": ("fast", "balanced"),
    "C3": ("balanced", "powerful"),
    "C4": ("powerful", "max"),
}

def clamp_tier_to_floor_cap(tier: str, floor: str | None, cap: str | None) -> str:
    """Clamp over the existing ladder; unknown bounds pass through (wie clamp_tier_to_range)."""

def model_tier_rank(provider_config: dict, provider: str, model: str,
                    hint: str | None = None) -> str | None:
    """Rang eines konkreten Modells: expliziter tier-Hinweis > höchster Tier-Treffer
    im Provider-Tier-Mapping (model-tiers/provider-tier-overrides/Preset) > None (unranked)."""
```

```python
# scripts/lib/delegation_syntax.py (analog resolve_tier_override/model_override)
def resolve_complexity(
    envelope: dict, role: str | None = None, project_config: dict | None = None
) -> dict:
    """Liest payload.complexity + complexity_reason, wendet default_level/Fail-safe an,
    liefert {level, reason, models, tiers, role_floor, role_cap, effective_candidates, errors, audit}."""
```

**Konfigurationsform (Vorschlag, gemischt mit direkten Modellen):**

```yaml
complexity:
  mode: off            # off | classify  (Default off → byte-identisch)
  default_level: C2    # Fail-safe bei fehlender/ungültiger Stufe
  levels:
    C1:
      tiers: [nano, fast]
      models:
        - opencode-go/subq-savant-1.4-free
        - {model: opencode-go/deepseek-v4.1-flash, tier: balanced}
      prefer_free: true
    C2: {tiers: [fast, balanced], models: [], prefer_free: true}
    C3: {tiers: [balanced, powerful], models: [opencode-go/deepseek-v4-pro], prefer_free: false}
    C4: {tiers: [powerful, max], models: [], prefer_free: false}
```

**Validierungs-/Findings-IDs (neu, Vorschlag):**

- Load-Validator (hard, `scripts/lib/config.py` + Admin/Fleet-Guard): `complexity.invalid`, `complexity.level-unknown`, `complexity.tier-unknown`, `complexity.min-above-max`, `complexity.level-empty`, `complexity.model-unknown`, `complexity.override-below-floor`, `complexity.override-above-cap`.
- Consistency (WARNING/INFO, `scripts/lib/consistency/model_routing.py`): `complexity.free-unavailable`, `complexity.inert`, `complexity.floor-range-conflict`, `complexity.model-unranked`, `complexity.model-foreign-provider`, `complexity.summary`.
- Wiederverwendet: `model-tier.unmapped`, `model-routing.security-free-blocked`, `model-routing.security-free-optin`, `model-collector.free-priced`.

## 12. Datenfluss

1. **Sync-Zeit (statisch):** `role-defaults.yaml` liefert `roles.<role>.model`, optionale `routing.min_tier/max_tier` und ggf. `size_class`; Projekt-Config liefert `complexity`, optionale `routing-overrides`-Bounds, `model_range`, OMR-Pools. Der Resolver klemmt das Rollen-Tier nur in **explizit gesetzte** `[min_tier, max_tier]` und dann in die `model_range`-Klammer (falls vorhanden); Legacy-`routing` wird ignoriert + WARN (O10). Ohne `complexity`-Key und ohne explizite Bounds: **byte-identisches Rendering**.
2. **Admin-UI (Bearbeitung):** `GET /api/config/project` → `viewProjectComplexity`/`viewProjectRouting`/`viewRoleDefaults`; Save via `PUT /api/config/project/section` (Partial) bzw. `PUT /api/config/project` (Voll-Dokument) → `_assert_project_sections_writable` → `_guard_complexity_write`/`_guard_routing_overrides_write` (rufen Sync-Validator) → HTTP 400 mit Feldname bei Fehler (UI zeigt Toast + Inline-Status; keine Disk-Änderung) oder 200 + Backup.
3. **Fleet (Verteilung):** Operator liest `get-config` (Hash), schickt `put-config` mit `base_sha256` + `ops` (z. B. `set complexity.mode "classify"`, `set complexity.levels.C1.models [...]`, `set routing-overrides.roles.code-reviewer.min_tier "balanced"`); Instanz prüft Gate-Kette (Token, `allow-remote-write`, Liveness, Nonce), Allowlist/Sperrliste, Redaktionsmarker, `base_sha256`, wendet Ops an, validiert das **Gesamtdokument** inkl. neuer Guards (gleiche Fehler wie Admin-UI), schreibt mit Roundtrip-Guard/Backup `0600`. Fehler → `error/invalid_config` o. ä., Datei unverändert; Fleet-UI zeigt `error.message` (O15), kein neues Protokoll-/Statusfeld.
4. **Dispatch-Zeit (Orchestrator):** orchestriert in §4; bestimmt `S/M/L/XL` unverändert und zusätzlich `C*` (deterministischer Vorschlag + Bestätigung). Schreibt `payload.complexity` und `complexity_reason` ins A2A-Envelope und in den Tracker: `complexity=C# target=<model|tier|free> effective=<model|tier|free> (source=…; bound applied|fallback: next-lower-tier|skipped: <reason>)`.
5. **Auflösung:** Kandidatenliste = `levels[C*].models` (Rang-Check nur gegen explizit gesetzte Bounds, Security-Free-Guard, bekannt) → Free-Pool-Präferenz bei C1/C2 → `tiers` mit `clamp` gegen explizit gesetzte `[min_tier, max_tier]` → `tier_override`/`model_override` nur innerhalb gesetzter Grenzen → Rollen-Tier → Provider-Modell-Mapping (`_resolve_tier_to_model`, `apply_model_format`); **bei jeder Lücke** (Tier nicht gesetzt/verfügbar, Modell unranked): Abwärts-Fallback auf das nächstniedrige verfügbare Tier (≥ expliziter Floor, falls gesetzt; sonst bis `nano`).
6. **Fehlerpfade:** ungültige/fehlende Stufe → `default_level` (im Zweifel höher); unbekannter Modellname/ungültiges Konfigfeld → Load-ERROR + Admin/Fleet HTTP 400/`invalid_config`; kein Kandidat → `complexity.free-unavailable`/`model-tier.unmapped` + Abwärts-Fallback; Override unter explizitem Floor → Reject + Audit; `ignore-tiers` → Tier-Ziel inert (`complexity.inert`); `model_range`-Konflikt → `complexity.floor-range-conflict`; unranked Modell → WARN + übersprungen + Fallback-Tier.
7. **Persistenz/Zustand:** kein neuer Zustand im Repo außer Config (`.meta-config/project.yaml` schreibbar; Framework-Configs `role-defaults.yaml`/`ai-providers.yaml` nur Super-Admin/lokal) und gerenderten Artefakten; die Stufe lebt im Envelope und im Tracker/Checkpoint. `tier-overrides` bleibt Projekt-Config.

## 13. Durchsetzung — ehrliche Einordnung

- **Was der Sync kann:** validieren (`complexity`-Schema/Validator, `min_tier <= max_tier`, bekannte Modelle, explizite Bounds), Rollen-Tier statisch in explizit gesetzte Bounds klemmen, Findings emittieren. Der Sync **kennt die einzelne Aufgabe nicht** und kann keine C-Stufe erzwingen. Admin-UI und Fleet rufen **denselben** Validator vor jedem Schreibvorgang (HTTP 400 / `invalid_config`, Datei byte-identisch) — das ist die statische Durchsetzungsfläche.
- **Stufe 1 (statisch, heute umsetzbar):** optionale Bounds in `role-defaults.yaml` (kein Default-Floor, O3/O4), Validator, Resolver-Klemme inkl. Abwärts-Fallback, Findings; Admin-UI-Rollen-Bounds + `model_range`-Matrix + Server-Guard (O11); Fleet-Allowlist `complexity`/`routing-overrides` + Guards (O14). Deterministisch testbar; kein Task-Wissen nötig.
- **Stufe 2 (advisory/prompt):** `complexity.mode: classify`, Envelope-Felder `payload.complexity`/`complexity_reason`, `resolve_complexity` als Referenz-Implementierung, §4a/§4-Prompt-Regeln, Audit-Log, Free-Pool-Präferenz, Admin-UI-Complexity-View + Fleet-Op-Unterstützung. Wirkung: Prompt-Guidance; die statische Fallback-Wahl bleibt gültig, „keine erfundene Modellwahl" (`orchestrator.md:209`).
- **Stufe 3 (hart):** nur mit `runtime_model_override` mit `verified_state: VERIFIED-RUNTIME` (Provider-Capability, `surface_view.py:317-341`); der Runtime-Spike ist eigenes Gate/OQ (O6), kein Nebenprodukt dieses Concepts.

## 14. Entscheidungen (O1–O16, entschieden 2026-12-15)

| ID | Frage | Status | Entscheidung (2026-12-15) |
|---|---|---|---|
| **O1** | Stufennamen/-anzahl: `C1–C4` vs. 3 Stufen | entschieden (2026-12-15) | **C1–C4** (`mechanical`/`standard`/`complex`/`critical`), wie empfohlen (D1). |
| **O2** | Default-Tier-Map und `prefer_free` | entschieden (2026-12-15) | **Listen `[nano,fast]`, `[fast,balanced]`, `[balanced,powerful]`, `[powerful,max]`; Free-Präferenz C1/C2** (D2/D4). |
| **O3** | Konkrete `min_tier`-Werte je Rolle | entschieden (2026-12-15) | **Kein Default-Floor für alle Rollen.** `min_tier`/`max_tier` nur, wo explizit spezifiziert; Framework-Defaults optional und nur explizit gelistet. Die fünf Schutz-Floors aus Rev. 4-Diskussion (`security-auditor`, `ai-security-guardian`, `se-architect`, `se-critic`: `powerful`; `code-reviewer`: `balanced`) sind **nicht** als Default gesetzt, sondern nur offene Option/Vorschlag (keine Entscheidung). |
| **O4** | Framework-Default vs. Projekt-Config für `min_tier`/`max_tier` | entschieden (2026-12-15) | Optional in Framework-Config (`role-defaults.yaml`, nur explizit gelistete Rollen) oder Projekt-Override (`routing-overrides.roles.<role>`). Default-Floor entfällt; gesetzte Bounds gelten (Projekt-Override nicht unter explizit gesetzten Framework-Floor). **Fallback:** fehlt der gewünschte Tier (nicht in Provider-Map/Preset) oder ist ein Modell unranked, gilt das **nächstniedrige verfügbare Tier** (lauffähig bleiben, nie Fehler/Skip ohne Fallback); Ausnahme unbekannter Modellname = ERROR (O16). |
| **O5** | Modus-Default und `default_level` | entschieden (2026-12-15) | **`mode: off`**, **`default_level: C2`** (D5). |
| **O6** | Runtime-Gate/Spike für harte Durchsetzung | entschieden (2026-12-15) | **Runtime-Spike als Gate für Stufe 3**; bis dahin advisory. |
| **O7** | Free-Tier-Begriff: (a) OMR-Pool, (b) Pseudo-Tier, (c) Provider-Profil | entschieden (2026-12-15) | **Free-Tier = OMR-Pool (a)** (`free-models`/Quellentoken `free`). |
| **O8** | Eskalation nach Modell-Fehlversuch | entschieden (2026-12-15) | **C-Stufe +1 (bis C4) oder `tier_override` ≥ expliziter Floor**, max. 1 Eskalation/Task; `principal-developer` bleibt Last-Resort. |
| **O9** | C-Level ersetzt Size oder parallel? | entschieden (2026-12-15; ergänzt 2027-01-02 durch `SPEC-intent-routing-manifest` DECISION 9) | **Parallel**: `S/M/L/XL` → Prozess (Größe bleibt die Prozessachse), `C1–C4` → Modell **und** Entwicklerrolle (Größe × Komplexität wählt die Entwickler-Stufe laut Matrix im Manifest, ab Stufe 6b); keine Gate-Änderung. |
| **O10** | Namens-/Schema-Kollisionen | entschieden (2026-12-15) | Key **`complexity` belassen**; „Complexity gate" (`orchestrator.md:77`) → **„Delegation-depth gate"** umbenennen; Legacy-`routing` wird **ignoriert + WARN** (nur `routing-overrides` gilt). |
| **O11** | Admin-UI-Umfang | entschieden (2026-12-15) | **Alles drei**: Complexity-View + Routing-Bound-Overrides + `model_range`-Matrix + Role-defaults-Spalten (`min_tier`/`max_tier`). |
| **O12** | Ort des Tier-Hinweises | entschieden (2026-12-15) | **`{model, tier}` im `complexity`-Eintrag** (v1); kein Schema-Bruch an OMR-Pools. |
| **O13** | Provider-Scoping der direkten Modelllisten | entschieden (2026-12-15) | **Global v1**, Provider-Filter bei Auflösung; provider-gescopte Listen nur bei Bedarf. |
| **O14** | Fleet-Schreibbarkeit von `routing-overrides` mit Rollen-Bounds | entschieden (2026-12-15) | **`routing-overrides` remote-schreibbar mit Guard** (nicht unter explizit gesetzten Framework-Floor senkbar); kein Default-Floor. |
| **O15** | Fleet-UI/Status | entschieden (2026-12-15) | **Generischer Fleet-Editor + Fehleranzeige**; **kein** neues Protokoll-/Statusfeld, kein strukturiertes Zusatzpanel. |
| **O16** | Validierungsstrenge bei Modellen | entschieden (2026-12-15) | **Unbekannt = ERROR** (fail-closed); **unranked = WARN + überspringen** (mit `tier`-Hinweis nutzbar), danach Abwärts-Fallback auf nächstniedriges verfügbares Tier. |

## 15. Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **Tier-Lücken pro Provider**: ein Kandidaten-Tier fehlt in `model-tiers`/Preset → Fallback nötig | O3/O4: deterministisch **nächstniedriges verfügbares Tier** (bis ≥ explizitem Floor, sonst bis `nano`), Audit `fallback=next-lower`; `model-tier.unmapped` nur als Hinweis; nie Fehler/Skip | gering |
| **R2** | **Doppelte Zuständigkeit `model_range` vs. Complexity**: zwei Klemm-Mechanismen widersprechen sich | Schichten (D6): optionale Rollen-Bounds (nur explizit), `model_range` Projekt-Klammer, Complexity Task-Ziel; `complexity.floor-range-conflict`; `ignore-tiers` schaltet Complexity ab | mittel |
| **R3** | **Gaming/Under-Klassifikation**: C1 wählt ein zu schwaches Modell für eine heimlich kritische Aufgabe | deterministische Signale (Pfade/Schema/Security) setzen Mindeststufe; Abwärts-Sperre (G-15); Escalate-only nach Fehlversuch; Audit-Log | mittel |
| **R4** | **Statisch vs. Runtime**: Nutzer erwartet harte Modellwahl, bekommt §4a-Advisory | Ehrliche Doku/Templates (`ORCH_MODEL_ROUTING_DEGRADED`-Hinweis); Stufe 3 nur nach Runtime-Spike (O6) | hoch bis O6, danach gering |
| **R5** | **`size` vs. `complexity`-Trennschärfe** in Templates/Regeln: doppelte Klassifizierung verwirrt den Orchestrator | klare zweiachsige Tabelle (§4); kein C-Level in S/M/L/XL-Gates; O10-Namensbereinigung („Complexity gate" → „Delegation-depth gate") | mittel |
| **R6** | **Naming-Kollision** `complexity` mit §1 „Complexity gate" und `size_class` / `model_range.size` | O10 entschieden: Umbenennung in „Delegation-depth gate"; ein Begriff pro Achse in Template/Rules/Schema | gering |
| **R7** | **Prod-Kosten-/Qualitätsrisiko**: zu niedriges Tier → Fehldispatches; Free-Modell-Ausfall; „kein Default-Floor" öffnet Downgrades | explizite Rollen-Bounds nur bei Bedarf (Schutz-Floors als offener Vorschlag dokumentiert), fail-safe C2/„im Zweifel höher", Fallback auf Kandidatenliste, `allow-free-for-security` Default false, Finding bei leeren Pools | mittel |
| **R8** | **Template-Pin-Churn/Golden-Rebaseline**: Orchestrator-Templates und Rules sind in vielen Tests gepinnt | Änderungen nur bei `complexity.mode: classify` rendern; Default `off` byte-identisch; Goldens einmalig gezielt re-baselinen, Regressionsnachweis behalten | gering (mit `off`-Invariante) |
| **R9** | **Schema-Key-Drift `routing`/`routing-overrides`**: ein neuer Bound-Key landet am falschen Ort oder wird nicht validiert | O10 entschieden: Legacy-`routing` ignorieren + WARN, nur `routing-overrides` gilt; Welle 1 bereinigt Präzedenz + WARN | mittel |
| **R10** | **Free-Modell ungültig/nicht verfügbar** (z. B. neues SubQ-Modell fehlt im Provider) | kuratierte 0-Preis-Prüfung, `complexity.free-unavailable`, Fallback auf Kandidaten-Tier, nur explizite Floors binden | gering |
| **R11** | **OMR-Freeze-Verletzung**: versehentliche Änderung an `_TIER_SEQUENCE`/`_KNOWN_TIERS`/`tier_override`-Semantik | D4 nutzt Pools/Quellentoken unverändert; Drift-Guard-Test; ADR 0010-Grenzen einhalten | gering |
| **R12** | **Admin-UI-/Server-Validierungsdrift**: UI erlaubt/erzeugt Werte, die der Server still akzeptiert oder erst beim Sync crashen (dokumentierte Lücke: `_validate_project_document` prüft `routing-overrides` nicht, `admin-server.py:6570-6587` vs. `:6625`) | ein autoritativer Validator (`lib.config`), beide Schreibpfade rufen ihn; UI zeigt `err.message`; Tests für Partial+Full+Fleet-Parität | mittel, wenn Lücke geschlossen |
| **R13** | **Fleet-Sperr-/Allowlist-Fehler**: neuer Key öffnet mehr als beabsichtigt (z. B. `REMOTE_NEVER_WRITABLE` umgangen über Unterpfad) oder `Bypass` von Bounds | additive Allowlist-Einträge nur Top-Level `complexity`/`routing-overrides`; Sperrliste gewinnt weiterhin; Guard validiert Override gegen explizit gesetzten Framework-Floor; exakte-Set-Tests (`test_ac41_never_writable_is_exact_ic15_set`) nachziehen | gering–mittel |
| **R14** | **Modell-Tier-Rang mehrdeutig**: Reverse-Lookup trifft mehrere Tiers (`deepseek-v4.1-flash` auf nano..powerful) oder gar keinen (neues Free-Modell) | wohlwollend höchster Reverse-Treffer; unranked → WARN + überspringen + Abwärts-Fallback (O16/O3/O4), kein skip ohne Fallback; expliziter `tier`-Hinweis als Ausweg (O12); Audit nennt Rangquelle | mittel |
| **R15** | **Direkte Modellnamen: Tippfehler/unbekanntes Modell/Free-Fehlklassifikation** → falsches oder teures Modell | Load-ERROR `complexity.model-unknown` (fail-closed); Free nur über Pool+0-Preis; Security-Guard; Admin-UI-Datalist aus Provider-Pools; Serverfehler sichtbar | gering |
| **R16** | **Fleet-Remote ändert explizit gesetzte Bounds** (fremder Operator senkt `min_tier`) | Projekt-Override darf explizit gesetzten Framework-Floor nicht unterschreiten (Guard); ohne Framework-Floor ist Remote-Override zulässig (O14); Write-Token/Nonce/`allow-remote-write` bleiben Pflicht; Audit/Backup bei jedem Write | gering–mittel |
| **R17** | **UI-/Konfig-Komplexität**: zu viele Felder/Modi überfordern; Help-IDs/Route-Map vergessen; `role-defaults`-Updates verlieren verschachtelte `routing`-Keys | `a11yField`-Muster, Dry-run, Default/Override-Badges; Help-ID-Test/Route-Map-Eintrag; `updateRole` verschachtelt patchen + Test; Roh-JSON bleibt Fallback | gering |

## 16. Schätzung und Wellen

| Welle / Arbeitspaket | Inhalt | Größe (geschätzt) |
|---|---|---|
| **Welle 1 — AP A (Core, sofort)** | Optionale `min_tier`/`max_tier` in `role-defaults.yaml` (kein Default-Floor, Schutz-Floors nur Vorschlag) + Projekt-Override/Schema, Validator-Codes, Resolver-Klemme inkl. Abwärts-Fallback, `clamp_tier_to_floor_cap` in `tier_mapping.py`, Legacy-`routing` ignorieren + WARN (O10), Findings/Summary, Tests (Byte-Identität, Vorrangmatrix, Fallback) | **M** (ca. 8–12 Dateien) |
| **Welle 1 — AP B (Admin-UI Stufe 1)** | Routing-View um optionale `min_tier`/`max_tier`-Overrides erweitern; Role-defaults-Tabelle (nested `routing`); `model_range`-Matrix (O11); Server-Guard `_guard_complexity_write`/erweiterter `_guard_routing_overrides_write` in beiden Schreibpfaden; Help-IDs/`routeMap` | **M** (ca. 5–8 Dateien) |
| **Welle 1 — AP C (Fleet Stufe 1)** | `REMOTE_WRITE_ALLOWLIST += complexity, routing-overrides` (O14), `_validate_project_document`-Guards, generischer Fleet-Editor + Fehleranzeige (kein Protokoll-/Statusfeld, O15), Paritätstests, Doku (`fleet-api-reference.md`, `fleet-server.md`) | **S–M** (ca. 5–7 Dateien) |
| **Welle 2 — AP D (Complexity-Core, entschieden O1–O9/O12–O13/O16)** | `complexity`-Config/Schema, `COMPLEXITY_LEVELS`/Default-Map, `model_tier_rank`, Envelope-Felder + `resolve_complexity`, §4/§4a-Template-Erweiterung + Rules, „Complexity gate" → „Delegation-depth gate" (O10), Free-Pool-Präferenz/Fallback, Audit-Log, Golden-Rebaseline | **M** (ca. 10–15 Dateien) |
| **Welle 2 — AP E (Admin-UI + Fleet Complexity)** | `/project/complexity`-View (mode/default_level/levels/tiers/models/prefer_free, optionale Role-Bounds, `model_range`-Matrix), Modell-Datalist/Tier-Hinweis, Fleet-Fehleranzeige im generischen Editor, Help-IDs | **M** (ca. 4–7 Dateien) |
| **Welle 3 — AP F (Runtime, nach Runtime-Spike O6)** | harte Runtime-Modellwahl über `runtime_model_override: VERIFIED-RUNTIME`, Provider-Probe, ggf. `tier_complexity` im Runtime-Parameter | **L** (abhängig vom Provider; eigenes Vorhaben) |

## 17. Quellen / Trace

- `scripts/lib/tier_mapping.py:22-63,35-40` (Tier-Leiter, Rank, `clamp_tier_to_range`, `MODEL_RANGE_DEFAULT`)
- `scripts/lib/model_resolution.py:32-34,87-93,142-262,364-472,495-623,626-…`
- `config/role-defaults.yaml:15-182,487-505,635-706,2698-2703`
- `config/ai-providers.yaml:739-767`; `config/pricing-overlay.yaml:86-161`
- `config/project-config.schema.json:583,2646-2685,3245-3293,3433-3580`
- `schemas/a2a-handoff.schema.json:70-112`
- `scripts/lib/delegation_syntax.py:629-796,802-814,816-885,913-1105`
- `scripts/lib/consistency/model_routing.py:13-28,67-79`
- `scripts/lib/config.py:2558-2637` (`_validate_model_range`)
- `scripts/lib/surface_view.py:317-341`; `scripts/lib/variables.py:682-708`
- `scripts/admin-server.py:257-295,6554-6588,6589-6637,6647-6760,6964-7081,7656-7707`
- `scripts/lib/fleet_client.py:74-92,730-768`
- `docs/ui/admin-ui.html:1816-1818,2078-2176,6316-6332,7535-7856,8909-9130,9946-10032,13221-13273`; `docs/ui/fleet-ui.html:1211-1334`
- `docs/api/admin-ui-reference.md`; `docs/api/fleet-api-reference.md:277-312,338-397`; `docs/howto/fleet-server.md:918-1027`
- `agents/1-generic/orchestrator.md:41-52,77,138-216`; `rules/1-generic/spec-plan-workflow.md:25-52`; `rules/1-generic/a2a-delegation-gates.md:68-87`
- `docs/adr/0010-model-range-tier-clamp.md:47-154`
- `docs/process-capability-gaps.md:112,130` (G-15); `docs/analysis/2026-11-14-fable-concept-audit.md`
- `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` (Format-Referenz)
- Issues: #783 (Merge-Policy-Validierungsmuster), #960 (`model_range`), #1501 (OMR); Fleet F1/F2 (`docs/howto/fleet-server.md`)
