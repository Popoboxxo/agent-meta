# Hermes-O19-Runtime-Probe — Runbook

> Status: WIP — Runbook liegt vor; der Probelauf auf einem Hermes-Host ist **nicht** ausgeführt.
> Datum: 2026-12-20 · Issue: #800, #527 · Task: W0a-T1 (Plan `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md`) · Gate: Gate 2 (O19)
> Zweck: O19 reproduzierbar prüfen — das Runtime-Verhalten der bisher nur quelltext-belegten Hermes-Seams (`[Q]`) und des `requires_hermes`-Gates in einer **laufenden** Hermes-Installation messen, festhalten und Gate 2 schließbar machen.
> Geltungsbereich: ein Ausführungshost mit installiertem Hermes `>= 0.23.6` (bzw. mit dokumentierter Abweichung). Prüfpunkte P1–P8, Evidenzpfad, Pass/Fail-Kriterien und Gate-2-Abnahme. **Keine** Aussage über W0b-Code: der Writer, der Install-Befehl und der Fail-loud-Guard entstehen erst in W0b (T3–T5) — P4 misst deshalb das Hermes-Verhalten an einem Fixture-Guard, nicht die spätere Implementierung.
> Datenquelle: Quelltext-Evidenz `docs/analysis/evidence/2026-12-14-hermes-source-probe.md` (hermes-agent HEAD `6cef38a0`, post-v0.23.6) + Rohindex `docs/analysis/evidence/2026-12-14-hermes-source-probe-logs/INDEX.md`; Verträge aus `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`SPEC-hermes-plugin-provider`). In diesem Dokument steht **keine** Messung — alle Ergebnis-Slots sind leer.
> Belegstatus: `[Q]` = quelltext-belegt (statische Lektüre, kein laufender Hermes) · `[R-O19]` = runtime-ungeprüft, wird hier gemessen · `[CLI-H]` = exakte CLI-Form ist aus `hermes --help` / `hermes plugins --help` zu zitieren, nicht aus diesem Runbook zu erfinden.

## 1. Vorbedingungen

1. **Hermes installiert und startbar.** Beleg der Version vor jedem Prüfpunkt:

   ```bash
   HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
   cat "$HERMES_HOME/install-stamp.json" 2>/dev/null
   hermes --version          # [CLI-H] Form aus `hermes --help` bestätigen
   ```

   Auflösungsreihenfolge laut Quelltext (`hermes_cli/version_info.py:1-7,262-274`, `[Q]`): `install-stamp.json` → live Git → `unknown`.

   - Version `>= 0.23.6` → Gate-2-Positivfälle sind messbar.
   - Version `unknown`/unparsebar/`< 0.23.6` → P3/P4 bleiben messbar (sie prüfen genau diesen Pfad), aber **Gate 2 bleibt offen**, weil die Positivfälle `>= 0.23.6` nicht belegbar sind.

2. **CLI-Hilfe einmalig sichern.** `hermes --help`, `hermes plugins --help`, `hermes skills --help` vollständig in den Log-Ordner (§2) schreiben. Jede im Bericht genannte Kommandozeile muss dort auffindbar sein.

3. **Kostenfreigabe.** Jeder Prüfpunkt, der eine echte Modell-Inferenz auslöst (insbesondere P6, wenn `route_task` einen Dispatch startet), braucht vorher die explizite Nutzerfreigabe. Ohne Freigabe bleibt der Prüfpunkt `nicht ausgeführt — keine Kostenfreigabe`; das ist ein dokumentierter Teilergebnisstand, kein Pass.

4. **Repo-Containment.** Fixtures, Klone und Rohlogs entstehen unter `.tmp/hermes-o19/` (Scratch-Sink). Ins Repo wandern nur der Evidenzbericht und der Rohindex unter `docs/analysis/evidence/`.

## 2. Artefakt-Namensschema

| Artefakt | Pfad | Rolle |
|---|---|---|
| Evidenzbericht (Gate-2-Schließer) | `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` | eine Datei, `Status: ABGESCHLOSSEN`, Messmatrix P1–P8 |
| Rohindex der Probe | `docs/analysis/evidence/2026-12-15-hermes-runtime-probe-logs/INDEX.md` | nummerierte Rohlogs + CLI-Hilfe-Auszüge, je Eintrag Datum/Host/Phase |
| Rohlogs (nicht einzeln indexiert) | `docs/analysis/evidence/2026-12-15-hermes-runtime-probe-logs/*.log` | unveränderte Kommandoausgaben, Secrets redigiert |
| Fixture-Plugin (nicht committet) | `.tmp/hermes-o19/fixture-plugin/` | `plugin.yaml`, `__init__.py`, optional `dashboard/api.py` |
| Fixture-Home (nicht committet) | `.tmp/hermes-o19/hermes-home/` | `HERMES_HOME` für Copy-/Symlink-/Gate-Tests |

Namensregel für Rohlogs: `NN-pX-<kurzname>.log` (z. B. `01-p3-requires-hermes.log`), `NN` fortlaufend, `pX` = Prüfpunkt. Der Evidenzbericht übernimmt das Datum der **Ausführung** im Kopf, der Dateiname bleibt der Plan-Pfad.

## 3. Messmatrix P1–P8

Jede Zeile hat genau einen Ergebnis-Slot. `Erwartet` stammt aus Spec/Quelltext-Evidenz, nicht aus diesem Runbook.

| P | Frage | Erwartet (Quelle) | Beleg-Slot | Pass/Fail |
|---|---|---|---|---|
| **P1** | Install-/Trust-/Copy-Verhalten: Ziel `$HERMES_HOME/plugins/agent-meta`, Symlink-Ablehnung, `.agent-meta-install.json`, untrusted-Hinweis | Installer kopiert nach `$HERMES_HOME/plugins/<name>` (`[Q]` `hermes_cli/plugins_cmd.py:283-285`), lehnt Symlink-Slot ab (`[Q]` `plugins_cmd_install.py:548-555`); Konsent-/Trust-Hinweis beim Laden eines Projekt-Plugins `[R-O19]` | Kommando + Logzitat + `ls -l`-Ausgabe | Pass: Copy im Slot, kein Schreiben durch einen Symlink, Hinweis sichtbar. Fail: Schreiben durch Symlink oder stilles Laden ohne Hinweis |
| **P2** | `register(ctx)` / `register_skill` / `register_delegation_provider`: Aufruf, Reihenfolge, Exception- und Load-Deadline-Verhalten | `register_fn = getattr(module, "register", None)` → `register_fn(ctx)` (`[Q]` `plugins_loader.py:743-748`); `register_skill` (`[Q]` `plugins_content.py:32-67`); `register_delegation_provider` (`[Q]` `plugins_context.py:974-975`, `plugins_registrars.py:87-92`); Abbruch-/Timeout-Verhalten `[R-O19]` | Fixture-Log `$HERMES_HOME/plugin-data/o19-probe.log` + Startausgabe | Pass: Aufrufe in dokumentierter Reihenfolge sichtbar, Fehler sichtbar statt still. Fail: `register` wird nicht aufgerufen oder Fehler verschwinden |
| **P3** | `plugin.yaml`-Keys (`name`, `version`, `description`), `manifest_version: 2`, `requires_hermes: ">=0.23.6"` inkl. **Fail-open** bei unbekannter Version | Pflichtfelder (`[Q]` `plugin_validate.py:106-118`); `manifest_version` 2 (`[Q]` `plugins_manifest.py:363-423`); Gate meldet `Plugin '<name>' skipped: <grund>` (`[Q]` `plugins_loader.py:704-712`, `plugins_cmd_catalog.py:335-355`); bei `current == unknown`/unparsebar **nie blockierend** (`[Q]` `plugins_manifest.py:489-513`, `plugins_cmd_catalog.py:338-341`) | Skip-/Ladezeile wörtlich + `plugin.yaml`-Kopie | Pass: zu hohe Anforderung ⇒ sichtbarer Skip; unbekannte Version ⇒ Gate passiert (Fail-open belegt). Fail: Gate blockiert bei `unknown` (dann ist die Quelltext-Lesart zu korrigieren) |
| **P4** | Fail-loud-Guard: Version `unknown`/`0.23.5`/unparsebar, fehlender Seam ⇒ sichtbarer Abbruch, **keine** Registrierung | Spec AC-7; Hermes-Gate selbst ist fail-open (`[Q]` oben) ⇒ der Guard ist die einzige Schranke. Gemessen wird ein Fixture-Guard (der Produktiv-Guard entsteht in W0b-T4) | Traceback-/Fehlerzeile + Fixture-Log (leer) | Pass: Abbruch sichtbar und Log ohne `register_*`-Eintrag. Fail: Registrierung trotz Guard-Verstoß oder stiller Fallback |
| **P5** | Projekt-Plugin-Pfad `.hermes/plugins` (env-gated Scan) | Scan `Path.cwd()/.hermes/plugins`, env-gated über `HERMES_ENABLE_PROJECT_PLUGINS` (`[Q]` `plugins_discovery.py:198-215`); Projekt-Dashboard-Backend wird nie importiert (`[Q]` `web_server_dashboard.py:1447-1452`) | `ls`-Beleg + Ladezeile mit/ohne Env-Variable | Pass: ohne Env-Variable nicht geladen, mit Env-Variable geladen. Fail: Laden ohne Env-Variable |
| **P6** | `delegation.backend`/`route_task`-Mapping auf `ROUTE_KEYS`, unbekannte Rolle | `delegation.backend` fail-closed gelesen (`[Q]` `agent/delegation_registry.py:28,38-41,110-148`); `route_task`/`ROUTE_KEYS` (`[Q]` `agent/delegation_provider.py:45-125`); unbekannte Rolle ⇒ `DelegationRouteError` (Spec AC-8); realer Dispatch `[R-O19]` | Config-Auszug (ohne Secrets) + Fehlerzeile je Fall | Pass: gültige Rolle routet, unbekannte Rolle wirft sichtbar. Fail: stiller Fallback/Default-Route |
| **P7** | Staleness Projekt ↔ Profil über Manifest-`version`/`content-hash` | Manifest `version` + `content-hash` + `files[]` (Spec IC-3/IC-4); Install-Marker `.agent-meta-install.json`; Sichtbarkeit von Staleness `[R-O19]` | `sha256sum` beider Stände + Lade-/Update-Meldung | Pass: abweichender Hash wird sichtbar gemeldet (Update oder Fehler), nie still geladen. Fail: veralteter Stand lädt ohne Hinweis |
| **P8** | W1-Seams `register_command`/`register_cli_command` und Dashboard-Mount `/api/plugins/agent-meta/` | `register_command` (`[Q]` `plugins_context.py:543-570`), `register_cli_command` (`[Q]` `:529-541`); Mount `app.include_router(router, prefix=f"/api/plugins/{plugin['name']}")` (`[Q]` `web_server_dashboard.py:1305-1326,1483-1486`); Auth/Origin/Profil-Scope und Read-only `[R-O19]` | HTTP-Statuszeilen + geroutete Pfadliste | Pass: Mount vorhanden, GET read-only, ohne Auth/Origin 401/403. Fail: Mount fehlt oder Mutationen erlaubt |

**Ergebnis-Slots sind leer.** Die Matrix wird ausschließlich in `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` befüllt.

## 4. Prüfpunkt-Details (Kommandos)

Alle Pfade relativ zum agent-meta-Checkout; `HERMES_HOME` wie in §1.

### P1 — Install, Copy, Symlink, Trust

```bash
mkdir -p .tmp/hermes-o19/fixture-plugin .tmp/hermes-o19/hermes-home/plugins
cat > .tmp/hermes-o19/fixture-plugin/plugin.yaml <<'YAML'
name: o19-fixture
version: 0.0.1
description: O19 runtime probe fixture
manifest_version: 2
requires_hermes: ">=0.23.6"
YAML
cp -a .tmp/hermes-o19/fixture-plugin "$HERMES_HOME/plugins/o19-fixture"
ls -la "$HERMES_HOME/plugins/o19-fixture"
```

Symlink-Fall (Erwartung: Ablehnung, kein Schreiben durch den Link):

```bash
ln -s "$PWD/.tmp/hermes-o19/fixture-plugin" "$HERMES_HOME/plugins/o19-linktest"
hermes plugins --help    # Install-Kommando aus der Hilfe übernehmen [CLI-H]
# Install-Kommando gegen den Symlink-Slot ausführen; Ausgabe + Exit-Code festhalten
echo "exit=$?"
```

Trust-/Konsent-Fall: Projekt-Plugin aus `.hermes/plugins` in einer Sitzung laden und den Hinweis wörtlich protokollieren. Für Skill-Packs ist der dokumentierte Weg `hermes skills trust` (`docs/howto/hermes-skill-pack.md:27`); das Plugin-Äquivalent ist `[R-O19]` und wird aus der CLI-Hilfe zitiert.

Zum Zielnamen: der Produktiv-Slot heißt `agent-meta` (`$HERMES_HOME/plugins/agent-meta`, Spec IC-4). Die Probe legt bewusst `o19-fixture` daneben, um einen vorhandenen Slot nicht zu überschreiben; der Namensvertrag `<name>` → `$HERMES_HOME/plugins/<name>` ist derselbe. Das Manifest-Markerfile `.agent-meta-install.json` entsteht erst durch den Install-Befehl aus W0b-T5 — in O19 ist nur prüfbar, dass Hermes den Slot ohne Marker lädt und den Trust-/Konsent-Hinweis zeigt.

Pass: Copy liegt im Slot, Install über einen Symlink endet mit Exit-Code ungleich 0 und ohne Dateiänderung im Ziel, Trust-Hinweis ist sichtbar.

### P2 — Seam-Aufrufe und Fehlerverhalten

Fixture-`__init__.py`, das jeden Aufruf protokolliert:

```python
# .tmp/hermes-o19/fixture-plugin/__init__.py
import os, pathlib

LOG = pathlib.Path(os.environ.get("HERMES_HOME", ".")) / "plugin-data" / "o19-probe.log"

def _log(line: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")

def register(ctx) -> None:
    _log(f"register start has_seam_skill={hasattr(ctx, 'register_skill')}")
    if hasattr(ctx, "register_skill"):
        ctx.register_skill("o19-fixture")
        _log("register_skill ok")
    if hasattr(ctx, "register_delegation_provider"):
        ctx.register_delegation_provider("o19-fixture", object())
        _log("register_delegation_provider ok")
    _log("register end")
```

Zweite Variante mit `raise RuntimeError("o19-probe")` in `register` prüfen: Erwartung ist eine sichtbare Fehlerzeile, kein stiller Weiterstart, keine Teilregistrierung. Dritte Variante mit `time.sleep(30)` misst das Load-Deadline-Verhalten (blockiert, bricht ab, oder startet ohne Plugin) — das Ergebnis ist eine Beobachtung ohne Sollwert (`[R-O19]`) und muss als solche im Bericht stehen.

### P3 — `plugin.yaml`, `manifest_version`, `requires_hermes`

```bash
# a) Pflichtfelder: plugin.yaml ohne `description` -> Validierungsbefund
# b) zu hohe Anforderung
sed -i 's/>=0.23.6/>=99.0.0/' .tmp/hermes-o19/fixture-plugin/plugin.yaml
# Plugin in den Slot kopieren, Hermes starten, Ladezeile woertlich protokollieren
# c) Fail-open: Lauf mit unaufloesbarer Version (kein install-stamp.json, kein Git-Tag)
```

Für c) den Host so präparieren, dass die Versionsauflösung `unknown` ergibt (Fixture-Home ohne `install-stamp.json`, Kopie ohne Git-Metadaten), dann laden. Erwartung: das Gate blockiert **nicht** (`[Q]` `plugins_manifest.py:495-497`, `plugins_cmd_catalog.py:338-341`). Genau dieser Befund begründet den eigenen Fail-loud-Guard (P4).

### P4 — Fail-loud-Fixture

Ein Fixture-Guard, der die Spec-Regel nachbildet (Version prüfen, Seams prüfen, sonst `HermesPluginGuardError`), gegen vier Eingaben laufen lassen: `"unknown"`, `"0.23.5"`, `"nicht-parsebar"`, fehlender Seam — jeweils mit `0.23.6` plus vollständigen Seams als Positivfall. Pass: Positivfall registriert, alle vier Negativfälle brechen sichtbar ab und schreiben keine `register_*`-Zeile ins Log.

Hinweis für den Bericht: P4 belegt das **Hermes-Runtime-Verhalten** gegenüber einem abweichenden Guard; die Produktiv-Implementierung und ihr Test entstehen in W0b-T4 (AC-7).

### P5 — Projekt-Plugin-Pfad

```bash
mkdir -p .tmp/hermes-o19/project/.hermes/plugins/o19-fixture
cp -a .tmp/hermes-o19/fixture-plugin/* .tmp/hermes-o19/project/.hermes/plugins/o19-fixture/
cd .tmp/hermes-o19/project && hermes --help >/dev/null   # Startkommando aus der Hilfe [CLI-H]
# Lauf 1: ohne HERMES_ENABLE_PROJECT_PLUGINS
# Lauf 2: HERMES_ENABLE_PROJECT_PLUGINS=1
```

Je Lauf festhalten, ob `o19-fixture` geladen wurde und ob eine Dashboard-Route unter `/api/plugins/o19-fixture/` existiert (erwartet: nein, Projekt-Backend wird nie importiert).

### P6 — Delegation-Routen

`$HERMES_HOME/config.yaml` (nur bei Bedarf, Sicherung vorher) auf `delegation.backend: o19-fixture` setzen, dann eine gültige und eine unbekannte Rolle routen. Erwartung: unbekannte Rolle ⇒ `DelegationRouteError` sichtbar. Kein Modellaufruf ohne Kostenfreigabe (§1.3); für den reinen Mapping-Nachweis genügt die Fehler-/Rückgabeform.

### P7 — Staleness

Projekt-Manifest und Profil-Kopie gegenüberstellen:

```bash
sha256sum .tmp/hermes-o19/fixture-plugin/hermes-plugin-manifest.json \
          "$HERMES_HOME/plugins/o19-fixture/hermes-plugin-manifest.json"
```

Danach eine Datei in der Profil-Kopie verändern und erneut starten; erwartet wird eine sichtbare Staleness-/Integritätsmeldung, kein stilles Laden.

### P8 — W1-Seams und Dashboard

Fixture um `dashboard/api.py` mit einem `router` (FastAPI `APIRouter`) erweitern, Plugin laden, dann:

```bash
# Pfade aus der tatsaechlichen Mount-Ausgabe ableiten, nicht raten
# GET /api/plugins/o19-fixture/status        -> 200, redigiert
# POST /api/plugins/o19-fixture/status       -> 405
# GET ohne Auth/Origin/falsches Profil       -> 401/403
```

Zusätzlich `register_command` und `register_cli_command` mit den belegten Signaturen aufrufen und die registrierten Namen protokollieren. Pass: Mount vorhanden, GET read-only, Mutationen abgelehnt, Negativfälle mit 401/403.

## 5. Secrets und Redaktion

Vor jeder Ablage in `docs/analysis/evidence/` Tokens, API-Keys, Session-IDs, Profilnamen und Nutzerdaten durch `<redacted>` ersetzen. Struktur und Fehlertext bleiben, Zugangsdaten nicht. `config.yaml`-Auszüge nur mit entfernten Secret-Feldern.

## 6. Gate-2-Schließung

Gate 2 ist geschlossen, wenn **alle** Bedingungen erfüllt sind:

1. `docs/analysis/evidence/2026-12-15-hermes-runtime-probe.md` existiert mit `Status: ABGESCHLOSSEN` im Kopf.
2. P1–P8 haben je ein Verdikt (`bestätigt` / `korrigiert` / `nicht ausgeführt` mit Grund) und einen Beleg (Logzitat oder `Datei:Zeile` der laufenden Installation).
3. P3 belegt das Fail-open-Verhalten, P4 den sichtbaren Abbruch — beides wörtlich.
4. Jede Abweichung von Spec/Plan ist als Korrekturpunkt mit betroffener IC/AC-Nummer und Aufgabenfolge notiert; offene blockierende Abweichungen halten den Status auf `TEILWEISE` und Gate 2 offen.
5. Der Bericht nennt Hermes-Version, Host, Datum und die aus `hermes --help` übernommenen Kommandozeilen.

Ohne erfüllte Bedingungen bleibt Gate 2 offen; W0b/W1/W2 bleiben gesperrt. Der Gate-2-Ausführungs-Task ist `W0a-T2`.

## 7. Folgen für Spec/Plan

- Bestätigt O19 die Quelltext-Lesart, bleiben Spec §2/§7 und Plan W0b unverändert; die Evidenzdatei ersetzt kein `[R-O19]`-Fragezeichen durch eine Implementierung.
- Korrigiert O19 einen Punkt (z. B. Pflichtfelder in `plugin.yaml`, Symlink-Verhalten, Dashboard-Auth), wird zuerst die Spec korrigiert, dann der Plan-Task, dann evtl. ein ADR — nicht umgekehrt.
- Bleibt ein Prüfpunkt ohne Host-Möglichkeit (`nicht ausgeführt`), bleibt er im Bericht als Lücke stehen und wird nicht als Pass gewertet.

## Nicht geprüft

- **Keine Ausführung:** Dieses Runbook wurde auf keinem Hermes-Host ausgeführt. Hermes ist im Erstellungs-Checkout nicht installiert (`docs/analysis/evidence/2026-12-14-hermes-source-probe.md:38-47`); alle P1–P8-Slots sind leer.
- **Keine CLI-Verifikation:** Die exakten Subkommandos für Install, Trust, Plugin-Liste und Dashboard-Zugriff sind hier nicht zitiert, weil sie nicht quelltext-belegt sind (`[CLI-H]`); sie werden erst beim Probelauf aus `hermes --help` / `hermes plugins --help` übernommen.
- **Kein W0b-Code:** Writer (`scripts/lib/hermes_plugin.py`), Install-Befehl (`scripts/hermes_plugin_install.py`), Manifest-Format und Fail-loud-Guard existieren noch nicht; P1/P7 messen heute nur Hermes-Verhalten an Fixtures, nicht das geplante Manifest.
- **Keine Modell-/Kostenprüfung:** Dispatch-Kosten, Modellauflösung und Routing-Ergebnis eines echten Delegationsaufrufs (P6) sind ohne Kostenfreigabe nicht gemessen.
- **Keine Versionstags:** Ein Host ohne `install-stamp.json`/Git-Tag liefert `unknown`; die dann gemessenen Negativfälle ersetzen keinen Positivnachweis für `>= 0.23.6`.
- **Keine Hot-Mount-/Multi-Profil-Messung:** Plugin-Neuladen im laufenden Prozess, parallel genutzte Profile und Update-/Remove-Pfade sind nicht Teil von P1–P8.
