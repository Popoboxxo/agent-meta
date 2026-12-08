# Gemini-CLI-Hook-Ziel — Implementierungs-Spec

> Status: APPROVED (2026-12-08)
> Datum: 2026-12-08 | Basis: `main` @ `87f68a5e`
> Issue: #1430
> Design-Input: `docs/specs/2026-12-05-gemini-cli-hook-target-design.md`
> (`spec-id: SPEC-gemini-cli-hook-target-2026-12-05`, Option A) — dieses Dokument leitet
> die Implementierung daraus ab und **wiederholt das Design nicht**.
> Klasse: **XL / Architectural** (geerbt vom Design: neuer Protokoll-Wert,
> Writer-Seam, `--validate`-Prädikat, Config-Contract über eine Profil-Grenze)
> Trace-Anker: `spec-id: SPEC-gemini-cli-hook-target-impl-2026-12-08`
> Sprache: Deutsch (interne Doku), Code/Symbole Englisch
> Evidenzstand: **kein Live-CLI-Probe**; #860 ist auf diesem Host `blocked`
> (Non-pclmul-CPU). Es wird keiner geplant.

## 1. Problem (Kurzfassung)

Das Surface-Profil `gemini-cli` überschreibt Agent-Discovery, Tool-Vokabular und
Dispatch-Tool, aber **nicht** das Hook-Ziel. Es erbt vom Gemini-Block das
Antigravity-Artefakt `.agents/hooks.json` (`hook_protocol: antigravity-hooks-json`),
während die Gemini CLI Hooks aus `.gemini/settings.json` liest. Ergebnis: ein
stiller No-op mit Sync-Log-Zeile „registered in .agents/hooks.json". Vollständige
Analyse, Optionen und Entscheidung: Design §1, §8, §9 (Option A).

## 2. Implementierungsstand auf `main` @ `87f68a5e` (verifiziert)

| Fakt | Quelle |
|---|---|
| Profil `gemini-cli` setzt **keine** Hook-Keys (`hook_protocol`, `hooks_dir`, `hooks_config_file`, `hook_product`, `hook_event_map`) | `config/ai-providers.yaml:217-274` |
| Gemini-Block: `has_hooks: true`, `hook_protocol: antigravity-hooks-json`, `hooks_dir: .agents/hooks`, `hooks_config_file: .agents/hooks.json` | `config/ai-providers.yaml:317-320` |
| `settings_file` = `.gemini/settings.json`; derselbe Pfad ist MCP-`committed-file` | `config/ai-providers.yaml:338`, `:352-353` |
| Writer-Dispatch über `hook_protocol`; nur zwei Writer registriert | `scripts/lib/hooks.py:508-511` |
| Antigravity-Writer schreibt hook-name-keyed Schema und verlangt `hooks_config_file` | `scripts/lib/hooks.py:377-415`, `:440-468`, `:472-493` |
| Protokoll-Whitelist; `provider_hooks_supported` deployt nur Whitelist-Protokolle | `scripts/lib/providers.py:1131`, `:1141-1149` |
| Profil-Overlay schreibt Registry-Keys generisch; `terminal_tool`/`dispatch_tool` sind view-only | `scripts/lib/surface_view.py:130-151`, `:48-52` |
| Validate-Muster + Registrierung | `scripts/lib/consistency/surface_profiles.py:36`, `:108-124`; `scripts/lib/cli_commands.py:2007-2010` |
| Drift-Leser kennt zwei Protokolle, sonst Claude-Fallback | `scripts/lib/consistency/hook_drift.py:200-249` |
| Settings-Template enthält `"hooks": {}` | `templates/configs/GEMINI.settings-template.json:1-5` |
| CLI-Hook-Doku (Sekundärquelle, 10 Events, `.gemini/settings.json`) | `docs/providers/gemini-cli.md:151-183` |
| Capability: `hooks: true`, Runtime-Gate `gemini-cli: advisory` | `config/provider-capabilities.yaml:312`, `:325-327` |
| Tests pinnen heute das Antigravity-Ziel für den Gemini-Eintrag | `tests/test_provider_hooks_config.py:54-97` |

**Der Bug besteht unverändert:** Unter dem Profil `gemini-cli` schreibt der Sync
weiterhin nach `.agents/hooks.json` (geerbt), und `--validate` meldet keinen
Ziel-Konflikt. `tests/test_provider_hooks_config.py:82-97` zementiert diesen Zustand
sogar („nichts unter `.gemini/` darf Hooks sein") und muss profilbewusst umgeschrieben
werden.

## 3. Klassifikation (F7)

| Kriterium | Befund |
|---|---|
| Dateizahl | Design: XL. Diese Spec: PR A+B ~8-10 Dateien (Config, `providers.py`, neues Consistency-Modul, `cli_commands.py`, `hook_drift.py`, 2-3 Tests, Doku); PR C zusätzlich Writer/Cleanup/Rebaseline |
| Contract | ja — Config-Contract über Profil-Grenze, `--validate`-Finding, Hook-Registrierungsformat |
| Datenmodell/Schema | ja in PR C (Registrierungsartefakt-Format), nein in PR A+B |
| Subsysteme | Config-Overlay, Hook-Sync, Consistency/Validate, Drift-Erkennung |

**Entscheidung: XL / Architectural** wie im Design. Der Architectural-Charakter liegt
in PR C (Writer + Protokoll-Aktivierung); PR A+B sind als Bounded-Teilmenge
implementierbar und werden hier trotzdem unter der XL-Spec geführt, damit ein
Trace-Anker existiert.

## 4. Nicht-Ziele

- Kein Redesign der Optionen A–D (Design §9 bleibt Entscheidung).
- Keine Live-Probe; #860 wird nicht umgangen.
- Keine Änderung an `bash_tool_name`/`code_execution` (#1171, Design OQ-7).
- Keine Änderung an Agent-Discovery, Default-Pfaden (#1411), Skills-Pfad (#1416).
- Keine Schema-Behauptung über CLI-Payloads (U1-U5), bevor Evidenz sie promotet.
- Kein Dual-Write (Design §8, Option C verworfen).
- Keine Hooks-Aktivierung unter dem CLI-Profil, solange der Writer fehlt (§7, Sequenz-Falle).

## 5. Begriffe

| Begriff | Bedeutung |
|---|---|
| Produkt-Token | semantischer Name der Oberfläche, die ein Artefakt liest (`gemini-cli`, `antigravity`, `claude-code`) |
| Protokoll-Produkt | Produkt, zu dem ein `hook_protocol`-Wert gehört (`HOOK_PROTOCOL_PRODUCT`) |
| Quellen-Pin | Evidenz mit Commit-SHA + `Datei:Zeile` im Upstream-Repo (Design §11 Promotion-Regel) |
| Promotion | U-Annahme → verifiziert (Quellen-Pin oder Live-Probe) |
| A/B/C | Implementierungsstufen aus §7 |

## 6. Interface Contracts

### IC-1 — Config-Keys (pro Profil)

Zielbild (Design IC-1, additiv):

```yaml
providers:
  Gemini:
    hook_product: gemini-cli        # Default-Oberfläche ist laut #1160 die CLI
    surface-profiles:
      gemini-cli:
        hook_product: gemini-cli
      antigravity:
        hook_product: antigravity
        # Hooks bleiben .agents/* (geerbt)
```

- `hook_product` ist ein normaler Registry-Key (Overlay via
  `surface_view.apply_surface_profiles`), kein view-only Key.
- `hook_protocol`/`hooks_dir`/`hooks_config_file` bleiben im Profil `gemini-cli`
  **unverändert geerbt**, bis PR C sie gemeinsam mit dem Writer setzt.
- `hook_event_map` ist ein Profil-Key (Design OQ-2: kleinster Diff, Overlay
  vorhanden); Werte erst nach U2-Promotion.

**Ableitung gegenüber dem Design (RVW2-01):** Design IC-4 sagt „ohne
`hook_product` kein Check", Design OQ-8 will einen WARNING für den Default. Beides
ist nur vereinbar, wenn `hook_product` auch am Provider-Block hängt (Default-Surface)
und das Profil es überschreibt. Der Block-Key erzeugt keine generierte Datei und
ändert keinen Output.

### IC-2 — Validate-Prädikat `hook-target`

Neues Modul `scripts/lib/consistency/hook_target.py` nach dem Muster von
`surface_profiles.py` (`CHECK_HOOK_TARGET = "hook-target"`), registriert direkt nach
`check_surface_profiles` (`scripts/lib/cli_commands.py:2010`).

```python
CHECK_HOOK_TARGET = "hook-target"

def check_hook_targets(
    config: object,
    provider_config: object,
    config_label: str = "project.yaml",
) -> list[Finding]:
    ...
```

Prädikat (provider-agnostisch, datengetrieben):

```
für jede Provider-Entry mit has_hooks == true:
    protocol = entry.hook_protocol
    product  = entry.hook_product              # nach Profil-Overlay
    expected = HOOK_PROTOCOL_PRODUCT.get(protocol)
    wenn product und expected und product != expected:
        severity = ERROR wenn ein Profil explizit gewählt ist, sonst WARNING
        Finding: "<provider>: hooks werden nach <artifact> geschrieben,
                  das Produkt <product> liest sie nicht (Protokoll gehört zu <expected>)"
```

Fehlerpfade: fehlt `hook_product` oder `expected` → kein Finding (kein Raten); ein
gesetztes, aber unbekanntes `hook_protocol` bleibt Warnung des Syncs
(`scripts/lib/hooks.py:812-816`), das Prädikat prüft zusätzlich Parity für unterstützte
Protokolle. Malformed Config → Finding oder Skip, nie Raise.

### IC-3 — Protokoll→Produkt-Tabelle (`scripts/lib/providers.py`)

```python
#: protocol -> product that reads its registration artifact (validate parity).
HOOK_PROTOCOL_PRODUCT: dict[str, str] = {
    "claude-code-json": "claude-code",
    "antigravity-hooks-json": "antigravity",
    # "gemini-cli-settings-json": "gemini-cli",   # erst mit PR C / Evidenz
}
SUPPORTED_HOOK_PROTOCOLS = {"claude-code-json", "antigravity-hooks-json"}  # unverändert in A+B
```

Parity-Test: jede `hook_protocol` in der Registry mit unterstütztem Protokoll hat
einen Produkt-Eintrag; kein Eintrag ohne zugehörigen Protokoll-Kontext.

### IC-4 — Event-Map als Daten

```yaml
# Profil gemini-cli, erst PR C (Werte brauchen U2-Evidenz)
hook_event_map:
  PreToolUse: <CLI-Event>
  PostToolUse: <CLI-Event>
  Stop: <CLI-Event>
```

Validierung (PR B, ohne Werte):
- Wert muss ein Mapping `agent-meta-Event -> nicht-leerer String` sein;
- unbekanntes agent-meta-Event → Finding `hook-target` (WARNING) oder Sync-Warnung;
- leere/ungültige Werte → Finding, kein Raise;
- fehlt das Mapping für ein aktives Event im Writer (PR C): Warnung + Hook wird
  nicht registriert (Fehlerpfad statt Silent Skip, Design IC-3).

### IC-5 — Writer-Seam (PR C, nach Evidenz)

Signatur wie Design IC-2:

```python
def _update_gemini_cli_settings_hooks(
    project_root: Path,
    previously_managed: set[str],
    now_managed: set[str],
    active_entries: list[dict],
    log: SyncLog,
    dry_run: bool,
    provider_config: dict,
) -> None
```

Invarianten (Design IC-2/IC-5):
- Ziel ist ausschließlich `settings_file`; `hooks_config_file` wird weder gelesen
  noch angelegt.
- Read-modify-write; fremde Keys (`mcpServers`, `context`, Nutzer-Hooks,
  `"hooks": {}` aus dem Template) bleiben erhalten.
- Identität über `parse_hook_settings_command` (`hooks.py:210-235`), nie über
  exakte Strings.
- Idempotent (`is_unchanged`), malformed JSON / Nicht-Objekt / `hooks` kein Objekt
  → Warnung, kein Write.
- Kein `_agent-meta`-Top-Level-Marker.

### IC-6 — Vorgänger-Cleanup

Design IC-6: Vor dem ersten Write im neuen Ziel prüft der Sync das verwaltete
Vorgänger-Artefakt (`hooks_config_file` des nicht gewählten Profils) und entfernt nur
Stems aus `.agent-meta-managed` des Vorgänger-`hooks_dir`. Ohne auffindbaren Index:
Warnung, keine Löschung.

### IC-7 — Drift-Leser

`_registered_hook_stems` (`hook_drift.py:200-249`) erhält einen dritten Zweig für
`gemini-cli-settings-json`: event-keyed `hooks`-Block in `settings_file`, Stems über
`parse_hook_settings_command`. Unbekanntes Protokoll fällt weiter auf Claude-Form
zurück (heutiges Verhalten).

## 7. Umsetzungs-Split

### A. Implementierbar jetzt (kein CLI-Probe, kein Deployment-Wechsel)

| # | Task | Dateien |
|---|---|---|
| A1 | `hook_product` am Gemini-Block + in beiden Profilen; Produkt-Tabelle (IC-1, IC-3) | `config/ai-providers.yaml`, `scripts/lib/providers.py` |
| A2 | `hook-target`-Prädikat + Registrierung + Tests (IC-2) | `scripts/lib/consistency/hook_target.py` (neu), `scripts/lib/cli_commands.py`, `tests/test_hook_target_validate.py` (neu) |
| A3 | Event-Map-Validierung ohne Werte (IC-4) | `scripts/lib/providers.py` oder `consistency/hook_target.py`, Tests |
| A4 | Drift-Leser-Zweig für das neue Protokoll (IC-7), synthetische Fixtures | `scripts/lib/consistency/hook_drift.py`, Tests |
| A5 | Profilbewusste Korrektur der heutigen Ziel-Pins: `antigravity` bleibt `.agents/*`; `gemini-cli` erwartet das Settings-Ziel | `tests/test_provider_hooks_config.py:54-97` |

**Sequenz-Falle (verbindlich):** `hook_protocol: gemini-cli-settings-json` darf
**nicht** in das Profil, bevor der Writer existiert und das Protokoll in
`SUPPORTED_HOOK_PROTOCOLS` steht. `provider_hooks_supported`
(`scripts/lib/providers.py:1141-1149`) würde sonst `false` liefern und Hooks
still gar nicht mehr deployen.

### B. Implementierbar mit gepinnter CLI-Quellen-Evidenz (kein Live-Probe)

Voraussetzung: U1-U4/U6 sind per Quellen-Pin promotet (Design §11:
Commit-SHA + `Datei:Zeile`, z. B. `packages/core/src/hooks/*` und die
Settings-Loader-Stelle). Der Pin wird als Evidenzdatei abgelegt und im PR zitiert.

| # | Task | Evidenz |
|---|---|---|
| B1 | Event-Map-Werte + `hook_protocol`-Konstante im Profil (IC-4) | U2 |
| B2 | Writer gegen `.gemini/settings.json` (IC-5) + Unit-Tests mit synthetischen Settings-Fixtures | U1, U4 |
| B3 | Vorgänger-Cleanup + Migrationstest (IC-6) | Design IC-6 |
| B4 | `hooks_dir`-Wechsel auf `.gemini/hooks` **nur zusammen mit** B3 (Design R5) | OQ-9 |
| B5 | Whitelist-Eintrag, Doku, Rebaseline | Folge PR |

### C. Braucht Live-Probe (#860, auf diesem Host blockiert)

| # | Frage | U |
|---|---|---|
| C1 | Trust-/Fingerprint-Verhalten bei Settings-Rewrites | U5 |
| C2 | CLI ignoriert `.agents/hooks.json` nachweislich | U6 (per Design §11 auch durch gepinnte Loader-Stelle ersetzbar) |
| C3 | End-to-End: Event feuert, Payload/Exit-Semantik stimmt | U3, Laufzeit |
| C4 | Standardaktivierung der Hooks unter dem Profil | Entscheidung nach C1-C3 |

**Status:** #860 ist auf diesem Host `blocked`; es wird **kein** Live-Probe geplant.
Bis zur Promotion gilt: kein Emission-Code für das neue Protokoll.

## 8. Acceptance Criteria

- **AC-1430-1 (Validate sichtbar):** Gegeben `provider-options.Gemini.surface-profile:
  gemini-cli` auf dem heutigen Stand, wenn `--validate` läuft, dann erscheint ein
  `hook-target`-Finding mit Severity ERROR, das `.agents/hooks.json` und Produkt
  `gemini-cli` nennt. Mit `antigravity` keine `hook-target`-Meldung; ohne Profilwahl
  nur WARNING.
- **AC-1430-2 (Kein Deployment-Wechsel in A):** `SUPPORTED_HOOK_PROTOCOLS` ist
  unverändert; alle generierten Dateien sind byte-identisch (Goldens).
- **AC-1430-3 (Parity):** Jedes unterstützte `hook_protocol` hat einen
  `HOOK_PROTOCOL_PRODUCT`-Eintrag und umgekehrt; Test läuft ohne Netz.
- **AC-1430-4 (Event-Map):** Unit-Tests: gültige Map, Nicht-Mapping, unbekanntes
  Event, leerer Wert, fehlende Map → definierte Findings/Warnungen, nie Raise.
  In A wird keine Map ausgeliefert.
- **AC-1430-5 (Drift-Leser):** Ein event-keyed Settings-Fixture liefert die
  registrierten Stems; der bisherige Antigravity- und Claude-Zweig bleibt
  byte-gleich.
- **AC-1430-6 (Writer, PR C):** Fremde Keys (`mcpServers`, `context`, Nutzer-Hooks,
  leeres `hooks`) überleben; zweiter Lauf ist idempotent; malformed JSON bleibt
  unangetastet; nur geparste agent-meta-Befehle werden ersetzt/entfernt.
- **AC-1430-7 (Cleanup, PR C):** Nur Stems aus dem Vorgänger-Index werden entfernt;
  fremde Keys bleiben; ohne Index Warnung und keine Löschung.
- **AC-1430-8 (Antigravity byte-identisch):** Für das Profil `antigravity` und den
  Default ohne Profilwahl ändert sich keine generierte Datei.
- **AC-1430-9 (Evidenz-Ledger):** Jede Annahme U1-U6 hat im Plan/PR einen Stand
  `pinned-source` | `probe-pending` | `unverified` mit Quelle; kein PR behauptet
  mehr, als sein Stand trägt.
- **AC-1430-10 (Probe-frei testbar):** Alle Tests aus A und B laufen ohne installierte
  Gemini CLI, ohne Netz und ohne `#860`.

## 9. Offene Fragen + Defaults

| # | Frage | Default |
|---|---|---|
| OQ-1 (Design) | Skript-Ablage `.gemini/hooks` vs. `.agents/hooks`? | In A/B `.agents/hooks` bleiben; Wechsel nach `.gemini/hooks` nur in PR C zusammen mit IC-6-Cleanup (versöhnt Design-OQ-1 mit Risiko R5) |
| OQ-2 (Design) | Event-Map im Profil oder separate Datei? | Profil-Key `hook_event_map` |
| OQ-3 (Design) | Interim-Verhalten: WARNING, ERROR oder Hooks sofort stoppen? | ERROR bei explizitem Profil, WARNING ohne Profilwahl; kein Deploy-Stopp in A |
| OQ-4 (Design) | Neues Protokoll vor Evidenz in `SUPPORTED_HOOK_PROTOCOLS`? | **Nein** |
| OQ-5 (Design) | Payload-Adapter nötig? | „Ja" nur für Aufwandsschätzung; gebaut erst bei U3-Evidenz |
| OQ-6 (Design) | `hooks: {}` aus dem Template entfernt oder behalten? | Immer behalten |
| OQ-7 (Design) | `bash_tool_name` im selben Change? | Nein, #1171 |
| OQ-8 (Design) | Prädikat auch ohne Profilwahl? | Ja, WARNING |
| OQ-9 | `hook_product` am Provider-Block? | Ja: Block = Default-Surface-Produkt, Profil überschreibt (RVW2-01) |
| OQ-10 | Known-Issues-Registry-Eintrag für `hook-target`? | Ja, sobald der Check existiert (`target: hooks_config_file`) |
| OQ-11 | Wo wird der Quellen-Pin abgelegt? | `docs/analysis/evidence/2026-12-08-gemini-cli-hook-source-pin.md` mit Commit-SHA + Datei:Zeile |
| OQ-12 | Wird das Profil `gemini-cli` in PR C automatisch aktiv? | Nein; Aktivierung bleibt Projekt-Entscheidung (`provider-options`), der Sync ändert nur das Verhalten des gewählten Profils |

## 10. Risiken

| ID | Risiko | Mitigation |
|---|---|---|
| R1 | Writer gegen falsches Schema | Evidenz-Gate §7B; Tests mit gepinntem Beispiel |
| R2 | Doppelte Hook-Ausführung (alt + neu) | IC-6-Cleanup + Test „genau eine Registrierung pro Stem" |
| R3 | `settings.json`-Merge verliert MCP-/Nutzer-Keys | read-modify-write, Fixture-Tests, Idempotenz |
| R4 | Trust-Prompt-Spam (U5) | erst nach Probe entscheiden; bis dahin nicht aktivieren |
| R5 | `hooks_dir`-Wechsel lässt Skripte verwaisen | OQ-1: Wechsel nur mit Cleanup |
| R6 | Validate-False-Positives | Prädikat nur bei gesetztem `hook_product`; Default WARNING |
| R7 | Tier-A-Gate kippt durch Protokoll-Whitelist | Whitelist additiv erst in PR C; `all_providers_support_hooks`-Tests |
| R8 | Profil setzt Protokoll zu früh → Hooks still aus | Sequenz-Falle §7A, Test „Profil-Protokoll ⊆ SUPPORTED_HOOK_PROTOCOLS" |
| R9 | Tests zementieren den Bug (`test_provider_hooks_config.py:82-97`) | A5: profilbewusst umschreiben, Antigravity-Assertions behalten |

## 11. Review

**Runde 1 (Self-Review, concept-reviewer-Rubrik): CHANGES_REQUESTED.**

- RVW1-01 (MAJOR): Profil könnte `hook_protocol` vor der Whitelist setzen →
  `provider_hooks_supported` false, Hooks still aus. → Sequenz-Falle + R8.
- RVW1-02 (MAJOR): Validate-Prädikat ohne `hook_product` wäre ein No-op. →
  A1 und A2 im selben PR.
- RVW1-03 (MAJOR): `tests/test_provider_hooks_config.py:82-97` widerspricht dem
  Zielbild. → A5, profilbewusst statt löschen.
- RVW1-04 (MINOR): `hooks_dir`-Wechsel erzeugt Waisen. → OQ-1/B4.
- RVW1-05 (MINOR): Severity im Default ungeklärt. → OQ-3/OQ-8.

**Runde 2 (Self-Review): CHANGES_REQUESTED.**

- RVW2-01 (MAJOR): Design IC-4 („ohne hook_product kein Check") vs. OQ-8
  (WARNING im Default) widersprüchlich. → OQ-9: `hook_product` am Provider-Block.
- RVW2-02 (MINOR): Evidenz-Ablage für Quellen-Pins fehlte. → OQ-11.

**Runde 3 (Self-Review): PASS.** Keine offenen BLOCKER/MAJOR; MINOR/INFO sind OQs
mit Defaults.

**Grenze:** Formaler `concept-reviewer`-Lauf ist in dieser Runtime nicht synchron
möglich (Subagenten laufen immer im Hintergrund) und bleibt Teil des
Approval-Gates. Diese Runden sind Orchestrator-Self-Review.

## 12. PR-Aufteilung

| PR | Inhalt | Voraussetzung |
|---|---|---|
| **PR A** `feat: hook-target validate + product table` | A1, A2, A5, Doku-Notiz; kein Protokoll-Wechsel, keine Whitelist-Änderung | #1430 approval |
| **PR B** `feat: hook event-map schema + drift reader` | A3, A4; Protokoll-Konstante intern, nicht in der Whitelist | PR A |
| **PR C** `feat: gemini-cli hook writer` | B1-B5 + Rebaseline + Doku; setzt Profil-Protokoll, Whitelist und Writer **gemeinsam** | Quellen-Pin (U1-U4 abgedeckt), PR A/B |
| **PR D** (blockiert) | C1-C4 Live-Verifikation | #860 entblockt; **nicht geplant** |

## 13. Trace-Anker

`spec-id: SPEC-gemini-cli-hook-target-impl-2026-12-08` (dieses Dokument → Plan).
Design-Vorgänger: `SPEC-gemini-cli-hook-target-2026-12-05` (unverändert gültig).
