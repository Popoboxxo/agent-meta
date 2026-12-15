# Konfigurierbare Merge-Policy für Agent-Merges nach `main` (#783) — Spec

> Status: **APPROVED (2026-12-15)** — Freigabe durch den User (Mandat 2026-12-15: #783 umsetzen); OQ-3/OQ-4/OQ-9 mit den Spec-Empfehlungen entschieden.
> Rev. 2.1 (2026-12-15): Freigabe + OQ-3/OQ-4/OQ-9 entschieden (User-Mandat 2026-12-15); ADR-Datei als 0011 nummeriert, da 0009 durch 0009-domain-subfolders.md belegt.
> Rev. 2 (2026-12-13): Review RVW-783-1…16 eingearbeitet.
> Review-Grundlage: `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` — Verdict
> `CHANGES_REQUESTED` (2 blocker / 6 major / 6 minor / 2 info); Einarbeitung je Finding in
> Abschnitt „Review-Einarbeitung".
> **Issue:** #783 (offen, Phase I, „needs design"; Policy-Entscheidung des Nutzers, per Nutzer-Anweisung nicht autonom — `docs/plans/2026-10-07-bugfix-batch-2.md:283`)
> **Verwandt:** #1172 (Merge-Dispatch-Doku, geschlossen), #1181 (Commit-Authority), #1217 (Destructive-Gate/Ask), #1400 (Delivery-Contract), #768 (Admin-UI-Sektionen + Precedence-Muster, geschlossen), #1210 (Guard-Rollenbindung), #1314 (Doku-Index-Politik)
> **Unabhängig:** #1247 (Commit-Trailer), #1239, #1024 — kein Duplikat, keine Überlappung im Scope.
> **Vorgabe, bindend:** `docs/specs/2026-11-11-git-agent-merge-permission-spec.md` — führt #783 als Nicht-Ziel (`:46`, `:257`), verlangt Vorwegnahme-Vermeidung (`:133-135`) und die Trennung Convention boundary vs. Security boundary (`:136-144`).
> **Basis:** `agent-meta` v2.0.0-beta.17 (`README.md:3`), Arbeitsbaum 2026-12-13; alle `datei:zeile`-Anker in dieser Session nachgemessen (Anhang A).
> **Klassifikation:** **XL** — 34 handgeschriebene Dateien, **0 generierte Rebaselines** (Rev. 2; Rev. 1 rechnete 19 generierte Artefakte ein, die bei Default-off nicht entstehen, RVW-783-5). Ausgeliefert in **vier Slices**: S1 (M) · S2 (M, setzt S1 voraus) · S3 (L) · S4 (M).
> **Trace-Anker:** `spec-id: SPEC-merge-policy-783`

## Review-Einarbeitung

Alle 16 Findings des Reviews sind eingearbeitet. Kein Finding ist stillschweigend verworfen; die
einzige Teilablehnung steht in Zeile RVW-783-5 (Einstufungsfolge, nicht der Befund selbst).

| Finding | Severity | Lösung in Rev. 2 | Abschnitt |
|---|---|---|---|
| **RVW-783-1** Gate-Aktor undefiniert | blocker | **Aktor-Matrix** statt „unabhängig von Sentinel/Rolle": vier Aktor-Klassen (`human`, `agent:git`, `agent:other`, `non-agent`) aus den Signalen `AGENT_ID`, `EFFECTIVE_ROLE`, `IS_GIT_SENTINEL`, `SENTINEL_DISCARDED`, je Policy eine Allow/Deny-Zelle. `manual` ist damit operational („nur `human` merged"). Fehlerpfad „kein Aktor ermittelbar" definiert. Denial-Message nennt die Actor-Klasse und nur noch Wege, die dieses Gate **nicht** selbst blockiert. Zusatzbefund aus der Messung: `git merge` im Main-Chat ist bereits durch das bestehende Mutations-Gate verboten (`impl:826-838`), die Message darf es deshalb nicht als Ausweg nennen. Offene Mensch-Bestätigung als **OQ-9**. | IC-4, D12, Option (e), OQ-9, R11, AC-4, AC-5 |
| **RVW-783-2** `merge-gate-hook` ohne IC/Datei | blocker | Neuer **IC-10 — Capability-Deklaration** (`config/ai-providers.yaml`, `capabilities`-Liste je Provider; Leser `provider_has_capability` `providers.py:885`), inkl. Fallback (fehlende Deklaration = `False` = Prosa-Text) und Deklarationsregel (`provider_hooks_supported` `:1177`). S3 enthält `config/ai-providers.yaml` und die capability-sensitive `tests/test_template_slimming_equivalence.py`. Neuer Consistency-Check `merge-policy.capability-mismatch` (ERROR) verhindert eine Deklaration ohne verifizierte Hook-Verdrahtung. | IC-10, IC-5, IC-6, S3, AC-6 |
| **RVW-783-3** Platzierung hinter Strict-`exit 0` | major | Gate sitzt jetzt **vor** dem Strict-Block: eigener Block nach der Strict-Auflösung und **vor** `if [ "$STRICT" = "true" ]` (`impl:796`), also vor dem Strict-Exempt-`exit 0` (`:806-807`) und vor dem Mutation-Gate (`:826`); Begründung wie beim BOM-Gate (`:683-694`) ergänzt. Testfall „Strict-Mode + `git`-Sentinel + `git merge` → exit 2 unter `deny`". | IC-4, S2, AC-5 |
| **RVW-783-4** 6 Zustände, widersprüchliche Kombinationen | major | **Zustandstabelle** über alle 6 Kombinationen: 4 erlaubt, 2 verboten (`agent-allowed`+`warn`, `agent-allowed`+`deny`) mit je einer Begründung. Konsistenzregel als `merge-policy.incompatible` (ERROR im Sync, Normalisierung auf `agent-allowed`/`off` im Hook). D2 lautet jetzt „zwei unabhängig auflösbare, aber nicht beliebig kombinierbare Größen". | IC-1, IC-6, D2, Option (g), AC-10 |
| **RVW-783-5** AC-7 vs. 19 Rebaselines | major | Widerspruch zugunsten von AC-7 aufgelöst (Option f1): bei Default `manual`/`off` rendert der Block `""` (inaktiver Simple-If → `""`, `variables.py:1002-1009`), also **keine** Rebaseline. IC-8 wird zum „Nachweis der Diff-Leere"; 19 generierte Artefakte entfallen, S3 hat 0 generierte Dateien; Nachweis in AC-13. **Teilablehnung:** die Folgerung „dann ist es L statt XL" wird nicht übernommen — die Rev.-2-Dateizählung ergibt 34 handgeschriebene Dateien (8+6+11+9, je Slice aufgelistet), und >20 bleibt das XL-Kriterium; das Review hatte offenbar nur Nicht-Test-Quelldateien gezählt. | IC-8, IC-9, S3, AC-13, Header „Klassifikation" |
| **RVW-783-6** AC-11 überzeichneter Zähler-Pin | major | Pin **echt gemacht** statt abgeschwächt: `tests/test_merge_pattern_docs.py` erhält zwei `count(...) == 1`-Assertions für `agents/1-generic/{git,orchestrator}.md` (Messung Rev. 2: in beiden Dateien steht `#783` und `#1172` heute je **genau 1×**, `git.md:83`, `orchestrator.md:308`) — die Datei kommt damit in S3. AC-14 trennt explizit: Zähler-Pin für alle drei Dateien, Satz-Lage-Assertion nur für `use-orchestrator.md`. Der Policy-Text referenziert weiterhin `SPEC-merge-policy-783` (kein `#783`). | IC-9, S3, AC-14 |
| **RVW-783-7** AC-7-Prüfkommando belegt nichts | major | AC-7 in zwei prüfbare Kriterien getrennt: **AC-7** Render-Identität über Variablen-Vertrag (`MERGE_POLICY_BLOCK == ""`, `MERGE_GATE_ENABLED == "false"`) **plus** `substitute()`-Render der beiden Templates mit Anker-Adjazenz-Assertion (Muster `tests/test_git_section_variables.py:88`), **AC-8** Guard-Verhalten (Default `off` → `exit 0` für `git`-Sentinel-Merge). `sync.py --check` nur noch als zusätzliche Prüfung genannt (Drift-Gate gegen den Arbeitsbaum, `sync.py:136-150`; `/.claude/*` ist gitignored, `.gitignore:36`). | AC-7, AC-8 |
| **RVW-783-8** AC-5 ohne Testartefakt | major | `tests/test_admin_server.py` in S4 aufgenommen; AC-11 stützt sich auf einen echten Endpoint-Test (HTTP 400 + `project.yaml` byte-unverändert), `grep -c` nur als Zusatz. | IC-7, S4, AC-11 |
| **RVW-783-9** Anhang C gated auf scheinbare OQs | minor | OQ-1 ist **entschieden** (Default a1, kein Kompatibilitätsrisiko: kein Projekt im Repo hat einen `git:`-Block, kein Konsument — `.meta-config/project.yaml` ohne `git:`); OQ-2 ist per **N9** entschieden (kein `auto`, keine Schema-Aufnahme). Anhang C: Plan startet auf den dokumentierten Defaults; vor S2 nur **OQ-3** und (vor S3) **OQ-4** zu bestätigen, dazu OQ-9 (Aktor-Ausnahme). | Anhang C, OQ-Tabellen |
| **RVW-783-10** Spiegelstelle fehlt in S1 | minor | `tests/README.md` in S1 aufgenommen; IC-8 nennt zusätzlich die Golden-Doc-Kommentarstelle (`tests/test_orchestrator_topology_docs.py:1181-1182` nennt beide Spiegelstellen wörtlich). | IC-8, S1 |
| **RVW-783-11** S2 nicht eigenständig reviewbar | minor | S2 ist explizit als „setzt S1 voraus" deklariert (Resolver-Import + Schema-Gültigkeit der neuen Keys); AC-9 (Parität) ist als **S1+S2-Integrations-AC** ausgewiesen, nicht als S2-Alleinnachweis. Die Slice-Reihenfolge bleibt. | S2, AC-9 |
| **RVW-783-12** Fail-open verwischt „fehlt" vs. „unlesbar" | minor | Drei Fehlerklassen getrennt: Key fehlt → Default `manual`/`off` (kein Finding). Config unlesbar → `merge-policy.unreadable` (ERROR, Sync) und im Hook Warnung mit explizitem Zusatz „merge enforcement disabled". Wert ungültig → `merge-policy.invalid`. Zusätzlich rendert der Prompt bei unlesbarer/ungültiger Config einen Fail-safe-Hinweis, analog `AUTO_COMMIT_ENABLED` (`config.py:3488-3496`). | IC-2, IC-6, D9, IC-5 |
| **RVW-783-13** vierter Pfad (Push-to-main) unbenannt | minor | In N3 ausdrücklich als Nicht-Ziel **benannt** (Variante 2 der Forderung, nicht die Intent-Erweiterung): Push auf `git.main-branch` bleibt `dod-push-check.sh` überlassen. Präzisierung mit Messung: dieses Gate ist `enabled_by_default: false` (`dod-push-check.sh:8`) — die Vollständigkeitsaussage gilt deshalb nur bei aktiviertem Hook; als Risiko **R10** und als Planner-Hinweis geführt. | N3, D6, R10, Anhang B |
| **RVW-783-14** Shell-Aufrufvertrag fehlt | minor | IC-3 ergänzt Exit-Code-Kontrakt (0 = genau ein gültiges Wort; ≠0/leer/unbekannt = Guard behandelt als `none` **plus** stderr-Warnung), stdout-Disziplin (ein Wort, kein weiterer Text) und den Dispatch-Sonderfall in `hook_guard_policy.py main()` (`:212-213` behandelt heute nur `sentinel` als stdin-Leser). | IC-3, AC-3 |
| **RVW-783-15** Default `manual` beschreibt Ist-Zustand falsch | info | D2/IC-1 und der ADR-Auftrag (S1, Datei 3) enthalten den Satz „Default `manual` = gewünschte Autorität, nicht Ist-Zustand; Ist-Zustand heute = `agent-allowed` (OQ-5)". | D2, IC-1, S1, OQ-5 |
| **RVW-783-16** bedingter Platzhalter in S1 | info | `tests/test_config_null_blocks.py` ist aus S1 entfernt (Default a1 → kein `_MAPPING_BLOCKS`-Eintrag); die (a2)-Konsequenz steht als Satz in Option (a), nicht als Datei in der Liste. | S1, Option (a) |

**Zählung Rev. 2:** 16 von 16 eingearbeitet, davon 1 mit begründeter Teilablehnung (RVW-783-5,
nur die Einstufungsfolge). 2 Blocker geschlossen (IC-4 Aktor-Matrix, IC-10 Capability-Kontrakt).

## Problem

Merge-Berechtigung ist heute **Prosa, kein Gate**: `rules/1-generic/delivery-contract.md:33` (DC-8) sagt, *wie* gemergt wird, sagt aber nicht, *wer* mergen darf; `agents/1-generic/git.md:81` listet den Merge als Operation ohne Bedingung; `agents/1-generic/orchestrator.md:308` beschreibt nur den Dispatch-Pfad. Eine projekt- oder anbieterspezifische Merge-Policy existiert nicht — weder als Config-Key noch als Hook-Entscheidung noch als gerenderte Prompt-Aussage.

### Issue-Claims gegen den gemessenen Stand (Zeilen selbst geprüft, 2026-12-13)

| # | Acceptance Criterion (Issue) | Fundstelle heute | Befund | Status |
|---|---|---|---|---|
| 1 | Config-Key + JSON-Schema + Sync-Validator | `config/project-config.schema.json:2248-2297` — `git`-Block mit genau `platform`, `remote-url`, `main-branch`, `branch-prefixes`, `additionalProperties: false` (`:2296`) | Kein Merge-Feld; `grep -R "merge_policy\|merge-policy\|merge_gate" scripts/` = **0** Treffer | **fehlt** |
| 2 | Precedence `provider-override > project > default` | Muster vorhanden: `schema.json:1518` (`context_file.provider-overrides`), `:2125` (`subagent_permissions.provider-overrides`, „Resolution: provider override > project value > framework default 'off'"), `:3601` (`repo_containment`), `:3743` (top-level `provider-overrides`) | Kein Merge-Schlüssel; das Muster ist vierschichtig belegt und wiederverwendbar | **fehlt, Muster belegt** |
| 3 | Guard verweigert Merge-Token policy-abhängig | `git merge` ist Mutation: `hooks/1-generic/lib/hook_guard_scan.py:24`, `hooks/1-generic/lib/kernel/git_gate.py:18`; Mutation-Gate `hooks/1-generic/orchestrator-guard-impl.sh:826-838` | Gate greift **nur ohne** `git`-Sentinel (`:826`, `IS_GIT_SENTINEL != 1`); der `git`-Agent darf heute **unbedingt** mergen. `gh pr merge` wird **gar nicht** klassifiziert: `hook_guard_scan.py:852-854` (`if cmd != 'git': … continue`) | **teilweise** |
| 4 | Prompt-Rendering der effektiven Policy | Nur statische Prosa: `agents/1-generic/git.md:83` (#1172-Absatz), `agents/1-generic/orchestrator.md:307-309`, `rules/1-generic/delivery-contract.md:31-37` | Keine Variable, kein Block, keine Modusangabe im gerenderten Prompt | **fehlt** |
| 5 | Admin-UI-Sektion | `scripts/admin-server.py:274` whitelistet `"git"` als schreibbare Sektion; Formular `docs/ui/admin-ui.html:8124-8165` | Sektion existiert, kennt aber nur `platform`/`remote-url`/`main-branch`/`branch-prefixes` | **fehlt (Feld)** |
| 6 | Consistency-WARNING | Infrastruktur `scripts/lib/consistency/config_unknown_keys.py:1-12`; WARNING-Muster `scripts/lib/consistency/subagent_permissions.py:100-111` (`subagent-permissions.no-hook-support` `:103`) | Kein `merge-policy.*`-Check | **fehlt** |
| 7 | Default unverändert (`manual`) | Faktisches Gate ist Prosa: `rules/1-generic/delivery-contract.md:33` | „Unverändert" gilt nur, solange **keine** Deny-Mechanik im Default läuft (siehe Spannungsfeld unten) | **implizit, korrekturbedürftig** |
| 8 | Tests (Resolution, Guard, Schema, UI) | `grep -R "merge_policy" tests/` = **0**; vorhanden nur `tests/test_merge_pattern_docs.py:39-45,48-57` (pinnt `#783`-Zähler = 1 in `rules/1-generic/use-orchestrator.md:52`) | Keine Testabdeckung | **fehlt** |

### Der blinde Fleck: `gh pr merge` erreicht den Klassifikator nicht

`hook_guard_scan.py:846-854` liest das Kommandowort; alles außer `git` setzt `all_git = False` und wird **ohne** Mutations-/Destruktiv-Prüfung übersprungen (`:852-854`). `grep "'gh'\|\"gh\"\|gh pr" hooks/1-generic/lib/hook_guard_scan.py` = **0 Treffer**. Gleichzeitig ist `gh pr merge` der **dokumentierte kanonische** Merge-Pfad (`rules/1-generic/delivery-contract.md:33`: „`gh pr merge --merge` or the REST API merge"), und der `git`-Agent führt ihn aus (`agents/1-generic/git.md:81`). Eine Policy, die nur `git merge` prüft, wäre damit **wirkungslos gegen den einzigen benutzten Pfad**. Ein `gh pr merge`-Erkenner existiert bereits im Repo, aber in einem anderen Modul (PostToolUse-Lifecycle): `hooks/1-generic/lib/hook_lifecycle_event.py:37`, `:208-211` (`is_pr_merge`).

### Spannungsfeld Default (Korrektur an Issue-AC 7)

Der Issue-Text unterstellt, der Default `manual` sei „unverändert", weil das heutige Gate Prosa ist. Das ist nur halb richtig: ein **Deny-Gate im Default** würde den heute funktionierenden `git`-Agenten-Merge (`impl:826` exempted ihn) blockieren und damit das Verhalten **verschärfen**. Diese Spec trennt deshalb **Autorität** (wer darf mergen) von **Durchsetzung** (ob ein Hook das prüft) — siehe D2 und IC-1.

### Der heute einzige funktionierende Merge-Pfad im Harness

Nachgemessen (Rev. 2, RVW-783-1): Das Mutations-Gate verbietet `git merge` **jedem** Aufrufer ohne `git`-Sentinel — auch dem Main-Chat (`impl:826-838`, Main-Chat-Text `:830`). Im Strict-Mode wird zusätzlich jede Main-Chat-Bash-Call vorher abgewiesen (`:796-815`, Exempt nur für Sentinel `:806-807`). Konsequenzen, die die Spec tragen muss:

1. Der `git`-Agent ist heute der **einzige** Akteur, der (via Sentinel-Exempt) mergen darf — das ist semantisch `agent-allowed`, unabhängig davon, was DC-8 sagt (OQ-5).
2. Der Satz „the human merges from the main chat" ist für `git merge` **falsch** (Mutations-Gate) und im Strict-Mode auch für `gh pr merge` (Strict-Block). Die Denial-Message darf ihn deshalb nicht als generellen Ausweg anbieten (IC-4).

### Fehlzuordnungen und Präzisierungen (korrigierte Anker)

1. `docs/plans/2026-10-06-bugfix-wave-plan.md:307` etikettiert #783 als „Folgefix zu #528 (Output-Contract-Ratchet-Erweiterung)" mit Zielpfad `tests/test_contract_labels.py`. **Falsch** — #783 ist die Merge-Policy; der Plan-Eintrag ist eine Verwechslung und wird in S4 als Doku-Korrektur mitgeführt (kein Code-Bezug).
2. `agents/1-generic/_reference-agent.md:54` („Contradictions → `main_chat`, do not auto-merge") und `:167` („auto-merge on contradictions") meinen **A2A-Ergebnis-Merging**, nicht Git-Merge. Sie sind **keine** Render-Stellen der Policy und bleiben unverändert; sie werden hier nur geführt, damit sie nicht erneut als Beleg zitiert werden.
3. `docs/plans/systemaudit-umsetzungsplan-2026-11-25.md:208-211` nennt einen Dreizeiler („Key definieren, `git`-Template + `dod-push-check.sh` anpassen, Doku in `docs/guides/ci/`"). Die `dod-push-check.sh`-Zeile ist **nicht** übernommen: Push-Compliance (`hooks/1-generic/dod-push-check.sh`) ist eine andere Grenze als Merge-Berechtigung (Nicht-Ziel N3, präzisiert um R10).
4. Die drei Modusnamen `manual`/`agent-allowed`/`auto` sind **repo-intern vorgeprägt**: `docs/specs/2026-12-09-delivery-contract-spec.md:61` (Nicht-Ziel „Merge-**Berechtigung** (`manual`/`agent-allowed`/`auto`) → #783") und `:298` (R-5: „DC-8 ist Default, #783 darf sie ersetzen"). Die Spec übernimmt diese Vokabeln statt neue zu erfinden.

## Ziel

1. **Eine auflösbare Policy:** Merge-Autorität und Merge-Durchsetzung sind je ein Config-Wert mit der Precedence `provider-override > project > Default`, auflösbar über **eine** Funktion (`resolve_merge_policy`) für Render, Hook, Admin-UI und Consistency-Check.
2. **Schema-Wahrheit:** beide Werte sind im `git`-Block schema-validiert (Enum, Default), `sync.py --validate` meldet jeden ungültigen Wert mit `merge-policy.*`-Präfix.
3. **Wirksames Gate:** der Guard klassifiziert **beide** realen Merge-Pfade (`git merge`, `gh pr merge`) plus den REST-Pfad als Merge-Intent, bevor irgendein Sentinel- **oder Strict-Mode**-Pfad greift — und verweigert policy-abhängig **rollenbewusst** (Aktor-Matrix) mit einer Denial-Message, die Policy-Wert, Quelle, Akteur und einen real erreichbaren Ausweg nennt.
4. **Prompt-Wahrheit:** der gerenderte `git`- und `orchestrator`-Prompt nennt die **effektive** Policy (Wert + Herkunft + Durchsetzungsgrad), wobei der Durchsetzungsgrad aus einer **deklarierten** Capability stammt (IC-10), nicht aus Provider-Namen; Provider ohne Gate-Fähigkeit erhalten einen byte-identischen Fallback.
5. **Sichtbarkeit:** Admin-UI-Sektion `Git` editierbar, `docs/api/admin-ui-reference.md` mit `help-id` dokumentiert.
6. **Drift-Erkennung:** ein WARNING-/ERROR-Check erkennt (a) ungültige Werte, (b) verbotene Kombinationen, (c) unlesbare Config, (d) `deny`/`warn` bei Providern ohne deklarierte Gate-Fähigkeit, (e) eine Capability-Deklaration ohne verifizierte Hook-Verdrahtung, (f) Divergenz zwischen gerendertem Template und aufgelöster Policy.
7. **Keine Verhaltensänderung ohne Opt-in:** ohne `git`-Policy-Block sind gerenderte Dateien und Guard-Verhalten byte-identisch zur Baseline (AC-7, AC-8), und es entstehen **keine** Golden-Rebaselines (AC-13).

## Nicht-Ziele

- **N1 — Keine Implementierung.** Diese Spec enthält Signaturen und Kontrakte, keinen Produktivcode.
- **N2 — Keine Vermischung mit `auto_commit`.** `auto_commit` regelt *wer committen darf* (`scripts/lib/auto_commit.py:334-357`), nicht *wer mergen darf*. Kein gemeinsamer Key, kein gemeinsamer Resolver, keine gemeinsame Admin-UI-Sektion.
- **N3 — Keine Änderung an Branch-Guard, DoD-Push-Check, Repo-Containment, Destructive-Gate.** `dod-push-check.sh`, `repo-containment-impl.sh` und der #1217-Ask-Pfad (`impl:696-751`) bleiben unangetastet. **Präzisierung (RVW-783-13):** ein direkter `git push origin main` ist ein Merge-Äquivalent und wird von dieser Policy **nicht** klassifiziert (`merge-intent` kennt ihn nicht, `hook_guard_scan.py:24` führt `push` nur als Mutation). Er bleibt Nicht-Ziel, weil `dod-push-check.sh:7` Push auf `main`/`master` blockt — die drei Merge-Pfade sind **nur zusammen mit diesem Gate** vollständig, und dieses Gate ist `enabled_by_default: false` (`:8`), siehe R10.
- **N4 — Keine Merge-Allow-Regel / kein `permissions.allow`.** Die Merge-*Erlaubnis* gegenüber dem Auto-Mode-Classifier bleibt Nicht-Ziel von `docs/specs/2026-11-11-git-agent-merge-permission-spec.md` (#1172).
- **N5 — Kein Provider-Name im Code.** Kein neuer `if provider == "…"`-Zweig; Unterschiede laufen über Capability-Flags (`config/ai-providers.yaml`, `capabilities`-Liste) und das bestehende Resolver-Muster `_git_sentinel_scope_vars` (`scripts/lib/agent_sync.py:743`).
- **N6 — Keine Aussage über Harness-Wirkung.** Ob ein Hook-`deny` den Auto-Mode-Classifier beeinflusst, ist **nicht verifiziert** und nicht Teil dieser Spec.
- **N7 — Keine Änderung an `agents/1-generic/_reference-agent.md`** (A2A-Merging, siehe Präzisierung 2).
- **N8 — Keine Änderung an `rules/1-generic/use-orchestrator.md`.** Der `#783`-Zähler ist dort auf 1 gepinnt (`tests/test_merge_pattern_docs.py:52`); der Satz `:93` bleibt als deskriptive Prosa, die neue normative Aussage lebt in `delivery-contract.md` (IC-9).
- **N9 — Kein `auto`-Modus.** Mit dem Review als entschieden geführt (OQ-2 → entschieden): keine belegte Anforderung, irreversible Wirkung auf `main`; das Schema listet `auto` nicht. Eine spätere Einführung wäre eine eigene Spec.
- **N10 — Keine Security-boundary-Behauptung.** Das Gate ist eine **Convention boundary** (`git-agent-merge-permission-spec.md:136-144`); wer den Harness verlässt, wird nicht geprüft, und auf Providern ohne verlässliches `agent_id` ist ein Agent im Main-Thread nicht von einem Menschen unterscheidbar (R11). Die Spec behauptet nichts Stärkeres.
- **N11 — Keine Änderung am `hook_guard_scan`-Ausgabeformat.** Weiterhin genau fünf Wörter (`impl:595-603`, `:631`, `:665-680`); die neue Klassifikation lebt im eigenen Primitiv (IC-3).

## Interface Contracts

Alle ICs nennen Datei, Zielsymbol, Signatur bzw. Kontrakt und Fehlerpfade. Arbeitsnamen (`git.merge-policy`, `git.merge-enforcement`, `MERGE_*`, `merge-intent`, `merge-gate-hook`) sind **provisorisch**; OQ-1 ist auf (a1) entschieden, die Umbenennung berührt genau die in IC-1 gelisteten Stellen.

Nummerierung: IC-10 (Capability-Deklaration) steht aus Ordnungsgründen am Ende, gehört inhaltlich zu IC-5; die IC-Nummern aus Rev. 1 bleiben dadurch stabil.

### IC-1 — Schema-Kontrakt `git.merge-policy` + `git.merge-enforcement`

- **Datei:** `config/project-config.schema.json`, Objekt `properties.git` (`:2248-2297`), `additionalProperties: false` (`:2296`).
- **Kontrakt:** zwei neue Properties **innerhalb** von `git`:

  | Property | Typ | Enum | Default | Semantik |
  |---|---|---|---|---|
  | `merge-policy` | string | `manual`, `agent-allowed` | `manual` | **Autorität:** wer darf mergen |
  | `merge-enforcement` | string | `off`, `warn`, `deny` | `off` | **Durchsetzung:** prüft der Guard das |

- **Kombinations-Kontrakt (RVW-783-4):** nicht jede Kombination ist zulässig; die Zustandstabelle steht in IC-2 und ist im Schema als Beschreibung, in IC-6/IC-2 als Prüfung verankert. Verboten sind `agent-allowed`+`warn` und `agent-allowed`+`deny`.
- **Precedence-Kontrakt (vierschichtig, Muster `:2125`):** `git.provider-overrides.<provider>.merge-policy` > `git.merge-policy` > Default `manual`; analog für `merge-enforcement` (`off`). Der neue `git.provider-overrides`-Teilbaum erhält selbst `additionalProperties: false`.
- **Semantik-Klarstellung (RVW-783-15):** `manual` ist die **gewünschte** Autorität, nicht der Ist-Zustand; der Ist-Zustand im Repo ist heute `agent-allowed` (der `git`-Agent merged via Sentinel-Exempt, `impl:826`). Dieser Satz gehört wörtlich in den ADR (S1, Datei 3).
- **Validierungs-Kontrakt:** Schema-Enum ist die erste Instanz; die zweite ist der stdlib-Validator (IC-2), weil `sync.py` ohne `jsonschema` laufen muss (Vorbild `scripts/lib/auto_commit.py:360-372`).
- **`additionalProperties: false`-Konsequenz:** ein Tippfehler wie `git.merge-policyy` ist **kein** stiller No-Op, sondern Schema-Fehler. Weil `scripts/lib/consistency/config_unknown_keys.py:11` verschachtelte Objekte **bewusst** nicht prüft, ist ein zusätzlicher, tieferer Check nötig (IC-6, `merge-policy.unknown-key`).
- **Fehlerpfade:** falscher Typ (`merge-policy: 3`) → `merge-policy.invalid`; unbekannter Enum-Wert → `merge-policy.invalid`; verbotene Kombination → `merge-policy.incompatible`; fehlender Block / `git: null` → Default `manual`/`off`, kein Fehler.
- **Ort der Umbenennung bei einer späteren Umbenennung:** Schema (2 Stellen), IC-2-Konstanten, IC-8-Feld-IDs, IC-6-Meldungstexte, IC-5-Variablennamen, IC-10-Capability-Name.

### IC-2 — Resolver `scripts/lib/merge_policy.py` (neu)

```python
MERGE_POLICIES: tuple[str, ...] = ("manual", "agent-allowed")     # "auto" ist Nicht-Ziel (N9)
MERGE_ENFORCEMENTS: tuple[str, ...] = ("off", "warn", "deny")
INCOMPATIBLE: frozenset[tuple[str, str]] = frozenset({
    ("agent-allowed", "warn"), ("agent-allowed", "deny"),
})
CHECK_PREFIX = "merge-policy."                                     # alle Meldungen greppbar

@dataclass(frozen=True)
class MergePolicyResolution:
    policy: str                 # effective authority
    enforcement: str            # effective enforcement
    policy_source: str          # "provider-override:<name>" | "project" | "default" | "invalid"
    enforcement_source: str     # dito
    invalid: tuple[str, ...] = ()   # e.g. ("merge-policy.invalid: git.merge-policy='aot'",)

def resolve_merge_policy(config: Mapping[str, Any], provider: str) -> MergePolicyResolution: ...

def merge_policy_violations(config: Mapping[str, Any]) -> list[str]:
    """Schema-/Kombinations-Verstöße der git.*-Policy-Keys, Präfix ``merge-policy.``."""

def render_merge_policy_block(resolution: MergePolicyResolution) -> str:
    """Prosa-Block (Wert + Herkunft + erlaubte Pfade); leer genau bei (manual, off) ohne invalid."""

def render_merge_policy_notice(resolution: MergePolicyResolution) -> str:
    """Fail-safe-Hinweis bei invalid/incompatible/unreadable; sonst ``""``."""
```

- **Kontrakt:** reine stdlib-Funktionen, keine Seiteneffekte, kein Provider-Name im Code — `provider` ist ein Datenwert, verglichen wird nur gegen Schlüssel von `provider-overrides`.
- **Zustands-Kontrakt (6 Kombinationen, 4 zulässig) — RVW-783-4:**

  | `merge-policy` | `merge-enforcement` | Status | Semantik (Wirkung im Guard) |
  |---|---|---|---|
  | `manual` | `off` | **zulässig** (Default) | Gate inert; Verhalten = heute; Block rendert leer |
  | `manual` | `warn` | **zulässig** | Agent-Merges (`agent:git`, `agent:other`) werden gemeldet, nicht blockiert |
  | `manual` | `deny` | **zulässig** | Agent-Merges blockiert, `human` ausgenommen (IC-4) |
  | `agent-allowed` | `off` | **zulässig** | Ist-Zustand heute; Gate inert |
  | `agent-allowed` | `warn` | **verboten** → `merge-policy.incompatible` | kein Subjekt: gewarnt würde auf dem sanktionierten Pfad |
  | `agent-allowed` | `deny` | **verboten** → `merge-policy.incompatible` | widerspricht der Autorität: `deny` hätte kein zusätzliches Subjekt, weil `agent:other` schon ohne diese Stufe verboten ist |

- **Fehlerpfad (drei Klassen getrennt, RVW-783-12):**
  1. **Key fehlt** (kein `git`-Block, `git: null`) → `manual`/`off`, `*_source = "default"`, kein Finding.
  2. **Wert ungültig** (Enum/Typ) → `invalid` gefüllt, Rückfall `manual`/`off`, `policy_source = "invalid"`. Sync: **ERROR** `merge-policy.invalid`; Hook: Warnung + `off`.
  3. **Config unlesbar** (YAML-Fehler, fehlende Datei bei vorhandenem Pfad, Interpreter-Fehler) → `invalid` mit `merge-policy.unreadable`, Rückfall `manual`/`off`. Sync: **ERROR**; Hook: Warnung mit dem ausdrücklichen Zusatz `merge enforcement disabled`; Prompt: Fail-safe-Hinweis über `render_merge_policy_notice` (Muster `AUTO_COMMIT_ENABLED`-Gate bei ungültiger Config, `config.py:3488-3496`).
- **Vertrag zwischen Resolver und Hook:** die Hook-Seite darf **nicht** importieren (flaches Deployment-Bundle), sie implementiert denselben Kontrakt als Primitive (IC-3) und wird über eine Paritätstest-Matrix (AC-9) gebunden.

### IC-3 — Guard-Klassifikation: `merge-intent` in `hooks/1-generic/lib/hook_guard_policy.py`

- **Datei/Symbol:** neues Primitiv `merge-intent` in `hook_guard_policy.py` (Subcommand-Stil wie `sentinel` `:15-35`, `allowlist-mode` `:38-47`, `strict` `:116-146`, `ask-enabled` `:149-167`). Zusätzlich das Lese-Primitiv `merge-policy` (IC-2-Kontrakt als Shell-Seite).
- **Signatur + Dispatch (RVW-783-14):** `merge-intent <cwd>` liest den Kommandostring von **stdin**; `merge-policy <config-path> <provider>` liest argv. Der bestehende Dispatch (`main()`, `:195-214`) kennt heute genau einen stdin-Leser (`sentinel`, `:212-213`) — `merge-intent` wird dort als **zweiter** stdin-Leser eingetragen (`if command in ("sentinel", "merge-intent")`), alle übrigen bleiben argv-basiert.
- **stdout-Disziplin:** `merge-intent` gibt **genau ein Wort** plus Zeilenende aus: `none` | `git-merge` | `pr-merge` | `api-merge`. Kein weiterer Text, keine Debug-Ausgabe auf stdout.
- **Exit-Code-Kontrakt (neu):** `0` = Ausgabe gültig (genau eines der vier Wörter). `≠0` oder leerer/unbekannter stdout → der Guard behandelt das Ergebnis als `none` **und** schreibt eine Warnung auf stderr (`ORCHESTRATOR_GUARD: merge-intent check produced no result; merge classification skipped.`). Ein Klassifikator-Crash darf weder als Freigabe noch als stiller Durchlauf gelten; die bestehende Fail-closed-Logik des Scans bleibt unberührt.
- **Erkennungsregeln:**
  1. `git … merge` → `git-merge` (Kommandowort `git`, Subkommando `merge`; Wrapper-Grammatik und globale Optionen wie `-C` werden wie in `hook_guard_scan.py:60-68` übersprungen).
  2. `gh pr merge …` → `pr-merge` (Wiederverwendung der Semantik von `hook_lifecycle_event.py:208-211`: `pr` und `merge` als adjazente Tokens **nach** dem Kommandowort `gh`).
  3. `gh api … -X PUT` auf einen Pfad, der auf `/pulls/<N>/merge` endet → `api-merge` (heuristisch: Token-Suche nach `/merge` gemeinsam mit `PUT`).
  4. Gemischte Kommandoliste (`git add && gh pr merge`) → stärkste Klasse gewinnt (`pr-merge`/`git-merge` schlägt `none`).
- **Lese-Primitiv `merge-policy` (Shell-Seite von IC-2):** Ausgabe `ok <policy> <enforcement> <policy_source> <enforcement_source>` oder `error <token>` (Token ∈ `missing-config`, `unreadable`, `invalid`, `incompatible`); Exit `0` in beiden Fällen, `≠0` nur bei falscher Argumentzahl — der Guard behandelt das wie `error unreadable` (Warnung + `off` + `merge enforcement disabled`).
- **Bewusste Entscheidung:** die Erweiterung landet **nicht** in `hook_guard_scan.py`. Dessen Ausgabeformat ist auf **exakt fünf Wörter** kontraktiert (`impl:595-603`, Feldzahl-Prüfung `:631`, Einzelwort-Validierung `:665-680`); ein sechstes Feld würde jeden Parser und jede Pin-Assertion brechen. Ein separates Primitiv ist byte-stabil für den Bestand und unabhängig testbar (N11).
- **Parität:** `hooks/1-generic/lib/kernel/git_gate.py` erhält dieselbe Klassifikation (dortige Mutationsmenge `:17-22`), damit der nicht-deployte Kernel nicht hinterherläuft (dokumentierte Migrationsschuld `:6-8`).
- **Fehlerpfade:** nicht auswertbares Kommando (unbalancierte Quotes) → `none` mit Warnung; ein `git merge` in einer Zeichenkette (`echo "git merge"`) bleibt `none` — die Grenzen sind die des bestehenden Tokenizers (`hook_shell_scan.py`), nicht neue.

### IC-4 — Gate-Platzierung, Aktor-Matrix und Denial-Message-Kontrakt

- **Datei:** `hooks/1-generic/orchestrator-guard-impl.sh`.
- **Platzierung (RVW-783-3, korrigiert):** eigener Block **nach** der Strict-Auflösung (`:761-783`, liefert `STRICT` und braucht `CONFIG_FILE`/`AGENT_META_PROVIDER` für das Lese-Primitiv) und **unmittelbar vor** `if [ "$STRICT" = "true" ]` (`:796`) — also **vor** dem Strict-Exempt-`exit 0` (`:806-807`) und **vor** dem Mutation-Gate (`:826`). Begründung wörtlich wie beim BOM-Gate (`:683-694`): „placed BETWEEN the tokenizer and the strict-mode sentinel exit 0 below on purpose, so neither a `git`/allowlist sentinel nor strict mode can bypass it" — ergänzt um „und nicht vom Strict-Exempt des Mutation-Gates übersprungen". Aktiv nur wenn `_MERGE_INTENT != none` **und** `_MERGE_ENFORCEMENT ∈ {warn, deny}`.
- **Aktor-Matrix (RVW-783-1) — wer ist Adressat des Gates:** abgeleitet aus den **bereits berechneten** Guard-Variablen, keine neue Payload-Auswertung:

  | Aktor | Erkennungssignal(e) im Guard | `manual` | `agent-allowed` |
  |---|---|---|---|
  | `human` | kein `AGENT_ID` (`:267`), kein `EFFECTIVE_ROLE`, `SENTINEL_DISCARDED=0` (`:377-382`) | **allow** | **allow** |
  | `agent:git` | `IS_GIT_SENTINEL=1` (`:495-509`; Payload-Rolle `git` bei `HOOK_ROLE_FIELD_RELIABLE=true` oder nicht verworfener Sentinel) | **deny** | **allow** |
  | `agent:other` | `AGENT_ID` nicht leer **oder** `_ROLE_ATTRIBUTION=payload-field` mit Rolle ≠ `git` **oder** `SENTINEL_DISCARDED=1` (geforgte Selbstattribution) | **deny** | **deny** |
  | `non-agent` | der Hook läuft nicht (Provider ohne verifizierte Hook-Verdrahtung, Aufruf außerhalb des Harness) | out of scope | out of scope |

  Begründungen: `agent:other` ist unter **beiden** Policies verboten, weil nur der `git`-Rolle ein Merge zusteht; das Gate ist für diesen Aktor bei `git merge` redundant zum Mutation-Gate (`:826`), wirkt aber für `gh pr merge` — dem heute **einzigen** ungeprüften Pfad. `human` ist ausgenommen, weil das Gate sonst den einzigen vom Menschen bedienbaren Weg schließt und `manual` nicht mehr operationalisierbar wäre.
- **Was `manual` konkret erlaubt (Operationalisierung):** `manual` + `deny` verbietet Merge-Kommandos **attribuierter Agenten** und lässt `human` durch. Real erreichbare menschliche Wege: (i) `gh pr merge` als **unattribuierter** Main-Chat-Aufruf in einem Projekt **ohne** Strict-Mode — dieses Gate lässt ihn durch (Aktor `human`), und kein anderes Gate klassifiziert `gh`; (ii) **außerhalb** des Harness (GitHub-Web-UI oder eigenes Terminal) — dort läuft kein Hook. **Nicht** als Weg genannt wird `git merge` im Main-Chat: das verbietet bereits das bestehende Mutations-Gate (`:826-838`), unabhängig von dieser Policy; in Strict-Mode-Projekten ist zusätzlich (i) durch `:796-815` geschlossen.
- **Bedingungen:** (1) `merge-enforcement` ist `deny` oder `warn`; (2) `_MERGE_INTENT != none`; (3) die Aktor-Matrix ergibt für `(policy, actor)` ein `deny` bzw. `warn`; (4) bei `warn` Ausgabe auf stderr + **kein** Exit (Weiterlauf zu den nachfolgenden Gates, damit ein späterer harter Block gewinnt — gleiche Regel wie beim #1217-Ask, `impl:733-751`).
- **Denial-Message-Kontrakt (Kopf + drei Zeilen, `exit 2` bei `deny`):**

  ```
  ORCHESTRATOR_GUARD: merge denied by policy '<policy>' (issue #783, spec SPEC-merge-policy-783).
  Actor: <human|agent:git|agent:other> — detected merge path: <git-merge|pr-merge|api-merge> — <first 200 chars of the command>
  Policy source: <policy_source> (<policy_source_detail>), enforcement: <enforcement> (<enforcement_source>)
  To proceed: set git.merge-enforcement to 'off', or have the human merge outside the agent harness (GitHub web UI or a plain terminal). `git merge` in the main chat stays blocked by the git-mutation gate; in strict-mode projects main-chat Bash stays blocked as well.
  ```

  Kopfzeile folgt dem bestehenden Präfix `ORCHESTRATOR_GUARD:` (`:627-634`, `:691-692`, `:809`, `:828-836`); die Kommando-Echo-Zeile folgt dem bestehenden Muster `Detected command: … | head -c 200` (`:835`). Die Actor-Angabe ist neu und macht die Entscheidung nachvollziehbar (Review-Forderung „welcher Aufruf gilt als der Mensch").
- **`warn`-Message:** gleicher Text mit `merge allowed by policy '<policy>' (warn mode …)` als Kopf und ohne `exit`.
- **Fail-closed-Grenze:** die Message enthält **nie** einen Token/Secret aus dem Kommando (Redigier-Muster wie `hook_guard_policy.py:174-178`).
- **Fehlerpfade:** Policy-Config unlesbar → `manual`/`off` + stderr-Warnung `merge enforcement disabled` (kein Deny); `merge-enforcement: deny` bei Providern ohne deklarierte Gate-Fähigkeit → der Hook läuft dort nicht bzw. der Prompt behauptet keine Durchsetzung; das ist eine **Convention boundary**, keine Security boundary (`git-agent-merge-permission-spec.md:136-144`, N10). Aktor nicht ermittelbar (kein Signal, Provider ohne `hook-agent-id`) → Klasse `human` (Freilassung), dokumentiert in R11.

### IC-5 — Prompt-Rendering-Kontrakt

- **Dateien:** `scripts/lib/config.py` (`build_variables`, Muster `:3488-3502`: `AUTO_COMMIT_ENABLED` + `AUTO_COMMIT_BLOCK` + Fail-safe-Gate bei ungültiger Config `:3491-3496`), `scripts/lib/variables.py` (`_FALSE_DEFAULT_CONDITIONALS` `:104`; `_conditional_active` `:843-853` — **fehlende** Variable hält ihren Block **aktiv**), `scripts/lib/consistency/placeholders.py` (`_BUILTIN_VARS` `:12` ff.), `scripts/lib/config.py` (`_VARIABLE_FALLBACKS` `:266-292`), `scripts/lib/agent_sync.py` (`_build_provider_vars` `:803`).
- **Neue Variablen:**

  | Variable | Typ | Default | Zweck | gesetzt in |
  |---|---|---|---|---|
  | `MERGE_POLICY_BLOCK` | string | `""` | gerenderter Prosa-Block (Wert + Quelle + erlaubte Pfade); leer genau bei `manual`/`off` ohne Fehler | `build_variables` |
  | `MERGE_POLICY_NOTICE` | string | `""` | Fail-safe-Hinweis bei `invalid`/`incompatible`/`unreadable` | `build_variables` |
  | `MERGE_POLICY_MODE` | string | `"manual"` | effektive Autorität (maschinenlesbar) | `build_variables` |
  | `MERGE_ENFORCEMENT` | string | `"off"` | effektive Durchsetzung (maschinenlesbar) | `build_variables` |
  | `MERGE_GATE_ENABLED` | `"true"`/`"false"` | `"false"` | `{{#if}}`-Gate; **muss** in `_FALSE_DEFAULT_CONDITIONALS` stehen | `build_variables` |
  | `MERGE_GATE_CLAIM` | string | `"prompt-level convention only, no verified hook wiring"` | Durchsetzungsaussage, capability-abhängig (IC-10) | `_build_provider_vars` |

- **Registrierungspflicht (fünf Stellen, alle im selben Slice):** `_BUILTIN_VARS` (kein Leak-Warning), `_VARIABLE_FALLBACKS` (kein `{{MERGE_*}}`-Leak), `_FALSE_DEFAULT_CONDITIONALS` (`MERGE_GATE_ENABLED`), `build_variables` (fünf Variablen), `_build_provider_vars` (`MERGE_GATE_CLAIM`, provider-skopiert).
- **Gate-Invariante (AC-7):** `MERGE_GATE_ENABLED == "true"` genau dann, wenn `MERGE_POLICY_BLOCK` **oder** `MERGE_POLICY_NOTICE` nicht leer ist. Bei `manual`/`off` ohne Fehler sind beide leer → der `{{#if}}`-Block fällt auf `""` (`variables.py:1002-1009`) und der Render ist byte-identisch. Marker stehen in eigenen Zeilen (das Muster `{{#if VAR}}\n?(…)\{\{/if\}\}\n?` konsumiert die angrenzenden Zeilenumbrüche, `variables.py:877-880`), sodass **keine** Leerzeile zurückbleibt.
- **Render-Stellen:** `agents/1-generic/git.md` unmittelbar nach dem #1172-Absatz (`:83`); `agents/1-generic/orchestrator.md` **außerhalb** des `{{#if ROLE_GIT_ACTIVE}}`-Blocks (`:307-309`, Einfügung nach `:309`) — die Lehre aus #1172 (`docs/superpowers/plans/2026-11-11-phase-d.md:189`: ein Satz **innerhalb** des Zweigs fehlt im gerenderten Output).
- **Capability-Grenze (N5, IC-10):** ob der Prompt eine *durchgesetzte* Policy behaupten darf, entscheidet die deklarierte Capability `merge-gate-hook` (`provider_has_capability`, `providers.py:885`, gelesen in `_build_provider_vars` `agent_sync.py:803` über eine neue reine Funktion `_merge_gate_claim_vars(pc)`, Muster `_git_sentinel_scope_vars` `:743`): Flag gesetzt → `"enforced by the orchestrator guard for attributed agent calls"`; nicht gesetzt → `"prompt-level convention only, no verified hook wiring"`. Kein Provider-Name im Code. Die Aussage bleibt bewusst schwächer als „alle Merges werden geprüft", weil `human`-Aufrufe ausgenommen sind (IC-4).
- **Fehlerpfade:** Variable nicht registriert → `placeholders`-Consistency-Warning oder Literal-Leak im Prompt; Gate nicht in `_FALSE_DEFAULT_CONDITIONALS` → Block rendert **immer** (Default-true-Semantik `:843-853`) und bricht AC-7; Capability nicht deklariert (IC-10-Fehlerfall) → Claim bleibt bei der schwachen Variante (kein stiller Claude-Fallback, `providers.py:890-893`).

### IC-6 — Consistency-Check `scripts/lib/consistency/merge_policy.py` (neu)

- **Datei/Symbol:** `check_merge_policy(agent_meta_root: Path, config_path: Path | None = None) -> list[Finding]`, Registrierung als Import+Aufruf in `scripts/lib/cli_commands.py` (Muster `:892-894` und `:2110-2111`).
- **Finding-IDs (Präfix `merge-policy.`, Severity):**

  | ID | Severity | Bedingung |
  |---|---|---|
  | `merge-policy.invalid` | **ERROR** | Enum-/Typ-Verstoß in `git.merge-policy`/`git.merge-enforcement` (auch in `provider-overrides`) |
  | `merge-policy.incompatible` | **ERROR** | verbotene Kombination aus IC-2 (`agent-allowed`+`warn`, `agent-allowed`+`deny`) |
  | `merge-policy.unreadable` | **ERROR** | Config existiert, ist aber nicht parsebar (RVW-783-12) |
  | `merge-policy.unknown-key` | **ERROR** | unbekannter Schlüssel unter `git` oder `git.provider-overrides.<p>` (schließt die Lücke aus IC-1, weil `config_unknown_keys.py:11` nur Top-Level prüft) |
  | `merge-policy.no-hook-support` | WARNING | `merge-enforcement ∈ {warn, deny}` bei einem Provider **ohne** deklarierte Capability `merge-gate-hook` (IC-10) |
  | `merge-policy.capability-mismatch` | **ERROR** | Capability `merge-gate-hook` deklariert, aber `provider_hooks_supported(pc)` (`providers.py:1177`) ist `False` — eine Durchsetzung würde behauptet, die nichts verdrahtet |
  | `merge-policy.render-drift` | **ERROR** | gerenderter Policy-Block widerspricht der aufgelösten Policy (Wert/Modus im Template ≠ Resolver-Ergebnis) — Muster `check_subagent_permission_templates` (`subagent_permissions.py:116-127`) |

- **Nicht-fatal-Regel:** WARNING-Findings lassen `rc 0`; ERROR-Findings schlagen `sync.py --validate` fehl. `merge-policy.invalid`/`incompatible`/`unreadable` sind ERROR, weil ein stiller Fallback sonst eine gewollte Freigabe oder Verschärfung unsichtbar zurücknimmt.
- **Fehlerpfade:** fehlende Config → `[]`; nicht parsebare Config → `merge-policy.unreadable` (kein Crash).

### IC-7 — Admin-UI-Sektionsvertrag `Git`

- **Dateien:** `scripts/admin-server.py` (`PROJECT_WRITABLE_SECTIONS` `:249-287`, `"git"` bereits enthalten `:274` — **keine** Whitelist-Änderung nötig), `docs/ui/admin-ui.html` (Sektion `route: "/project/git"` `:1654`; Formular `:8124-8165`; Schreibpfad `saveProjectSection("git", …)` `:8144`), `docs/api/admin-ui-reference.md` (Abschnitt `### Git` `:187-197`, Marker `<!-- help-id: project_instance-git -->` `:188`).
- **Kontrakt:** drei neue Steuerelemente, je Auswahlfeld mit Hilfetext und Quelle-Anzeige:

  | Feld-ID | Schlüssel | Werte | Hilfetext-Kern |
  |---|---|---|---|
  | `git-merge-policy` | `merge-policy` | `manual`, `agent-allowed` | „manual = only the human merges (agent merges are denied); agent-allowed = the `git` role merges an approved PR under DC-8" |
  | `git-merge-enforcement` | `merge-enforcement` | `off`, `warn`, `deny` | „off = documentation only (today's behaviour); warn = agent merges are reported; deny = the orchestrator guard blocks agent merge commands" |
  | `git-merge-policy-provider-override` | `provider-overrides.<p>.merge-policy` | je Provider | „Precedence: provider override > project > default" |

- **Dokumentationspflicht:** jeder neue Feld-Hilfetext erhält einen `<!-- help-id: field-… -->`-Block in `docs/api/admin-ui-reference.md`; fehlt er, meldet `docs.ui_help_mappings` einen Fehler (`scripts/lib/consistency/docs.py:64,91`).
- **Fehlerpfade (serverseitig, prüfbar per Endpoint-Test):** unbekannter Enum-Wert → HTTP 400 vor dem Schreiben; **verbotene Kombination** (`agent-allowed`+`deny`) → HTTP 400 vor dem Schreiben (Spiegel von `merge-policy.incompatible`, sonst schreibt die UI einen Zustand, den der Check danach als ERROR meldet); fehlender `help-id` → Consistency-ERROR; Schreiben von `provider-overrides` mit unbekanntem Provider-Schlüssel → HTTP 400 (Kontrakt aus IC-6 `merge-policy.unknown-key`, serverseitig gespiegelt). In allen 400-Fällen bleibt `project.yaml` byte-unverändert.
- **Default-Invariante:** ohne gesetzte Felder schreibt die UI **keine** Schlüssel (kein stilles Materialisieren von `manual`/`off` in `project.yaml`).

### IC-8 — Golden-/Pin-Nachweis (Rev. 2: Diff-Leere statt Rebaseline)

- **Betroffene eingefrorene Artefakte und ihr Rev.-2-Status:**

  | Artefakt | Status in Rev. 2 | Begründung |
  |---|---|---|
  | `tests/fixtures/topology-golden/schema-property-paths.json` (`tests/test_orchestrator_topology_docs.py:1424`) | **Rebaseline in S1** | hängt am **Schema**, nicht am Render — zwei neue Property-Pfade erscheinen unabhängig vom Default |
  | `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` (`:1183-1209`) | **Eintrag in S1** | exakte Pfade `git.merge-policy`, `git.merge-enforcement`, `git.provider-overrides` plus Issue-Nummer und Begründungssatz; Kommentar-Spiegelung laut `:1181-1182` in Golden-Doc-Kommentar **und** `tests/README.md` (RVW-783-10) |
  | `tests/fixtures/topology-golden/orchestrator.*.md` (13), `baseline-aaed14c2-orchestrator.md`, `compact-golden/orchestrator.md`, `slimming-golden/{git,orchestrator}.md`, `standalone/agents/{git,orchestrator}.md` | **keine Rebaseline** (19 Artefakte entfallen) | bei Default `manual`/`off` rendert der neue Block `""` (`variables.py:1002-1009`); die Goldens sind Render-Ausgaben, nicht Template-Quellen → byte-identisch |
- **Kontrakt:** Rebaseline ausschließlich per Sync/`--render-standalone`, **nie** per Hand-Edit; entsteht entgegen der Erwartung ein Diff, ist das ein **Fehler der Platzierung** (IC-5 Gate-Invariante) und wird an der Ursache behoben, nicht durch Rebaseline. Sollte ein Projekt später bewusst mit Opt-in rendern, ist die Rebaseline Teil genau dieses Projekt-Syncs (Variantenentscheidung Option (f2)).
- **Pin-Invarianten (RVW-783-6, präzisiert):**

  | Pin | Datei | heutiger Stand (gemessen) | Rev.-2-Vertrag |
  |---|---|---|---|
  | `#1172` = 1, `#783` = 1 | `rules/1-generic/use-orchestrator.md:93` | `tests/test_merge_pattern_docs.py:51-52` | unverändert (N8) |
  | `#783` **präsent** | `use-orchestrator.md`, `orchestrator.md`, `git.md` | `:43` | bleibt |
  | `#783` = 1 **und** `#1172` = 1 | `agents/1-generic/git.md:83`, `agents/1-generic/orchestrator.md:308` | heute je **1×** (in dieser Session gezählt) | **neue** `count(...) == 1`-Assertions in `tests/test_merge_pattern_docs.py` (S3) |
  | Satz außerhalb `AUTO_COMMIT_ENABLED`/`ROLE_GIT_ACTIVE` | `use-orchestrator.md` | `:55-58` | bleibt |
- **Design-Constraint (jetzt testgesichert):** neuer Policy-Text referenziert `SPEC-merge-policy-783`, **nicht** eine zweite `#783`-Nennung — die Zähler-Pins für `git.md`/`orchestrator.md` machen diese Constraint erstmals testfest.
- **Fehlerpfade:** fehlender Allowlist-Eintrag → `test_schema_has_no_new_properties` rot mit der Pfadliste; zu breiter Präfix (`"git"`) → der Negativ-Test `test_schema_guard_still_catches_topology_gate_drift` (`:1444-1467`) bliebe grün, entwertet aber die Drift-Erkennung → deshalb exakte Pfade; unerwarteter Golden-Diff → IC-5-Gate-Invariante prüfen.

### IC-9 — Rule-Text `rules/1-generic/delivery-contract.md`

- **Datei:** `rules/1-generic/delivery-contract.md`, Abschnitte `## Merge preconditions` (`:31`) und `## After the merge` (`:35`).
- **Kontrakt:** DC-8 (`:33`) erhält **einen** zusätzlichen Satz, der die Policy als Gate benennt und auf den gerenderten Block verweist; DC-9 (`:37`) bleibt inhaltlich unverändert (Post-Merge-Checks). Der Satz nennt (a) den Default `manual`/`off`, (b) dass `agent-allowed` nur die *Autorität* erweitert und DC-8 unverändert lässt, (c) welche Akteure das Gate adressiert (`agent:git`, `agent:other`; `human` ausgenommen, IC-4), (d) den Verweis `SPEC-merge-policy-783` statt einer zweiten `#783`-Nennung.
- **Fehlerpfade:** Satz ohne Verweis auf die Policy-Quelle → AC-6 rot (Prompt behauptet ein Gate, das die Rule nicht nennt); Änderung an DC-9 oder am Branch-Cleanup-Verweis (`:37`, `git.md:109-144`) → AC-16 rot; Satz, der „the human merges from the main chat" als generellen Weg behauptet → widerspricht IC-4 und ist unzulässig.

### IC-10 — Capability-Deklaration `merge-gate-hook` (RVW-783-2)

- **Datei:** `config/ai-providers.yaml`, je Provider-Eintrag die Liste `capabilities:` (belegt `:45` ff., `:385` ff., `:1065` ff.); Leser `scripts/lib/providers.py:885` `provider_has_capability(pc, capability) -> bool`, das **ohne** Deklaration `False` liefert („never a silent Claude fallback", `:890-893`).
- **Kontrakt:** `merge-gate-hook` ist eine explizit deklarierte Capability je Provider. Sie wird **nur** für Provider deklariert, deren Eintrag `provider_hooks_supported(pc)` erfüllt (`providers.py:1177`: `has_hooks` **und** `hook_protocol ∈ SUPPORTED_HOOK_PROTOCOLS` `:1163-1167`). Heute trifft das auf die Einträge mit `hook_protocol: claude-code-json` (`:32`) und `hook_protocol: antigravity-hooks-json` (`:367`) zu; der Codex-Eintrag mit `has_hooks: true` ohne `hook_protocol` (`:1051-1054`, dokumentierter Grund `:1045-1054`) erhält die Capability **nicht**.
- **Verbraucher:** `_build_provider_vars` (`agent_sync.py:803`) über die neue reine Funktion `_merge_gate_claim_vars(pc) -> dict` (Muster `_git_sentinel_scope_vars` `:743`: reine Funktion, keine I/O, kein Provider-Name, Rückgabe eines Variablen-Dicts) → setzt `MERGE_GATE_CLAIM`. Einzige zweite Verbrauchsstelle: IC-6 (`no-hook-support`, `capability-mismatch`).
- **Fallback:** fehlende Deklaration ist **kein** Fehler, sondern `False` → Prompt behauptet nur „prompt-level convention only, no verified hook wiring" (IC-5), `merge-policy.no-hook-support` WARNING, kein Hook-Verhalten. Das ist der byte-identische Fall für Provider ohne Gate.
- **Fehlerpfade:** Capability deklariert, aber `provider_hooks_supported(pc) == False` → `merge-policy.capability-mismatch` ERROR (IC-6); Capability in `caps`-Dicts (`config/provider-capabilities.yaml`) statt in der Provider-Registry gesucht → greift nicht, weil `provider_has_capability` ausschließlich die Registry-Liste liest (`providers.py:885-893`) — die Spec schreibt deshalb `config/ai-providers.yaml` als Ort fest; Tippfehler im Capability-Namen (`merge-gate_hook`) → stilles `False`, deshalb prüft ein Test in `tests/test_merge_policy_render.py` die exakte Schreibweise über beide Varianten (AC-6).

## Datenfluss

```
Quelle (Single Source of Truth)
  .meta-config/project.yaml            git.merge-policy / git.merge-enforcement
                                       git.provider-overrides.<p>.*
  config/ai-providers.yaml             capabilities: [..., merge-gate-hook]      (IC-10)
  config/project-config.schema.json    Enum + Default + additionalProperties
        │
        ├─ load_config()  scripts/lib/config.py:506-539 (null-Block-Normalisierung)
        │
        ▼
  resolve_merge_policy(config, provider)      scripts/lib/merge_policy.py  (IC-2)
        │  → MergePolicyResolution(policy, enforcement, *_source, invalid)
        │     (manual|agent-allowed) × (off|warn|deny), 2 Kombinationen verboten
        │
        ├──► build_variables()   config.py:3488-3502-Muster
        │       MERGE_POLICY_BLOCK / MERGE_POLICY_NOTICE / MERGE_POLICY_MODE /
        │       MERGE_ENFORCEMENT / MERGE_GATE_ENABLED                        (IC-5)
        │       + _build_provider_vars → _merge_gate_claim_vars(pc) → MERGE_GATE_CLAIM (IC-10)
        │       └──► substitute() variables.py:1074
        │              ├── agents/1-generic/git.md          (nach :83)
        │              ├── agents/1-generic/orchestrator.md (nach :309, außerhalb ROLE_GIT_ACTIVE)
        │              └── rules/1-generic/delivery-contract.md (IC-9)
        │                    └── .claude/{agents,rules}/…  +  standalone/agents/{git,orchestrator}.md
        │
        ├──► Hook-Laufzeit (PreToolUse Bash) — Block unmittelbar vor impl:796, vor Strict-Exit :806-807
        │       merge-intent  hook_guard_policy.py   → none|git-merge|pr-merge|api-merge   (IC-3)
        │       merge-policy  hook_guard_policy.py   → 'ok <policy> <enf> <src> <src>'     (IC-2)
        │       Aktor-Ableitung aus AGENT_ID / EFFECTIVE_ROLE / IS_GIT_SENTINEL /
        │       SENTINEL_DISCARDED → human | agent:git | agent:other                       (IC-4)
        │       orchestrator-guard-impl.sh           → warn (stderr, weiter) | deny (exit 2)
        │
        ├──► check_merge_policy()   consistency/merge_policy.py  → merge-policy.*          (IC-6)
        │       registriert in cli_commands.py:892-894 / :2110-2111
        │
        └──► Admin UI   /project/git  →  PUT /api/config/project/section  →  project.yaml  (IC-7)

Persistenz: nur `.meta-config/project.yaml` (Schreibpfad Admin-UI) und generierte Dateien.
Kein Laufzeit-Zustand, kein Cache, keine Datenbank. Keine Golden-Rebaseline im Default (IC-8).
```

## Optionen (bewertet)

### (a) Wo lebt der Schlüssel?

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(a1) Innerhalb des bestehenden `git`-Blocks** (`git.merge-policy`) | Sektion + Admin-UI + `provider-overrides`-Muster existieren bereits (`schema.json:2248-2297`; `admin-server.py:274`); kein neuer Top-Level-Schlüssel, keine Änderung an `_MAPPING_BLOCKS`; thematisch korrekt | `git`-Block stammt aus einem *Konventions*-Kontext; eine Policy ist eine *Durchsetzungs*-Angabe — Vermischung zweier Zwecke in einem Objekt | **entschieden** (D1/OQ-1): kein Kompatibilitätsrisiko, kein Konsument im Repo (`.meta-config/project.yaml` ohne `git:`-Block) |
| **(a2) Eigener Top-Level-Block** (`merge-policy:`) | saubere Trennung Konvention vs. Durchsetzung; eigener `additionalProperties`-Scope | neuer Top-Level-Key → `_MAPPING_BLOCKS` (`tests/test_config_null_blocks.py:27-68`) und `config_unknown_keys`-Sichtbarkeit nachziehen; vierte Precedence-Struktur parallel zu den bestehenden; neue UI-Sektion | **nicht gewählt** — würde `tests/test_config_null_blocks.py` in S1 ziehen (RVW-783-16 nennt genau diese Konsequenz) |
| **(a3) Im `auto_commit`-Block** | ein „Autorisierungs"-Ort | verletzt N2 kategorisch (Commit ≠ Merge); `auto_commit.py:342-344` führt eine statische Schlüsselliste, die eine fremde Semantik nicht tragen sollte | **verworfen** |

### (b) Guard-Verhalten bei Verstoß: Deny vs. Ask

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(b1) Harter Deny (exit 2)** | eindeutig, deterministisch, testbar ohne Harness-Fähigkeit; deckt sich mit dem bestehenden Mutations-Deny (`impl:826-838`) | kein Ad-hoc-Ausweg ohne Config-Änderung; der Agent kann die Policy nicht mit Zustimmung des Menschen überschreiten | **empfohlen** (D3) |
| **(b2) Ask-Subclass** (analog #1217) | menschliche Freigabe im Dialog | #1217-Ask ist per Konstruktion auf **zwei** Delete-Ops begrenzt, benötigt `AGENT_META_HARNESS_INTERACTIVE=1` und **schließt Sentinels/Rollen aus** (`impl:696-751`) — ein Merge **durch** den `git`-Agenten ist genau der Sentinel-Fall, den Ask ausschließt | **abgelehnt** (D3) |
| **(b3) Nur Warnung/Warn-Modus als Default** | kein Verhaltensbruch | keine Durchsetzung; entspricht aber genau dem heutigen Zustand | **als `warn`-Stufe enthalten**, nicht als einzige Stufe |

### (c) Zwei vs. drei Modi

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(c1) Zwei Modi: `manual`, `agent-allowed`** | jeder Modus hat einen belegten Adressaten (`manual` = Mensch, `agent-allowed` = `git`-Rolle unter DC-8) | kein „vollautonom ohne Freigabe"-Modus | **entschieden** (D4) |
| **(c2) Drei Modi inkl. `auto`** | deckt Wunsch „Agent merged ohne Rückfrage" | irreversibel destruktiv (Merge auf `main`), keine belegte Anforderung im Repo außer der Vokabel in `delivery-contract-spec:61`; Policy-Vorwegnahme (`git-agent-merge-permission-spec.md:133-135`) | **verworfen** (N9, OQ-2 entschieden) |

### (d) Capability-Flag vs. Config-Key für Provider

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(d1) Beides, auf getrennten Ebenen** — Config-Key = *Policy-Wert*, Capability-Flag = *ob der Prompt Durchsetzung behaupten darf* | Policy ist pro Projekt, Fähigkeit ist pro Provider — zwei verschiedene Fragen; exakt das etablierte Muster `_git_sentinel_scope_vars` (`agent_sync.py:743`) und `hook-role-field` (`ai-providers.yaml:75`) | zwei Registrierungsstellen | **empfohlen** (D5), Deklaration in IC-10 |
| **(d2) Nur Config-Key** | einfacher | der Prompt müsste für alle Provider dasselbe behaupten — unwahr für Provider ohne Hook (`provider-capabilities.yaml`-Doktrin: „never claim a stronger tier than the flags support") | **abgelehnt** |
| **(d3) Nur Capability-Flag** | provider-agnostisch | Policy ist eine Projekt-Entscheidung, keine Provider-Eigenschaft; pro Projekt nicht konfigurierbar | **abgelehnt** |

### (e) Gate-Ausnahme: wer ist nicht Adressat? (RVW-783-1)

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(e1) Gate gilt für alle Aufrufe**, auch für den Main-Chat; Ausweg-Zeile entfällt | maximal konsistent, keine Attribution nötig | `manual` wird im Harness ununterscheidbar von „alles verboten"; der Mensch müsste **immer** außerhalb mergen; widerspricht DC-8 (`delivery-contract.md:33`) und der Denial-Message-Tradition | **nicht gewählt** |
| **(e2) Gate gilt nur für attribuierte Agenten** (`agent:git`, `agent:other`), `human` ausgenommen | `manual` wird operational („der Mensch merged"), Message bleibt wahr; nutzt vorhandene Signale (`AGENT_ID`, `EFFECTIVE_ROLE`, `SENTINEL_DISCARDED`), keine neue Payload-Auswertung | auf Providern ohne `hook-agent-id` ist ein Agent im Main-Thread nicht von einem Menschen unterscheidbar (R11) | **empfohlen** (D12) |
| **(e3) Gate gilt nur für `agent:git`** | minimaler Eingriff | `gh pr merge` durch den Orchestrator-Agenten bliebe offen — genau der DC-8-Pfad, den die Spec schließen will (R2) | **abgelehnt** |

### (f) Default-Render: Block immer oder nur bei Opt-in? (RVW-783-5)

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(f1) Block nur bei Opt-in** (`MERGE_GATE_ENABLED=false` bei `manual`/`off`) | Render byte-identisch (AC-7), **0** Rebaselines, kleinster Blast Radius, kein Kontext-Wachstum für Projekte ohne Policy | der Default ist unsichtbar (ein Leser erfährt die Policy nicht aus dem Prompt) | **empfohlen** (D13) |
| **(f2) Block rendert immer** (auch `manual`/`off`, als „documentation only") | Sichtbarkeit für alle | AC-7 entfällt, 19 Rebaselines + Anhang-Rebaseline-Pflicht, Always-on-Kontext wächst für jedes Projekt (R9) | **abgelehnt** |

### (g) Kombinationen von Autorität und Durchsetzung (RVW-783-4)

| Option | Pro | Contra | Bewertung |
|---|---|---|---|
| **(g1) Alle 6 Kombinationen erlauben** | maximale Freiheit | zwei Kombinationen sind semantisch widersprüchlich bzw. subjektlos (IC-2-Tabelle) | **verworfen** |
| **(g2) 2 Kombinationen verbieten** (`agent-allowed`+`warn`, `agent-allowed`+`deny`), Rest erlaubt | 4 Zustände, jeder mit klarem Subjekt; Konsistenzregel testbar (`merge-policy.incompatible`) | eine „harmlose" Kombination wird verboten (Nutzer müssen `off` wählen) | **empfohlen** (D14) |
| **(g3) Enforcement nur bei `manual` wirksam** (in `agent-allowed` immer `off`) | nur 3 Zustände | verschleiert den Unterschied zwischen „gesetzt und wirkungslos" und „nicht gesetzt"; widerspricht dem Ziel einer einheitlichen Resolver-Sicht | **verworfen** |

**Empfehlung:** (a1) + (b1 mit `off|warn|deny`) + (c1) + (d1) + (e2) + (f1) + (g2).

## Entscheidungen (ADR-Kurzform)

| ID | Kontext | Entscheidung | Konsequenzen |
|---|---|---|---|
| **D1** | Kein Merge-Schlüssel vorhanden (`schema.json:2248-2297`) | Policy lebt im bestehenden `git`-Block (a1): `git.merge-policy` + `git.merge-enforcement` | Keine neue Sektion, kein neuer Top-Level-Key, kein `_MAPPING_BLOCKS`-Eintrag. Die Zweck-Vermischung wird durch die **zwei** Schlüssel (Autorität/Durchsetzung) entschärft, nicht durch einen neuen Block. |
| **D2** | Issue-AC 7 unterstellt „Default unverändert", ein Deny im Default würde aber den heutigen `git`-Merge blockieren (`impl:826`) | **Zwei unabhängig auflösbare, aber nicht beliebig kombinierbare Größen**: `merge-policy` (Autorität, Default `manual`) und `merge-enforcement` (Mechanik, Default `off`); 2 von 6 Kombinationen sind verboten (IC-2) | Default-Kombination `manual`/`off` = heutiges Verhalten, byte-identisch. Erst `deny` erzeugt ein Gate. `manual` benennt die **gewünschte** Autorität, nicht den Ist-Zustand (heute faktisch `agent-allowed`, OQ-5) — dieser Satz gehört in den ADR. |
| **D3** | Guard-Verhalten (b) | Harter Deny, kein Ask-Subclass; Gate liegt **vor** dem Strict-Exempt (`:806-807`) und **vor** dem `git`-Sentinel-Exempt des Mutation-Gates (`:826`) | #1217-Ask-Modell bleibt unangetastet; ein Merge-Verstoß ist einsehbar und reproduzierbar; kein agent-triggerbarer Freigabepfad. |
| **D4** | Modi (c) | Zwei Modi im Schema; `auto` ist Nicht-Ziel (N9) | Schema und Resolver bleiben erweiterbar; keine Aussage über autonome Merges in dieser Spec. |
| **D5** | Provider-Unterschiede (N5) | Capability `merge-gate-hook` entscheidet die *Behauptung* im Prompt, der Config-Key den *Wert*; Deklaration in `config/ai-providers.yaml` (IC-10) | Provider ohne Flag behalten byte-identischen Fallback (Muster `_EXPECTED_SCOPE_WITHOUT` in `test_git_sentinel_gh_scope.py:32`) und erhalten `merge-policy.no-hook-support`. |
| **D6** | `gh pr merge` ist unklassifiziert (`hook_guard_scan.py:852-854`), `git merge` allein wäre wirkungslos | Die Spec klassifiziert drei Pfade (`git-merge`, `pr-merge`, `api-merge`) als eigenes Primitiv; **Push-to-main bleibt Nicht-Ziel** (N3) und wird nur zusammen mit `dod-push-check.sh` vollständig (`enabled_by_default: false`, R10) | Der 5-Wort-Kontrakt (`impl:595-603`, `:631`) bleibt byte-stabil; die Frage, ob `gh`/REST überhaupt in den Geltungsbereich gehört, bleibt **Mensch-Entscheidung** (OQ-3, Sicherheitsgrenze). |
| **D7** | Golden-/Pin-Churn | Nur das **Schema**-Pfad-Fixture wird rebaselined (S1); Render-Goldens bleiben unberührt; Allowlist-Präfix exakt, nie `"git"`; Zähler-Pins für `git.md`/`orchestrator.md` werden **ergänzt** | Kein Zwischenstand mit halb aktualisierten Goldens; Drift-Erkennung bleibt scharf (Negativ-Test `:1444-1467`); die Design-Constraint ist testgesichert. |
| **D8** | `_reference-agent.md` wird fälschlich als Render-Stelle geführt | N7: unverändert; die Datei betrifft A2A-Ergebnis-Merging | Kein Kontext-Churn in einer 34-Rollen-Datei; keine falsche Norm. |
| **D9** | Fehlerpfade bei ungültiger/unlesbarer Config | Drei Klassen getrennt (IC-2): fehlender Key → Default; ungültiger Wert → `merge-policy.invalid`; unlesbare Config → `merge-policy.unreadable`; Sync = ERROR, Hook = Warnung mit `merge enforcement disabled`, Prompt = Fail-safe-Hinweis | Ein Tippfehler wird laut gemeldet, schaltet aber den heute funktionierenden Merge-Pfad nicht hart ab; unauswertbare **Kommandos** bleiben fail-closed (`impl:626-635`). |
| **D10** | `use-orchestrator.md:93` enthält bereits eine `#783`-Nennung, gepinnt auf 1 (`test_merge_pattern_docs.py:52`) | N8: Datei bleibt unverändert; normative Aussage lebt in `delivery-contract.md` (IC-9) | Ein Pin weniger zu bewegen; kein doppelter Verweis im gerenderten Orchestrator-Prompt. |
| **D11** | Push-to-main als vierter Merge-Pfad (RVW-783-13) | Nicht-Ziel N3 mit ausdrücklich benannter Abhängigkeit; keine Intent-Erweiterung in IC-3 | Kein neuer Klassifikationspfad, kein Main-Branch-Lookup im Hook; die Vollständigkeit der Policy hängt sichtbar an `dod-push-check.sh` (R10). |
| **D12** | Gate-Aktor undefiniert (RVW-783-1) | **Aktor-Matrix** (Option e2): `agent:git` und `agent:other` sind Adressaten, `human` (kein `AGENT_ID`, keine Rolle, kein verworfener Sentinel) ist ausgenommen; `git merge` im Main-Chat bleibt unabhängig davon durch das Mutations-Gate verboten | `manual` ist operationalisiert; die Denial-Message nennt nur erreichbare Wege; Restrisiko der fehlenden Attribuierbarkeit auf Providern ohne `hook-agent-id` wird offen geführt (R11, N10). Mensch-Bestätigung: OQ-9. |
| **D13** | AC-7 vs. 19 Rebaselines (RVW-783-5) | **Option f1**: Block rendert nur bei Opt-in; die 19 generierten Artefakte entfallen, IC-8 wird Diff-Leere-Nachweis | Klassifikation bleibt XL nach Dateizahl (34), aber ohne generierte Artefakte; kein Always-on-Kontext-Wachstum (R9). |
| **D14** | 6 Kombinationen, 2 sinnlos (RVW-783-4) | **Option g2**: `agent-allowed`+`warn` und `agent-allowed`+`deny` sind verboten (`merge-policy.incompatible` ERROR, Hook normalisiert auf `agent-allowed`/`off`) | Vier Zustände, jeder mit beobachtbarem Subjekt; die Admin-UI spiegelt die Regel als HTTP 400. |

## Umsetzungs-Schnitt S1–S4

Reihenfolge begründet: Schema+Resolver zuerst (alles andere konsumiert es), dann das Gate (der eigentliche Zweck), dann Render/Rule (Prompt-Wahrheit), zuletzt UI/Consistency/Doku. S2 **setzt S1 voraus** (RVW-783-11): der Paritätstest importiert `resolve_merge_policy`, und die neuen Keys sind erst nach IC-1 schema-gültig.

### S1 (M, 8 Dateien) — Config, Schema, Resolver, Decision Record

1. `config/project-config.schema.json` — IC-1 (2 Properties, `git.provider-overrides`, `additionalProperties: false` je Ebene, Kombinations-Beschreibung)
2. `scripts/lib/merge_policy.py` **neu** — IC-2 (`resolve_merge_policy`, `merge_policy_violations`, `render_merge_policy_block`, `render_merge_policy_notice`, `INCOMPATIBLE`)
3. `docs/adr/0011-merge-policy.md` **neu** — ADR zu D1/D2/D4/D12/D13/D14, inkl. des Pflichtsatzes „Default `manual` = gewünschte Autorität, nicht Ist-Zustand; Ist-Zustand heute = `agent-allowed`" (RVW-783-15); nächste freie Nummer zum Umsetzungszeitpunkt (`docs/adr/0001`–`0010` belegt)
4. `tests/test_merge_policy_resolver.py` **neu** — Precedence-Matrix, Fallback, `invalid`, `incompatible` (AC-2, AC-10)
5. `tests/test_merge_policy_schema.py` **neu** — Schema-Enum, `additionalProperties`-Negativfall, Default-Invariante (AC-1)
6. `tests/test_orchestrator_topology_docs.py` — IC-8: Allowlist-Einträge + Spiegelkommentar (AC-12)
7. `tests/fixtures/topology-golden/schema-property-paths.json` — IC-8: Rebaseline (Schema, nicht Render)
8. `tests/README.md` — IC-8: Spiegelstelle des Allowlist-Kommentars (RVW-783-10; Beleg `tests/test_orchestrator_topology_docs.py:1181-1182`)

Nicht in S1: `tests/test_config_null_blocks.py` — nur bei Option (a2) nötig, die nicht gewählt ist (RVW-783-16).

### S2 (M, 6 Dateien) — Gate, Aktor-Matrix und Denial

**Setzt S1 voraus** (RVW-783-11).

1. `hooks/1-generic/lib/hook_guard_policy.py` — IC-3 (`merge-intent` als zweiter stdin-Leser im Dispatch, `merge-policy` als argv-Leser, Exit-Code-Kontrakt)
2. `hooks/1-generic/lib/hook_guard_scan.py` — **Ausgabeformat unverändert** (weiterhin genau fünf Wörter, `impl:631`); nur ein Kommentar an der Skip-Stelle `:852-854`, der auf das neue Primitiv verweist. Kein neues Feld, keine neue Kategorie (N11)
3. `hooks/1-generic/orchestrator-guard-impl.sh` — IC-4 (Block unmittelbar vor `:796`, Aktor-Matrix, Denial-/Warn-Message)
4. `hooks/1-generic/lib/kernel/git_gate.py` — IC-3-Parität
5. `tests/test_orchestrator_guard_hook.py` — additive Fälle: Default `off` = Verhalten unverändert (AC-8), `warn`, `deny`, **Strict-Mode + `git`-Sentinel + `git merge` → exit 2** (AC-5), Sentinels
6. `tests/test_merge_policy_guard.py` **neu** — IC-3-Klassifikationsmatrix, IC-4-Message-Vertrag, Aktor-Matrix, Resolver/Hook-Parität (AC-3, AC-4, AC-5, AC-9)

### S3 (L, 11 Dateien, 0 generierte) — Prompt, Rule, Capability, Pins

1. `scripts/lib/config.py` — IC-5 (`build_variables`, `_VARIABLE_FALLBACKS`, Fail-safe-Hinweis)
2. `scripts/lib/variables.py` — IC-5 (`_FALSE_DEFAULT_CONDITIONALS`)
3. `scripts/lib/consistency/placeholders.py` — IC-5 (`_BUILTIN_VARS`)
4. `scripts/lib/agent_sync.py` — IC-10/IC-5 (`_merge_gate_claim_vars` in `_build_provider_vars`)
5. `config/ai-providers.yaml` — **IC-10** (Capability `merge-gate-hook` je Provider mit verifizierter Hook-Verdrahtung; **RVW-783-2**)
6. `agents/1-generic/git.md` — IC-5 (Block nach `:83`)
7. `agents/1-generic/orchestrator.md` — IC-5 (Block nach `:309`, außerhalb `ROLE_GIT_ACTIVE`)
8. `rules/1-generic/delivery-contract.md` — IC-9 (ein Satz in DC-8)
9. `tests/test_merge_policy_render.py` **neu** — Render-Matrix je Policy/Enforcement/Capability, Gate-Invariante, Leak-Negativfall, Anker-Adjazenz (AC-6, AC-7)
10. `tests/test_merge_pattern_docs.py` — IC-8: `count("#783") == 1` und `count("#1172") == 1` für `git.md` und `orchestrator.md` (RVW-783-6, AC-14)
11. `tests/test_template_slimming_equivalence.py` — capability-sensitiv (`:1440-1443`); prüfen, ob die neue Capability dort berücksichtigt werden muss (RVW-783-2)

**Generiert: 0 Dateien.** Kein Golden-Diff erwartet (IC-8); ein Diff wäre ein Platzierungsfehler und wird an der Ursache behoben, nicht rebaselined.

### S4 (M, 9 Dateien) — Sichtbarkeit, Drift-Check, Doku

1. `scripts/admin-server.py` — IC-7 (Sektions-Guard für die zwei neuen Felder inkl. Kombinations-400; Whitelist `:274` unverändert)
2. `docs/ui/admin-ui.html` — IC-7 (Sektion `/project/git`, `:8124-8165`)
3. `docs/api/admin-ui-reference.md` — IC-7 (`### Git` `:187-197`, neue `help-id`-Marker)
4. `scripts/lib/consistency/merge_policy.py` **neu** — IC-6 (alle sieben Finding-IDs)
5. `scripts/lib/cli_commands.py` — IC-6-Registrierung (`:892-894`, `:2110-2111`)
6. `tests/test_merge_policy_consistency.py` **neu** — Finding-IDs, Severity, `rc`-Verhalten (AC-10)
7. `tests/test_admin_server.py` — IC-7: Endpoint-Test HTTP 400 + unveränderte `project.yaml` (RVW-783-8, AC-11)
8. `CHANGELOG.md` — Feature-Eintrag + Korrektur der Fehlzuordnung `bugfix-wave-plan:307`
9. `docs/INDEX.md` — Spec-Zeile (existiert) prüfen und `## specs (n)`-Zähler konsistent halten (Politik `scripts/lib/consistency/doc_index.py`); `docs/INDEX.md` ist gemeinsamer Berührungspunkt mit dem parallelen HACS-Strang (R8) und wird zuletzt angefasst

**Gesamt:** 34 handgeschriebene Dateien (8 + 6 + 11 + 9), **0** generierte Rebaseline-Artefakte → formal **XL** nach Dateizahl, ausgeliefert als S1 (M) · S2 (M, S1-abhängig) · S3 (L) · S4 (M). Kein Slice berührt `rules/2-platform/**`, `agents/2-platform/**`, `platform-configs/**` oder `templates/docs/**` (paralleler Strang, R8).

## Acceptance Criteria

Jedes AC nennt die ICs, die es beobachtet. Prüfkommandos sind ohne Netz und ohne Git-Schreibzugriff formulierbar.

1. **AC-1 (IC-1, IC-2 — Config-Key + Schema + Validator):** *Given* `config/project-config.schema.json`, *when* `properties.git.properties` gelesen wird, *then* existieren `merge-policy` (Enum = {`manual`,`agent-allowed`}, Default `manual`) und `merge-enforcement` (Enum = {`off`,`warn`,`deny`}, Default `off`), beide Ebenen bleiben `additionalProperties: false`; *when* `git: {merge-policy: "aot"}` validiert wird, *then* liefert `merge_policy_violations` genau eine Meldung mit Präfix `merge-policy.` und `sync.py --validate` ist nicht 0. Prüfung: `python3 -m pytest tests/test_merge_policy_schema.py -q`.
2. **AC-2 (IC-1, IC-2 — Precedence):** *Given* `git.merge-policy: agent-allowed` und `git.provider-overrides.<p>.merge-policy: manual`, *when* `resolve_merge_policy(config, "<p>")` aufgerufen wird, *then* ist `policy == "manual"` und `policy_source == "provider-override:<p>"`; für einen anderen Provider `agent-allowed`/`"project"`; ohne Block `manual`/`"default"`; `policy_source`/`enforcement_source` werden unabhängig aufgelöst. Prüfung: Matrix in `tests/test_merge_policy_resolver.py` (mind. 8 Fälle inkl. `git: null` und `provider-overrides: null`).
3. **AC-3 (IC-3 — Klassifikation und Shell-Vertrag):** *Given* `deny`, *when* der Guard `git merge origin/main` klassifiziert, *then* `merge-intent == "git-merge"`; `gh pr merge 42 --merge` → `"pr-merge"`; `gh api -X PUT repos/o/r/pulls/42/merge` → `"api-merge"`; `git status` → `"none"`; *when* das Primitiv mit falscher Argumentzahl oder einem Interpreter-Fehler läuft (Exit ≠ 0), *then* behandelt der Guard das als `none` **und** schreibt genau eine stderr-Warnung (kein stiller Durchlauf). Prüfung: `python3 -m pytest tests/test_merge_policy_guard.py -q`.
4. **AC-4 (IC-4 — Aktor-Matrix, RVW-783-1):** *Given* `manual`/`deny`, *when* ein Aufruf mit `IS_GIT_SENTINEL=1` merged, *then* Exit 2; *when* ein Aufruf mit nicht-leerem `AGENT_ID` (Rolle ≠ `git`) `gh pr merge` ausführt, *then* Exit 2; *when* ein Aufruf ohne `AGENT_ID`, ohne Rolle und ohne Sentinel `gh pr merge` ausführt, *then* **kein** Deny aus diesem Gate (Aktor `human`); *when* derselbe Aufruf einen verworfenen Sentinel trägt (`SENTINEL_DISCARDED=1`), *then* Aktor `agent:other` und Exit 2; *given* `agent-allowed`/`off`, *then* wird in **keinem** Fall ein neuer Deny erzeugt. Prüfung: Matrix in `tests/test_merge_policy_guard.py` (mind. 6 Fälle) + `tests/test_orchestrator_guard_hook.py`.
5. **AC-5 (IC-4 — Platzierung und Message):** *Given* Strict-Mode **und** `git`-Sentinel, *when* `deny` gesetzt ist und `git merge` läuft, *then* Exit 2 aus dem Merge-Gate (nicht `exit 0` aus `:806-807`); *when* `off` gesetzt ist, *then* Exit 0 wie vor der Änderung; *when* `deny` greift, *then* enthält stderr die Kopfzeile `ORCHESTRATOR_GUARD: merge denied by policy`, die Actor-Zeile, die Quelle-Zeile und **keine** Behauptung, `git merge` im Main-Chat oder Strict-Mode-Main-Chat sei ein Ausweg; *when* `warn` greift, *then* erscheint dieselbe Information und der Prozess läuft weiter (Exit 0 dieses Gates). Prüfung: `python3 -m pytest tests/test_orchestrator_guard_hook.py tests/test_merge_policy_guard.py -q`.
6. **AC-6 (IC-5, IC-10, IC-9 — Prompt-Rendering + Capability):** *Given* ein Provider **mit** deklarierter Capability `merge-gate-hook` und `agent-allowed`/`off`, *when* `sync.py` rendert, *then* enthält der `MERGE_POLICY_BLOCK` den Modus-Wert, die Herkunft (`project`/`provider-override`) und die Aussage „enforced by the orchestrator guard for attributed agent calls"; *given* derselbe Render bei einem Provider **ohne** Deklaration, *then* lautet die Aussage „prompt-level convention only, no verified hook wiring"; *given* `manual`/`deny`, *then* nennt der Block die Ausnahme der `human`-Aufrufe; die Rule `delivery-contract.md` nennt `SPEC-merge-policy-783`; *given* eine Capability-Deklaration bei einem Provider ohne verifizierte Hook-Verdrahtung, *then* existiert `merge-policy.capability-mismatch` mit Severity ERROR. Prüfung: `python3 -m pytest tests/test_merge_policy_render.py tests/test_template_slimming_equivalence.py -q`.
7. **AC-7 (IC-1, IC-2, IC-5 — Default-Render unverändert, RVW-783-7a):** *Given* ein Projekt ohne `git`-Policy-Schlüssel, *when* `build_variables` läuft, *then* ist `MERGE_POLICY_BLOCK == ""`, `MERGE_POLICY_NOTICE == ""`, `MERGE_GATE_ENABLED == "false"` und kein `{{MERGE_*}}`-Literal bleibt im Render; *when* `agents/1-generic/git.md` und `agents/1-generic/orchestrator.md` mit dem Default-Variablensatz über `substitute()` gerendert werden (`tests/test_git_section_variables.py:88`-Muster), *then* stehen die Ankerzeilen vor und nach der Einfügestelle **direkt** aufeinander (keine zusätzliche Leerzeile, kein Marker-Rest). Prüfung: `python3 -m pytest tests/test_merge_policy_render.py -q`; zusätzlich (nicht allein) `python3 scripts/sync.py --check` (Drift-Gate gegen den Arbeitsbaum, `sync.py:136-150`).
8. **AC-8 (IC-4 — Default-Guard unverändert, RVW-783-7b):** *Given* `manual`/`off` (Default), *when* der Guard einen `git`-Sentinel-Merge im Main-Thread prüft, *then* Exit 0 wie vor der Änderung und **keine** zusätzliche stderr-Ausgabe; *when* `gh pr merge` ohne Sentinel läuft, *then* unverändert kein Deny aus diesem Gate. Prüfung: `python3 -m pytest tests/test_orchestrator_guard_hook.py -q` (additive Fälle, kein bestehender Fall wird umgeschrieben).
9. **AC-9 (IC-2, IC-3 — Resolver/Hook-Parität; S1+S2-Integration):** *Given* acht Policy-Konfigurationen (4 zulässige Basis-Kombinationen × mit/ohne Provider-Override), *when* `resolve_merge_policy` (Python) und das Hook-Primitiv `merge-policy` auf dieselbe Config angewendet werden, *then* stimmen `policy`/`enforcement`/`*_source` in allen acht Fällen überein; *given* eine verbotene Kombination, *then* liefern beide Seiten `incompatible` und `agent-allowed`/`off`. Prüfung: Paritätstest in `tests/test_merge_policy_guard.py` (erst nach S1 vollständig prüfbar).
10. **AC-10 (IC-2, IC-6 — Consistency-Findings):** *Given* `deny` bei einem Provider ohne Capability `merge-gate-hook`, *then* genau ein Finding `merge-policy.no-hook-support` (WARNING) und `rc == 0`; *given* `merge-enforcement: "denny"`, *then* `merge-policy.invalid` (ERROR); *given* `git: {merge-polcy: manual}`, *then* `merge-policy.unknown-key` (ERROR); *given* `agent-allowed`+`deny`, *then* `merge-policy.incompatible` (ERROR); *given* eine nicht parsebare `project.yaml`, *then* `merge-policy.unreadable` (ERROR, kein Crash). Prüfung: `python3 -m pytest tests/test_merge_policy_consistency.py -q`.
11. **AC-11 (IC-7 — Admin-UI-Sektion, Endpoint-Test):** *Given* die Sektion `/project/git`, *when* sie gerendert wird, *then* existieren die Auswahlfelder `git-merge-policy` und `git-merge-enforcement` mit den Enum-Werten aus IC-1; *when* ein ungültiger Wert **oder** die Kombination `agent-allowed`+`deny` gespeichert wird, *then* antwortet der Server mit HTTP 400 und `project.yaml` ist byte-unverändert; *when* kein Feld gesetzt ist, *then* schreibt die UI keinen der beiden Schlüssel. Prüfung: `python3 -m pytest tests/test_admin_server.py -q`; zusätzlich `grep -c "git-merge-enforcement" docs/ui/admin-ui.html` ≥ 2.
12. **AC-12 (IC-8 — Schema-Pfad-Gate):** *Given* die zwei neuen Properties, *when* `test_schema_has_no_new_properties` läuft, *then* ist es grün, und `_AC26_ALLOWED_NEW_PROPERTY_PREFIXES` enthält **exakt** `git.merge-policy`, `git.merge-enforcement`, `git.provider-overrides` (kein Präfix `"git"`, Negativ-Assert); `schema-property-paths.json` ist rebaselined; der Kommentar ist in `tests/README.md` gespiegelt. Prüfung: `python3 -m pytest tests/test_orchestrator_topology_docs.py -q`.
13. **AC-13 (IC-8 — keine Render-Rebaseline, RVW-783-5):** *Given* der Gesamt-Diff von S3, *when* die Golden-Suiten laufen, *then* sind `tests/fixtures/topology-golden/orchestrator.*.md`, `baseline-aaed14c2-orchestrator.md`, `compact-golden/orchestrator.md`, `slimming-golden/{git,orchestrator}.md` und `standalone/agents/{git,orchestrator}.md` **unverändert** und alle Suiten grün. Prüfung: `git diff --stat` für diese Pfade leer (durch den Orchestrator zu prüfen) + `python3 -m pytest tests/test_orchestrator_topology_docs.py tests/test_template_slimming_equivalence.py -q`.
14. **AC-14 (IC-8 — Pin-Invarianten, RVW-783-6):** *Given* `tests/test_merge_pattern_docs.py`, *when* die Suite läuft, *then* gilt `#1172 == 1` und `#783 == 1` in `rules/1-generic/use-orchestrator.md` (`:51-52`), `agents/1-generic/git.md` und `agents/1-generic/orchestrator.md`; die drei Templates bleiben präsent-gepinnt (`:43`); der neue Policy-Text fügt **keine** weitere `#783`-Nennung hinzu. Prüfung: `python3 -m pytest tests/test_merge_pattern_docs.py -q`.
15. **AC-15 (IC-5, IC-10, N5 — Provider-Agnostik):** *Given* der Diff von S2/S3/S4, *when* nach Provider-Namen in den geänderten Python-/Shell-Dateien gesucht wird, *then* kein neuer Treffer (`grep -nE 'provider *(==|!=) *["'\'']'`), und jeder Provider-Unterschied läuft über `capabilities`/`provider-overrides`. Prüfung: `grep`-Negativ + bestehende Provider-Literal-Suite (`scripts/lib/consistency/provider_literals.py`) grün.
16. **AC-16 (IC-4, IC-9, N3 — fremde Gates unberührt):** *Given* der Gesamt-Diff, *then* sind `hooks/1-generic/dod-push-check.sh`, `hooks/1-generic/repo-containment-impl.sh`, `rules/1-generic/branch-guard.md` und der #1217-Ask-Pfad (`impl:696-751`) unverändert, `hook_guard_scan.py` gibt weiterhin **genau fünf** Wörter aus, und `rules/1-generic/use-orchestrator.md` ist unverändert (N8). Prüfung: `git diff --stat` leer für diese Pfade + `python3 -m pytest tests/test_orchestrator_guard_hook.py -q`.
17. **AC-17 (IC-6, IC-7, IC-9 — Doku und Index):** *Given* die Doku-Slice, *then* enthält `docs/api/admin-ui-reference.md` je einen `<!-- help-id: … -->`-Marker für die neuen Felder, `docs/adr/0011-merge-policy.md` existiert mit Kontext/Entscheidung/Konsequenzen **inkl.** des S-Default-Satzes aus RVW-783-15, `CHANGELOG.md` nennt das Feature und die Korrektur von `bugfix-wave-plan:307`, und `docs/INDEX.md` führt genau eine Zeile für diese Spec mit konsistentem `## specs (n)`-Zähler. Prüfung: `python3 scripts/sync.py --validate` grün + `doc_index`-Check grün.

## Offene Fragen + Risiken

### Offene Fragen — **Mensch-Entscheidungen (vor dem jeweiligen Slice zu bestätigen)**

| ID | Frage | Warum der Mensch entscheiden muss | Default in dieser Spec | fällig vor |
|---|---|---|---|---|
| **OQ-3 ☑ MENSCH** | **Gehört `gh pr merge` und der REST-Merge in den Geltungsbereich des Guards — inklusive Sicherheitsgrenze?** Der Hook ist durchgehend **Convention boundary**, keine Security boundary (`git-agent-merge-permission-spec.md:136-144`, `repo-containment`-Doktrin). | Reichweite eines Gates ist eine Sicherheits-Entscheidung; ein Gate, das `gh` einbezieht, verändert Rechte Dritter im Harness-Pfad. | **Ja, spezifiziert** (IC-3/D6: alle drei Pfade), weil ein Gate ohne `pr-merge` wirkungslos wäre; Aktivierung bleibt an `merge-enforcement` ∈ {`warn`,`deny`} gebunden und damit opt-in | S2<br>**Entschieden (2026-12-15): Ja** — `gh pr merge` und REST-Merge gehören in den Guard-Geltungsbereich (IC-3/D6, alle drei Pfade); Aktivierung opt-in über `merge-enforcement` ∈ {warn, deny}, nicht durch bloßes Setzen von `merge-policy`. |
| **OQ-4 ☑ MENSCH** | **Verhalten bei Providern ohne deklarierte Gate-Fähigkeit**, wenn `merge-enforcement ∈ {warn, deny}` gesetzt ist: (i) WARNING + Prosa-Durchsetzung, (ii) Sync-Abbruch, (iii) stiller Fallback auf `off`? | Betrifft die Frage, ob eine Konfiguration, die auf diesem Provider nicht greifen *kann*, als Fehler gelten soll. | **(i)**: `merge-policy.no-hook-support` WARNING, `rc 0`, Prompt sagt „prompt-level convention only" (IC-5/IC-10) | S3<br>**Entschieden (2026-12-15): (i)** — `merge-policy.no-hook-support` WARNING, rc 0, Prompt „prompt-level convention only". |
| **OQ-9 ☑ MENSCH** | **Wer ist vom Gate ausgenommen?** Vorschlag (D12, Option e2): `human`-Aufrufe (kein `AGENT_ID`, keine Rolle, kein verworfener Sentinel) sind ausgenommen, `agent:git` und `agent:other` sind Adressaten; `git merge` im Main-Chat bleibt unabhängig davon durch das Mutations-Gate verboten. | Diese Frage definiert die Semantik von `manual` und die Grenze der Attribuierbarkeit; sie ist die einzige Frage, die „nur der Mensch merged" operational macht — und sie legt fest, welches Restrisiko akzeptiert wird (R11). | **(e2)** wie in D12/IC-4 beschrieben, inkl. dokumentiertem Restrisiko | S2<br>**Entschieden (2026-12-15): (e2)** wie D12/IC-4 — `human` ausgenommen, `agent:git`/`agent:other` Adressaten, `git merge` im Main-Chat bleibt durch Mutations-Gate verboten, Restrisiko R11 dokumentiert. |

### Offene Fragen — entschieden bzw. fachlich mit Default beantwortet

| ID | Frage | Status / Default |
|---|---|---|
| **OQ-1** | Schlüsselname und Ort (`git.merge-policy` + `git.merge-enforcement` vs. `merge_gate` vs. Top-Level-Block) | **entschieden (Default a1)**: kein belegbares Kompatibilitätsrisiko — in keinem Projekt des Repos existiert ein `git:`-Block (`.meta-config/project.yaml` ohne `git:`), kein Konsument im Code; der Rename wäre ein reiner Rename an den in IC-1 gelisteten Stellen. Kein Plan-Gate. |
| **OQ-2** | Wird ein Modus `auto` eingeführt? | **entschieden: nein** (N9). Keine belegte Anforderung, irreversible Wirkung; das Schema listet `auto` nicht. |
| **OQ-5** | Ist das heute beobachtete Verhalten (der `git`-Agent mergt einen freigegebenen PR) semantisch `agent-allowed` — und darf die Doku das so benennen? | **Ja** (RVW-783-15): `manual` = gewünschte Autorität, Ist-Zustand heute `agent-allowed`; der Satz steht im ADR (S1, Datei 3) und in IC-1. |
| **OQ-6** | Wie robust ist die `api-merge`-Heuristik (`gh api -X PUT … /pulls/<N>/merge`) gegenüber alternativen Schreibweisen (`--method PUT`, `-X PUT` mit `=`-Form, GraphQL `mergePullRequest`)? | Nur die belegten Formen aus `delivery-contract.md:33` (`-X PUT`, `merge_method=merge`); GraphQL bleibt `none` und ist als Vorbehalt geführt (Anhang B). |
| **OQ-7** | Braucht `merge-enforcement: warn` eine eigene Admin-UI-Hervorhebung als „nicht durchgesetzt"? | Nein in diesem Slice; der Hilfetext nennt die Semantik (IC-7). |
| **OQ-8** | Wird `docs/plans/2026-10-06-bugfix-wave-plan.md:307` korrigiert oder nur im `CHANGELOG.md` vermerkt? | Nur `CHANGELOG.md`-Vermerk in S4; die Plan-Datei ist historisch und bleibt als Zeitdokument unverändert. |

### Risiken

- **R1 — Default-Verschärfung durch Missverständnis:** ein Leser setzt `merge-enforcement: deny` „weil #783 das so will" und blockiert damit den eigenen Release-Prozess. Minderung: D2/D13 trennen Autorität und Durchsetzung, AC-7/AC-8 pinnen die Byte-Identität, die Denial-Message nennt einen real erreichbaren Ausweg (IC-4).
- **R2 — Wirkungsloses Gate:** nur `git merge` geprüft, `gh pr merge`/REST nicht → Policy ohne Effekt. Minderung: D6/IC-3/AC-3 prüfen alle drei Pfade explizit; der blinde Fleck `hook_guard_scan.py:852-854` ist im Problemkapitel belegt.
- **R3 — Unterlaufen fremder Gates:** eine Merge-Policy darf Branch-Guard, DC-8 und `dod-push-check.sh` nicht ersetzen. Minderung: N3 + AC-16; Einstufung als Convention boundary in IC-4 dokumentiert.
- **R4 — Provider-Sonderpfade:** `if provider == …` wäre der naheliegende, aber verbotene Weg. Minderung: N5, D5, IC-10, AC-15; Muster `_git_sentinel_scope_vars` statt Namensvergleich.
- **R5 — Pin-Churn:** ein Schema-Pfad-Fixture, drei Zähler-Pins, ein Satz-Lage-Pin — kein Golden-Render mehr (R5 aus Rev. 1 dadurch deutlich kleiner). Minderung: D7/IC-8, exakte Allowlist-Präfixe, Pins nur ergänzen.
- **R6 — Zwei Wahrheiten Resolver vs. Hook:** Python-Resolver (`scripts/lib/`) und Hook-Primitiv (`hooks/…/lib/`) implementieren denselben Kontrakt doppelt (flaches Deployment-Bundle verbietet den Import). Minderung: AC-9-Paritätsmatrix; jede künftige Änderung muss beide Seiten anfassen.
- **R7 — Irreversibel destruktiver Modus:** entfällt mit N9; bleibt als Risiko für jede spätere `auto`-Erweiterung bestehen (eigene Spec).
- **R8 — Parallelarbeit (HACS-Strang):** gleichzeitige Änderungen an `rules/2-platform/**`, `agents/2-platform/**`, `tests/test_platform_hacs_preset.py`, `templates/docs/**`. Minderung: kein Slice berührt diese Pfade; gemeinsame Berührungspunkte sind ausschließlich `docs/INDEX.md` und `CHANGELOG.md` (S4, zuletzt mergen bzw. rebasen).
- **R9 — Kontext-Wachstum im Always-on-Prompt:** der gerenderte Block landet in `git.md` und `orchestrator.md`. Minderung: Block ist bei Default leer (AC-7, D13) und bei Opt-in auf wenige Zeilen begrenzt (IC-5); `context_size`-Consistency bleibt grün.
- **R10 — Vollständigkeitslücke Push-to-main (RVW-783-13):** ein direkter `git push origin main` ist ein Merge-Äquivalent und wird von der Policy nicht klassifiziert; er wird nur von `dod-push-check.sh` blockt, und dieser Hook ist `enabled_by_default: false` (`:8`). Minderung: N3/D11 nennen die Abhängigkeit ausdrücklich; der Planner muss beim Rollout prüfen, ob das Projekt `dod-push-check` aktiviert hat — sonst ist die Policy auf dem Push-Pfad blind.
- **R11 — Attribuierbarkeit (RVW-783-1-Restrisiko):** auf Providern ohne `hook-agent-id`-Capability (die Capability-Liste führt sie nicht, `ai-providers.yaml:69`) ist ein Agent im Main-Thread nicht von einem Menschen unterscheidbar; ein solcher Agent könnte unter `manual` mit `gh pr merge` mergen. Minderung: dokumentiert (N10, IC-4-Fehlerpfad), Prompt-Aussage bleibt auf „attributed agent calls" beschränkt; eine Verschärfung (Option e1) ist als Alternative in Option (e) festgehalten und wäre eine Mensch-Entscheidung.

## Anhang A — Messstand (2026-12-13, in dieser Session geprüft)

| Anker | Geprüfter Inhalt |
|---|---|
| `config/project-config.schema.json:2248-2297` | `git`-Block: `platform`, `remote-url`, `main-branch`, `branch-prefixes`; `additionalProperties: false` `:2296` |
| `config/project-config.schema.json:1518`, `:2125`, `:3601`, `:3743` | `provider-overrides`-Precedence-Muster (viermal belegt) |
| `hooks/1-generic/lib/hook_guard_scan.py:23-32`, `:24` | `merge` in `MUTATING` (auch `push`) |
| `hooks/1-generic/lib/hook_guard_scan.py:846-854`, `:852-854` | `if cmd != 'git': all_git = False; continue` — `gh` unklassifiziert; `grep` nach `gh` in der Datei = 0 |
| `hooks/1-generic/lib/kernel/git_gate.py:17-22`, `:18` | gleiche Mutationsmenge (`merge`) |
| `hooks/1-generic/orchestrator-guard-impl.sh:595-603`, `:631`, `:665-680` | 5-Wort-Kontrakt + strenge Feldzahl-/Wertvalidierung |
| `hooks/1-generic/orchestrator-guard-impl.sh:683-694` | BOM-Gate als Platzierungsvorbild („between the tokenizer and the strict-mode sentinel exit 0") |
| `hooks/1-generic/orchestrator-guard-impl.sh:733-751` | Destructive-Gate, Ask nur vorgemerkt (späterer harter Block gewinnt) |
| `hooks/1-generic/orchestrator-guard-impl.sh:754-783` | `CONFIG_FILE`, `AGENT_META_PROVIDER`, Strict-Auflösung (fail-closed `:780-783`) |
| `hooks/1-generic/orchestrator-guard-impl.sh:796-815`, `:806-807` | Strict-Mode-Block; Bash-Exempt für Orchestrator/git-Sentinel = `exit 0` |
| `hooks/1-generic/orchestrator-guard-impl.sh:826-838`, `:830` | Mutation-Gate inkl. `IS_GIT_SENTINEL != 1`-Exempt und Main-Chat-Message |
| `hooks/1-generic/orchestrator-guard-impl.sh:840-857`, `:879` | Grant-Gate (`IS_GRANT_SENTINEL`), finales `exit 0` |
| `hooks/1-generic/orchestrator-guard-impl.sh:267`, `:340-382`, `:490-566` | `AGENT_ID`, Sentinel-Parsing, `HOOK_AGENT_ID_RELIABLE`/`HOOK_ROLE_FIELD_RELIABLE`, `SENTINEL_DISCARDED`, `EFFECTIVE_ROLE` → `IS_GIT_SENTINEL` |
| `hooks/1-generic/lib/hook_guard_policy.py:15-35`, `:38-47`, `:116-146`, `:149-167` (Fallback `:165-166`), `:174-178`, `:195-214` | Primitiven-Stil, Ask-Reader (Fehler → `0`), Token-Redaktion, Dispatch (nur `sentinel` liest stdin, `:212-213`) |
| `hooks/1-generic/lib/hook_lifecycle_event.py:37`, `:208-211` | `gh pr merge` ist bereits erkannt (`is_pr_merge`) — Wiederverwendungsvorlage |
| `hooks/1-generic/dod-push-check.sh:7`, `:8` | „Blocks git push on/to main/master (Branch-Guard)"; `enabled_by_default: false` |
| `agents/1-generic/git.md:81`, `:83`, `:85` | Merge-Operation ohne Bedingung; #1172-Absatz (einzige `#783`-Nennung der Datei); Verweis auf `delivery-contract` |
| `agents/1-generic/orchestrator.md:307-309`, `:308` | `{{#if ROLE_GIT_ACTIVE}}`-Block mit #1172-Satz (einzige `#783`-Nennung der Datei) |
| `agents/1-generic/_reference-agent.md:54`, `:167` | A2A-Ergebnis-Merging (kein Git-Merge) |
| `rules/1-generic/delivery-contract.md:31`, `:33`, `:35`, `:37` | `## Merge preconditions`, DC-8 (inkl. `gh pr merge`/REST), `## After the merge`, DC-9 |
| `rules/1-generic/use-orchestrator.md:93` | Merge-Muster-#1172-Absatz (einzige `#783`-Nennung) |
| `scripts/lib/config.py:266-292` | `_VARIABLE_FALLBACKS` |
| `scripts/lib/config.py:3488-3502`, `:3491-3496` | Render-Muster `AUTO_COMMIT_ENABLED` + `AUTO_COMMIT_BLOCK`; Gate bleibt `"true"` bei ungültiger Config (Fail-safe-Hinweis) |
| `scripts/lib/variables.py:104` | `_FALSE_DEFAULT_CONDITIONALS` |
| `scripts/lib/variables.py:843-853`, `:869`, `:874-890`, `:1002-1009`, `:1074` | Default-true-Semantik; `_SIMPLE_BODY`; `pattern_if` inkl. optionaler Zeilenumbrüche; inaktiver Simple-If → `""`; `substitute()` |
| `scripts/lib/consistency/placeholders.py:12-37` | `_BUILTIN_VARS` |
| `scripts/lib/consistency/config_unknown_keys.py:1-12`, `:23-39`, `:106-148` | WARN-only, Top-Level-only, Admin-Whitelist per `ast` |
| `scripts/lib/consistency/subagent_permissions.py:100-111`, `:116-127` | `no-hook-support`-WARNING und Template-Drift-Muster |
| `scripts/lib/consistency/docs.py:64`, `:91` | `docs.ui_help_mappings` |
| `scripts/lib/cli_commands.py:892-894`, `:2110-2111` | Registrierungsstellen für Consistency-Checks |
| `scripts/lib/providers.py:885-893` | `provider_has_capability` liest ausschließlich die `capabilities`-Liste des Registry-Eintrags; Absenz = `False` |
| `scripts/lib/providers.py:1163-1167`, `:1177-1186` | `SUPPORTED_HOOK_PROTOCOLS`, `provider_hooks_supported` (`has_hooks` **und** verifiziertes `hook_protocol`) |
| `scripts/lib/agent_sync.py:743-767`, `:803`, `:913` | `_git_sentinel_scope_vars` (reine Funktion, drei Varianten), `_build_provider_vars`, Merge der Provider-Variablen |
| `config/ai-providers.yaml:32`, `:45-82`, `:69`, `:75`, `:367`, `:385-394`, `:1051-1054`, `:1065-1069` | Zwei Provider mit verifiziertem `hook_protocol`; Codex mit `has_hooks: true` ohne `hook_protocol`; Capability-Listen (`hook-agent-id`, `hook-role-field`) |
| `scripts/admin-server.py:249-287`, `:274` | `PROJECT_WRITABLE_SECTIONS`, `"git"` bereits schreibbar |
| `docs/ui/admin-ui.html:1654`, `:8124-8165`, `:8144` | Route `/project/git`, Formular, `saveProjectSection("git", …)` |
| `docs/api/admin-ui-reference.md:187-197`, `:188` | `### Git`, `<!-- help-id: project_instance-git -->` |
| `scripts/sync.py:136-150` | `--check` erzwingt `--dry-run` (read-only Drift-Gate gegen den Arbeitsbaum) |
| `.gitignore:36` | `/.claude/*` — Render-Artefakte sind in einem frischen Checkout nicht vorhanden |
| `tests/test_orchestrator_topology_docs.py:1181-1182`, `:1183-1209`, `:1424`, `:1444-1467` | AC-26-Allowlist, Spiegelstellen (`tests/README.md`), Fixture-Nutzung, Negativ-Test |
| `tests/test_merge_pattern_docs.py:39-45`, `:42-43`, `:48-57` (`:51`, `:52`, `:55`) | Template-Präsenz-Pin (`#1172` **und** `#783`), Zähler-Pin nur für `use-orchestrator.md`, Satz-Lage-Pin |
| `tests/test_git_sentinel_gh_scope.py:24-60`, `:32` | Capability-getriebene Render-Variablen + byte-identischer Fallback (`_EXPECTED_SCOPE_WITHOUT = ""`) |
| `tests/test_git_section_variables.py:88`, `:113`, `:146` | `substitute()`-Muster für Template-Render-Assertions |
| `tests/test_config_null_blocks.py:25-68` | `_MAPPING_BLOCKS` (enthält `git` **nicht**) |
| `tests/test_admin_server.py`, `tests/test_admin_server_lifecycle_smoke.py` | vorhandene Admin-Server-Tests (Ziel für den HTTP-400-Test) |
| `tests/fixtures/topology-golden/` | 13 × `orchestrator.*.md` + `baseline-aaed14c2-orchestrator.md` (`:279` mit #1172-Satz) + `schema-property-paths.json` |
| `tests/fixtures/{compact,slimming}-golden/` | `compact-golden/orchestrator.md:315`, `slimming-golden/{git,orchestrator}.md` |
| `scripts/lib/auto_commit.py:334-357`, `:360-372` | Modus-/Trigger-Enums, schemabasierte Schlüsselliste, stdlib-Violations |
| `docs/adr/0001`–`0008` | nächste freie ADR-Nummer ist `0009` |
| `.meta-config/project.yaml` | **kein** `git:`-Block (Opt-in ist der Regelfall; Grundlage der OQ-1-Entscheidung) |
| `docs/plans/2026-10-07-bugfix-batch-2.md:283` | „Policy-Entscheidung des Nutzers, per Nutzer-Anweisung nicht autonom" |
| `docs/plans/2026-10-06-bugfix-wave-plan.md:307` | Fehlzuordnung „Folgefix zu #528" (korrigiert, siehe Problem) |
| `docs/plans/systemaudit-umsetzungsplan-2026-11-25.md:208-211` | Dreizeiler zu #783 (nicht umgesetzt) |
| `docs/specs/2026-12-09-delivery-contract-spec.md:61`, `:298` | Modus-Vokabeln; R-5 „#783 darf DC-8 ersetzen" |
| `docs/specs/2026-11-11-git-agent-merge-permission-spec.md:46`, `:133-135`, `:136-144`, `:257` | #783 als Nicht-Ziel; Vorwegnahme-Verbot; Convention vs. Security boundary |
| `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` | Rev.-2-Grundlage (16 Findings, Verdict `CHANGES_REQUESTED`) |

## Anhang B — Nicht verifiziert / Vorbehalte

1. **Wirkung eines Hook-`deny` auf den Auto-Mode-Classifier:** nicht verifiziert und außerhalb des Repos (`docs/specs/2026-11-11-git-agent-merge-permission-spec.md:88-101`). Diese Spec behauptet **keine** Classifier-Wirkung.
2. **`api-merge`-Heuristik:** GraphQL (`mergePullRequest`), `--method PUT`-Varianten und Wrapper-Ketten (`eval`, `bash -c`) sind **nicht** abgedeckt; als Vorbehalt in OQ-6 geführt.
3. **Vollständigkeit der `gh`-Erkennung:** `gh pr merge` mit vorangestellten globalen Flags (`gh -R owner/repo pr merge`) wird über die Adjazenzregel erfasst, andere `gh`-Formen nicht. Kein Anspruch auf Vollständigkeit — die Grenze ist im `hook_guard_scan`-Muster bereits dokumentiert (Wrapper-/Indirektions-Grenzen).
4. **Externe Semantik von `agent-allowed`:** die Bedeutung „der `git`-Agent darf unter DC-8 mergen" ist eine **repo-interne** Definition (abgeleitet aus `delivery-contract.md:33`); eine externe Quelle existiert nicht.
5. **`ROLE_GIT_ACTIVE`-Herkunft:** die Variable wird von keinem Skript in `scripts/` gesetzt (Grep = 0 Treffer außerhalb Tests/Fixtures); sie rendert über die Default-true-Semantik von `_conditional_active` (`variables.py:846-853`). Für die neue Policy wird deshalb **kein** `ROLE_GIT_ACTIVE`-Gate verwendet (IC-5 nutzt `MERGE_GATE_ENABLED`).
6. **Attribuierbarkeit auf Providern ohne `hook-agent-id`** (R11): nicht durch Laufzeitmessung belegt, sondern aus der Capability-Liste (`ai-providers.yaml:69`) und der Sentinel-Verwerfungsregel (`impl:378-382`) abgeleitet. Ob ein bestimmter Provider ein `agent_id`-Feld im PreToolUse-Payload mitliefert, wurde in dieser Session **nicht** am Harness gemessen.
7. **`tests/test_template_slimming_equivalence.py`-Anpassungsbedarf** (S3, Datei 11): die Datei wertet eine Capability-Liste für Render-Entscheidungen aus (`:1440-1443`); ob die neue Capability dort explizit ergänzt werden muss, entscheidet der Testlauf, nicht diese Spec. Kein Laufzeitbefund.
8. **`--render-standalone`** (`sync.py:873-877`) wurde nicht ausgeführt; die Aussage „keine Rebaseline in `standalone/agents/*`" folgt aus der Gate-Invariante (inaktiver Block → `""`), nicht aus einem Lauf.
9. **Messstand-Grenze:** Anker wurden per Direktlesen/Grep gegen den Arbeitsbaum 2026-12-13 gemessen; parallele Änderungen am HACS-Strang wurden **nicht** als Beleg verwendet und verschieben die hier zitierten Zeilen nicht.

## Anhang C — Trace-Anker

- `spec-id: SPEC-merge-policy-783`
- Issue #783. Verwandt: #1172, #1181, #1217, #1400, #768, #1210, #1314. Unabhängig: #1247, #1239, #1024.
- Plan muss `**Spec:** docs/specs/2026-12-13-merge-policy-783-spec.md` und diesen `spec-id` referenzieren.
- **Plan-Start:** Der Plan startet auf den dokumentierten Defaults. Keine offene Frage blockiert den Plan-Start; zu bestätigen sind nur **OQ-3** (vor S2), **OQ-4** (vor S3) und **OQ-9** (vor S2). OQ-1 ist entschieden (a1), OQ-2 ist per N9 verworfen, OQ-5…OQ-8 sind fachlich beantwortet.
- **Gate:** nur ein explizites `Status: APPROVED (<Datum>)` gibt die Planung frei. `Status: PROPOSED` bleibt bis dahin stehen.
- **Offener Prozesspunkt (nicht Teil dieser Spec, Orchestrator-Aufgabe):** das Review-Artefakt `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` braucht eine Zeile in `docs/INDEX.md` (`## reviews (n)` → `n+1`). Er ist absichtlich nicht in den Slices enthalten, weil `docs/INDEX.md` gemeinsamer Berührungspunkt mit dem parallelen Strang ist (R8).
