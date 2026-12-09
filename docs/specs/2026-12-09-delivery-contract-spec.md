# Delivery-Contract (implement → commit → push → PR → merge) — Spec

> Status: APPROVED (2026-12-09)
> **Issue:** #1400
> **spec-id:** SPEC-delivery-contract-2026-12-09
> **Basis:** Soll-Basis `origin/main` @ `9e3d41b6`. Verifiziert am Arbeitsbaum 2026-12-09
> (Branch `feat/orchestrator-model-routing` @ `f124ccdd`, nicht `main`) — Zeilennummern
> können auf `origin/main` abweichen.
> **Klassifikation:** M (~6-7 Dateien) / **Bounded** (eine neue Rule + Referenzen + Preset-Eintrag
> + `merge.md`-Angleichung + Test; kein neues Subsystem, keine Schema-Änderung).
> **Batch:** Config & Prozess 2026-12-09.

## Revisionslog

| Rev | Datum | Änderung |
|---|---|---|
| 1 | 2026-12-09 | Erstdraft. |
| 2 | 2026-12-09 | Review #1400 (4 Major / 5 Minor) eingearbeitet. Gruppen: **G1** DC-5 ohne Config-Key, Test prüft fehlende `rule-gates`-Kopplung statt String (Major 1); **G2** Pointer-Zählung „1 Ownership + max. 1 Abgrenzung" statt „genau 1x" (Major 2); **G3** Merge-Policy mit Plan-/ADR-Belegen entschieden, `merge.md:9` in denselben Slice, `gh pr merge`-Base-Checkout explizit, Nicht-Ziel 5 harmonisiert (Major 3); **G4** DC-1 „one issue per commit" statt „exactly one commit" (Major 4); **G5** AC-1400-12 nur noch `rules/…`, Exit-Code behandelt (Minor 5); **G6** Anker korrigiert: `orchestrator.md:328`/DoD-Flags `:333-337`, `git.md:74-80`, Hook-Ranges (Minor 6); **G7** Red-before-Evidence-Ort + Render-Assertion (Minor 7); **G8** DC-4 approval-konditional (Minor 8); **G9** CI-Wait als dispatchter Report (Minor 9). |
| 3 | 2026-12-09 | Gezielte Runde 2: **Pointer-Zählung** auf „Nennungen" vereinheitlicht (AC-1400-4), dritte `use-orchestrator`-Nennung aus DC-9 entfernt (bleibt Präambel + DC-1); **Anker** `orchestrator.md:327-328` statt `:328` (Rev 2 nannte `</workflow>` selbst; DoD-Flags `:333-337` unverändert); **DC-8** `git fetch origin` vor dem Reverify ergänzt; **IC-3** Merge-Zeile nennt `gh pr merge --merge` oder REST-API-Merge. |
| 4 | 2026-12-09 | CI-Fix PR #1513: `context.over-hard-cap` im geteilten Codex/Gemini-`AGENTS.md`. **Gemessen** (Default-Matrix, kompakter Bootstrap-Block): 32.611 B bei 32.768 B `project_doc_max_bytes` = **157 B Reserve**. Der feste 327-B-Pointer „Übrige Regeln (Lazy-Load)" passt nicht, der 4.092-B-Body erst recht nicht; **Kürzen der Rule hilft nicht**, weil der Body bei `embed: false` gar nicht in der Entry-Datei liegt (nur der feste Pointer). Entscheidung: **`rule-gates`-Eintrag `delivery-contract: requires: spec-plan-workflow.enabled`** (Muster #681/#1314). AC-1400-3/8, IC-2/IC-4 angepasst; der Context-Budget-Pin fällt auf den gemessenen Wert `{"cmd", "set.json"}` zurück. |

## Problem / Ziel / Nicht-Ziele

### Problem (verifiziert)

Es gibt keine normative Regel für die **Sequenz** implement → commit → push/PR → merge
und für den **Beweis** an dieser Grenze.

| Befund | Stelle (verifiziert am Arbeitsbaum) |
|---|---|
| Commit-Format existiert | `rules/1-generic/commit-conventions.md:1-12` |
| Branch-Disziplin existiert | `rules/1-generic/branch-guard.md:1-34` |
| DoD existiert („Test vorhanden & grün") | `rules/1-generic/dod-criteria.md:1-10` |
| Issue-Closing-Keyword existiert | `rules/1-generic/issue-lifecycle.md:3` („im PR oder Commit") |
| Commit-Autorität ist geregelt | `rules/1-generic/use-orchestrator.md:86-95` (Auto-Commit-Block `:90-92`) |
| Root-Cause-Gate existiert, aber konditional | `rules/1-generic/root-cause-gate.md:1-32`; aktiviert über `config/rules-presets.yaml:239-240` (`requires: dod.root-cause-required`); in `rapid-prototyping` aus: `config/dod-presets.yaml:56-66` (`:66 root-cause-required: false`) |
| Keine Merge-Strategie-Regel in `rules/` — aber widersprüchliche Artefakte | `grep -rn "squash\|merge commit" rules/` → **0 Treffer**. Widerspruch: `commands/1-generic/merge.md:9` verlangt „squash-merge and delete branch"; `agents/1-generic/git.md:132-138` löscht den Branch standardmäßig nach dem Merge. Merge-Commit-Praxis ist dagegen belegt in `docs/plans/2026-12-04-framework-hygiene-wave-plan.md:140-141`, `docs/plans/2026-12-05-foreign-frontmatter-allowlists-plan.md:112-113`, `docs/plans/2026-12-05-doctor-skip-visibility-manager-handover-plan.md:121`; Merge-Mechanik in `docs/plans/2026-12-05-opencode-v2-frontmatter-plan.md:754-769` und `docs/adr/0008-opencode-v2-frontmatter-provenance.md:84-87` (`gh pr merge` checkt lokal den Base-Branch aus, unabhängig von `--delete-branch`). `agents/1-generic/git.md:74-80` nennt nur `gh pr create` `:80`, kein `gh pr merge`. |
| Keine Hook-Integritäts-Regel | `grep -rn "no-verify\|hooksPath" rules/` → **0 Treffer**; nur `agents/1-generic/git.md:91` (Secrets-Kontext) und `agents/1-generic/_reference-agent.md:167` („`--no-verify` without approval") |
| Push-Gate existiert, ist aber nicht die Delivery-Sequenz | `hooks/1-generic/dod-push-check.sh:1-9` (`enabled_by_default: false`); MAIN_BRANCH-Auflösung `:246-251`; Branch-Guard-Verdict-Reporter `:285-304` (Mapping seit v2.7.0 in `hook_dod_push_policy.py`, Changelog `:9`); Test-Gate `:306` ff. |
| Pipeline endet bei Commit/PR | `config/role-defaults.yaml:2807-2810` (feature-lifecycle: „Commit … + PR"), `:2832-2835` (quick-fix: „Commit + Push") |
| Handback-Vertrag existiert | `agents/1-generic/orchestrator.md:288` (#1176, Wait-Strategie) |

**Drift gegenüber dem Issue-Body (#1379):** Der Body zitiert `git.md:73` (aktuell `:91`),
`git.md:91-117` für Post-Merge-Cleanup (aktuell `:109-144`), `rules-presets.yaml:220`
(aktuell `:239-240` für den Gate, `:216-218` für den Skill-Kanal) und
`dod-presets.yaml:31/48/64/80` (aktuelle Preset-Zeilen: `:31`, `:49`, `:66`, `:83`).
Die inhaltlichen Aussagen reproduzieren weiterhin; nur die Zeilennummern sind gedriftet.

### Ziel

Eine neue Rule `rules/1-generic/delivery-contract.md`, die die Sequenz und die
Beweispflichten an der Liefergrenze normativ festhält, referenziert aus `orchestrator` und
`git`-Template, mit entschiedenem Auslieferungskanal und **einer** widerspruchsfreien
Merge-Policy (Merge-Commit, Branch bis nach den Post-Merge-Checks) über Rule, `git.md`
und `merge.md`.

### Nicht-Ziele

1. Keine Mechanisierung: kein neuer Hook (eine Mechanisierung wäre ohnehin nur eine
   Convention boundary). Bestehende `dod-push-check.sh` bleibt unverändert.
2. Keine Merge-**Berechtigung** (`manual`/`agent-allowed`/`auto`) → #783.
3. Keine Merge-Dispatch-Pfad-Änderung → #1172/#783.
4. Kein Commit-Attribution-Trailer-Contract (`commit.trailers`, `Co-Authored-By`) → #1247/#1168.
5. Keine Änderung der Post-Merge-Branch-Cleanup-**Mechanik** → #496 (bestehende Regel
   `git.md:109-144` bleibt unverändert). Die **Sequenz** „Branch erst nach den
   Post-Merge-Checks löschen" ist DC-8/DC-9 und ändert die Cleanup-Mechanik nicht.
6. Keine Compose-Projektnamen-Pinning-Regel (`-p`) → eigener Slice gegen die `docker`-Rolle.
7. Keine Per-Role-Evidence-Pflicht (34 Rollen) → #1014.

## Interface Contracts

### IC-1 Neue Rule `rules/1-generic/delivery-contract.md`

Pflicht-Gliederung (H2, Reihenfolge bindend) mit den normativen Ankern **DC-1 … DC-10**
(englischer Imperativ, Stil wie `branch-guard.md`/`dod-criteria.md`):

```markdown
# Delivery Contract

Delivery sequence: implement → commit → push/PR → merge → post-merge.
This rule owns the SEQUENCE and the PROOF at each boundary. It never replaces:
branch-guard.md (branch/destructive), dod-criteria.md (DoD), commit-conventions.md
(format), issue-lifecycle.md (closing keyword), root-cause-gate.md (cause evidence),
use-orchestrator.md (commit authority).

## Sequence and commit boundary            # DC-1, DC-2
## Issue reference and trailer             # DC-3
## Hook integrity                         # DC-4
## Proof rule: red-before                 # DC-5
## Local is not CI                        # DC-6
## Push and pull request                  # DC-7
## Merge preconditions                    # DC-8
## After the merge                        # DC-9
## On red                                 # DC-10
```

Normative Sätze (Vertrag, nicht Prosa):

- **DC-1 (Commit-Grenze):** A worker's task ends with changed files, not with a commit,
  unless its role holds commit authority (`use-orchestrator.md:86-95`). **One issue per
  commit**; multiple focused commits for one issue are allowed when the concerns are
  separable (fix / test / rebaseline) — `git.md:171` („Prefer multiple focused commits
  over one mixed commit"). Stage an explicit file allow-list; never `git add -A`/
  `git commit -a` for a tree holding more than one issue.
- **DC-2 (Reihenfolge):** implement → commit → push → PR → merge → post-merge
  verification; no step may be skipped silently, and a pull request precedes a merge.
- **DC-3 (Trailer):** Put `Fixes #<n>` in the commit body of every commit that closes an
  issue. `Closes #<n>` in the PR body is the fallback **only** for a commit without a
  trailer. One issue per commit; never mention an issue in prose only.
- **DC-4 (Hook-Integrität):** Never override `core.hooksPath` (`-c core.hooksPath=…` or
  config). `git commit --no-verify` is allowed **only with explicit user approval**
  (general agent prohibition: `_reference-agent.md:167`), never to hide a leaked secret
  (`git.md:91`) and never to force a gate green. A legitimately blocked commit is fixed
  at its cause or escalated to `main_chat`; the `#agent-meta:agent=git` sentinel declares
  a role and bypasses nothing (`git.md:35-44`).
- **DC-5 (Red-before):** A fix is accepted only if its regression test ran and **failed
  before** the change; this is **test evidence, not cause evidence**, and is independent
  of `root-cause-gate.md` (it never inherits that rule's activation gate). Evidence lives
  in the PR body: test command, failing assertion with non-zero exit status before the
  change, green run after; a full log longer than ~50 lines is attached as a PR comment
  and linked from the body.
- **DC-6 (Local ≠ CI):** A test that reads a git-ignored or untracked file is not green
  proof for a fresh clone. Never execute a CI job step literally in a real checkout.
- **DC-7 (Push/PR):** Push the feature branch; open the PR as draft while work is in
  progress and mark it ready only when CI is green. Force-push only `--force-with-lease`
  on your own feature branch, never on the default branch.
- **DC-8 (Merge):** Merge only when every check passes and the PR state is mergeable
  (`CLEAN`). Use a **real merge commit** (`gh pr merge --merge` or the REST API merge);
  no squash, no rebase, no force while commit trailers carry issue references. Keep the
  source branch until the post-merge checks are done. `gh pr merge` checks out the base
  branch locally regardless of `--delete-branch`
  (`docs/adr/0008-opencode-v2-frontmatter-provenance.md:84-86`): never run it from a
  checkout standing on the PR head; prefer the REST API merge
  (`gh api -X PUT repos/<owner>/<repo>/pulls/<N>/merge -f merge_method=merge`), or pass
  `--delete-branch=false`, then `git fetch origin` and re-verify HEAD against `origin/main`
  immediately after.
- **DC-9 (Nach dem Merge):** `git fetch origin` and verify `git rev-parse HEAD origin/main`;
  verify the issue state; watch the post-merge CI. Collect CI status as a **dispatched
  worker report** (e.g. `git` runs `gh pr checks --watch` and reports), never poll in the
  orchestrator turn (`orchestrator.md:288`; merge dispatch pattern `orchestrator.md:283`).
  Branch cleanup follows `git.md:109-144` only after these checks.
- **DC-10 (Bei rot):** Fix the cause. No skipped tests, no allow-list entries, no retries
  to mute a gate.

Pointer-Zählung: Jede Nachbarregel wird in der Präambel **genau einmal** als
Ownership-Pointer genannt; eine zweite Nennung ist nur in dem Anker erlaubt, der sie
abgrenzen muss (DC-1 → `use-orchestrator.md`, DC-5 → `root-cause-gate.md`). **Mehr als 2
Nennungen je Nachbarregel sind verboten** (AC-1400-4) — Pointer, nie Kopie.

### IC-2 Auslieferungskanal (`config/rules-presets.yaml`)

Entscheidung: `channel: skill` im `lazy`-Preset (Muster wie
`config/rules-presets.yaml:110-131`), damit Token-knappe Projekte nur Name + Description
im Kontext halten. In allen anderen Presets wird der Body nicht eingebettet
(`embed: false`, File-Channel: `<skills_dir>/delivery-contract/SKILL.md` + Pointer).
Zusätzlich ist die Rule über `rule-gates` an den Spec/Plan-Workflow gekoppelt
(Muster `worker-liveness` #681, `doc-index-freshness` #1314):

```yaml
presets:
  default:
    delivery-contract:
      embed: false
  lazy:
    delivery-contract:
      channel: skill
      skill-description: "Use when delivering a change end-to-end (implement → commit → push → PR → merge) — sequence, proof rule (red-before), hook integrity, merge preconditions."
rule-gates:
  delivery-contract:
    requires: spec-plan-workflow.enabled
```

**Begründung (gemessen 2026-12-09, Rev 4):** Das geteilte Codex/Gemini-`AGENTS.md`
ist im Default-Matrix-Projekt 32.611 B groß (inkl. kompaktem Bootstrap-Block) und
liegt damit 157 B unter Codex' `project_doc_max_bytes`-Hard-Cap (32.768 B, darüber
stille Truncation). Jede ausgelieferte Rule kostet dort mindestens den festen
327-B-Pointer „Übrige Regeln (Lazy-Load)" (`templates/context/partials/rules-lazy.md`),
eingebettet 4.092 B — beides über der Reserve. Kürzen der Rule ändert die
Entry-Datei nicht (der Body ist bei `embed: false` nicht enthalten). Mit dem Gate
bleibt das Default-Matrix-Projekt byte-identisch zu `main`; Projekte, die den
Workflow aktivieren, erhalten die Rule wie bisher.

Render-Pfad (verifiziert): `channel: skill` erzeugt für Provider mit
`native-skill-channel`-Capability **und** `skills_dir` eine
`<skills_dir>/delivery-contract/SKILL.md` (`scripts/lib/skill_channel.py:24-48`);
alle anderen Provider fallen auf den Embed-Kanal zurück
(`config/rules-presets.yaml:25-40`, `sync_embedded_rule_files`).

Das Gate ist **nicht** das Root-Cause-Gate (ADR-C bleibt gültig): DC-5 ist
unabhängig von `dod.root-cause-required`; die Kopplung liegt allein auf
`spec-plan-workflow.enabled`.

### IC-3 Referenzen in Templates + `merge.md`

| Datei:Stelle | Änderung |
|---|---|
| `agents/1-generic/orchestrator.md:327-328` (Einfügepunkt nach `:327`, vor `</workflow>`; die DoD-Flags liegen `:333-337` und bleiben unverändert) | Eine Zeile: „Delivery sequence and proof at the handoff boundary: Rule `delivery-contract`." |
| `agents/1-generic/git.md:74-80` (Operationstabelle; `:81` ist die Leerzeile davor) | Neue Zeile `| **Merge** | gh pr merge [<PR>] --merge or REST API merge (preconditions: Rule delivery-contract) |` und nach `:82` ein Satz: „Commit/push/PR/merge follow Rule `delivery-contract`." |
| `agents/1-generic/git.md:84-91` (Content gate) | Pointer auf DC-4 im Hook-/Secrets-Kontext (ein Satz, keine Kopie) |
| `commands/1-generic/merge.md:9` | „squash-merge and delete branch" ersetzen durch Merge-Commit (`--merge`) + Branch erst nach den Post-Merge-Checks löschen; `gh pr merge`-Base-Checkout-Hinweis (DC-8) verlinken |

Versions-Bumps (Conventions): `agents/1-generic/git.md:3` (`2.2.3` → nächster Patch) und
`agents/1-generic/orchestrator.md:3` (`8.12.8` → nächster Patch).

Erwarteter Pin-Churn (in AC-1400-11): `tests/test_git_template_commit_trailer_rule.py:54`,
`tests/test_git_section_variables.py:107`, `tests/fixtures/git-payload-attribution/git.md:3`
+ `git-baseline-template.md:3`, `tests/fixtures/slimming-golden/git.md:3` (+ `README.md`),
`tests/fixtures/slimming-golden/orchestrator.md:3`,
`tests/fixtures/topology-golden/*.md`, `tests/fixtures/compact-golden/orchestrator.md:3`,
`tests/test_opencode_v2_frontmatter_shape.py:97-107`.

### IC-4 Test `tests/test_delivery_contract_rule.py`

Reiner Template-/Datei-Assertion-Test (Muster: `tests/test_git_template_commit_trailer_rule.py`,
`tests/test_artifact_locations_templates.py:386-425`), ohne Sync-Lauf. Er pinnt:

```python
def test_rule_exists_with_required_sections(): ...
def test_normative_anchors_present(): ...            # DC-1..DC-10 strings
def test_dc1_one_issue_per_commit(): ...             # "one issue per commit"; fokussierte Mehrfach-Commits erlaubt
def test_rule_gate_requires_spec_plan_workflow(): ...  # load_rule_gates(REPO_ROOT): "delivery-contract" requires "spec-plan-workflow.enabled"
def test_templates_reference_rule(): ...             # orchestrator.md, git.md, commands/1-generic/merge.md enthalten "delivery-contract"
def test_lazy_preset_entry_renders_skill_md(): ...   # load_rules_presets → lazy opts: rule_opts_lazy_channel(opts); build_skill_frontmatter("delivery-contract", resolve_skill_description(opts, RULE_TEXT), RULE_TEXT) enthält "name: delivery-contract"
def test_neighbour_rules_pointer_not_copy(): ...     # je Nachbarregel 1..2 Nennungen
def test_no_provider_names_in_rule(): ...            # pathlib-Read von rules/1-generic/delivery-contract.md
```

`test_rule_gate_requires_spec_plan_workflow` nutzt `lib.rules.load_rule_gates`
(`scripts/lib/rules.py:61-67`) statt einer String-Suche im Rule-Body.
`test_no_provider_names_in_rule` liest die Datei per
`pathlib` und assertet `"provider ==" not in text`; falls zusätzlich `grep` genutzt wird,
gilt Returncode `1` (kein Treffer) als Erfolg, `0` als Fehler und `≥ 2` als Fehler (kein
stiller Pass bei fehlendem Pfad).

### IC-5 Doku-Index

`docs/INDEX.md` braucht **keinen** neuen Eintrag (die Rule liegt unter `rules/`, nicht
`docs/`). Falls beim Review beschlossen wird, die Rule zusätzlich als Guide zu erklären,
kommt der Index-Eintrag in denselben PR.

## Datenfluss

```
rules-presets.yaml (lazy: channel skill) ──► sync_rules / sync_embedded_rule_files
                                              ▼
                        gerenderte Rule (embedded oder <skills_dir>/delivery-contract/SKILL.md)
                                              ▼
              orchestrator-Template (Pointer) + git-Template (Pointer + Merge-Zeile) + merge.md
                                              ▼
              Agent liest Rule bei Dispatch/Commit/Push/PR/Merge
                                              ▼
   Folge: ein Issue pro Commit, Fixes-Trailer, Merge-Commit, Branch bis Post-Merge-Checks
```

Kein Laufzeit-Code, keine Config-Validierung, kein State.

## Entscheidungen (ADR)

| ADR | Kontext | Entscheidung | Konsequenz |
|---|---|---|---|
| ADR-A Merge-Strategie | Pläne verlangen seit #1429 durchgängig den Merge-Commit (`framework-hygiene-wave-plan.md:140-141`, `foreign-frontmatter-allowlists-plan.md:112-113`, `doctor-skip-visibility-manager-handover-plan.md:121`), `merge.md:9` sagt Squash, `git.md:132-138` löscht früh. Trailer (`Fixes #<n>`) müssen erhalten bleiben. | **Merge-Commit** ist die Regel; `merge.md:9` wird in diesem Slice angeglichen; Branch bleibt bis nach den Post-Merge-Checks. | Squash ist nur noch als eigener Slice denkbar, wenn der Trailer im PR-Body erzwungen wird. `git.md`-Cleanup-Mechanik unverändert (#496). |
| ADR-B Commit-Granularität | DC-1-Entwurf („exactly one commit per issue") kollidiert mit `git.md:171` („Prefer multiple focused commits"). | **One issue per commit**; mehrere fokussierte Commits pro Issue erlaubt, wenn die Belange trennbar sind (fix/test/rebaseline). | `git.md` bleibt unverändert; DC-1 pinnt die Formulierung im Test. |
| ADR-C Red-before unabhängig vom Root-Cause-Gate | Root-Cause-Gate ist über `dod.root-cause-required` konditional (`rules-presets.yaml:239-240`, `dod-presets.yaml:66`); Red-before ist Test-Evidenz. | DC-5 ist unconditional und nennt den Config-Key nicht; der Test prüft die fehlende `rule-gates`-Kopplung. | Kein zweites Gate, keine implizite Abschaltung in `rapid-prototyping`. |

## Acceptance Criteria

1. **AC-1400-1:** `rules/1-generic/delivery-contract.md` existiert, ist englisch, imperativ, und enthält die H2-Sektionen aus IC-1 in der dort festgelegten Reihenfolge.
2. **AC-1400-2:** Jeder der Anker DC-1…DC-10 ist wörtlich im Text auffindbar (Test-Assertion, nicht nur Sichtprüfung).
3. **AC-1400-3:** DC-5 enthält die Abgrenzung „test evidence, not cause evidence" und nennt `root-cause-gate.md` als Pointer; `config/rules-presets.yaml` koppelt `delivery-contract` über `rule-gates` an `spec-plan-workflow.enabled` (geprüft via `load_rule_gates`, Rev 4) — **nicht** an `dod.root-cause-required`.
4. **AC-1400-4:** Jede Nachbarregel (`branch-guard`, `dod-criteria`, `commit-conventions`, `issue-lifecycle`, `root-cause-gate`, `use-orchestrator`) wird in der Rule 1- bis 2-mal genannt: genau einmal als Ownership-Pointer in der Präambel, höchstens einmal als Abgrenzung im zuständigen Anker; mehr als 2 Nennungen je Nachbarregel sind verboten (Pointer, nie Kopie).
5. **AC-1400-5:** DC-4 verbietet `core.hooksPath`-Overrides, erlaubt `--no-verify` nur mit expliziter Nutzerfreigabe (Verweis `_reference-agent.md:167`), verbietet es zum Verstecken von Secrets (`git.md:91`), beschreibt die Eskalation an `main_chat` und sagt, dass der `git`-Sentinel eine Rollen-Deklaration ohne Bypass ist (`git.md:35-44`).
6. **AC-1400-6:** DC-8 verlangt alle Checks grün + mergeable Zustand, echten Merge-Commit (kein Squash/Rebase/Force bei Trailer-tragenden Commits), Branch-Erhalt bis nach den Post-Merge-Checks und nennt explizit den lokalen Base-Branch-Checkout von `gh pr merge` (ADR 0008) samt REST-API-Alternative bzw. `--delete-branch=false`-Reverify. DC-9 verlangt `git fetch` + `rev-parse HEAD origin/main`, Issue-Status und Post-Merge-CI als dispatchten Worker-Report, nicht als Poll im Orchestrator-Turn.
7. **AC-1400-7:** `agents/1-generic/orchestrator.md`, `agents/1-generic/git.md` und `commands/1-generic/merge.md` referenzieren `delivery-contract` (Grep).
8. **AC-1400-8:** `config/rules-presets.yaml` enthält den `lazy`-Eintrag aus IC-2 mit nicht-leerer `skill-description`, `embed: false` in `default`/`minimal`/`silent` und den `rule-gates`-Eintrag `delivery-contract: requires: spec-plan-workflow.enabled` (Rev 4).
9. **AC-1400-9:** `tests/test_delivery_contract_rule.py` implementiert IC-4 und läuft isoliert grün (`python3 -m pytest tests/test_delivery_contract_rule.py -q`), ohne Netz und ohne Sync.
10. **AC-1400-10:** Kein Hook und kein Script wird geändert (`git diff --name-only` enthält keine Datei unter `hooks/` oder `scripts/`).
11. **AC-1400-11:** Render-Drift ist erklärt: alle geänderten Golden-/Pin-Dateien (Liste in IC-3) stehen in der Rebaseline-Notiz des PRs und wurden über den bestehenden Rebaseline-Flow (`scripts/lib/rebaseline.py`) mit explizitem Nutzer-OK neu gepinnt.
12. **AC-1400-12:** `grep -rn "provider ==" rules/1-generic/delivery-contract.md` liefert keinen Treffer; der Test behandelt Returncode `1` als Erfolg, `0` als Fehler und `≥ 2` als Fehler (kein Treffer auf einen nicht existierenden Pfad). Kein Providername steht in der neuen 1-generic-Rule.
13. **AC-1400-13:** `commands/1-generic/merge.md` enthält kein „squash" mehr (case-insensitive) und nennt Merge-Commit + Branch-Erhalt bis nach den Post-Merge-Checks.

## Offene Fragen + Risiken

| # | Frage | Default bis zur Entscheidung |
|---|---|---|
| OQ-1 | Merge-Strategie: Merge-Commit vs. Rebase vs. Squash? | **Entschieden (Rev 2): Merge-Commit** (ADR-A; Belege in der Problem-Tabelle). Squash nur als eigener Slice, wenn der Trailer im PR-Body erzwungen wird. |
| OQ-2 | Branch nach dem Merge behalten oder löschen? | **Entschieden (Rev 2): Behalten bis Post-Merge-Checks**, dann Cleanup nach `git.md:109-144`. |
| OQ-3 | Gilt red-before auch für neue Features? | **Nein**: Fix/Regression ja; neue Features folgen der TDD-Stage (`tester`). |
| OQ-4 | Kanal: immer eingebettet oder `lazy`-Skill? | **`lazy`-Skill** (IC-2); übrige Presets File-Channel (`embed: false`), an `spec-plan-workflow.enabled` gegated (Rev 4, gemessene 157-B-Reserve). |
| OQ-5 | Soll die feature-lifecycle-`commit`-Stage (Text „+ PR", `role-defaults.yaml:2809`) um Push/Merge erweitert werden? | **Nein** in diesem Slice; die Rule ist die normative Quelle, Stage-Texte bleiben deskriptiv. |
| OQ-6 | REST-API-Merge vs. `gh pr merge`? | **REST-API bevorzugt** (kein lokaler Checkout-Eingriff, `docs/plans/2026-12-05-opencode-v2-frontmatter-plan.md:754-769`); `gh pr merge` nur mit `--delete-branch=false` + Reverify. |

| # | Risiko | Gegenmaßnahme |
|---|---|---|
| R-1 | Kontext-Inflation durch eine weitere always-on-Rule. | Kanal-Entscheidung IC-2 + kurze Rule (Ziel ≤ 60 Zeilen). |
| R-2 | Duplikation mit `root-cause-gate`/`dod-criteria` erzeugt widersprüchliche Normen. | AC-1400-3/4: Pointer statt Kopie, explizite Abgrenzung, Kopplungs-Test. |
| R-3 | Golden-/Pin-Churn durch Template-Änderungen. | AC-1400-11 + Pin-Liste in IC-3, ein PR für Rule + Referenzen. |
| R-4 | Multi-Issue-Working-Tree verleitet weiterhin zu `git add -A`. | DC-1 + `git.md:84-91` bleibt die mechanische Sichtprüfung; kein neuer Hook. |
| R-5 | Merge-Commit-Regel kollidiert mit einer künftigen #783-Entscheidung. | DC-8 ist Default, #783 darf sie ersetzen; Pointer statt Zustandsmaschine. |
| R-6 | `gh pr merge` checkt den Base-Branch lokal aus und kollidiert mit einem aktiven PR-Head-Checkout/Worktree. | DC-8 nennt das Verhalten explizit, bevorzugt die REST-API und verlangt Reverify; `merge.md` wird angeglichen. |

## Trace-Anker

spec-id: SPEC-delivery-contract-2026-12-09
