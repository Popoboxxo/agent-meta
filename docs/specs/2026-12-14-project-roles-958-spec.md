# Projektlokale Rollen aus Konsumentenprojekten (#958) — Spec

> Status: APPROVED — User-Freigabe am 2026-12-17 erteilt (Gate 1). **B1 und B2 sind entschieden**
> (Abschnitt 2): **B1 = B1-a**, **B2 = B2-a**; **O8 = nein** (keine Whitelist-Filterung),
> **O9 = erwartet/dokumentiert** (kein Suppress-Mechanismus).
> `spec-id: SPEC-project-roles-958`
> Datum: 2026-12-14 · Rev. 2 (2026-12-17: Freigabe + B1-a/B2-a/O8/O9 festgehalten).
> Rev. 1 = Ersterstellung (alle `datei:zeile`-Anker gegen `main @ 1998619e` nachgelesen,
> Belegtabelle Anhang A).
> **Concept (Pflichtquelle):** `docs/concepts/2026-12-14-project-roles-958-concept.md`
> (`Status: PROPOSED`, Empfehlung (a)+(d), Entscheidungen D1–D5, offene Fragen O1–O7, Risiken R1–R9).
> **Issue:** #958 (offen) · **Phase-I-Block:** I-958 (`docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:87`, `:166-171`, User-Freigabe I-N10 `:169`).
> **Vorgänger-Spec:** `docs/specs/2026-10-11-context-profiles-spec.md` — IC-20 `:1004-1022` ist dort als
> **nicht bindender Design-Input** markiert (`:1005-1008`); verbindlich wird der Vertrag erst hier.
> **Format-Vorbild:** `docs/specs/2026-12-13-domain-subfolders-820-spec.md`.
> **Klassifikation:** **L** — 27 handgeschriebene Dateien (6+5+6+6+4), davon 3 neu
> (`scripts/lib/project_roles.py`, `scripts/lib/consistency/project_roles.py`, ADR 0010) und 6 neue
> Testdateien; **0 generierte Artefakte**, **0 Framework-Templates** geändert. Schätzung ±30 %,
> Concept-Band 19–27 (`…958-concept.md:213-226`).
> **Diese Spec enthält keinen Produktivcode** — nur Signaturen, Kontrakte, Dateilisten, ACs.

## 1. Problem / Ziel / Nicht-Ziele

### 1.1 Problem

Eine Rolle, die **genau ein** Konsumentenprojekt braucht (Beispiel: ein Auditor für einen
projektspezifischen Vertrag), kann heute nicht existieren. Der dafür vorgesehene Träger ist ein leerer
Platzhalter: `variables["PROJECT_SPECIFIC_AGENTS"] = ""` (`scripts/lib/config.py:4068-4070`, Kommentar
„placeholder for future project-specific agent table injection — Currently empty"); in den Templates
steht nur der Platzhalter (`agents/1-generic/orchestrator.md:417`), im Standalone-Export sogar als
sichtbarer Fehlsatz (`standalone/agents/orchestrator.md:238`).

Daraus folgt eine Kette von Folge-Defekten mit **einem** Ursprung — die Rolle ist der Kette unbekannt:

| Stufe | Ist-Verhalten | Beleg (gelesen 2026-12-14) |
|---|---|---|
| Rollen-Discovery | liest ausschließlich `agent_meta_root`; `project_root` kommt in `frontmatter.py` **0×** vor (Grep) | `frontmatter.py:627-714`, `:662-668` |
| Rollen-Map (`ROLE_MAP`) | Identitätsmap aus den `role-defaults`-Keys; eine unbekannte Rolle ergibt `target_filename() == None` ⇒ Datei wird nie geschrieben | `role_config.py:80-87`; `frontmatter.py:465-474`; `agent_sync.py:1089-1094` |
| Agent-Tabelle | Rolle ohne `ROLE_MAP`-Eintrag wird mit WARN übersprungen | `agents.py:270-276` |
| ActiveSet | Layer 1 ausschließlich aus `role-defaults`-Keys; Template ohne Metadaten wird verwarnt und fällt heraus | `roles.py:240-252`, `:265-272`; `active_set.py:126-134` |
| Routing | `get_routing_rules` liest die Rollen-Definitionen direkt aus `role-defaults` | `delegation_table.py:338-339` |
| Rollen-Enum | wird bei jedem Sync aus `role-defaults.yaml` regeneriert | `schema.py:1-12`, `:33-52`; `cli_commands.py:692-699` |
| `--audit-config` | Template-Auflösung kennt nur `agents/1-generic` ⇒ `severity="error"` | `config_audit.py:81-103`, `:345-362` |
| Doctor | Seed `project-role-not-generated` (WARNING) beschreibt den Zustand, `fixed-in: null` | `config/known-issues.yaml:345-363` |

**Zusätzlich verspricht die Doku das Falsche.** `commands/1-generic/add-project-role.md:13` sagt, der
Sync lege `.claude/3-project/<role>.md` „manually" an und „Sync will never overwrite it" — der Sync
liest diesen Pfad nie (F-25, `docs/specs/2026-10-11-context-profiles-spec.md:274`). Wer der Anleitung
folgt, erhält eine wirkungslose Datei.

**Warum das teuer ist.** Die drei Auswege des Nutzers sind alle schlecht: (i) die Rolle bleibt
framework-fremd und wird nie adressiert; (ii) sie wird **Extension** — per Konstruktion additiv zu
einer *bestehenden* Framework-Rolle (`extensions.py:157-196`), also keine neue Rolle; (iii) sie wandert
in `agents/1-generic/` des Frameworks und erscheint bei **allen** Konsumenten. Ein lokaler Bedarf wird
damit zu einem globalen Vertrag.

**Trace-Konflikt, der hier entschieden werden muss:** IC-20 `:1016-1017` (nicht bindend) sieht für
einen gleichen Rollennamen **Override** vor („bestehende Semantik von `agents/3-project`"); das Concept
entscheidet D3 = **ERROR**. Diese Spec folgt D3 und begründet die Abweichung in D3/Anhang B — ein
Override auf `orchestrator`/`git` würde Auto-Commit-Allowlist, Goldens und B1 unterlaufen.

### 1.2 Ziel

1. **Z1 — Deklaration im Projekt.** Template als `.meta-config/agents/<role>.md` (provider-neutral,
   Rollen-ID-Grammatik der Framework-Rollen) plus Metadaten im Key `project-roles:` in
   `.meta-config/project.yaml` (Struktur der `role-defaults`).
2. **Z2 — Ein Pfad, kein Sonderweg.** Projektrollen laufen durch **dieselbe** Kette wie Framework-Rollen:
   Discovery → Gate → Metadaten-Merge → Rendering → Provider-Ausgabe. Kein zweites Rendering.
3. **Z3 — Alle aktiven Provider.** Die Rolle erscheint für **jeden** aktiven Provider in dessen
   `agents_dir` (aktive Teilmenge der 10 gemessenen Definitionen in `config/ai-providers.yaml:3,194,212,494,737,824,899,1024,1121,1192`).
4. **Z4 — Sichtbar in der Kette.** Rollen-Validierung, `routing.rules`/`name_index`, `AGENT_TABLE`,
   `PROJECT_SPECIFIC_AGENTS`, `ActiveSet` (`sources[role] = "project"`).
5. **Z5 — Symmetrisches Entfernen.** Deklaration weg ⇒ generierte Dateien weg (Stale-Cleanup,
   Backup-first), ohne Handeingriff.
6. **Z6 — Byte-Invarianz.** Ohne `project-roles:`-Key **und** ohne Projekt-Rollen-Verzeichnis ist jede
   Ausgabe byte-identisch zu heute (Goldens, Korpus-Hash, Standalone-Export).
7. **Z7 — Laute Fehler, grüne Anzeige.** Kollision/fehlende Metadaten/fehlendes Template/Pfad-Escape
   sind ERROR; `--audit-config` kennt Projektrollen; der Doctor-Seed ist danach `fixed-in`.

### 1.3 Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen/Kontrakte, keinen Produktivcode.
- **N2 — Familien-/Kanon-Rollen sind nicht Gegenstand.** Eigener Schnitt (#877: F2 `…877-concept.md:125-127`,
  Andockpunkt `:162`, O4 `:203`); Familien-Kanon ≠ projektlokal.
- **N3 — Kein neuer Top-Level-Layer** (`3.5-family`, `2.5-subplatform`, `4-…`). Durch ADR 0009 D12
  (`docs/adr/0009-domain-subfolders.md:127-133`) ausgeschlossen; Projektrollen sind eine **Quelle**,
  keine Prioritätsstufe.
- **N4 — Keine physische Migration** von Framework-Templates und keine Änderung an
  `agents/2-platform/*.md` (18 `based-on`-Pins bleiben unberührt).
- **N5 — Keine Provider-Sonderlogik.** Kein `if provider == …`; die Provider-Ausgabe folgt ausschließlich
  `pc["agents_dir"]` und den Capability-Flags (Provider-Agnostik ist Invariante, nicht Option).
- **N6 — Kein Standalone-/Hermes-Export** von Projektrollen (`standalone.py:40-56` bleibt unverändert);
  die Admin-UI zeigt Projektrollen in v1 höchstens read-only, ohne Editor.
- **N7 — Kein Projekt-Override** einer Framework-Rolle (D3) und keine Änderung der
  Prioritäts-Tabelle vor dem B1-Fix.
- **N8 — Keine projektlokalen Composition-Basen.** `extends:` auf eine projekt-eigene Datei bleibt
  abgelehnt (D8); `discovery.resolve_extends_path` bleibt auf `agents/` beschränkt.
- **N9 — Keine Mutation des `roles:`-Enums** im getrackten Framework-Schema (D5).
- **N10 — #832 (`role-defaults`-Overlay) ist kein Vorprodukt.** Der Metadaten-Merge funktioniert ohne
  Overlay; landet #832 vorher, ist er Transport, nicht Voraussetzung.
- **N11 — Keine Security-Boundary-Behauptung.** Die Containment-Prüfung ist eine Konvention gegen
  akzidentellen Missbrauch (Muster Repo-Containment), keine Grenze gegen einen Akteur mit Dateizugriff.
- **N12 — Keine Änderung an `PROJECT_SPECIFIC_AGENTS`-Konsumenten** außer der Befüllung: der Platzhalter
  wird aus der Overrides-Map gespeist, nicht aus einer neuen Quelle.

## 2. Freigabe-Vorbedingungen B1 / B2 (Gates, keine Nebensätze)

Beide Blocker sind **Doku-/Rahmen-Fixes**, keine Implementierung — aber sie sind
**Freigabe-Vorbedingungen dieser Spec**: Solange sie offen sind, ist „wer gewinnt bei gleichem Stem?"
nicht widerspruchsfrei beantwortbar, und D3 (Kollisionsregel) hängt genau daran. Der Specifier
entscheidet sie **nicht**.

### 2.1 B1 — Prioritäts-Doku-Widerspruch — **entschieden: B1-a**

**Entscheidung (User, 2026-12-17): B1-a.** Es gilt die code-gestützte Ordnung
`0-external < 1-generic < 2-platform < 3-project`; `0-external` ist eine eigenständige Rollen-Quelle
(„added to") und **keine** Override-Stufe. Die Regel-Doku
(`rules/2-platform/agent-meta-architecture.md:9-11,25-28`) wird nachgezogen (S5-T3).

| Aspekt | Befund |
|---|---|
| Aussage A (Regel-Doku) | `0-external` = „**Höchste Priorität**"; Kette `1-generic → 2-platform → 3-project/<rolle>.md → 0-external (eigenständige Rollen)` — `rules/2-platform/agent-meta-architecture.md:9-11`, `:25-28` |
| Aussage B (Architektur-Doku) | `0-external < 1-generic < 2-platform < 3-project` — `docs/architecture/01-layer-model.md:32`; das Mermaid-Diagramm daneben zeichnet `0-external` als „**added to**" `.claude/agents/` und **nicht** als Override-Kante (`:8-15`) |
| Aussage C (Code, Rollen) | `collect_sources` löst in der Reihenfolge `1-generic` → `2-platform` → `3-project/<role>.md` (full override) auf; `0-external` wird dort **gar nicht gelesen** — `frontmatter.py:635-636`, `:655-702` |
| Aussage D (Code, Rules) | `collect_rule_sources` schreibt `0-external` **zuerst** in ein `seen`-Dict und `1/2/3` danach ⇒ `0-external` wird von allen späteren Layern **überschrieben**, hat also die **niedrigste** Priorität — `rules.py:396-446` |
| Warum B1 hier blockiert | D3 formuliert „Kollision = ERROR, kein Override". Solange zwei Ordnungen dokumentiert sind, ist die Aussage „`3-project` überschreibt `0-external`" nicht belegbar, und ein späterer Projekt-Override wäre nicht sauber abgrenzbar. |
| Belege | Concept B1 (`…958-concept.md:194`), R5 `:207` |

**Auflösungs-Optionen (zur Entscheidung durch den User, nicht durch den Specifier):**

| Option | Inhalt | Konsequenz |
|---|---|---|
| **B1-a (code-gestützte Lesart, empfohlen)** | Die Regel-Doku `rules/2-platform/agent-meta-architecture.md:9-11,25-28` wird auf die in **zwei** unabhängigen Quellen belegte Ordnung gezogen: `0-external < 1-generic < 2-platform < 3-project`, wobei `0-external` **keine Override-Stufe**, sondern eine eigenständige Rollen-Quelle („added to") ist — genau wie `frontmatter.py:636`, `rules.py:396-446` und `docs/architecture/01-layer-model.md:11,32` es zeigen. | Reine Textkorrektur in einer Datei; D3 und B2 werden belegbar; keine Code-Änderung. |
| **B1-b (Regel-Doku gewinnt)** | `0-external` erhält eine echte Override-Stufe *über* `3-project`; `collect_sources` müsste `0-external` lesen. | Widerspricht dem Mermaid-Diagramm und `rules.py`-Verhalten, erzeugt einen neuen Render-Pfad (Blast Radius 12 Aufrufstellen), widerspricht N3/D12-Geist. |
| **B1-c (vertagen)** | B1 wird als „nicht #958-relevant" erklärt. | Abgelehnt: D3 ist ohne die Ordnung nicht prüfbar, und die Kollisions-Regel ist die Kernentscheidung dieser Spec. |

**Gate-Regel (erfüllt):** Die Option ist **entschieden (B1-a)**. Umsetzung setzt die Textkorrektur in
`rules/2-platform/agent-meta-architecture.md` (S5-T3) — Nachweis ist ein Grep, der keine zweite
Prioritätsaussage mehr findet (AC-17).

### 2.2 B2 — Globale Stem-Eindeutigkeit — **entschieden: B2-a**

**Entscheidung (User, 2026-12-17): B2-a.** Die globale Stem-Eindeutigkeit (ADR 0009 D2/D7) gilt
unverändert auch für Projektrollen; ein gleicher Stem ist ERROR, kein Override (D3).

| Aspekt | Befund |
|---|---|
| Regel | Rollenidentität ist der **Dateistem**, über alle Domänen **global eindeutig**; ein doppelter Stem ist `discovery.duplicate-role-stem` (**ERROR**) — ADR 0009 D2 (`docs/adr/0009-domain-subfolders.md:52-57`), D7 (`:92-96`) |
| Konsequenz heute | jede Rollen-Quelle, die einen Framework-Stem trifft, ist unter dieser Regel per Definition ein Verstoß |
| Warum B2 hier blockiert | D3 macht daraus eine prüfbare Regel; sie braucht die **bestätigte** Rahmenregel für die **neue Quelle** |
| Belege | Concept B2 (`…958-concept.md:195`), R2 `:204`; #877 F4 (`…877-concept.md:139-144`) |

**Auflösungs-Optionen:**

| Option | Inhalt | Konsequenz |
|---|---|---|
| **B2-a (Bestätigung, empfohlen)** | Die globale Eindeutigkeit gilt unverändert auch für Projektrollen. | Der Stem bleibt die Identität in Routing, A2A-Adresse, `ROLE_MAP`, `roles:`-Enum und `sources`; Kollision = ERROR (D3), Override-Bedarf bleibt bei Extensions. |
| **B2-b (projekt-scoped)** | Die Eindeutigkeit gilt nur je Quelle (Framework vs. Projekt); ein Projekt darf einen Framework-Stem belegen. | Erzwingt Override-Semantik (D3 kippt), braucht B1 als Vorbedingung, macht `--validate`-Ergebnisse projektabhängig und den Override von `orchestrator`/`git` möglich — inklusive Auto-Commit-Allowlist (`auto_commit.py`). |

**Gate-Regel (erfüllt):** B2-a ist **entschieden**; **AC-7** ist damit formulierbar und nicht mehr
blockiert. Bei B2-b hätten IC-4, D3, AC-7 und die Options-Tabelle in Abschnitt 5(b) neu geschrieben
werden müssen.

## 3. Interface Contracts

Nummerierung folgt dem Lauf: Deklaration → Discovery → Gate → Metadaten → Aktivmenge → Ausgabe →
Cleanup → Prüfung → Doku. Arbeitsnamen (`ProjectRoleTemplate`, `load_project_roles`,
`merge_project_role_defaults`, `project_role_errors`) sind **provisional**, aber innerhalb dieser Spec
konsistent.

### IC-1 — Projekt-Rollen-Discovery: `scripts/lib/discovery.py`

- **Datei:** `scripts/lib/discovery.py` (Erweiterung; Modul bleibt stdlib-only).
- **Neue Konstanten/Typen:**

  ```python
  PROJECT_ROLES_RELPATH = ".meta-config/agents"
  PROJECT_ROLE_KEY_RE = re.compile(r"^[a-z][a-z0-9-]*$")   # kein "/", kein Domain-Prefix

  class ProjectRoleError(DiscoveryError):
      """Projekt-Rollen-Verzeichnis unlesbar oder Deklaration strukturell ungültig."""

  @dataclass(frozen=True)
  class ProjectRoleTemplate:
      path: Path          # absolut, realpath-geprüft unter project_root
      role: str           # Dateistem; MUSS dem Deklarations-Key entsprechen
      rel_source: str     # posix-relativ zu project_root, z. B. ".meta-config/agents/auditor.md"
      declared: bool      # False = Datei ohne project-roles-Eintrag

  @dataclass(frozen=True)
  class ProjectRoleIssue:
      kind: str           # "metadata-missing" | "template-missing" | "name-mismatch"
                          # | "invalid-name" | "path-escape" | "legacy-path"
      role: str | None
      detail: str         # immer beide Pfade/Beteiligten nennen
  ```

- **Signatur:**

  ```python
  def iter_project_role_templates(
      project_root: Path,
      *,
      declared: Mapping[str, Any],
      log: Any | None = None,
  ) -> tuple[list[ProjectRoleTemplate], list[ProjectRoleIssue]]:
      """Flache Projekt-Rollen-Quelle. Kein Domänen-Level (config/domains.yaml ist
      Framework-Config und gilt für Konsumenten nicht, #820 D3)."""
  ```

- **Verhalten (verbindlich):**
  1. **Fehlendes Verzeichnis** `<project_root>/.meta-config/agents/` ⇒ `([], [])` — **No-op**, kein
     Fehler (Invariante Z6/AC-1, R8: agent-meta hat dieses Verzeichnis nicht).
  2. **Scan** ist flach: `*.md` direkt im Verzeichnis; Unterordner werden ignoriert (kein
     Domänen-Level).
  3. **Ausschlüsse:** Dateien mit `_`-Präfix (Reserved-Prefix `discovery.RESERVED_PREFIX:46`) und
     `*-ext.md` (Extension-Contract, `frontmatter.EXT_SUFFIX`) sind **keine** Projektrollen.
  4. **Symlinks:** `path.is_symlink()` ⇒ Eintrag wird übersprungen und genau einmal über `log` gewarnt
     (Muster `_warn_once` `discovery.py:141-165`).
  5. **Containment:** `path.resolve()` muss unter `project_root.resolve()` liegen; sonst
     `ProjectRoleIssue(kind="path-escape")` und **kein** Template (fail-closed). Kein absoluter
     Deklarationspfad, kein `..`, kein Backslash (Muster `projectRule.source`-Pattern,
     `config/project-config.schema.json:4410`).
  6. **`template:`-Override:** deklariert ein Eintrag `template: <projekt-relativer .md-Pfad>`, wird
     dieser Pfad statt des Default-Pfads gelesen (O1-Entscheidung D7). Reihung: erst Verzeichnis-Scan,
     dann `template:`-Pfade, sortiert nach `(rel_source)` — deterministisch.
  7. **Fehlerfälle → Issues, nie stille Auslassung:**
     - Datei ohne Deklaration ⇒ `metadata-missing` (die Rolle wird **nicht** gerendert).
     - Deklaration ohne Datei ⇒ `template-missing`.
     - Datei-Frontmatter `name:` ≠ Deklarations-Key ⇒ `name-mismatch` (R7).
     - Key verletzt `PROJECT_ROLE_KEY_RE` ⇒ `invalid-name`.
     - `.claude/3-project/<role>.md` (Legacy-Pfad, `commands/1-generic/add-project-role.md:13`) wird
       **nicht** gelesen, aber wenn vorhanden als `legacy-path` (WARN) gemeldet — der Nutzer erfährt,
       dass seine Datei wirkungslos ist (Doku-Defekt F-25, O5).
- **Fehlerpfad (laut):** unlesbares Verzeichnis (`OSError` aus `iterdir`) ⇒ `ProjectRoleError` mit Pfad
  und Ursache; **keine** leere Rückgabe (ein unlesbares Verzeichnis darf nicht wie „keine Rollen"
  aussehen — Doktrin `DiscoveryError`, `discovery.py:61-66`).
- **Rückwärtskompatibilität:** neue Funktion, keine bestehende Signatur geändert;
  `iter_role_templates` bleibt unverändert (12 Aufrufstellen unberührt, R1).

### IC-2 — Zweiter Root im zentralen Gate: `scripts/lib/frontmatter.py::collect_sources`

- **Datei:** `scripts/lib/frontmatter.py:627-714`, Schritt 3b (neu) nach Schritt 3 (`:694-702`).
- **Signatur (erweitert, keyword-only, Default `None`):**

  ```python
  def collect_sources(
      agent_meta_root: Path,
      platforms: list[str],
      log: "SyncLog | None" = None,
      *,
      project_root: Path | None = None,
      project_roles: Mapping[str, Any] | None = None,
  ) -> tuple[dict[str, Path], set[str]]:
      """overrides: role → source_path.
      Priority: 1-generic < 2-platform < 3-project/<role>.md (full override);
      Projektrollen sind eine ZWEITE QUELLE, keine vierte Stufe: gleicher Stem
      wie eine Framework-Rolle = Konflikt, kein Override (D3).
      project_root=None  ⇒ byte-identisch zu heute (Invariante Z6/AC-1)."""
  ```

- **Kontrakt:**
  - `project_root is None` ⇒ der neue Block wird **übersprungen**, bevor irgendein Projekt-Pfad
    berührt wird; Rückgabe ist beweisbar identisch zu heute (Guard-Test AC-1/AC-5).
  - `project_root` gesetzt und `project_roles is None` ⇒ Metadaten werden über
    `project_roles.load_project_roles(project_root)` (IC-3) geladen.
  - Für jedes `ProjectRoleTemplate`: Stem ∈ `overrides` **oder** ∈ `known_ext_roles` ⇒
    **Kollision**: die Projektrolle wird **nicht** in die Map aufgenommen („kein Rendern der
    Projektrolle", Concept D3), `log.error("project-role", …)` mit **beiden** Pfaden, und der
    Sync-Kontext-Counter `ctx.project_role_errors` wird erhöht (IC-11). Kein `ValueError`, kein
    Abbruch mitten in der Provider-Schleife.
  - Sonst: `overrides[role] = tpl.path`; `overrides` erhält damit eine Quelle außerhalb von
    `agent_meta_root` — **alle** Konsumenten müssen pfad-relativierend arbeiten
    (`agents._source_layer`, `agent_sync._compose_role_content`, Provenance-Kommentar: IC-6).
  - **Deprecated-Filter** (`:704-712`) läuft unverändert **nach** dem Merge und gilt auch für
    Projektrollen (`deprecated: true` im Projekt-Template entfernt die Rolle wieder).
  - `known_ext_roles` bleibt unverändert (Extensions sind kein Projektrollen-Mechanismus).
- **Fehlerpfad:** `ProjectRoleError` (IC-1) propagiert ungefangen — ein unlesbares Projekt-Rollen-
  Verzeichnis bricht den Sync laut ab (fail-closed, Muster `DiscoveryError` in `collect_sources`).
- **Rückwärtskompatibilität:** `log` bleibt das dritte Positionsargument; die 12 Aufrufstellen
  (Anhang A) bleiben durch den `None`-Default unverändert. Nur `agent_sync._resolve_sync_targets`
  (`:670-699`, hat `project_root` und `config`) und `config._build_platform_variables`-Pfad setzen die
  neuen Argumente.

### IC-3 — Deklarations-Key `project-roles:` (Schema + Loader + Validierung)

- **Dateien:** `config/project-config.schema.json` (neue Root-Property + `$defs.projectRole`) und
  `scripts/lib/project_roles.py` **neu**.
- **Schema-Shape** (Root `additionalProperties: true` `:3857` wird nicht verlassen — der Key wird
  **explizit** deklariert, weil ein stillschweigend akzeptierter Key unvalidiert bliebe, Concept D5):

  ```json
  "project-roles": {
    "type": "object",
    "description": "Projektlokale Rollen (#958, IC-3): Rolle → Dispatch-Metadaten. Das Template liegt als Datei unter .meta-config/agents/<role>.md (oder auf template:).",
    "propertyNames": { "pattern": "^[a-z][a-z0-9-]*$" },
    "additionalProperties": { "$ref": "#/$defs/projectRole" }
  }

  "$defs": { "projectRole": {
    "type": "object",
    "additionalProperties": false,
    "required": ["short_desc"],
    "properties": {
      "model":           { "enum": ["nano", "fast", "balanced", "powerful", "max"] },
      "memory":          { "type": "string" },
      "permission_mode": { "type": "string" },
      "workflow_tier":   { "type": "string" },
      "description":     { "type": "string", "minLength": 1 },
      "short_desc":      { "type": "string", "minLength": 1 },
      "enabled":         { "type": "boolean", "default": true },
      "template": {
        "type": "string",
        "description": "Projekt-relativer Pfad (.md); Default .meta-config/agents/<role>.md.",
        "pattern": "^(?!/)(?!.*//)(?!.*\\\\)(?!.*(?:^|/)\\.{1,2}/).+\\.md$"
      },
      "routing":          { "type": "object" },
      "routing_patterns": { "type": "object" },
      "handoff":          { "type": "object" }
    }
  } }
  ```

  Das Pattern ist **wörtlich** das des Präzedenzfalls `projectRule.source`
  (`config/project-config.schema.json:4410`); `additionalProperties: false` im Eintrag ist ebenfalls
  Präzedenzfall-Übernahme (`:4400`). Die `$defs`/`#/$defs/…`-Form ist die des **eigenen** Schemas
  (`$defs` `:3858`, `projectRule` `:4397`, Referenz `:1048`) — die Datei deklariert zwar
  `draft-07` (`:2`), nutzt aber durchgängig `$defs`; die neue Definition folgt dieser Konvention
  und führt kein zweites Muster ein.
- **Python-Kontrakt** (`scripts/lib/project_roles.py` **neu**, stdlib + PyYAML gemäß ADR 0001):

  ```python
  PROJECT_ROLES_KEY = "project-roles"

  def load_project_roles(project_root: Path) -> dict[str, dict]:
      """Liest .meta-config/project.yaml:project-roles. Fehlt der Key oder die Datei
      ⇒ {} (No-op, Z6). Malformed YAML ⇒ SyncError (fail-closed, Muster
      config_audit.load_yaml_file(on_error="raise"))."""

  def validate_project_roles(
      declared: Mapping[str, Any], templates: Sequence[ProjectRoleTemplate],
  ) -> list[ProjectRoleIssue]:
      """Rein. Prüft Key-Grammatik, Pflichtfelder, enabled-Typ, template-Pattern und
      die 1:1-Zuordnung Deklaration↔Template (beide Richtungen = ERROR)."""
  ```

- **Zwei Validierungsorte, dokumentiert (D5):** das JSON-Schema validiert den **Block** (nur wenn
  `jsonschema` installiert ist — sonst Warnpfad, F-33); die **Rollenliste** validiert der Sync
  (`validate_project_roles`, hart). Beide prüfen dieselben Regeln, kein Widerspruch.
- **Fehlerpfade:** `project-roles` kein Mapping ⇒ `SyncError`; Rollen-Key mit `/`, Großbuchstaben oder
  Leerzeichen ⇒ `invalid-name` (ERROR); `enabled: "false"` (String) ⇒ `SyncError`;
  `template`-Wert absolut/`..`/Backslash ⇒ Schema-Pattern **und** `validate_project_roles` (ERROR).

### IC-4 — Metadaten-Merge + `ROLE_MAP`: `scripts/lib/role_config.py`

- **Datei:** `scripts/lib/role_config.py:80-87` (`build_role_map`), neue reine Funktion daneben.
- **Signaturen:**

  ```python
  class ProjectRoleCollision(RuntimeError):
      """Ein Projektrollen-Key existiert bereits in role-defaults (D3)."""

  def merge_project_role_defaults(
      framework: Mapping[str, Mapping[str, Any]],
      project: Mapping[str, Mapping[str, Any]],
  ) -> dict[str, dict]:
      """Reine Funktion. Kopie der Top-Map; Kollision wirft, statt zu überschreiben (D3).
      `enabled: false` entfernt den Eintrag NICHT hier (das ist die Aktivmengen-Frage,
      IC-5), sondern bleibt als Metadatum erhalten."""

  def build_role_map(
      agent_meta_root: Path, *, project_roles: Mapping[str, Any] | None = None,
  ) -> dict[str, str]:
      """ROLE_MAP = Identitätsmap; project_roles ergänzt die Keys (Rollen-ID == Dateiname).
      project_roles=None ⇒ exakt heutige Rückgabe."""
  ```

- **Kontrakt:** `ROLE_MAP` ist der **einzige** Ort, an dem ein Rollenname zu einem Dateinamen wird
  (`frontmatter.target_filename:465-474`). Ohne Eintrag wird eine Rolle nie geschrieben
  (`agent_sync._should_skip_role:1089-1094`) und nie in `AGENT_TABLE` gezeigt (`agents.py:270-276`) —
  deshalb ist diese Ergänzung Pflicht, nicht Komfort (Z4).
- **Fehlerpfad:** `ProjectRoleCollision` wird von `collect_sources` (IC-2) **vor** dem Rendern
  ausgelöst, so dass der Sync nicht in einen halbfertigen Zustand läuft; die Meldung nennt
  Rollen-Stem und beide Quellen.
- **Rückwärtskompatibilität:** keyword-only Parameter mit Default `None`; die Aufrufer
  (`agent_sync.py:685-692`, `agents.py:264`, `roles.py:173`, `config.py:2085`, `schema.py:20`) laufen
  unverändert, bis sie bewusst erweitert werden.

### IC-5 — Aktivmenge, `sources` und Cache: `scripts/lib/roles.py`, `scripts/lib/active_set.py`

- **Dateien:** `scripts/lib/roles.py:166-188` (`_cached_template_roles`, `resolve_template_roles`),
  `:212-274` (`resolve_active_roles`), `scripts/lib/active_set.py:103-169` (`compute_active_set`).
- **Signaturen (keyword-only erweitert):**

  ```python
  def resolve_active_roles(
      agent_meta_root: Path, config: dict, *,
      require_template: bool = True,
      template_roles: set[str] | None = None,
      warn_sink: list[str] | None = None,
      project_universe: frozenset[str] | None = None,
  ) -> list[str]: ...

  def compute_active_set(
      config: dict, agent_meta_root: Path, project_root: Path, *,
      warn_sink: list[str] | None = None,
      project_roles: Mapping[str, Any] | None = None,
  ) -> ActiveSet: ...   # project_root war bisher "reserved for Q16" (:110)
  ```

- **Kontrakt:**
  - **Layer 1** = `role-defaults`-Keys **∪** Projektrollen-Keys mit `enabled is not False`. Die
    `config["roles"]`-Whitelist filtert Framework-Rollen unverändert; Projektrollen sind bereits eine
    explizite Einzeldeklaration und werden von der Whitelist **nicht** gefiltert (Default; offene
    Frage O8).
  - **Layer 2** (`require_template`): `universe` = `resolve_template_roles(...)` **∪** Projektrollen;
    die Warnung „template without role-defaults entry" (`:268-270`) entfällt für Projektrollen (sie
    *sind* deklariert, aber nicht in `role-defaults`).
  - **`known`** in `compute_active_set` (`:128`) = `role-defaults` ∪ Projektrollen, damit
    `active-set.unknown-role` (`:139`) nicht fälschlich feuert.
  - **`sources[role] = "project"`** — der Kommentar reserviert den Wert bereits
    (`active_set.py:146-153`); die Zuweisung hat Vorrang vor dem Plattform-Test, weil eine
    Projektrolle nie eine `2-platform`-Datei ist.
  - **`producers`** (`:164-169`) nimmt Projektrollen mit `handoff.output_contract` auf — sonst würden
    `input_contracts` von Framework-Rollen, die dieses Contract konsumieren, still entfernt
    (`delegation_table.py:350-356`).
  - **Cache:** `_cached_template_roles` ist `lru_cache`-keyed auf `(agent_meta_root, platforms)`
    (`:166-174`). Der Schlüssel wird um einen **Projekt-Fingerprint** (sortierte
    `(role, template-pfad, enabled)`-Tupel) erweitert — sonst liefert ein zweiter Lauf mit anderer
    Projekt-Config im selben Prozess (Admin-Server, Tests) eine veraltete Aktivmenge (R10).
- **Fehlerpfade:** ein Projektrollen-Template, das `collect_sources` wegen Kollision verworfen hat,
  erscheint **nicht** in Layer 1 — die Kollision wird also nicht als „active role without template"
  gedoppelt (Meldungs-Hygiene; der ERROR kommt aus IC-2/IC-11).

### IC-6 — Routing, Tabelle, Layer-Label und Platzhalter

- **Dateien:** `scripts/lib/delegation_table.py:289-339`, `scripts/lib/agents.py:229-281`,
  `scripts/lib/config.py:3971-3993`, `:4059-4070`.
- **Signaturen:**

  ```python
  # delegation_table.py
  def get_routing_rules(..., *, role_defs: Mapping[str, Mapping[str, Any]] | None = None) -> dict:
      """role_defs=None ⇒ load_roles_config(agent_meta_root)["roles"] (heute, :338).
      Der Sync übergibt die gemergte Definition (IC-4) — sonst fehlen Projektrollen
      in routing.rules und name_index, obwohl sie in target_agents stehen (:349)."""

  # agents.py
  def _source_layer(source_path: Path, agent_meta_root: Path) -> str:
      """Ein Pfad außerhalb agent_meta_root (Projektrolle) liefert 'project' statt
      des heutigen Elternordners ('.meta-config', :240/:243)."""

  # config.py
  def _build_platform_variables(
      variables: dict, unmapped: list[str], config: dict, agent_meta_root: Path,
      active_set: ActiveSet | None = None, *, project_root: Path | None = None,
  ) -> None:
      """Befüllt PROJECT_SPECIFIC_AGENTS aus der Overrides-Map (:4068-4070) — heute hart ""."""
  ```

- **Kontrakt `PROJECT_SPECIFIC_AGENTS`:** Inhalt ist eine Markdown-Tabelle der Projektrollen
  (`| Rolle | Kurzbeschreibung | Datei |`) aus denselben Quellen wie `AGENT_TABLE`
  (Overrides-Map + gemergte Definition). Ohne Projektrollen bleibt der Wert **byte-gleich** `""`
  (`:4070`), damit der Korpus-Hash (`tests/test_project_context_injection_render.py:950`) unverändert
  bleibt. Der Platzhalter wird **nicht** aus einer neuen Quelle gespeist (N12/Invariante 2 des Concepts).
- **Kontrakt `AGENT_TABLE`:** Projektrollen erscheinen als Zeile mit Layer-Label `project`
  (`_source_layer`), nicht `.meta-config`. Dateiname in der Spalte `Quelle` ist der Rollen-Stem
  (`target_filename`), nicht der Projektpfad — der Tabellen-Konsument (Orchestrator-Prompt) adressiert
  Rollen, keine Pfade.
- **Kontrakt `routing.rules`/`name_index`:** Projektrollen mit `routing_patterns.keywords` erzeugen eine
  Regel; ohne Muster erscheinen sie nur in `target_agents`/`name_index` (bestehende Semantik
  `:309-313`). `addressability: excluded` funktioniert unverändert; `orchestrator` bleibt
  ausgeschlossen (`:314-315`, `:349`).
- **Fehlerpfad:** `role_defs` mit einem Key, der nicht in `target_agents` ist, ist kein Fehler
  (Definition ohne Aktivierung). Ein Projektrollen-Name, der `orchestrator` ist, ist durch IC-2
  (Kollision) bereits ausgeschlossen.

### IC-7 — Rendering, `expected_filenames` und Stale-Cleanup: `scripts/lib/agent_sync.py`

- **Dateien:** `agent_sync.py:670-699` (`_resolve_sync_targets`), `:1089-1094`
  (`_should_skip_role`), `:2177-2206` (`expected_filenames`), `:1965-2100`
  (`plan_agent_cleanup`/`_cleanup_stale_agents`).
- **Kontrakt:** Es gibt **keine neue** Cleanup-Mechanik (D4). Die Projektrolle läuft durch die
  bestehende Rollen-Schleife (`:2197-2206`), ihr Dateiname landet in `expected_filenames`
  (`:2206`). Fehlt die Deklaration im nächsten Lauf, ist der Name nicht mehr in
  `expected_filenames`, `plan_agent_cleanup` liefert den Eintrag mit Grund
  `"role removed from config"` (`:2020`), `_cleanup_stale_agents` löscht Backup-first und aktualisiert
  den Managed-Index (`:2075-2097`).
- **Kontrakt `_resolve_sync_targets`:** übergibt `project_root` und die geladenen `project_roles` an
  `collect_sources` (IC-2) und `build_role_map` (IC-4). Es ist die **einzige** Aufrufstelle mit
  Projekt-Kontext in der Agent-Pipeline.
- **Kontrakt `--dry-run`/`--check`:** beide zeigen die Löschung, ohne sie auszuführen —
  `plan_agent_cleanup` ist „PURE" (`:1973-1975`), `_check` zählt offene Aktionen
  (`cli_commands.py:2537-2545`).
- **Fehlerpfad Kollision:** Wird eine Projektrolle wegen einer Kollision nicht gerendert, ist ihr
  Dateiname nicht in `expected_filenames` und eine früher erzeugte Datei wird beim nächsten Sync als
  `"role removed from config"` aufgeräumt (kein Waisen-Artefakt, kein stiller Zustand).
- **Provider-Matrix (Z3):** die Rolle erscheint für jeden **aktiven** Provider, weil die Schleife über
  `provider_config`-Einträge läuft und `target_filename(role, role_map, ext=pc["agent_ext"])` den
  providerspezifischen Dateinamen bildet (`:1089`). Eine Teilmenge wäre ein Fehler, kein Fallback.

### IC-8 — `--audit-config`: `scripts/lib/config_audit.py`

- **Datei:** `config_audit.py:81-103` (`_template_path_for_role`), `:333-362` (`roles_without_template`).
- **Kontrakt:**
  - `_template_path_for_role(agent_meta_root, role, *, project_root=None, project_roles=None)`:
    Auflösungsreihenfolge `agents/1-generic` (über `discovery.role_path`, unverändert) →
    Projektrolle (IC-1). Ein Treffer im Projekt unterdrückt den heutigen **ERROR**
    „Role '<x>' has no generic template" (`:355-361`).
  - **Neue Kategorien** (Ersatz für den bisherigen stillen Zustand): `project_role_without_metadata`
    (ERROR, Datei ohne `project-roles`-Eintrag) und `project_role_metadata_without_template`
    (ERROR, Eintrag ohne Datei). Beide nennen **beide** Pfade.
  - `project_roles_set` (`:336`) wird um die Projektrollen erweitert, damit `:429`
    (`input_contracts`-Konsistenz) Projektrollen nicht als „nicht in `roles`" meldet.
- **Fehlerpfad:** fehlt `project_root` (Framework-Aufruf), bleibt das Verhalten **exakt** heute
  (keine neuen Kategorien, keine neuen Meldungen).
- **Exit-Vertrag:** Findings bleiben Bericht; der harte Gate ist `--validate` (IC-11) bzw. der
  `ctx.project_role_errors`-Zähler (IC-2).

### IC-9 — Doctor-Seed und Command/Doku

- **Dateien:** `config/known-issues.yaml:345-363`, `commands/1-generic/add-project-role.md:11-15`,
  `docs/guides/agent-meta-manager.md` (§8-Verweis aus F-25).
- **Kontrakt:**
  - Seed `project-role-not-generated`: `fixed-in` erhält die Release-Version des Slices; Detektor und
    `message` bleiben unverändert, damit der historische Befund nachvollziehbar bleibt. Nach der
    Umsetzung darf der Detektor **nicht mehr feuern** (AC-14).
  - `add-project-role.md`: Mode „Override" wird durch die **reale** Beschreibung ersetzt: Template unter
    `.meta-config/agents/<role>.md` **plus** `project-roles:`-Eintrag; die Zusage „Sync will never
    overwrite it" (`:13`) entfällt. Mode „Extension" bleibt unverändert der empfohlene Weg für
    *bestehende* Rollen.
  - `add-project-role.md` nennt zusätzlich den Legacy-Hinweis (`.claude/3-project/<role>.md` ohne
    `-ext` wird nicht gelesen) — das ist die Nutzer-seitige Auflösung von F-25.
- **Fehlerpfad:** keiner (Doku/Registry). Die Doku-Änderung ist **Teil der DoD** dieses Slices, nicht
  Nacharbeit (Concept R9).

### IC-10 — `extends:`/`based-on:` für Projektrollen

- **Dateien:** `scripts/lib/discovery.py:336-363` (`resolve_extends_path`),
  `scripts/lib/agent_sync.py:1162-1169` (Auflösung), `config_audit.py:36-41` (`_BASED_ON_RE`),
  `scripts/lib/consistency/frontmatter.py:111`.
- **Kontrakt:**
  - **`extends:` auf eine Framework-Rolle ist erlaubt** (`extends: "1-generic/<role>.md"` oder
    `1-generic/<domain>/<role>.md`). Der Resolver ist bereits auf `agents/` beschränkt und
    pfad-joinend; Projektrollen erben damit `tools:`/`patches:` ohne neue Semantik (O3).
  - **`extends:` auf eine projektlokale Datei ist NICHT erlaubt** (D8): `resolve_extends_path` bleibt
    unverändert; ein Projekt-Template mit `extends: ".meta-config/…"` erzeugt
    `ProjectRoleIssue(kind="template-missing")` plus Finding `project-role.project-base-unsupported`
    (ERROR) — nie eine stille Nicht-Komposition.
  - **`based-on:` in einem Projekt-Template ist NICHT erlaubt** (v1): `based-on` ist der
    Plattform-Pin-Mechanismus und setzt einen `1-generic`-Anker voraus; ein Projekt-Pin würde die
    globale Stem-Eindeutigkeit (B2) berühren. Vorkommen ⇒ Finding
    `project-role.based-on-unsupported` (ERROR). `based-on` in **Framework**-Overrides bleibt
    unberührt (18 Pins, N4).
- **Fehlerpfad:** Verstöße werden als Finding gemeldet **und** die Rolle wird nicht gerendert
  (fail-closed, kein halb komponierter Agent).

### IC-11 — Consistency-Check und Fehler-IDs: `scripts/lib/consistency/project_roles.py` (neu)

- **Dateien:** `scripts/lib/consistency/project_roles.py` **neu**, Registrierung in
  `scripts/consistency-check.py` (Import-Block `:46-90`), Ausführung über `--validate`
  (`cli_commands.py:1902-1910`, Exit-Vertrag `:2199-2203`).
- **Finding-IDs (geschlossene Liste; jede ID genau eine Bedingung):**

  | ID | Severity | Bedingung |
  |---|---|---|
  | `project-role.stem-collision` | **ERROR** | Projektrollen-Stem existiert in `agents/1-generic`/`agents/2-platform`/`agents/3-project` oder in `role-defaults` (D3, B2) |
  | `project-role.metadata-missing` | **ERROR** | Template-Datei ohne `project-roles:`-Eintrag |
  | `project-role.template-missing` | **ERROR** | `project-roles:`-Eintrag ohne Template-Datei |
  | `project-role.invalid-name` | **ERROR** | Key verletzt `^[a-z][a-z0-9-]*$` |
  | `project-role.name-mismatch` | **ERROR** | Frontmatter-`name` ≠ Deklarations-Key |
  | `project-role.path-escape` | **ERROR** | `template:`/realpath außerhalb `project_root` |
  | `project-role.based-on-unsupported` | **ERROR** | `based-on:` in einem Projekt-Template (IC-10) |
  | `project-role.project-base-unsupported` | **ERROR** | `extends:` auf eine projektlokale Datei (IC-10) |
  | `project-role.legacy-path` | **WARNING** | `.claude/3-project/<role>.md` ohne `-ext` vorhanden (wirkungslos) |
  | `project-role.inventory` | INFO | eine Zeile je Projektrolle (`role`, `rel_source`, `enabled`) |

- **Kontrakt:** Der Check liest das **Projekt-Root des Aufrufs** (`--root`-Semantik von
  `consistency-check.py`); im Framework-Repo ohne `.meta-config/agents/` liefert er **null** Findings
  (kein Rauschen, Invariante 3 des Concepts).
- **Exit-Vertrag:** `sync.py --validate` endet bei jeder ERROR-ID mit rc 1; der Render blockiert nicht
  (Muster ADR 0009 D7 `:92-96`). Zusätzlich erhöht IC-2 `ctx.project_role_errors`, so dass ein
  **normaler** Sync bei Kollision/Metadaten-Fehler ebenfalls rc 1 liefert — Präzedenzfall
  `ctx.provider_rule_errors` (#1349 AC-20, `cli_commands.py:2561-2567`).
- **Fehlerpfad:** `ProjectRoleError` (unlesbares Verzeichnis) wird **nicht** gefangen — Abbruch mit
  Traceback ist gewollt laut (Muster `consistency/discovery.py:19-22`).

## 4. Datenfluss

```
.meta-config/project.yaml ──project-roles:──┐
                                            ├─► load_project_roles ─► validate_project_roles
.meta-config/agents/*.md ───────────────────┘            │
        │                                                │ declared + templates
        └─► iter_project_role_templates(project_root) ◄──┘
                        │  (templates, issues)
                        ▼
              collect_sources(agent_meta_root, platforms, log,
                              project_root=…, project_roles=…)
                        │  overrides: role → Path (Framework ∪ Projekt, Kollision verworfen)
        ┌───────────────┼────────────────┬──────────────────┬─────────────────┐
        ▼               ▼                ▼                  ▼                 ▼
  merge_project_    ROLE_MAP         ActiveSet          Render            Prüfung
  role_defaults   (build_role_map)  (sources="project") (agent_sync)   (consistency/
        │               │                │                  │           config_audit)
        ▼               ▼                ▼                  │                 │
  routing.rules    target_filename  layer1/universe     Provider-Dateien   Findings
  name_index       AGENT_TABLE      producers           ├ .claude/agents    (ERROR→rc1)
  PROJECT_SPECIFIC_AGENTS                             ├ .gemini/agents
                                                      ├ .opencode/agents …
                                                      └ expected_filenames
                                                              │
                                                     plan_agent_cleanup
                                                              │
                                                     _cleanup_stale_agents
                                                     (Backup-first, Index)
```

| Stufe | Eingang | Transformation | Ausgang | Fehlerpfad |
|---|---|---|---|---|
| 1 Deklaration | `.meta-config/project.yaml` | `load_project_roles` | `dict[role, dict]` | fehlend ⇒ `{}` (No-op) · malformed ⇒ `SyncError` |
| 2 Discovery | `.meta-config/agents/` + `template:` | `iter_project_role_templates` | `ProjectRoleTemplate` + `ProjectRoleIssue` | unlesbar ⇒ `ProjectRoleError`; Escape ⇒ Issue (kein Template) |
| 3 Gate | Framework-Quellen + Projekt-Templates | `collect_sources` (Kollision, Deprecated-Filter) | `dict[role, Path]` | Kollision ⇒ Rolle verworfen + ERROR-Zähler |
| 4 Metadaten | `role-defaults` + `project-roles` | `merge_project_role_defaults` | gemergte Definitionen | Kollision ⇒ `ProjectRoleCollision` |
| 5 Aktivmenge | Konfig-Gates + gemergte Definitionen | `resolve_active_roles`, `compute_active_set` | `ActiveSet` (`sources`, `producers`) | unbekannte Rolle nicht mehr gemeldet |
| 6 Render | Overrides-Map + Variablen | `agent_sync` (unverändert) | Datei je aktivem Provider | Provider unbekannt ⇒ Skip (heute) |
| 7 Anzeige | Overrides + Definitionen | `agent_sync`/`config` | `PROJECT_SPECIFIC_AGENTS`, `AGENT_TABLE`, `routing.rules` | ohne Projektrollen: byte-gleich `""` |
| 8 Cleanup | `expected_filenames` | `plan_agent_cleanup`/`_cleanup_stale_agents` | Löschvorschlag/-ausführung (Backup) | Index unlesbar ⇒ Provenance-Bootstrap (heute) |
| 9 Prüfung | Projekt + Framework | `consistency/project_roles.py`, `config_audit` | Findings, rc | ERROR ⇒ rc 1 |

## 5. Optionen mit Trade-offs

### (a) Deklarationsform (Concept O1)

| Variante | Vorteil | Nachteil |
|---|---|---|
| (a1) nur Verzeichnis-Konvention, kein Key | null Config, Datei = Wahrheit | Metadaten fehlen ⇒ Rolle ist „stumm" (genau der heutige Defekt, `roles.py:268-270`); nichts validierbar |
| (a2) nur Key, Datei überall im Projekt | Config ist die einzige Wahrheit, Containment trivial | Pfad-Buchhaltung je Rolle, Dateien verstreut, kein Default |
| **(a3) Key + Verzeichnis-Default + optionaler `template:`** | Default-Pfad `.meta-config/agents/` (IC-20 `:1011`), Sonderfälle erlaubt, Schema validierbar | zwei Orte pro Rolle (Template + Eintrag) — bewusst, weil Identität ≠ Dispatch-Metadaten (R7) |

**Gewählt: (a3)** (D7). (a1) ist der Ist-Defekt, (a2) zu laut für den Regelfall.

### (b) Stem-Kollision (Concept O2) — **blockiert durch B1/B2**

| Variante | Vorteil | Nachteil |
|---|---|---|
| (b1) Projekt gewinnt (Override) | folgt der dokumentierten `3-project`-Semantik und IC-20 `:1016-1017` | erlaubt das Überschreiben von `orchestrator`/`git`, unterläuft Auto-Commit-Allowlist, Goldens und B2; widerspricht ADR 0009 D2/D7 |
| (b2) stiller Last-Writer | kein Fehlerpfad nötig | macht den Fehler unsichtbar — das Muster, das #820 beseitigt hat |
| **(b3) ERROR, kein Override** | ohne neue Prioritätsstufe formulierbar, in `--validate` prüfbar, B2 bleibt intakt | ein späterer Projekt-Override bleibt eine eigene Entscheidung |

**Gewählt: (b3)** (D3) — unter Vorbehalt der B2-Bestätigung (B2-a).

### (c) `based-on:`/`extends:` (Concept O3)

| Variante | Vorteil | Nachteil |
|---|---|---|
| (c1) alles erlaubt (Framework + projektlokal, `based-on` frei) | maximale Ausdruckskraft | projektlokale Basen brauchen einen neuen Resolver (heute bewusst auf `agents/` beschränkt, `discovery.py:336-363`); `based-on`-Pins setzen `1-generic`-Anker voraus und berühren B2 |
| **(c2) Framework-`extends` ja, projektlokale Basen nein, `based-on` nein** | null neue Auflösungs-Semantik, Komposition funktioniert für den einzigen belegten Bedarf (Tools erben) | kein „Projektrolle erbt von Projektrolle" in v1 |
| (c3) gar keine Komposition | am einfachsten | Projektrollen müssten `tools:` vollständig duplizieren — fehleranfällig |

**Gewählt: (c2)** (D8) — Erweiterung wäre ein eigener Schnitt mit eigenem Resolver-Contract.

### (d) Ort des Cleanups (Concept O4)

| Variante | Vorteil | Nachteil |
|---|---|---|
| **(d1) Sync führt aus, `--check`/`--dry-run` zeigen** | bestehender, getesteter Pfad (Backup-first, Index-first); kein zweiter Löschpfad | Löschung passiert beim Sync (gewollt) |
| (d2) nur `--check` löscht/löschen lassen | Hände weg vom Sync | der Zustand nach einem normalen Sync bliebe falsch (Waisen-Dateien, die der Orchestrator als Rollen sieht) |
| (d3) kein Cleanup | null Risiko | genau der Ursprungsdefekt in neuer Form |

**Gewählt: (d1)** (D4).

### (e) `add-project-role` reparieren oder deprecaten (Concept O5)

| Variante | Vorteil | Nachteil |
|---|---|---|
| **(e1) reparieren** | Command wird zum einzigen Ort, an dem die zweiteilige Deklaration erklärt wird; F-25 ist damit nutzerseitig geschlossen | Command muss zwei Dateien anfassen (Template + `project.yaml`), also mehr Verantwortung |
| (e2) deprecaten | weniger Code | der häufigste Einstiegspunkt (`/add-project-role`) fällt weg; Nutzer müssen die Doku selbst finden |
| (e3) unverändert lassen | null Aufwand | die falsche Override-Zusage (`:13`) bleibt wahrheitswidrig — Doku-Defekt bleibt |

**Gewählt: (e1)** (D9). (e3) ist ausgeschlossen, weil die Doku-Änderung Teil der DoD ist (Concept R9).

### (f) Interaktion mit der `roles:`-Whitelist (neu, O8)

| Variante | Vorteil | Nachteil |
|---|---|---|
| **(f1) Projektrollen sind von der Whitelist ausgenommen, `enabled: false` ist der Opt-out** | eine Deklaration ist bereits die Aktivierung; kein zweiter Ort | zwei Opt-out-Wege (`roles:`-Whitelist vs. `enabled`), muss dokumentiert werden |
| (f2) Projektrolle muss in `roles:` stehen | ein einziges Aktivierungsmodell | der `roles:`-Enum (`schema.json:86`) enthält Projektrollen nicht ⇒ Schema-Warnung für eine korrekte Deklaration (R6/F-33) und eine dritte Stelle pro Rolle |
| (f3) Projektrollen immer aktiv, kein Opt-out | einfachste Regel | keine temporäre Deaktivierung ohne Löschen |

**Gewählt: (f1)** als Default (D11) — mit O8 als offener Frage, weil sie das Aktivierungsmodell berührt.

## 6. Entscheidungen

| ID | Entscheidung | Begründung | Konsequenz |
|---|---|---|---|
| **D1** | Projektrollen sind eine **zweite Rollen-Quelle** im Projektbaum, **keine** Prioritätsstufe und kein Layer. | ADR 0009 D12 verbietet eine vierte Ebene; Extensions können keine neue Rolle darstellen (`extensions.py:157-196`); die `3-project`-Semantik bleibt wörtlich gültig. | Prioritäts-Tabelle unverändert (nach B1-Fix); Kollisionsfrage wird explizit entschieden (D3) statt implizit geerbt. |
| **D2** | **Zweiteilige Deklaration, fail-closed:** Template-Datei **und** `project-roles:`-Eintrag. Template ohne Metadaten = ERROR, Metadaten ohne Template = ERROR. | Eine Rolle ohne Metadaten ist im Routing/ActiveSet unsichtbar (`roles.py:265-272`) — Template allein genügt nicht; deckt sich mit IC-20 `:1019`. | Zwei Orte pro Rolle, dafür prüfbar; Fehler sind laut (Doktrin aus #820). |
| **D3** | **Kollision = ERROR, kein Override.** Die Projektrolle wird nicht gerendert; hard gate ist `ctx.project_role_errors` (normaler Sync) und `project-role.stem-collision` (`--validate`). | Projektrollen sind Ergänzung, nicht Ersetzung; ein Override von `orchestrator`/`git` unterläuft Auto-Commit-Allowlist und Goldens; B2 (ADR 0009 D2/D7) macht daraus eine prüfbare Regel. **Weicht bewusst von IC-20 `:1016-1017` ab** (dort „Override") — IC-20 ist nicht bindend (`:1005-1008`). | Ohne neue Prioritätsstufe formulierbar; Override-Bedarf bleibt bei Extensions; ein späterer Projekt-Override ist eine eigene Entscheidung. |
| **D4** | **Cleanup über den bestehenden Pfad** (`plan_agent_cleanup` + `_cleanup_stale_agents`), Grund `"role removed from config"`. | Backup-first und index-first existieren und sind getestet (`agent_sync.py:1965-2100`); zwei Löschpfade wären ein zweites Risiko. | `--dry-run` zeigt, `--check` meldet, Sync führt aus. |
| **D5** | **`roles:`-Enum wird nicht mutiert.** Projektrollen werden sync-seitig validiert; `project-roles` wird explizite Schema-Property (statt sich auf `additionalProperties: true` `:3857` zu verlassen). | Das Enum wird aus `role-defaults.yaml` regeneriert (`schema.py:33-52`) und beschreibt Framework-Daten; eine projektabhängige Mutation würde das getrackte Schema verändern. | Zwei Validierungsorte (Schema für den Block, Sync für die Rollenliste), dokumentiert und getestet; ohne `jsonschema` bleibt der Schema-Pfad Warnung (F-33), der Sync-Pfad hart. |
| **D6** | **Ein Rendering.** `ROLE_MAP`/`ActiveSet`/`routing` werden über **eine** Merge-Funktion gespeist (IC-4/IC-5/IC-6), nicht über einen zweiten Render-Pfad. | Ein Sonderpfad würde die Provider-Schleife, Provenance und Goldens verdoppeln; die Kette ist bereits generisch (`agent_sync.py:2197-2274`). | Projektrollen erben alle Gate-Drops und Provider-Capabilities automatisch — und deren Fehler. |
| **D7** | **Deklarationsform (a3):** Key `project-roles:` + Default-Verzeichnis `.meta-config/agents/` + optionales `template:` (projekt-relativ, Pattern `projectRule.source`); `agents/3-project/` wird nur als **Legacy** gemeldet, nicht gelesen. | IC-20 `:1011` nennt genau dieses Verzeichnis; der Key ist wegen D2 Pflicht; das Pattern ist Präzedenzfall-Übernahme (`schema.json:4410`). | Regelfall ohne Pfad-Buchhaltung, Sonderfälle erlaubt; `add-project-role.md:13` wird korrigiert (D9). |
| **D8** | **`extends:` auf Framework-Rollen ja, projektlokale Basen nein, `based-on:` in Projektrollen nein.** | `resolve_extends_path` ist bewusst auf `agents/` beschränkt (`discovery.py:336-363`); `based-on` setzt einen `1-generic`-Anker und berührt die globale Stem-Eindeutigkeit. | Tools-Komposition funktioniert ohne neue Semantik; Erweiterung = eigener Schnitt. |
| **D9** | **`add-project-role` reparieren, Doctor-Seed `fixed-in` setzen** — im selben Schnitt. | Der Command ist der dokumentierte Einstieg (`commands/1-generic/add-project-role.md`); F-25 ist ohne ihn nur halb geschlossen. | Doku/Registry sind Teil der DoD (Concept R9), nicht Nacharbeit. |
| **D10** | **Kein Export, keine UI-Editierbarkeit:** Standalone/Hermes ausgeschlossen, Admin-UI höchstens read-only. | Standalone ist Framework-Distribution (`standalone.py:40-56`); ein Editor wäre ein Schreibpfad in ein zweites Root und damit ein eigenes Containment-Thema. | `standalone/agents/**` bleibt byte-identisch (AC-1); Admin-UI-Anzeige ist eine spätere Entscheidung. |
| **D11** | **Aktivierung:** Projektrollen sind aktiv, sofern `enabled is not False`; die `roles:`-Whitelist filtert sie nicht. | Die Deklaration ist bereits die Aktivierung (D2); der `roles:`-Enum kann Projektrollen nicht enthalten (D5), eine Whitelist-Pflicht wäre also eine Schema-Warnung pro Rolle. | Ein Opt-out-Weg (`enabled: false`), dokumentiert in `add-project-role.md`; O8 bleibt zur Bestätigung offen. |
| **D12** | **Fehler-Severity:** Rahmenverstöße = ERROR und rc 1 (via `--validate` **und** `ctx.project_role_errors` im normalen Sync); Legacy-Pfad = WARNING; Inventar = INFO. | Präzedenzfälle: ADR 0009 D7 (`:92-96`) und #1349 AC-20 (`cli_commands.py:2561-2567`). | Ein Projekt mit Kollision kann nicht „grün" syncen, ohne dass der Zustand benannt ist; reine Bericht-Modi bleiben unberührt. |

## 7. Acceptance Criteria

Jedes AC nennt seine ICs. Alle Prüfungen laufen ohne Netz; Git-Schreibzugriff nur dort, wo ausdrücklich
genannt.

1. **AC-1 (IC-2 — Byte-Invarianz ohne Projektrollen):** *Given* ein Projekt **ohne**
   `project-roles:`-Key **und** ohne `.meta-config/agents/`, *when* `collect_sources(root, platforms)`
   und `collect_sources(root, platforms, project_root=p)` laufen, *then* sind beide Ergebnis-Maps
   **identisch** (gleiche Keys, gleiche Pfade), und
   `tests/test_project_context_injection_render.py` (Korpus-Hash `_GOLDEN_CORPUS_SHA256`, `:950`)
   sowie `standalone/agents/**` sind unverändert. Prüfung:
   `python3 -m pytest tests/test_collect_sources_project_root.py -q`.
2. **AC-2 (IC-1 — Discovery findet die Projektrolle):** *Given* ein Fixture-Projekt mit
   `.meta-config/agents/auditor.md`, `.meta-config/agents/_note.md`,
   `.meta-config/agents/auditor-ext.md` und `.meta-config/agents/sub/other.md`, *when*
   `iter_project_role_templates(project_root, declared={"auditor": {…}})` läuft, *then* enthält das
   Ergebnis **genau ein** Template (`role == "auditor"`, `declared is True`,
   `rel_source == ".meta-config/agents/auditor.md"`), die drei anderen Dateien erscheinen nicht, und
   die Liste ist deterministisch sortiert.
3. **AC-3 (IC-1 — No-op vs. lauter Fehler):** *Given* ein Projekt ohne `.meta-config/agents/`, *then*
   liefert die Funktion `([], [])` (kein Fehler); *given* ein Verzeichnis ohne Leserecht, *then* wird
   `ProjectRoleError` geworfen (kein leeres Ergebnis); *given* ein Symlink auf `/tmp`, *then* wird er
   übersprungen und genau einmal gewarnt.
4. **AC-4 (IC-1 — Containment):** *Given* `template: "../../etc/passwd.md"` oder ein Symlink, dessen
   `resolve()` außerhalb `project_root` liegt, *then* entsteht `ProjectRoleIssue(kind="path-escape")`
   (bzw. das Schema lehnt den Wert ab), **kein** Template wird erzeugt, und `sync.py --validate` meldet
   `project-role.path-escape` (ERROR, rc 1).
5. **AC-5 (IC-2 — Rückwärtskompatibilität der 12 Aufrufstellen):** *Given* der Gesamt-Diff, *when*
   `git grep -n "collect_sources("` läuft, *then* ist `project_root=` **nur** in
   `agent_sync._resolve_sync_targets` (und optional im `config.py`-Strict-Pfad) gesetzt; alle anderen
   Aufrufe sind unverändert, und die Parameter sind keyword-only mit Default `None`
   (Signatur-Test über `inspect.signature`).
6. **AC-6 (IC-3 — Deklarations-Shape):** *Given* ein gültiger Eintrag (`short_desc` + `model`), *then*
   validiert das Schema ohne Fehler; *given* ein unbekannter Schlüssel im Eintrag, *then* Fehler
   (`additionalProperties: false`); *given* Key `"Contract/Auditor"` oder `"Auditor"`, *then* Fehler
   (`propertyNames`-Pattern); *given* `template: "/abs/p.md"` oder `"../x.md"`, *then* Fehler;
   *given* fehlende `project.yaml`, *then* `load_project_roles` ⇒ `{}` ohne Exception.
7. **AC-7 (IC-2, IC-4, IC-11 — Kollision; `B2-a` entschieden):** *Given* `.meta-config/agents/developer.md`
   **und** `agents/1-generic/developer.md`, *when* `sync.py --validate` läuft, *then* ist der Exit-Code
   1, es existiert **genau ein** `project-role.stem-collision` mit **beiden** Pfaden, es entsteht
   **keine** `2-platform`- oder Projekt-Datei, die die Framework-Rolle ersetzt, und ein normaler Sync
   endet ebenfalls mit rc 1 (`ctx.project_role_errors > 0`).
8. **AC-8 (IC-1, IC-3 — einseitige Deklaration):** *Given* eine Datei ohne Eintrag, *then*
   `project-role.metadata-missing` (ERROR) und die Rolle wird **nicht** gerendert; *given* ein Eintrag
   ohne Datei, *then* `project-role.template-missing` (ERROR); *given* Frontmatter-`name: other`,
   *then* `project-role.name-mismatch` (ERROR). In allen drei Fällen nennt die Meldung beide Seiten.
9. **AC-9 (IC-4, IC-5 — Aktivmenge und `sources`):** *Given* eine deklarierte Projektrolle mit
   `routing.addressability: keyword`, *when* `compute_active_set(...)` läuft, *then* ist die Rolle in
   `active`, `sources[role] == "project"`, `producers[…]` enthält ihren `output_contract`, und es
   entsteht **keine** Warnung „active-set.unknown-role".
10. **AC-10 (IC-4, IC-5 — `enabled` und Whitelist):** *Given* `enabled: false`, *then* ist die Rolle
    nicht in Layer 1, aber die Deklaration bleibt gültig (kein ERROR); *given* ein Projekt mit
    `roles: [developer]`, *then* bleibt die Projektrolle aktiv (D11) und `role-defaults`-Rollen
    außerhalb der Whitelist bleiben inaktiv.
11. **AC-11 (IC-5, IC-6 — Enum und Routing-Kette):** *Given* eine deklarierte Projektrolle, *when*
    `sync.py` läuft, *then* (a) enthält das `roles:`-Enum in `config/project-config.schema.json`
    **keinen** Projektrollen-Namen (Enum byte-gleich, `update_roles_enum`), (b) erscheint die Rolle in
    `routing.rules[].agent` (bei vorhandenen Keywords) **und** in `name_index`, (c) erscheint sie in
    `AGENT_TABLE` mit Layer `project`, (d) ist `PROJECT_SPECIFIC_AGENTS` nicht leer und nennt die
    Rolle. Ohne Projektrollen bleibt (d) exakt `""`.
12. **AC-12 (IC-7 — Provider-Matrix):** *Given* zwei aktive Provider (z. B. `claude` + `opencode`),
    *when* `sync.py` läuft, *then* existiert die Projektrolle in **beiden** `agents_dir`-Verzeichnissen
    mit dem providerspezifischen Dateinamen (`agent_ext`), und **kein** Provider-Flag/`if provider`
    wurde eingeführt (Grep-Guard auf `provider ==` in den geänderten Modulen).
13. **AC-13 (IC-7 — symmetrisches Entfernen):** *Given* eine gerenderte Projektrolle, *when* Datei
    **und** Key entfernt werden und `sync.py` läuft, *then* (a) meldet `--check` vorher die Löschung,
    (b) löscht der Sync die Datei(en) aller aktiven Provider, (c) entsteht ein Backup, (d) ist der
    Managed-Index ohne den Eintrag, (e) ein zweiter Sync ändert nichts mehr (idempotent).
14. **AC-14 (IC-8, IC-9 — Audit und Doctor):** *Given* eine deklarierte Projektrolle, *when*
    `--audit-config` läuft, *then* entsteht **kein** `roles_without_template` (ERROR) für sie;
    *given* ein Projekt ohne Projektrollen, *then* bleibt der Report byte-identisch zu heute. Der
    Doctor-Detektor `project-role-not-generated` feuert nach der Umsetzung nicht mehr, `fixed-in` ist
    gesetzt, und `commands/1-generic/add-project-role.md` enthält die Zusage „Sync will never overwrite
    it" **nicht** mehr (Grep-Guard).
15. **AC-15 (IC-10 — Komposition):** *Given* eine Projektrolle mit `extends: "1-generic/developer.md"`,
    *then* wird komponiert (Tools geerbt); *given* `extends: ".meta-config/agents/base.md"`, *then*
    `project-role.project-base-unsupported` (ERROR) und kein Rendern; *given* ein `based-on:` im
    Projekt-Template, *then* `project-role.based-on-unsupported` (ERROR); die 18 Framework-Pins in
    `agents/2-platform/*.md` sind unverändert.
16. **AC-16 (alle — Idempotenz und `--check`):** *Given* ein konfiguriertes Projekt, *when* zweimal
    hintereinander `sync.py` läuft, *then* sind die Ausgaben byte-identisch; *when* danach `--check`
    läuft, *then* rc 0; *when* eine generierte Projektrollen-Datei manuell gelöscht wird, *then*
    meldet `--check` rc 1 und der nächste Sync stellt sie wieder her.
17. **AC-17 (B1/B2 — Freigabe-Nachweis; `B1-a` entschieden):** *Given* der Gesamt-Diff, *then*
    enthält er **genau eine** dokumentierte Override-Ordnung (`git grep -n "Höchste Priorität"` findet
    keine zweite Aussage neben `docs/architecture/01-layer-model.md:32`), und ADR 0010 nennt die
    B2-Entscheidung wörtlich; ohne diesen Nachweis ist diese Spec nicht freigabefähig. Zusätzlich:
    das Framework-Repo (`agent-meta` selbst, ohne `.meta-config/agents/`) rendert byte-identisch
    (Selbst-Sync, Concept R8).

## 8. Umsetzungs-Schnitt S1–S5 (Klasse **L**, 27 Dateien)

Reihenfolge begründet: Deklaration und Discovery zuerst (alles konsumiert sie), dann die
Metadaten-/Aktivmengen-Kette, dann Rendering/Cleanup (der einzige schreibende Teil), dann Prüfung/Doku.
S2–S5 setzen S1 voraus; jede Scheibe ist für sich reviewbar, weil ihre Tests ohne die Folgescheiben
laufen. **S1 kann erst starten, wenn B1 und B2 geschlossen sind** (Abschnitt 2).

### S1 (M, 6 Dateien) — Deklaration und Discovery-Zweit-Root

1. `scripts/lib/project_roles.py` **neu** — IC-3 (`load_project_roles`, `validate_project_roles`,
   `PROJECT_ROLES_KEY`)
2. `scripts/lib/discovery.py` — IC-1 (`ProjectRoleTemplate`, `ProjectRoleIssue`, `ProjectRoleError`,
   `iter_project_role_templates`, `PROJECT_ROLES_RELPATH`, `PROJECT_ROLE_KEY_RE`)
3. `scripts/lib/frontmatter.py` — IC-2 (`collect_sources` Signatur + Schritt 3b + Kollisions-Drop)
4. `config/project-config.schema.json` — IC-3 (Root-Property `project-roles`, `$defs.projectRole`)
5. `tests/test_project_role_discovery.py` **neu** — AC-2, AC-3, AC-4
6. `tests/test_collect_sources_project_root.py` **neu** — AC-1, AC-5, AC-7 (Signatur-/Paritätsteil)

### S2 (M, 5 Dateien) — Metadaten, Aktivmenge, Routing-Kette

1. `scripts/lib/role_config.py` — IC-4 (`merge_project_role_defaults`, `build_role_map(**project_roles)`,
   `ProjectRoleCollision`)
2. `scripts/lib/roles.py` — IC-5 (Layer 1/2, Cache-Fingerprint, Warnungs-Filter)
3. `scripts/lib/active_set.py` — IC-5 (`known`, `sources="project"`, `producers`)
4. `scripts/lib/delegation_table.py` — IC-6 (`role_defs`-Parameter)
5. `tests/test_project_role_active_set.py` **neu** — AC-9, AC-10, AC-11 (Enum-/Routing-Teil)

### S3 (M, 6 Dateien) — Rendering, Provider, Cleanup

1. `scripts/lib/agent_sync.py` — IC-2/IC-7 (`_resolve_sync_targets` durchreichen, `expected_filenames`,
   `_compose_role_content`-Pfad außerhalb `agent_meta_root`)
2. `scripts/lib/agents.py` — IC-6 (`_source_layer` → `project`, Tabellen-Zeile)
3. `scripts/lib/config.py` — IC-6 (`_build_platform_variables(project_root=…)`,
   `PROJECT_SPECIFIC_AGENTS`)
4. `scripts/lib/cli_commands.py` — IC-2/IC-11 (`ctx.project_role_errors` + Common-Tail-Exit)
5. `tests/test_project_role_render_matrix.py` **neu** — AC-11 (Tabelle/Platzhalter), AC-12, AC-16
6. `tests/test_project_role_cleanup.py` **neu** — AC-13

### S4 (M, 6 Dateien) — Prüfung, Audit, Doctor, Command

1. `scripts/lib/consistency/project_roles.py` **neu** — IC-11 (zehn Finding-IDs)
2. `scripts/consistency-check.py` — IC-11 (Import + Aufruf)
3. `scripts/lib/config_audit.py` — IC-8 (`project_root`-Auflösung, zwei neue Kategorien)
4. `config/known-issues.yaml` — IC-9 (`fixed-in` am Seed `project-role-not-generated`)
5. `commands/1-generic/add-project-role.md` — IC-9 (Override-Mode korrigiert, Legacy-Hinweis)
6. `tests/test_project_role_audit_doctor.py` **neu** — AC-14, AC-15, AC-7 (validate-Teil)

### S5 (S–M, 4 Dateien) — Doku und Trace

1. `docs/adr/0010-project-roles.md` **neu** — D1–D12 (nächste freie Nummer nach `0009`), inkl. der
   IC-20-Abweichung (`:1016-1017` → D3) und der B1/B2-Auflösung
2. `docs/architecture/01-layer-model.md` — Abschnitt „Projektrollen sind eine Quelle, keine Stufe"
   (bestehenden Abschnitt ergänzen, nicht umschreiben)
3. `rules/2-platform/agent-meta-architecture.md` — B1-Korrektur der Prioritätsaussage (`:9-11`, `:25-28`)
   — **nur** nach B1-Entscheidung
4. `docs/INDEX.md` — genau eine Zeile für diese Spec, `## specs (n)`-Zähler konsistent

**Golden-Auswirkung:** keine. `tests/fixtures/topology-golden/**`, `slimming-golden/**`,
`compact-golden/**`, `standalone/agents/**` und der Korpus-Hash bleiben byte-identisch (AC-1, AC-11).

## 9. Offene Fragen + Risiken

### 9.1 Offene Fragen — Gates (Mensch-Entscheidung, blockieren die Umsetzung)

| ID | Frage | Warum der Mensch entscheidet | Default in dieser Spec | fällig vor |
|---|---|---|---|---|
| **B1 ✅ MENSCH** | Welche Override-Ordnung gilt: `0-external` höchste Priorität (`rules/2-platform/agent-meta-architecture.md:9-11,25-28`) oder `0-external < 1-generic < 2-platform < 3-project` (`01-layer-model.md:32` + `frontmatter.py:636` + `rules.py:396-446`)? | Zwei dokumentierte Ordnungen; die Doku-Korrektur ist eine Rahmenentscheidung, nicht ableitbar. | **entschieden (2026-12-17): B1-a** — `0-external < 1-generic < 2-platform < 3-project`; `0-external` ist Quelle, keine Stufe. Textkorrektur in S5-T3. | erledigt |
| **B2 ✅ MENSCH** | Gilt die globale Stem-Eindeutigkeit (ADR 0009 D2 `:52-57`, D7 `:92-96`) unverändert für die neue Quelle (B2-a), oder wird sie projekt-scoped (B2-b)? | Bestätigung/Änderung einer bestehenden Rahmenregel; B2-b würde Override-Semantik erzwingen. | **entschieden (2026-12-17): B2-a** — globale Eindeutigkeit gilt unverändert, Kollision = ERROR. | erledigt |

### 9.2 Offene Fragen — Concept O1–O7 + neu O8/O9

| ID | Frage | Status / Default in dieser Spec |
|---|---|---|
| **O1** | Deklarationsform | **entschieden** (D7, Option a3): Key + Default-Verzeichnis `.meta-config/agents/` + optionales `template:`; `agents/3-project/` nur als Legacy gemeldet. |
| **O2** | Stem-Kollision: ERROR vs. Projekt gewinnt | **entschieden** (D3, Option b3) — **vorbehaltlich B2-a**. |
| **O3** | `extends:`/`based-on:` für Projektrollen | **entschieden** (D8, Option c2): Framework-`extends` ja, projektlokale Base nein, `based-on` nein. |
| **O4** | Cleanup-Ort | **entschieden** (D4, Option d1): Sync führt aus, `--check`/`--dry-run` zeigen. |
| **O5** | `add-project-role` reparieren vs. deprecaten | **entschieden** (D9, Option e1): reparieren; Legacy-Hinweis ergänzt. |
| **O6** | Standalone-Export / Admin-UI | **entschieden** (D10): Export ausgeschlossen, UI v1 read-only (kein Editor). |
| **O7** | Plan-Zeile `:87` nennt `project-roles-958.md`, real `2026-12-14-project-roles-958-concept.md` | **erledigt (2026-12-17, Gate 1)**: die Plan-Zeile `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:87` ist auf `docs/concepts/2026-12-14-project-roles-958-concept.md` gezogen. |
| **O8** | Filtert die `roles:`-Whitelist Projektrollen? | **entschieden (2026-12-17): nein** (D11/f1) — Projektrollen sind aktiv, sofern `enabled is not False`; `enabled: false` ist der einzige Opt-out. Umgesetzt in S2-T2, geprüft in AC-10. |
| **O9** | Erscheint die Enum-Warnung (F-33) bei installiertem `jsonschema` weiterhin für eine **korrekte** Deklaration? | **entschieden (2026-12-17): ja, und sie ist erwartet** (D5) — die Doku (`add-project-role.md`, S4-T4) nennt sie als bekannte, harmlose Warnung; **kein** Suppress-Mechanismus (eigener Schnitt). |

### 9.3 Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **12 Aufrufstellen** von `collect_sources` reagieren unterschiedlich auf eine zweite Quelle. | Neuer Parameter keyword-only mit Default `None`; nur `agent_sync._resolve_sync_targets` setzt ihn; Guard-Test „ohne `project_root` identische Map" (AC-1, AC-5). | mittel |
| **R2** | **18 `based-on`-Pins** und globale Stem-Eindeutigkeit brechen, wenn eine Projektrolle einen Framework-Stem trifft. | D3 (ERROR) + IC-10 (`based-on` in Projektrollen verboten); Pins werden nicht angefasst. | gering |
| **R3** | **Golden-Churn**: `topology-golden/`, `slimming-golden/`, `compact-golden/`, `standalone/agents/**` und der Korpus-Hash (`_GOLDEN_CORPUS_SHA256`, `tests/test_project_context_injection_render.py:950`). | Invariante Z6/AC-1: ohne Key/Verzeichnis byte-identisch; Goldens sind Regressionsnachweis, kein Re-Baseline. | gering, wenn AC-1 existiert |
| **R4** | **Containment**: das Projekt-Root wird zweite **Lese**-Quelle; Symlinks/Traversal könnten Dateien außerhalb einziehen; Schreibziele dürfen sich nicht verschieben. | Projekt-relative Pfade + `realpath`-Prüfung (IC-1) + Schema-Pattern (`:4410`); Schreiben nur in bestehende Provider-`agents_dir`. Konvention, keine Security-Boundary (N11). | mittel |
| **R5** | **Prioritäts-Doku-Widerspruch** macht die Kollisionsregel unentscheidbar. | B1 als Freigabe-Vorbedingung + AC-17-Grep-Nachweis. | gering, wenn gekoppelt |
| **R6** | **Enum-Regeneration**: das `roles:`-Enum kann Projektrollen nicht enthalten; Nutzer sehen bei installiertem `jsonschema` eine Warnung für eine korrekte Deklaration. | D5: sync-seitige Validierung als harte Instanz; Doku nennt die Warnung als erwartet (O9). | mittel (Nutzer-Irritation, kein Datenfehler) |
| **R7** | **Zwei Wahrheiten**: Metadaten im Key vs. Rollen-Identität im Datei-Frontmatter (`name`/`description`) driften. | Klare Rollenteilung (Frontmatter = Identität/Version/Tools, `project-roles` = Dispatch-Metadaten); `name` ≠ Key = ERROR (IC-11). | gering |
| **R8** | **Selbstanwendung**: agent-meta hat eigene `.meta-config/`; ein zweiter Root beträfe auch das Framework-Repo. | Verzeichnis existiert dort nicht ⇒ No-op; explizite Invariante + Test „Framework-Repo rendert unverändert" (AC-17). | gering |
| **R9** | **Doku-/Command-Versprechen und Doctor-Seed** beschreiben den Ist-Zustand; nach der Umsetzung wäre beides falsch. | D9: Command + `fixed-in` im selben Schnitt; Doku ist DoD, nicht Nacharbeit (AC-14). | gering |
| **R10 (neu, gemessen)** | **`lru_cache`-Vergiftung:** `_cached_template_roles` ist auf `(agent_meta_root, platforms)` gecacht (`roles.py:166-174`); ein zweiter Lauf mit anderer Projekt-Config im selben Prozess (Admin-Server, Tests) erhielte eine **veraltete** Aktivmenge — ein stiller Fehlzustand. | Cache-Schlüssel um den Projekt-Fingerprint erweitern (IC-5) oder Cache bei gesetztem `project_root` umgehen; eigener Testfall in `tests/test_project_role_active_set.py`. | gering |
| **R11 (neu, gemessen)** | **Stille Auslassung außerhalb der Agent-Pipeline:** `_build_platform_variables` hat heute **kein** `project_root` und `config.py:2086` (Strict-Permission-Scan) ruft `collect_sources` ohne Projekt-Kontext; Projektrollen fehlten dort ohne Fehlermeldung (Token-Scan und `PROJECT_SPECIFIC_AGENTS` wären inkonsistent zur gerenderten Realität). | IC-6 (Parameter + Befüllung) und ein Test, der den Strict-Scan mit einer Projektrolle abdeckt (AC-11/AC-12). | mittel |
| **R12 (neu, gemessen)** | **Trace-Konflikt IC-20 `:1016-1017`** (Override) vs. D3 (ERROR): wer die alte Spec liest, erwartet Override-Semantik. | ADR 0010 nennt die Abweichung explizit; S5-ADR zitiert beide Stellen; diese Spec markiert sie in §1.1. | gering |
| **R13 (neu, gemessen)** | **Layer-Label-Regression:** `_source_layer` (`agents.py:229-243`) liefert für einen Pfad außerhalb `agent_meta_root` den Elternordner (`.meta-config`); ohne IC-6 zeigt die Agent-Tabelle einen Ordner als Layer. | IC-6 (`project`-Label) + AC-11(c). | gering |
| **R14 (neu)** | **Provider-Matrix-Drift:** ein Provider mit `agent_ext` ≠ `.md` (z. B. Codex `.toml`) könnte einen anderen Dateinamen erzeugen, den der Cleanup nicht als „expected" kennt. | IC-7 verlangt die Nutzung von `target_filename(role, role_map, ext=pc["agent_ext"])`; AC-12/AC-13 prüfen zwei Provider inkl. `agent_ext`. | gering |

## 10. Anhang A — Belegtabelle (in dieser Session gelesen, 2026-12-14, `main @ 1998619e`)

| Anker | Geprüfter Inhalt |
|---|---|
| `scripts/lib/frontmatter.py:627-714` | `collect_sources`: Vorrang-Kommentar `:635-636` (`1-generic < 2-platform < 3-project/<role>.md`), Discovery-Delegation `:662-668`, `3-project`-Block `:694-702`, Deprecated-Filter `:704-712` |
| `scripts/lib/frontmatter.py` | Grep `project_root` ⇒ **0 Treffer** (kein Projekt-Kontext in der Rollen-Discovery) |
| `scripts/lib/frontmatter.py:465-474` | `target_filename(role, role_map, ext)` ⇒ `None`, wenn `role` nicht in der Map |
| `scripts/lib/discovery.py:38-55`, `:61-66`, `:91-165`, `:336-363` | `AGENTS_DIR`/`GENERIC_DIR`, `MAX_DEPTH=1`, `RESERVED_PREFIX`, Rollen-ID-Regex, `DiscoveryError`, `iter_role_templates`, `_warn_once`, `resolve_extends_path` (nur unter `agents/`) |
| `scripts/lib/roles.py:166-188`, `:212-274` | `_cached_template_roles` (`lru_cache`, Key `(root, platforms)`), `resolve_template_roles`, `resolve_active_roles`, Warnungen `:265-272` |
| `scripts/lib/role_config.py:80-87` | `build_role_map` = Identitätsmap aus `load_roles_config(...)["roles"]` |
| `scripts/lib/active_set.py:103-169` | `compute_active_set(config, agent_meta_root, project_root, …)` („project_root reserved for Q16", `:110`), `known` `:128`, `sources`-Kommentar `:146-153` |
| `scripts/lib/delegation_table.py:289-356`, `:393-434` | `get_routing_rules` liest `load_roles_config(:338)`, `target_agents` `:349`, `name_index` `:393-412` |
| `scripts/lib/agents.py:229-243`, `:246-281` | `_source_layer` (Elternordner-Fallback `:240/:243`), `build_agent_table` (Skip/Warnung `:270-276`) |
| `scripts/lib/agent_sync.py:670-699`, `:1056-1124`, `:1965-2100`, `:2177-2274` | `_resolve_sync_targets` (hat `project_root`), `_should_skip_role` (`role not in ROLE_MAP` `:1091-1094`), `plan_agent_cleanup` (PURE, `role removed from config` `:2020`), `expected_filenames` `:2177/:2206`, Cleanup-Aufruf `:2273` |
| `scripts/lib/config.py:3971-3993`, `:4059-4070`, `:2084-2091` | `_build_platform_variables` (ohne `project_root`), `PROJECT_SPECIFIC_AGENTS = ""` `:4068-4070`, Strict-Scan `collect_sources` ohne Projekt-Kontext |
| `scripts/lib/config_audit.py:72-103`, `:333-362`, `:429` | `_stem_of`, `_template_path_for_role` (nur `1-generic`), `roles_without_template` = `severity="error"`, `input_contracts`-Abgleich |
| `scripts/lib/schema.py:1-52`, `scripts/lib/cli_commands.py:692-699` | Enum wird aus `role-defaults.yaml` regeneriert, Aufruf früh im Sync |
| `scripts/lib/cli_commands.py:518-533`, `:2536-2572` | Sync-Kontext-Attribute (`provider_rule_errors` `:529`), Common Tail: `--check` rc 1 bei `log.errors` (`:2546-2552`), #1349-Counter-Fail (`:2561-2567`) |
| `scripts/lib/log.py:69-78` | `SyncLog.error(target, message)` |
| `config/project-config.schema.json:81-86`, `:3857`, `:4397-4416` | `roles:`-Enum (generiert), Root `additionalProperties: true`, `projectRule.source`-Pattern `:4410` |
| `config/role-defaults.yaml:7-60` | Rollen-Struktur (`model`, `description`, `routing`, `routing_patterns`, `handoff`, `short_desc`) |
| `config/known-issues.yaml:345-363` | Seed `project-role-not-generated`, `fixed-in: null`, `fix-hint` nennt #958 |
| `config/ai-providers.yaml:3,194,212,494,737,824,899,1024,1121,1192` | 10 `agents_dir`-Definitionen |
| `commands/1-generic/add-project-role.md:11-15` | Override-Versprechen `:13` („Sync will never overwrite it") |
| `rules/2-platform/agent-meta-architecture.md:9-11`, `:25-28` | B1-Aussage A („Höchste Priorität", Kette `… → 0-external`) |
| `docs/architecture/01-layer-model.md:8-15`, `:32` | B1-Aussage B (`0-external` „added to"; `0 < 1 < 2 < 3`) |
| `scripts/lib/rules.py:370-375`, `:396-446` | `projectRule.source`-Auflösung `project_root / rel_path`; 0-external zuerst ⇒ niedrigste Priorität; `3-project` zuletzt |
| `docs/adr/0009-domain-subfolders.md:52-57`, `:92-96`, `:127-133` | D2 (globaler Stem), D7 (ERROR/INFO), D12 (kein neues Layer) |
| `docs/specs/2026-10-11-context-profiles-spec.md:274`, `:1004-1022` | F-25 (Ist-Defekt), IC-20 (nicht bindend): Quelle `.meta-config/agents/` `:1011`, Legacy-WARN `:1014`, Override-Satz `:1016-1017`, Metadaten-ERROR `:1019` |
| `tests/test_project_context_injection_render.py:950`, `:1057` | `_GOLDEN_CORPUS_SHA256` (Korpus-Hash) |
| `scripts/lib/standalone.py:40-56` | `discover_standalone_roles` = ausschließlich `iter_role_templates(agent_meta_root)` |
| `scripts/consistency-check.py:46-90` | Import-/Registrierungsmuster der Consistency-Checks |
| `scripts/lib/consistency/discovery.py:1-22` | Muster für Finding-ID-Dokumentation und Laut-Abbruch |

## 11. Anhang B — Trace

`spec-id: SPEC-project-roles-958`

- **Concept:** `CONCEPT-project-roles-958` (`docs/concepts/2026-12-14-project-roles-958-concept.md`).
  Übernommen: Empfehlung (a)+(d), D1–D5 → D1/D2/D3/D4/D5; O1–O7 → Abschnitt 9.2; R1–R9 → R1–R9;
  B1/B2 → Abschnitt 2 (als Gates, nicht als Nebensatz).
- **Ergänzt gegenüber dem Concept:** D6/D7/D8/D9/D10/D11/D12, IC-7 (Cleanup-Contract),
  IC-10 (`based-on`-Verbot), IC-11 (Finding-IDs), R10–R14 (gemessen), AC-1…AC-17, S1–S5.
- **Abweichung, dokumentiert:** IC-20 `:1016-1017` (Override) ≠ D3 (ERROR). Begründung in D3;
  festzuhalten in ADR 0010 (S5).
- **Nicht Teil dieses Ankers:** Familien-/Kanon-Rollen (#877), physische Migration von Templates,
  Standalone-Export, `role-defaults`-Overlay (#832), Admin-UI-Editor.
- **Gate:** Der Plan zu dieser Spec darf erst entstehen, wenn `Status: APPROVED` gesetzt ist **und**
  B1 sowie B2 geschlossen sind (Abschnitt 2, AC-17).
