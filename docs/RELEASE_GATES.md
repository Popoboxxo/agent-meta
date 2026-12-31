# Mechanized Pre-Release Gates

> Umsetzung von Issue #558. Zielgruppe: Entwickler in Consumer-Projekten, die `agent-meta`
> als Submodule unter `.agent-meta/` einbinden und den `release`-Agenten nutzen.

## Motivation

Der `release`-Agent führt schon eine manuelle Pre-Release-Checkliste aus (Tests, DoD, CHANGELOG,
Versionsbump). Manche Fehlerklassen lassen sich aber besser **mechanisch** prüfen als von einem
LLM-Agenten "gedanklich" abgehakt werden — z. B. "wurde das generierte Artefakt wirklich neu
gebaut?", "hat das Docker-Base-Image bekannte HIGH/CRITICAL-CVEs?", "zeigt ein gepinnter
GitHub-Action-Tag/SHA noch auf einen existierenden Commit upstream?". `pre-release-check.sh`
bündelt das als eine **Plugin-Pipeline**: eingebaute Gates, beliebig erweiterbar um eigene.

## Architektur: Dispatcher + Plugin-Verzeichnis

`pre-release-check.sh` enthält selbst **keine** Gate-Logik. Es ist ein reiner Dispatcher: er
führt jedes `*.sh`-Script in seinem eigenen `release-gates/`-Unterverzeichnis der Reihe nach aus,
sammelt die Exit-Codes und liefert am Ende Exit 1, falls mindestens eines fehlgeschlagen ist —
sonst Exit 0. Kein Gate-Script ist dem Dispatcher namentlich bekannt; er entscheidet auch nicht,
ob ein Gate aktiv ist — das entscheidet jedes Gate-Script an seinem eigenen Anfang selbst.

```
<hooks_dir>/
  pre-release-check.sh          # Dispatcher (agent-meta-managed)
  release-gates/
    .agent-meta-managed         # Allowlist Teil 1: eingebaute Gate-Dateinamen (agent-meta-managed)
    .allowed-gates              # Allowlist Teil 2: projekteigene Gate-Dateinamen (sync.py fasst das NIE an)
    .sha256-checksums           # SHA-256-Integritätsmanifest (issue #603) — Built-in-Einträge von sync.py regeneriert, projekteigene Zeilen bleiben unangetastet
    artifact-freshness.sh       # eingebaut (agent-meta-managed)
    docker-image-scan.sh        # eingebaut (agent-meta-managed)
    action-pin-validation.sh    # eingebaut (agent-meta-managed)
    my-project-custom-check.sh  # projekteigen — sync.py fasst das NIE an, muss zusätzlich in .allowed-gates stehen (issue #598)
```

(`<hooks_dir>` = `.claude/hooks` bei Claude, `.agents/hooks` bei Gemini/Antigravity; Mammouth hat
keine belegte Hook-Oberfläche (`has_hooks: false`), siehe `config/ai-providers.yaml: has_hooks`.)

- Quelle der eingebauten Gates: `hooks/1-generic/release-gates/*.sh` in diesem Repo, layered wie
  jeder andere Hook (`2-platform` > `1-generic` > `0-external`, siehe
  `scripts/lib/hooks.py::collect_hook_sources()`).
- `sync.py` kopiert Dispatcher UND eingebaute Gates automatisch in jeden aktiven Provider mit
  Hook-Unterstützung — kein providerspezifischer Zusatzaufwand nötig
  (`scripts/lib/hook_plugins.py::sync_release_gates()`), und regeneriert dabei auch das
  SHA-256-Checksum-Manifest (siehe [Checksum integrity verification](#checksum-integrity-verification-issue-603)).
- Anders als die übrigen Hooks wird `pre-release-check.sh` **nicht** über native Tool-Events
  (`PreToolUse` etc.) automatisch ausgelöst. Sein Metadata-Header trägt `event: Manual` als
  Konvention. Er wird **nicht** über
  ```yaml
  # .meta-config/project.yaml
  hooks:
    pre-release-check:
      enabled: true
  ```
  aktiviert — dieser Mechanismus ist ausschließlich für native, automatisch gefeuerte Events
  gedacht. Stattdessen prüft der `release`-Agent selbst, ob die Datei existiert, und führt sie bei
  Bedarf per `Bash` aus, bevor ein Tag/Release gepusht wird (siehe `agents/1-generic/release.md`,
  Workflow-Schritt "0. Mechanized pre-release gates").
- Fehlt der Hook in einem Projekt (z. B. weil `sync.py` noch nicht mit dieser Version gelaufen
  ist, oder weil ein Provider ohne Hook-Unterstützung genutzt wird), überspringt der
  `release`-Agent den Schritt einfach — rein additiv, kein Breaking Change.

## Eigene Gates hinzufügen (der zentrale Erweiterungspunkt)

Ein Projekt legt eine eigene `.sh`-Datei direkt in `<hooks_dir>/release-gates/` ab —
`sync.py` fasst projekteigene Dateien dort **nie** an (nicht im `release-gates/.agent-meta-managed`
Index getrackt, exakt wie projekteigene Hooks über `--create-hook`).

**Allowlist-Pflicht (issue #598):** seit Version 3.0.0 des Dispatchers führt `pre-release-check.sh`
NICHT mehr automatisch jede `.sh`-Datei aus, die im Verzeichnis liegt — das war ein
Supply-Chain-Risiko (versehentlich abgelegte, per kompromittierter Dependency eingeschleuste oder
über eine bösartige PR hinzugefügte Datei hätte sonst unkontrolliert im Release-Prozess mitgelaufen).
Ein Gate-Script läuft nur, wenn sein Dateiname in einer der beiden Allowlist-Dateien steht:

- `release-gates/.agent-meta-managed` — eingebaute Gates, von `sync.py` verwaltet.
- `release-gates/.allowed-gates` — projekteigenes Manifest, **von `sync.py` nie angefasst**. Eine
  Zeile pro erlaubtem Dateinamen, `#`-Kommentare und Leerzeilen werden ignoriert.

Ein Skript in `release-gates/`, das in KEINER der beiden Dateien steht, wird mit `[SKIP] ... not on
the release-gates allowlist` übersprungen — nicht als Fehlschlag gewertet, aber auch nicht
ausgeführt. Um ein eigenes Gate zu aktivieren, zusätzlich zum Ablegen der `.sh`-Datei:

```bash
echo "no-todo-in-changelog.sh" >> .claude/hooks/release-gates/.allowed-gates
(cd .claude/hooks/release-gates && sha256sum no-todo-in-changelog.sh >> .sha256-checksums)
```

Danach findet und führt der Dispatcher es automatisch mit aus, weiterhin ganz ohne
`sync.py`-Lauf oder Framework-Änderung — die zusätzliche Manifest-Zeile in `.allowed-gates`
plus die Checksum-Zeile in `.sha256-checksums` (issue #603) sind neu gegenüber früheren
Versionen. Details: [Checksum integrity verification](#checksum-integrity-verification-issue-603).

## Checksum integrity verification (issue #603)

Since dispatcher version 3.1.0, the allowlist alone is not sufficient to run a gate: before
executing an allowlisted gate script, `pre-release-check.sh` verifies its SHA-256 checksum
against `release-gates/.sha256-checksums`. The allowlist controls WHICH gate scripts may run —
the checksum manifest controls that their content is still what was deployed/registered.

**Manifest format** — plain and diffable, `sha256sum`-compatible (one entry per gate script,
`#`-comments and blank lines allowed):

```
<64-char-sha256>  <gate-filename>
```

**Who writes what** (mirrors the issue #598 ownership split):

- Built-in gates: `sync.py` (`scripts/lib/hook_plugins.py::sync_release_gates()`) hashes the
  *deployed* gate content — i.e. after the sync-time placeholder substitution
  (`{{RELEASE_GATE_ENABLED_DEFAULT}}`, `{{AGENT_META_PROVIDER}}`) — and regenerates the
  built-in entries on every sync. Never edit those lines by hand; re-running `sync.py` is the
  only legitimate way they change. Stale entries for built-in gates removed upstream are
  dropped automatically.
- Project-owned gates: the project maintains its own entry lines. Register a new custom gate
  with `(cd <hooks_dir>/release-gates && sha256sum my-check.sh >> .sha256-checksums)` and
  REPLACE (do not append a second line — first match wins) the entry after an intentional
  change.

**Fail-closed semantics** (deliberate decision, issue #603): an allowlisted gate is refused
and the release blocked (dispatcher exit 1) when

| Condition | Remediation hint printed by the dispatcher |
|---|---|
| `.sha256-checksums` is missing | re-run `sync.py` (recreates it with built-in entries); project gates additionally need their own line |
| gate has no checksum entry | `sync.py` (built-ins) or append the `sha256sum` line (project gates) |
| checksum mismatch (file changed after deployment) | re-run `sync.py` (built-ins) or replace the stale line via `sha256sum` (project gates); investigate first if the change was NOT intentional |
| no SHA-256 tool available (`sha256sum`/`shasum`) | none — environment problem, gates stay disabled |

A missing manifest only matters once at least one gate is allowlisted: a project with no
allowlisted gates still exits 0 ("nothing to run"). A blocked release is recoverable; an
unnoticed tampered gate in the release path is not — that is the trade-off this fail-closed
behavior makes.

**Boundary note:** like the allowlist, the checksum manifest is a *convention boundary*, not a
*security boundary*: anyone able to rewrite a gate script on disk can also rewrite its checksum
line. The verification catches accidental/drive-by modifications (compromised dependency,
wrong tool writing into `release-gates/`) and forces an explicit, visible re-registration step
for intentional changes. For a hard guarantee, protect `.claude/hooks/` via git hygiene
(review requirements, branch protection) — see the convention-vs-security-boundary
terminology in the repository rules. GPG/signature-based gate verification remains deferred
(see FOLLOW_UPS of issue #603 / roadmap Wave 3).


**Vertrag für ein Gate-Script** (egal ob eingebaut oder projekteigen):

- Exit `0` = bestanden (oder selbst-übersprungen, z. B. weil deaktiviert oder eine Voraussetzung
  fehlt).
- Exit ungleich `0` = fehlgeschlagen, blockiert den Release.
- Muss eigenständig lauffähig sein (`bash release-gates/mein-check.sh`), nicht nur über den
  Dispatcher.
- Ein Metadata-Header (`# hook:`, `# version:`, `# description:`, `# enabled_by_default:` — wie
  bei jedem anderen Hook, siehe `parse_hook_metadata()`) ist **optional** für projekteigene Gates
  — nur eingebaute Gates aus `agent-meta` brauchen ihn (für die sync-time-Default-Injektion, s. u.).
  Wie ein projekteigenes Gate seine eigene Konfiguration liest (Env-Var, eigenes YAML, hart
  kodiert), ist bewusst offen — das Framework schreibt hier nichts vor.

**Minimalbeispiel** — `.claude/hooks/release-gates/no-todo-in-changelog.sh`:

```bash
#!/bin/bash
# Eigenes, minimales Gate ohne Metadata-Header — völlig ausreichend.
set -u
cd "${PROJECT_ROOT:-$PWD}" || exit 1

if [ -f CHANGELOG.md ] && grep -q "TODO" CHANGELOG.md; then
  echo "[FAIL] no-todo-in-changelog: CHANGELOG.md enthält noch TODO-Marker"
  exit 1
fi
echo "[INFO] no-todo-in-changelog: OK"
exit 0
```

Kein Eintrag in `project.yaml` nötig, kein `sync.py`-Lauf nötig — Datei ablegen, ihren Namen in
`release-gates/.allowed-gates` eintragen und ihre Checksum-Zeile in `.sha256-checksums`
hinzufügen (s. o., issue #603), dann wird sie beim nächsten
`bash .claude/hooks/pre-release-check.sh` automatisch mitgeführt.

## Die vier eingebauten Gates

Jedes Gate übersprint sich **selbst graceful** (Exit 0, `[SKIP]`-Log), wenn es deaktiviert ist oder
eine Voraussetzung im jeweiligen Projekt fehlt. Kein Gate führt zu einem Hard-Fail nur weil ein
Tool/eine Config nicht vorhanden ist.

### `artifact-freshness` — Generic Artifact Freshness Check

Prüft, ob generierte Artefakte (Build-Output, kompilierte Schemas, Bundles, …) tatsächlich neu
gebaut wurden, nachdem sich ihre Quelle geändert hat.

**Aktivierung:** siehe [Konfiguration](#konfiguration-projectyaml--dod-preset) unten UND Datei
`.meta-config/generated-artifacts.yaml` im Consumer-Projekt-Root. Existiert diese Datei nicht,
wird ersatzweise `generated-artifacts.yaml` im Projekt-Root gelesen; sind beide vorhanden, gewinnt
deterministisch `.meta-config/generated-artifacts.yaml`. Fehlt die Config-Datei komplett,
wird das Gate unabhängig von der Enabled-Konfiguration übersprungen (rein opt-in).

> **Breaking Change (Migration):** Der frühere Pfad im agent-meta-Submodul
> (`.agent-meta/` mit Dateiname `generated-artifacts.yaml`) wird **nicht mehr gelesen**. Projekte,
> die ihre Config dort abgelegt hatten, müssen sie nach `.meta-config/generated-artifacts.yaml`
> (oder `generated-artifacts.yaml`) verschieben — andernfalls überspringt sich das Gate still
> selbst (Exit 0, `[SKIP]`).

**Config-Format** (stdlib-only Parser, **kein vollständiger YAML-Parser** — unterstützt nur dieses
eingeschränkte Subset):

```yaml
artifacts:
  - source: VERSION
    generated: dist/manifest.json
  - source: src/schema.py
    generated: docs/api/schema.json
```

Unterstützt:
- Genau ein Top-Level-Key `artifacts:` mit einer Liste.
- Jeder Eintrag: `- source: <Pfad-oder-Glob>` gefolgt von `generated: <Pfad-oder-Glob>` auf der
  Folgezeile (oder beide Keys als separate `- `-Einträge — beide Schreibweisen funktionieren).
- Kein Nesting, keine Anchors/Aliases, keine mehrzeiligen Scalars, keine Kommentare hinter Werten.

**Logik je Paar:** ist `source` (per Datei-mtime, `git log -1 --format=%ct` als Fallback wenn die
Datei nicht mehr existiert) neuer als `generated`? Wenn ja → Gate-Fehler. Fehlt `generated`
komplett → ebenfalls Gate-Fehler ("Artefakt nie gebaut").

### `docker-image-scan` — Docker Base Image Security Scan

Scannt die Base-Images eines `Dockerfile` mit [Trivy](https://github.com/aquasecurity/trivy) auf
bekannte HIGH/CRITICAL-CVEs, bevor ein Release-Image darauf aufbaut.

**Voraussetzung:** siehe [Konfiguration](#konfiguration-projectyaml--dod-preset) UND mindestens ein
`Dockerfile` wird gefunden (siehe Pfad-Auflösung unten) UND `trivy` ist im `PATH` verfügbar. Fehlt
eines der beiden Letzteren → Gate übersprungen (Info-Log).

**Pfad-Auflösung (Issue #745), höchste Priorität zuerst:**

1. Env-Var `PRE_RELEASE_DOCKERFILE_PATHS` — explizite Liste mehrerer Pfade, Newline- oder
   Doppelpunkt-getrennt (z. B. `PRE_RELEASE_DOCKERFILE_PATHS="frontend/Dockerfile:backend/Dockerfile"`),
   für Projekte mit mehreren Dockerfiles (z. B. Frontend/Backend-Monorepo).
2. Env-Var `PRE_RELEASE_DOCKERFILE_PATH` — einzelner expliziter Pfad (bestehendes Verhalten,
   unverändert).
3. Root-`Dockerfile`, falls vorhanden (bestehender Default, unverändert).
4. Auto-Discovery: jedes `Dockerfile` unterhalb des Projekt-Roots
   (`find . -name Dockerfile`), ausgenommen `node_modules/`, `vendor/`, `.git/`, `.tmp/`.

Diese Pfad-Auflösung ist die einzige Zusatzkonfiguration, die dieses eingebaute Gate über
`enabled` hinaus konsumiert; weitere Schlüssel im `release-gates.docker-image-scan`-Block von
`project.yaml` (das Schema erlaubt sie, `additionalProperties: true`) werden von diesem Script
derzeit ignoriert.

Für jedes aufgelöste Dockerfile: extrahiert alle `FROM`-Zeilen, filtert Referenzen auf vorherige
Build-Stages heraus (z. B. `FROM build AS test` referenziert die Stage `build`, kein pullbares
Image), und ruft für jedes verbleibende Image `trivy image --severity HIGH,CRITICAL --exit-code 1
<image>` auf. Ein HIGH/CRITICAL-Fund in irgendeinem gescannten Dockerfile lässt das Gate
insgesamt fehlschlagen (nicht-null Exit-Code).

### `action-pin-validation` — GitHub Action Pin Validation

Prüft, ob alle in `.github/workflows/*.yml` gepinnten GitHub Actions (`uses: owner/repo@ref`) noch
auf existierende Refs upstream zeigen — der Fehlerfall aus Issue #558 ist ein gelöschter/rebaster
Tag oder SHA, der eine CI-Pipeline unbemerkt bricht oder ein Supply-Chain-Risiko öffnet.

**Voraussetzung:** siehe [Konfiguration](#konfiguration-projectyaml--dod-preset) UND
`.github/workflows/*.yml` existieren UND die `gh` CLI ist installiert und authentifiziert
(`gh auth status`). Fehlt eines der beiden Letzteren → Gate übersprungen.

- **Tag-Pins** (`uses: actions/checkout@v4`): Existenz via
  `gh api repos/{owner}/{repo}/git/ref/tags/{ref}` prüfen.
- **Volle 40-Zeichen-SHA-Pins** (`uses: actions/checkout@a1b2c3...`): Existenz via
  `gh api repos/{owner}/{repo}/commits/{sha}` prüfen (404 = Commit upstream gelöscht/rebased).
- **Ref-Kodierung:** der Ref wird als ein Pfadsegment prozentkodiert in den API-Pfad
  gesetzt (`v1.2.3+meta` → `v1.2.3%2Bmeta`, `feat/x` → `feat%2Fx`) und als Ganzes aus
  der `uses:`-Zeile gelesen (auch in Anführungszeichen); ein abgeschnittener Ref würde
  sonst einen anderen Ref prüfen.
- **Fehlerklassifikation:** nur eine echte 404/„Not Found“-Antwort heißt „Tag bzw. Commit
  nicht gefunden“. Jeder andere `gh`-Fehler (Auth, Rate-Limit, Netz, 5xx) wird als
  „nicht verifizierbar“ gemeldet — er blockiert den Release weiterhin (fail-closed), ist
  aber ausdrücklich **kein** Missing-Pin-Alarm.

### `scenario-suite` — Full Scenario Catalog Gate

Läuft den **vollständigen** Szenario-Katalog des Frameworks
(`tests/scenarios/run.sh`, Profil `release`): jede Consumer-Config mit
dry-run + echtem Sync + vollem `sync.py --validate` + allen Content-Asserts.
Ein `FAIL` blockiert den Release (Exit ≠ 0) — das ist der technisch harte
Teil, den `release-checklist: strict` als Prompt-Konvention nicht leisten kann.

**Voraussetzung:** ein agent-meta-Checkout mit `tests/scenarios/run.sh` —
entweder über `AGENT_META_ROOT`, das `.agent-meta/`-Submodul des Consumer-Projekts
oder ein Framework-Repo als `PROJECT_ROOT`. Fehlt er, überspringt sich das Gate
mit `[SKIP]` (alte Submodule Pin-Nachzug nötig).

**Wichtig:** dieses Gate setzt `SCENARIO_PROFILE=release` explizit. Der schnelle
`dev`-Modus des Runners (Source-Scan nur einmal pro Checkout, Dry-Run optional)
ist für lokale Iteration und PR-CI gedacht und darf nie als Release-Beweis
dienen. Der Aspekt „identischer Katalog und identische Asserts“ bleibt in beiden
Profilen erhalten; nur die Tiefe des Validate-Schritts unterscheidet sich.

### `release-migration-test-gate` — HACS Migration Test Gate

Plattformspezifisches Gate (nur bei `platforms: [hacs]` deployt, aus
`hooks/2-platform/release-gates/`): blockiert ein Release, wenn
`manifest.VERSION` vom letzten Git-Tag abweicht, die
Integration einen `async_migrate_entry`-Handler definiert und **kein** Test die
Migrations-Einstiegspunkte (`async_migrate_entry`/`async_migrate_entries`)
referenziert.

- **Vergleichsbasis:** der letzte Git-Tag (`git describe --tags --abbrev=0`,
  `v`-Prefix gestrichen). Ohne Tag, ohne Git-Checkout oder ohne Manifest
  überspringt sich das Gate (Exit 0).
- **Nicht der Zweck:** eine vollständige Prüfung der Testmatrix. Es ist ein
  Existenz-Gate: es erzwingt, dass die Entry-Version-Änderung überhaupt einen
  Test hat, nicht dass er die Matrix aus dem `hacs-tester`-Agenten abdeckt.
- **Default:** aus (`enabled_by_default: false`, in keinem DoD-Preset gepflegt).
  Aktivierung wie bei jedem Gate über `release-gates.release-migration-test-gate.enabled: true`.

## Konfiguration: project.yaml + DoD-Preset

### Zwei unabhängige Gate-Familien

`dod-preset` und das flache `dod:`-Block steuern die **DoD-Kriterien** (`tests-required`,
`req-traceability`, `security-audit`, …). Die **Release-Gates** (`artifact-freshness`,
`docker-image-scan`, `action-pin-validation`, `scenario-suite`) sind eine eigene Familie:
`resolve_dod()` schließt den Schlüssel `release-gates` bewusst aus, und das flache `dod:`-Block
kennt keine Gate-Namen. Beide Familien werden getrennt aufgelöst — ein `dod:`-Override ändert
nie, ob ein Release-Gate läuft, und ein `release-gates:`-Override ändert nie ein DoD-Kriterium.
Die Preset-Defaults der Gates liegen zwar ebenfalls in `config/dod-presets.yaml` (unter
`presets.<name>.release-gates`), sind aber eine separate Auflösung über
`resolve_release_gates()`.

Ob ein eingebautes Gate standardmäßig aktiv ist, wird deklarativ über die neue, offene
`release-gates:`-Sektion in `.meta-config/project.yaml` gesteuert — **keine feste Enum**, beliebige
Gate-Namen erlaubt (auch projekteigene):

```yaml
# .meta-config/project.yaml
release-gates:
  artifact-freshness: { enabled: true }
  docker-image-scan: { enabled: true, dockerfile: Dockerfile }
  action-pin-validation: { enabled: false }
  scenario-suite: { enabled: true }     # voller Szenario-Katalog als Release-Gate
  my-project-custom-check: { enabled: true }   # eigener Name, kein Preset kennt ihn — geht trotzdem
```

`config/project-config.schema.json` definiert dafür `release-gates` als offenes Objekt
(`additionalProperties: { type: object, properties: { enabled: boolean }, additionalProperties: true }`)
— das deckt sowohl "Schritte aktivieren/deaktivieren" als auch "Schritte mit Zusatzkonfig
anpassen" ab (Zusatzschlüssel neben `enabled` sind für das jeweilige Gate-Script reserviert, s. o.
bei `docker-image-scan`).

**Precedence (höchste zuerst):**

1. `release-gates.<name>.enabled` in `project.yaml` — **pro Gate-Key**, unabhängig vom flachen
   `dod:`-Block und von den DoD-Kriterien des `dod-preset` (auch für unbekannte Namen). Das ist
   eine Override-Schicht, **kein Block-Ersatz**: nicht gelistete Gate-Namen fallen auf Stufe 2/3
   durch, statt zu verschwinden oder auf einen globalen Default gesetzt zu werden.
2. Preset-Default: `config/dod-presets.yaml` → `presets.<resolved dod-preset>.release-gates.<name>`
   (nur für die vier eingebauten Gate-Namen definiert; das Plattform-Gate
   `release-migration-test-gate` steht in keinem Preset und fällt auf Stufe 3 zurück).
3. Der `enabled_by_default`-Header des jeweiligen Gate-Scripts selbst (Fallback — greift z. B. für
   ein neues eingebautes Gate, das noch in keinem Preset gepflegt ist, oder für das
   Plattform-Gate `release-migration-test-gate`).

Die Laufzeit-Variable `PRE_RELEASE_GATE_ENABLED` (siehe unten) ist eine davon separate
One-off-Ebene: sie übersteuert beim Script-Aufruf den sync-zeit eingebrannten Default und ist
keine Konfigurationsquelle in dieser Precedence-Kette.

DoD-Preset-Defaults für die eingebauten Gates (spiegelt bewusst das bestehende
`security-audit`-Muster — CVE-/Pin-Scans sind security-audit-artige Checks):

| Preset | `artifact-freshness` | `docker-image-scan` | `action-pin-validation` | `scenario-suite` |
|---|---|---|---|---|
| `full` | aus | aus | aus | aus |
| `standard` | aus | aus | aus | aus |
| `rapid-prototyping` | aus | aus | aus | aus |
| `spec-optional` | aus | aus | aus | aus |
| `spec-driven` | aus | aus | aus | aus |
| `spec-certified` | **an** | **an** | **an** | **an** |

Diese Auflösung passiert **zu `sync.py`-Build-Zeit**: `scripts/lib/dod.py::resolve_release_gates()`
liefert die effektiven Enabled-Werte, `scripts/lib/hook_plugins.py::sync_release_gates()` schreibt sie als
festen `{{RELEASE_GATE_ENABLED_DEFAULT}}`-Wert direkt in jedes kopierte, eingebaute Gate-Script
(dasselbe sync-time-Platzhalter-Muster wie `{{AGENT_META_PROVIDER}}` bei den anderen Hooks —
wirkungslos für projekteigene Gates, da sie nie durch `sync.py` laufen). Nach jeder Änderung an
`dod-preset` oder `release-gates` in `project.yaml` muss `sync.py` erneut laufen, damit die
eingebauten Gates die neuen Defaults tragen.

## One-off-Override per Umgebungsvariable

Jedes eingebaute Gate-Script liest zusätzlich `PRE_RELEASE_GATE_ENABLED` (`: "${PRE_RELEASE_GATE_ENABLED:=<sync-time-default>}"`
— greift nur, wenn die Variable beim Aufruf noch nicht gesetzt ist). Für einen einzelnen,
gezielten Lauf lässt sich damit ein einzelnes Gate-Script direkt (nicht über den Dispatcher)
übersteuern, ohne `project.yaml` anzufassen oder `sync.py` erneut laufen zu lassen:

```bash
PRE_RELEASE_GATE_ENABLED=true bash .claude/hooks/release-gates/docker-image-scan.sh
```

**Wichtige Einschränkung:** alle eingebauten Gate-Scripts nutzen denselben Variablennamen
(`PRE_RELEASE_GATE_ENABLED`). Setzt man die Variable stattdessen beim Aufruf des **Dispatchers**
(`pre-release-check.sh`), erben alle Kind-Prozesse (jedes gestartete Gate-Script) denselben Wert —
der Override wirkt dann auf **alle** eingebauten Gates gleichzeitig, nicht nur auf eines. Für einen
selektiven One-off-Override ein einzelnes Gate-Script direkt aufrufen (wie oben), nicht den
Dispatcher.

## Beispiele

### Beispiel 0: `dod-preset: rapid-prototyping` + explizite Release-Gates

`.meta-config/project.yaml`:

```yaml
dod-preset: rapid-prototyping
release-gates:
  artifact-freshness: { enabled: true }
  docker-image-scan: { enabled: true }
  action-pin-validation: { enabled: true }
```

Ergebnis nach `sync.py`:

- **Release-Gates:** `artifact-freshness`, `docker-image-scan` und `action-pin-validation` sind
  **an** (Stufe 1 gewinnt pro Key gegen den Preset-Default `rapid-prototyping` → aus);
  `scenario-suite` ist **aus** (nicht gelistet → fällt auf den Preset-Default durch).
- **DoD-Flags:** bleiben wie im Preset `rapid-prototyping` — `req-traceability`, `tests-required`,
  `codebase-overview`, `security-audit` usw. sind **aus**. Die expliziten Release-Gates ändern
  kein einziges DoD-Flag.

### Beispiel 1: Django + Docker + GitHub Actions

`.meta-config/project.yaml`:

```yaml
dod-preset: spec-driven
release-gates:
  artifact-freshness: { enabled: true }
  docker-image-scan: { enabled: true }
  action-pin-validation: { enabled: true }
```

`.meta-config/generated-artifacts.yaml`:

```yaml
artifacts:
  - source: pyproject.toml
    generated: dist/django_app-*.whl
  - source: locale/
    generated: locale/de/LC_MESSAGES/django.mo
```

`Dockerfile` (wird automatisch von `docker-image-scan` erkannt, kein Extra-Setup nötig):

```dockerfile
FROM python:3.13-slim AS build
COPY . /app
RUN pip wheel --wheel-dir=/wheels /app

FROM python:3.13-slim
COPY --from=build /wheels /wheels
RUN pip install /wheels/*.whl
```

`.github/workflows/ci.yml` — Action-Pins werden automatisch erkannt, solange `gh` im
Release-Environment installiert und authentifiziert ist. Kein weiteres Setup nötig. Nach dem
nächsten `sync.py`-Lauf: `bash .claude/hooks/pre-release-check.sh` (der `release`-Agent macht das
automatisch).

### Beispiel 2: Next.js + CDN, kein Docker, plus eigenes Gate

`.meta-config/project.yaml`:

```yaml
dod-preset: standard
release-gates:
  artifact-freshness: { enabled: true }
  lighthouse-budget-check: { enabled: true }   # projekteigenes Gate, kein Preset kennt es
```

```yaml
# .meta-config/generated-artifacts.yaml
artifacts:
  - source: src/
    generated: .next/BUILD_ID
  - source: package.json
    generated: public/sitemap.xml
```

`.claude/hooks/release-gates/lighthouse-budget-check.sh` (projekteigen, sync.py fasst es nie an):

```bash
#!/bin/bash
set -u
cd "${PROJECT_ROOT:-$PWD}" || exit 1
: "${PRE_RELEASE_GATE_ENABLED:=false}"   # eigener Default, keine Sync-Time-Injektion nötig
[ "$PRE_RELEASE_GATE_ENABLED" = "true" ] || { echo "[SKIP] lighthouse-budget-check: disabled"; exit 0; }

npx lighthouse-ci autorun --config=.lighthouserc.json
```

Zusätzlich einmalig in `.claude/hooks/release-gates/.allowed-gates` eintragen (issue #598 —
sonst wird die Datei mit `[SKIP] ... not on the release-gates allowlist` übersprungen) und
die Checksum-Zeile registrieren (issue #603 — sonst fail-closed, siehe oben):

```bash
echo "lighthouse-budget-check.sh" >> .claude/hooks/release-gates/.allowed-gates
(cd .claude/hooks/release-gates && sha256sum lighthouse-budget-check.sh >> .sha256-checksums)
```

Kein `Dockerfile` vorhanden → `docker-image-scan` überspringt sich automatisch (kein Setup nötig,
kein Fehlschlag, unabhängig von seiner Enabled-Konfiguration). `action-pin-validation` ist hier gar
nicht erst in `release-gates:` gelistet → fällt auf den Preset-Default (`standard` → aus) zurück.
Ergebnis: `artifact-freshness` und das projekteigene `lighthouse-budget-check` laufen aktiv,
`docker-image-scan` und `action-pin-validation` liefern `[SKIP]` — genau das gewünschte Verhalten
für diesen Stack.

## Manuelles Ausführen (ohne Release-Agent)

```bash
bash .claude/hooks/pre-release-check.sh
echo $?   # 0 = alle Gates bestanden/übersprungen, 1 = mind. ein Gate fehlgeschlagen

# Ein einzelnes eingebautes Gate direkt aufrufen (z. B. zum Debuggen):
bash .claude/hooks/release-gates/docker-image-scan.sh

# One-off-Override für genau dieses eine Gate:
PRE_RELEASE_GATE_ENABLED=true bash .claude/hooks/release-gates/docker-image-scan.sh
```

## Methodik-Regel: Testläufe nie mit einem Basetemp im Arbeitsbaum

Vor einem Release läuft die volle Test-Suite. Dafür gilt eine harte Methodik-Regel:

- **Der pytest-Basetemp darf NIE im Arbeitsbaum liegen.** Immer außerhalb setzen, z. B.
  `--basetemp=/tmp/<user>` (oder `TMPDIR` entsprechend), damit pytest seine
  `pytest-of-<user>/`-Verzeichnisse nicht im Repo anlegt. Das hat zwei Gründe: Plattenplatz
  (siehe unten) und die Tatsache, dass `tmp_path` sonst im Repo liegt — Tests, die die
  Repo-Wurzel-Erkennung prüfen, finden dann das echte `.meta-config/` statt einer isolierten
  Fixture (2026-09-20: 13 solche Tests schlugen nur wegen des In-Repo-Basetemps fehl).
- **Jede Repo-Kopie muss `.tmp` ausschließen** (plus die übrigen lokalen Bäume wie `.venv/`,
  `graphify-out/`, `.opencode/`). Sonst kopiert der Klon bei einem Basetemp im Repo seinen
  eigenen Output und wächst unbegrenzt — Vorfall 2026-09-19/20: 16 GB, 432.138 Einträge.
- **Symlinks unverfolgt kopieren** (`shutil.copytree(..., symlinks=True)`), sonst wird der
  `pytest-current`-Symlink dereferenziert.
- **Der Guard ist warning-only.** `tests/conftest.py` warnt sichtbar (pytest-Warnung), wenn der
  effektive Basetemp im Repo liegt — er bricht den Lauf aber nie ab. Der kanonische Aufruf steht
  in `.meta-config/project.yaml` (`TEST_COMMANDS`):
  `python3 -m pytest tests/ --basetemp=/tmp/$USER/pytest-agent-meta`.

Vollständige Regel und Begründung:
[`concepts/repo-containment-prison-mode.md`](concepts/repo-containment-prison-mode.md) §5.5.
Einordnung als **Convention boundary** (nicht Security boundary):
[`.claude/rules/branch-guard.md`](../.claude/rules/branch-guard.md#guard-terminologie-convention-boundary-vs-security-boundary).

## Automatisches GitHub-Release nach Tag-Push (Issues #518/#622)

Der `release`-Agent muss `gh release create` bisher als separaten, manuellen Schritt nach dem
Tag-Push ausführen — wird der Schritt vergessen, existiert der Tag in `git`, aber kein
GitHub-Release (Issue #622). Der Hook `auto-github-release.sh` (PostToolUse auf `Bash`) schließt
diese Lücke **strukturell**: erkennt er einen `git push <remote> <tag>`, dessen Tag zum
konfigurierten `versioning.tag_format` passt, erstellt er das passende GitHub-Release automatisch —
der manuelle Schritt kann nicht mehr vergessen werden, weil er nicht mehr manuell ist.

**Opt-in, additiv, kein Gate:** standardmäßig AUS. Der Hook blockiert den Push nie (immer Exit 0)
und ist reine Nachbereitung eines bereits erfolgten Pushs. Aktivierung pro Projekt über die
bestehende Conventions-Infrastruktur (`config/conventions-presets.yaml`, Issue #521):

```yaml
# .meta-config/project.yaml
conventions:
  release:
    github_release:
      enabled: true                    # opt-in — ohne dies passiert nichts
      title_pattern: "{tag}"           # Platzhalter: {tag}, {version} (= {tag} ohne tag_format-Präfix)
      pre_release_suffixes: [alpha, beta, rc]   # zusätzliche Tag-Suffixe -> --prerelease
```

Zusätzlich muss der Hook in `settings.json` registriert sein:

```yaml
# .meta-config/project.yaml
hooks:
  auto-github-release:
    enabled: true
```

**Verhalten:**
- **Tag-Erkennung:** `versioning.tag_format` (Preset-Default:
  `v{major}.{minor}.{patch}[-{prerelease}]`) wird zu einem Regex kompiliert — jedes `{...}` wird
  ein Versionssegment, `[...]` markiert eine optionale Gruppe, `{prerelease}` erlaubt auch
  punktgetrennte Identifier (`beta.18`), literale Zeichen (`v`, `.`) bleiben erhalten, und ein
  optionaler Pre-Release/Build-Anhang (`-beta.1`, `-rc.2`, `+build.5`) ist erlaubt. So matcht
  der Default sowohl `v1.2.3` als auch `v1.2.3-beta.1`, aber nicht `feature-branch`; das alte
  Format `v{major}.{minor}.{patch}` bleibt rückwärtskompatibel.
- **Pre-Release-Flag:** Alpha/Beta/RC/Dev-Tags erkennt der Hook immer, in SemVer-Form
  (`v1.2.3-beta.4`, `v1.2.3-rc1`) und in HACS-/PEP-440-Form (`v1.3.0b0`, `v1.3.0rc1`), und ruft
  `gh release create --prerelease` auf. `pre_release_suffixes` ergänzt eigene `-<suffix>`-Formen und
  kann die eingebauten nicht abschalten. Ein stabiler Tag (`v1.2.3`) erhält kein `--prerelease`.
- **Titel:** Default `{tag}` — der Release-Titel ist exakt der Tag.
- **Idempotenz:** existiert für den Tag bereits ein Release (`gh release view <tag>` = Exit 0),
  passiert nichts (Log-Hinweis, kein Overwrite, kein Doppel-Release).
- **Release-Notes:** der passende `CHANGELOG.md`-Abschnitt (`## [<version>] ...`) wird extrahiert;
  fehlt er, wird ein generischer Text (`Release <tag>`) verwendet.
- **Fail-open:** fehlen `gh`, python, oder die agent-meta-Quellen, oder ist die Conventions-Config
  fehlerhaft → kein Release, kein Fehler.

## Projekt-eigene Pre-Release-Checkliste

Abschnitt „## 1. Pre-release checklist" in `release.md` hat eine feste Basis-Checkliste (Repo-Zustand,
Tests, DoD, CHANGELOG, README, Version, Build, Tag-Push, GitHub-Release, Nachprüfung). Ein Projekt kann **zusätzliche** eigene Punkte
ergänzen — ebenfalls über den `conventions`-Block, gleicher Precedence-Mechanismus:

```yaml
# .meta-config/project.yaml
conventions:
  release:
    custom_checklist:
      - task: "Docker-Image-Tag aktualisieren"
        verification: "`docker images | grep <tag>`"
      - task: "Slack-Kanal benachrichtigen"
        verification: "#releases"
```

Die Einträge erscheinen als zusätzliche Zeilen direkt unter der Basis-Checklisten-Tabelle
(Platzhalter `{{RELEASE_CUSTOM_CHECKLIST_BLOCK}}` in `release.md` und `sharkord-release.md`). Ist die
Liste leer/nicht gesetzt, rendert der Block zu einem leeren String. Eine Projekt-Liste ersetzt eine
Preset-Liste komplett.

## Tag-Schutz und Immutable Releases (Hinweis)

agent-meta richtet auf GitHub nichts ein; der Repo-Eigentümer kann veröffentlichte Tags zusätzlich
absichern:

- **Tag-Ruleset** (`Settings → Rules → Rulesets`, Ziel `v*`): Verschieben und Löschen sperren.
- **Immutable Releases:** nach dem Publish sind Tag und Assets fest. Assets daher zuerst an einen
  Draft hängen, dann veröffentlichen. Workflows, die Assets nachträglich hochladen, vorher umstellen.

## Tag-Push nach Harness-/Guard-Ablehnung (#1722, ADR 0026)

Der `release`-Agent orchestriert das Release; Tag und Push führt die `git`-Rolle aus
(`git tag -a <tag> -m "<tag>"`, dann `git push origin refs/tags/<tag>` — ein Tag pro Push, nie alle
Tags auf einmal). Lehnt ein Harness, Guard oder Classifier den Tag-Push der `git`-Rolle ab
(z. B. im `strict`-Main-Chat, in dem direkte Bash-Aufrufe blockiert sind, #683), gilt:

- **Kein Retry, keine andere Rolle, keine Selbstfreigabe:** der Agent wiederholt den Aufruf nicht
  und leitet ihn nicht an eine andere Rolle um. Es gibt keine Modell-Selbstfreigabe: weder
  Sentinel-Text noch Kommandoinhalt noch `agent_id` lösen eine Freigabe aus; der `#1217`-`ask`-Pfad
  bleibt auf reine Destruktiv-Befehle beschränkt und standardmäßig deaktiviert.
- **Benannter manueller Schritt:** `release` liefert `STATUS: partial` mit dem Tag und der exakten
  Befehlszeile `git push origin refs/tags/<tag>`; der Nutzer führt diesen Befehl in seinem eigenen
  Terminal aus. Die `git`-Rolle dokumentiert denselben Fallback.
- **Hinweis in der Blockmeldung:** im `strict`-Main-Chat nennt der `orchestrator-guard` in der
  Bash- und der Git-Mutations-Blockmeldung diesen Weg (exakten Befehl an den Nutzer übergeben,
  nicht wiederholen). Das ist ein reiner Hinweis: beide Gates bleiben bei Exit 2, der Sentinel wird
  im Main-Thread weiterhin ignoriert (#1151), und der Subagenten-Pfad ist unverändert.

## Checklist-Modus

Der Block `release-checklist:` in `.meta-config/project.yaml` steuert, **wie** der `release`-Agent
die Pre-Release-Checkliste auswertet. Er ist strikt getrennt von `release-gates:` (siehe oben):
`release-gates:` bestimmt, **welche** Gates Schritt 0 ausführt, `release-checklist:` nur die
Bewertung der Checklistenpunkte. Ohne Block oder ohne `mode` gilt `advisory`; `mode: "off"` lässt
den Checklisten-Block weg.

**Autorität für Struktur und Feldtypen ist das JSON-Schema**
[`config/project-config.schema.json`](../config/project-config.schema.json) unter
`properties."release-checklist"`; dieser Abschnitt beschreibt nur die Semantik.

### Modi

| Modus | Wirkung |
|---|---|
| `off` | Nur die Basis-Tabelle. Projekt-Items werden nicht gerendert, der Block fehlt in `release.md`. |
| `advisory` (Default) | Jeder Punkt wird bewertet (`pass`/`fail`/`n/a`) und berichtet; ein `fail` einer Vorbedingung verlangt eine ausdrückliche Freigabe. |
| `strict` | Jeder Pflichtpunkt (`required: true`) muss `pass` sein; ein Pflicht-`fail` einer Vorbedingung ⇒ `STATUS: failed`, keine Mutation, kein Tag, kein Push. |

**Gates bleiben in jedem Modus hart**: ein Exit≠0 aus Schritt 0 (`pre-release-check.sh`) beendet
den Lauf in `off`, `advisory` und `strict` mit `STATUS: failed`. Der Modus macht Gates nie
weicher.

**`strict` ist eine Prompt-/Konventions-Boundary** (Convention boundary), kein Hook und keine
Sicherheitsgarantie: der Agent hält sich an den gerenderten Text, es gibt keine technische
Blockade. Ein harter Durchsetzungs-Hook ist Folge-Option F1 (siehe unten).

### Beispiel (`.meta-config/project.yaml`)

```yaml
release-checklist:
  mode: "advisory"          # off | advisory | strict   (Default: advisory) — Wert quoten!
  items:
    - id: changelog-unreleased
      task: "CHANGELOG [Unreleased] hat Einträge"
      verification: "Abschnitt [Unreleased] nicht leer"
      check: agent          # agent | script   (Default: agent)
      phase: precondition   # precondition | step   (Default: precondition)
      required: true        # Default: true; nur strict wertet aus
    - id: schema-valid
      task: "Konfiguration validiert"
      verification: "python3 scripts/sync.py --validate"
      check: script
      script: "python3 scripts/sync.py --validate"   # nur bei check: script; Exit 0 = pass
      required: true
    - id: docker-image-pushed
      task: "Docker-Image gepusht"
      verification: "docker manifest inspect <image>:<version>"
      check: agent
      phase: step           # wird erst NACH Ausführung des Release-Schritts bestätigt
      required: false
      applies-when: "Projekt liefert ein Docker-Image aus"   # Freitext, vom Agenten ausgewertet
```

Der Modus **muss gequotet** werden: unquotierte `off`/`on` sind YAML-Booleans. Ein unquotiertes
`off` wird beim Config-Load als `"off"` normalisiert, `on` (`true`) bricht mit „quote the value"
ab.

### Phasen-Klassen

- **Vorbedingung** (`phase: precondition`, Default) — wird **vor** jeder Mutation bewertet:
  `repo-ready`, `tests-green`, `dod-met`, `changelog-updated`, `readme-current` sowie alle Projekt-Items mit
  Default-Phase.
- **Schritt** (`phase: step`) — wird erst **nach** seiner Ausführung bestätigt und ist im
  Dry-Check `n/a (nicht ausgeführt)`: `version-bumped`, `build-created`, `git-tag-push`,
  `github-release`, `release-verified` sowie Projekt-Items mit `phase: step`.

`n/a` in `strict` ist nur für Items mit `applies-when` (Bedingung trifft nicht zu) und für die
Default-Punkte `dod-met`, `readme-current`, `build-created`, `github-release` und
`release-verified` mit einzeiliger Begründung zulässig; alle übrigen
Default-Punkte sind dort nie `n/a`.

### Skript-Items

`check: script` führt die Kommandozeile aus `project.yaml` aus: Exit 0 = `pass`, jeder andere
Exit = `fail`, ein fehlendes/nicht ausführbares Skript ebenfalls `fail` (nie stilles `n/a`).

**Skript-Items müssen seiteneffektfrei sein.** Sie laufen auch im Dry-Check und dürfen deshalb
keine Dateien, Tags oder Remotes verändern. Es gibt keine Allowlist und keine Pfadprüfung —
dieselbe Vertrauensstufe wie `TEST_COMMANDS`/`BUILD_COMMANDS`; eine Allowlist ist Folge-Option F4.
Das Skript-Output wird nicht in die Ergebnistabelle kopiert (nur Exit-Code plus Einzeiler).

### Freigabeprotokoll

Muss trotz eines Nicht-Pass fortgefahren werden (oder verlangt der Modus eine Freigabe), stoppt
der Agent **vor der ersten Mutation** und liefert `STATUS: partial` mit:

```
APPROVAL_REQUEST: release <version>; actions=bump,changelog,build,tag,push,gh-release; accept=<ids der Nicht-Pass-Punkte>
```

Der Orchestrator holt das Okay beim Nutzer ein und dispatcht mit `APPROVED: <Aktion/IDs>` erneut.
Die Freigabe gilt nur für die genannte Aktion und die genannten IDs; weitere Nicht-Pass-Punkte
oder ein fehlschlagender Schritt erzeugen eine neue `APPROVAL_REQUEST`. Die vollständige
Ergebnistabelle (`CHECKLIST`, `CHECKLIST_SUMMARY`) steht im generierten `release.md`.

### Dry-Check (`/release-check`)

`/release-check` schickt den `release`-Agenten mit `MODE: check-only` los: alle Punkte werden
bewertet und als Tabelle gemeldet, aber **nichts wird verändert** — kein Version-Bump, kein Build,
kein Datei- oder CHANGELOG-Edit, kein Commit, kein Tag, kein Push, kein `gh release`. Ein
Dry-Check erzeugt nie eine `APPROVAL_REQUEST`. Der Befehl funktioniert auch bei `mode: "off"`
(dann mit dem Default-Umfang und ohne Projekt-Items).

Ein Dry-Check (`MODE: check-only`) gegen eine Test-Umgebung führt ausschließlich `access: read`-Aktionen aus und beachtet `remote-access` sowie das Freigabeprotokoll (`test-environments`).

### Generierte Artefakte

`release.md` und die Overrides erhalten bei `mode != off` einen zusätzlichen Prosa-Block über den
Platzhalter `{{%RELEASE_CHECKLIST_BLOCK%}}` (escaped dargestellt, damit die Doku selbst nicht
substituiert wird). Bei `off` entfernt der `RELEASE_CHECKLIST_ENABLED`-Gate-Block den gesamten
Abschnitt samt Zeilenumbruch.

### Folge-Optionen (nicht Teil dieses Features)

- **F1 — harter Durchsetzungs-Hook für `strict`** (z. B. ein Push-Check im Stil von
  `dod-push-check.sh`): echte Blockade statt Prompt-Konvention, pro Provider zu registrieren.
  Entscheidung liegt beim Nutzer.
- **F2 — `sync.py --release-check`**: nur der mechanische Teil (Gates plus
  Skript-Vorbedingungen) ohne Agenten; Hook-Pfad pro Provider aufgelöst.
- **F3 — Schema↔UI-Coverage-Test**, **F4 — Allowlist/Checksumme für Skript-Items** (falls
  Skript-Injection relevant wird).

