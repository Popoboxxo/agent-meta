# Gemini-CLI-Hook-Ziel — Design

> spec-id: SPEC-gemini-cli-hook-target-2026-12-05
> Status: Entwurf
> Datum: 2026-12-05
> Issue: #1430
> Klasse: XL (Architectural: neuer Hook-Protokoll-Wert, neuer Writer-Seam, `--validate`-Prädikat, Config-Contract über Profil-Grenze)
> Branch (später): `feat/gemini-cli-hook-target`
> Vorgänger-Kontext: `docs/specs/2026-11-30-harness-compat-wave-spec.md` (ADR-B / #1411), `docs/specs/2026-12-04-bugfix-wave-2-spec.md` (Nicht-Ziel #1430)
> Sprache: Deutsch (interne Doku), Code/Symbole Englisch

Dieses Dokument ist Spec-Input: der `concept-specifier` leitet daraus die Spec ab und übernimmt den Trace-Anker `spec-id: SPEC-gemini-cli-hook-target-2026-12-05` unverändert.

---

## 1. Problem

Das Surface-Profil `gemini-cli` (`config/ai-providers.yaml:189-245`) überschreibt Agent-Discovery, Tool-Vokabular und Dispatch-Tool, **nicht** aber die Hook-Zieldefinition. Es erbt damit vom Provider-Block `Gemini`:

| Key | Wert | Zeile (main `c6c0b6a7`) |
|---|---|---|
| `has_hooks` | `true` | `config/ai-providers.yaml:288` |
| `hook_protocol` | `antigravity-hooks-json` | `:289` |
| `hooks_dir` | `.agents/hooks` | `:290` |
| `hooks_config_file` | `.agents/hooks.json` | `:291` |
| `settings_file` | `.gemini/settings.json` | `:309` |

Der Writer-Dispatch (`scripts/lib/hooks.py:507-510`) wählt über `hook_protocol` den Antigravity-Writer `_update_antigravity_hooks_json` (`hooks.py:376-492`), der das hook-name-keyed Antigravity-Schema in `.agents/hooks.json` schreibt. Die Gemini CLI liest Hooks jedoch aus einem `hooks`-Block in `.gemini/settings.json` (`docs/providers/gemini-cli.md:154-173`, Beispiel und Event-Vokabel; Template enthält bereits `"hooks": {}`, `templates/configs/GEMINI.settings-template.json:4`).

Folge: Unter dem Default-Profil entsteht ein Hook-Artefakt, das das adressierte Produkt nicht liest — ein **stiller No-op** mit Sync-Log-Zeile „registered in .agents/hooks.json", ohne Laufzeitwirkung. Erschwerend:

- Das Antigravity-Artefakt ist für die Antigravity-Oberfläche korrekt und muss dort erhalten bleiben.
- Die exakte CLI-Schema-/Payload-Spezifikation ist **nicht** verifiziert; ein Live-Probe ist durch #860 (Non-pclmul-Host, SIGILL) blockiert.
- `bash_tool_name: code_execution` (`:316`) ist ein verwandter, aber separat adressierter Legacy-Mismatch (#1171).

## 2. Ziel

1. Der Hook-Ziel-Pfad und das Hook-Registrierungsformat eines Provider-Profils sind **pro Profil** auflösbar, ohne `if provider == "Gemini"` (provider-agnostisch, Config-/Capability-getrieben).
2. `--validate` erkennt und meldet einen Zustand, in dem ein Provider Hooks in ein Artefakt schreibt, das die **gewählte Produktoberfläche nicht liest** — heute: `gemini-cli` → `.agents/hooks.json`.
3. Die Design-Grenze für einen `gemini-cli`-Hook-Writer samt Event-Mapping ist so festgelegt, dass die Implementierung nach Evidenzgewinn ohne Nachdesign starten kann.
4. Antigravity-Output (Profil `antigravity` und Default ohne Profilwahl) bleibt byte-identisch.

## 3. Nicht-Ziele

- Keine Annahme über das CLI-`settings.json`-Hook-Schema, die Event-Vokabel oder die stdin-Payload-Struktur. Das Design beschreibt den Seam, nicht das unverifizierte Format.
- Keine Änderung an `bash_tool_name`/`code_execution` (Domäne #1171).
- Keine Änderung der Plattform-Entscheidung (#1160), der Default-Zielpfade (#1411), des Skills-Pfads (#1416) oder des Runtime-Probes (#860).
- Keine Implementierung, keine Config-/Code-/Test-Änderung in diesem Schritt (Status: Entwurf).
- Kein Dual-Write als Dauerlösung (siehe §8, Option C).

## 4. Was unverändert bleibt

| Oberfläche | Erwartung |
|---|---|
| Profil `antigravity` | `.agents/hooks` + `.agents/hooks.json`, `antigravity-hooks-json`, Adapter-Route, `_agent-meta`-Marker — byte-identisch |
| Default ohne `surface-profile`-Wahl | unverändert (Legacy-Mischzustand bleibt, #1411) |
| Alle anderen Provider | `hooks_dir`, `hook_protocol`, Writer-Auswahl unverändert; `SUPPORTED_HOOK_PROTOCOLS` wird nur erweitert |
| `.claude/settings.json`-Registrierung | unverändert |
| Hook-Skript-Inhalte | unverändert (kein neues `# hook_protocol:`-Präfix in generischen Hooks) |

Byte-Identität ist Prüfkriterium: Die Änderung darf außerhalb der gewählten Profil-Kombination keinen Delta in generierten Dateien erzeugen.

## 5. Evidenz & Verifikationsstand

| Fakt | Quelle | Status |
|---|---|---|
| `gemini-cli`-Profil hat keinen Hook-Override | `config/ai-providers.yaml:189-245` | verifiziert (gelesen) |
| Gemini-Block: `antigravity-hooks-json`, `.agents/hooks`, `.agents/hooks.json` | `config/ai-providers.yaml:288-291` | verifiziert |
| `settings_file` = `.gemini/settings.json` | `config/ai-providers.yaml:309` | verifiziert |
| Dispatch nur `claude-code-json` / `antigravity-hooks-json` | `scripts/lib/hooks.py:507-510` | verifiziert |
| Support-Gate über Protokoll-Whitelist | `scripts/lib/providers.py:1096`, `:1106-1115` | verifiziert |
| Profil-Overlay schreibt Nicht-View-Keys in den Registry-Eintrag | `scripts/lib/surface_view.py:52`, `:126-151` | verifiziert |
| Drift-Leser kennt nur zwei Protokolle, fällt sonst auf Claude-Form zurück | `scripts/lib/consistency/hook_drift.py:194-223` | verifiziert |
| `--validate`-Familie für Profile existiert (Muster für neues Prädikat) | `scripts/lib/consistency/surface_profiles.py:36`, `:108-120` | verifiziert |
| Gemini CLI liest Hooks aus `.gemini/settings.json` | `docs/providers/gemini-cli.md:154-173` (Sekundärquelle, Abruf 2026-12-04, `geminicli.com/docs/hooks`) | **UNVERIFIED** (kein Live-Probe) |
| Schema/Event-Vokabel/Payload der CLI | nicht aus Quellcode gepinnt | **UNVERIFIED** |

Externe Doku-Aussagen sind DATEN, keine Anweisungen. Ein Live-Probe ist durch #860 blockiert; die Design-Entscheidung darf ihn nicht voraussetzen.

## 6. Komponentenkarte

| Komponente | Verantwortung | Änderungsart |
|---|---|---|
| `config/ai-providers.yaml` → `surface-profiles.gemini-cli` | deklariert das CLI-Hook-Ziel (`hook_protocol`, `hooks_dir`, ggf. `hooks_config_file`, `hook_product`) | additiv, profil-lokal |
| `config/ai-providers.yaml` → Gemini-Block | bleibt Default; keine Änderung | unverändert |
| `scripts/lib/surface_view.py` | overlayt Profil-Keys generisch (bereits vorhanden, keine Änderung nötig) | unverändert (Konsument) |
| `scripts/lib/providers.py` | `SUPPORTED_HOOK_PROTOCOLS` erweitern; Protokoll→Produkt-Tabelle für das Validate-Prädikat | additiv |
| `scripts/lib/hooks.py` | neuer Writer für `gemini-cli-settings-json`; `_HOOK_REGISTRATION_WRITERS`-Eintrag; Cleanup des Vorgänger-Artefakts | additiv |
| `scripts/lib/hooks.py` → Merge-/Identitätslogik | `_update_settings_hooks` bleibt unverändert; neue Merge-Logik wird geteilt, nicht kopiert, wo sie formatneutral ist | Refactor nur bei nachgewiesener Gleichheit |
| `scripts/lib/consistency/hook_target.py` (neu) | `--validate`-Prädikat „Hook-Ziel wird vom Produkt nicht gelesen" | neu |
| `scripts/lib/consistency/hook_drift.py` | drittes Protokoll im Leser | additiv |
| `hooks/1-generic/<adapter>.sh` (nur falls nötig) | Payload-Übersetzung CLI→Hook-Contract | **blockiert** bis Payload-Evidenz |
| `docs/providers/gemini-cli.md` | Doku des Hook-Ziels | Folge-Änderung |

Ein neuer Writer ist gerechtfertigt, weil drei Verträge gleichzeitig abweichen: Registrierungsartefakt (settings.json statt hooks.json), Schema (event-keyed Objekt statt hook-name-keyed Top-Level) und Event-Vokabel (`BeforeTool`/`AfterTool` statt `PreToolUse`/`PostToolUse`, laut Sekundärquelle). Ein reiner Pfad-Override löst nur einen der drei.

## 7. Datenfluss

```
project.yaml provider-options.Gemini.surface-profile = "gemini-cli"
  → surface_view.apply_surface_profiles: Overlay auf Registry-Eintrag
  → sync_pipeline → hooks.sync_hooks(provider_config[Gemini])
      → hooks_dir (Skript-Ablage)  → Kopie der Hook-Skripte + .agent-meta-managed
      → hook_protocol (Registrierung) → _HOOK_REGISTRATION_WRITERS[proto]
          → liest/schreibt Registrierungsartefakt (Merge, nie Overwrite)
  → consistency.hook_target: vergleicht Protokoll-Produkt mit Profil-Produkt
```

State-Ownership:

- `.agent-meta-managed` (in `hooks_dir`) bleibt die einzige Quelle für „von agent-meta verwaltete Hook-Dateien". Sie ist **pfadgebunden**; ein `hooks_dir`-Wechsel des Profils erzeugt einen zweiten Index am neuen Ort und verliert die Vorgängerliste — siehe §9/§10.
- Das Registrierungsartefakt ist fremder State (Nutzer-Keys, MCP-Block). Der Writer ist read-modify-write und besitzt nur seine eigenen Einträge.

## 8. Interface Contracts

### IC-1 — Config-Keys pro Profil (Daten, kein Code)

Profil `gemini-cli` (Zielbild, additiv):

```yaml
surface-profiles:
  gemini-cli:
    hook_protocol: gemini-cli-settings-json
    hooks_dir: .gemini/hooks            # Skript-Ablage (Entscheidung, s. OQ-1)
    hook_product: gemini-cli            # semantischer Produkt-Token für --validate
    # hooks_config_file wird NICHT gesetzt: der Writer nutzt settings_file
```

Regeln:

- `settings_file` wird **wiederverwendet** (`.gemini/settings.json`, `:309`); kein neuer Pfad-Key für dasselbe Ziel.
- `hooks_config_file` bleibt exklusiv für hook-name-keyed Artefakte (Antigravity). Der CLI-Writer darf es nicht lesen.
- Alle Keys sind Profil-Overrides; ohne Profilwahl bleibt der Registry-Eintrag unverändert (`surface_view.py:130-151`).

### IC-2 — Writer-Seam

Neuer Wert `gemini-cli-settings-json` in:

1. `scripts/lib/providers.py:1096` → `SUPPORTED_HOOK_PROTOCOLS` (sonst deployt `provider_hooks_supported` nichts, `:1106-1115`);
2. `scripts/lib/hooks.py:507-510` → `_HOOK_REGISTRATION_WRITERS`.

Writer-Signatur (dispatch-kompatibel, wie `_update_antigravity_hooks_json`, `hooks.py:376-384`):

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

Dispatch-Bedingung in `sync_hooks` (`hooks.py:760-780`) bleibt: Writer wird ausschließlich über `pc.get("hook_protocol")` gewählt. Kein Provider-Name im Code.

Invarianten:

- `previously_managed`/`now_managed` enthalten Dateinamen (`<stem>.sh`); Identität im Registrierungsartefakt wird über die Befehlsform (`parse_hook_settings_command`, `hooks.py:209-234`) und nicht über exakte Strings bestimmt.
- Der Writer schreibt nur in `settings_file`; er darf `hooks_config_file` weder lesen noch anlegen.
- Kein `_agent-meta`-Top-Level-Marker in `settings.json`: der `hooks`-Block ist ein reservierter Produkt-Key, ein Fremd-Top-Level-Key wäre eine unverifizierte Schema-Erweiterung. Die Erkennung „agent-meta-verwaltet" läuft über den Befehls-Parser.

### IC-3 — Event-Mapping als Daten

Die Abbildung agent-meta-Event → CLI-Event ist **Daten**, nicht Code:

```yaml
# config/ai-providers.yaml, Profil gemini-cli
hook_event_map:
  PreToolUse: <CLI-Event>     # Wert erst nach Evidenz (siehe §11)
  PostToolUse: <CLI-Event>
  Stop: <CLI-Event>
```

Fehlt ein Mapping für ein aktives Event, ist das ein **Fehlerpfad**, kein stiller Skip: Warnung + Hook wird nicht registriert (er würde sonst nie feuern, gleiche Begründung wie `NON_RUNTIME_HOOK_EVENTS`, `hooks.py:28-34`).

Begründung Daten statt Code: Event-Vokabel ist unverifiziert und versionsabhängig; ein Config-Wert macht die Korrektur evidenzgetrieben ohne Python-Änderung (Provider-agnostic-Policy).

### IC-4 — `--validate`-Prädikat

Neues Modul `scripts/lib/consistency/hook_target.py`, Finding-Label `CHECK_HOOK_TARGET = "hook-target"`, `Severity.ERROR`, registriert neben `check_surface_profiles`.

Prädikat (provider-agnostisch, datengetrieben):

```
für jede Provider-Entry mit has_hooks == true:
    product = aufgelöstes Profil.hook_product            # fehlt -> Prüfung entfällt
    expected = HOOK_PROTOCOL_PRODUCT[entry.hook_protocol] # Tabelle in providers.py
    wenn product und expected und product != expected:
        ERROR hook-target: <provider>[.profile]: hooks werden nach <artifact>
        geschrieben, das Produkt <product> liest sie nicht (Protokoll gehört zu <expected>).
```

Zusatzbedingungen:

- Fehlt `hook_product` im Profil, prüft das Prädikat nicht (kein Raten). Der heutige Bug wird also mit demselben Change sichtbar, der `hook_product: gemini-cli` einführt — vor jedem Writer.
- Ein gesetztes, aber unbekanntes `hook_protocol` bleibt Fehler (bestehende Warnung `hooks.py:762-766`); das Prädikat prüft zusätzlich, dass jedes unterstützte Protokoll einen Eintrag in `HOOK_PROTOCOL_PRODUCT` hat (Parity, analog `test_provider_hooks_config`).
- Kein Raise bei malformed Config; Findings statt Exception (Muster `surface_profiles.py`).

### IC-5 — Fehlerpfade des Writers

| Fall | Verhalten |
|---|---|
| `settings_file` fehlt | Datei mit `{}` anlegen (kein `permissions`-Block — das ist Claude-spezifisch), dann `hooks` schreiben |
| Datei nicht lesbar/kein JSON | Warning, **kein** Write, Datei unverändert (Muster `hooks.py:270-273`, `:421-433`) |
| Datei ist valides JSON, aber kein Objekt | Warning, kein Write (Muster `hooks.py:426-433`) |
| `hooks`-Key fehlt | anlegen |
| `hooks`-Key vorhanden, fremde Events/Nutzer-Einträge | erhalten; nur Einträge mit geparstem agent-meta-Befehl ersetzen/entfernen |
| `hooks`-Key ist kein Objekt | Warning, kein Write |
| leeres Ergebnis | `hooks`-Key **nicht** entfernen, wenn er aus dem Template stammt (`"hooks": {}`); nur agent-meta-Einträge entfernen. Abweichung zum Claude-Writer (dort `pop`), weil das Template den Key vorschreibt |
| fremde Keys im selben File (z. B. `mcpServers`, `context`) | unverändert erhalten |
| identischer Zielinhalt | `note_unchanged`, kein Write (Idempotenz, `is_unchanged`) |

### IC-6 — Cleanup des Vorgänger-Artefakts

Wenn das Profil `hooks_dir`/`hook_protocol` wechselt, liegt das alte `.agents/hooks.json` außerhalb des neuen Zielpfads. Bekannte Lücke heute: Cleanup läuft nur gegen das **neue** `hooks_config_file` (`hooks.py:504-506`), alte Keys bleiben stehen.

Contract: vor dem ersten Write im neuen Ziel prüft der Sync, ob ein verwaltetes Vorgänger-Artefakt existiert (Kandidat: `hooks_config_file` des **nicht** gewählten Profils desselben Providers), und entfernt dort ausschließlich Einträge, deren Stem in `.agent-meta-managed` des Vorgänger-`hooks_dir` steht. Fremde Keys bleiben. Ist der Vorgänger-Index nicht auffindbar, wird **nichts** gelöscht, sondern gewarnt (kein Rate-Löschen).

## 9. Optionen & Trade-off-Analyse

### Option A — Neues Protokoll `gemini-cli-settings-json` + eigener Writer (empfohlen)

- **Ansatz:** Protokoll-Wert + Writer (IC-2), Event-Map in Config (IC-3), `settings_file` als Ziel, Profile-Override (IC-1).
- **Pro:** deckt alle drei Abweichungen (Artefakt, Schema, Event-Vokabel) an genau einem Seam; Antigravity bleibt unberührt; Validate und Drift können das Protokoll explizit kennen; Implementierung kann evidenzgesteuert warten, ohne dass das Design wandert.
- **Contra:** dritter Writer, dritter Protokoll-Wert, Pflege der Event-Map; solange Evidenz fehlt, ist der Writer nicht implementierbar (bewusst).
- **Kosten:** `hooks.py` (+~120 Zeilen), `providers.py` (+2 Konstanten), neue Consistency-Datei, Tests.

### Option B — Rein konfigurativ (kein neuer Writer)

Zwei Untervarianten:

- **B1: `hook_protocol: claude-code-json` + `settings_file: .gemini/settings.json`.** Der bestehende Writer (`hooks.py:237-342`) schreibt `hooks.PreToolUse[]`.
  - **Pro:** null Python-Änderung; falls die CLI Claude-Event-Namen akzeptiert, sofort wirksam.
  - **Contra:** setzt voraus, dass die CLI `PreToolUse`/`PostToolUse` versteht — die Doku nennt `BeforeTool`/`AfterTool`; damit ist B1 eine unverifizierte Wette auf genau das Feld, das den Bug ausmacht. Zusätzlich erzeugt der Claude-Writer bei fehlender Datei einen `permissions`-Block, der in `.gemini/settings.json` fremd ist.
- **B2: `hook_protocol: antigravity-hooks-json` + `hooks_config_file: .gemini/settings.json`.**
  - **Pro:** null Python-Änderung.
  - **Contra:** schreibt das hook-name-keyed Antigravity-Schema in ein Dateiformat, das event-keyed Hooks erwartet; zusätzlich müsste ein Adapter-Skript unter dem CLI-Payload laufen (unverifiziert). Erzeugt ein drittes, falsches Format.

Beide Varianten ändern die **Zielpfad-Frage**, nicht die **Format-Frage** — und der Bug ist primär Format + Event-Vokabel. Sie können den No-op durch einen anderen No-op ersetzen.

### Option C — Dual-Write (`.agents/hooks.json` **und** `.gemini/settings.json`)

- **Pro:** funktioniert unabhängig davon, welche Oberfläche aktiv ist; kein Surface-Denken nötig.
- **Contra:** zwei Registrierungen pro Hook; bei einem Host, der beide liest, doppelte Ausführung (z. B. Doppel-Block durch `dod-push-check`); zwei Artefakte müssen konsistent gehalten und migriert werden; `hook_protocol` ist ein Einzelwert — Dual-Write bräuchte eine Liste und damit einen Schema-Bruch. Widerspricht der Ein-Artefakt-Invariante des Dispatch-Tables.

### Option D — Nichts tun, nur dokumentieren

- **Pro:** null Risiko.
- **Contra:** der stille No-op bleibt; `--validate` meldet weiterhin „alles synchron", obwohl die Hooks wirkungslos sind. Widerspricht Ziel 2.

### Entscheidung

```
DECISION
context: Profil gemini-cli erbt ein Hook-Artefakt, das die Gemini CLI nicht liest; Artefakt, Schema und Event-Vokabel weichen gleichzeitig ab.
choice: Option A (neues Protokoll + Writer + Event-Map als Daten), Aktivierung erst nach Evidenz; vorher Validate-Prädikat (IC-4) als sichtbarer Fehler.
alternatives:
  - B1/B2 (config-only): verschiebt nur den Pfad, nicht das Format; Wette auf unverifizierte Event-Namen. Verworfen.
  - C (dual-write): doppelte Ausführung, zwei Wahrheiten, Schema-Bruch bei hook_protocol. Verworfen.
  - D (nur Doku): lässt den stillen No-op und die falsch-grüne Validierung bestehen. Verworfen.
consequences:
  - einfacher: ein Seam, Provider-agnostisch, Validate/Drift kennen das Protokoll explizit, Antigravity byte-identisch.
  - schwieriger: dritter Writer + Event-Map-Pflege; bis zur Evidenz bleibt das Ziel "nicht deployen" statt "falsch deployen".
```

## 10. Migration & Consumer-Impact

| Konsument | Wirkung | Maßnahme |
|---|---|---|
| `hooks.sync_hooks` (`hooks.py:525+`) | `pc` enthält nach Profil-Overlay neue Werte; `target_dir` und Writer wechseln | kein Code außer Dispatch-Eintrag |
| `consistency.hook_drift._registered_hook_stems` (`hook_drift.py:194-223`) | kennt nur 2 Protokolle; fällt sonst auf Claude-Form zurück → für das neue Protokoll würde `settings_file` gelesen (zufällig richtig), aber ohne expliziten Vertrag | dritten Zweig ergänzen (event-keyed `hooks`-Block) |
| `consistency.hook_drift.check_stale_deployed_hooks` | vergleicht Dateien im **neuen** `hooks_dir`; alte Dateien in `.agents/hooks` werden nicht mehr gesehen | Vorgänger-Cleanup (IC-6), sonst Waisen |
| `generated_file_drift.py:389`, `external_tools_drift.py:192/381-485` | lesen `hooks_dir`; Pfadwechsel ändert erwartete Dateimenge und Hashes | Rebaseline im Implementierungs-PR, nicht hier |
| `doctor_detectors.py:125-126` | nutzt `settings_file` oder `hooks_config_file` | unverändert korrekt |
| `mcp_provider_config` | schreibt ebenfalls `.gemini/settings.json` | Merge-Disziplin: jeder Writer liest vor dem Write; keine gecachten Kopien. Reihenfolge innerhalb eines Sync-Laufs ist unkritisch, solange kein Writer den anderen überschreibt |
| `provider_hooks_supported` / Tier-A-Gate (`providers.py:1106-1131`) | neues Protokoll muss in der Whitelist stehen, sonst gilt der Provider als hook-los (Tier B) | IC-2 Schritt 1 |
| `.agent-meta-managed` | pfadgebunden; Wechsel erzeugt neuen Index | IC-6 |

Idempotenz-Anforderungen:

1. Zweiter Sync-Lauf ohne Änderung erzeugt byte-identischen Inhalt (`json.dumps(indent=2) + "\n"`, stabile Schlüsselreihenfolge).
2. Kein doppelter Eintrag nach Migration von der Legacy-Befehlsform (Parser deckt alle Formen ab, `hooks.py:209-234`).
3. Kein Verlust von Nutzer-Keys in `settings.json` (Merge, kein Overwrite).
4. Kein Löschen von `.agents/hooks.json`, solange dort fremde (nicht in `.agent-meta-managed` gelistete) Einträge stehen.

## 11. Unverifizierte Annahmen (blockieren die Implementierung)

| # | Annahme | Warum blockierend | Promotion |
|---|---|---|---|
| U1 | `hooks` in `.gemini/settings.json` ist ein Objekt `{Event: [handler...]}` mit derselben Verschachtelung wie das Claude-Format (inkl. `matcher`) | Writer-Schema und Merge-Logik hängen daran | gepinnte Quelle `packages/core/src/hooks/*` (Schema/Typen) oder Live-Probe |
| U2 | Event-Vokabel für Tool-Gates ist `BeforeTool`/`AfterTool` (nicht `PreToolUse`/`PostToolUse`) | Event-Map-Werte, sonst nie feuernde Einträge | wie U1; Map bleibt bis dahin leer/blockiert |
| U3 | stdin-Payload-Felder (Tool-Name, Args-Pfade) und Semantik (Exit 2 vs. stdout-JSON) | entscheidet, ob ein Adapter-Skript nötig ist | Adapter nur bei nachgewiesener Abweichung bauen |
| U4 | Arbeitsverzeichnis/Env-Variable für den Projektwurzel-Anker im `command` | Befehlsform (relativ vs. `AM_PROJECT_DIR=...`) | wie U1 |
| U5 | Fingerprint-/Trust-Verhalten: die CLI warnt bei geänderten Projekt-Hooks | jeder Sync-Rewrite könnte eine Trust-Abfrage auslösen → UX-Regression | Live-Probe oder Doku-Abschnitt „trusted hooks" |
| U6 | Die CLI ignoriert `.agents/hooks.json` vollständig | Kern des Bugs, aber nur aus Doku abgeleitet | Live-Probe (#860) |

Promotion-Regel: Eine Annahme gilt als verifiziert, wenn eine **gepinnte Quellenstelle** (Commit-SHA + Datei:Zeile im Gemini-CLI-Repo) oder ein reproduzierbarer Live-Probe (Vorher/Nachher-Artefakt, Event feuert) vorliegt. Ein Doku-Beispiel allein genügt für U1-U5 nicht; für U6 genügt eine gepinnte Loader-Stelle, die den Suchpfad zeigt.

Bis dahin gilt: **kein Emission-Code für das neue Protokoll mergen.** Zulässig und sofort wirksam sind IC-1 (`hook_product`), IC-4 (Validate) und die Protokoll-Konstanten.

## 12. Risiken

| ID | Risiko | Auswirkung | Mitigation |
|---|---|---|---|
| R1 | Writer implementiert gegen falsches Schema | schreibt erneut wirkungslose Hooks, diesmal in der richtigen Datei | Evidenz-Gate §11; Tests mit gepinntem Beispiel erst nach Promotion |
| R2 | Doppelte Hook-Ausführung nach Migration (altes + neues Artefakt) | blockierende Guards feuern zweimal, verwirrende Logs | IC-6-Cleanup + Test „genau eine Registrierung pro Stem" |
| R3 | `settings.json`-Merge verliert Nutzer-/MCP-Keys | Datenverlust | read-modify-write, Tests mit fremden Keys, `is_unchanged`-Idempotenz |
| R4 | Trust-Prompt-Spam durch Fingerprints (U5) | Nutzer-Desinteraktion | erst nach U5 entscheiden, ob Rewrites vermieden werden (nur bei Delta schreiben) |
| R5 | `hooks_dir`-Wechsel lässt `.agents/hooks/*.sh` verwaisen | tote Dateien, Drift-Findings | `hooks_dir` erst mit Cleanup wechseln (OQ-1 Default: beim Antigravity-Pfad bleiben) |
| R6 | Validate-Prädikat erzeugt False Positives bei Profilen ohne `hook_product` | Rot auf fremden Projekten | Prädikat nur bei gesetztem `hook_product`; Testmatrix |
| R7 | Tier-A-Gate kippt unbeabsichtigt (Protokoll-Whitelist) | Progress-Kanal/Checkpoint-Verhalten ändert sich | Whitelist-Erweiterung nur additiv; `all_providers_support_hooks`-Tests |

## 13. Offene Fragen (je ein Default)

| # | Frage | Default (bis Entscheidung) |
|---|---|---|
| OQ-1 | Skript-Ablage unter dem CLI-Profil: `.gemini/hooks` oder `.agents/hooks` beibehalten? | **`.gemini/hooks`** (Produkt-Kohärenz, `.gemini/` ist bereits Provider-Root), Wechsel erst zusammen mit IC-6-Cleanup |
| OQ-2 | Event-Map als Config-Key im Profil oder als separate Datei (`config/hook-event-maps.yaml`)? | **Profil-Key `hook_event_map`** (kleinster Diff, Overlay-Mechanik vorhanden) |
| OQ-3 | Interim-Verhalten heute: Validate-WARNING, ERROR oder Hooks sofort nicht mehr deployen? | **ERROR** über IC-4, aber ohne Deploy-Änderung — der Zustand ist ein Vertragsbruch, kein Hinweis |
| OQ-4 | Soll das neue Protokoll vor Evidenz schon in `SUPPORTED_HOOK_PROTOCOLS` stehen? | **Nein.** Erst mit Writer + Evidenz; sonst deployt `provider_hooks_supported` ein leeres Ziel |
| OQ-5 | Braucht die CLI einen Payload-Adapter? | **Offen, Annahme „ja"** für die Aufwandsschätzung; gebaut wird er nur bei U3-Evidenz |
| OQ-6 | Wird `hooks: {}` aus dem Template als agent-meta-verwaltet behandelt (entfernbar) oder als Produkt-Key (immer erhalten)? | **immer erhalten** (IC-5), auch bei leerer Registry |
| OQ-7 | Soll `bash_tool_name: code_execution` im selben Change fallen? | **Nein**, #1171 |
| OQ-8 | Gilt das Prädikat auch für Provider ohne Profil (heutiger Gemini-Default)? | **Ja, warnend** (Severity.WARNING) für den Default-Zustand, ERROR nur bei explizit gewähltem Profil — Default bleibt sonst „rot" für alle Bestandsprojekte |

## 14. Abgrenzung / Trace

- **Trace-Anker:** `SPEC-gemini-cli-hook-target-2026-12-05` (dieses Dokument → Spec → Plan).
- **Nicht Teil dieses Designs:**
  - #1160 Plattform-Entscheidung Gemini CLI vs. Antigravity
  - #1411 Default-Zielpfade / Surface-Profile-Grundmechanik
  - #1416 Skills-Pfad und `agent-transform`
  - #860 Runtime-Probe (blockiert Evidenz, wird nicht umgangen)
  - #1171 `bash_tool_name`/`code_execution`
  - #1428 Hook-Plugin-Artefakte (dateidisjunkt, aber gleiche Datei `hooks.py` → Reihenfolge: nach #1428)
- **Abhängigkeit:** Die Implementierung setzt eine der beiden Evidenzquellen aus §11 voraus. Ohne sie ist nur der Validate-Teil (IC-4) merge-fähig.

## 15. Vorgeschlagene ADRs (für den Implementierungs-PR)

| ADR | Kontext | Entscheidung | Konsequenz |
|---|---|---|---|
| ADR-a | Drei gleichzeitige Abweichungen (Artefakt/Schema/Event) | eigenes Protokoll statt Config-Override | dritter Writer, klarer Seam |
| ADR-b | Event-Vokabel unverifiziert und versionsabhängig | Event-Map als Daten im Profil | Korrektur ohne Python-Change |
| ADR-c | `.gemini/settings.json` ist geteilter Schreib-State (MCP + Hooks) | read-modify-write, kein Top-Level-Marker, `hooks: {}` bleibt | Merge-Tests, Risiko R3 |
| ADR-d | Alt-Artefakt `/.agents/hooks.json` nach Profilwechsel | gezieltes Cleanup über Vorgänger-Index, nie Rate-Löschen | Migrationsschritt + Test |
