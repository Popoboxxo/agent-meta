# Familien-Layer als Inhaltskanal (#877) — Spec

> Status: APPROVED (2026-12-17) — user decisions O1–O9 recorded; concept review round 2 APPROVED; gate for the plan stage
> `spec-id: SPEC-family-layer-877`
> Datum: 2026-12-17 · Rev. 1 (Ersterstellung; alle `datei:zeile`-Anker in dieser Session im Worktree
> `feat/877-family-layer-impl` nachgelesen, Basis `main @ 39db339b`; Belegtabelle Anhang A).
> **Concept (Pflichtquelle):** `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md`
> (`Status: APPROVED (2026-12-17)`, Rev. 2, `concept-id: CONCEPT-family-layer-877`, F1–F7, O1–O9,
> B1-a, R1–R13). Review-Runde 2: `docs/reviews/2026-12-17-family-layer-877-review-round2.md`
> (APPROVED; RVW-FAM877-19/20/21 nachgezogen).
> **Issue:** #877 (offen) · **Phase-I-Block:** I-820-877
> (`docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90`, `:174-178`; User-Freigabe I-N11).
> **Abgrenzung:** #820 (`docs/specs/2026-12-13-domain-subfolders-820-spec.md`) liefert die
> Domänen-Mechanik und den 820-Teil; diese Spec behandelt **ausschließlich** den 877-Teil.
> **Vorregistrierte Wechselwirkung:** `docs/specs/2026-10-11-context-profiles-spec.md:2600` (Q31) —
> `ActiveSet.sources = family` und Reachability/Anker/`rules_read_channels` sind dort nur vorgemerkt,
> nicht umgesetzt; diese Spec respektiert den Kontrakt und erweitert `ActiveSet.sources` nicht.
> **Format-Vorbild:** `docs/specs/2026-12-14-project-roles-958-spec.md` und
> `docs/specs/2026-12-13-domain-subfolders-820-spec.md`.
> **Klassifikation:** **XL** — 26 handgeschriebene Dateien (18 neu, 8 geändert), 0 generierte
> Artefakte, 0 Framework-Templates geändert; Schätzung ±30 % (Concept-Band 23–34,
> `…877-concept.md:306-318`).
> **Diese Spec enthält keinen Produktivcode** — nur Signaturen, Kontrakte, Dateilisten, ACs.

## Problem

Ein Familien-Kanon (Entity-Namen, Attribute, Units, Options) muss heute **von Hand in jedes
Mitgliedsrepo kopiert** werden (`ha-go-gauge`, `ha-command-gauge`, `ha-gauge-standard` teilen einen
bindenden Entity-Kanon; Issuetext). Daraus folgen drei Defekte:

1. **N Repos × M Änderungen** — jede Kanon-Änderung ist ein manueller Edit in jedem Mitglied.
2. **Keine Provenance** — keine Kopie trägt „stammt aus Kanon X @ Commit Y".
3. **Drift ohne Signal** — byte-gleiche Kopien melden keine Veraltung; der Schaden tritt beim
   Konsumenten auf (HACS-Entity-Vertrag bricht).

**Warum jetzt.** Der Rules-Kanal existiert mit vier Quellen und einem project-owned Kanal
(`rules.collect_rule_sources`, `scripts/lib/rules.py:399-429`; `PROJECT_RULES_DIR`
`.claude/3-project/rules`, `:54`; Materialisierung `sync_project_rules`,
`scripts/lib/sync_pipeline.py:1639-1643`; Validierung `_validate_project_rules`,
`scripts/lib/config.py:1305-1332`; Schema `projectRule`,
`config/project-config.schema.json:4564-4615`). Die Rules-Verteilung ist provider-neutral über
`rules_read_channels` (`scripts/lib/rule_channels.py:1-73`, Nutzung
`sync_pipeline.py:1784`). Der Managed-Block-Replacer kennt bereits einen id-basierten Marker mit
Body-Hash `v=` (`scripts/lib/managed_block.py:19, 32-39, 42-46, 49-60`). Diese Spec dockt an diese
Kanäle an und ändert **weder** die Rollen-Discovery (`scripts/lib/frontmatter.py:627-668`) **noch**
den project-owned Rules-Kanal.

## Ziel

1. **Z1 — Eine Änderungsstelle:** eine Kanon-Änderung erfordert 0 Inhalts-Edits in Mitgliedsrepos
   und genau 1 Kanon-Commit; Mitglieder ändern nur ihren Pin (Bump-PR, kein Auto-Merge, O8).
2. **Z2 — Determinismus:** gleicher Pin + gleiche agent-meta-Version ⇒ byte-gleiches Ergebnis
   (Golden-Test).
3. **Z3 — Explizite Provenance:** 100 % der gerenderten Familien-Artefakte tragen maschinenlesbar
   `family-source: <family>@<canon>@<commit>` und eine menschenlesbare Kopfzeile (Rules/Snippets)
   bzw. den Provenance-Sidecar (Vertrags-Daten).
4. **Z4 — Keine neue Layer-Zeile:** Prioritätstabelle
   `0-external < 1-generic < 2-platform < 3-project` (`docs/architecture/01-layer-model.md:32`)
   bleibt wörtlich; Familie ist eine **Quelle**, keine Prioritätsstufe (F1, D12).
5. **Z5 — Fail-closed:** fehlender Pin, fehlender Checkout, Pin≠Checkout oder Pfad außerhalb der
   Projektwurzel sind ERROR (Exit ≠ 0), kein stiller Skip.

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen/Kontrakte/Dateilisten, keinen
  Produktivcode.
- **N2 — Keine Familien-Rollen in v1** (F2, O4). Rollen-Discovery (`discovery.py`,
  `frontmatter.collect_sources`, `based-on`-Pins) bleibt unangetastet; ein späterer Rollen-Ausbau
  braucht eine neue Entscheidung (Stem-Kollision dann = ERROR, Render nutzt `2-platform`).
- **N3 — Keine Rollen/Hooks/Commands im Kanon** (O7). Kanon-Dateien außerhalb
  `rules/`, `snippets/`, `contracts/` werden ignoriert und als WARN gemeldet.
- **N4 — Kein neuer numerischer Layer** `2.5-subplatform/` oder `3.5-family/` (D12, ADR 0009
  `docs/adr/0009-domain-subfolders.md:127-133`).
- **N5 — Keine Änderung am project-owned Rules-Kanal** (`rules:`-Deklarationen,
  `.claude/3-project/rules`, `ProjectRule`).
- **N6 — Keine Domänen für `rules/`, `hooks/`, `commands`** (Spec #820 N3).
- **N7 — Keine physische Migration** bestehender Repos oder der 98 flachen Rollen-Templates (D10).
- **N8 — Kein Netzwerkzugriff zur Sync-Zeit** (kein `git clone`/`fetch`); nur lokaler Checkout.
- **N9 — Keine Provider-Sonderlogik.** Kein `if provider == …`; Verteilung ausschließlich über
  `rules_read_channels` und die bestehenden Writer. Kein hartes `.claude/rules/`.
- **N10 — Kein neuer Managed-Block-Marker-Key**; `v=` bleibt Body-Hash (F5, O5).
- **N11 — Keine Security-Boundary-Behauptung.** Containment-/Pfadprüfung ist eine Konvention gegen
  akzidentellen Missbrauch (Muster Repo-Containment), keine Grenze gegen Dateizugriff.
- **N12 — Kein `ActiveSet.sources`-Wert `family` in v1** (Q31 bleibt vorregistriert). Familien-Rules
  materialisieren als normale Rules im bestehenden Kanal.

## Entscheidungen (bindend)

### User-Entscheidungen O1–O9 (Freigabe 2026-12-17, Review §3)

| ID | Entscheidung | Spec-Umsetzung |
|---|---|---|
| **O1** | Key-Name **`family:`** | IC-1 (`family:` in `.meta-config/project.yaml`) |
| **O2** | Eigenes Kanon-Repo; im Mitglied als Submodul/gepinnter Checkout an relativem Pfad **innerhalb** des Mitgliedsrepos, Default `external/<family>-canon` | IC-2 (Containment, `realpath` unter Projektwurzel) |
| **O3** | Auflösung **zur Sync-Zeit** | IC-2/IC-3/IC-6 (kein Netz-Clone, Provenance beim Rendern) |
| **O4** | **`2-platform` gewinnt immer**; v1 keine Familien-Rollen; später Stem-Kollision = ERROR | N2/F2; v1 Rules-Namenskollision = ERROR in `--validate`, Render nutzt Framework-Quelle (IC-3) |
| **O5** | Provenance: Frontmatter-Feld `family-source: <family>@<repo>@<commit>` + Kopfzeile; Managed-Block über vorhandene `v=`-Form (Body-Hash, Pin **nicht** im Hash) | IC-4, `managed_block.py` unverändert |
| **O6** | Kanon führt Roster (`family.yaml`) + Mitglied deklariert Opt-in/Pin; Roster-Mismatch = **WARN**; gleicher Slug mit anderer Kanon-Referenz = **ERROR** | IC-2 (`validate_family_identity`) + IC-7 |
| **O7** | Inhaltsklassen v1: **Rules + Snippets/Doku-Fragmente + Vertrags-Daten**; keine Rollen, `hooks/`, `commands` | IC-3, IC-5, IC-6 |
| **O8** | Tag im Kanon, Commit-Pin im Mitglied, Bump per PR; kein Auto-Merge | IC-1 (`pinned_commit`), IC-2 (Pin==Checkout ERROR) |
| **O9** | Plan-Zeilen auf realen Concept-Pfad ziehen | erledigt in `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:37, :90, :174, :178` |

### Fachliche Entscheidungen F1–F7 (Concept §6; ADR-Kurzfassung)

| ID | Entscheidung | Konsequenz |
|---|---|---|
| **F1** | Keine neue Layer-Zeile; Familie ist eine **Quelle**, keine Prioritätsstufe. | Prioritätstabelle bleibt; Doku-Nachtrag in `01-layer-model.md`; ADR `0012-family-content-channel.md` (Folge-ADR zu 0009). |
| **F2** | v1 liefert einen Inhalts-Kanal (Rules, Snippets/Doku-Fragmente, Vertrags-Daten); Familien-Rollen nicht in v1; Rollen-Discovery nicht angefasst. | `discovery.py`, `frontmatter.collect_sources` bleiben unverändert. |
| **F3** | Gepinnter Checkout **innerhalb** des Mitgliedsrepos, Default `external/<family>-canon`, relative Pfade ohne `..`, `realpath` unter Projektwurzel; kein Auto-Clone. | Containment-konformer Sync-Zeit-Zugriff; Update = Pin-Bump-PR. |
| **F4** | `2-platform` gewinnt immer; Familien-Inhalte tragen Präfix `<family-slug>-` und überlagern nichts. v1 Rules-Kollision = `--validate`/CI-ERROR, Render überspringt den Familien-Eintrag deterministisch. | Keine Override-Semantik; Kollision prüfbar. |
| **F5** | Drei Provenance-Träger: Frontmatter/Feld `family-source`, Kopfzeile, Sidecar; `v=` bleibt Body-Hash, Pin ist kein separater Hash-Input. | `has_drift`/`stamp_block` unverändert; Byte-Stabilität Q14 gewahrt. |
| **F6** | Familien-Regeln sind ein zusätzlicher Source-Slot in `collect_rule_sources`, angehängt nach `3-project`, mit Präfix-Namensraum/No-Overwrite; Verteilung über bestehende Writer/`rules_read_channels`. | Bestehende Reihenfolge `0-external < 1-generic < 2-platform < 3-project` bleibt wörtlich; `3-project`-Kanal unberührt. |
| **F7** | Trust-Boundary: Opt-in durch Mitglied (`family:`), Inhalts-Review im Kanon (PR/Tags), technische Gates (Containment, Pin==Checkout ERROR, Klassen-Allowlist, Präfix-Namespace, Roster-WARN, Provenance); kein meta-maintainer-`approved`-Gate. | Restrisiko Supply-Chain = wie project-owned Rules; in R12 dokumentiert. |

**B1-a (Abhängigkeit, nicht #877-Eigentum):** `0-external < 1-generic < 2-platform < 3-project`,
`0-external` ist eine Quelle, keine Stufe. Die Doku-Korrektur ist Eigentum von **#958 S5-T3**
(`docs/plans/2026-12-14-project-roles-958-plan.md:803-825`); #877 nennt nur die Abhängigkeit und
dupliziert sie nicht (R5).

## Interface Contracts

Nummerierung folgt dem Lauf: Schema/Config → Resolver → Rules-Slot → Provenance → Snippets →
Vertrags-Daten → Validierung/Consistency → `--check`/Cleanup → Trust/Doku. Arbeitsnamen
(`FamilySource`, `resolve_family_sources`, `_validate_family`, `apply_family_provenance`) sind
**provisional**, aber innerhalb dieser Spec konsistent.

### IC-1 — Config-Key `family:`: `config/project-config.schema.json` + `scripts/lib/config.py`

- **Schema-Datei:** `config/project-config.schema.json`, Root `properties` (`:7`, aktuell
  letzter Eintrag vor `additionalProperties: true` `:4023`). Neuer Root-Key `family`:

  ```json
  "family": {
    "type": "object",
    "description": "Pinned family-canon content channel (#877). Absent = channel off (byte-identical output).",
    "additionalProperties": false,
    "required": ["slug", "canon", "pinned_commit"],
    "properties": {
      "slug": { "type": "string", "pattern": "^[a-z][a-z0-9-]*$" },
      "canon": { "type": "string", "minLength": 1 },
      "member": { "type": "string", "minLength": 1 },
      "checkout": { "type": "string", "minLength": 1 },
      "pinned_commit": { "type": "string", "pattern": "^[0-9a-f]{40}$" },
      "classes": {
        "type": "array",
        "uniqueItems": true,
        "items": { "type": "string", "enum": ["rules", "snippets", "contracts"] },
        "default": ["rules", "snippets", "contracts"]
      }
    }
  }
  ```

- **Feldbedeutung (verbindlich):**
  - `slug` (required): Familien-Slug, muss mit `<canon>/family.yaml: family` übereinstimmen
    (IC-2, ERROR bei Abweichung).
  - `canon` (required): Kanon-Repo-Referenz (URL oder Pfad), Identitätsanker für
    `validate_family_identity`.
  - `member` (optional): lokales Mitglieds-Label; Default `config["project"]["name"]`
    (`project` required im Schema `:216-220`). Wird für den Roster-Abgleich verwendet.
  - `checkout` (optional): projekt-relativer Checkout-Pfad; Default
    `external/<slug>-canon`. Relative Pfade ohne `..`/absolut; `realpath` unter Projektwurzel.
  - `pinned_commit` (required): **voller 40-hex-SHA** (kein Branch, kein Kurz-SHA, kein Tag).
  - `classes` (optional): aktivierte Inhaltsklassen; fehlt = alle drei.
- **Loader-Validierung in `scripts/lib/config.py`:**
  - Neue Funktion:
    ```python
    def _validate_family(config: dict, config_path: Path) -> None:
        """Hard-reject invalid `family:` declarations before any sync write.

        Delegates to lib.family.validate_family_config; prints
        `ERROR: <config_path>: family: <message>` to stderr and calls
        sys.exit(1) on any error list. No-op when `family:` is absent.
        """
    ```
  - Aufruf in `_validate_config` direkt nach `_validate_project_rules` (`config.py:1409`) —
    damit greift die Prüfung auf jedem Config-Load (`load_config` ruft `_validate_config`,
    `config.py:682`), inklusive `--validate`, `--check`, `--audit-config`.
  - Fehlerausgabeformat exakt wie `_validate_project_rules` (`config.py:1330-1332`):
    `ERROR: <config_path>: family: <message>` + `sys.exit(1)`.
  - Absenter `family:`-Key ⇒ Funktion kehrt ohne Seiteneffekt zurück (Invariante 1).
- **Fehlerpfade:**

  | Code (stabil) | Severity | Bedingung | Meldung/Handlungsanweisung |
  |---|---|---|---|
  | `family.invalid-config` | ERROR | Shape/Enum/Pattern verletzt (kein Objekt, fehlende Pflichtfelder, ungültiger Slug/SHA, unbekannte Klasse) | Feldpfad + erwartetes Format |
  | `family.checkout-invalid` | ERROR | `checkout` absolut, enthält `..`, leer, oder `realpath` nicht unter Projektwurzel | Pflicht: relativer Pfad innerhalb des Mitgliedsrepos |
  | `family.checkout-missing` | ERROR | Checkout-Verzeichnis existiert nicht | Handlungsanweisung: `git submodule update --init <checkout>` (kein Auto-Clone) |
  | `family.pin-not-a-commit` | ERROR | `pinned_commit` nicht 40-hex | voller Commit-SHA verlangen |
  | `family.pin-mismatch` | ERROR | `git -C <checkout> rev-parse HEAD` ≠ `pinned_commit` (oder Checkout ist kein Git-Repo) | `actual=` + `expected=` + `git -C <checkout> checkout <pin>` |

### IC-2 — Familien-Resolver: `scripts/lib/family.py` (neu, stdlib-only)

- **Konstanten/Typen:**

  ```python
  FAMILY_CLASSES = ("rules", "snippets", "contracts")
  FAMILY_CANON_RULES_DIR = "rules"
  FAMILY_CANON_SNIPPETS_DIR = "snippets"
  FAMILY_CANON_CONTRACTS_DIR = "contracts"
  FAMILY_ROSTER_FILE = "family.yaml"
  FAMILY_SIDECAR_DIR = ".meta-config/family"
  FAMILY_SOURCE_FIELD = "family-source"
  FAMILY_HEADER_PREFIX = "> Family-Source: "
  DEFAULT_CHECKOUT_TEMPLATE = "external/{slug}-canon"

  class FamilyError(ValueError):
      """Fail-closed family resolution error (missing checkout, pin mismatch, path escape)."""

  @dataclass(frozen=True)
  class FamilyDeclaration:
      slug: str
      canon: str
      member: str
      checkout: str
      pinned_commit: str
      classes: tuple[str, ...]

  @dataclass(frozen=True)
  class FamilyRoster:
      family: str
      canon: str | None
      members: tuple[str, ...]

  @dataclass(frozen=True)
  class FamilySource:
      family: str            # autoritativ: family.yaml: family == declaration.slug
      canon: str             # normalisierte Kanon-Referenz (Identitätsanker)
      member: str            # member bzw. project.name
      root: Path             # aufgelöster, realpath-geprüfter Checkout unter project_root
      pinned_commit: str
      rules: tuple[Path, ...]       # nur *.md direkt unter <canon>/rules/
      snippets: tuple[Path, ...]    # nur *.md direkt unter <canon>/snippets/
      contracts: tuple[Path, ...]   # nur *.json / *.yaml / *.yml direkt unter <canon>/contracts/
      provenance: str        # f"{family}@{canon}@{pinned_commit}"
  ```

- **Signaturen:**

  ```python
  def parse_family_declaration(config: dict) -> FamilyDeclaration | None:
      """None when `family:` is absent. Structural defaults applied:
      checkout = external/<slug>-canon, member = config.project.name,
      classes = all three."""

  def normalize_canon_ref(canon: str) -> str:
      """Identity normalization: strip whitespace, trailing '/' and trailing '.git'."""

  def validate_family_config(config: dict, project_root: Path) -> list[str]:
      """Return hard-error messages (IC-1 table) for structural/path/checkout/pin
      checks; empty list when family is absent or valid. Never raises for
      user input; roster mismatch is a WARN and handled by resolve_family_sources."""

  def checkout_commit(checkout_root: Path) -> str | None:
      """Full SHA of the checkout HEAD via one `git rev-parse HEAD` call
      (timeout <= 5 s, cwd=checkout_root); None if not a git checkout/git unavailable."""

  def read_family_roster(canon_root: Path) -> FamilyRoster | None:
      """Parse <canon>/family.yaml; None when file absent; FamilyError when
      present but unreadable/malformed or `members` is not a list of strings."""
      # family.yaml shape:
      #   family: ha-gauge
      #   canon: https://github.com/org/ha-gauge-canon   # optional
      #   members: [ha-go-gauge, ha-command-gauge, ha-gauge-standard]

  def validate_family_identity(
      declaration: FamilyDeclaration, roster: FamilyRoster,
  ) -> list[str]:
      """ERROR messages: roster.family != declaration.slug; roster.canon present
      and normalize_canon_ref(roster.canon) != normalize_canon_ref(declaration.canon)."""

  def qualify_rule_name(family_slug: str, source: Path) -> str:
      """Family rule output filename: f"{family_slug}-{source.name}"."""

  def resolve_family_sources(
      config: dict, project_root: Path, log: SyncLog,
  ) -> list[FamilySource]:
      """Empty list when `family:` is absent (no filesystem/git access).
      Otherwise fail-closed: raises FamilyError with all IC-1 errors for
      checkout/pin/path; resolves the canonical checkout under project_root;
      classifies canon files by directory allowlist:
        rules/*.md -> rules, snippets/*.md -> snippets,
        contracts/*.json|*.yaml|*.yml -> contracts.
      Everything else under the canon root -> log.warning("family: ignored ...").
      Roster: missing file -> log.warning("family: no family.yaml ...");
      roster member missing for source.member -> log.warning(
      "family: member '<member>' is not in roster of '<family>'"); identity
      mismatch -> FamilyError (ERROR). No network access, at most one
      `git rev-parse HEAD` per checkout."""
  ```

- **Containment-Regeln (verbindlich, R4):** `checkout` wird als `Path` gelesen; `is_absolute()`
  ⇒ ERROR; jeder Part `..` ⇒ ERROR; `resolved = (project_root / checkout).resolve()` muss
  `resolved.is_relative_to(project_root.resolve())` erfüllen (Symlink-Escape fail-closed);
  Checkout-Root muss ein Verzeichnis sein. Klassifikation liest nur direkte Kinder der drei
  Allowlist-Verzeichnisse (keine Rekursion, keine Symlinks nach außen: `realpath` jedes Kandidaten
  unter Checkout-Root).
- **Provenance-Format:** `f"{family}@{canon}@{pinned_commit}"`; `canon` ist die normalisierte
  Referenz (`normalize_canon_ref`), `pinned_commit` der volle SHA. `family-source`-Wert wird in
  YAML doppelt gequotet (`family-source: "<provenance>"`).

### IC-3 — Rules-Slot: `scripts/lib/rules.py`

- **`RuleSource`-Erweiterung (`rules.py:364-388`):** neues optionales Feld
  `provenance: str | None = None`; `layer` erhält den neuen Wert `"family"`. Docstring-Zeile
  `:369` nennt `family` als fünften Layer.
- **`RuleSource.read_text`:** wenn `self.provenance` gesetzt ist, liefert die Methode den
  gestempelten Text `apply_family_provenance(raw, self.provenance)` (IC-4) — damit erhalten alle
  bestehenden Writer (`sync_rules`, Skill-Channel, Embedded-Managed-Block, Agent-Tabellen) die
  Provenance ohne eigenen Sonderpfad.
- **`collect_rule_sources` (`rules.py:399-429`):** Signaturerweiterung mit optionalem `log`-Keyword
  (rückwärtskompatibel; alle bestehenden Aufrufer bleiben gültig):
  ```python
  def collect_rule_sources(
      agent_meta_root: Path, platforms: list[str], *,
      config: dict | None, project_root: Path,
      log: SyncLog | None = None,
  ) -> list[RuleSource]:
  ```
  Reihenfolge bleibt wörtlich `0-external → 1-generic → 2-platform → 3-project`, danach **neuer
  fünfter Slot** `_add_family_rule_sources(seen, config, project_root, log)` (direkt nach
  `_add_project_rule_sources`, `:427`).
- **`_add_family_rule_sources`:**
  - Ruft `resolve_family_sources(config, project_root, log)`; `FamilyError` wird als
    `SyncError`/`log.error` gemeldet und bricht den Sync ab (fail-closed).
  - Nur wenn `"rules" in source.classes`. Für jede Regeldatei `source.rules`:
    `output_name = qualify_rule_name(source.family, path)`.
  - Kollision: `output_name in seen` ⇒ **ERROR** (`family.rule-collision`): `log.error(...)`
    mit beiden Quellen (Framework/Projekt vs. Kanon-Pfad) und **Überspringen** des
    Familien-Eintrags (Framework-Quelle bleibt deterministisch erhalten, F4). Kein Overwrite.
  - Sonst: `seen[output_name] = RuleSource(output_name=output_name, layer="family", path=path,
    content=None, provenance=source.provenance)`.
- **Provider-Verteilung:** unverändert über bestehende Writer/`rule_channels`; `rel_source` wird
  `rules/family/<output_name>` (bestehende Formatierung `rules/{layer}/{output_name}`,
  `agent_sync.py:387,478`, `rules.py:1811,1889`). Kein hartes `.claude/rules/`, kein Provider-Name.
- **Kollisions-Helper (auch für IC-7):**
  ```python
  def check_family_collisions(
      sources: list[FamilySource], rule_names: set[str],
  ) -> list[str]:
      """Return `family.rule-collision` ERROR messages for every family rule whose
      qualified output name is in rule_names (framework + project rule names)."""
  ```

### IC-4 — Provenance-Helfer: `scripts/lib/family.py` (Managed Block unverändert)

- **Signaturen:**
  ```python
  def apply_family_provenance(body: str, provenance: str) -> str:
      """Idempotently stamp a rendered family content body:
      1. ensure YAML frontmatter field `family-source: "<provenance>"` (insert
         into the existing leading `---` block after its opening delimiter, or
         prepend a minimal frontmatter block when none exists; replace an
         existing `family-source:` line);
      2. insert the human-readable header line
         `> Family-Source: <provenance>` after the frontmatter (or at the very
         top when no frontmatter exists), exactly once.
      """
  def render_family_snippet_block(body: str, provenance: str) -> str:
      """Header line + blank line + body (frontmatter stripped), trailing newline."""
  ```
- **Managed Block (`scripts/lib/managed_block.py`):** **keine Änderung.** `_markers` (`:16-21`),
  `body_hash` (`:32-39`), `stamp_block` (`:42-46`), `has_drift` (`:49-60`) bleiben wörtlich;
  `v=` ist weiter `sha256(body)[:12]`. Kein neuer Marker-Key (O5/F5). Die Kopfzeile ist Teil des
  Block-Bodys; ein Pin-Wechsel ändert den Body (und damit natürlich `v=`), der Pin wird aber nie
  separat als Hash-Input verwendet.
- **Provenance-Nachweis in Artefakten:** Rules: `family-source` im Frontmatter + Kopfzeile im
  Body. Snippets: Kopfzeile im eingefügten Block; zusätzlich setzt `build_variables`
  `FAMILY_SOURCE` (= `provenance`), den Templates/Extensions in ihrem Frontmatter verwenden
  können (`family-source: "{{FAMILY_SOURCE}}"`, „wo vorhanden"). Vertrags-Daten: Sidecar (IC-6).

### IC-5 — Snippet-Namespace: `scripts/lib/config.py`

- **Neue Variablen (nur bei gesetztem `family:` und aktivierter Klasse `snippets`):**
  - `FAMILY_<STEM>_BLOCK` für jede Kanon-Datei `<canon>/snippets/<name>.md`; `<STEM>` =
    `re.sub(r"[^A-Za-z0-9]+", "_", stem).upper()` (z. B. `entity-naming.md` →
    `FAMILY_ENTITY_NAMING_BLOCK`).
  - `FAMILY_SOURCE` = `provenance` (`<family>@<canon>@<commit>`).
  - Kein `family:`-Key oder Klasse aus ⇒ **keine** `FAMILY_*`-Variablen (Invariante 1:
    byte-identisch zu heute).
- **Builder-Funktion:**
  ```python
  def _build_family_variables(
      variables: dict, config: dict, project_root: Path,
  ) -> list[str]:
      """Populate FAMILY_<STEM>_BLOCK and FAMILY_SOURCE from the resolved family
      snippets (IC-2). Returns unmapped-placeholder warnings (build_variables
      `unmapped` contract); never raises for an absent `family:` key."""
  ```
  Aufruf in `build_variables` (`config.py:4930-5089`) nach `_build_snippet_variables`
  (`config.py:5072`) — `build_variables` hat `config` und `project_root` (`:4930-4933`).
  Der dynamische Namespace ist ein **neuer Mechanismus** und erweitert **nicht**
  `AGENT_BLOCK_SNIPPETS` (`config.py:4713-4729`) oder `_build_snippet_variables`
  (`config.py:4732-4816`).
- **Render-Inhalt:** `variables[var] = render_family_snippet_block(raw_body, provenance)`
  (Kopfzeile + Body; Frontmatter der Kanon-Datei wird wie `_load_block_snippet` gestrippt,
  Zeilenenden LF).
- **Opt-in / keine Auto-Injektion:** Framework-Templates referenzieren keine `FAMILY_*_BLOCK`-
  Variablen. Nur explizit referenzierende Templates/Extensions (z. B.
  `.claude/3-project/*-ext.md`) erhalten den Inhalt. Ein `{{FAMILY_<STEM>_BLOCK}}`-Verweis ohne
  passende Kanon-Datei ist ein Validierungsfehler (IC-7, `family.unknown-snippet-variable`).

### IC-6 — Vertrags-Daten-Renderer: `scripts/lib/family_contracts.py` (neu)

- **Zielpfade (projekt-relativ, fest):**
  - Datenartefakt: `.meta-config/family/<name>.json`
  - Provenance-Sidecar: `.meta-config/family/<name>.meta.yaml`
  - Managed-Index: `.meta-config/family/.agent-meta-managed`
  - `<name> = f"{family_source.family}-{source_path.stem}"` (Namensraum `<family-slug>-`, F4).
- **Normalisierung:** Quell-Datei ist JSON oder YAML (`*.json|*.yaml|*.yml`); muss ein Mapping
  ergeben; Ausgabe ist UTF-8 JSON mit `json.dumps(obj, indent=2, sort_keys=True,
  ensure_ascii=False) + "\n"` (deterministisch, gleicher Pin ⇒ byte-gleich). Kein Mapping oder
  Parse-Fehler ⇒ ERROR `family.contract-invalid`.
- **Sidecar-Inhalt (YAML, deterministisch sortierte Schlüssel):**
  ```yaml
  family-source: "<family>@<canon>@<commit>"
  family: "<family>"
  canon: "<canon>"
  pin: "<40-hex commit>"
  source: "contracts/<file>"
  sha256: "<sha256 hex of the normalized JSON bytes>"
  ```
  Pflichtschlüssel gemäß Concept: `family-source`, `pin`, `sha256` (plus Kontext `family`,
  `canon`, `source`).
- **Signaturen:**
  ```python
  FAMILY_CONTRACTS_DIR = FAMILY_SIDECAR_DIR  # ".meta-config/family"

  def normalize_contract_data(path: Path) -> dict:
      """Parse JSON/YAML mapping; raise FamilyError('family.contract-invalid: ...') otherwise."""

  def render_family_contracts(
      sources: list[FamilySource], project_root: Path, log: SyncLog, dry_run: bool,
  ) -> None:
      """Materialize .meta-config/family/<name>.json + <name>.meta.yaml for every
      source in source.contracts when 'contracts' is enabled. Content-addressed
      idempotence (compare sha256), dry-run uses record_pending + log.action;
      stale managed entries from removed contracts/sources are deleted; foreign
      files are never touched and produce a WARN. No-op (no directory touched)
      when no family source has contracts."""
  ```
- **Konsument:** Projekt-Tool/Projekt-Template liest die Daten; **kein** Auto-Load in
  Agenten-Kontext. **Keine** Provider-Verteilung.
- **Cleanup/Rollback:** managed index analog `sync_project_rules` (`rules.py:1122-1163`,
  `.agent-meta-managed`): Key entfernen ⇒ Sync entfernt alle zuvor managed
  `.meta-config/family/*`-Dateien; Datei aus Kanon entfernt ⇒ nur deren Artefakt+Sidecar werden
  entfernt; fremde Dateien bleiben unberührt (WARN).

### IC-7 — Validierung und Consistency: `scripts/lib/consistency/family.py` (neu) + Wiring

- **Finding-IDs (stabil, nie umbenennen):**

  | Finding-ID | Severity | Bedingung |
  |---|---|---|
  | `family.invalid-config` | ERROR | Shape/Enum/Pattern (IC-1) |
  | `family.checkout-invalid` | ERROR | Pfad absolut/`..`/außerhalb Projektwurzel |
  | `family.checkout-missing` | ERROR | Checkout-Verzeichnis fehlt |
  | `family.pin-not-a-commit` | ERROR | Pin kein 40-hex-SHA |
  | `family.pin-mismatch` | ERROR | HEAD ≠ Pin |
  | `family.roster-missing` | WARN | `<canon>/family.yaml` fehlt |
  | `family.roster-invalid` | ERROR | `family.yaml` unlesbar/strukturfehlerhaft |
  | `family.roster-mismatch` | WARN | `member` nicht in `family.yaml: members` (nennt beide Werte) |
  | `family.identity-mismatch` | ERROR | Roster-Slug/Canon-Referenz ≠ Deklaration (O6) |
  | `family.rule-collision` | ERROR | qualifizierter Rules-Output-Name belegt |
  | `family.unknown-file` | WARN | Kanon-Datei außerhalb der Allowlist |
  | `family.contract-invalid` | ERROR | Vertrags-Datei nicht parsebar/Mapping |
  | `family.unknown-snippet-variable` | ERROR | `{{FAMILY_<STEM>_BLOCK}}`-Verweis ohne auflösbare Kanon-Datei |
  | `family.provenance-missing` | ERROR | gerendertes Familien-Artefakt ohne `family-source`/Kopfzeile/Sidecar |
  | `family.snippet-unused` | INFO | Kanon-Snippet wird von keinem Template/Extension referenziert |

- **Signaturen:**
  ```python
  def check_family(
      agent_meta_root: Path, project_root: Path | None, config: dict | None,
  ) -> list[Finding]:
      """Run all family checks (IC-7 table). Returns [] when project_root/config
      is None or `family:` is absent. Never raises: every problem is a Finding."""

  def check_family_provenance(
      project_root: Path, config: dict,
  ) -> list[Finding]:
      """Verify rendered family artifacts carry provenance: materialized
      .meta-config/family/*.json have matching sidecar with pin+sha256;
      rendered rule targets contain `family-source` + header line when the
      family channel is active."""
  ```
- **Wiring:**
  - `scripts/consistency-check.py`: Import `check_family` (bei den Importen `:47-95`), Aufruf in
    `_model_and_template_checks`/`run_checks` (`:453-...`) nur wenn `project_root is not None and
    config is not None` (Muster `#1406`, Docstring `:471-475`). `--validate` ruft diesen Runner
    (`cli_commands.py:2171-2173`); `--validate-config-only` (`:2467-2469`) umgeht source checks,
    lädt aber die Config mit IC-1-Hard-Validation.
  - `scripts/lib/cli_commands.py` `_handle_validate`: ergänzt die Family-Findings in den
    Konsistenz-Report; ERROR-Findings erhöhen `consistency_errors` (`:2171-2173`, Muster
    `:2197-2210`).
  - `scripts/lib/config.py`: IC-1-Hard-Validation via `_validate_family` (`:1409`).
- **Snippet-Referenz-Prüfung:** scannt `agent_meta_root/agents/**/*.md` (Rollentemplates) und
  `project_root/.claude/3-project/*-ext.md` (Extensions) nach `{{FAMILY_[A-Z0-9_]+_BLOCK}}` und
  vergleicht gegen die von `_build_family_variables` erzeugten Namen. Jeder nicht auflösbare Name
  ist `family.unknown-snippet-variable` ERROR; jeder nicht referenzierte Kanon-Snippet ist
  `family.snippet-unused` INFO.

### IC-8 — `--check`-Drift und Sync-Stage: `scripts/lib/sync_pipeline.py`

- **Contract-Materialisierung:** Im Top von Stage 6 (`_sync_stage_per_provider`,
  `sync_pipeline.py:1568`, direkt neben `sync_project_rules` `:1631-1643`):
  ```python
  from lib.family import resolve_family_sources
  from lib.family_contracts import render_family_contracts
  _family_sources = resolve_family_sources(config, project_root, log)
  render_family_contracts(_family_sources, project_root, log, args.dry_run)
  ```
  Kein Zugriff ohne `family:`-Key (Resolver liefert leere Liste; `render_family_contracts` ist
  No-op). `--check` setzt `args.dry_run` (`scripts/sync.py:740-744`); `record_pending` +
  `log.action("WRITE", ...)` machen jede fehlende/abweichende Materialisierung zur Drift ⇒
  Exit 1. Stale-Cleanup nutzt `record_pending_removal` (Dry-Run driftfähig).
- **Rules/Snippets:** laufen durch `collect_rule_sources` (IC-3) und `build_variables` (IC-5);
  `--check` vergleicht die gerenderten Outputs über die bestehenden Writer-Drifts (kein neuer
  Mechanismus). Fehlender Pin/Checkout/path escape abbrechen bereits in der Config-Validierung
  (IC-1) mit Exit 1.
- **`sync_error_count`:** Regel-Kollision (`log.error`) zählt als ERROR des Laufs (Muster Stage-6
  Ownership-Errors, `cli_commands.py:2607-2612`, `provider_rule_errors` `:536`); `--check`
  liefert dann Exit 1.
- **Idempotenz:** Zwei Syncs mit identischem Pin/agent-meta-Version schreiben byte-identisch
  (Content-Vergleich, keine mtime).

### IC-9 — Trust-Boundary (Doku-/Test-Kontrakt, F7)

- **Doku:** `docs/guides/features/family-canon.md` dokumentiert: Opt-in durch Mitglied
  (`family:`), Review-Verantwortung des Kanon-Owners (PR/Tags), technische Gates (Containment,
  Pin==Checkout ERROR, Klassen-Allowlist, Präfix-Namespace, Roster-WARN, Provenance), kein
  `approved`-Zentralgate, Restrisiko Supply-Chain (wie project-owned Rules), Rollback per Key.
- **Tests:** AC-19/AC-20 belegen (a) ohne Key byte-identisch, (b) fehlender Checkout/Pin/Path
  Escape brechen laut ab, (c) Kanon-Datei außerhalb Allowlist wird ignoriert + WARN, (d) keine
  `hooks`/`commands`/Rollen-Rendering aus dem Kanon.
- **Doku-Nachtrag Layer-Modell:** `docs/architecture/01-layer-model.md` erhält unter
  „Ordner-Tiefe ist keine Layer-Priorität" (`:17-45`) einen Satz: Familie ist eine **Quelle** im
  Rules-/Content-Kanal, keine Prioritätsstufe; Prioritätstabelle `:32` unverändert.
- **ADR:** `docs/adr/0012-family-content-channel.md` (MADR minimal, Kontext = Concept F1/F3/F7,
  Entscheidung = Inhaltskanal + gepinnter Checkout + Provenance, Konsequenzen = kein Layer,
  Pin-Bump-PR, Trust beim Mitglied).

### IC-10 — Doku und Trace

- **Guide:** `docs/guides/features/family-canon.md` — Kanon-Layout (`rules/`, `snippets/`,
  `contracts/`, `family.yaml`), Member-Config-Beispiel, Pin-Bump-PR-Ablauf, Provenance-Format,
  `--check`/`--validate`-Verhalten, Rollback.
- **ADR:** `docs/adr/0012-family-content-channel.md`.
- **Layer-Modell:** Hinweis in `docs/architecture/01-layer-model.md`.
- **`docs/INDEX.md`:** neue Spec-Zeile (`specs/2026-12-17-family-layer-877-spec.md`, Status
  `APPROVED (2026-12-17)`), Concept-Zeile auf `APPROVED (2026-12-17)`; Guide-/ADR-Eintrag nach
  Index-Politik (`doc-index-freshness`).

## Datenfluss

1. **Deklaration (Mitglied):** `.meta-config/project.yaml`:
   ```yaml
   family:
     slug: ha-gauge
     canon: https://github.com/org/ha-gauge-canon
     member: ha-go-gauge
     checkout: external/ha-gauge-canon
     pinned_commit: "<40-hex sha>"
     classes: [rules, snippets, contracts]
   ```
   Der Kanon liegt als Submodul/gepinnter Checkout unter `external/ha-gauge-canon` im Mitglied.
2. **Config-Load:** `_validate_family` (IC-1) prüft Shape, Pfad-Containment, Checkout-Existenz,
   Pin-Format und Pin==Checkout. Fehler: `ERROR: <config_path>: family: …` + Exit 1. Ohne Key:
   sofortige Rückkehr, keine Dateisystem-/Git-Zugriffe.
3. **Resolver (Sync-Zeit):** `resolve_family_sources` liest `family.yaml`, prüft Identität
   (Slug/Canon-Referenz), gibt Roster-Mismatch als WARN aus, liest `git rev-parse HEAD` einmal
   (Timeout ≤5 s), klassifiziert Kanon-Dateien nach Verzeichnis-Allowlist (`rules/`, `snippets/`,
   `contracts/`), ignoriert alles andere mit WARN. Kein Netzwerk, kein Auto-Clone.
4. **Rendering (provider-neutral):**
   - **Rules:** `collect_rule_sources` hängt den Family-Slot nach `3-project` an; Output-Name
     `<slug>-<file>`, Kollision = ERROR + Family-Eintrag deterministisch übersprungen; Writer
     verteilen über `rules_read_channels`; `RuleSource.read_text` stempelt Frontmatter
     `family-source` + Kopfzeile.
   - **Snippets:** `build_variables` setzt `FAMILY_<STEM>_BLOCK` (Kopfzeile + Body) und
     `FAMILY_SOURCE`; nur explizit referenzierende Templates/Extensions erhalten den Inhalt.
   - **Vertrags-Daten:** `render_family_contracts` schreibt `.meta-config/family/<name>.json` +
     `<name>.meta.yaml` mit Sidecar (`family-source`, `pin`, `sha256`) und Managed-Index.
5. **Persistenz/Zustand:** kein eigener Zustand außer den gerenderten Artefakten und dem
   Managed-Index; Zustand der Quelle = Pin in der Config + Kanon-Checkout. `--check` ist Dry-Run
   (Would-be-Write-Vergleich) und schlägt bei jeder Abweichung/ERROR fehl (Exit 1). Der neue
   Consistency-Check (`check_family`, IC-7) prüft Pin/Frontmatter/Sidecar gegen den Checkout.
6. **Fehlerpfade:** fehlender Key ⇒ Kanal aus, Ausgabe byte-identisch zu heute. Fehlender
   Checkout/Pin/Mismatch/Pfad außerhalb ⇒ Abbruch mit Handlungsanweisung (ERROR). Rules-Kollision
   ⇒ `--validate`/CI rot; Render nutzt deterministisch die Framework-Quelle. Unbekannte
   Snippet-Variable ⇒ `--validate` ERROR. Vertrags-Datei invalide ⇒ ERROR. Späterer
   Rollen-Stem-Konflikt (nicht v1) ⇒ `--validate` ERROR, Render nutzt `2-platform` (F4).

## Acceptance Criteria

Jede AC ist Given/When/Then und testbar; jede referenziert ihren Interface-Contract.

| ID | Given / When / Then | Contract |
|---|---|---|
| AC-1 | Given ein Projekt ohne `family:`; When `sync.py` läuft; Then ist jede Ausgabe (Agents, Rules, Kontext, Gitignore, Sidecars) byte-identisch zu heute (bestehende Goldens, keine Rebaseline). | IC-1/IC-5/IC-6 |
| AC-2 | Given `family:` mit gültigem `slug`, `canon`, `pinned_commit`; When Config geladen wird; Then akzeptiert das Schema den Block und `_validate_config` kehrt ohne Fehler zurück. | IC-1 |
| AC-3 | Given `family.slug` verletzt `^[a-z][a-z0-9-]*$` oder `pinned_commit` ist kein 40-hex-SHA; When Config geladen wird; Then Exit 1 mit `ERROR: <config_path>: family: …` und kein Write. | IC-1 |
| AC-4 | Given `checkout` ist absolut oder enthält `..` oder ein Symlink führt aus `project_root` heraus; When Config geladen wird; Then Exit 1 (`family.checkout-invalid`), kein Write. | IC-1/IC-2 |
| AC-5 | Given Checkout-Verzeichnis fehlt; When `--validate`/Sync läuft; Then Exit ≠ 0 mit `family.checkout-missing` und Handlungsanweisung (`git submodule update --init …`), kein Auto-Clone. | IC-1/IC-2 |
| AC-6 | Given Checkout-HEAD ≠ `pinned_commit`; When Sync/Config-Load läuft; Then Exit ≠ 0 (`family.pin-mismatch`) mit `actual`/`expected`; kein Write. | IC-1/IC-7 |
| AC-7 | Given Mitglied `project.name` (oder `member`) fehlt in `family.yaml: members`; When Sync läuft; Then WARN `family.roster-mismatch` mit beiden Werten und Exit 0 (sofern keine anderen Fehler). | IC-2/IC-7 |
| AC-8 | Given `family.yaml: family` oder `canon` weicht von der Deklaration ab; When Validierung läuft; Then ERROR `family.identity-mismatch`, Exit ≠ 0. | IC-2/IC-7 |
| AC-9 | Given `<canon>/rules/entity-naming.md`; When Rules gesammelt/gerendert werden; Then existiert eine Rule mit Output-Name `ha-gauge-entity-naming.md`, `layer == "family"`, und der verteilte Inhalt enthält `family-source: "…@…@<sha>"` und `> Family-Source: …`. | IC-3/IC-4 |
| AC-10 | Given Family-Rule-Outputname kollidiert mit Framework-/Projekt-Rule; When `collect_rule_sources` läuft; Then wird der Familien-Eintrag übersprungen, Framework-Quelle bleibt, `log.error`/`--validate` meldet `family.rule-collision` ERROR. | IC-3/IC-7 |
| AC-11 | Given eine Family-Rule läuft auf einem Provider mit `rules_read_channels: skills`; When synchronisiert wird; Then erscheint die Rule im Skill-Kanal desselben Providers (über bestehende Writer) und nicht hart in `.claude/rules/`. | IC-3 |
| AC-12 | Given `<canon>/snippets/entity-naming.md`; When `build_variables` läuft; Then enthält `variables` den Schlüssel `FAMILY_ENTITY_NAMING_BLOCK` mit Kopfzeile `> Family-Source: …` + Body und `FAMILY_SOURCE` = provenance; `AGENT_BLOCK_SNIPPETS` bleibt unverändert (11 Einträge). | IC-5 |
| AC-13 | Given ein Template/Extension referenziert `{{FAMILY_FOO_BLOCK}}`, aber `<canon>/snippets/foo.md` fehlt; When `--validate` läuft; Then ERROR `family.unknown-snippet-variable`; ein definierter Verweis wird korrekt substituiert. | IC-5/IC-7 |
| AC-14 | Given `<canon>/contracts/entities.yaml` mit Mapping; When Sync läuft; Then werden `.meta-config/family/ha-gauge-entities.json` (sortierte, 2-Space-JSON + Trailing-Newline) und `.meta-config/family/ha-gauge-entities.meta.yaml` mit `family-source`, `pin`, `sha256` geschrieben; der sha256 entspricht den JSON-Bytes. | IC-6 |
| AC-15 | Given Vertrags-Quelle kein Mapping/ungültig; When Sync/Validierung läuft; Then ERROR `family.contract-invalid`, Exit ≠ 0, keine harte/teilweise Ausgabe dieser Datei. | IC-6/IC-7 |
| AC-16 | Given Familie mit `contracts/` war synchronisiert, dann Pin-Bump (gleiches Datenergebnis) oder Key entfernt; When erneut gesynct wird; Then sind kein Pin-/Provenance-Change an nicht geänderten Artefakten bzw. Key-Entfernen entfernt alle zuvor managed Family-Artefakte; fremde Dateien in `.meta-config/family/` bleiben unberührt (WARN). | IC-6/IC-8 |
| AC-17 | Given Checkout/Pin unverändert, aber `.meta-config/family/<name>.json` fehlt oder weicht ab; When `sync.py --check` läuft; Then Exit 1 und der Report nennt die ausstehende Materialisierung; bei allem aktuell Exit 0. | IC-8 |
| AC-18 | Given gültiger Kanon-Pin; When zweimal gesynct wird; Then sind alle Family-Artefakte byte-identisch (Golden-Test); `managed_block.has_drift`/`stamp_block` bleiben unverändert (`v=` = Body-Hash). | IC-4/IC-8 |
| AC-19 | Given `<canon>` enthält `roles/x.md`, `hooks/x.sh`, `commands/x.md` oder sonstige Dateien außerhalb der Allowlist; When Sync/`--validate` läuft; Then werden sie ignoriert (keine Ausgabe) und als `family.unknown-file` WARN gemeldet. | IC-2/IC-7 |
| AC-20 | Given `family:`-Block vorhanden; When `--validate` läuft; Then enthält der Consistency-Report alle Family-Findings mit stabilen IDs (ERRORS auf Exit 1, WARN/INFO auf Exit 0) und keine Discovery-/Rollen-Findings aus dem Family-Kanal. | IC-7 |
| AC-21 | Given Projekt nutzt `rules:`-Deklarationen (`3-project`); When Familie zusätzlich aktiv ist; Then bleibt der project-owned Kanal (`.claude/3-project/rules`, `ProjectRule`, Managed-Index) unverändert und Family-Rules hängen in `collect_rule_sources` nach `3-project` an. | IC-3/IC-8 |
| AC-22 | Given `family:`-Key gesetzt; When geprüft wird; Then ändert sich die Prioritätstabelle in `01-layer-model.md:32` nicht, kein neuer Layer-Ordner existiert, und `discovery.py`/`frontmatter.collect_sources` sind unverändert (Diff leer). | IC-9 |
| AC-23 | Given Ein Kanon-Lauf mit `family:`; When `sync.py` läuft; Then wird genau ein `git rev-parse` je Checkout ausgeführt (≤5 s Timeout), kein `git clone`/`fetch`, und kein Provider-Name im Family-Code (Provider-Literal-Check grün). | IC-2/IC-3 |
| AC-24 | Given `--validate` auf Mitgliedsrepo; When ein Fehler in Kanon-Identität oder Checkout/Pin vorliegt; Then Exit ≠ 0 und der Report nennt die betroffene Datei/Deklaration; ADR 0012, Guide- und Layer-Doku sowie `docs/INDEX.md`-Zeile sind vorhanden. | IC-7/IC-9/IC-10 |

## Dateiliste und Größenklasse (XL)

| # | Datei | Status | Änderung |
|---|---|---|---|
| 1 | `scripts/lib/family.py` | neu | Resolver, `FamilyDeclaration`/`FamilySource`/`FamilyRoster`, `validate_family_config`, `validate_family_identity`, `resolve_family_sources`, Provenance-Helfer (`apply_family_provenance`, `render_family_snippet_block`), `qualify_rule_name`, `check_family_collisions` (IC-2/IC-3/IC-4) |
| 2 | `scripts/lib/family_contracts.py` | neu | `normalize_contract_data`, `render_family_contracts`, Sidecar/Managed-Index (IC-6) |
| 3 | `scripts/lib/consistency/family.py` | neu | `check_family`, `check_family_provenance`, Finding-IDs (IC-7) |
| 4 | `scripts/lib/config.py` | geändert | `_validate_family` + Aufruf (`:1409`); `_build_family_variables` + Aufruf in `build_variables` (nach `:5072`) |
| 5 | `scripts/lib/rules.py` | geändert | `RuleSource.provenance`/`layer="family"`, `collect_rule_sources(log=)`, `_add_family_rule_sources`, `check_family_collisions` (IC-3) |
| 6 | `scripts/lib/sync_pipeline.py` | geändert | Family-Contract-Materialisierung + Resolver-Aufruf im Top von Stage 6 neben `sync_project_rules` (`:1631-1643`) (IC-8) |
| 7 | `scripts/lib/cli_commands.py` | geändert | Family-Findings in `--validate`-Report/`consistency_errors` (IC-7) |
| 8 | `scripts/consistency-check.py` | geändert | Import + Aufruf `check_family` bei vorhandenem `project_root`/`config` (IC-7) |
| 9 | `config/project-config.schema.json` | geändert | Root-Property `family` (IC-1) |
| 10 | `docs/adr/0012-family-content-channel.md` | neu | ADR (F1/F3/F7, IC-9) |
| 11 | `docs/guides/features/family-canon.md` | neu | Anwender-Guide (IC-10) |
| 12 | `docs/architecture/01-layer-model.md` | geändert | Hinweis „Familie = Quelle, keine Stufe" (IC-9) |
| 13 | `docs/INDEX.md` | geändert | Spec-Zeile, Concept-Status, ADR-/Guide-Seite |
| 14 | `tests/test_family_schema.py` | neu | IC-1/AC-2..AC-4 |
| 15 | `tests/test_family_resolver.py` | neu | IC-2/AC-5..AC-8 |
| 16 | `tests/test_family_rules_channel.py` | neu | IC-3/IC-4/AC-9..AC-11 |
| 17 | `tests/test_family_project_rules_no_regression.py` | neu | IC-3/IC-8/AC-21/AC-23 |
| 18 | `tests/test_family_snippets.py` | neu | IC-5/AC-12/AC-13 |
| 19 | `tests/test_family_contracts.py` | neu | IC-6/AC-14..AC-16 |
| 20 | `tests/test_family_drift_check.py` | neu | IC-8/AC-17/AC-18 |
| 21 | `tests/test_family_validation.py` | neu | IC-7/AC-19/AC-20/AC-24 |
| 22 | `tests/test_family_containment.py` | neu | IC-1/IC-2/AC-4/AC-5/AC-23 |
| 23 | `tests/test_family_identity.py` | neu | IC-2/IC-7/AC-7/AC-8 |
| 24 | `tests/test_family_provenance_stability.py` | neu | IC-4/AC-9/AC-18 |
| 25 | `tests/test_family_sync_idempotence.py` | neu | IC-6/IC-8/AC-16/AC-17 |
| 26 | `tests/test_family_docs_contract.py` | neu | IC-9/IC-10/AC-24 |

**Summe:** 26 Dateien (3 neue Lib-/Consistency-Module, 13 neue Testdateien, 1 Guide, 1 ADR,
8 Änderungen: 6 Code/Schema + 2 Doku-Index/Layer-Modell). **Größenklasse XL** (Plan-Vorgabe `:178`,
Concept-Band 23–34 ±30 %).
Nicht geändert: `scripts/lib/managed_block.py`, `scripts/lib/discovery.py`,
`scripts/lib/frontmatter.py`, `scripts/lib/rule_channels.py`, `scripts/lib/skills.py`,
`scripts/lib/io.py`, `agents/**`, `rules/**` (0 Framework-Templates).

## Offene Fragen + Risiken

### Offene Fragen

**Keine offenen User-Fragen in v1:** O1–O9 sind bindend entschieden (2026-12-17), F1–F7 sind
festgelegt, B1-a ist bei #958 S5-T3 verortet. Nicht offen, sondern ausdrücklich zurückgestellt:
- Familien-Rollen und Stem-Kollisionsregel (späterer Ausbau mit neuer Entscheidung, O4/F2).
- `ActiveSet.sources = family` (Context-Profiles-Spec Q31, `:2600`; nicht v1).
- Tag-/Versionierungsschema des Kanon-Repos selbst (O8: Tags im Kanon, Mitglied pinnt Commit).
- `hooks`/`commands` im Kanon (O7: ausgeschlossen).
- Meta-maintainer-`approved`-Gate für Kanons (F7: bewusst nicht; Trust beim Mitglied/Kanon-Owner).

### Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | Zwei Gates (`collect_sources` Rollen, `collect_rule_sources` Rules); spätere Rollen-Erweiterung berührt 12 Consumer | v1 ändert nur das Rules-Gate; Rollen-Gate bleibt unberührt; `test_family_project_rules_no_regression` / `test_family_validation` als Guard | gering in v1 (mittel mit Rollen) |
| **R2** | 18 `based-on`-Pins und Rollen-Stem-Eindeutigkeit (ADR 0009 D2) brechen bei späteren Familien-Rollen | v1 ohne Rollen; späterer Ausbau nur mit neuer Entscheidung (Stem-Kollision = ERROR) | gering in v1 |
| **R3** | Golden-Churn (`topology-golden/**`, `slimming-golden/**`, `compact-golden/**`, `standalone/agents/**`, `tests/fixtures/ac01-baseline/**`) | Invariante: ohne `family:`-Key byte-identisch; Goldens werden nicht neu baselined, sondern als Regressionsnachweis genutzt (AC-1) | gering |
| **R4** | Multi-Root/Containment: Pfad-Traversal, Symlinks, Schreiben außerhalb Projektwurzel | Checkout innerhalb Mitglied an relativem Pfad (`external/<slug>-canon`), kein „außerhalb"-Modell in v1; relative Pfade, kein `..`/absolut; `realpath` gegen Projektwurzel; Schreibziele nur bestehende Provider-Ausgabepfade + `.meta-config/family/` | mittel (Konvention, keine Security-Boundary) |
| **R5** | Prioritäts-Doku-Widerspruch (`rules/2-platform/agent-meta-architecture.md:9-11,25-28` vs. `01-layer-model.md:32`) | Korrektur ist #958 S5-T3 (Spec B1-a, Plan `:803-825`); #877 nennt Abhängigkeit, dupliziert nicht | gering, wenn #958-Korrektur vor #877-Umsetzung landet |
| **R6** | Familien-Fehlentscheidung trifft drei produzierende HACS-Repos | Concept-/Spec-Gates vor Umsetzung; Rollback = Key entfernen, Sync entfernt Artefakte; kein Datenverlust | mittel (Vertrags-/Release-Kosten) |
| **R7** | Offline-/Pin-Verhalten: Sync ohne Netz deterministisch; Pin-Mismatch darf nicht still durchrutschen | Kein Netz-Clone; fehlender Checkout = ERROR; HEAD≠Pin = ERROR; `git rev-parse` einmal, Timeout ≤5 s | gering |
| **R8** | Provenance vs. Byte-Stabilität (Q14): Marker/Header ändern Goldens | Provenance nur für Mitglieder mit Key; `v=` bleibt Body-Hash (F5/O5); Kopfzeile/Frontmatter nur für Family-Artefakte | gering |
| **R9** | `ActiveSet.sources = family` in Context-Profiles-Spec nur vorregistriert (Q31 `:2600`) | Familien-Rules materialisieren als normale Rules im bestehenden Kanal; Reachability/Anker/`rules_read_channels` greifen unverändert; `sources`-Erweiterung bleibt der Spec vorbehalten | mittel |
| **R10** | Zwei Wahrheiten (Kanon-Roster vs. Opt-in im Mitglied) driften auseinander | Roster-Abgleich als WARN mit beiden Werten; Slug/Canon-Konflikt als ERROR (`validate_family_identity`); kein ERROR für Nicht-Roster-Mitglieder (Forks bleiben möglich) | gering |
| **R11** | Scope-Creep durch Issue-Formulierung („layer analogous to platform") | F1 als ADR 0012 festgehalten; jede Rollen-Erweiterung braucht neue Entscheidung | mittel |
| **R12** | Trust-Boundary/Supply-Chain: Familien-Rules landen auto-geladen im Agenten-Kontext | F7: Opt-in = Vertrauenserklärung, Kanon-Review/Tags beim Owner, Containment, Pin==Checkout ERROR, Klassen-Allowlist, Präfix-Namespace, kein `hooks`/`commands`; Restrisiko wie project-owned Rules | mittel (bewusst akzeptiert, dokumentiert) |
| **R13** | Snippet-/Vertrags-Daten-Konsum ohne Abnehmer: neue Routen könnten ungenutzt bleiben/Drift erzeugen | Nur gerenderte Artefakte mit Provenance; `--check` erkennt fehlende/abweichende Materialisierung; Snippet nur auf explizite Template-Referenz; `family.snippet-unused` INFO | gering |
| **R14** | Settings-Validierung (IC-1) läuft bei jedem Config-Load — ein fehlender Checkout blockiert auch Lese-Kommandos | Gewollt fail-closed (O3/Ziel Z5); Meldung nennt exakte Handlungsanweisung (Submodul-Init / Checkout-Befehl); kein Auto-Clone | gering |

**Eskalationsvorschlag:** Kein Blocker für die Plan-Stufe. Offene technische Detailentscheidungen
(z. B. exakte YAML-Schlüsselreihenfolge im Sidecar, Format `apply_family_provenance` bei
mehrzeiligem Frontmatter) sind innerhalb der ICs deterministisch festgelegt und bedürfen keiner
User-Entscheidung.

## Traceability

- **Concept:** `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md`
  (`concept-id: CONCEPT-family-layer-877`, Rev. 2, APPROVED 2026-12-17). Übernommener Anker:
  `SPEC-family-layer-877`.
- **Review:** `docs/reviews/2026-12-17-family-layer-877-review.md` (Runde 1, CHANGES_REQUESTED),
  `docs/reviews/2026-12-17-family-layer-877-review-round2.md` (Runde 2, APPROVED; RVW-FAM877-19
  §1-Wortlaut, RVW-FAM877-20 O9-Plan-Zeilen, RVW-FAM877-21 `build_variables`-Anker — alle drei in
  Concept/Plan nachgezogen).
- **Vorregistrierte Wechselwirkung:** `docs/specs/2026-10-11-context-profiles-spec.md:2600` (Q31).
- **Abhängigkeit B1-a:** `docs/plans/2026-12-14-project-roles-958-plan.md:803-825`, Spec
  `docs/specs/2026-12-14-project-roles-958-spec.md` §2.1.
- **Vorgänger-Spec #820:** `docs/specs/2026-12-13-domain-subfolders-820-spec.md` N4 (`:138-140`),
  OQ-7 (`:758`).
- **Plan:** `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90, :174-178`.

## Trace-Anker

`spec-id: SPEC-family-layer-877`

## Anhang A: geprüfte Anker (Stand 2026-12-17, Worktree `feat/877-family-layer-impl`, Basis `main @ 39db339b`)

- `config/project-config.schema.json:7` (Root `properties`), `:4023` (`additionalProperties: true`),
  `:4564-4615` (`projectRule`, `source`-Pattern `:4574-4583`), `:195-221` (`project` mit
  `required: name/prefix/short`).
- `scripts/lib/config.py:682` (`load_config` → `_validate_config`), `:1305-1332`
  (`_validate_project_rules`), `:1409` (Aufruf `_validate_project_rules` in `_validate_config`),
  `:4713-4729` (`AGENT_BLOCK_SNIPPETS`), `:4732-4816` (`_build_snippet_variables`), `:4930`
  (`def build_variables`), `:5072` (Aufruf `_build_snippet_variables`).
- `scripts/lib/rules.py:54` (`PROJECT_RULES_DIR`), `:364-388` (`RuleSource`), `:399-429`
  (`collect_rule_sources`; vier Quellen), `:427` (letzter Slot `3-project`), `:431-508`
  (`_add_*`-Helfer, `_add_project_rule_sources` `:497-508`), `:1122-1163` (`sync_project_rules`),
  `:1811`, `:1889` (`rules/{layer}/{output_name}`-Labels).
- `scripts/lib/sync_pipeline.py:1631-1643` (`sync_project_rules` im Top von Stage 6), `:1568`
  (`_sync_stage_per_provider`), `:1784` (`rules_read_channels`-Nutzung), `:1356-1362`
  (`collect_rule_sources`).
- `scripts/lib/rule_channels.py:1-73` (`rules_read_channels`-Helfer).
- `scripts/lib/managed_block.py:8-9, 16-21, 32-39, 42-46, 49-60` (`v=` = Body-Hash,
  `stamp_block`/`has_drift`).
- `scripts/lib/skills.py:152-177` (`check_pinned_commits`), `:180-193` (`get_skill_commit`,
  `git rev-parse` Timeout 5 s).
- `scripts/sync.py:740-744` (`--check` Dry-Run, Exit 1 bei Abweichung/ERROR).
- `scripts/consistency-check.py:47-95` (Importe), `:256-293` (`_per_file_findings`/
  `_discovery_contract_checks`), `:453-518` (`run_checks` mit `project_root`/`config`).
- `scripts/lib/consistency/config_unknown_keys.py:23-65` (Schema-abgeleitete bekannte Top-Level-
  Keys; neuer `family`-Key wird automatisch anerkannt).
- `scripts/lib/cli_commands.py:165-208` (`_run_consistency_checks`), `:2148-2177`
  (`_handle_validate`), `:2467-2469` (`--validate-config-only`), `:536` (`provider_rule_errors`),
  `:2607-2612` (`written_paths`-Tracker).
- `scripts/lib/discovery.py` (`MAX_DEPTH = 1`, unverändert), `scripts/lib/frontmatter.py:627-668`
  (`collect_sources`, unverändert).
- `docs/architecture/01-layer-model.md:17-45` (Ordner-Tiefe keine Priorität; Tabelle `:32`).
- `docs/adr/0009-domain-subfolders.md:127-133` (D12), `:181-183`.
- `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:37, :90, :174, :178`
  (O9-nachgezogen).
- `docs/specs/2026-10-11-context-profiles-spec.md:2600` (Q31).
- `docs/plans/2026-12-14-project-roles-958-plan.md:803-825` (B1-a).
