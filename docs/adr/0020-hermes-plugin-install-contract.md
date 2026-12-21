# ADR 0020: Plugin-Installation als separater Schritt — `$HERMES_HOME/plugins/agent-meta`

- Status: Accepted (Gate 1, 2026-12-20)
- Datum: 2026-12-20 (Entscheidung; niedergeschrieben 2026-12-21)
- Issue: #800, #527
- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` (`spec-id: SPEC-hermes-plugin-provider`, APPROVED 2026-12-20; IC-4, IC-13, IC-3, IC-14; AC-5, AC-6, AC-13, AC-15)
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` (APPROVED 2026-12-20; Gate 3, Task `W0a-T0`, Umsetzung `W0b-T5`, Nachweis `W0b-T8`)
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` (`concept-id: CONCEPT-hermes-plugin-provider`, Rev. 6; H8, O2, O13, O16, §6b/§6c)
- Vorgänger: `docs/adr/0017-hermes-thin-plugin.md` (Manifest als Datenquelle), `docs/adr/0018-hermes-fleet-speaker.md` (kein Fleet-Schreibpfad)
- Nummern-Historie: geplant als **0017** (Plan Rev. 1), im Plan Rev. 2 (2026-12-19) auf **0020** umnummeriert

## Kontext

Der managed Writer (ADR 0017) schreibt ausschließlich in den Projektbaum
(`<project_root>/.hermes/plugins/agent-meta`). Hermes lädt Plugins jedoch profilbezogen aus
`$HERMES_HOME/plugins/<name>` (`[Q]`, hermes-agent `6cef38a0`, `hermes_cli/plugins_cmd.py:283-285`),
über `spec_from_file_location(manifest.path)` (`[Q]`, `plugins_loader.py:943-975`). Ohne einen
definierten Weg in das Profil sieht eine laufende Installation den frisch synchronisierten Stand
nicht (Stale Copy, R19).

Die Concept-/Spec-Entscheidungen **O2/O13** (2026-12-15) haben den Weg festgelegt: **Copy als
separater Install-Schritt**, nicht durch den Sync. Damit bleibt die Sicherheitsgrenze strukturell:
`sync.py`, `sync_pipeline.py` und `hermes_plugin.py` schreiben nie nach `$HERMES_HOME`/`~/.hermes`
und importieren den Install-Befehl nicht (AC-13). Gleichzeitig hat die Quelltext-Probe belegt, dass
der Hermes-Installer einen **Symlink-Slot ablehnt** (`[Q]`, `plugins_cmd_install.py:548-555`) und es
**kein Pointer-Feld** in `plugin.yaml` gibt (`[Q]`, `plugins_manifest.py:33-41`) — die Option
„Symlink/Zeiger ins Profil" ist damit belegt verworfen (§6b Optionen a/c).

## Entscheidung

1. **D1 — Eigener Install-Befehl, kein Sync-Flag.**
   `scripts/hermes_plugin_install.py` (CLI) + `scripts/lib/hermes_plugin_install.py` (Bibliothek),
   Aufruf `--config`, `--hermes-home`, `--dry-run`, `--force`, `--json`. Das ist die **einzige**
   Stelle, die `$HERMES_HOME/plugins/agent-meta` schreibt (O2-Grenze).
   **Begründung:** `scripts/sync.py` nutzt Flat-Flags; ein Sync-Flag würde die Grenze verwischen und
   einen Schreibpfad außerhalb des Repos in den Standardlauf legen. Ein eigener Befehl ist per
   Import-Guard und Test prüfbar.
   **Konsequenz:** zweistufiger Ablauf (Sync → Install); `sync.py --check` prüft nur den
   Projekt-`plugin_dir`.

2. **D2 — Das Manifest ist der Install-Vertrag.** Installiert werden genau die in `files[]`
   gelisteten Dateien (`path`/`sha256`/`bytes`, sortiert) plus das Manifest selbst; zusätzlich
   `<target>/.agent-meta-install.json` mit `{plugin, format-version, version, content-hash}` —
   **ohne Zeitstempel**. `content-hash` = sha256 über das kanonische JSON ohne `content-hash`.
   **Begründung:** Hashes machen die Kopie prüfbar (AC-5) und byte-deterministisch (AC-18); ein
   `generated-at` würde zwei Sync-Läufe unterscheidbar machen (Spec-Anhang B).
   **Konsequenz:** jede Datei wird nach dem Kopieren gegen `sha256` geprüft; ein Mismatch bricht ab
   und lässt das Ziel unverändert bzw. rollt auf den vorherigen Stand zurück.

3. **D3 — Idempotenz und sichtbare Staleness.** Status `installed`/`updated`/`unchanged`
   (`--dry-run`: `would-install`/`would-update`). Gleicher Marker-`content-hash` und alle Dateien
   vorhanden ⇒ `unchanged`, keine Schreiboperation. Abweichender Hash ⇒ `updated`, Dateien der alten
   `files[]`-Menge, die nicht mehr enthalten sind, werden entfernt. `version`/`content-hash` machen
   Projekt- und Profilstand vergleichbar (R19).
   **Begründung:** Staleness darf nicht still sein; ohne Marker-Vergleich wäre jedes `cp -a` ein
   Blindschreiben.
   **Konsequenz:** zwei Läufe sind byte-identisch; eine veraltete Kopie ist erkennbar.

4. **D4 — Fremdschutz und harte Symlink-Ablehnung.** Existiert `target` ohne gültigen
   `.agent-meta-install.json`-Marker (fremdes Plugin/Handinstallation) oder mit anderem
   `plugin`-Namen ⇒ rc 1, **kein** Überschreiben; nur explizites `--force` erlaubt die Übernahme mit
   Warnung. Ist `target` ein Symlink oder enthält der Zielpfad eine Symlink-Komponente ⇒ **rc 1 auch
   mit `--force`**; Symlinks im Quellbaum werden nicht kopiert oder gefolgt.
   **Begründung:** der Hermes-Installer lehnt Symlink-Slots belegt ab; ein Install, der durch einen
   Link schreibt, wäre ein Pfad-Escape (R18). `--force` ist für Fremdkonflikte gedacht, nicht für
   Containment-Verstöße.
   **Konsequenz:** `--force` hebt die Symlink-Regel nicht auf; Pfad-Containment ist nicht
   verhandelbar.

5. **D5 — Trust bleibt explizit beim Nutzer.** Die CLI gibt auf **stderr** einen sichtbaren Hinweis
   aus: das projektlokale Plugin ist untrusted, Herkunft ist über Managed-Index und Manifest-Hash
   nachvollziehbar, Trust/Enable/Consent bleibt ein Hermes-/Nutzer-Schritt. Der Befehl vertraut
   nichts automatisch an und schreibt **keine** Hermes-Config.
   **Begründung:** O16/§6c; Plugin-Code läuft mit Profil-Privilegien; eine automatische
   Vertrauensgabe wäre eine unzulässige Sicherheitsbehauptung.
   **Konsequenz:** Installation ist bewusst zweistufig (kopieren ≠ vertrauen); Doku und
   `--json`-Ausgabe müssen das transportieren.

6. **D6 — Kein Schreiben aus dem Sync, per Struktur und Test.** `sync.py`,
   `scripts/lib/sync_pipeline.py` und `scripts/lib/hermes_plugin.py` importieren
   `hermes_plugin_install` nicht und schreiben nie nach `$HERMES_HOME`; ein Sentinel-Test unter
   `$HERMES_HOME` bleibt bei `sync.py`, `--check` und im Test-Repo-Pfad unberührt (AC-13).
   **Begründung:** eine Import-/Sentinel-Prüfung ist die einzige robuste Grenze, solange beide
   Pfade in Python liegen.
   **Konsequenz:** die Profil-Kopie ist nicht Teil der managed Reconciliation; `trigger-sync`/Fleet
   installieren nie (ADR 0018).

## Konsequenzen

- **Strukturelle Grenze:** agent-meta besitzt den Projekt-`plugin_dir`, der Nutzer (per Befehl) das
  Profil; der Sync kann `~/.hermes` nicht anfassen.
- **Zweistufiger Betrieb:** nach jedem Sync ist ein Install-Lauf nötig, damit das Profil den neuen
  Stand sieht; `version`/`content-hash` machen den Unterschied sichtbar.
- **Fehlerpfade sind teuer, aber laut:** fehlende Projekt-Config, Master-Flag aus, ungültiges
  Manifest, Hash-Mismatch, Symlink-Ziel und Fremdordner enden mit rc 1 und redigierter Meldung
  (AC-6); im Ziel wird nichts halb überschrieben.
- **Kein Katalog-Update:** `hermes plugins update` erwartet Git-Provenienz; die aktualisierte Kopie
  kommt aus dem Install-Befehl. Fehlt die Profil-Kopie, muss das Plugin einen Install-Hinweis geben.
- **O19 misst das echte Verhalten:** Copy-/Lade-/Trust-Verhalten in einer laufenden Installation ist
  `[R-O19]`; der Vertrag hier ist die geplante Form, nicht die Messung.

## Alternativen

1. **Sync-Flag `--install-hermes-plugin` in `scripts/sync.py`.** Verworfen: verwischt die
   O2-Grenze, macht den Standard-Sync zu einem potenziellen Profil-Schreiber und ist schwerer
   testbar (AC-13).
2. **Symlink vom Profil in den Projekt-Checkout.** Verworfen: Hermes' Installer lehnt Symlink-Slots
   belegt ab (`[Q]`); Pfad-/Containment-Risiko (R18), §6b Option (c).
3. **Pointer-Feld in `plugin.yaml` auf den Projektpfad.** Verworfen: kein solches Feld ist belegt
   (`_KNOWN_MANIFEST_FIELDS`, `[Q]`); §6b Option (a).
4. **`hermes plugins install` ausschließlich aus einem gepinnten Katalog.** Verworfen für den MVP:
   setzt Katalog-Publikation und Git-Provenienz voraus; der Projekt-Checkout ist die Quelle, der
   Install-Befehl der Weg ins Profil.
5. **Managed Reconciliation direkt im Profil.** Verworfen: würde die Profil-Kopie zu agent-meta-
   verwaltetem Zustand machen und die O2-Grenze aufheben; die Profil-Kopie bleibt Runtime-Artefakt.

## Offene Runtime-Fragen

- **O19 / P1:** tatsächliches Copy-/Trust-/Symlink-Verhalten in einer laufenden Installation
  (`$HERMES_HOME/plugins/agent-meta`, `.agent-meta-install.json` als agent-meta-Marker,
  untrusted-Hinweis); `[R-O19]`.
- **O19 / P7:** ob Hermes einen veralteten Profilstand sichtbar meldet oder still lädt; das ADR
  fordert Sichtbarkeit über `version`/`content-hash`, die Hermes-Seite ist offen.
- **O19 / P3:** ob `plugin.yaml` weitere Pflichtfelder verlangt; Ergänzungen erfolgen ausschließlich
  über O19-Evidenz, nicht durch Raten.
- **Nicht Teil dieses ADR:** Hermes-Config-Schreibzugriffe (`atomic_config_write`/`save_config`/
  `ConfigStore.set_key` sind belegt, aber Konsumentenseite) und Katalog-Publikation.

## Verweise

- Spec: `docs/specs/2026-12-15-hermes-plugin-and-provider-spec.md` — IC-3, IC-4, IC-13, IC-14; AC-5, AC-6, AC-13, AC-15; §3
- Plan: `docs/plans/2026-12-15-hermes-plugin-and-provider-plan.md` — `W0a-T0`, `W0b-T5`, `W0b-T8`
- Concept: `docs/concepts/2026-12-14-hermes-plugin-and-provider-concept.md` — H8, O2, O13, O16, §6b/§6c
- Evidenz: `docs/analysis/evidence/2026-12-14-hermes-source-probe.md`, `…-logs/INDEX.md`
- Runbook: `docs/analysis/runbooks/hermes-o19-runtime-probe.md` (P1, P3, P7)
- Verwandt: `docs/adr/0017-hermes-thin-plugin.md`, `docs/adr/0018-hermes-fleet-speaker.md`
