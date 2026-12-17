# Domain-Cluster und Familien-Layer (#877) — Concept

> Status: APPROVED (2026-12-17) — Review-Runde 2 erteilt; Rev. 2 mit RVW-FAM877-19..21 nachgezogen (O1–O9 bindend entschieden)
> concept-id: CONCEPT-family-layer-877
> Datum: 2026-12-14 · Revision: 2026-12-17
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

**Warum jetzt.** #820 hat die Fähigkeit geliefert, Rollen in genau einer Domänenebene zu discoveren (`MAX_DEPTH = 1`, `scripts/lib/discovery.py:43`) und die Rollen-Discovery auf **ein** Gate zu ziehen (`frontmatter.collect_sources`, `:627-668`). Parallel existiert ein **zweites, davon getrenntes Gate** für Rules (`rules.collect_rule_sources`, `scripts/lib/rules.py:399-429`), das bereits vier Quellen in Layer-Reihenfolge sammelt und einen project-owned Rules-Kanal besitzt. #877 dockt für v1 ausschließlich an den **Inhaltskanälen** (Rules, Snippets, Vertrags-Daten; F2/F6/O7) an, **nicht** an der Rollen-Discovery; die Rollen-Discovery bleibt unberührt.

**Begriffs-Klärung (für dieses Concept verbindlich).** Eine „Familie" ist eine Menge von Repos mit **einem gemeinsamen Inhalts-Kanon** (Dokumente, Regeln, Vertrags-Daten) und **nicht** eine Plattform (kein Provider, keine Tool-Oberfläche, keine Vorrangstufe). Diese Unterscheidung ist die tragende Annahme des Concepts und in Abschnitt 4 gegen die Issue-Formulierung „analogous to the existing platform layer" abgewogen.

## 2. Ist-Zustand (verifiziert gegen den Arbeitsstand 2026-12-17)

**Kein Träger für Familien-Inhalte:**

| Prüfung | Befund | Beleg |
|---|---|---|
| `agents/`-Layer | genau `0-external/`, `1-generic/`, `2-platform/` — **kein** `3-project/` | Verzeichnislisting; `frontmatter.py:640` („currently unused … by design") |
| Family-/Subplatform-Keys in `config/` | **0** (Grep auf `family`, `subplatform`, `canon` liefert nur das Wort „canonical" in anderen Kontexten) | Grep über `config/` |
| External Skills | verteilen Agenten-Wrapper **plus** das Skill-Verzeichnis (bis zu neun Zusatzdateien je Skill), per Submodul/Clone + `pinned_commit` + Zwei-Gate (`approved`/`enabled`) | `docs/guides/features/external-skills.md:10-36`; `scripts/lib/skills.py:152-177, 336-350, 430-534` |
| `projectRule.source` | **projektrelativ** (Schema-Pattern verbietet absolute Pfade) | `config/project-config.schema.json:4574-4583` |
| Root-Schema | `additionalProperties: true` — ein unbekannter Top-Level-Key wird **nicht** abgelehnt (er wird nur nicht validiert) | `config/project-config.schema.json:4023` |
| Rules-Discovery | unverändert für `rules/` **als Domänen-Mechanik**; es gibt aber bereits **vier Rules-Quellen** und einen project-owned Rules-Kanal (folgende Zeilen) | Spec #820 N3 `:136-137`; `rules.py:399-429` |

**Bestehende Rules-Kanäle und Gates (Korrektur zu Rev. 1):**

| Baustein | Befund | Beleg |
|---|---|---|
| Rules-Quellen | `collect_rule_sources` sammelt in Layer-Reihenfolge `0-external → 1-generic → 2-platform → 3-project`; spätere Quelle überschreibt gleichnamige frühere; `3-project` wird zuletzt angehängt (sortiert nach Deklarationsname) | `scripts/lib/rules.py:399-429, 497-508` |
| Project-owned Rules (`#1349`) | `ProjectRule`-Kanal mit Materialisierungsverzeichnis `PROJECT_RULES_DIR = ".claude/3-project/rules"` (`rules.py:54`), Sync `sync_project_rules` (`sync_pipeline.py:1639-1643`), Validierung `_validate_project_rules` (`config.py:1305-1332`, Hard-Reject vor jedem Write), Schema `projectRule` (`schema:4564-4615`, `source`/`path` projektrelativ, `channel: rule\|skill`, `embed`, `alwaysApply`, `paths`) | `rules.py:54, 518-532, 1122-1243`; `config.py:1305-1332` |
| Provider-Verteilung | Rules werden **provider-neutral** über die bestehenden Rules-Writer und die Capabilities `rules_read_channels` (`native-rules-dir`, `path-scoped`, `skills`, `embedded`) verteilt; keine Provider-Namen im Code | `scripts/lib/rule_channels.py:1-73`; `sync_pipeline.py:1784` |
| Zwei Gates | (1) **Rollen**-Discovery `frontmatter.collect_sources` (`:627-668`); (2) **Rules**-Discovery `rules.collect_rule_sources` (`:399-429`). Rev. 1 behauptete fälschlich „genau ein Andockpunkt" — es sind zwei getrennte Gates. | `frontmatter.py:627-668`; `rules.py:399-429` |

**Provenance, die heute schon existiert und wiederverwendbar ist:**

- Generierte Agenten tragen ihre Herkunft im Frontmatter: `based-on: 1-generic/developer.md@4.9.1` und `generated-from: 2-platform/agent-meta-developer.md@2.0.5` (gemessen: `.claude/agents/developer.md:4,18`; generiert, nicht eingecheckt).
- Der Managed-Block-Replacer kennt bereits einen id-basierten Marker **mit Hash**: `<!-- <id>:managed-begin v=<hash> -->` (`scripts/lib/managed_block.py:19,46`). `v=` ist der **Body-Hash** (`sha256(body)[:12]`, `:32-39`), `stamp_block` schreibt ihn in den Begin-Marker (`:42-46`), `has_drift` vergleicht `v=` gegen den Body-Hash (`:49-60`). Diese Mechanik wird unverändert wiederverwendet; der Familien-Pin geht **nicht** in `v=` ein (F5).

**Prioritäts-/Layer-Modell:** `docs/architecture/01-layer-model.md:17-42` hält fest: der Layer ist die erste Pfadkomponente, Ordnertiefe ist **keine** Layer-Frage, Priorität `0-external < 1-generic < 2-platform < 3-project` (`:32`). **Widerspruch in der Doku (gemessen):** `rules/2-platform/agent-meta-architecture.md:9-11` nennt `0-external` „Höchste Priorität" und die Kette `1 → 2 → 3 → 0` (`:25-28`). Bindende Korrektur-Fassung (B1-a): `0-external < 1-generic < 2-platform < 3-project`, **`0-external` ist eine eigenständige Quelle, kein Override-Glied**. Die Korrektur ist bereits Eigentum von #958 (Spec „B1-a", Plan Task S5-T3, `docs/plans/2026-12-14-project-roles-958-plan.md:803-825`); #877 nennt sie nur als Abhängigkeit und dupliziert sie nicht (R5).

**Vorregistrierte Wechselwirkung:** `docs/specs/2026-10-11-context-profiles-spec.md:2600` (Q31) hält bereits fest, dass `ActiveSet.sources` den Wert `family` erhalten würde und Familien-Rules Reachability, Anker und `rules_read_channels` unterliegen. Diese Spec ist nicht umgesetzt; ein Familien-Kanal muss ihren Kontrakt respektieren, nicht neu definieren.

**Plan-Lage (Widerspruch, entschieden in O9, erledigt):** `2026-11-11-phase-i-features-concept.md:90` nennt als Artefakt `domain-clusters-and-family-layer-820-877.md`, während derselbe Plan `:174` „kein Concept" und `:178` „Concept in Teilen" schreibt. Dieses Dokument schließt die Lücke; die Plan-Zeilen (`:37`, `:90`, `:174`, `:178`) sind auf den realen Pfad dieses Concepts gezogen (RVW-FAM877-20).

## 3. Ziel / Nicht-Ziele

**Ziel**

1. **Eine Änderungsstelle** für den Familien-Kanon (Kanon-Repo), unabhängig von der Zahl der Mitglieder.
2. **Deterministisches Rendering** in jedes Mitgliedsrepo: gleicher Pin + gleiche agent-meta-Version ⇒ byte-gleiches Ergebnis.
3. **Explizite Provenance** an jedem gerenderten Artefakt (Kanon-Repo, Commit, agent-meta-Version) — maschinenlesbar, nicht nur als Kommentarzeile.
4. **Keine neue numerische Layer-Zeile** (D12, ADR 0009): Domänen sind Ordnertiefe, Familie ist eine **Quelle**, keine Prioritätsstufe.
5. **Fail-closed**: fehlender Pin, fehlender Checkout oder Pfad außerhalb des Kanons ist ein lauter Fehler, kein stiller Skip.

**Nicht-Ziele**

- Neuentwurf oder Neunummerierung des 0/1/2/3-Layer-Modells (D12, `01-layer-model.md:32`).
- Domänen für `rules/`, `hooks/`, `commands` (Spec #820 N3) — Familien-Inhalte sind eine zweite **Quelle** im bestehenden Rules-Kanal, keine Domänen-Mechanik (RVW-FAM877-10).
- Physische Migration bestehender Repos oder Verschiebung der 98 flachen Rollen-Objekte (D10).
- Ein Familien-Kanon für **Agenten-Rollen** als v1-Gegenstand (siehe F2 in Abschnitt 6).
- Ein Package-Registry-Betrieb (PyPI/npm-Verteilung) — nur als Option bewertet (4d), nicht als Ziel.
- **Keine** Änderung an Rollen-Discovery (`discovery.py`, `frontmatter.collect_sources`, `based-on`-Pins) in v1 (F2, RVW-FAM877-07).

## 4. Optionen mit Trade-offs

### 4a) Neuer numerischer Layer `2.5-subplatform/` oder `3.5-family/` (Issue-Vorschlag)

- **Pro:** wörtlich das, was das Issue vorschlägt; ein Ordner, den jeder kennt; hohe Sichtbarkeit im Repo-Layout; passt in bestehende `agents/`-Denke.
- **Contra:** kollidiert mit **D12** (ADR 0009 `:127-133`); Top-Level `3-domain/` abgelehnt (`:181-183`). Eine Zwischennummer behauptet eine Vorrangstufe zwischen Plattform und Projekt und müsste die Prioritätstabelle (`01-layer-model.md:32`) ändern — mit Blast Radius über 12 Discovery-Consumer und Provider-Rendering. Zusätzlich wäre die Stufe nur für **Agenten-Rollen** wirksam; der eigentliche Bedarf (Entity-Kanon als Inhalt) liegt in Rules/Doku/Vertrags-Daten.
- **Bewertung:** **abgelehnt.** Widerspruch zu einer akzeptierten ADR, falsche Achse (Vorrang statt Quelle), Nutzen für den Use Case nicht belegt.

### 4b) `family:`-Key in `.meta-config/project.yaml` + Kanon-Repo als **zusätzliche Rules-Quelle** ohne Layer-Semantik

- **Pro:** additiv — Projekte ohne Key bleiben byte-identisch; keine Prioritätsänderung; Provenance natürlich im Managed Block/Frontmatter; passt zum Muster „Projekt-Config deklariert Opt-in, Framework rendert" (`rules-preset`, `dod-preset`, `external-skills` Zwei-Gate). Nutzt den bestehenden Rules-Kanal (`collect_rule_sources`) und die provider-neutrale Verteilung (`rule_channels.py`).
- **Contra:** ein neuer Config-Key plus Schema-Eintrag; die Frage „Familie gegen `2-platform`" muss **explizit** beantwortet werden (O4); braucht Containment- und Trust-Entscheidung für den Kanon-Checkout (R4, F7). D12 verlangt präzise Abgrenzung: D12 verbietet Domänen-**Ordner** für `rules/`; Familien-Inhalte sind eine zweite **Quelle** in den bestehenden Rules-Kanal, kein Domänen-Mechanismus (vgl. `rules.py:399-429`).
- **Bewertung:** **Träger der Empfehlung.** Es ist die Option, die D12 einhält, den Use Case (Inhalt, nicht Rolle) trifft und ohne Discovery-Eingriff auskommt.

### 4c) External-Skill-Mechanik auf Rules/Content erweitern

- **Pro:** Mechanik existiert: Submodul/Clone unter `external/`, `pinned_commit`, Ahead-of-Pin-Meldung (`skills.py:152-177, 336-350`), Zwei-Gate-Freigabe, Kopie ganzer Skill-Verzeichnisse (`:430-534`). Kein neues Konzept für Pinning und Offline-Verhalten nötig.
- **Contra:** die Mechanik ist **pro Skill opt-in** gedacht (einzelne Skill-Namen, Wrapper-Agent je Skill) und kennt **keine** Priorität, keine Vererbung, keine Teilmengen-Selektion aus einem Kanon. Ein Kanon ist ein **zusammenhängender** Inhalt; ein 1:1-Aufsatz würde die Registry mit Kanon-Fragmenten fluten.
- **Bewertung:** **Mechanik übernehmen (Pinning, Offline-Fehlerbild), Semantik nicht** — Bestandteil von 4b, nicht eigenständig tragfähig.

### 4d) Kanon als versioniertes Paket/Preset statt Repo-Verkettung

- **Pro:** Versionierung explizit (`1.4.2`), Update-Propagation ein Bump statt Commit-Pin; kein Submodul; offline über Cache; Preset-Muster dreifach etabliert.
- **Contra:** Paket-Distribution braucht Registry/Vendoring; der Kanon ist prosaisch und ändert sich mit dem Repo; Provenance müsste über Paket-Metadaten rekonstruiert werden.
- **Bewertung:** **als Verteilungsform abgelehnt, als Versionierungs-Idee übernommen:** Kanon bekommt Tags, Mitglieder pinnen einen **Commit** (nicht `main`).

### 4e) Nur Dokumentation/Convention („Kanon per Copy")

- **Pro:** null Code-Risiko; sofort; kein Schema, keine Migration.
- **Contra:** löst keinen der drei Defekte aus Abschnitt 1. Der Status quo **ist** diese Option.
- **Bewertung:** **abgelehnt** — sie ist die Problembeschreibung, nicht die Lösung.

### 4f) Familien-Repo **oberhalb** von agent-meta (Wrapper-Submodul, ohne Framework-Änderung)

- **Pro:** benötigt **keine** Änderung an sync.py; ein Ort für Kanon **und** Framework-Pin; Update = ein Submodul-Bump je Mitglied.
- **Contra:** verschachtelte Submodule operativ teuer; Priorität bleibt **undeklariert**; kein deterministisches Rendering in Provider-Oberflächen; Provenance fehlt.
- **Bewertung:** **abgelehnt als Primärorientierung**, als **Fallback** dokumentiert: wenn der Kanon ausschließlich aus Prosa besteht, die Mitglieder ohnehin selbst lesen, erfüllt 4f die Ziele 2 und 3 nicht.

### 4g) Familie speist den vorhandenen projectRule-/`3-project`-Rules-Kanal (`rules:`-Deklarationen)

- **Pro:** existierender Kanal mit Schema (`projectRule`, `schema:4564-4615`), Hard-Reject-Validierung (`config.py:1305-1332`), Materialisierung (`sync_project_rules`) und Provider-Verteilung; kein neuer Source-Slot in `collect_rule_sources`.
- **Contra:** `projectRule.source` ist **projektrelativ** (`schema:4574-4583`) und setzt eine Deklaration je Regel im Mitgliedsrepo voraus (`rules:`-Block); ein Kanon mit N Regeln würde N Deklarationen im Mitglied duplizieren (genau das N×M-Problem, das #877 löst). Der Kanal kennt keinen Pin, keine Provenance, keinen Familien-Präfix und keine Roster-/Checkout-Prüfung; er ist für projekt-*eigene* Regeln gedacht, nicht für eine gepinnte Fremdquelle.
- **Bewertung:** **abgelehnt als Transportweg** — der project-owned Kanal bleibt unberührt; wiederverwendet werden nur die gemeinsame Materialisierungs-/Validierungsmechanik und die Provider-Verteilung (`rule_channels.py`). Familien-Regeln betreten `collect_rule_sources` als eigener Source-Slot (F6).

## 5. Stakeholder, Erfolgskriterien und NFRs

**Stakeholder / Owner**

| Rolle | Verantwortung |
|---|---|
| **Kanon-Owner** (Familie, z. B. HA-Gauge-Repos) | Pflegt Kanon-Inhalte, Tags, `family.yaml`-Roster; gibt Inhalte frei (Familien-PR-Review) |
| **Mitglieds-Maintainer** | Deklariert `family:` (Opt-in, Checkout-Pfad, Pin, Inhaltsklassen), merged Pin-Bump-PRs (kein Auto-Merge, O8) |
| **Framework-Maintainer** (agent-meta) | Resolver, Schema, Rules-Slot, Validierung, Drift-Checks, Doku; entscheidet F1–F7 |

**Messbare Erfolgskriterien (je Ziel)**

| Ziel | Kriterium (prüfbar im Spec-Test/CI) |
|---|---|
| 1 Änderungsstelle | Eine Kanon-Änderung erfordert 0 Inhalts-Edits in Mitgliedsrepos und genau 1 Kanon-Commit; Mitglieder ändern nur ihren Pin (Bump-PR) |
| 2 Determinismus | Zwei Syncs mit identischem Pin und identischer agent-meta-Version erzeugen byte-identische Artefakte (Golden-Test) |
| 3 Provenance | 100 % der gerenderten Familien-Artefakte tragen `family-source` (Frontmatter/Feld) und Kopfzeile bzw. Sidecar; Test prüft Feld-Präsenz |
| 4 Keine neue Layer-Zeile | `01-layer-model.md`-Prioritätstabelle unverändert; kein neuer Layer-Ordner; Tests bestätigen `collect_rule_sources`-Reihenfolge ohne Family-Stufe |
| 5 Fail-closed | Fehlender Checkout/Pin, Pin-Mismatch und Pfad außerhalb des Mitgliedsrepos erzeugen ERROR (Exit ≠ 0), nie stillen Skip |

**NFRs**

- **Offline / keine Netzwerkzugriffe zur Sync-Zeit:** Kanon-Checkout muss lokal vorhanden sein; Sync ruft nie `git clone`/`fetch` für Familie auf (Fehler mit Handlungsanweisung stattdessen).
- **Sync-Laufzeit:** Delta linear zur Anzahl der Family-Inhalte; höchstens ein `git rev-parse` je Familien-Checkout (Muster `get_skill_commit`, Timeout ≤5 s), keine Subprozesse je Regel.
- **Abhängigkeiten:** Stdlib-only, keine neue externe Python-Dependency.
- **Größen:** bestehende 32-KiB-Regel-Grenze gilt auch für Familien-Regeln; Kanon-Inhaltsklassen sind allowlisted (`rules/`, `snippets/`, `contracts/`).

## 6. Empfehlung: Familie als **Inhalts-Kanal** (4b + Pin-Mechanik aus 4c + Tag-Versionierung aus 4d)

**Kernsatz.** Die Familie wird **nicht** als Layer gebaut, sondern als **zweite Inhaltsquelle** neben dem Framework im bestehenden **Rules-Kanal**: deklariert in `.meta-config/project.yaml`, aufgelöst zur Sync-Zeit aus einem gepinnten Kanon-Checkout **innerhalb des Mitgliedsrepos**, klassifiziert und in die bestehenden Ausgabekanäle gerendert, mit Provenance an jedem Artefakt. Die Prioritätsreihenfolge bleibt unverändert; Familien-Inhalte sind **additiv**, tragen einen Familien-Präfix und überlagern nichts.

Warum das die Issue-Formulierung erfüllt, ohne ihr zu widersprechen: das Issue verlangt „a subplatform layer … analogous to the existing platform layer", „family's meta/canon repo … or via `.meta-config` (a `family:` / `subplatform:` key)", „Rendering into every member repo of the family" und „Provenance is explicit". Die **Key-Variante** ist im Issue ausdrücklich als Alternative genannt; Rendering und Provenance werden von 4b erfüllt, die **Layer-Analogie** bewusst nicht (D12).

### Inhaltsklassen und Zielrouten (v1, O7)

| Klasse | Kanon-Verzeichnis (Klassifikationsregel) | Zielroute / Konsument | Provenance |
|---|---|---|---|
| **Rules** | `<canon>/rules/*.md` | Neuer Source-Slot in `rules.collect_rule_sources` → bestehende provider-neutrale Rules-Writer über `rules_read_channels` (kein hartes `.claude/rules/`); Auto-Load in Agenten-Kontext | Frontmatter `family-source` + Kopfzeile; Managed-Block `v=` = Body-Hash |
| **Snippets / Doku-Fragmente** | `<canon>/snippets/*.md` | Neuer **dynamischer** Block-Variablen-Namespace in `config.build_variables`: `{{FAMILY_<STEM>_BLOCK}}` (neuer Mechanismus, nicht `AGENT_BLOCK_SNIPPETS`-Allowlist); nur explizit opt-in referenziert von Templates/Extensions, keine Auto-Injektion in Framework-Templates; unbekannter Name = Validierungsfehler | Gleiche Kopfzeile im Block; Frontmatter am generierten Artefakt, wo vorhanden |
| **Vertrags-Daten** | `<canon>/contracts/*.json\|*.yaml` | Gerendert als project-relatives Datenartefakt `.meta-config/family/<name>.json` (normalisiert) plus Provenance-Sidecar `.meta-config/family/<name>.meta.yaml` (`family-source`, `pin`, `sha256`); Konsument ist Projekt-Tool/Projekt-Template, **nicht** Auto-Load in Agenten-Kontext | Sidecar maschinenlesbar; Kanon-Schema-Validierung |

**Klassifikationsregel:** Die Inhaltsklasse ergibt sich ausschließlich aus dem Kanon-Verzeichnis (`rules/`, `snippets/`, `contracts/`); Dateien außerhalb dieser Allowlist werden ignoriert und in `--validate` als WARN gemeldet. Keine Rollen, keine `hooks/`, keine `commands` in v1.

### Entscheidungen

```
DECISION F1
context: Das Issue schlägt eine numerische Zwischenstufe (2.5/3.5) vor; ADR 0009 D12 verbietet eine neue Layer-Semantik.
choice: Keine neue Layer-Zeile. Familie ist eine Quelle, keine Prioritätsstufe.
alternatives: 2.5-subplatform/ (kollidiert mit D12, ändert Prioritätstabelle, trifft 12 Consumer); 3.5-family/ (dito, zusätzlich Top-Level-Layer, in ADR 0009 :181-183 bereits verworfen).
consequences: Prioritätstabelle und Layer-Modell bleiben wörtlich; die Konfliktfrage wird explizit entschieden statt implizit geerbt (O4); Familien-Inhalte erreichen Rules/Doku/Vertrags-Daten, nicht nur Rollen.
```

```
DECISION F2
context: Der Use Case braucht bindenden Entity-Kanon (Namen, Attribute, Units, Options) — Inhalt, keine Rolle.
choice: v1 liefert einen Inhalts-Kanal (Rules, Snippets/Doku-Fragmente, Vertrags-Daten); Familien-Rollen-Templates sind nicht Teil von v1. Rollen-Discovery (`frontmatter.collect_sources`, `discovery.py`) wird in v1 nicht angefasst.
alternatives: Familien-Rollen ab v1 (erzeugt sofort die 2-platform-Kollisionsfrage und Rollen-Stem-Eindeutigkeit, ADR 0009 D2); nur Skills (zu grob, siehe 4c).
consequences: kein Eingriff in Rollen-Discovery/`based-on`-Pins (18 gemessen) in v1; der Rollen-Fall bleibt als späterer Ausbau mit dann fälliger Kollisionsregel (O4).
```

```
DECISION F3
context: Wie kommt der Kanon reproduzierbar in ein Mitgliedsrepo, offline und ohne Registry?
choice: Kanon-Repo als gepinnter Checkout (Submodul oder Clone) an einem relativen Pfad **innerhalb des Mitgliedsrepos**, Default `external/<family>-canon`; Mitglied pinnt Commit explizit und deklariert die Kanon-Repo-URL. Pfad muss relativ, ohne `..` und ohne absolute Pfade sein; `realpath` muss unter der Projektwurzel liegen (Containment-konform, Konvention).
alternatives: Branch-Tracking (nicht reproduzierbar); Paket-Registry (4d, Verteilungsaufwand); Wrapper-Submodul (4f, kein deterministisches Rendering); Checkout außerhalb des Mitgliedsrepos (bräuchte ADR-0006-Zusatzwurzel strikt unter System-Temp — kein Schreibzugriff nötig, aber Sync-seitig nicht deklarierbar; für v1 verworfen).
consequences: Update = Pin-Bump-PR je Mitglied (Renovate/Dependabot-fähig); fehlender Checkout/Pin-Mismatch ist ein lauter ERROR; kein Auto-Clone zur Sync-Zeit.
```

```
DECISION F4
context: Was passiert, wenn Familien-Inhalt und 2-platform-Inhalt dieselbe Rolle/denselben Namen beanspruchen?
choice: `2-platform` gewinnt für Rollen-Templates immer; Familien-Inhalte tragen einen Familien-Präfix (`<family-slug>-`) und überlagern nichts. v1-Kollision (Rules-Namensraum): gleicher Output-Name gegen Framework-/Projekt-Rule = ERROR in `--validate`/CI; der Render überspringt den Familien-Eintrag deterministisch (Framework-Quelle bleibt) und protokolliert ERROR. Späterer Rollen-Ausbau: Stem-Kollision = ERROR in `--validate`, Render nutzt `2-platform`.
alternatives: Familien-Vorrang (würde D12 faktisch wieder einführen); stiller Last-Writer (macht den Fehler unsichtbar — genau das Muster, das #820 beseitigt hat).
consequences: Die Regel ist ohne neue Prioritätsstufe formulierbar; sie ist prüfbar (`--validate`), nicht nur dokumentiert.
```

```
DECISION F5
context: Wie wird Provenance explizit, ohne byte-stabile Vergleiche zu brechen (Q14 der Context-Profiles-Spec) und ohne die v=-Semantik zu verletzen?
choice: Drei getrennte Träger — maschinenlesbar im Frontmatter/Feld `family-source: <family>@<repo>@<commit>`, menschenlesbar als Kopfzeile im gerenderten Artefakt, und der Managed-Block-Marker nutzt unverändert die vorhandene `v=`-Form als **Body-Hash** (`managed_block.py:32-60`). Der Pin ist **kein** Hash-Input in `v=`. Für Vertrags-Daten trägt der Sidecar die Provenance. Kein neuer Marker-Key in v1.
alternatives: Pin als Hash-Input (bricht `has_drift`: jeder unveränderte Block meldete Dauerdrift); eigener Marker-Key `family-pin=` (neue Marker-Semantik in `_markers`/`has_drift`, unnötig); nur Kommentarzeile (nicht prüfbar); nur Frontmatter (in Rules nicht überall vorhanden).
consequences: `has_drift` und `stamp_block` bleiben unverändert korrekt; Drift-Checks vergleichen Quelle+Pin über Frontmatter/Kopfzeile; Goldens ändern sich einmalig nur für Mitglieder mit Key (Invariante 1).
```

```
DECISION F6
context: In welchen bestehenden Kanal docken Familien-Regeln an, und wie werden Provider erreicht?
choice: Familien-Regeln sind ein **zusätzlicher Source-Slot** in `rules.collect_rule_sources`, angehängt nach `3-project`, mit striktem Präfix-Namensraum und No-Overwrite (Kollision = ERROR, kein Überschreiben). Verteilung provider-neutral über die bestehenden Rules-Writer/`rules_read_channels`. Der project-owned `3-project`-Kanal (`rules:`-Deklarationen) bleibt unberührt.
alternatives: projectRule-/3-project-Kanal als Transport (4g: N Deklarationen im Mitglied, kein Pin/Provenance); eigener Render-Pfad hart nach `.claude/rules/` (provider-spezifisch, umgeht `rules_read_channels`); neuer vierter Consumers-Pfad (Blast Radius).
consequences: Bestehende `collect_rule_sources`-Reihenfolge `0-external < 1-generic < 2-platform < 3-project` bleibt wörtlich; der Family-Slot verändert keine bestehende Quelle; `--check` und Provider-Verteilung wirken ohne Zusatzmechanik.
```

```
DECISION F7
context: Familien-Inhalte fließen in auto-geladene Agenten-Kontextkanäle; wie wird die Vertrauensgrenze gezogen?
choice: Explizite Vertrauenserklärung durch das Mitglied (Opt-in via `family:` in `.meta-config/project.yaml`) + Inhaltsfrei/review im Kanon (Familien-PR-Review, Tags) + technische Gates im Framework: Containment-Pfadprüfung, Pin == Checkout (ERROR), Allowlist-Inhaltsklassen, Präfix-Namensraum, Roster-Abgleich (WARN), Provenance. Kein meta-maintainer-`approved`-Gate wie bei External Skills (Meta-Maintainer kann beliebige Familien nicht prüfen); die Kanon-Review-Verantwortung liegt beim Kanon-Owner.
alternatives: `approved`-äquivalentes Zentralgate (nicht skalierbar, blockiert Forks); kein Gate (Risiko unbenannt); nur Dokumentation/Trust ohne technische Prüfungen (Pin-Umgehung, Pfad-Traversal).
consequences: Manipulierter/fehlerhafter Kanon bleibt ein Supply-Chain-Vektor in allen Mitgliedsrepos (wie project-owned Rules); Minderung = sichtbare Provenance, Pin-ERROR, Klassen-Allowlist, kein `hooks`/`commands`; Restrisiko in R12 dokumentiert. Threat-Model-Kurzantwort: eingebunden werden Kanon-Rules/Snippets/Vertragsdaten; schiefgehen kann Prompt-Injection/Tampering, Drift, Pin-Umgehung; Gegenmaßnahmen = Opt-in, Pin-ERROR, Containment, Allowlist, Review im Kanon; Konsequenz = alle Mitglieder einer Familie.
```

**Abhängigkeit (keine eigene Begleitkorrektur):** Die Korrektur des Prioritäts-Doku-Widerspruchs (`rules/2-platform/agent-meta-architecture.md:9-11,25-28` vs. `01-layer-model.md:32`) ist **bereits geplant als #958 Task S5-T3** (Spec B1-a, `docs/plans/2026-12-14-project-roles-958-plan.md:803-825`) mit der bindenden Fassung `0-external < 1-generic < 2-platform < 3-project`, „`0-external` ist eine Quelle, keine Stufe". #877 nennt sie nur als Abhängigkeit und dupliziert sie nicht (R5).

## 7. Bausteine und Schnittstellen (Skizze, unverbindlich — keine Implementierung)

| Baustein | Verantwortung | Berührungspunkt (heute) |
|---|---|---|
| **Config-Block** `family:` | Opt-in, Kanon-Referenz (Repo-URL/Pfad), Checkout-Pfad (relativ), Pin, Inhaltsklassen, Familien-Slug | `.meta-config/project.yaml`; Schema `config/project-config.schema.json` (Root `:4023`, `additionalProperties: true`) |
| **Familien-Resolver** | Checkout auflösen, Containment + Pin == Checkout prüfen, Kanon-Dateien nach Allowlist klassifizieren, Provenance bilden, Fehlerbild | neu, neben `scripts/lib/skills.py`-Pinning (`:152-177, 336-350`) |
| **Rules-Source-Slot** | Familien-Rules in `collect_rule_sources` nach `3-project` einspeisen, Präfix/No-Overwrite, Kollision melden; Verteilung über `rule_channels` | `scripts/lib/rules.py:399-429`; `scripts/lib/rule_channels.py` |
| **Snippet-Namespace** | Familien-Snippets als `{{FAMILY_<STEM>_BLOCK}}` in `build_variables` (dynamischer Namespace, nicht `AGENT_BLOCK_SNIPPETS`) | `scripts/lib/config.py:4930` (`build_variables`; Aufruf `_build_snippet_variables` `:5072`) / `:4732-4816` (`_build_snippet_variables`) |
| **Vertrags-Daten-Renderer** | Kanon-`contracts/` normalisiert nach `.meta-config/family/<name>.json` + Sidecar | neu; `managed_block.py`-Muster |
| **Provenance/Drift** | Quelle+Pin je Artefakt, Abweichung melden; `--check`/Consistency-Modul | `managed_block.py:19,46` (Body-Hash unverändert); Muster `based-on`/`generated-from`; `consistency-check.py` |
| **Validierung** | Kollision, unbekannte Familie, Pfad außerhalb Mitglied, fehlender Pin/Mismatch, Roster-Mismatch, gleicher Slug mit verschiedener Kanon-Referenz | `scripts/sync.py --validate`; `scripts/consistency-check.py`-Module |
| **Discovery-Andockpunkt (Rollen)** | **Nicht v1.** Rollen-Discovery bleibt unverändert; späterer Ausbau nur mit neuer Entscheidung (O4) | `frontmatter.collect_sources` (`:627-668`), `discovery.iter_role_templates` (`:91`) — unberührt |

Schnittstellen-Skizze (Signaturen als Denkmodell, keine Zusage):

```python
@dataclass(frozen=True)
class FamilySource:
    family: str          # Kanon-Slug (authoritativ: family.yaml im Kanon)
    repo: str            # Kanon-Repo-Referenz (URL/Pfad) — Identitätsanker
    name: str            # lokales Label/Mitgliedsname (z.B. "ha-gauge")
    root: Path           # aufgelöster Checkout (Pflicht: relativ unter Projektwurzel, realpath-geprüft)
    pinned_commit: str   # voller SHA, nicht "main"; muss Checkout-Commit sein (ERROR sonst)
    rules: tuple[Path, ...]
    snippets: tuple[Path, ...]
    contracts: tuple[Path, ...]

def resolve_family_sources(config: dict, project_root: Path, log: SyncLog) -> list[FamilySource]:
    """Leere Liste ohne family:-Key; fail-closed bei fehlendem Checkout/Pin-Mismatch/Pfad outside."""

def check_family_collisions(sources: list[FamilySource], rule_names: set[str]) -> list[str]:
    """Regel-Namenskollision gegen bestehende Output-Namen (F4/F6) — ERROR, Render überspringt Family-Eintrag."""

def validate_family_identity(declarations: list[FamilySource]) -> list[str]:
    """Gleicher Kanon-Slug mit verschiedener Kanon-Referenz = ERROR (O6); Mitglied nicht im Roster = WARN."""
```

## 8. Datenfluss

1. Mitgliedsrepo deklariert in `.meta-config/project.yaml`: Familien-Slug, Kanon-Referenz (Repo-URL/Pfad), Checkout-Pfad (relativ, Default `external/<family>-canon`), Pin-Commit, gewünschte Inhaltsklassen (`rules`/`snippets`/`contracts`).
2. `sync.py` löst den Checkout **innerhalb des Mitgliedsrepos** auf: Pfad relativ, kein `absolut`/`..`, `realpath` unter Projektwurzel (Containment); Kanon fehlt → ERROR (Abbruch mit Handlungsanweisung); Checkout-Commit ≠ Pin → ERROR (Abbruch; strenger als `skills.py`-WARN, weil Determinismus/O5 gilt); Kanon-Roster-Mismatch (Mitglied nicht im Roster) → WARN (O6); gleicher Slug mit anderer Kanon-Referenz → ERROR. Kein Netzwerkzugriff.
3. Der Resolver klassifiziert die Kanon-Dateien nach Verzeichnis-Allowlist: `rules/` → Rules; `snippets/` → Snippet-Namespace; `contracts/` → Vertrags-Daten; alles andere → ignoriert + WARN. Rollen sind in v1 nicht enthalten (F2).
4. Rendering (provider-neutral, über bestehende Writer): Rules → Source-Slot in `collect_rule_sources` mit Präfix, verteilt über `rules_read_channels`/bestehende Rules-Writer (nicht hart `.claude/rules/`); Snippets → `{{FAMILY_<STEM>_BLOCK}}` in `build_variables`; Vertrags-Daten → `.meta-config/family/<name>.json` + `.meta-config/family/<name>.meta.yaml`. Provenance: Kopfzeile + Frontmatter `family-source: <family>@<repo>@<commit>` (bzw. Sidecar); Managed-Block-`v=` bleibt unveränderter Body-Hash.
5. Persistenz/Zustand: **kein** eigener Zustand im Mitgliedsrepo außer den gerenderten Artefakten; der Pin in der Config + Kanon-Checkout sind der Zustand. `--check` ist Dry-Run (würde-schreiben-Vergleich, `sync.py:740-744`) und schlägt bei jeder Abweichung/ERROR fehl (Exit 1); Kanon-Drift wird zusätzlich über den neuen Consistency-Check (bzw. `consistency-check.py`-Modul) erkannt, der Pin/Frontmatter gegen den Checkout vergleicht.
6. Fehlerpfade: fehlender Key → Kanal ist aus, keine Ausgabe (byte-identisch zu heute). Fehlender Checkout/Pin/Mismatch/Pfad außerhalb → Abbruch mit Handlungsanweisung (ERROR). Regel-Namenskollision (v1 Rules-Namensraum) → `--validate`/CI rot (ERROR); Render nutzt deterministisch die Framework-Quelle und überspringt den Familien-Eintrag. Späterer Rollen-Stem-Konflikt → `--validate` ERROR, Render nutzt `2-platform`.

## 9. Entscheidungen (bindend, Freigabe I-N11)

Die Fragen O1–O9 sind durch die Nutzer-Freigabe bindend entschieden (2026-12-17, dokumentiert im Review `docs/reviews/2026-12-17-family-layer-877-review.md` §3). Keine offenen User-Fragen in v1; neue Punkte würden separat gelistet.

| ID | Entscheidung (bindend) | Begründung / Konsequenz |
|---|---|---|
| **O1** | Key-Name **`family:`** | Deckt sich mit Issue-Sprache und Use Case; `subplatform` importiert Plattform-Semantik; `canon` beschreibt die Quelle, nicht die Mitgliedschaft. |
| **O2** | **Eigenes Kanon-Repo, im Mitglied als Submodul/gepinnter Checkout an relativem Pfad innerhalb des Mitgliedsrepos** (Default `external/<family>-canon`) | Containment-konform; kein Pfad außerhalb in v1 (siehe F3). |
| **O3** | Auflösung **zur Sync-Zeit** | Deterministisch, offline-fähig; Provenance entsteht beim Rendern; keine Netz-/Checkout-Zugriffe zur Runtime. |
| **O4** | **`2-platform` gewinnt immer; v1 keine Familien-Rollen**; später Stem-Kollision = ERROR | Kein Override; Kollision prüfbar; v1 berührt Rollen-Discovery nicht (F2/F4). |
| **O5** | Provenance: **Frontmatter-Feld `family-source: <family>@<repo>@<commit>` + Kopfzeile**, Managed-Block über vorhandene `v=`-Form (Body-Hash, **Pin nicht im Hash**) | `v=`-Semantik bleibt unverändert; Pin ist nur Provenance-Träger (F5). |
| **O6** | **Kanon führt Roster (`family.yaml`) + Mitglied deklariert Opt-in/Pin**; Mismatch = **WARN**; gleicher Slug mit verschiedener Kanon-Referenz = **ERROR** | Autoritativer Schlüssel: Kanon-Slug + Kanon-Repo-Referenz; Forks/Test-Mitglieder bleiben über WARN möglich. |
| **O7** | Inhaltsklassen v1: **Rules + Snippets/Doku-Fragmente + Vertrags-Daten**; keine Rollen, `hooks/`, `commands` | Konkrete Zielrouten siehe §6 (Tabelle + Klassifikation `rules/`/`snippets/`/`contracts/`). |
| **O8** | **Tag im Kanon, Commit-Pin im Mitglied, Bump per PR**; kein Auto-Merge | Entity-Vertrag bindend; Renovate/Dependabot-fähig. |
| **O9** | Plan-Zeilen auf **realen Concept-Pfad** `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` ziehen | Erledigt in `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:37, :90, :174, :178` (RVW-FAM877-20). |
| **B1-a** | `0-external < 1-generic < 2-platform < 3-project`; **`0-external` ist eine Quelle, keine Stufe**; Korrektur bleibt bei **#958 S5-T3** | #877 nennt nur die Abhängigkeit, keine Doppelplanung. |

## 10. Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| **R1** | **Zwei Gates** (`collect_sources` Rollen, `collect_rule_sources` Rules); 12 Rollen-Discovery-Consumer und Provider-Rendering reagieren unterschiedlich | v1 ändert nur das **Rules**-Gate (neuer Family-Slot in `collect_rule_sources`), Rollen-Gate bleibt unberührt (F2); Verteilung über `rule_channels`/bestehende Writer; `tests/test_discovery_single_source.py`-Muster als Guard | gering in v1 (mittel, sobald Rollen dazukommen) |
| **R2** | **18 `based-on`-Pins** und Rollen-Stem-Eindeutigkeit (ADR 0009 D2) brechen, sobald Familien-Rollen dazukommen | v1 ohne Rollen; bei späterem Ausbau Stem-Kollision = ERROR (F4) | gering in v1 |
| **R3** | **Golden-Churn**: `topology-golden/**`, `slimming-golden/**`, `compact-golden/**`, `standalone/agents/**`, `tests/fixtures/ac01-baseline/**` (ADR 0009 AC-15) | Invariante: ohne `family:`-Key byte-identisch; Goldens werden nicht neu baselined, sondern als Regressionsnachweis genutzt | gering |
| **R4** | **Multi-Root-Sicherheit/Containment**: Pfad-Traversal, Symlinks, Schreiben außerhalb der Projektwurzel | Checkout liegt **innerhalb** des Mitgliedsrepos an relativem Pfad (`external/<family>-canon`) — kein „außerhalb"-Modell in v1; relative Pfade, kein `..`/absolut; `realpath` gegen Projektwurzel; Schreibziele nur bestehende Provider-Ausgabepfade + `.meta-config/family/` | mittel (Konvention, keine Security-Boundary — wie Repo-Containment selbst) |
| **R5** | **Prioritäts-Doku-Widerspruch** (`rules/2-platform/…:9-11,27` vs. `01-layer-model.md:32`) macht F4 unentscheidbar | Korrektur ist **#958 S5-T3** (Spec B1-a, Plan `:803-825`), bindende Fassung `0-external < 1-generic < 2-platform < 3-project`, `0-external` = Quelle; #877 nennt Abhängigkeit, dupliziert nicht | gering, wenn #958-Korrektur vor #877-Implementierung landet |
| **R6** | **Familien-Fehlentscheidung trifft drei produzierende HACS-Repos** (ha-go-gauge, ha-command-gauge, ha-gauge-standard — Issuetext) | Concept-Freigabe vor Spec; Rollback = Key entfernen, syncen, gerenderte Artefakte verschwinden (Managed-Index); kein Datenverlust | mittel (Vertrags-/Release-Kosten, nicht Code) |
| **R7** | **Offline-/Pin-Verhalten**: Sync ohne Netz deterministisch; Pin-Mismatch darf nicht still durchrutschen | Kein Netz-Clone zur Sync-Zeit; fehlender Checkout = ERROR; Checkout ≠ Pin = ERROR (strenger als `skills.py`-WARN); Muster `get_skill_commit` (Timeout 5 s) | gering |
| **R8** | **Provenance vs. Byte-Stabilität** (Q14): Marker/Header ändern Goldens | Provenance nur für Mitglieder mit Key; `v=` bleibt Body-Hash unverändert (F5); Kopfzeile/Frontmatter nur für Family-Artefakte | gering |
| **R9** | **`ActiveSet.sources = family`** in Context-Profiles-Spec nur vorregistriert (Q31 `:2600`) | Familien-Rules materialisieren als normale Rules im bestehenden Kanal (Reachability/Anker greifen unverändert); `sources`-Erweiterung bleibt der Spec vorbehalten | mittel |
| **R10** | **Zwei Wahrheiten** (Kanon-Roster vs. Opt-in im Mitglied) driften auseinander | Roster-Abgleich als WARN mit beiden Werten (O6); Slug-vs-Repo-Konflikt als ERROR (`validate_family_identity`); bewusst kein ERROR für Nicht-Roster-Mitglieder, um Forks nicht zu blockieren | gering |
| **R11** | **Scope-Creep durch die Issue-Formulierung** („layer analogous to platform") — späterer Ausbau schiebt Layer-Frage wieder auf den Tisch | F1 als ADR festzuhalten (Folge-ADR zu ADR 0009); jede Rollen-Erweiterung braucht neue Entscheidung | mittel |
| **R12** | **Trust-Boundary / Supply-Chain**: Familien-Rules landen auto-geladen im Agenten-Kontext aller Mitgliedsrepos; manipulierter/fehlerhafter Kanon wirkt als Prompt-Injection-Vektor | F7: Opt-in durch Mitglied = Vertrauenserklärung, Kanon-PR-Review + Tags beim Owner, Containment, Pin = Checkout (ERROR), Klassen-Allowlist, Präfix-Namespace, kein `hooks`/`commands`; Restrisiko wie project-owned Rules | mittel (bewusst akzeptiert, dokumentiert) |
| **R13** | **Snippet-/Vertrags-Daten-Konsum ohne Abnehmer**: neue Routen (`{{FAMILY_<STEM>_BLOCK}}`, `.meta-config/family/`) könnten ungenutzt bleiben/Drift erzeugen | Nur gerenderte Artefakte mit Provenance; `--check` erkennt fehlende/abweichende Materialisierung; Snippet nur auf explizites Template-Referenzieren | gering |

## 11. Betroffene Flächen (Schätzung, nicht gemessen)

Die Zahlen sind **Schätzungen** aus der Komponentenliste in Abschnitt 7; Rollen-Discovery ist **nicht** betroffen (F2).

| Fläche | Geschätzte Dateien | Anmerkung |
|---|---|---|
| Config-Schema + Loader/Resolver | 3–4 | `project-config.schema.json` (Root-Key `family`), Loader/Resolver (neu), `howto`/Beispiel-Config |
| Rules-Kanal-Slot | 2–3 | `rules.py` (`collect_rule_sources` neuer Slot, No-Overwrite, Präfix), `rule_channels`-Nutzung; projectRule-Kanal unberührt |
| Snippet-Namespace + Vertrags-Daten-Renderer | 2–4 | `config.py` (`build_variables` dynamischer Namespace), neuer Contract-Renderer + Sidecar |
| Render/Provenance/Drift | 4–6 | `managed_block.py`-Nutzung, `generated_file_drift.py`/`consistency-check.py`-Modul, Frontmatter-Felder |
| Doku/ADR | 2–3 | `01-layer-model.md` (ggf. Hinweis auf Family-Quelle, keine Tabellenänderung), neues ADR (F1), `docs/INDEX.md`; #958-B1-a-Korrektur bleibt bei #958 |
| Tests/Goldens/Szenarien | 10–14 | Schema-, Provenance-, Drift-, Kollisions-, Containment-, Snippet-/Contract-Tests; Szenario-Registry |
| **Summe** | **23–34 Dateien** | Größenklasse **XL** (Plan-Vorgabe `:178`), ±30 % |

## 12. Migrations-Invarianten

1. Kein `family:`-Key ⇒ **byte-identische** Ausgabe wie heute. Nachweis über bestehende Goldens, nicht über neue.
2. Ein neuer Key ist additiv; er ändert keine bestehende Priorität (`0-external < 1-generic < 2-platform < 3-project`), keine bestehende Rollen-Discovery und keine Rollen-Discovery-Gates (`frontmatter.collect_sources` unberührt).
3. Ein Validierungsfehler (Regel-Kollision, unbekannter Pin, Pfad außerhalb Mitglied, fehlender Checkout) blockiert `--validate`/CI; der Render bricht bei Checkout-/Pin-/Pfad-Fehlern ab (ERROR) und nutzt bei Namenskollision deterministisch die Framework-Quelle.
4. Rollback je Mitglied ist der Key: entfernen, syncen, Artefakte verschwinden; kein verwaister Zustand.
5. Bestehende `2-platform`-Overrides, `-ext.md`-Extensions und project-owned Rules (`rules:`-Deklarationen, `.claude/3-project/rules`) bleiben unberührt.
6. `v=` im Managed-Block bleibt der Body-Hash; Provenance-Pin steht nur in Frontmatter/Kopfzeile/Sidecar; kein neuer Marker-Key in v1.

## 13. Handoff

Nächster Schritt: **`concept-specifier`** (Review-Runde 2 `APPROVED` 2026-12-17) → Spec `docs/specs/2026-12-17-family-layer-877-spec.md` mit `spec-id: SPEC-family-layer-877`.

Nicht Teil dieses Concepts und ausdrücklich der Spec vorbehalten: exakte Config-Feldnamen jenseits von O1, das Schema-Fragment, Fehlercodes, die Testliste und die exakte Variablen-/Sidecar-Namensform.

## Anhang: geprüfte Anker (Stand 2026-12-17)

- `config/project-config.schema.json:4574-4583` (`projectRule.source`-Pattern projektrelativ); `:4564-4615` (`projectRule`); `:4023` (Root `additionalProperties: true`).
- `scripts/lib/rules.py:54` (`PROJECT_RULES_DIR`), `:399-429` (`collect_rule_sources`, vier Quellen), `:497-508` (`_add_project_rule_sources`).
- `scripts/lib/sync_pipeline.py:1639-1643` (`sync_project_rules`).
- `scripts/lib/config.py:1305-1332` (`_validate_project_rules`), `:4713-4729` (`AGENT_BLOCK_SNIPPETS`), `:4732-4816` (`_build_snippet_variables`), `:4930` (`build_variables`), `:5072` (Aufruf `_build_snippet_variables`).
- `scripts/lib/managed_block.py:19, 32-39, 42-46, 49-60` (`v=` = Body-Hash).
- `scripts/lib/discovery.py:43` (`MAX_DEPTH = 1`).
- `scripts/lib/frontmatter.py:627-668` (`collect_sources`, Rollen-Gate).
- `scripts/lib/skills.py:152-177` (`check_pinned_commits`), `:336-350` (Ahead-of-Pin), `:430-534` (approved/enabled).
- `scripts/lib/rule_channels.py:1-73` (`rules_read_channels`).
- `scripts/sync.py:740-744` (`--check` = Dry-Run, Exit 1 bei Abweichung/ERROR).
- `docs/adr/0009-domain-subfolders.md:127-133` (D12).
- `docs/architecture/01-layer-model.md:32, 46-58`.
- Plan `docs/superpowers/plans/2026-11-11-phase-i-features-concept.md:90, 174, 176, 178`; Plan #958 `docs/plans/2026-12-14-project-roles-958-plan.md:803-825`.
