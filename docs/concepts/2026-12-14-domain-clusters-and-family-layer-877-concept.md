# Domain-Cluster und Familien-Layer (#877) — Concept

> Status: PROPOSED
> concept-id: CONCEPT-family-layer-877
> Datum: 2026-12-14
> Block: I-820-877 (Phase I, `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90`, `:176`; User-Freigabe I-N11)
> Issue: #877 (offen, 0 Kommentare, Labels `enhancement`, `design`). Der 820-Teil ist geliefert (PR #1575, `scripts/lib/discovery.py`, `config/domains.yaml`); dieser Text behandelt ausschließlich den 877-Teil.
> Abgrenzung: ADR 0009 (`docs/adr/0009-domain-subfolders.md`) entscheidet die Domänen-Mechanik, **nicht** #877 (`:5` „Abgrenzung #877 (N4)"; D12 `:127-133`). Offene Familien-Mechanik bleibt Gegenstand dieses Concepts.
> Vorgänger-Spec: `docs/specs/2026-12-13-domain-subfolders-820-spec.md` — N4 `:138-140` („Familien-Schicht selbst ist eigener Spec-Teil"), OQ-7 `:758` („benannt, nicht gebaut").
> Trace: `concept-specifier` übernimmt bei Freigabe den Anker unverändert als `spec-id: SPEC-family-layer-877`.

## 1. Problem / Motivation

**Symptom.** Ein Familien-Kanon (Entity-Namen, Attribute, Units, Options) muss heute **von Hand in jedes Mitgliedsrepo kopiert** werden. Das Issue benennt den Use Case: `ha-go-gauge`, `ha-command-gauge`, `ha-gauge-standard` teilen einen **bindenden** Entity-Kanon (Namen, Attribute, Einheiten, Options) — drei produzierende HACS-Repos, die ihn jeweils selbst halten.

Daraus folgen drei Defekte:

- **N Repos × M Änderungen.** Eine neue Unit oder ein umbenanntes Attribut ist ein manueller Edit in jedem Mitgliedsrepo. Die Zahl der Kopien wächst linear mit der Familie, die Zahl der nötigen Edits mit jedem Kanon-Schnitt.
- **Keine Provenance.** Keine Kopie trägt die Herkunft „stammt aus Kanon X@Commit Y"; im Zweifel ist nicht entscheidbar, ob eine Abweichung Absicht (lokale Ergänzung) oder Drift (vergessene Kopie) ist.
- **Drift ohne Signal.** Weil Kopien byte-gleich aussehen, meldet kein Check die veraltete Kopie. Der Schaden tritt beim Konsumenten auf (HACS-Entity-Vertrag bricht), nicht im Repo, das die Änderung vergessen hat.

**Warum jetzt.** #820 hat die Fähigkeit geliefert, Rollen in genau einer Domänenebene zu discoveren (`MAX_DEPTH = 1`, `scripts/lib/discovery.py:42`) und die Discovery auf **ein** Gate zu ziehen (`frontmatter.collect_sources`, `:648-668`). Damit existiert erstmals ein definierter Andockpunkt, an dem eine zweite Quelle eingehängt werden könnte, ohne 12 Consumer einzeln zu ändern. #877 ist laut Plan ausdrücklich der verbleibende Teil des Blocks.

**Begriffs-Klärung (für dieses Concept verbindlich).** Eine „Familie" ist eine Menge von Repos mit **einem gemeinsamen Inhalts-Kanon** (Dokumente, Regeln, Vertrags-Daten) und **nicht** eine Plattform (kein Provider, keine Tool-Oberfläche, keine Vorrangstufe). Diese Unterscheidung ist die tragende Annahme des Concepts und in Abschnitt 4 gegen die Issue-Formulierung „analogous to the existing platform layer" abgewogen.

## 2. Ist-Zustand (verifiziert gegen den Arbeitsstand 2026-12-14)

**Kein Träger für Familien-Inhalte:**

| Prüfung | Befund | Beleg |
|---|---|---|
| `agents/`-Layer | genau `0-external/`, `1-generic/`, `2-platform/` — **kein** `3-project/` | Verzeichnislisting; `frontmatter.py:640` („currently unused … by design") |
| Family-/Subplatform-Keys in `config/` | **0** (Grep auf `family`, `subplatform`, `canon` liefert nur das Wort „canonical" in anderen Kontexten) | Grep über `config/` |
| External Skills | verteilen Agenten-Wrapper **plus** das Skill-Verzeichnis (bis zu neun Zusatzdateien je Skill), per Submodul/Clone + `pinned_commit` + Zwei-Gate (`approved`/`enabled`) | `docs/guides/features/external-skills.md:10-36`; `scripts/lib/skills.py:144-167, 336-350, 495-534` |
| `projectRule.source` | **projektrelativ** (Schema-Pattern verbietet absolute Pfade) | `config/project-config.schema.json:4407-4416` |
| Root-Schema | `additionalProperties: true` — ein unbekannter Top-Level-Key wird **nicht** abgelehnt (er wird nur nicht validiert) | `config/project-config.schema.json:3857` |
| Rules-Discovery | unverändert für `rules/` (keine Domänen, keine Familien-Quelle) | Spec #820 N3 `:136-137` |

**Provenance, die heute schon existiert und wiederverwendbar ist:**

- Generierte Agenten tragen ihre Herkunft im Frontmatter: `based-on: 1-generic/developer.md@4.9.1` und `generated-from: 2-platform/agent-meta-developer.md@2.0.5` (gemessen: `.claude/agents/developer.md:4,18`).
- Der Managed-Block-Replacer kennt bereits einen id-basierten Marker **mit Hash**: `<!-- <id>:managed-begin v=<hash> -->` (`scripts/lib/managed_block.py:19,46`). Ein Familien-Block kann dieselbe Mechanik nutzen, ohne neue Marker-Semantik zu erfinden.

**Prioritäts-/Layer-Modell:** `docs/architecture/01-layer-model.md:17-42` hält fest: der Layer ist die erste Pfadkomponente, Ordnertiefe ist **keine** Layer-Frage, Priorität `0-external < 1-generic < 2-platform < 3-project` (`:32`). **Widerspruch in der Doku (gemessen):** `rules/2-platform/agent-meta-architecture.md:9-11` nennt `0-external` „Höchste Priorität" und die Kette `1 → 2 → 3 → 0` (`:25-28`) — das ist mit `:32` des Layer-Modells nicht vereinbar. Solange dieser Widerspruch steht, ist die Frage „wer gewinnt bei gleicher Rolle gegen `2-platform`?" nicht beantwortbar; er muss **vor** einer vierten Quelle korrigiert sein.

**Vorregistrierte Wechselwirkung:** `docs/specs/2026-10-11-context-profiles-spec.md:2600` (Q31) hält bereits fest, dass `ActiveSet.sources` den Wert `family` erhalten würde und Familien-Rules Reachability, Anker und `rules_read_channels` unterliegen. Diese Spec ist nicht umgesetzt; ein Familien-Kanal muss ihren Kontrakt respektieren, nicht neu definieren.

**Plan-Lage (Widerspruch, für die Freigabe relevant):** `2026-11-11-phase-i-features-concept.md:90` nennt als Artefakt `domain-clusters-and-family-layer-820-877.md`, während derselbe Plan `:174` „kein Concept" und `:178` „Concept in Teilen" schreibt. Kein Familien-Concept existiert bislang in `docs/concepts/`. Dieses Dokument schließt genau diese Lücke; die Plan-Zeilen werden bei der Freigabe nachgezogen (Offene Entscheidung O9).

## 3. Ziel / Nicht-Ziele

**Ziel**

1. **Eine Änderungsstelle** für den Familien-Kanon (Kanon-Repo), unabhängig von der Zahl der Mitglieder.
2. **Deterministisches Rendering** in jedes Mitgliedsrepo: gleicher Pin + gleiche agent-meta-Version ⇒ byte-gleiches Ergebnis.
3. **Explizite Provenance** an jedem gerenderten Artefakt (Kanon-Repo, Commit, agent-meta-Version) — maschinenlesbar, nicht nur als Kommentarzeile.
4. **Keine neue numerische Layer-Zeile** (D12, ADR 0009): Domänen sind Ordnertiefe, Familie ist eine **Quelle**, keine Prioritätsstufe.
5. **Fail-closed**: fehlender Pin, fehlender Checkout oder Pfad außerhalb des Kanons ist ein lauter Fehler, kein stiller Skip.

**Nicht-Ziele**

- Neuentwurf oder Neunummerierung des 0/1/2/3-Layer-Modells (D12, `01-layer-model.md:32`).
- Domänen für `rules/`, `hooks/`, `commands` (Spec #820 N3) — Familien-Inhalte sind davon getrennt zu betrachten, nicht als Domänen-Mechanik.
- Physische Migration bestehender Repos oder Verschiebung der 98 flachen Rollen-Objekte (D10).
- Ein Familien-Kanon für **Agenten-Rollen** als v1-Gegenstand (siehe F2 in Abschnitt 6).
- Ein Package-Registry-Betrieb (PyPI/npm-Verteilung) — nur als Option bewertet (4d), nicht als Ziel.

## 4. Optionen mit Trade-offs

### 4a) Neuer numerischer Layer `2.5-subplatform/` oder `3.5-family/` (Issue-Vorschlag)

- **Pro:** wörtlich das, was das Issue vorschlägt; ein Ordner, den jeder kennt; hohe Sichtbarkeit im Repo-Layout; passt in bestehende `agents/`-Denke.
- **Contra:** kollidiert mit **D12** (ADR 0009 `:127-133`: „Ordner-Tiefe ist ausdrücklich keine Layer-Frage"; `:181-183`: Top-Level `3-domain/` abgelehnt). Eine Zwischennummer behauptet eine Vorrangstufe zwischen Plattform und Projekt; damit wäre „Familie gewinnt/verliert gegen `2-platform`" eine **neue** Layer-Aussage, die die Prioritätstabelle (`01-layer-model.md:32`) ändern müsste — und jeden der 12 Discovery-Consumer plus das Provider-Rendering mitzieht (ADR-Blast-Radius `:141-146`). Zusätzlich wäre die Stufe nur für **Agenten-Rollen** wirksam; der eigentliche Bedarf (Entity-Kanon als Inhalt) liegt in Rules/Doku/Vertrags-Daten und würde von einem Rollen-Layer gar nicht adressiert.
- **Bewertung:** **abgelehnt.** Widerspruch zu einer akzeptierten ADR, falsche Achse (Vorrang statt Quelle), und der Nutzen für den Use Case ist nicht belegt.

### 4b) `family:`-Key in `.meta-config/project.yaml` + Kanon-Repo als **zusätzliche Quelle** ohne Layer-Semantik

- **Pro:** additiv — Projekte ohne Key bleiben byte-identisch; keine Prioritätsänderung; Provenance natürlich im Managed Block/Frontmatter; passt zum etablierten Muster „Projekt-Config deklariert Opt-in, Framework rendert" (`rules-preset`, `dod-preset`, `external-skills` Zwei-Gate). Nutzt den einen Discovery-Andockpunkt (`collect_sources`), statt 12 Consumer zu ändern.
- **Contra:** ein neuer Config-Key plus Schema-Eintrag; Multi-Root-Discovery ist neu (heute genau eine Wurzel); die Frage „Familie gegen `2-platform`" muss **explizit** beantwortet werden, weil sie nicht mehr durch die Layer-Reihenfolge „von selbst" beantwortet wird (siehe O4). Braucht eine Containment-Entscheidung für den Kanon-Checkout (R4).
- **Bewertung:** **Träger der Empfehlung.** Es ist die einzige Option, die D12 einhält **und** den Use Case (Inhalt, nicht Rolle) trifft.

### 4c) External-Skill-Mechanik auf Rules/Content erweitern

- **Pro:** Mechanik existiert vollständig: Submodul/Clone unter `external/`, `pinned_commit`, Ahead-of-Pin-Warnung (`skills.py:144-167`), Zwei-Gate-Freigabe, Kopie ganzer Skill-Verzeichnisse (`:495-534`); Provenance-/Drift-Prüfungen sind anschlussfähig. Kein neues Konzept für Pinning und Offline-Verhalten nötig.
- **Contra:** die Mechanik ist **pro Skill opt-in** gedacht (einzelne Skill-Namen, Wrapper-Agent je Skill) und kennt **keine** Priorität, keine Vererbung, keine Teilmengen-Selektion aus einem Kanon („nur `entity/` aus dem Kanon"). Ein Kanon ist ein **zusammenhängender** Inhalt, kein Set unabhängig wählbarer Skills; ein 1:1-Aufsatz würde die Registry mit Kanon-Fragmenten fluten.
- **Bewertung:** **Mechanik übernehmen (Pinning, Offline-Fehlerbild, Zwei-Gate), Semantik nicht** — also Bestandteil von 4b, nicht eigenständig tragfähig.

### 4d) Kanon als versioniertes Paket/Preset statt Repo-Verkettung

- **Pro:** Versionierung ist explizit (`1.4.2`), Update-Propagation ist ein Bump statt eines Commit-Pins; kein zusätzliches Submodul; funktioniert offline über einen Cache; Preset-Muster ist im Repo dreifach etabliert (`rules-preset`/`dod-preset`/`tier-preset`).
- **Contra:** Paket-Distribution braucht eine Registry oder einen Vendoring-Schritt; der Kanon des Use Cases ist **prosaisch** (Doku, Entity-Tabellen, HA-Konventionen) und ändert sich mit dem Repo, nicht mit Release-Zyklen; ein Paket-Release-Gate für drei Mitglieder wäre schwerer als der Nutzen. Ein Paket ist außerdem keine **Quelle im Repo** — Provenance müsste über Paket-Metadaten rekonstruiert werden, nicht über den Dateipfad.
- **Bewertung:** **als Verteilungsform abgelehnt, als Versionierungs-Idee übernommen:** der Kanon bekommt Tags, Mitglieder pinnen einen **Commit** (nicht `main`) — das ist die Paket-Version ohne Registry.

### 4e) Nur Dokumentation/Convention („Kanon per Copy")

- **Pro:** null Code-Risiko; sofort; kein Schema, keine Migration.
- **Contra:** löst keinen der drei Defekte aus Abschnitt 1: keine eine Änderungsstelle, keine Provenance, kein Drift-Signal. Der Status quo **ist** diese Option; sie kostet bereits heute N×M Edits.
- **Bewertung:** **abgelehnt** — sie ist die Problembeschreibung, nicht die Lösung.

### 4f) Familien-Repo **oberhalb** von agent-meta (Wrapper-Submodul, ohne Framework-Änderung)

- **Pro:** benötigt **keine** Änderung an sync.py: Mitglieder binden `family-canon` als Submodul ein, das seinerseits agent-meta pinnt; ein Ort für Kanon **und** Framework-Pin; Update = ein Submodul-Bump je Mitglied.
- **Contra:** verschachtelte Submodule (Familie → agent-meta → extern) sind operativ teuer und in CI/Worktrees fehleranfällig; die Priorität bleibt **undeklariert** (Welche Rules gelten, wenn Rahmen und Familie dieselbe Datei liefern?); es gibt kein deterministisches Rendering in Provider-Oberflächen (`.claude/`, `.gemini/`, `.opencode/` …), weil die Rahmen-Generierung weiterhin nur agent-meta-Inhalte kennt; Provenance in generierten Dateien fehlt.
- **Bewertung:** **abgelehnt als Primärorientierung**, aber als **Fallback** dokumentiert: wenn der Kanon ausschließlich aus Prosa besteht, die Mitglieder ohnehin selbst lesen (z. B. `docs/`-Verweis), ist 4f die billigste Variante — sie erfüllt dann aber Ziel 2 und 3 nicht.

## 6. Empfehlung: Familie als **Inhalts-Kanal** (4b + Pin-Mechanik aus 4c + Tag-Versionierung aus 4d)

**Kernsatz.** Die Familie wird **nicht** als Layer gebaut, sondern als **zweite Inhaltsquelle** neben dem Framework: deklariert in `.meta-config/project.yaml`, aufgelöst zur Sync-Zeit aus einem gepinnten Kanon-Checkout, gerendert in die bestehenden Ausgabekanäle, mit Provenance an jedem Artefakt. Die Prioritätsreihenfolge bleibt unverändert; Familien-Inhalte sind **additiv** und kollidieren nicht über Namensgleichheit, sondern tragen einen Familien-Präfix.

Warum das die Issue-Formulierung erfüllt, ohne ihr zu widersprechen: das Issue verlangt „a subplatform layer … analogous to the existing platform layer", „family's meta/canon repo … or via `.meta-config` (a `family:` / `subplatform:` key)" und „Rendering into every member repo of the family" sowie „Provenance is explicit". Die **Key-Variante** ist im Issue ausdrücklich als Alternative genannt; die **Rendering-** und **Provenance-**Forderungen werden von 4b vollständig erfüllt, die **Layer-Analogie** bewusst nicht (D12).

### Entscheidungen

```
DECISION F1
context: Das Issue schlägt eine numerische Zwischenstufe (2.5/3.5) vor; ADR 0009 D12 verbietet eine neue Layer-Semantik.
choice: Keine neue Layer-Zeile. Familie ist eine Quelle, keine Prioritätsstufe.
alternatives: 2.5-subplatform/ (kollidiert mit D12, ändert Prioritätstabelle, trifft 12 Consumer); 3.5-family/ (dito, zusätzlich Top-Level-Layer, in ADR 0009 :181-183 bereits verworfen).
consequences: Prioritätstabelle und Layer-Modell bleiben wörtlich; die Konfliktfrage wird explizit entschieden statt implizit geerbt (O4); Familien-Inhalte erreichen Rules/Doku, nicht nur Rollen.
```

```
DECISION F2
context: Der Use Case braucht bindenden Entity-Kanon (Namen, Attribute, Units, Options) — Inhalt, keine Rolle.
choice: v1 liefert einen Inhalts-Kanal (Rules, Snippets/Doku-Fragmente, Vertrags-Daten); Familien-Rollen-Templates sind nicht Teil von v1.
alternatives: Familien-Rollen ab v1 (erzeugt sofort die 2-platform-Kollisionsfrage und Rollen-Stem-Eindeutigkeit, ADR 0009 D2); nur Skills (zu grob, siehe 4c).
consequences: kein Eingriff in Rollen-Discovery/`based-on`-Pins (18 gemessen) in v1; der Rollen-Fall bleibt als späterer Ausbau mit dann fälliger Kollisionsregel (O4).
```

```
DECISION F3
context: Wie kommt der Kanon reproduzierbar in ein Mitgliedsrepo, offline und ohne Registry?
choice: Kanon-Repo als gepinnter Checkout (Submodul oder Clone) unter einem Containment-konformen Pfad; Mitglied pinnt Commit explizit.
alternatives: Branch-Tracking (nicht reproduzierbar); Paket-Registry (4d, Verteilungsaufwand); Wrapper-Submodul (4f, kein deterministisches Rendering).
consequences: Update = Pin-Bump-PR je Mitglied (Renovate/Dependabot-fähig); fehlender Checkout ist ein lauter Fehler; Ahead-of-Pin wird gewarnt (Muster `skills.py:144-167`).
```

```
DECISION F4
context: Was passiert, wenn Familien-Inhalt und 2-platform-Inhalt dieselbe Rolle/denselben Namen beanspruchen?
choice: `2-platform` gewinnt für Rollen-Templates immer; Familien-Inhalte tragen einen Familien-Präfix und überlagern nichts. Eine Kollision (gleicher Rollen-Stem) ist ein Validierungsfehler, kein Last-Writer-Wins.
alternatives: Familien-Vorrang (würde D12 faktisch wieder einführen); stiller Last-Writer (macht den Fehler unsichtbar — genau das Muster, das #820 beseitigt hat).
consequences: Die Regel ist ohne neue Prioritätsstufe formulierbar; sie ist prüfbar (`--validate`), nicht nur dokumentiert.
```

```
DECISION F5
context: Wie wird Provenance explizit, ohne byte-stabile Vergleiche zu brechen (Q14 der Context-Profiles-Spec)?
choice: zwei Ebenen — maschinenlesbar im Frontmatter (`family-source: <family>@<repo>@<commit>`), menschenlesbar als Kopfzeile im gerenderten Block; der Managed-Block-Marker nutzt die vorhandene `v=`-Form mit dem Pin als Hash-Input.
alternatives: nur Kommentarzeile (nicht prüfbar); nur Frontmatter (in Rules/Skills nicht überall vorhanden); eigener Marker-Typ (unnötige Zweitimplementierung, `managed_block.py` deckt es ab).
consequences: Drift-Checks können Quelle und Pin vergleichen; Goldens ändern sich einmalig nur für Mitglieder mit Key (Invariante Abschnitt 12).
```

**Zwingende Begleitkorrektur (Teil der Empfehlung, nicht optional):** `rules/2-platform/agent-meta-architecture.md:9-11,25-28` muss auf das Layer-Modell gezogen werden (`0-external` ist eine **eigene Rollenquelle**, kein Vorrang-Glied; Override-Kette `1 < 2 < 3`). Ohne diese Korrektur ist F4 nicht widerspruchsfrei dokumentierbar (R5).

## 7. Bausteine und Schnittstellen (Skizze, unverbindlich — keine Implementierung)

| Baustein | Verantwortung | Berührungspunkt (heute) |
|---|---|---|
| **Config-Block** `family:` | Opt-in, Pin, Inhalts-Selektion | `.meta-config/project.yaml`; Schema `config/project-config.schema.json` (Root `:3857`, `additionalProperties: true`) |
| **Familien-Resolver** | Kanon-Checkout auflösen, Pin prüfen, Inhaltsklassen klassifizieren, Fehlerbild | neu, neben `scripts/lib/skills.py`-Pinning (`:144-167, 336-350`) |
| **Discovery-Andockpunkt** | Nur falls Familien-Rollen später dazukommen (nicht v1): in dieselbe Rollen-Map einspeisen, Konflikt melden | `frontmatter.collect_sources` (`:627-668`), `discovery.iter_role_templates` (`:91`), `MAX_DEPTH = 1` (`:42`) |
| **Render-Kanäle** | Rules, Snippets/Doku-Fragmente (Commands und Hooks nicht in v1, O7) | `scripts/lib/rules.py`, `scripts/lib/config.py` (`build_variables`/Block-Platzhalter), `managed_block.py` |
| **Provenance/Drift** | Quelle+Pin je Artefakt, Abweichung melden | `managed_block.py:19,46`; Muster `based-on`/`generated-from` im Frontmatter |
| **Validierung** | Kollision, unbekannte Familie, Pfad außerhalb Kanon, fehlender Pin | `sync.py --validate`; `consistency/`-Module |

Schnittstellen-Skizze (Signaturen als Denkmodell, keine Zusage):

```python
@dataclass(frozen=True)
class FamilySource:
    name: str            # z.B. "ha-gauge"
    root: Path           # aufgelöster Kanon-Checkout (Pflicht: unterhalb des deklarierten Pfads)
    pinned_commit: str   # voller SHA, nicht "main"
    rules: tuple[Path, ...]
    snippets: tuple[Path, ...]

def resolve_family_sources(config: dict, agent_meta_root: Path, log: SyncLog) -> list[FamilySource]:
    """Leere Liste ohne family:-Key; fail-closed bei fehlendem Checkout/Pin."""

def check_family_collisions(sources: list[FamilySource], roles: Mapping[str, Path]) -> list[str]:
    """Rollen-Stem-Kollision gegen 1-generic/2-platform (F4) — ERROR, nicht Last-Writer."""
```

## 8. Datenfluss

1. Mitgliedsrepo deklariert in `.meta-config/project.yaml`: Familienname, Kanon-Referenz, Pin, gewünschte Inhaltsklassen.
2. `sync.py` löst den Kanon-Checkout auf (Pfad innerhalb des Containment-Bereichs, Pin == HEAD, sonst Fehler/Warnung nach Muster `check_pinned_commits`).
3. Der Resolver klassifiziert Inhalte (Rules / Snippets / Vertrags-Daten) und weist jedem Artefakt eine Zielroute zu; Rollen sind in v1 nicht enthalten (F2).
4. Rendering: Rules → `.claude/rules/` mit Familien-Präfix; Snippets → Block-Platzhalter über `build_variables`; Provenance-Kopfzeile + Frontmatter-Feld werden mitgeschrieben.
5. Persistenz/Zustand: **kein** eigener Zustand im Mitgliedsrepo außer den gerenderten Artefakten; der Pin ist der Zustand. `--check` vergleicht gerenderte Artefakte gegen den Kanon und meldet Abweichungen (Drift), ohne zu schreiben.
6. Fehlerpfade: fehlender Key → Kanal ist aus, keine Ausgabe (byte-identisch zu heute). Fehlender Checkout/Pin → Abbruch mit Handlungsanweisung. Kollision → `--validate` rot, Render nutzt deterministisch die Framework-Quelle.

## 9. Offene Entscheidungen für den User

Jede Frage ist entscheidungsbedürftig (I-N11: „Name/Position der Familien-Schicht, Quelle und Offline-/Pinning-Verhalten"); die Spalte „Vorschlag" ist eine Empfehlung, keine Vorwegnahme.

| ID | Frage | Vorschlag |
|---|---|---|
| **O1** | Name des Keys: `family:` vs. `subplatform:` vs. `canon:` | **`family:`** — deckt sich mit Issue-Sprache und Use Case („ha-gauge-Familie"); `subplatform` importiert Plattform-Semantik und lädt die verbotene Layer-Analogie ein; `canon` beschreibt die Quelle, nicht die Mitgliedschaft. |
| **O2** | Ort/Bezugsform des Kanons: eigenes Repo vs. Submodul vs. Paket | **eigenes Repo, im Mitglied als Submodul/gepinnter Checkout**; Paket nur, wenn der Kanon später ausschließlich Daten ohne Prosa ist. |
| **O3** | Auflösungszeitpunkt: sync vs. runtime | **sync** — deterministisch, offline-fähig, Provenance entsteht beim Rendern; Runtime-Auflösung würde Netz/Checkout zur Laufzeit jedes Agenten verlangen. |
| **O4** | Konfliktregel gegen `2-platform` bei gleicher Rolle | **`2-platform` gewinnt immer; v1 liefert keine Familien-Rollen.** Wird später eine Familien-Rolle gebraucht: Stem-Kollision = ERROR, kein Override. |
| **O5** | Provenance-Form im Managed Block | **Frontmatter-Feld `family-source: <family>@<repo>@<commit>` + Kopfzeile im Block**, Marker über die vorhandene `v=`-Form (`managed_block.py:19,46`). |
| **O6** | Mitgliedschaft im Kanon oder im Mitgliedsrepo deklariert? | **beides, mit klarer Rollenteilung:** Kanon führt den Roster (Wahrheit über die Familie), Mitglied deklariert Opt-in + Pin. Abweichung (Mitglied nicht im Roster) = **WARN**, nicht ERROR — Forks und Test-Mitglieder bleiben möglich. |
| **O7** | Inhaltsklassen in v1 | **Rules + Snippets/Doku-Fragmente + Vertrags-Daten**; **keine** Rollen, `hooks/`, `commands` (jeweils eigener Schnitt mit eigener Begründung). |
| **O8** | Update-Propagation in N Mitglieder | **Tag im Kanon, Commit-Pin im Mitglied, Bump per PR** (Renovate/Dependabot-fähig); kein Auto-Merge, weil der Entity-Vertrag bindend ist. |
| **O9** | Plan-Korrektur (Widerspruch `:90` vs. `:174`/`:178`) | Bei Freigabe die Plan-Zeilen auf den tatsächlichen Artefaktpfad dieses Concepts ziehen; sonst referenziert der Plan ein nicht existierendes Dokument. |

## 10. Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **12 Discovery-Consumer** und Provider-Rendering reagieren unterschiedlich auf eine zweite Quelle (Blast Radius ADR 0009 `:141-146`) | Familien-Rollen in v1 ausgeschlossen (F2); eine Quelle mehr nur im einen Gate `collect_sources`; `tests/test_discovery_single_source.py`-Muster als Guard | gering in v1 (mittel, sobald Rollen dazukommen) |
| **R2** | **18 `based-on`-Pins** (gemessen) und Rollen-Stem-Eindeutigkeit (ADR 0009 D2) brechen, sobald Familien-Rollen dazukommen | v1 ohne Rollen; bei späterem Ausbau Stem-Kollision = ERROR (F4) | gering in v1 |
| **R3** | **Golden-Churn**: `topology-golden/**`, `slimming-golden/**`, `compact-golden/**`, `standalone/agents/**`, `tests/fixtures/ac01-baseline/**` (ADR 0009 AC-15) | Invariante: ohne `family:`-Key byte-identisch; Goldens werden nicht neu baselined, sondern als Regressionsnachweis genutzt | gering |
| **R4** | **Multi-Root-Sicherheit/Containment**: Kanon-Checkout liegt außerhalb des Mitgliedsrepos; Pfad-Traversal, Symlinks, Schreiben außerhalb der Projektwurzel | Kanon-Pfad nur unter dem deklarierten Containment-Bereich; relative Pfade, keine absoluten; `realpath`-Prüfung; Schreibziele ausschließlich bestehende Provider-Ausgabepfade | mittel (Konvention, keine Security-Boundary — wie Repo-Containment selbst) |
| **R5** | **Prioritäts-Doku-Widerspruch** (`rules/2-platform/…:9-11,27` vs. `01-layer-model.md:32`) macht F4 unentscheidbar | Begleitkorrektur ist Teil der Empfehlung, nicht ein Nebenschauplatz; ohne Korrektur keine Freigabe | gering, wenn gekoppelt |
| **R6** | **Familien-Fehlentscheidung trifft drei produzierende HACS-Repos** (ha-go-gauge, ha-command-gauge, ha-gauge-standard — Issuetext) | Concept-Freigabe vor Spec (dieses Dokument); Rollback = Key entfernen, gerenderte Artefakte verschwinden im nächsten Sync; kein Datenverlust | mittel (Vertrags-/Release-Kosten, nicht Code) |
| **R7** | **Offline-/Pin-Verhalten**: Sync ohne Netz muss deterministisch sein; „ahead of pin" darf nicht still durchrutschen | Fehlerbild von `check_pinned_commits` übernehmen (`skills.py:144-167`); fehlender Checkout = Abbruch mit Anweisung, kein Skip | gering |
| **R8** | **Provenance vs. Byte-Stabilität** (Q14 der Context-Profiles-Spec): Marker/Header ändern Goldens | Provenance nur für Mitglieder mit Key; Marker-Form wiederverwenden statt neu erfinden (F5) | gering |
| **R9** | **`ActiveSet.sources = family`** ist in der Context-Profiles-Spec nur vorregistriert (Q31 `:2600`), nicht implementiert; Familien-Rules könnten für Active-Set/Doctor unsichtbar sein | Familien-Rules als normale Rules im bestehenden Kanal materialisieren (dann greifen Reachability/Anker unverändert); `sources`-Erweiterung bleibt der Spec vorbehalten | mittel |
| **R10** | **Zwei Wahrheiten** (Kanon-Roster vs. Opt-in im Mitglied) driften auseinander | Roster-Abgleich als WARN mit beiden Werten (O6); bewusst kein ERROR, um Forks nicht zu blockieren | gering |
| **R11** | **Scope-Creep durch die Issue-Formulierung** („layer analogous to platform") — ein späterer Ausbau schiebt die Layer-Frage wieder auf den Tisch | F1 ist als ADR festzuhalten (Folge-ADR zu ADR 0009); jede Rollen-Erweiterung braucht eine neue Entscheidung, keine stillschweigende Prioritätsänderung | mittel |

## 11. Betroffene Flächen (Schätzung, nicht gemessen)

Die Zahlen sind **Schätzungen** aus der Komponentenliste in Abschnitt 7; gemessene Vergleichsgrößen stehen in Klammern.

| Fläche | Geschätzte Dateien | Anmerkung |
|---|---|---|
| Config-Schema + Loader | 3–4 | `project-config.schema.json` (Root-Key), Loader/Resolver (neu), `howto`/Beispiel-Config |
| Discovery-Multi-Root | 3–5 | `discovery.py`, `frontmatter.collect_sources`, ggf. `config.py`-Auflösung; 12 Consumer bleiben unverändert (gemessen über ADR) |
| Render/Provenance | 5–7 | `rules.py`, `config.py`-Blockvariablen, `managed_block.py`-Nutzung, `generated_file_drift.py`, Frontmatter-Felder |
| Prioritäts-/Kompositionsregel + Doku | 3–4 | `01-layer-model.md`, `rules/2-platform/agent-meta-architecture.md` (Korrektur), neues ADR, `docs/INDEX.md` |
| Tests/Goldens/Szenarien | 10–15 | Discovery-, Schema-, Provenance-, Drift-, Invarianten-Tests; Szenario-Registry (Projekt-Konvention) |
| **Summe** | **25–35 Dateien** | Größenklasse **XL** (Plan-Vorgabe `:178`), Schätzung ±30 % |

## 12. Migrations-Invarianten

1. Kein `family:`-Key ⇒ **byte-identische** Ausgabe wie heute (gleiche Invariante wie `conventions`-Presets). Der Nachweis läuft über die bestehenden Goldens, nicht über neue.
2. Ein neuer Key ist additiv; er ändert keine bestehende Priorität und keine bestehende Rollen-Discovery.
3. Ein Validierungsfehler (Kollision, unbekannter Pin, Pfad außerhalb Kanon) blockiert `--validate`/CI, nicht den Render — Muster #820 D7.
4. Rollback je Mitglied ist der Key: entfernen, syncen, Artefakte verschwinden; kein verwaister Zustand.
5. Bestehende `2-platform`-Overrides und `-ext.md`-Extensions bleiben unberührt.

## 13. Handoff

Nächster Schritt: **`concept-reviewer`** (Critic-Schleife, max. 3 Iterationen), danach **User-Freigabe** (I-N11) und erst dann `concept-specifier` mit `spec-id: SPEC-family-layer-877`.

Nicht Teil dieses Concepts und ausdrücklich der Spec vorbehalten: exakte Config-Feldnamen jenseits von O1, das Schema-Fragment, die Fehlercodes, die Testliste und der Zuschnitt der Render-Kanäle.
