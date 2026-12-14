# Domänen-Unterordner unter `agents/1-generic` (#820) — Spec

> Status: APPROVED (2026-12-14) — Freigabe durch den User erteilt.
> Rev. 1 (2026-12-13): Ersterstellung; alle `datei:zeile`-Anker in dieser Session nachgemessen
> (Anhang A), sieben Triage-Anker korrigiert (Abschnitt „Korrekturen an der Triage").
> Rev. 2 (2026-12-14): OQ-1 und OQ-3 entschieden (siehe Entscheidungen), Freigabe erteilt.
> Rev. 3 (2026-12-14): Doku-Nachträge aus dem Implementierungsverlauf — AC-1 auf die gemessene Wahrheit
> gezogen (98 Templates, 97 Rollen, 0 deprecated) und die Depth-Aussage contract-genau formuliert
> (`MAX_DEPTH = 1`; Überschreitung wird als ERROR gemeldet, kein `ValueError` — ADR 0009 R11, IC-1).
> Kein AC neu nummeriert, keine Entscheidung geändert.
> Diese Spec enthält weiterhin keinen Produktivcode; die Umsetzung folgt dem Plan
> `docs/plans/2026-12-13-domain-subfolders-820-plan.md`.
> **Issue:** #820 (offen, Phase I, „needs design"; Block I-820-877 —
> `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90,173`)
> **Verwandt, kein Duplikat:** #877 (Subplatform-/Familien-Layer) — der Phase-I-Plan führt beide als
> **einen** Block I-820-877 (`:90`, `:173-178`), Concept und Spec fehlen für beide; diese Spec
> beschreibt nur die **Schnittstelle**, die #877 später konsumiert (IC-1), und baut #877 nicht um.
> **Unabhängig:** #885, #1273, #1523 (keine Berührung im Scope).
> **Vorgabe, bindend:** `docs/specs/2026-10-11-context-profiles-spec.md:334` (Q30-Empfehlung:
> Abgrenzung **mit** definiertem Pfad und **einem** Discovery-Helper) und `:212` (nur Wechselwirkungen).
> **Basis:** `agent-meta` v2.0.0-beta.17 (`README.md:3`), Arbeitsbaum 2026-12-13.
> **Klassifikation:** **XL** — 37 handgeschriebene Dateien (6+6+6+8+4+7), davon **12 neu**
> (`discovery.py`, `config/domains.yaml`, `consistency/discovery.py`, ADR 0009, 8 Testdateien),
> **0 physisch verschobene Templates**. Ausgeliefert in **sechs** Slices S1–S6.
> **Trace-Anker:** `spec-id: SPEC-domain-subfolders-820`
> **Ownership dieser Datei:** Diese Spec ist der einzige Schreibzugriff auf ihren Inhalt; die Zeile in
> `docs/INDEX.md` wurde am 2026-12-14 auf `APPROVED (2026-12-14)` gezogen.

## Problem

`agents/1-generic/` enthält **101 flache Einträge, 0 Unterordner**: 98 Rollen-Templates plus drei
`_`-Dateien (`_README.md`, `_reference-agent.md`, `_wf-orchestrator-reference.md`). Domänen existieren
heute nur als **weiche** Signale: das Frontmatter-/Config-Label `group:` in
`config/role-defaults.yaml` (21 Rollen: 14× `se` `:861-1196`, 7× `knowledge` `:1954-2116`) und
Namenspräfixe (`se-*`, `knowledge-*`). Eine **harte** Gruppierung über Ordner verlangt #820.

Der eigentliche Schwierigkeitsgrad liegt nicht im Verschieben, sondern darin, dass **jede** Stufe der
Pipeline Tiefe 0 annimmt: Rollen-Discovery ist ein flacher Glob an 12 Stellen, Rollenidentität ist der
Dateistem, `based-on:`-Pins sind auf `1-generic/<stem>.md@<v>` verankert, der Hermes-/Standalone-Export
baut Pfade aus `<role>.md`, die Admin-UI **weist** Rollennamen mit `/` aktiv zurück. Ein naiver Umzug
würde deshalb nicht laut scheitern, sondern **still** falsch werden (vier Scanner überspringen
verschachtelte Templates ohne Warnung) — das ist der teurere Fehler.

### Issue-Claims gegen den gemessenen Stand (Zeilen selbst geprüft, 2026-12-13)

| # | Claim aus #820 | Fundstelle heute | Befund | Status |
|---|---|---|---|---|
| 1 | Rekursive Discovery als **einzige** Quelle (`iter_role_templates`) | `scripts/lib/frontmatter.py:651` (`generic_dir.glob("*.md")`) im zentralen Gate `collect_sources` (`:623`, Doku „single central gate" `:693-694`); Helper-Name repo-weit **0 Treffer** | Kein Helper; **12 direkte Aufrufstellen in 10 Dateien** hängen am flachen Glob (Triage nannte 15 — Korrektur K1) | **fehlt** |
| 2 | Rollenidentität = Dateistem | `frontmatter.py:653` (`role = f.stem`); `config/role-defaults.yaml` ist stem-keyed | Stem-Identität ist die heutige Wahrheit und bleibt sie | **vorhanden** |
| 3 | Eindeutigkeits-Validierung über alle Domänen | `config_audit.py` kennt keinen Duplikat-Check (Kategorienliste `:554-565`, `:586-597`); `crossrefs.py` prüft nur Existenz; Duplikate werden nur für **Commands** geprüft (`scripts/consistency-check.py:49`) | Zwei `developer.md` in zwei Domänen würden von `dict`-Zuordnung still überschrieben (letzter Treffer gewinnt) | **fehlt** |
| 4 | `based-on:` mit Subpath | strikt/flach: `config_audit.py:39-41` (`_BASED_ON_RE`, kein `/`); Nicht-Match → `continue` ohne Meldung (`:406-407`), fehlende Basis → `continue` ohne Meldung (`:412-415`); subpath-fähig: `consistency/frontmatter.py:111` (`(?P<path>[^@\s]+)`), `crossrefs.py:38-41` (Stem via `Path(...).stem`), Existenzcheck aber flach (`:211`) | Zwei Regexe mit **verschiedener** Mächtigkeit; der strengere ist der blinde | **teilweise** |
| 4b | `extends:`/`patches:` mit Subpath | Pfad-Join: `agent_sync.py:1162-1169` (`agent_meta_root / AGENTS_DIR / extends`), `consistency/frontmatter.py:156-166` (`agent_meta_root/"agents"/extends`), `subagent_permissions.py:142-144` (`agent_meta_root / extends` — **ohne** `agents/`) | Subpath funktioniert in zwei von drei Lesern; der dritte löst heute schon flach ins Leere und komponiert still nicht (Korrektur K5) | **vorhanden, mit Defekt** |
| 5 | Skill-/Hermes-Export-Parität | `hermes_export.py:270`, `:338`, `:396`, `:420-427`, `:534` flache Pfade; Rollenliste kommt aus `discover_standalone_roles` (`standalone.py:39-53`, genutzt `hermes_export.py:547`) | Export kennt nur `agents/1-generic/<role>.md`; verschachtelte Rollen fielen still aus dem Skill-Pack | **fehlt** |
| 6 | Weitere Flach-Scanner | `config_audit.py:69-71,189-196,328-329` · `standalone.py:45-52,458,532` · `auto_commit.py:149` · `consistency/provider_literals.py:29` (`_SCAN_GLOBS = ("agents/1-generic/*.md",)`) · `consistency/issue_labels.py:51,113,180,211` · `consistency/project_context_injection.py:29,52,61,143` · `consistency-check.py:170-183` · `admin-server.py:2631-2637,2684` · `consistency/crossrefs.py:97,205-223` | Neun Module bauen Rollenpfade aus dem Stem | **bestätigt** |
| 7 | Offene Frage „`domain:` in `role-defaults`?" | Es gibt `group:` (21 Rollen, s. o.), ausgeliefert an die Admin-UI in `admin-server.py:2732`; zusätzlich `activation_groups:` in `config/role-defaults.yaml:2650-2680` (Triage nannte `admin-server.py` — Korrektur K2) | Ein `domain:`-Feld existiert **nicht**; `group:` ist ein UI-/Aktivierungslabel, keine Ordnerwahrheit | **teilweise, anders benannt** |
| 8 | Offene Frage „`config/domains.yaml`?" | Datei existiert nicht (`glob config/domains*`: 0 Treffer) | Kein Allowlist-Mechanismus vorhanden | **fehlt** |
| 9 | Offene Frage „`standalone/agents/<domain>/<role>.md`?" | `standalone/agents/` = 98 flache Dateien (`standalone/agents/**/*` liefert ausschließlich flache Treffer) | Ist flach; Mirroring ist kein Zwang und in diesem Slice abgelehnt (OQ-5, D8) | **entschieden (OQ-5/D8)** |

### Die vier stillen Skips (der Grund, warum „nur umziehen" nicht reicht)

Vier Consistency-Module würden verschachtelte Templates **ohne Warnung** überspringen — ein
False-Negative, das wie ein grüner Lauf aussieht:

1. `scripts/lib/consistency/provider_literals.py:29` — `_SCAN_GLOBS` enthält genau einen flachen Glob
   (Doku-Kommentar `:3`: „not recursive").
2. `scripts/lib/consistency/issue_labels.py:51,113,180,211` — Pfade werden als
   `f"{_TEMPLATE_DIR}/{role}.md"` gebaut; die Rolle kommt aus `role-defaults.yaml`, der Pfad wird
   nicht aufgelöst.
3. `scripts/lib/consistency/project_context_injection.py:29,52,61,143` — gleiche Bauform.
4. `scripts/consistency-check.py:170-183` — `collect_agent_files` globbt `agents/1-generic/*.md` und
   `agents/2-platform/*.md`.

Dazu kommen drei **laute**, aber unerwünschte Brüche bei einem echten Umzug:
`admin-server.py:2631-2635` wirft `SecurityError` für jeden Rollennamen mit `/` (Domain-Rollen wären im
Templates-Tab nicht adressierbar), `config_audit.py:328-341` würde eine verschachtelte Rolle als
`templates_without_default` gar nicht erst sehen (also auch nicht melden), und
`crossrefs.py:205-223` würde sie als `crossrefs.role-defaults-orphan` **falsch** melden.

### Blast Radius (Zahlen; Quelle je Zeile in Anhang A)

| Größe | Wert | Beleg |
|---|---|---|
| Code-/Config-Dateien mit Rollen-Discovery | 12 | Aufrufstellen-Tabelle Anhang A |
| `based-on`-Pins | 18 von 18 `agents/2-platform/*.md` | `grep -c '^based-on:'` = 18 |
| `extends`-Stellen in `agents/2-platform` | 10 | `grep`-Ergebnis Anhang A |
| Pfad-Literale `agents/1-generic/…` in Tests | Größenordnung 150 in einer Datei | `tests/test_template_slimming_equivalence.py` ab `:536` (Liste mit `paths=(...)`-Tupeln, z. B. `:1113-1124`) |
| Duplizierter `_BASED_ON_RE` im Test | 1 | `tests/test_conventions_platform_cascade.py:71-73` |
| Rollen-Zähler-Pin | 98 | `tests/test_auto_commit_authority_grants.py:39-41` + `:53` |
| Registrierte Worktrees | 26 | Triage-Messung 2026-12-13; in dieser Session **nicht** nachgemessen (kein Git-Lesezugriff in der Rolle) |

### Architektur-Lage

**Kein ADR schreibt die flache Struktur fest.** `docs/architecture/01-layer-model.md:5-15` regelt die
Override-Priorität (0 < 1 < 2 < 3), nicht die Ordnertiefe; `docs/adr/` enthält zu `agents/` nur
`0006-containment-extra-roots.md` und `0008-opencode-v2-frontmatter-provenance.md`. #820 ist damit kein
Architektur-Widerspruch, sondern eine **Design-Entscheidung**, die diese Spec mit D1–D12 trifft — und die Vorarbeit
(`context-profiles-spec.md:2599`, Q30) empfiehlt ausdrücklich „abgrenzen **mit** definiertem Pfad und
**einem** Discovery-Helper, keine weitere `glob("*.md")`-Variante". Genau das setzt diese Spec um.

### Korrekturen an der Triage

| ID | Triage-Angabe | Messung 2026-12-13 |
|---|---|---|
| K1 | „15 Consumer" | **12 direkte Aufrufstellen in 10 Dateien**: `agent_sync.py:694`, `context.py:3755`, `config.py:2086`, `agents.py:165,244`, `active_set.py:146`, `viz.py:76`, `roles.py:172`, `subagent_permissions.py:171,184`, `meta_optimizer.py:622`, `admin-server.py:2644` |
| K2 | `activation_groups` in `admin-server.py:2650-2680` | `activation_groups:` steht in `config/role-defaults.yaml:2650-2680`; `admin-server.py:2732` liefert nur `group:` |
| K3 | `test_conventions_platform_cascade.py:72` | Duplikat umfasst `:71-73` (Regex-Anweisung über drei Zeilen) |
| K4 | `config_audit.py`-Helfer `_collect_agent_files` | heißt `_collect_template_files` (`:189-196`) |
| K5 | — (nicht in der Triage) | `subagent_permissions.py:144` löst `extends` gegen `agent_meta_root` statt `agent_meta_root/"agents"` → Komposition greift heute nie; latenter Defekt, in IC-5 adressiert |
| K6 | — (nicht in der Triage) | `tests/test_auto_commit_authority_grants.py:39-41` pinnt 98 über einen flachen Glob (`:53`) → bricht bei jeder Verschiebung laut |
| K7 | „Hermes-Parität = 5 Zeilen in `hermes_export.py`" | Rollenliste kommt aus `standalone.py:39-53` (genutzt `hermes_export.py:547`); die Parität hängt an **beiden** Modulen |

## Ziel

1. **Eine Discovery-Wahrheit:** `iter_role_templates()` ist die einzige Stelle, die Rollen-Templates
   findet; jede andere Stelle konsumiert sie oder eine ihrer abgeleiteten Funktionen.
2. **Kein Consumer-Umbau:** `collect_sources()` bleibt das zentrale Gate (`frontmatter.py:693-694`) —
   die 12 Aufrufstellen laufen unverändert mit, inklusive Render, Kontext-Datei, Viz und Admin-UI.
3. **Eindeutigkeit wird laut:** ein doppelter Rollen-Stem über Domänen hinweg ist ein ERROR, kein
   stiller `dict`-Überschreib.
4. **Pin-Contract erweitert, nicht ersetzt:** `based-on: 1-generic/<domain>/<role>.md@<v>` löst auf,
   die flache Form bleibt byte-gleich gültig; ein nicht auflösbarer Pin wird gemeldet statt geschluckt.
5. **Keine stillen False-Negatives:** jeder der vier Scanner sieht verschachtelte Templates.
6. **Adressierbarkeit:** die Admin-UI kann `domain/role` lesen und schreiben; der `/`-`SecurityError`
   fällt, die Traversal-Abwehr bleibt.
7. **Null-Risiko-Migration:** dieser Slice **verschiebt keine Datei**; die Fähigkeit wird
   fixture-basiert bewiesen, die physische Neu-Clusterung ist eine eigene Spec (D10).
8. **Nachvollziehbarkeit:** ADR, Layer-Model-Doku, Conventions-Checkliste und CHANGELOG nennen
   dieselbe Struktur — es gibt genau eine beschriebene Wahrheit.

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen, Kontrakte und Dateilisten, keinen
  Produktivcode.
- **N2 — Kein neues Top-Level-Layer `3-domain/`.** Domänen sind Ordner **innerhalb** von
  `agents/1-generic`, keine vierte Ebene (`agents/` bleibt `0-external`/`1-generic`/`2-platform`).
- **N3 — Keine Domain-Nesting für `rules/`, `hooks/`, `commands`.** Deren Discovery (`rules.py:381-420`,
  `hooks.py:235-266`, `commands.py:71-86`) bleibt unverändert; ein eigener Slice, falls je gewünscht.
- **N4 — Kein Umbau von #877.** Der Subplatform-/Familien-Layer wird nicht entworfen; die Schnittstelle
  ist ausschließlich `iter_role_templates()` (IC-1) plus die Feststellung, dass Rollen-Stems global
  eindeutig bleiben.
- **N5 — Keine physische Verschiebung der 98 Templates.** Kein `git mv` auf `agents/1-generic/**` in
  diesem Slice (D10); der Blast Radius (18 Pins, ~150 Test-Literale, 26 Worktrees) wird benannt, nicht
  bewegt.
- **N6 — Keine Tiefe ≥ 2.** `se/backend/…` ist nicht Teil des Contracts; der Helper nimmt
  `max_depth` an, die Spec fixiert 1 (D1, Option e).
- **N7 — Kein `domain:`-Feld** in `config/role-defaults.yaml` und kein `domain:` im
  Template-Frontmatter (D4, Option b): der Pfad ist die einzige Quelle.
- **N8 — Kein Ordner-Mirroring im Export.** `standalone/agents/<role>.md` und
  `roles/agent-meta-<role>/` bleiben flach benannt (D8, Option c).
- **N9 — Kein Provider-Sonderpfad.** Kein `if provider == …`; die Änderungen sind
  provider-unabhängig (Provider-Agnostik ist Invariante, nicht Option).
- **N10 — Keine Semantikänderung an `extends:`/`patches:`.** Nur die Auflösung wird auf **einen**
  Resolver vereinheitlicht (IC-5); Kompositionsregeln, Merge-Reihenfolge und `patches`-Anker bleiben.
- **N11 — Kein neuer Schlüssel in `role-defaults.yaml`** und keine Änderung an `activation_groups`.
- **N12 — Keine Security-boundary-Behauptung.** Die Admin-UI-Prüfung ist eine
  Eingabe-Validierung, keine Sicherheitsgrenze gegen einen Akteur mit Dateisystemzugriff.

## Interface Contracts

Nummerierung folgt dem Ablauf: Discovery → Gate → Identität → Pins → Export → Sichtbarkeit →
Konsumenten → Allowlist. Arbeitsnamen (`RoleTemplate`, `role_path`, `load_domains`, `discovery.*`)
sind **provisional**, aber innerhalb dieser Spec konsistent; eine Umbenennung berührt genau die in
Anhang A gelisteten Stellen.

### IC-1 — Discovery-Helper `scripts/lib/discovery.py` (neu)

- **Datei:** `scripts/lib/discovery.py` **neu**, nur Standardbibliothek (`pathlib`, `re`,
  `dataclasses`, `typing`) — dadurch von `frontmatter.py`, `standalone.py`, `hermes_export.py`,
  `admin-server.py` und jedem Consistency-Modul importierbar, ohne das bestehende
  Import-Geflecht zu erweitern.
- **Typen und Signaturen:**

  ```python
  MAX_DEPTH = 1

  class DiscoveryError(RuntimeError):
      """Ein Rollen-Verzeichnis ist nicht lesbar oder strukturell ungültig."""

  @dataclass(frozen=True)
  class RoleTemplate:
      path: Path          # absolut, aufgelöst (kein Symlink)
      role: str           # Dateistem = Rollenidentität
      domain: str | None  # None = direkt unter 1-generic
      rel_source: str     # "agents/1-generic/<domain?>/<role>.md"

  def iter_role_templates(agent_meta_root: Path, *, max_depth: int = MAX_DEPTH,
                          include_reserved: bool = False) -> Iterator[RoleTemplate]: ...
  def role_path(agent_meta_root: Path, role_id: str) -> Path | None: ...
  def validate_role_id(role_id: str) -> str: ...
  def domain_of_rel(rel_source: str) -> str | None: ...
  def find_duplicate_stems(agent_meta_root: Path) -> dict[str, tuple[RoleTemplate, ...]]: ...
  def load_domains(agent_meta_root: Path) -> frozenset[str]: ...
  ```

- **Depth-Verhalten (entschieden 2026-12-14, OQ-3):** `max_depth=0` liest ausschließlich
  `agents/1-generic/*.md`; `max_depth=1` zusätzlich genau **eine** Ebene `agents/1-generic/<domain>/*.md`.
  **Contract-Wert ist `MAX_DEPTH = 1`; Tiefe 2 ist nicht Teil des Contracts.** Der ausgelieferte Helper
  akzeptiert zwar `max_depth=2` und wirft nur für `max_depth < 0` ein `ValueError`; kein
  Produktionsaufrufer nutzt das — `collect_sources` übergibt `MAX_DEPTH` (`frontmatter.py:663`). Eine
  Datei unterhalb einer Domäne (`<domain>/<sub>/<role>.md`) wird bei `max_depth=1` **nicht** als Rolle
  gelesen; sie wird als Validierungsfehler (**ERROR**) gemeldet, nicht als `ValueError`:
  `find_depth_violations()` speist `discovery.unknown-domain-folder`
  (`consistency/discovery.py:173-176`). Die Abweichung zwischen dieser Spec-Formulierung und dem
  Helper-Verhalten ist als **R11** in `docs/adr/0009-domain-subfolders.md` festgehalten; der Contract
  (`MAX_DEPTH = 1`) ist davon unberührt.
- **Namensregeln:** Rollendateien müssen `*.md` sein und dürfen nicht mit `_` beginnen
  (`include_reserved=False` überspringt `_README.md`, `_reference-agent.md`,
  `_wf-orchestrator-reference.md`). Domänenordner müssen `^[a-z][a-z0-9-]*$` erfüllen; Ordner, die mit
  `.` beginnen (`.git`, `.ipynb_checkpoints`) oder `__pycache__` heißen, werden übersprungen. Andere
  Endungen als `.md` werden ignoriert.
- **Symlinks:** `Path.is_symlink()` → Eintrag wird übersprungen und über die optionale
  `SyncLog`-Schnittstelle genau einmal pro Pfad als Warnung gemeldet (kein Doppelzählen, Muster
  `log.seen_collisions` `frontmatter.py:669-670`). Damit kann eine Domain nicht über einen Symlink aus
  dem Repo herauszeigen.
- **Duplikate:** `iter_role_templates` liefert Duplikate **vollständig** (kein Dedupe) und sortiert
  deterministisch: erst `domain is None`, dann `rel_source` lexikografisch. `find_duplicate_stems`
  gruppiert sie; die Bewertung passiert in IC-3, nicht im Helper.
- **Fehlerpfad:** nicht lesbares Verzeichnis (`OSError` aus `iterdir`) → `DiscoveryError` mit Pfad und
  Ursache. **Keine** leere Rückgabe — ein unlesbares Verzeichnis darf nicht wie „keine Rollen" aussehen.
  Ein fehlendes `agents/1-generic` bleibt wie heute „leer" (Projekt-Modus ohne Framework,
  `providers.py:80-83` prüft dasselbe Verzeichnis).
- **`role_path`:** akzeptiert `role` und `domain/role`; Auflösungsreihenfolge flach → Domain; gibt
  `None` zurück, wenn nichts existiert. Syntaktisch ungültige IDs wirft `ValueError`
  (Grundlage für IC-7).
- **`validate_role_id`:** `^(?:[a-z][a-z0-9-]*/)?[a-z][a-z0-9-]*$`; alles andere (`..`, `/`-Präfix,
  Backslash, Großbuchstaben, Leerzeichen) → `ValueError`. Bewusst strenger als „nur keine Slashes":
  die Regel ist damit eine Allowlist, keine Blocklist.

### IC-2 — Verankerung im zentralen Gate `collect_sources()`

- **Datei:** `scripts/lib/frontmatter.py`, `collect_sources` (`:623-727`), Schritt 1 (`:648-654`).
- **Kontrakt:** Schritt 1 wird zu

  ```python
  templates: list[RoleTemplate] = sorted(
      iter_role_templates(agent_meta_root, max_depth=MAX_DEPTH),
      key=lambda t: (t.domain is not None, t.rel_source),
  )
  for tpl in templates:
      if tpl.role in WRAPPER_TEMPLATES:      # provider-expert bleibt base-only (:58)
          continue
      overrides.setdefault(tpl.role, tpl.path)
  ```

  `setdefault` statt Zuweisung: bei einem Duplikat gewinnt die **flache** Datei, damit die Auflösung
  reproduzierbar ist, solange IC-3 den Zustand als ERROR meldet.
- **Invariante:** für den heutigen flachen Baum ist das Ergebnis **mengengleich** zu
  `{f.stem: f for f in glob("*.md") if not f.name.startswith("_") and f.stem not in WRAPPER_TEMPLATES}`
  — 97 Rollen (von 98 Templates; `provider-expert` fällt als Wrapper heraus, AC-1). Nachweis:
  `tests/test_collect_sources_parity.py` vergleicht beide Mengen auf dem
  echten Repo **und** auf einem Fixture-Baum.
- **Consumer-Vertrag:** die 12 Aufrufstellen (Anhang A) bleiben **unverändert**; kein Consumer baut
  weiterhin eigene Rollenpfade. Für Stellen, die bisher `agent_meta_root/"agents"/"1-generic"/f"{role}.md"`
  gebaut haben, gilt IC-6/IC-8.
- **Fehlerpfad:** `DiscoveryError` propagiert. `agent_sync.py:694` fängt nichts — ein unlesbares
  Verzeichnis bricht den Sync ab (gewollt: fail-closed). `admin-server.py:2648-2651` behält sein
  `except Exception` (Fallback auf den flachen Kandidaten) unverändert.

### IC-3 — Rollenidentität = Stem **plus** Eindeutigkeits-Fehler

- **Datei:** `scripts/lib/consistency/discovery.py` **neu**; Registrierung in
  `scripts/consistency-check.py` (Import-Block `:47-86`).
- **Kontrakt:** vier Checks, jede mit eigener Finding-ID:

  | Finding-ID | Severity | Bedingung | Nachricht (gekürzt) |
  |---|---|---|---|
  | `discovery.duplicate-role-stem` | **ERROR** | `find_duplicate_stems()` liefert ≥ 1 Eintrag | „role stem '<x>' exists in N locations: <rel>, <rel>" |
  | `discovery.unknown-domain-folder` | **ERROR** | Domänenordner ∉ `load_domains()`, **oder** Ordner unterhalb einer Domäne (Tiefe 2, D1) | „folder '<domain>' is not declared in config/domains.yaml" bzw. „folder '<rel>' is below a domain folder (max depth 1)" |
  | `discovery.domains-unreadable` | **ERROR** | `config/domains.yaml` fehlt oder ist kein Mapping mit `domains:`-Liste | „cannot read config/domains.yaml: <Ursache>" |
  | `discovery.domain-inventory` | INFO | immer, wenn ≥ 1 Domänenordner existiert | „1 finding per domain: '<domain>': N roles" |

- **Exit-Code-Vertrag:** `sync.py --validate` führt die Consistency-Checks aus
  (`scripts/lib/cli_commands.py:1906`) und beendet sich bei ERROR mit 1
  (`:2199`, `:2202-2203`). `consistency-check.py` bleibt bei WARNING-only auf 0; `--strict` macht auch
  WARNING zu rc 1 (`consistency-check.py:425-428`).
- **Rollenidentität:** bleibt `f.stem` (`frontmatter.py:653`) — auch für Domänen-Rollen. Es gibt
  **keine** qualifizierte Identität (`knowledge/deployer` ist administrativ adressierbar, aber die
  Rolle heißt `deployer`). Konsequenz: Rollen-Stems sind global eindeutig, nicht domains-lokal.
- **Fehlerpfad:** Ein Duplikat blockiert den Sync **nicht** (der Render läuft mit der flachen
  Gewinner-Datei weiter), aber `--validate` ist rot und CI hält. Damit ist der Zustand sichtbar, ohne
  einen Editor mitten in einer Refaktorierung handlungsunfähig zu machen.

### IC-4 — `based-on:`-Subpath-Contract

- **Dateien:** `scripts/lib/config_audit.py:36-41` (Regex), `:400-430` (Auswertung),
  `tests/test_conventions_platform_cascade.py:71-73` (Duplikat auflösen).
- **Regex-Kontrakt:**

  ```python
  _BASED_ON_RE = re.compile(
      r"^1-generic/(?P<path>(?:[A-Za-z0-9_-]+/)?[A-Za-z0-9_-]+)\.md@(?P<version>[\w.\-]+)$"
  )
  ```

  `path` ist `stem` oder `domain/stem`; `version` unverändert. Der bisherige Gruppenname `stem` wird
  durch die Hilfsfunktion `_stem_of(match) = match.group("path").rsplit("/", 1)[-1]` ersetzt
  (Aufrufstelle `:408`).
- **Rückwärtskompatibilität:** alle **18** heutigen Pins (flach, `agents/2-platform/*.md:4` bzw. `:15`)
  matchen unverändert; `_stem_of` liefert denselben Stem wie heute. Nachweis: Bestandstest
  `tests/test_conventions_platform_cascade.py` bleibt grün und **importiert** die Regex künftig aus
  `config_audit` statt sie zu kopieren (K3) — damit kann sie nicht mehr auseinanderlaufen.
- **Nicht auflösbarer Subpath:** kein stilles `continue` mehr. Zwei neue Findings:
  `based-on.unresolved` (WARNING, Pin syntaktisch gültig, Ziel existiert nicht) und
  `based-on.invalid` (WARNING, Wert passt auf keine Form). Beide nennen den vollständigen Pin-Wert und
  den erwarteten Pfad. Severity WARNING, weil ein Pin kein Rollen-Defekt ist, aber sichtbar bleiben muss.
- **Zweiter Leser:** `scripts/lib/consistency/frontmatter.py:111` ist bereits subpath-tauglich
  (`[^@\s]+`); `:128-152` vergleicht Pin gegen Basisdatei. Beide Leser müssen denselben Pin als gültig
  ansehen — Nachweis über einen gemeinsamen Testfall in `tests/test_based_on_subpath.py`.
- **Fehlerpfad:** Pin ohne `@version` → `based-on.invalid`; Version mit Major-Lag → unverändert
  `frontmatter.based-on-stale` (ERROR, `consistency/frontmatter.py:146`) bzw.
  `stale_platform_overrides` (WARN, `config_audit.py:428`).

### IC-5 — `extends:`/`patches:` — Invariante plus Auflösungs-Parität

- **Dateien:** `scripts/lib/agent_sync.py:1162-1169`, `scripts/lib/subagent_permissions.py:141-150`,
  `scripts/lib/consistency/frontmatter.py:156-202`.
- **Invariante (keine Semantikänderung):** der Wert von `extends:` ist ein Pfad **relativ zu
  `agents/`** (`1-generic/<role>.md` oder `1-generic/<domain>/<role>.md`). Er wird per Pfad-Join
  aufgelöst, nicht per Stem → Subpath funktioniert ohne Änderung an `agent_sync` oder
  `consistency/frontmatter`.
- **Defekt, der im Contract geschlossen wird:** `subagent_permissions.py:144` joint gegen
  `agent_meta_root` **ohne** `agents/` und findet `1-generic/<role>.md` deshalb nie; der
  `if base_path.exists()`-Zweig (`:145`) ist toter Code, die Komposition unterbleibt still.
  Kontrakt: beide Stellen nutzen **einen** Resolver

  ```python
  def resolve_extends_path(agent_meta_root: Path, extends_value: str) -> Path:
      """agents/<extends_value>, normalisiert; ValueError bei Traversal."""
  ```

  (in `scripts/lib/discovery.py`, damit `subagent_permissions` nicht `agent_sync` importieren muss —
  `agent_sync` importiert seinerseits `subagent_permissions`-nahe Module).
- **`patches:`-Anker:** unverändert; Anker-Auflösung läuft über `base_path`
  (`consistency/frontmatter.py:171-202`) und wird durch IC-5 nur dann korrekt, wenn die Basisdatei
  gefunden wird — genau das stellt der Resolver sicher.
- **Fehlerpfad:** nicht existierende Basis → unverändert `frontmatter.extends-not-found` (ERROR);
  Traversal-Wert (`../…`) → `ValueError`/`SecurityError`, kein Dateizugriff außerhalb `agents/`.
- **Nachweis:** `tests/test_extends_nested_parity.py` **neu** — für denselben `extends`-Wert liefern
  `agent_sync` und `subagent_permissions` denselben `Path`, und beide finden eine Fixture-Basisdatei
  unter `agents/1-generic/<domain>/`.

### IC-6 — Standalone-/Hermes-Export (flache Ausgabenamen bleiben)

- **Dateien:** `scripts/lib/standalone.py:39-53,455-475,532`, `scripts/hermes_export.py:262-280,418-427,534-560`.
- **Kontrakt Discovery:** `discover_standalone_roles()` wird zu

  ```python
  return tuple(
      t.role for t in iter_role_templates(agent_meta_root)
      if not is_deprecated_template(t.path.read_text(encoding="utf-8"))
  )
  ```

  Signatur und Rückgabetyp (`tuple[str, ...]`) bleiben, damit `hermes_export.py:547` unverändert
  weiterläuft.
- **Kontrakt Pfad:** `render_standalone_agent` (`:455-458`) und `_template_source` (`:532`) ersetzen
  `agent_meta_root/"agents"/"1-generic"/f"{role}.md"` durch `role_path(agent_meta_root, role)`; ist
  das Ergebnis `None`, bleibt der heutige `FileNotFoundError`-Pfad.
- **Kontrakt Hermes:** `_role_description` (`:270`), `_skip_reason` (`:420-427`) nutzen `role_path`;
  `metadata.agent-meta.source` (`:338`) und die Kopfzeile (`:396`) nennen `rel_source`
  (also `agents/1-generic/<domain>/<role>.md`) statt eines geratenen flachen Pfads.
- **Ausgabenamen bleiben flach** (D8): `standalone/agents/<role>.md`,
  `roles/agent-meta-<role>/SKILL.md`, `roles/agent-meta-<role>/references/persona.md`,
  `manifest.yaml` mit `roles.<role>`. Kein `domain/` in einem Ausgabepfad.
- **Fehlerpfad:** `FileNotFoundError` bei fehlendem `agents/1-generic` bleibt (`:534-538`,
  `standalone.py` vergleichbar); ein Duplikat-Stem führt nicht zu doppelten Exporten, weil
  `discover_standalone_roles` über `iter_role_templates` läuft und IC-3 den Zustand als ERROR meldet —
  der Export selbst rendert dann deterministisch die flache Gewinner-Datei.

### IC-7 — Admin-UI: `domain/role` adressierbar

- **Datei:** `scripts/admin-server.py`, `template_path` (`:2621-2652`), `list_agent_templates`
  (`:2677-2687`), `write_template` (`:2736` ff.), `read_template_description` (`:2654-2675`).
- **Kontrakt:** `template_path(role_id)`:

  1. `validate_role_id(role_id)` (IC-1) — `ValueError` → `SecurityError` (HTTP 400, unverändertes
     Mapping `:4281-4358`).
  2. `role = role_id.rsplit("/", 1)[-1]`; `overrides, _ = collect_sources(...)` wie heute; Treffer
     zurückgeben.
  3. Kein Treffer → `role_path(agent_meta_root, role_id)`; `None` → heutiger flacher Kandidat
     (`:2637`) als Fallback-Objekt für „Datei anlegen".

- **Kontrakt `list_agent_templates`:** liefert IDs, flach `"developer"`, verschachtelt
  `"knowledge/knowledge-ingestor"`; zusätzlich je Eintrag `domain` (bzw. `None`). Bestehende Clients,
  die nur flache Namen kennen, funktionieren weiter, weil flache Rollen ihr ID-Format behalten.
- **Kontrakt `write_template`:** akzeptiert dieselben IDs; die Datei entsteht an `role_path` bzw. am
  flachen Kandidaten; ein Schreibziel außerhalb `agents/1-generic` bleibt `SecurityError`.
- **Fehlerpfade:** `"../etc/passwd"` → `SecurityError` (Traversal), `"a//b"` → `SecurityError`
  (Regex), `"Knowledge/role"` → `SecurityError` (Großbuchstabe), unbekannte Domäne → HTTP 400 mit
  `discovery.unknown-domain-folder`-Text, **nicht** 500. Eine unbekannte Rolle bleibt wie heute
  HTTP 404 beim Schreiben.
- **Unverändert:** die Rollen-Hierarchie (`build_agent_hierarchy`, `:2689-2734`) und ihr
  `group`-Feld (`:2732`) — Domänen ersetzen `group` in der UI **nicht**.

### IC-8 — Consistency-Scanner: keine stillen False-Negatives

- **Dateien und Kontrakt (je Modul eine Zeile Verhalten, kein Umbau der Check-Logik):**

  | Datei | Änderung |
  |---|---|
  | `scripts/lib/consistency/provider_literals.py:29` | `_SCAN_GLOBS = ("agents/1-generic/*.md", "agents/1-generic/*/*.md")`; Doku-Kommentar `:3` nachziehen |
  | `scripts/lib/consistency/issue_labels.py:51,113,180,211` | `role_path()` für die Pfadauflösung; `rel_source` für Meldungen statt `f"{_TEMPLATE_DIR}/{role}.md"` |
  | `scripts/lib/consistency/project_context_injection.py:29,52,61,143` | dito; die Artefakt-Liste (`:143`) läuft über `iter_role_templates` |
  | `scripts/consistency-check.py:170-183` | `collect_agent_files` = `iter_role_templates` (1-generic) + flacher 2-platform-Glob; `only`-Filter vergleicht `rel_source` |
  | `scripts/lib/consistency/crossrefs.py:97,205-223,211` | `check_role_defaults_coverage` und `check_role_defaults_orphan` nutzen den Helper; Existenzprüfung `:211` wird `role_path(...) is not None` |
  | `scripts/lib/config_audit.py:69-71,189-196,327-341` | `_template_path_for_role` → `role_path`; `_collect_template_files` → Helper für 1-generic; `templates_without_default` iteriert `iter_role_templates` (Filter `_is_role_template`) |

- **Vertrag:** kein Modul behält eine eigene Rollen-Discovery. Durchgesetzt durch
  `tests/test_discovery_single_source.py` **neu**: es liest die in der Tabelle genannten Dateien und
  schlägt fehl, wenn dort ein Rollen-Glob (`glob("*.md")` bzw. `glob(f"{platform}-*.md")` außerhalb
  der 2-platform-Zeile) oder ein `"1-generic" / f"{role}.md"`-Pfadbau stehen bleibt.
- **Fehlerpfad:** Scanner bleiben read-only; ein nicht lesbares Verzeichnis führt über
  `DiscoveryError` zum Abbruch des Checks (`consistency-check.py` fängt keine `DiscoveryError` —
  Abbruch mit Traceback ist gewollt laut, nicht still).

### IC-9 — Allowlist `config/domains.yaml`

- **Datei:** `config/domains.yaml` **neu** (Framework-Datei, kein Projekt-Config; daher kein Eintrag in
  `config/project-config.schema.json` — Begründung in D3).
- **Format:**

  ```yaml
  # Erlaubte Domänen-Ordner unter agents/1-generic/.
  # Eine Deklaration ohne Ordner ist erlaubt (Vorbereitung), ein Ordner ohne
  # Deklaration ist ein ERROR (Tippfehler-Schutz).
  domains:
    - se
    - knowledge
  ```

- **Kontrakt:** `load_domains(agent_meta_root) -> frozenset[str]`; Datei fehlt / kein Mapping /
  `domains` keine Liste aus Strings → `DiscoveryError` (in IC-3 als `discovery.domains-unreadable`
  ERROR gemeldet). Leere Liste = es ist **kein** Domänenordner erlaubt (fail-closed).
- **Regeln:** deklariert-aber-unbenutzt = INFO (`discovery.domain-inventory`), benutzt-aber-nicht-
  deklariert = ERROR (`discovery.unknown-domain-folder`). Der Startinhalt `se`/`knowledge` entspricht
  exakt den beiden heutigen `group:`-Werten (21 Rollen) — die Deklaration sagt damit nur, welche
  Ordnernamen später zulässig sind, und prägt keine Rollen zu.
- **Fehlerpfad:** Schreibfehler/ungültige YAML → ERROR, kein stiller Fallback auf „alles erlaubt".

## Datenfluss

```
config/domains.yaml ──load_domains──┐
                                    ├─► iter_role_templates(agents/1-generic)
agents/1-generic/**/*.md ───────────┘        │
                                             │  RoleTemplate(path, role, domain, rel_source)
                                             ├─► collect_sources()  [einziges Gate]
                                             │        ├─► agent_sync → .claude/.gemini/.opencode/agents/<role>.md
                                             │        ├─► context.py → CLAUDE.md/AGENTS.md-Rollentabelle
                                             │        ├─► active_set / roles / pipelines → Aktivierung
                                             │        ├─► viz / meta_optimizer → Anzeige/Optimierung
                                             │        └─► subagent_permissions → A2A-Freigaben
                                             ├─► standalone.discover_standalone_roles → standalone/agents/<role>.md
                                             │        └─► hermes_export → roles/agent-meta-<role>/…
                                             ├─► config_audit (templates_without_default, stale_platform_overrides)
                                             ├─► consistency/* (provider_literals, issue_labels, crossrefs, …)
                                             └─► admin-server (list/template_path/write_template)
```

| Stufe | Eingang | Transformation | Ausgang | Fehlerpfad |
|---|---|---|---|---|
| 1 Config | `config/domains.yaml` | `load_domains` | `frozenset[str]` | `DiscoveryError` → `discovery.domains-unreadable` (ERROR) |
| 2 Discovery | `agents/1-generic` | `iter_role_templates` (Depth 0/1, `_`-Skip, Symlink-Skip) | `RoleTemplate`-Strom, deterministisch sortiert | `DiscoveryError` bei unlesbarem Ordner |
| 3 Gate | `RoleTemplate`-Strom | `collect_sources` (`setdefault`, WRAPPER-Skip, deprecated-Filter `:690-698`) | `dict[role, Path]` | propagiert |
| 4 Render | `dict[role, Path]` + Variablen | `agent_sync`/`provider_transform` | Provider-Dateien je Rolle | unverändert |
| 5 Export | Rollenliste | `standalone`/`hermes_export` | `<role>.md`, `agent-meta-<role>/` | `FileNotFoundError` (fehlendes Quellverzeichnis) |
| 6 Prüfung | Templates + Config | `config_audit`, `consistency/*` | Findings (`discovery.*`, `based-on.*`) | ERROR → rc 1 |
| 7 Sichtbarkeit | Rollenliste | `admin-server` | IDs `role` / `domain/role` | `SecurityError`/400, 404 |

## Optionen (bewertet)

### (a) Woher kommt die Gültigkeit eines Domänenordners?

| Variante | Vorteil | Nachteil |
|---|---|---|
| (a1) freie Ordnernamen, nur lexikalische Regel | null Config, kein Pflegeaufwand | Tippfehler (`knowlege/`) erzeugt still eine neue Domäne; kein Review-Anker |
| (a2) Allowlist `config/domains.yaml` | Tippfehler = ERROR; Domänen sind im Review sichtbar; Deklaration-vor-Migration möglich | eine neue Framework-Datei + Loader + Doku |
| (a3) Validierung gegen `role-defaults.yaml::group` | keine neue Datei | `group` deckt 21/98 Rollen und ist ein **Aktivierungslabel** (`activation_groups` daneben), keine Ordnersemantik; eine Domäne wie `governance` hätte kein Gegenstück; Kopplung zweier Bedeutungen |

**Gewählt: (a2).** Der Schutz gegen den einzigen realistischen Fehler (Tippfehler beim Anlegen eines
Ordners) ist die Datei wert; (a3) vermischt zwei Semantiken, die schon heute getrennt sind (`group` vs.
`activation_groups`). Konsequenz: D3 + IC-9.

### (b) `domain:`-Feld vs. Pfad als einzige Quelle

| Variante | Vorteil | Nachteil |
|---|---|---|
| (b1) Pfad ist die Quelle | eine Wahrheit, kein Drift, Ordner = Struktur | Domäne nur über den Pfad adressierbar |
| (b2) `domain:` in `role-defaults.yaml` | Domäne unabhängig vom Pfad | zwei Wahrheiten; „Rolle liegt in `se/`, Feld sagt `knowledge`" ist ein neuer Fehlerzustand, der geprüft werden müsste |

**Gewählt: (b1).** Ein Feld wäre nur dann sinnvoll, wenn Rollen **ohne** Ordner einer Domäne
zugeordnet werden sollten — genau das ist nicht das Ziel (die Struktur soll sichtbar sein).

### (c) Standalone-/Skill-Export: Ordner spiegeln?

| Variante | Vorteil | Nachteil |
|---|---|---|
| (c1) flach bleiben | 98 Bestandsdateien + `slimming-golden`-Fixtures unverändert; kein Consumer adressiert Domänen | Ausgabe spiegelt die Quelle nicht |
| (c2) spiegeln (`standalone/agents/<domain>/<role>.md`) | strukturgleich zur Quelle | jede Golden-/Sync-Paritätsdatei und jeder Skill-Pack-Konsument ändert sich; `test_standalone_export_in_sync` und 98 Dateien im Diff — ohne Gegenwert, weil kein Ausgabekonsument Domänen kennt |

**Gewählt: (c1).** Mirroring ist eine eigene, später begründbare Entscheidung (OQ-8).

### (d) Ort des Helpers

| Variante | Vorteil | Nachteil |
|---|---|---|
| (d1) in `frontmatter.py` | kein neues Modul | `frontmatter.py` ist bewusst dependency-frei und wird von Read-only-Helfern importiert (`:641`, `:642`); Path-Walking, Allowlist-Laden und `DiscoveryError` gehören nicht in den Frontmatter-Parser |
| (d2) `scripts/lib/discovery.py` **neu** | kleine, testbare Einheit; von `admin-server`, `standalone`, `hermes_export`, `consistency/*` ohne Zyklus importierbar | ein Modul mehr |

**Gewählt: (d2).** Der Zyklus-Vermeidungsgrund ist derselbe, der `config_audit_types` (Issue #478,
`config_audit.py:64-66`) hervorgebracht hat.

### (e) Tiefe

| Variante | Vorteil | Nachteil |
|---|---|---|
| (e1) genau eine Ebene | deterministisch, Stems bleiben global eindeutig und lesbar, `max_depth`-Erweiterung später möglich | `se/backend/…` geht nicht |
| (e2) beliebige Tiefe (`**`) | maximal flexibel | Stem-Kollisionen werden wahrscheinlicher, Sortierung/Determinismus aufwendiger, Admin-UI-IDs beliebig lang |

**Gewählt: (e1)** für den Contract — **OQ-3 entschieden (2026-12-14):** Tiefe 2 ist **nicht**
unterstützt (`MAX_DEPTH = 1`; ein tieferer Ordner wird nicht als Rolle gelesen und als
Validierungsfehler (ERROR) gemeldet, Mechanik in ADR 0009 R11).
(e2) ist damit abgelehnt und kein offener Punkt mehr.

### (f) Severity der Eindeutigkeits-Prüfung

| Variante | Vorteil | Nachteil |
|---|---|---|
| (f1) ERROR | CI hält; Duplikat kann nicht unbemerkt committet werden | blockiert `--validate` während einer Migration |
| (f2) WARNING | Migration bleibt bequem | genau der Zustand, den #820 verhindern will, wäre wieder still |

**Gewählt: (f1).** Der Sync-Render blockiert nicht (IC-3-Fehlerpfad), nur die Prüfung.

### (g) Physische Migration im selben Slice?

| Variante | Vorteil | Nachteil |
|---|---|---|
| (g1) mit umziehen (z. B. `knowledge`-Domäne) | End-to-End-Beweis mit echten Dateien | 7 Rollen × Pins × ~150 Test-Literale × 26 Worktrees in einem PR; kollidiert mit parallel laufender Platform-Arbeit |
| (g2) Fähigkeit jetzt, Umzug separat | Fixture-beweisbar, kein Pfad-Churn, keine Worktree-Invalidierung | #820 ist nach diesem Slice „vorbereitet", nicht „angewendet" |

**Gewählt: (g2).** D10; die Migration wird als eigene Spec mit eigenem Gate geführt (OQ-2).

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | Tiefe (Option e) — **entschieden 2026-12-14 (OQ-3)** | Genau **eine** Unterordner-Ebene `<domain>/<role>.md`; Contract-Wert ist `MAX_DEPTH = 1`, ein Ordner unterhalb einer Domäne wird nicht als Rolle gelesen und als ERROR gemeldet (Mechanik und Helper-Abweichung: ADR 0009 R11) | Deterministische Discovery; **Tiefe 2 ist nicht unterstützt** — ein Ordner unterhalb einer Domäne wird nicht gelesen und als Validierungsfehler (ERROR, IC-3) gemeldet; eine spätere Erlaubnis wäre eine neue Entscheidung mit `MAX_DEPTH`- und Regex-Änderung |
| **D2** | Rollenidentität (#820-Claim 2) | Identität bleibt der **Dateistem**, global eindeutig über alle Domänen | `knowledge/deployer` ist administrativ adressierbar, die Rolle heißt `deployer`; keine qualifizierten Rollennamen in Prompts, Configs oder Pins |
| **D3** | Gültigkeit von Domänennamen (Option a) — **entschieden 2026-12-14 (OQ-1)** | Allowlist `config/domains.yaml` startet **nicht leer**, sondern mit `se` und `knowledge` (Beleg: `config/role-defaults.yaml` trägt 14× `group: se` und 7× `group: knowledge`, zusammen 21 Rollen); unbenutzt = INFO, unbekannt = ERROR | Tippfehler-Schutz fail-closed; eine weitere Domäne ist später **ausschließlich ein Allowlist-Eintrag, keine Code-Änderung**; neue Framework-Datei ohne JSON-Schema, weil sie Framework- und nicht Projekt-Config ist (Muster `role-defaults.yaml`) |
| **D4** | Domain-Feld (Option b) | Der **Pfad** ist die einzige Domänenquelle; kein `domain:` in Frontmatter oder `role-defaults.yaml` | Kein Drift-Zustand „Pfad sagt A, Feld sagt B"; `group:` bleibt unangetastet und behält seine UI-Bedeutung |
| **D5** | Ort des Helpers (Option d) | Neues Modul `scripts/lib/discovery.py`, stdlib-only | `frontmatter.collect_sources` bleibt zentrales Gate, importiert aber nur noch; kein Zyklus zu `consistency/*` |
| **D6** | Pin-Contract (IC-4) | `_BASED_ON_RE` bekommt optionales `domain/`-Präfix; flache Form byte-gleich gültig; nicht auflösbare Pins werden `based-on.unresolved`/`based-on.invalid` (WARNING) statt still übersprungen | 18 Bestands-Pins unverändert; das Regex-Duplikat im Test wird durch einen Import ersetzt (K3) |
| **D7** | Sichtbarkeit von Verstößen (Option f) | Eindeutigkeit/Allowlist = ERROR, Inventar = INFO, Pin-Auflösung = WARNING | `--validate` rc 1 bei Duplikat; CI hält, Render blockiert nicht |
| **D8** | Export-Layout (Option c) | Flache Ausgabenamen bleiben; `rel_source` erscheint nur in Meldungen/Metadaten | 98 Standalone-Dateien + Goldens unverändert; Hermes-Skill-Pack kompatibel |
| **D9** | Admin-UI (Blockerbefund) | `domain/role` wird akzeptiert; Validierung über `validate_role_id` (Allowlist-Regex) statt „kein `/`" | Domänen-Rollen editierbar; `/`-`SecurityError` (`:2631-2635`) entfällt, Traversal-Schutz bleibt |
| **D10** | Migrationszeitpunkt (Option g) | Dieser Slice **verschiebt keine Datei**; die physische Neu-Clusterung ist eine eigene Spec mit eigenem Freigabe-Gate | Kein Pfad-Churn in 26 Worktrees, 18 Pins und ~150 Test-Literalen; #820 ist nach S1–S6 „fähig", nicht „angewendet" |
| **D11** | `extends`/`patches` (IC-5) | Semantik unverändert; **ein** Resolver für alle Leser, inkl. Behebung der `agent_meta_root`-Divergenz in `subagent_permissions.py:144` | Ein heute toter Kompositionspfad wird lebendig — als bewusste Korrektur mit eigenem Test, nicht als Nebenwirkung |
| **D12** | Layer-Grenze (N2/N3) | Domänen sind Ordner in `1-generic`; `rules/`, `hooks/`, `commands` und ein Top-Level `3-domain/` bleiben unberührt | Kein neues Layer im Modell-Dokument, keine Discovery-Änderung in drei weiteren Modulen |

## Umsetzungs-Schnitt S1–S6

Reihenfolge begründet: Discovery-Kern zuerst (alles konsumiert ihn), dann der Pin-/Audit-Contract
(der einzige Ort, an dem Rollen **außerhalb** von `collect_sources` aufgelöst werden), dann Export,
dann die Scanner (die den Kern schon voraussetzen), dann Sichtbarkeit, zuletzt Doku. S2–S5 setzen S1
voraus; jede Scheibe ist für sich reviewbar, weil ihre Tests ohne die Folgescheiben laufen.

**Gesamt: XL — 37 handgeschriebene Dateien** (6+6+6+8+4+7), davon 4 neue Produktiv-/Config-/ADR-Dateien
(`discovery.py`, `config/domains.yaml`, `consistency/discovery.py`, `docs/adr/0009-…`) und 8 neue
Testdateien. **0 generierte Artefakte, 0 verschobene Templates.**

### S1 (M, 6 Dateien) — Discovery-Kern und Allowlist

1. `scripts/lib/discovery.py` **neu** — IC-1, IC-9 (`RoleTemplate`, `iter_role_templates`,
   `role_path`, `validate_role_id`, `domain_of_rel`, `find_duplicate_stems`, `load_domains`,
   `resolve_extends_path`, `DiscoveryError`)
2. `config/domains.yaml` **neu** — IC-9 (`domains: [se, knowledge]`)
3. `scripts/lib/frontmatter.py` — IC-2 (Delegation in `collect_sources`, `setdefault`, Determinismus)
4. `tests/test_discovery_helper.py` **neu** — Depth 0/1 plus Ablehnung von Tiefe 2, `_`-Skip, Symlink-Skip, Dot-Ordner,
   `DiscoveryError`, `validate_role_id`-Matrix, Determinismus (AC-1, AC-2, AC-3)
5. `tests/test_collect_sources_parity.py` **neu** — Mengengleichheit alt/neu auf dem echten Repo und
   auf einem Fixture-Baum mit Domäne (AC-1, AC-4)
6. `tests/test_config_domains_allowlist.py` **neu** — `load_domains`-Fehlerpfade, leer = fail-closed
   (AC-13)

### S2 (M, 6 Dateien) — Pin- und Auflösungs-Contract

1. `scripts/lib/config_audit.py` — IC-4 (Regex, `_stem_of`, `based-on.unresolved`/`based-on.invalid`
   statt `continue` `:406-407`/`:412-415`)
2. `scripts/lib/subagent_permissions.py` — IC-5 (`resolve_extends_path` statt `agent_meta_root / extends`)
3. `tests/test_conventions_platform_cascade.py` — IC-4: Regex **importieren** statt duplizieren (`:71-73`)
4. `tests/test_based_on_subpath.py` **neu** — Subpath-Pin matcht/stale/unresolved, flache 18 Pins
   unverändert (AC-6, AC-7)
5. `tests/test_extends_nested_parity.py` **neu** — IC-5-Parität, Traversal-Fall (AC-8)
6. `tests/test_config_audit.py` — additiv: verschachtelte Rolle erzeugt **kein**
   `templates_without_default` (AC-12, Vorstufe zu IC-8)

### S3 (M, 6 Dateien) — Export, Standalone, Commit-Authority

1. `scripts/lib/standalone.py` — IC-6 (`discover_standalone_roles`, `render_standalone_agent`,
   `_template_source`)
2. `scripts/hermes_export.py` — IC-6 (`_role_description`, `_skip_reason`, `source`-Feld)
3. `scripts/lib/auto_commit.py` — IC-6-nah: `_template_path` (`:140-150`) → `role_path`
4. `tests/test_hermes_export.py` — additiv: Domänen-Rolle landet flach im Manifest (AC-9)
5. `tests/test_standalone_export_in_sync.py` — additiv: flache Ausgabenamen für Domänen-Rolle (AC-9)
6. `tests/test_auto_commit_authority_grants.py` — 98-Pin über den Helper ableiten statt flachem Glob
   (`:39-41`, `:53`), Zahl bleibt 98 (K6, AC-15)

### S4 (M, 8 Dateien) — Scanner und Einzigkeit

1. `scripts/lib/consistency/discovery.py` **neu** — IC-3 (vier Checks, Finding-IDs)
2. `scripts/lib/consistency/provider_literals.py` — IC-8 (`_SCAN_GLOBS`, Doku `:3`)
3. `scripts/lib/consistency/issue_labels.py` — IC-8 (Pfadauflösung)
4. `scripts/lib/consistency/project_context_injection.py` — IC-8 (Pfadauflösung, Artefaktliste)
5. `scripts/lib/consistency/crossrefs.py` — IC-8 (Coverage/Orphan über Helper, `:211`)
6. `scripts/consistency-check.py` — IC-3-Registrierung, IC-8 (`collect_agent_files`)
7. `tests/test_consistency_nested_templates.py` **neu** — jeder Scanner sieht die Fixture-Domänen-Rolle
   (AC-11), Duplikat = ERROR (AC-5), keine falschen Orphans (AC-12)
8. `tests/test_discovery_single_source.py` **neu** — Grep-Guard gegen neue Rollen-Globs (AC-14)

### S5 (M, 4 Dateien) — Admin-UI-Adressierbarkeit

1. `scripts/admin-server.py` — IC-7 (`template_path`, `list_agent_templates`, `write_template`)
2. `tests/test_admin_server.py` — additiv: Liste mit `domain/role`, PUT auf `domain/role`, vier
   Ablehnungsfälle (AC-10)
3. `tests/test_admin_templates_nested.py` **neu** — ID-Kontrakt flach vs. verschachtelt, HTTP-Codes
4. `docs/api/admin-ui-reference.md` — `help-id` für das Feld „Domain" in der Templates-Ansicht

### S6 (L, 7 Dateien) — Doku, ADR, Goldens-Nachweis

1. `docs/adr/0009-domain-subfolders.md` **neu** — D1–D12 (nächste freie Nummer nach `0008`)
2. `docs/architecture/01-layer-model.md` — Ordner-Tiefe vs. Layer-Priorität (`:5-15` ergänzen, nicht
   umschreiben)
3. `rules/2-platform/agent-meta-conventions.md` — Change-Checklist (`:38`, `:52`, `:80`, `:132`):
   „neue Rolle in einer Domäne" und „`domains.yaml` deklarieren"
4. `README.md` — Layout (`:48`), Rollen-Layout (`:107`, `:262`), Neue-Rolle-Rezept (`:790`)
5. `CHANGELOG.md` — Fähigkeit + Nicht-Migration (D10)
6. `docs/INDEX.md` — genau eine Zeile für diese Spec, `## specs (n)`-Zähler konsistent
7. `docs/guides/framework-reference.md` — Discovery als Bezugspunkt (`:4`)

**Golden-Auswirkung:** keine. `tests/fixtures/topology-golden/**`, `slimming-golden/**`,
`compact-golden/**`, `baseline-*` und `standalone/agents/**` bleiben byte-identisch, weil keine Quelle
verschoben und kein Render-Pfad geändert wird (AC-15, AC-16).

## Acceptance Criteria

Jedes AC nennt die ICs, die es beobachtet. Alle Prüfungen laufen ohne Netz, ohne Git-Schreibzugriff.

1. **AC-1 (IC-1, IC-2 — Parität auf dem Bestand):** *Given* `agents/1-generic` mit **101** flachen
   Einträgen (98 Templates + drei `_`-Dateien), *when* `iter_role_templates(root)` läuft, *then*
   liefert es **98** `RoleTemplate`-Einträge (`domain is None`, `role == f.stem`); nach dem
   WRAPPER-Skip in `collect_sources` (`provider-expert`, `frontmatter.py:62`) bleiben **97** Rollen,
   und genau diese 97 sind **mengengleich** zur Menge aus `collect_sources(root, [])`. Die Differenz
   98 → 97 ist Contract, kein Fehlbetrag: `provider-expert` ist das gemeinsame Basis-Template der fünf
   Provider-Experten und wird bewusst nicht als eigenständige Rolle instanziiert (#736). Ein weiterer
   Abgang entfällt, weil heute **0** Templates `deprecated: true` tragen (Deprecated-Filter
   `frontmatter.py:704-712`). *When* die 97 über den alten Glob-Ausdruck gebildet werden, *then* sind
   beide Mengen identisch. Gemessen 2026-12-14: **98 Templates, 97 Rollen, 0 deprecated**.
   Prüfung: `python3 -m pytest tests/test_discovery_helper.py tests/test_collect_sources_parity.py -q`.
2. **AC-2 (IC-1 — verschachteltes Template wird entdeckt):** *Given* ein Fixture-Baum mit
   `agents/1-generic/knowledge/knowledge-ingestor.md`, `agents/1-generic/_reserved/x.md` und
   `agents/1-generic/se/backend/deep.md`, *when* `iter_role_templates(root)` läuft, *then* erscheint
   `knowledge-ingestor` mit `domain == "knowledge"` und
   `rel_source == "agents/1-generic/knowledge/knowledge-ingestor.md"`, die `_`-Datei und `deep.md`
   erscheinen **nicht**; *when* `role_path(root, "knowledge/knowledge-ingestor")` aufgerufen wird,
   *then* ist das Ergebnis genau diese Datei, und `role_path(root, "knowledge/unknown")` ist `None`.
3. **AC-3 (IC-1 — Fehlerpfad statt stiller Leere):** *Given* ein Domänenordner ohne Leserecht,
   *when* `iter_role_templates` ihn betritt, *then* wird `DiscoveryError` geworfen (kein leeres
   Ergebnis); *given* ein Symlink `agents/1-generic/linked -> /tmp`, *then* wird er übersprungen und
   genau einmal gewarnt, und `validate_role_id("Knowledge/x")`, `validate_role_id("a//b")`,
   `validate_role_id("../x")` werfen `ValueError`.
4. **AC-4 (IC-2 — gerendert ohne Consumer-Umbau):** *Given* ein Fixture-Projekt mit einer Domänen-Rolle
   und einer `role-defaults`-Entry, *when* `sync.py` läuft, *then* entsteht
   `.claude/agents/<role>.md` mit Frontmatter `name`/`version` der Domänen-Rolle, die Rolle erscheint
   in der gerenderten Rollentabelle (`context.py`-Pfad) und in `viz`-Daten, **ohne** dass eine der 12
   Aufrufstellen geändert wurde. Prüfung: `tests/test_collect_sources_parity.py` (Render-Fall) +
   `python3 scripts/sync.py --check` gegen den Fixture-Baum.
5. **AC-5 (IC-3 — Duplikat schlägt fehl):** *Given* `agents/1-generic/knowledge/deployer.md` und
   `agents/1-generic/governance/deployer.md` (Domäne deklariert), *when* `sync.py --validate` läuft,
   *then* ist der Exit-Code 1, es existiert genau **ein** Finding `discovery.duplicate-role-stem` mit
   beiden `rel_source`-Pfaden, und es gibt **kein** stilles Überschreiben (die Auflösung nimmt
   dokumentiert die flache Datei, sichtbar über `collect_sources`-Test). Prüfung:
   `tests/test_consistency_nested_templates.py` + `tests/test_collect_sources_parity.py`.
6. **AC-6 (IC-4 — Subpath-Pin löst auf):** *Given* `based-on:
   "1-generic/knowledge/knowledge-ingestor.md@2.1.0"`, *when* `_BASED_ON_RE.match` + `_stem_of` laufen,
   *then* ist `path == "knowledge/knowledge-ingestor"`, `version == "2.1.0"`, `stem ==
   "knowledge-ingestor"`, und die Stale-Prüfung vergleicht gegen die Datei unter
   `agents/1-generic/knowledge/`; *when* die 18 flachen Bestands-Pins geprüft werden, *then* matchen
   alle mit **identischem** Stem/Version wie vor der Änderung.
7. **AC-7 (IC-4 — nicht auflösbarer Pin wird gemeldet):** *Given* `based-on:
   "1-generic/knowledge/gone.md@1.0.0"` ohne Datei, *then* entsteht `based-on.unresolved` (WARNING) mit
   Pin-Wert und erwartetem Pfad und **kein** stilles `continue`; *given*
   `based-on: "developer.md@1.0.0"`, *then* `based-on.invalid` (WARNING).
8. **AC-8 (IC-5 — `extends`-Parität):** *Given* `extends: "1-generic/knowledge/knowledge-ingestor.md"`
   mit existierender Basisdatei, *when* `resolve_extends_path` einmal über `agent_sync` und einmal über
   `subagent_permissions` genutzt wird, *then* ist der aufgelöste `Path` in beiden Fällen identisch und
   existiert, und die `tools:`-Komposition findet statt (heute nicht); *given* `extends: "../etc/passwd"`,
   *then* `ValueError` ohne Dateizugriff.
9. **AC-9 (IC-6 — Export bleibt flach):** *Given* eine Domänen-Rolle im Fixture-Baum, *when*
   `--render-standalone` und der Hermes-Export laufen, *then* entsteht `standalone/agents/<role>.md`
   (ohne Domänenordner), `roles/agent-meta-<role>/SKILL.md` und ein `manifest.yaml`-Eintrag
   `roles.<role>`; `metadata.agent-meta.source` nennt `agents/1-generic/<domain>/<role>.md`.
10. **AC-10 (IC-7 — Admin-UI adressiert Domänen):** *Given* der Fixture-Baum, *when*
    `list_agent_templates` läuft, *then* enthält die Liste `"knowledge/knowledge-ingestor"` **und**
    `"developer"`; *when* `PUT` auf `knowledge/knowledge-ingestor` erfolgt, *then* wird genau diese
    Datei geschrieben; *when* `"../etc/passwd"`, `"a//b"`, `"Knowledge/role"` oder ein absoluter Pfad
    gesendet werden, *then* `SecurityError` bzw. HTTP 400 und keine Datei außerhalb
    `agents/1-generic` wird berührt; *given* eine unbekannte Domäne, *then* HTTP 400, nicht 500.
11. **AC-11 (IC-8 — kein Scanner überspringt still):** *Given* ein Provider-Literal in einer
    Domänen-Rolle sowie eine Domänen-Rolle mit `{{PROJECT_CONTEXT}}` und Issue-Label-Metadaten,
    *when* `consistency-check.py` läuft, *then* meldet `provider_literals` das Literal, `issue_labels`
    und `project_context_injection` lösen die Rolle auf, und `collect_agent_files` enthält die Datei
    (Nachweis über `rel_source` in der Meldung).
12. **AC-12 (IC-8, IC-3 — keine falschen Negativ-/Positiv-Meldungen):** *Given* eine Domänen-Rolle mit
    `role-defaults`-Entry, *when* `sync.py --validate` läuft, *then* entsteht **kein**
    `templates_without_default`, **kein** `crossrefs.role-defaults-orphan` und **kein**
    `roles_without_template`; *given* eine Domänen-Rolle **ohne** Entry, *then* genau ein
    `templates_without_default` (INFO) — die Prüfung ist also scharf, nicht nur still.
13. **AC-13 (IC-9 — Allowlist fail-closed):** *Given* `config/domains.yaml` mit `domains: [se]` und
    einem Ordner `knowledge/`, *then* `discovery.unknown-domain-folder` (ERROR) mit dem Ordnernamen;
    *given* `domains: [se, knowledge]` ohne `knowledge/`-Ordner, *then* nur INFO
    (`discovery.domain-inventory`), rc 0; *given* eine fehlende Datei, *then*
    `discovery.domains-unreadable` (ERROR), rc 1.
14. **AC-14 (IC-8, IC-1 — Ein-Quellen-Guard):** *Given* der Diff von S4, *when*
    `tests/test_discovery_single_source.py` läuft, *then* enthält keine der acht in IC-8 genannten
    Dateien einen eigenen Rollen-Glob oder einen `"1-generic"/f"{role}.md"`-Pfadbau; `discovery.py` ist
    die einzige Stelle mit `glob("*.md")` für Rollen.
15. **AC-15 (alle — Bestand grün, kein Golden-Churn):** *Given* der Gesamt-Diff, *when*
    `python3 -m pytest` und `python3 scripts/sync.py --validate` laufen, *then* sind sie grün, und
    `tests/fixtures/topology-golden/**`, `slimming-golden/**`, `compact-golden/**`,
    `standalone/agents/**` und `tests/fixtures/ac01-baseline/**` sind **byte-identisch**
    (`git diff --stat` für diese Pfade leer, durch den Orchestrator zu prüfen).
16. **AC-16 (D10, N5 — Nicht-Migration belegt):** *Given* der Gesamt-Diff, *then* enthält er **keinen**
    Pfad unter `agents/1-generic/` als Rename/Delete und **keine** geänderte `based-on`-Zeile in
    `agents/2-platform/*`; ADR 0009 und `CHANGELOG.md` benennen den Blast Radius der späteren Migration
    (18 Pins, ~150 Test-Literale in `tests/test_template_slimming_equivalence.py` ab `:536`, 26
    Worktrees) und verweisen auf die separate Migrations-Spec (OQ-2).

## Offene Fragen + Risiken

### Offene Fragen — **Mensch-Entscheidung außerhalb dieses Slices**

| ID | Frage | Warum der Mensch entscheidet | Default in dieser Spec | fällig vor |
|---|---|---|---|---|
| **OQ-2 ☐ MENSCH** | **Wann und in welchem Zuschnitt findet die physische Neu-Clusterung statt?** Eigene Spec mit eigenem Freigabe-Gate (Vorschlag) oder als Teil eines späteren Sammel-PR? | Der Umzug berührt 18 Pins, ~150 Test-Literale, 26 Worktrees und parallel laufende Platform-Arbeit — Zeitpunkt und Zuschnitt sind eine Termin-/Risiko-Entscheidung. | Eigene Migrations-Spec **nach** S1–S6 (D10, Option g2) | nach S6 |

**OQ-2 — vom User bestätigt (2026-12-14):** explizites **Nicht-Ziel** dieses Slices; die physische
Migration ist nicht Teil dieser Spec (D10, N5) und wird hier nur zitiert, nie als Vorbedingung geprüft.

### Offene Fragen — entschieden am 2026-12-14 (Entscheidung des Users) bzw. fachlich mit Default beantwortet

| ID | Frage | Status / Default |
|---|---|---|
| **OQ-1 ✔ ENTSCHIEDEN (2026-12-14)** | Startinhalt von `config/domains.yaml`: `[se, knowledge]` oder leer? | **`[se, knowledge]` — die Datei startet nicht leer.** Beleg: `config/role-defaults.yaml` trägt 14× `group: se` (`:861-1196`) und 7× `group: knowledge` (`:1954-2116`), zusammen 21 Rollen. Eine später ergänzte Domäne ist ein zusätzlicher Allowlist-Eintrag, **keine Code-Änderung** (D3, IC-9). |
| **OQ-3 ✔ ENTSCHIEDEN (2026-12-14)** | Wird Tiefe 2 (`se/backend/…`) gebraucht? | **Nein — genau eine Ebene** (`agents/1-generic/<domain>/<role>.md`). Tiefe 2 ist **nicht unterstützt**: der Contract-Wert ist `MAX_DEPTH = 1`, ein Ordner unterhalb einer Domäne wird nicht als Rolle gelesen und bei Fund als Validierungsfehler (ERROR) gemeldet (Helper-Abweichung und Mechanik: ADR 0009 R11). Kein Produktionsaufrufer nutzt `max_depth > 1`; keine Rekursion über eine Ebene hinaus (D1, IC-1, IC-3). |
| **OQ-4** | `domain:` als Feld in `role-defaults.yaml` oder Frontmatter? | **entschieden: nein** (D4). Der Pfad ist die einzige Quelle; `group:` bleibt UI-Label. |
| **OQ-5** | Ordner-Mirroring in `standalone/agents/` und im Hermes-Export? | **entschieden: nein** (D8). Flache Ausgabenamen; ein Bedarf wäre eine eigene Entscheidung mit Konsumenten-Nachweis. |
| **OQ-6** | Severity für doppelte Stems: ERROR oder WARNING? | **entschieden: ERROR** (D7). Der Render blockiert nicht, nur `--validate`/CI. |
| **OQ-7** | Wie grenzt sich #877 ab? | **benannt, nicht gebaut** (N4): #877 konsumiert `iter_role_templates()` und die globale Stem-Eindeutigkeit; die Familien-/Subplatform-Schicht selbst ist eigener Spec-Teil des Blocks I-820-877. |
| **OQ-8** | Weichen `group:` und Domänenname voneinander ab (z. B. Rolle in `governance/` mit `group: se`)? | **bewusst nicht geprüft** in diesem Slice: `group` steuert Aktivierung (`active_set.py:90`, `roles.py:128`), die Domäne die Ablage. Eine Kopplungsprüfung wäre ein eigener Check, wenn die Migration Domänen einführt (Migrations-Spec). |
| **OQ-9** | Sind Domänen-Rollen über A2A-Adressen (`domain/role`) adressierbar? | **nein**: A2A nutzt Rollen-Stems (`delegation_syntax.py`), Domänen sind reine Ablage. Ein qualifizierter Rollenname wäre eine Protokolländerung, nicht Teil von #820. |

### Risiken

- **R1 — Duplikat-Stem während einer Migration:** Zwei Domänen enthalten vorübergehend denselben
  Stem; CI ist rot, aber niemand weiß, welche Datei gewinnt. Minderung: IC-3-Fehlerpfad dokumentiert
  die Auflösungsreihenfolge (flach zuerst) und AC-5 pinnt sie; die Meldung nennt beide Pfade.
- **R2 — Ein vergessener Scanner:** Neun Module bauen Rollenpfade; ein übersehenes Modul liefert ein
  False-Negative, das wie ein grüner Lauf aussieht. Minderung: IC-8-Tabelle als geschlossene Liste,
  AC-14-Grep-Guard, AC-11 pro Scanner beobachtbar.
- **R3 — 26 registrierte Worktrees:** Bei der späteren Migration (nicht hier) zeigen fremde Worktrees
  auf alte Pfade und werden ungültig. Minderung: D10 hält den Umzug aus diesem Slice; die
  Migrations-Spec muss die Worktree-Inventur vor dem `git mv` verlangen (Anhang B, R3).
- **R4 — ~150 Pfad-Literale in einem Test:** `tests/test_template_slimming_equivalence.py` ab `:536`
  listet Rollenpfade wörtlich; jede Verschiebung erzeugt einen großen, fehleranfälligen Diff.
  Minderung: in diesem Slice unberührt (D10); die Migrations-Spec entscheidet, ob die Literale auf
  Stem-IDs umgestellt werden.
- **R5 — Admin-UI-Regression:** Der `/`-`SecurityError` ist heute die einzige Validierung; eine zu
  lockere Ersatzregel öffnet Traversal. Minderung: `validate_role_id` als Allowlist (nicht Blocklist),
  vier Negativfälle in AC-10, unveränderter Schreibpfad außerhalb `agents/1-generic`.
- **R6 — `extends`-Korrektur als Nebenwirkung:** Die Behebung in `subagent_permissions.py:144` macht
  einen heute toten Kompositionspfad lebendig; Rollen mit unvollständigem `tools:` könnten plötzlich
  andere Tools sehen. Minderung: eigener Test (AC-8), ADR-Nennung in D11, Prüfung der zehn
  `extends`-Stellen im Plan (alle deklarieren `tools:` explizit in der Override-Datei).
- **R7 — Allowlist-Drift:** `config/domains.yaml` und die tatsächlichen Ordner laufen auseinander.
  Minderung: benutzt-aber-nicht-deklariert = ERROR, deklariert-aber-unbenutzt = INFO mit Inventar
  (AC-13) — der Zustand ist immer sichtbar.
- **R8 — Parallelarbeit (zweiter Doku-/Platform-Strang):** parallel laufen Änderungen an
  `rules/2-platform/**`, `agents/2-platform/**` und deren Doku/Tests. Minderung: kein Slice berührt
  diese Pfade; gemeinsame Berührungspunkte sind ausschließlich `docs/INDEX.md` und `CHANGELOG.md`
  (S6, zuletzt mergen).
- **R9 — `--validate` fail-closed in Bestandsprojekten:** Ein Projekt mit einem versehentlichen
  Unterordner (z. B. `.ipynb_checkpoints`, Editor-Backup) würde rot. Minderung: Dot-Ordner und
  `__pycache__` werden übersprungen (IC-1); alles andere ist ein echter Befund.
- **R10 — Spec-Traceability-Warnung:** Diese Spec trägt einen `spec-id`, aber (noch) keinen Plan;
  `spec_plan.py:552-566` meldet das als WARNING (nicht ERROR, `--validate` bleibt grün). Minderung:
  bewusst akzeptiert; die Warnung verschwindet mit dem Plan, der diesen Anker zitiert.

## Anhang A — Messstand (2026-12-13, in dieser Session geprüft)

| Anker | Geprüfter Inhalt |
|---|---|
| `agents/1-generic/` | 101 Einträge (98 Rollen + `_README.md`, `_reference-agent.md`, `_wf-orchestrator-reference.md`); `agents/1-generic/**/*` liefert ausschließlich flache Treffer → 0 Unterordner |
| `agents/` | `0-external/`, `1-generic/`, `2-platform/`; kein `3-project/` im Meta-Repo |
| `standalone/agents/` | 98 flache Dateien, `standalone/agents/**/*` ohne Unterordner |
| `scripts/lib/frontmatter.py:25-37,58` | `AGENTS_DIR="agents"`, `GENERIC_DIR="1-generic"`, `PLATFORM_DIR`, `PROJECT_DIR`, `EXT_SUFFIX="-ext"`, `WRAPPER_TEMPLATES={"provider-expert"}` |
| `scripts/lib/frontmatter.py:623-727`, `:648-654` | `collect_sources`, flacher `glob("*.md")`, `role = f.stem`, `_`-Skip, „single central gate" `:693-694` |
| Aufrufstellen `collect_sources(` | `agent_sync.py:694`, `subagent_permissions.py:171,184`, `context.py:3755`, `viz.py:76`, `meta_optimizer.py:622`, `config.py:2086`, `active_set.py:146`, `agents.py:165,244`, `roles.py:172`, `admin-server.py:2644` (12 in 10 Dateien) |
| `scripts/lib/config_audit.py:39-41` | `_BASED_ON_RE` = `^1-generic/(?P<stem>[A-Za-z0-9_-]+)\.md@(?P<version>[\w.\-]+)$` |
| `scripts/lib/config_audit.py:400-430`, `:406-407`, `:412-415` | Auswertung; zwei stille `continue` (Regex-Nichtmatch, fehlende Basis) |
| `scripts/lib/config_audit.py:69-71`, `:82-93`, `:189-196`, `:292`, `:327-341` | `_template_path_for_role`, `_is_role_template`, `_collect_template_files`, flacher `templates_without_default`-Glob |
| `scripts/lib/config_audit.py:554-565`, `:586-597` | Kategorien-/Severity-Matrix des Reports (kein Duplikat-Check) |
| `scripts/lib/consistency/frontmatter.py:111`, `:117-152`, `:156-166` | `_BASED_ON_RE` (`(?P<path>[^@\s]+)`) = subpath-tauglich; Stale-Prüfung; `_check_extends` mit `agent_meta_root/"agents"/extends` |
| `scripts/lib/consistency/crossrefs.py:35-41`, `:97-110`, `:205-223` | Stem-Extraktion via `Path(...).stem`; flacher Glob `:97`; Orphan-Check mit flacher Existenzprüfung `:211` |
| `scripts/lib/agent_sync.py:1162-1169` | `extends` → `agent_meta_root / AGENTS_DIR / extends` (Pfad-Join) |
| `scripts/lib/subagent_permissions.py:141-157`, `:164-184` | `extends` → `agent_meta_root / extends` (ohne `agents/`, Divergenz), `collect_sources`-Aufrufe `:171,184` |
| `scripts/lib/standalone.py:39-53`, `:455-475`, `:532` | `discover_standalone_roles` (flacher Glob), Renderpfad, `_template_source` |
| `scripts/hermes_export.py:135`, `:270`, `:338`, `:396`, `:420-427`, `:534-560` | `_SKILL_DIR="agent-meta-{role}"`, flache Quellpfade, `discover_standalone_roles` `:547`, flache Skill-Dirs `:579-581` |
| `scripts/lib/auto_commit.py:140-150`, `:173`, `:210` | `_template_path` = flacher Pfad |
| `scripts/lib/consistency/provider_literals.py:3`, `:29`, `:69-70` | `_SCAN_GLOBS=("agents/1-generic/*.md",)`, „not recursive" |
| `scripts/lib/consistency/issue_labels.py:51,113,180,211` | `_TEMPLATE_DIR="agents/1-generic"`, `f"{_TEMPLATE_DIR}/{role}.md"` |
| `scripts/lib/consistency/project_context_injection.py:29,52,61,143` | gleiche Bauform + Artefakt-Glob |
| `scripts/consistency-check.py:170-183`, `:425-428`, `:47-86` | `collect_agent_files` (flach), `--strict`, Import-Block der Checks |
| `scripts/admin-server.py:2621-2652`, `:2631-2635`, `:2677-2687`, `:2736` | `template_path` mit `/`-`SecurityError`, flacher Kandidat `:2637`, `list_agent_templates` (flacher Glob `:2684`), `write_template` |
| `scripts/admin-server.py:2732` | `group` in der Rollen-Hierarchie ausgeliefert |
| `scripts/lib/cli_commands.py:1902-1910`, `:1937-1939`, `:2199-2203` | `--validate` führt Consistency-Checks aus; `config-audit.*`-Findings; Exit 1 bei `consistency_errors` |
| `config/role-defaults.yaml:861-1196`, `:1954-2116`, `:2650-2680` | 14× `group: se`, 7× `group: knowledge`, `activation_groups:` (se/knowledge/validator/developer_tiers) |
| `agents/2-platform/*.md` | 18 `based-on`-Pins (`:4` bzw. `:15`), 10 `extends`-Stellen |
| `tests/test_conventions_platform_cascade.py:71-73` | duplizierter `_BASED_ON_RE` (identischer Text wie `config_audit.py:39-41`) |
| `tests/test_auto_commit_authority_grants.py:37-41`, `:53` | `_DEPLOYABLE` aus flachem Glob, `assert len(_DEPLOYABLE) == 98` |
| `tests/test_template_slimming_equivalence.py:536-540`, `:1113-1124` | `paths=(...)`-Tupel mit wörtlichen `agents/1-generic/<role>.md`-Pfaden |
| `docs/specs/2026-10-11-context-profiles-spec.md:212`, `:334`, `:2599` | #820-Abgrenzung; Q30-Empfehlung: definierter Pfad + **ein** Discovery-Helper, keine weitere `glob("*.md")`-Variante |
| `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90`, `:173-178`, `:234` | Block I-820-877, XL, „zuletzt, nach #832/#958" |
| `docs/plans/2026-10-06-bugfix-wave-plan.md:442`, `:444`, `:449`, `:452` | #820/#877 als Triage-Einträge; `:442` führt zusätzlich „#800 … (Domain-Folder)" — Nummer ist nicht belegt und wird hier **nicht** als Beleg verwendet |
| `docs/architecture/01-layer-model.md:5-15` | Layer-Priorität (0 < 1 < 2 < 3) — keine Aussage zur Ordnertiefe |
| `docs/adr/0001-…`–`0008-…` | 8 ADRs; keiner regelt `agents/`-Ordnertiefe; `0009` ist die nächste freie Nummer |
| `README.md:48`, `:107`, `:262`, `:790` · `rules/2-platform/agent-meta-conventions.md:15,38,52,80,132` | Stellen, die das flache Layout beschreiben |
| `config/domains.yaml` | nicht vorhanden (`glob config/domains*`: 0 Treffer) |
| `config/active-set-references.yaml:40-45` | `agents/1-generic/*.md`-Pfade mit „not allowed on purpose"-Kommentar `:46-48` |

## Anhang B — Risiko-Register

| ID | Risiko | Eintritt | Wirkung | Minderung | Restrisiko |
|---|---|---|---|---|---|
| R1 | Duplikat-Stem über Domänen | mittel (Migrationsphase) | CI rot, unklare Gewinner-Datei | AC-5, dokumentierte Auflösungsreihenfolge (IC-2/IC-3) | gering (Zustand ist laut) |
| R2 | vergessener Scanner | mittel | stilles False-Negative | IC-8-Tabelle, AC-11, AC-14 | gering |
| R3 | 26 Worktrees bei Migration | hoch (später) | ungültige Worktrees, Rebase-Schmerz | D10 (kein Umzug hier), Worktree-Inventur in der Migrations-Spec | mittel (liegt außerhalb dieses Slices) |
| R4 | ~150 Pfad-Literale im Golden-Test | hoch (später) | großer, fehleranfälliger Diff | D10; Stem-ID-Umstellung als Migrations-Entscheidung | mittel |
| R5 | Admin-UI-Traversal | gering | Schreibzugriff außerhalb `agents/` | Allowlist-Regex, vier Negativfälle (AC-10) | gering |
| R6 | `extends`-Korrektur als Nebenwirkung | gering | Rollen sehen andere Tools | AC-8, D11, Prüfung der 10 `extends`-Stellen | gering |
| R7 | Allowlist-Drift | mittel | unbekannte Ordner oder leere Deklaration | ERROR/INFO-Split (AC-13) | gering |
| R8 | Parallelarbeit zweiter Strang | mittel | Merge-Konflikt in `docs/INDEX.md`/`CHANGELOG.md` | disjunkte Dateilisten, S6 zuletzt | gering |
| R9 | Fail-closed in Bestandsprojekten | gering | `--validate` rot durch Fremdordner | Dot-Ordner/`__pycache__` übersprungen | gering |
| R10 | Traceability-Warnung ohne Plan | sicher (jetzt) | WARNING in `consistency-check` | akzeptiert; Plan zitiert den Anker | keines (WARNING-only) |
| R11 | Zwei Regexe für `based-on` (`config_audit` + `consistency/frontmatter`) | gering | unterschiedliche Gültigkeitsurteile | AC-6 prüft beide Leser mit demselben Pin; Test-Duplikat wird durch Import ersetzt | gering |

## Trace-Anker

`spec-id: SPEC-domain-subfolders-820`

Der Plan zu dieser Spec referenziert diesen Wert in seinem Trace-Anker; die physische
Neu-Clusterung der 98 Templates ist **nicht** Teil dieses Ankers, sondern einer eigenen
Migrations-Spec (OQ-2).
