# ADR 0011: Konfigurierbare Merge-Policy — `manual` als gewünschte Autorität, Durchsetzung opt-in (#783)

- Status: Proposed
- Datum: 2026-12-13
- Issue: #783
- Spec: `docs/specs/2026-12-13-merge-policy-783-spec.md` (`spec-id: SPEC-merge-policy-783`, APPROVED 2026-12-15)
- Plan: `docs/plans/2026-12-13-merge-policy-783-plan.md` (Slices S1–S4)
- Review: `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` (Review-Findings RVW-783-1…16)

## Kontext

Merge-Berechtigung ist heute **Prosa, kein Gate**:

- `rules/1-generic/delivery-contract.md:33` (DC-8) regelt, *wie* gemergt wird (Merge-Commit,
  `gh pr merge` oder REST-API), sagt aber nicht, *wer* mergen darf.
- `agents/1-generic/git.md:81` listet `Merge` als Operation ohne Bedingung; die Preconditions
  verweisen nur auf die Rule.
- `agents/1-generic/orchestrator.md:307-311` beschreibt ausschließlich den Dispatch-Pfad
  (Main-Chat → `git`, Verweis #1172/#783), keine Berechtigung.

Eine projekt- oder anbieterspezifische Policy existiert weder als Config-Key noch als
Hook-Entscheidung noch als gerenderte Prompt-Aussage.

**Der blinde Fleck:** `hooks/1-generic/lib/hook_guard_scan.py:852-854` klassifiziert nur das
Kommandowort `git`; alles andere setzt `all_git = False` und wird ohne Mutations-Prüfung
übersprungen. `gh pr merge` — der dokumentierte kanonische Merge-Pfad (DC-8) — erreicht den
Klassifikator damit **gar nicht**. Eine Policy, die nur `git merge` prüft, wäre gegen den einzigen
real benutzten Pfad wirkungslos (R2). Gleichzeitig ist `git merge` bereits heute durch das
Mutations-Gate für jeden Aufrufer ohne `git`-Sentinel verboten
(`hooks/1-generic/orchestrator-guard-impl.sh:826-838`); der `git`-Agent ist der einzige Akteur mit
Sentinel-Exempt.

**Spannungsfeld Default:** Der Issue-Text unterstellt, der Default `manual` sei „unverändert", weil
das heutige Gate Prosa ist. Das ist nur halb richtig: ein Deny-Gate im Default würde den heute
funktionierenden `git`-Agenten-Merge blockieren und das Verhalten damit **verschärfen**. Dieses ADR
trennt deshalb **Autorität** (wer darf mergen) von **Durchsetzung** (ob ein Hook das prüft).

**Pflichtsatz (RVW-783-15):** Default `manual` = gewünschte Autorität, nicht Ist-Zustand; Ist-Zustand heute = `agent-allowed`

## Optionen

Bewertet in der Spec; hier die gewählten bzw. verworfenen Alternativen im Kurzüberblick:

- **(a1) Schlüssel im bestehenden `git`-Block** statt eigener Top-Level-Block oder `auto_commit` —
  gewählt (D1).
- **(b1) Harter Deny (`exit 2`)** statt Ask-Subclass nach #1217 oder reiner Warnung — gewählt (D3).
- **(c1) Zwei Modi `manual`/`agent-allowed`** statt eines dritten Modus `auto` — gewählt (D4).
- **(d1) Config-Key für den Policy-Wert plus Capability-Flag für die Prompt-Behauptung** — gewählt
  (D5).
- **(e2) Gate nur für attribuierte Agenten**, `human` ausgenommen — gewählt (D12).
- **(f1) Render-Block nur bei Opt-in**, leer bei `manual`/`off` — gewählt (D13).
- **(g2) Zwei von sechs Kombinationen verbieten** (`agent-allowed`+`warn`, `agent-allowed`+`deny`) —
  gewählt (D14).

## Entscheidung

1. **D1 (Option a1) — Ablageort:** Zwei neue Properties **innerhalb** des bestehenden `git`-Blocks:
   `git.merge-policy` (Enum `manual`, `agent-allowed`, Default `manual`) für die **Autorität** und
   `git.merge-enforcement` (Enum `off`, `warn`, `deny`, Default `off`) für die **Durchsetzung**.
   Precedence wie beim etablierten Muster:
   `git.provider-overrides.<provider>.*` > `git.*` > Default. Kein neuer Top-Level-Schlüssel, keine
   neue Admin-UI-Sektion, kein `_MAPPING_BLOCKS`-Eintrag.

2. **D2 — Zwei unabhängig auflösbare, aber nicht beliebig kombinierbare Größen.** Die
   Default-Kombination `manual`/`off` ist das heutige Verhalten (Gate inert, Render byte-identisch);
   erst `merge-enforcement ∈ {warn, deny}` aktiviert eine Prüfung. Die Autorität `manual` ist die
   **gewünschte** Setzung, nicht die Beschreibung des Ist-Zustands. **Default `manual` = gewünschte
   Autorität, nicht Ist-Zustand; Ist-Zustand heute = `agent-allowed`** — der Ist-Zustand folgt aus
   dem Sentinel-Exempt des Mutations-Gates (`orchestrator-guard-impl.sh:826`), nicht aus DC-8 (OQ-5).

3. **D4 (Option c1) — Zwei Modi.** Das Schema führt `manual` und `agent-allowed`; ein Modus `auto`
   ist Nicht-Ziel (N9, OQ-2 entschieden): keine belegte Anforderung und irreversible Wirkung auf
   `main`.

4. **D12 (Option e2) — Gate-Aktor.** Adressaten des Gates sind **attribuierte Agenten**
   (`agent:git`, `agent:other`); `human`-Aufrufe sind ausgenommen, damit `manual` operational bleibt
   („der Mensch merged"). Die Matrix wird aus den bereits berechneten Guard-Variablen abgeleitet
   (`AGENT_ID`, `EFFECTIVE_ROLE`, `IS_GIT_SENTINEL`, `SENTINEL_DISCARDED`), ohne neue
   Payload-Auswertung:

   | Aktor | `manual` | `agent-allowed` |
   |---|---|---|
   | `human` (kein `AGENT_ID`, keine Rolle, kein verworfener Sentinel) | allow | allow |
   | `agent:git` (`IS_GIT_SENTINEL=1`) | **deny** | allow |
   | `agent:other` (`AGENT_ID` ≠ `git` oder `SENTINEL_DISCARDED=1`) | **deny** | **deny** |
   | `non-agent` (kein Hook-Lauf) | out of scope | out of scope |

   `git merge` im Main-Chat bleibt unabhängig von dieser Policy durch das bestehende Mutations-Gate
   verboten; die Denial-Message nennt deshalb nur real erreichbare Wege. Das Restrisiko auf
   Providern ohne verlässliches `hook-agent-id` ist als R11 dokumentiert.

5. **D13 (Option f1) — Null-Rebaseline.** Der gerenderte Policy-Block entsteht nur bei Opt-in
   (`MERGE_GATE_ENABLED` ist bei `manual`/`off` ohne Fehler `false`); bei Default rendert der Block
   `""`. Damit sind die 19 Render-Goldens **byte-identisch**, es entstehen **keine** generierten
   Rebaselines, und es gibt kein Always-on-Kontext-Wachstum (R9). Ein unerwarteter Golden-Diff ist
   ein Platzierungsfehler und wird an der Ursache behoben, nicht rebaselined.

6. **D14 (Option g2) — Kombinationsregel.** Vier Zustände sind zulässig; `agent-allowed`+`warn` und
   `agent-allowed`+`deny` sind verboten (kein Subjekt bzw. Widerspruch zur Autorität). Verstoß =
   `merge-policy.incompatible` (ERROR im Sync); die Hook-Seite normalisiert auf
   `agent-allowed`/`off`, die Admin-UI antwortet mit HTTP 400.

7. **D3 (Option b1) und D5 (Option d1) als tragende Nachbar-Entscheidungen:** Der Verstoß wird hart
   mit `exit 2` verweigert (kein Ask-Subclass; das Gate liegt **vor** dem Strict-Exempt und **vor**
   dem Sentinel-Exempt des Mutations-Gates). Ob der Prompt eine *durchgesetzte* Policy behaupten
   darf, entscheidet die deklarierte Capability `merge-gate-hook` in `config/ai-providers.yaml`,
   nicht ein Provider-Name im Code (N5).

## Offene Fragen — entschieden

Alle drei Mensch-Entscheidungen sind am **2026-12-15 per User-Mandat** entschieden und damit nicht
mehr offen:

- **OQ-3 = Ja:** `gh pr merge` und der REST-Merge gehören in den Geltungsbereich des Guards (alle
  drei Pfade `git-merge`, `pr-merge`, `api-merge`). Die Aktivierung bleibt **opt-in** über
  `merge-enforcement ∈ {warn, deny}`; das bloße Setzen von `merge-policy` aktiviert kein Gate.
- **OQ-4 = (i):** Bei Providern ohne deklarierte Gate-Fähigkeit und gesetztem `warn`/`deny` gilt
  `merge-policy.no-hook-support` als **WARNING** (rc 0); der Prompt behauptet nur „prompt-level
  convention only, no verified hook wiring". Kein Sync-Abbruch, kein stiller Fallback auf `off`.
- **OQ-9 = (e2):** `human` ist ausgenommen; `agent:git` und `agent:other` sind Adressaten. `git merge`
  im Main-Chat bleibt durch das Mutations-Gate verboten. Das Restrisiko fehlender Attribuierbarkeit
  ist als **R11** dokumentiert.

## Konsequenzen

- **Einstufung: Convention boundary, keine Security boundary.** Das Gate prüft nur Aufrufe
  **innerhalb** des Harness. Wer den Harness verlässt (GitHub-Web-UI, eigenes Terminal, Indirektion),
  wird nicht geprüft; auf Providern ohne verlässliche Agent-Attribution ist ein Agent im Main-Thread
  nicht von einem Menschen unterscheidbar (N10, R11). Es wird nichts Stärkeres behauptet.
- **Drei getrennte Fehlerklassen** (D9): (1) Key fehlt / `git: null` → Default `manual`/`off`, kein
  Finding; (2) Wert ungültig → `merge-policy.invalid` (ERROR im Sync, Warnung + `off` im Hook);
  (3) Config unlesbar → `merge-policy.unreadable` (ERROR im Sync, Warnung mit dem ausdrücklichen
  Zusatz `merge enforcement disabled` im Hook, Fail-safe-Hinweis im Prompt). Ein Tippfehler wird
  laut gemeldet, schaltet den heute funktionierenden Merge-Pfad aber nicht hart ab.
- **Abhängigkeit von `dod-push-check.sh` (R10):** Ein direkter `git push origin main` ist ein
  Merge-Äquivalent und wird von dieser Policy **nicht** klassifiziert (N3). Vollständig ist der
  Schutz nur, wenn das Projekt `dod-push-check.sh` aktiviert hat — der Hook ist
  `enabled_by_default: false` (`hooks/1-generic/dod-push-check.sh:8`). Der Rollout muss das prüfen;
  sonst bleibt die Policy auf dem Push-Pfad blind.
- **Prompt-Wahrheit statt Prompt-Behauptung:** Der gerenderte Block nennt Wert, Herkunft
  (`project`/`provider-override`) und Durchsetzungsgrad; die Aussage ist auf „attributed agent calls"
  begrenzt, weil `human` ausgenommen ist. Provider ohne Capability erhalten einen byte-identischen
  Fallback.
- **Kein Kompatibilitätsrisiko:** Im Repo existiert kein `git:`-Block in
  `.meta-config/project.yaml` und kein Konsument der neuen Keys; die Einführung ist ein reines
  Opt-in.
- **Verworfene Alternativen bleiben benannt:** `auto`-Modus (N9), Top-Level-Block (a2), Ask-Subclass
  (b2), Gate für alle Aufrufe inkl. `human` (e1) und der immer gerenderte Block (f2). Sie werden
  nicht stillschweigend ausgeschlossen, sondern sind bei Bedarf als eigene Spec/ADR revidierbar.

## Verweise

- Spec: `docs/specs/2026-12-13-merge-policy-783-spec.md` — `spec-id: SPEC-merge-policy-783`
- Review: `docs/reviews/concept-review-merge-policy-783-2026-12-13.md` (RVW-783-1…16)
- Verwandt: #1172 (Merge-Dispatch-Doku), #1181 (Commit-Authority), #1217 (Destructive-Gate),
  #1400 (Delivery-Contract), #1314 (Doku-Index-Politik)
- Vorgabe: `docs/specs/2026-11-11-git-agent-merge-permission-spec.md` (Convention vs. Security
  boundary, `:136-144`)
