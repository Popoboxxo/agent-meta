# ADR 0009: Domänen-Unterordner in `agents/1-generic` — genau eine Ebene, global eindeutige Stems, Allowlist

- Status: Accepted
- Datum: 2026-12-14
- Bezug: #820, Spec `docs/specs/2026-12-13-domain-subfolders-820-spec.md` (Rev. 2, APPROVED 2026-12-14, IC-1…IC-9, AC-1…AC-16), Plan `docs/plans/2026-12-13-domain-subfolders-820-plan.md` (APPROVED 2026-12-14, Slices S1–S6), Abgrenzung #877 (N4), Vorgänger-Nummer `docs/adr/0008-opencode-v2-frontmatter-provenance.md`

## Kontext

`agents/1-generic/` enthält heute **101 flache Einträge, 0 Unterordner**: 98 Rollen-Templates plus
`_README.md`, `_reference-agent.md`, `_wf-orchestrator-reference.md`. Domänen existieren nur als
**weiche** Signale — das UI-/Aktivierungslabel `group:` in `config/role-defaults.yaml` (21 Rollen:
14× `se` `:861-1196`, 7× `knowledge` `:1954-2116`) und Namenspräfixe (`se-*`, `knowledge-*`).

Kein bestehendes ADR schreibt die flache Struktur fest: `docs/architecture/01-layer-model.md:5-15`
regelt die Override-Priorität (0 < 1 < 2 < 3), nicht die Ordnertiefe; `docs/adr/0001`–`0008` treffen
keine Aussage über `agents/`-Layouts. #820 ist damit kein Architektur-Widerspruch, sondern eine
Design-Entscheidung, die dieses ADR mit D1–D12 trifft.

Der Aufwand liegt **nicht** im Verschieben. Jede Stufe der Pipeline nimmt Tiefe 0 an:

- Rollen-Discovery ist ein flacher Glob an **12 Aufrufstellen in 10 Dateien**
  (`agent_sync.py:694`, `context.py:3755`, `config.py:2086`, `agents.py:165,244`, `active_set.py:146`,
  `viz.py:76`, `roles.py:172`, `subagent_permissions.py:171,184`, `meta_optimizer.py:622`,
  `admin-server.py:2644`), alle hinter dem zentralen Gate `collect_sources`
  (`frontmatter.py:623-727`, flacher Glob `:651`, `role = f.stem` `:653`).
- Rollenidentität ist der Dateistem; `config/role-defaults.yaml` ist stem-keyed.
- Die Admin-UI **weist** Rollennamen mit `/` aktiv zurück (`admin-server.py:2631-2635`).
- Vier Consistency-Module überspringen verschachtelte Templates **ohne Warnung** — ein
  False-Negative, das wie ein grüner Lauf aussieht (`consistency/provider_literals.py:29`,
  `consistency/issue_labels.py:51,113,180,211`, `consistency/project_context_injection.py:29,52,61,143`,
  `consistency-check.py:170-183`), plus drei laute, aber unerwünschte Brüche
  (`admin-server.py:2631-2635`, `config_audit.py:328-341`, `crossrefs.py:205-223`).
- Der `extends`-Leser in `subagent_permissions.py:142-144` joint gegen `agent_meta_root` **ohne**
  `agents/`; der `if base_path.exists()`-Zweig ist toter Code, die Komposition unterbleibt still.

Ein naiver Umzug würde deshalb nicht laut scheitern, sondern **still falsch** werden. Die Vorarbeit
(`docs/specs/2026-10-11-context-profiles-spec.md:334`, Q30) empfiehlt ausdrücklich, die Domäne
abzugrenzen — **mit** definiertem Pfad und **einem** Discovery-Helper, nicht mit einer weiteren
`glob("*.md")`-Variante. Die Slices S1–S5 der Spec sind umgesetzt und belegen die Fähigkeit
(`discovery.py`, `config/domains.yaml`, `consistency/discovery.py`, Admin-UI-Adressierung,
Scanner-Parität); dieses ADR hält die Entscheidungen dahinter fest.

## Entscheidung

1. **D1 — Genau eine Domänenebene.** Rollen liegen unter `agents/1-generic/<domain>/<role>.md`; mehr
   als eine Unterordner-Ebene ist nicht Teil des Contracts. **Begründung:** eine feste Tiefe macht die
   Discovery deterministisch und hält Stem-Kollisionen sowie Admin-IDs kurz (Option e1 gegenüber `**`).
   **Konsequenz:** der Contract-Parameter ist `MAX_DEPTH = 1`; ein Ordner unterhalb einer Domäne wird
   nicht als Rolle gelesen und als `discovery.unknown-domain-folder` (**ERROR**) gemeldet — eine
   spätere Erlaubnis von Tiefe 2 wäre eine neue Entscheidung mit `MAX_DEPTH`- und Regex-Änderung.

2. **D2 — Rollenidentität bleibt der Dateistem, global eindeutig.** `RoleTemplate.role` ist der Stem,
   über **alle** Domänen eindeutig. **Begründung:** der Stem ist heute die Wahrheit
   (`frontmatter.py:653`, stem-keyed `role-defaults.yaml`); qualifizierte Rollennamen müssten Prompts,
   Configs, Pins und A2A-Adressen gleichzeitig ändern (OQ-9). **Konsequenz:** ein doppelter Stem ist
   `discovery.duplicate-role-stem` (**ERROR**); `knowledge/deployer` ist administrativ adressierbar,
   die Rolle selbst heißt weiterhin `deployer`.

3. **D3 — Domänen-Allowlist `config/domains.yaml`, Startinhalt `se` und `knowledge`.** Neue
   Framework-Datei ohne Eintrag in `config/project-config.schema.json` (Muster `role-defaults.yaml`).
   **Begründung:** der einzige realistische Fehler ist ein Tippfehler beim Anlegen eines Ordners, und
   `group:` taugt nicht als Ordnername-Quelle, weil es nur 21 Rollen deckt und ein Aktivierungslabel
   ist (Option a2 gegenüber a1/a3). **Konsequenz:** eine weitere Domäne ist später **ausschließlich ein
   Allowlist-Eintrag, keine Code-Änderung**; deklariert-aber-unbenutzt meldet INFO
   (`discovery.domain-inventory`), benutzt-aber-nicht-deklariert ERROR (`discovery.unknown-domain-folder`).

4. **D4 — Der Pfad ist die einzige Domänenquelle.** Kein `domain:`-Feld in
   `config/role-defaults.yaml` und keins im Template-Frontmatter. **Begründung:** ein Feld erzeugt
   einen zweiten Wahrheitsstand samt neuem Prüfzwang („Ordner sagt `se`, Feld sagt `knowledge`"),
   ohne einen Fall zu bedienen, den die Struktur nicht schon abbildet (Option b1 gegenüber b2).
   **Konsequenz:** `group:` bleibt unangetastet und behält seine UI-/Aktivierungsbedeutung; die Domäne
   ist ausschließlich über den Ablagepfad bestimmbar.

5. **D5 — Ein eigener Leaf-Helper `scripts/lib/discovery.py`, verankert in `collect_sources()`.**
   Stdlib-only (`pathlib`, `re`, `dataclasses`, `typing`), API `iter_role_templates`, `role_path`,
   `validate_role_id`, `domain_of_rel`, `find_duplicate_stems`, `load_domains`,
   `resolve_extends_path`. **Begründung:** `frontmatter.py` ist bewusst dependency-frei und wird von
   Read-only-Helfern importiert; Path-Walking, Allowlist-Laden und `DiscoveryError` gehören nicht in
   den Frontmatter-Parser, und ein Helper ist genau die von Q30 verlangte Schnittstelle (Option d2
   gegenüber d1 und gegenüber einem Helper je Consumer). **Konsequenz:** ein Leaf-Modul mehr im
   `scripts/lib`-Graph; `collect_sources` bleibt das **einzige** Gate, die 12 Aufrufstellen laufen
   unverändert weiter.

6. **D6 — `based-on:` wird subpath-fähig, die flache Form bleibt byte-gleich gültig.**
   `_BASED_ON_RE` erhält ein optionales `domain/`-Präfix; der Stem wird über
   `path.rsplit("/", 1)[-1]` gebildet. **Begründung:** alle 18 Bestands-Pins müssen unverändert
   matchen, und ein nicht auflösbarer Pin darf nicht länger still geschluckt werden (zwei `continue`
   in `config_audit.py:406-407,412-415`). **Konsequenz:** neue Meldungen `based-on.unresolved` und
   `based-on.invalid` (**WARNING**, mit Pin-Wert und erwartetem Pfad); das Regex-Duplikat in
   `tests/test_conventions_platform_cascade.py:71-73` wird durch einen Import aus `config_audit` ersetzt.

7. **D7 — Eindeutigkeits- und Allowlist-Verstöße sind ERROR, Inventar ist INFO.**
   **Begründung:** eine WARNING würde genau den Zustand wieder still machen, den #820 beseitigen will
   (Option f1 gegenüber f2). **Konsequenz:** `sync.py --validate` endet bei Duplikat oder unbekannter
   Domäne mit rc 1 und CI hält; der Render selbst blockiert nicht — `collect_sources` löst per
   `setdefault` deterministisch die flache Datei auf, und die Meldung nennt beide Pfade.

8. **D8 — Ausgabenamen bleiben flach.** `standalone/agents/<role>.md`,
   `roles/agent-meta-<role>/SKILL.md`, `manifest.yaml` mit `roles.<role>`. **Begründung:** kein
   Ausgabekonsument kennt Domänen; ein Mirroring würde 98 Standalone-Dateien, alle Skill-Pack-Konsumenten
   und die Golden-Fixtures ohne Gegenwert bewegen (Option c1 gegenüber c2). **Konsequenz:** der
   Quellpfad erscheint ausschließlich als `rel_source` in Meldungen und in
   `metadata.agent-meta.source`; ein Domänenordner taucht in keinem Ausgabepfad auf.

9. **D9 — Die Admin-UI adressiert `domain/role`.** `validate_role_id`
   (`^(?:[a-z][a-z0-9-]*/)?[a-z][a-z0-9-]*$`) tritt an die Stelle der heutigen „kein `/`"-Prüfung;
   `list_agent_templates` liefert zusätzlich das Feld `domain`. **Begründung:** der `/`-`SecurityError`
   ist heute die einzige Validierung und macht Domänen-Rollen im Templates-Tab unadressierbar; eine
   Allowlist-Regel ist strenger als eine Blocklist (R5). **Konsequenz:** der `/`-Fehler entfällt,
   Traversal (`../etc/passwd`), doppelte Slashes, Großbuchstaben und absolute Pfade bleiben
   `SecurityError`/HTTP 400, eine unbekannte Domäne liefert 400 statt 500.

10. **D10 — Keine physische Migration in diesem Slice.** Die 98 Bestandsrollen bleiben flach; dieser
    Change liefert die **Fähigkeit**, nicht den Umzug. **Begründung:** ein Umzug berührt 18 Pins,
    ~150 wörtliche Test-Literale und 26 registrierte Worktrees in einem PR und kollidiert mit parallel
    laufender Platform-Arbeit (Option g2 gegenüber g1). **Konsequenz:** kein Pfad-Churn, keine
    invalidierten Worktrees, kein Golden-Churn (AC-15); die Neu-Clusterung ist eine eigene Spec mit
    eigenem Freigabe-Gate (OQ-2, unten).

11. **D11 — Ein `extends`-Resolver für alle Leser.** `discovery.resolve_extends_path` löst
    `agents/<extends>` auf und behebt damit die `agent_meta_root`-Divergenz in
    `subagent_permissions.py:144`. **Begründung:** die Komposition greift dort heute **nie** — ein
    toter Pfad, der bei Domänen-Rollen still weiterlügt, ist teurer als eine bewusste Korrektur.
    **Konsequenz:** ein bisher totes `tools:`-Kompositionsverhalten wird lebendig und ist deshalb mit
    eigenem Test (AC-8) und Prüfung der zehn `extends`-Stellen abgesichert, nicht als Nebenwirkung.

12. **D12 — Keine neue Layer- und Ordner-Ebene im Sinne der 0/1/2/3-Priorität.** Domänen sind Ordner
    **innerhalb** von `agents/1-generic`; `rules/`, `hooks/`, `commands` und ein Top-Level `3-domain/`
    bleiben unberührt. **Begründung:** `docs/architecture/01-layer-model.md:5-15` regelt die
    Override-Priorität (0 < 1 < 2 < 3), nicht die Ordnertiefe — eine vierte Layer-Zeile würde eine
    Semantikänderung behaupten, die dieser Change nicht vornimmt (N2/N3). **Konsequenz:** die
    Prioritätstabelle bleibt wörtlich bestehen; Ordnertiefe ist ausdrücklich **keine** Layer-Frage,
    und drei weitere Discovery-Module bleiben unverändert.

## Blast Radius der späteren Migration (nicht Teil dieses Slices, D10)

Die Zahlen beschreiben ausschließlich den **späteren** Umzug (`git mv`), nicht diesen Change:

| Größe | Wert | Beleg |
|---|---|---|
| Consumer der Rollen-Discovery | 12 Aufrufstellen in 10 Dateien | Spec Anhang A, Korrektur K1 |
| `based-on`-Pins | 18 von 18 `agents/2-platform/*.md` (`:4` bzw. `:15`) | `grep -c '^based-on:'` = 18 |
| `extends`-Stellen | 10 in `agents/2-platform` | Spec Anhang A |
| Test-Referenzen | > 200, davon ~150 wörtliche Pfad-Literale in einer Datei | `tests/test_template_slimming_equivalence.py` ab `:536`; ferner Rollen-Zähler-Pin 98 (`tests/test_auto_commit_authority_grants.py:39-41,53`) und das Regex-Duplikat (`tests/test_conventions_platform_cascade.py:71-73`) |
| Registrierte Worktrees | 26 | Triage-Messung 2026-12-13 (in der Spec nicht nachgemessen) |
| Verschiebungen in diesem Change | **0** | D10, AC-16 |

Golden-Churn-Vermeidung (AC-15): `tests/fixtures/topology-golden/**`, `slimming-golden/**`,
`compact-golden/**`, `standalone/agents/**` und `tests/fixtures/ac01-baseline/**` sind in diesem
Change **byte-identisch**; `git diff --diff-filter=RD --name-only -- agents/1-generic` ist leer, und
`git diff -- agents/2-platform` zeigt keine `based-on`-Zeile.

**Folgenentscheidung (offen, OQ-2 ☐ MENSCH):** Wann und in welchem Zuschnitt die physische
Neu-Clusterung stattfindet, entscheidet eine eigene **Migrations-Spec** mit eigenem Freigabe-Gate —
eigener Termin, Worktree-Inventur vor dem `git mv`, Entscheidung über die ~150 Pfad-Literale. Dieses
ADR benennt den Blast Radius, es löst ihn nicht ein; #820 ist nach diesem Change „fähig", nicht
„angewendet".

## Konsequenzen

- **Leichter:** eine neue Rolle in einer Domäne anlegen ist ein Dateipfad
  (`agents/1-generic/<domain>/<role>.md`) ohne Code-Änderung; eine neue Domäne ist eine
  Allowlist-Zeile plus Review; Tippfehler und Duplikate scheitern laut statt still.
- **Schwerer:** `config/domains.yaml` ist ein Pflegepunkt (jede neue Domäne braucht Eintrag und
  Review); Domänen-Rollen sind nur in der Admin-UI qualifiziert adressierbar, in Prompts, Configs,
  Pins und A2A-Adressen weiterhin am Stem; Tiefe 2 (`se/backend/…`) ist dauerhaft nicht möglich.
- **Nicht enthalten:** keine migrierten Bestandsrollen (`agents/1-generic` bleibt flach, D10), kein
  Ordner-Mirroring im Export (D8), keine Domänen für `rules/`, `hooks/`, `commands` (D12), keine
  qualifizierte Rollenidentität (D2).
- **Betrieb:** `--validate` ist fail-closed — ein versehentlicher Unterordner in einem Zielprojekt
  wird rot; ausgenommen sind nur Dot-Ordner (`.git`, `.ipynb_checkpoints`) und `__pycache__`, die die
  Discovery überspringt. Symlinks unter `agents/1-generic` werden übersprungen und einmalig gewarnt.
- **Ein-Quellen-Zwang:** `discovery.py` ist die einzige Stelle mit einem Rollen-Glob; ein
  `tests/test_discovery_single_source.py`-Guard hält die acht Scanner-Dateien davon frei, sonst kehren
  die vier stillen Skips zurück.

## Alternativen

Verworfen, jeweils mit Grund:

1. **Neues Top-Level-Layer `agents/3-domain/`** — vom Issue ausdrücklich abgelehnt (N2, D12): es würde
   die 0/1/2/3-Override-Priorität neu definieren, jeden Consumer und jedes Provider-Rendering
   mitziehen und eine Semantikänderung behaupten, die dieser Change nicht braucht.
2. **Freie Ordnernamen ohne Allowlist (Option a1)** — der einzige realistische Fehler (Tippfehler beim
   Ordneranlegen, `knowlege/`) erzeugt still eine neue Domäne; kein Review-Anker, kein fail-closed.
   Erst die Allowlist macht den Fehler laut (D3, D7).
3. **`domain:`-Feld in `role-defaults.yaml` oder im Frontmatter (Option b2, OQ-4)** — zwei Wahrheiten
   mit neuem Drift-Zustand („Pfad sagt A, Feld sagt B"), der zusätzlich geprüft werden müsste; der
   Pfad bildet die gewünschte Sichtbarkeit bereits ab (D4).
4. **Mehrere Discovery-Helper** — ein Helper je Consumer bzw. der Helper in `frontmatter.py` (Option
   d1) zementiert die zwölf Aufrufstellen und damit die vier stillen Skips; Q30 verlangt ausdrücklich
   **einen** Helper, und `frontmatter.py` soll dependency-frei bleiben (D5).
5. **Beliebige Tiefe (`**`, Option e2)** — Stem-Kollisionen werden wahrscheinlicher, Sortierung und
   Determinismus aufwendiger, Admin-IDs beliebig lang; der Bedarf für `se/backend/…` ist nicht belegt
   (D1, OQ-3).
6. **Physische Migration im selben Slice (Option g1)** — 18 Pins, ~150 Test-Literale und 26 Worktrees
   in einem PR, kollidierend mit paralleler Platform-Arbeit; der Nutzen wäre ein End-to-End-Beleg, den
   die Fixture-Tests bereits liefern (D10).
7. **Ordner-Mirroring im Export (Option c2, OQ-5)** — 98 Standalone-Dateien, Golden-Fixtures und jeder
   Skill-Pack-Konsument würden sich ändern, obwohl kein Ausgabekonsument Domänen kennt (D8).

## Risiken

| ID | Risiko | Minderung | Restrisiko |
|---|---|---|---|
| R1 | Duplikat-Stem während einer Migration; unklar, welche Datei gewinnt | IC-3-Fehlerpfad dokumentiert die Auflösungsreihenfolge (flach zuerst), AC-5 pinnt sie, die Meldung nennt beide Pfade | gering (Zustand ist laut) |
| R2 | ein vergessener Scanner liefert ein False-Negative, das wie ein grüner Lauf aussieht | IC-8-Tabelle als geschlossene Liste, AC-14-Grep-Guard, AC-11 je Scanner beobachtbar | gering |
| R3 | 26 registrierte Worktrees zeigen nach der Migration auf alte Pfade | D10 hält den Umzug aus diesem Change; die Migrations-Spec verlangt eine Worktree-Inventur vor dem `git mv` | mittel (außerhalb dieses Changes) |
| R4 | ~150 Pfad-Literale in einem Test erzeugen einen fehleranfälligen Diff | in diesem Change unberührt; die Migrations-Spec entscheidet über eine Umstellung auf Stem-IDs | mittel |
| R5 | eine zu lockere Admin-UI-Regel öffnet Traversal | `validate_role_id` als Allowlist, vier Negativfälle in AC-10, unveränderter Schreibpfad außerhalb `agents/1-generic` | gering |
| R6 | die `extends`-Korrektur (D11) macht einen toten Kompositionspfad lebendig; Rollen könnten andere Tools sehen | eigener Test (AC-8), ADR-Nennung in D11, Prüfung der zehn `extends`-Stellen (alle deklarieren `tools:` explizit) | gering |
| R7 | `config/domains.yaml` und die tatsächlichen Ordner laufen auseinander | benutzt-aber-nicht-deklariert = ERROR, deklariert-aber-unbenutzt = INFO mit Inventar (AC-13) | gering |
| R8 | Parallelarbeit am zweiten Doku-/Platform-Strang kollidiert | disjunkte Dateilisten; gemeinsame Berührungspunkte sind nur `docs/INDEX.md` und `CHANGELOG.md` (S6, zuletzt) | gering |
| R9 | `--validate` ist fail-closed in Bestandsprojekten mit versehentlichem Unterordner | Dot-Ordner und `__pycache__` werden übersprungen; alles andere ist ein echter Befund | gering |
| R10 | zwei `based-on`-Regexe urteilen unterschiedlich | AC-6 prüft beide Leser mit demselben Pin; das Test-Duplikat wird durch einen Import ersetzt (D6) | gering |
| R11 | Spec-Mechanik und Helper-Verhalten bei `max_depth > 1` laufen auseinander: die Spec nennt einen Wert > 1 „ungültig" (`ValueError`), der ausgelieferte Helper nimmt `max_depth=2` an und meldet Tiefe-2-Ordner stattdessen über `find_depth_violations`/`discovery.unknown-domain-folder` | der Contract-Wert bleibt `MAX_DEPTH = 1` (kein Produktionsaufrufer nutzt 2); die Abweichung ist im Helper-Docstring benannt und wird in der S6-T4-Abschlussverifikation gegen `tests/test_discovery_helper.py` geprüft | gering (der ERROR-Pfad deckt den Fehlerfall ab) |
