# ADR 0012: Familien-Kanon als Inhaltskanal — Quelle statt Layer (#877)

- Status: Accepted
- Datum: 2026-12-17
- Issue: #877
- Spec: `docs/specs/2026-12-17-family-layer-877-spec.md` (`spec-id: SPEC-family-layer-877`, APPROVED 2026-12-17)
- Plan: `docs/plans/2026-12-17-family-layer-877-plan.md` (Scheiben S1–S6, Task S6-T1)
- Concept: `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md` (`concept-id: CONCEPT-family-layer-877`, Rev. 2, APPROVED 2026-12-17; F1, F3, F7, O1–O9)
- Vorgänger: [ADR 0009](0009-domain-subfolders.md) (D12: keine neue Layer-Logik)

## Kontext

Der Use Case verlangt einen bindenden Familien-Kanon (Entity-Namen, Attribute, Units,
Options), der reproduzierbar in Mitgliedsrepos ankommt. Das Issue schlägt dafür eine
numerische Zwischenstufe (`2.5-subplatform/` bzw. `3.5-family/`) vor, „analog zum
Platform-Layer". Dem widerspricht **F1**: ADR 0009 D12 verbietet eine neue
Layer-Semantik, und die Prioritätstabelle
`0-external < 1-generic < 2-platform < 3-project` bleibt wörtlich.

Zugleich ist **F3** offen: Wie gelangt der Kanon offline und reproduzierbar in ein
Mitgliedsrepo, ohne Registry und ohne Auto-Clone zur Sync-Zeit? Und **F7** verlangt
eine belastbare Trust-Boundary, weil Familien-Rules in den auto-geladenen
Agenten-Kontext fließen — ein manipulierter Kanon wäre ein Supply-Chain-Vektor
(R12). Es gibt keine Meta-Instanz, die beliebige Familien zentral prüfen kann.

**Kernsatz (Concept §6):** Die Familie wird **nicht** als Layer gebaut, sondern als
**zweite Inhaltsquelle** neben dem Framework im bestehenden Rules-Kanal — deklariert
durch das Mitglied, aufgelöst zur Sync-Zeit aus einem gepinnten Checkout innerhalb des
Mitgliedsrepos, mit Provenance an jedem Artefakt.

## Alternativen

- **(a) Neuer Layer `2.5-subplatform/` oder `3.5-family/`:** verworfen — kollidiert mit
  ADR 0009 D12, ändert die Prioritätstabelle und trifft Rollen-Discovery-Consumer;
  `3.5-family/` ist in ADR 0009 bereits verworfen (F1).
- **(b) External-Skills-Mechanik auf Rules/Content erweitern:** verworfen — das
  `approved`/`enabled`-Zwei-Gate-Prinzip aus `config/skills-registry.yaml` setzt eine
  zentrale Meta-Freigabe voraus, die für beliebige Familien nicht skalierbar ist und
  Forks blockiert (F7); die Mechanik ist für Skill-Wrapper, nicht für Inhalte gebaut.
- **(c) Registry / versioniertes Paket:** verworfen — Verteilungsaufwand, kein
  reproduzierbarer Offline-Pfad; der Kanon bleibt ein eigenes Git-Repo (F3).
- **(d) projectRule-/`3-project`-Kanal als Transport:** verworfen — N einzelne
  Deklarationen im Mitglied, kein Pin und keine Provenance; der project-owned
  `3-project`-Kanal bleibt unberührt (F6).

## Entscheidung

1. **Inhaltskanal statt Layer (F1/F2/O1/O4/O7):** `family:` in
   `.meta-config/project.yaml` aktiviert einen zusätzlichen Source-Slot im bestehenden
   Rules-Kanal (angehängt nach `3-project`, Präfix `<family-slug>-`, Kollision = ERROR,
   kein Overwrite). Inhaltsklassen v1: **Rules** (`<canon>/rules/*.md`), **Snippets**
   (`<canon>/snippets/*.md`, dynamische `{{FAMILY_<STEM>_BLOCK}}`-Variablen), **Vertrags-Daten**
   (`<canon>/contracts/*.json|yaml`, materialisiert nach `.meta-config/family/`).
   **Keine** Familien-Rollen, keine `hooks/`, keine `commands/`. `2-platform` gewinnt
   immer; die Prioritätstabelle bleibt wörtlich unverändert.
2. **Gepinnter Checkout im Mitglied (F3/O2/O3/O8):** Der Kanon liegt als
   Submodul oder gepinnter Checkout an einem relativen Pfad innerhalb des
   Mitgliedsrepos (Default `external/<family>-canon`). Das Mitglied deklariert
   `slug`, `canon`, `member`, `checkout`, `pinned_commit` und `classes`. Auflösung
   geschieht ausschließlich zur Sync-Zeit, offline, mit genau einem
   `git rev-parse HEAD`; Pin ≠ Checkout ist ein ERROR, kein Auto-Clone.
3. **Provenance ohne neue Marker-Semantik (F5/O5):** Jedes gerenderte Familien-Artefakt
   trägt `family-source: <family>@<canon>@<commit>` im Frontmatter und eine Kopfzeile
   `> Family-Source: <family>@<canon>@<commit>`; Vertrags-Daten tragen einen
   Provenance-Sidecar (`.meta-config/family/<name>.meta.yaml`). Die vorhandene
   Managed-Block-Form `v=` bleibt **Body-Hash**; der Pin ist kein Hash-Input.
4. **Trust-Boundary beim Mitglied und Kanon-Owner (F7/O6/R12):** Die Vertrauenserklärung
   ist das Opt-in durch das Mitglied (`family:`); Inhalts-Review und Tags liegen beim
   Kanon-Owner (Pin-Bump-PR). Technische Gates im Framework: Containment des
   Checkout-Pfads, Pin == Checkout (ERROR), Klassen-Allowlist (`rules/`, `snippets/`,
   `contracts/`), Präfix-Namespace, Roster-Abgleich (`family.yaml`, Mismatch = WARN,
   Identitätskonflikt = ERROR) und Provenance-Prüfung. **Es gibt kein
   `approved`-Zentralgate** wie bei External Skills — der Meta-Maintainer kann
   beliebige Familien nicht prüfen.
5. **Versionierung per Tag und Pin-Bump-PR (O8):** Tags im Kanon, Commit-Pin im
   Mitglied, Update als **Pin-Bump-PR** je Mitglied — **kein Auto-Merge**.

## Konsequenzen

- **Keine Layer-Änderung:** Prioritätstabelle, `docs/architecture/01-layer-model.md:32`,
  rollen-bezogene Discovery und `based-on`-Pins bleiben unberührt (F1/F2, AC-22).
- **Quelle statt Stufe:** Familien-Inhalte sind additiv, tragen einen Präfix und
  überlagern nichts; `2-platform` bleibt für Rollen unverändert vorrangig (F4).
- **Pin-Bump-PR ohne Auto-Merge:** Jeder Kanon-Update ist eine explizite, reviewbare
  PR je Mitglied (Renovate/Dependabot-fähig); die Mitglieder entscheiden über die
  Übernahme (O8).
- **Trust beim Mitglied/Kanon-Owner:** Opt-in durch das Mitglied ist die
  Vertrauenserklärung, die Inhaltsverantwortung liegt beim Kanon-Owner. Das
  Framework liefert nur die technischen Gates, kein `approved`-Zentralgate.
- **Restrisiko R12 (Supply-Chain):** Ein manipulierter oder fehlerhafter Kanon bleibt
  ein Supply-Chain-/Prompt-Injection-Vektor in allen Mitgliedsrepos — wie
  project-owned Rules. Bewusst akzeptiert und hier dokumentiert; Minderung durch
  sichtbare Provenance, Pin-ERROR, Klassen-Allowlist und den Ausschluss von
  `hooks`/`commands`/Rollen.
- **Rollback per Key:** `family:` entfernen und syncen; Managed-Index und
  Provenance-Artefakte werden deterministisch entfernt (Details im Guide
  `docs/guides/features/family-canon.md`).
- **Ohne `family:`-Key byte-identisch:** Keine Dateisystem-/Git-Zugriffe, keine
  Änderung an Goldens (Invariante 1).

## Verweise

- Spec: `docs/specs/2026-12-17-family-layer-877-spec.md` (IC-1…IC-10, AC-19/AC-22/AC-24)
- Plan: `docs/plans/2026-12-17-family-layer-877-plan.md` (S6-T1)
- Concept: `docs/concepts/2026-12-14-domain-clusters-and-family-layer-877-concept.md`
  (§6 F1/F3/F7, §9 O1–O9, §10 R12)
- Guide: `docs/guides/features/family-canon.md`
- Vorgänger: [ADR 0009](0009-domain-subfolders.md), [ADR 0011](0011-merge-policy.md)
