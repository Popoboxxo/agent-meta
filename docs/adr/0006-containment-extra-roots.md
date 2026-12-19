# ADR 0006: Containment-Zusatzwurzeln (Harness-Scratchpad / `additionalDirectories`)

- **Status:** Accepted (2026-12-01)
- **Issue:** #1415 (IC-1415, R-3)
- **Spec:** `docs/specs/2026-11-30-harness-compat-wave-spec.md` (rev 3.5)
- **Entscheidung:** OF-6 = A (User, 2026-12-01)

## Kontext

Der Repo-Containment-Hook (`hooks/1-generic/repo-containment-impl.sh`) erlaubt
Schreibzugriffe nur in der Projekt-Wurzel (plus aktivem tmp-sink). Harnesses
stellen dem Agenten zusätzlich ein session-spezifisches Scratchpad
(`scratchpad_dir` im Hook-Payload) bzw. per Settings freigegebene
`permissions.additionalDirectories` bereit. Beides blockte der Hook bisher
(Prison-Mode-Befund Task 6: Scratchpad unter `/tmp/claude-<uid>/...` = rc 2).

`repo_containment.tmp-sink.system-temp-exception` ist davon unabhängig: sie ist
nur die Konvention für `pytest --basetemp` und KEINE Hook-Schreibwurzel. Es gibt
keine Union-Semantik; die Ausnahme wird durch dieses ADR weder erweitert noch
ausgewertet.

## Optionen

- **A)** Default `true`, nur unterhalb System-Temp, mit Escape-Tests (`/`, `$HOME`, Symlink). — gewählt
- **B)** Default `false` (opt-in).
- **C)** Nur Scratchpad, keine `additionalDirectories`.

## Entscheidung (Security-Contract, Convention boundary)

- **System-Temp** = {`/tmp`, `/var/tmp`, `$TMPDIR`} (jeweils `realpath`). Ein
  `$TMPDIR`, das `/`, `$HOME` oder ein Vorfahr von `$HOME` ist, zählt nicht.
- Eine Zusatzwurzel muss nach `realpath` **strikt unterhalb** einer
  System-Temp-Wurzel liegen; nie `/`, nie `$HOME` oder ein Vorfahr davon, nie
  eine Temp-Wurzel selbst; nur absolute Pfade. Vergleich komponentenweise
  (`os.path.commonpath`), nie per String-Präfix (`/tmp/claude-1001-evil` liegt
  nicht unter `/tmp/claude-1001`).
- **Wurzel (a):** `scratchpad_dir` aus dem Payload, gesteuert durch
  `repo_containment.allow-harness-scratchpad` (Default `true`; ein
  Nicht-Bool-Wert schaltet zur Laufzeit AUS, der Validator lehnt ihn ab).
- **Wurzel (b):** `permissions.additionalDirectories` NUR aus den in
  `repo_containment.extra-roots-sources` gelisteten Settings-Dateien
  (`~` wird expandiert). Repo-lokale Quellen (relativ oder innerhalb der
  Projekt-Wurzel, z. B. `.claude/settings.local.json`) lehnt der
  Config-Validator hart ab (Exit ≠ 0); der Hook ignoriert sie mit
  stderr-Warnung (kein Exit 2 für alle Writes). Fehlt der Key, gibt es keine
  `additionalDirectories`-Wurzeln (kein Providername im Code; die Quellen
  stehen in der Projekt-Config). **Amendement 2026-12-18 (#1593):** Der
  Quellen-Contract umfasst alle agent-schreibbaren Pfade (Projekt-Wurzel inkl.
  tmp-sink, System-Temp/Scratchpad, Zusatzwurzeln) — siehe Nachtrag unten.
- **Selbst-Erweiterungsschutz:** Liegt eine Quelldatei innerhalb einer
  Kandidaten-Zusatzwurzel (z. B. im Scratchpad), wird sie verworfen; der
  Sync-Validator prüft dasselbe gegen `additionalDirectories` der gelisteten
  Quellen (Amendement 2026-12-18).
- **Reihenfolge im Verdikt:** Protected-Paths → tmp-sink (deaktiviert = Block)
  → Projekt-Wurzel → Zusatzwurzeln → Block. Zusatzwurzeln öffnen keinen der
  vorherigen Gates.
- Bash-Redirects und erkannte Bash-Schreibziele laufen durch dasselbe Verdikt.
## Nachtrag (2026-12-18): IC-1415 auf alle agent-schreibbaren Pfade erweitert

Anlass: Audit-Befund #1593/61 — `scripts/lib/containment_extra_roots.py`
prüfte nur Repo-Lokalität, nicht allgemein Agent-schreibbarkeit. User-Entscheidung:
Der Contract wird auf alle Pfade erweitert, die ein Agent unter Containment
beschreiben kann.

- **Agent-schreibbar unter Containment:** Projekt-Wurzel (inklusive tmp-sink),
  Harness-Scratchpad (strikt unter System-Temp) und akzeptierte
  `additionalDirectories`-Zusatzwurzeln (strikt unter System-Temp).
- **Sync-Validator:** `extra_roots_config_error(rc, project_root, environ=None)`
  (Helfer `system_temp_roots(environ)` für synthetische `HOME`/`TMPDIR`-Tests)
  lehnt zusätzlich jede Quelle ab, die per `~`-Expansion und `realpath`
  (komponentenweiser `commonpath`, nie String-Präfix; Symlinks aufgelöst) in
  eine System-Temp-Wurzel (`/tmp`, `/var/tmp`, `$TMPDIR`; wie im Hook werden
  `/`, `$HOME` und HOME-Vorfahren als Temp-Wurzel ignoriert) oder in eine
  `additionalDirectories`-Zusatzwurzel aus den gelisteten Quellen
  (Selbst-Erweiterung) auflöst. Fehlende, unlesbare oder kaputte Quellen
  liefern keine Kandidatenwurzeln (Managed-Settings dürfen fehlen).
- **Hook-Laufzeit:** `hook_containment_config.py::extra_root_entries` und
  `hook_containment_path.py::accepted_extra_roots` ignorieren Quellen mit
  stderr-Warnung, wenn sie repo-lokal sind, unter System-Temp liegen oder
  innerhalb einer Kandidaten-Zusatzwurzel (inkl. Payload-Scratchpad) liegen.
  `allow-harness-scratchpad: false` schaltet nur die Scratchpad-Wurzel ab;
  `additionalDirectories` unter Temp bleiben gültig, und die Sync-Ablehnung
  von System-Temp-Quellen bleibt konservativ bestehen (Scratchpad-Ort ist
  Runtime-Payload, zusätzliche Wurzeln liegen weiter unter Temp).
- **Ehrliche Wirkung:** Die Grenzen aus „Ehrliche Wirkung“ 1–6 bleiben
  unverändert; insbesondere ist das Ganze weiterhin eine Convention boundary,
  keine Security boundary. Die Quellenliste in `.meta-config/project.yaml` ist
  selbst agent-schreibbar (Selbst-Deaktivierung des Guards), und
  Bash-Indirektion bleibt unbegrenzt.


## Ehrliche Wirkung

1. Die Zusatzwurzel erlaubt legitimes Schreiben (Hook-Verdikt) außerhalb des
   Repos, begrenzt auf System-Temp-Unterverzeichnisse (kein `$HOME`, kein `/`).
2. Der Bash-Indirektions-Escape (Variablen-/Indirektionsziele, `eval`,
   `bash -c`, `xargs`, Interpreter) ist bereits heute NICHT auf System-Temp
   begrenzt und wird durch diese Ausnahme weder vergrößert noch verkleinert.
   Ein Escape-Schutz entsteht dadurch nicht.
3. Die Quellenliste liegt in `.meta-config/project.yaml` und ist damit selbst
   agent-beschreibbar → bekannte Grenze „Selbst-Deaktivierung des Guards“
   (Convention boundary, keine Security boundary).
4. User-Level- und Managed-Settings sind
   „nicht durch containment-konforme Schreibzugriffe erreichbar“;
   `~/.claude/settings.json` ist für den OS-User schreibbar — die Aussage gilt
   nur, solange Containment greift.
5. Symlink/TOCTOU nur per `realpath` gemildert (R-3).
6. `$TMPDIR` und `$HOME` sind vertraute Umgebungswerte des Hook-Prozesses;
   ein repo-lokaler Env-Override (z. B. über Projekt-Settings des Harness)
   könnte den System-Temp-Bereich verschieben — Convention boundary, keine
   Security boundary.

## Konsequenzen

- Leichter: Harness-Scratchpad funktioniert ohne Opt-out des Containments.
- Schwerer: zwei neue Config-Keys (`allow-harness-scratchpad`,
  `extra-roots-sources`) plus Hook-Version 1.11.0; Hook-/Rule-Render ändern
  sich (Delta-Keys Wave 1, Rebaseline in Wave 3).
- Nicht betroffen: der nicht deployte Kernel (`hooks/1-generic/lib/kernel/containment.py`)
  bleibt strenger (keine Zusatzwurzeln, kein tmp-sink).
