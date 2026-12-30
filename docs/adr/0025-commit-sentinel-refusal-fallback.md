# ADR 0025: Abgelehnter Sentinel-Commit — dokumentierter Fallback über die `git`-Rolle

- Status: Accepted
- Datum: 2026-12-30
- Bezug: #1674, #1181, #1210, #1335; verwandt ADR 0011 (`docs/adr/0011-merge-policy.md`)

## Kontext

- Der Commit-Sentinel (`#agent-meta:agent=<role>` vor `git add`/`git commit`) ist eine selbst-deklarierte Konvention (`#1210`, `#1335`); der Guard-Hook authorisiert darüber die direkte Commit-Autorität einer Rolle. Der Sentinel ist ausdrücklich **keine Security Boundary** — er ist eine Convention boundary, die akzidentellen Missbrauch abfängt.
- Auto-Mode-Classifier bzw. Harness-Guards können einen sentinel-prefixten `git add`/`git commit`-Aufruf eines `direct`-Workers (z. B. `developer`) ablehnen, obwohl die Rolle Commit-Autorität besitzt. Die bisherigen Templates beschrieben für diesen Fall keinen Weg: weder ein Retry-Verbot noch eine Delegation an die `git`-Rolle noch den Umgang mit dem Nutzer.
- Ein manueller Commit durch den Nutzer ist weder durch eine Rolle gedeckt noch durch den Guard-Hook autorisiert und wird dem Projektvertrag (Rollen mit Commit-Autorität bzw. `git`-Rolle) nicht gerecht. Ein Retry desselben Aufrufs läuft in denselben Refusal.
- Offen war, ob der Sentinel als Rollenquelle bleiben soll, ob die Harness-Identität alleinige Quelle werden soll, oder ob alle Commits zentral über die `git`-Rolle laufen sollen.

## Optionen

- **A — Sentinel als selbst-deklarierte Konvention behalten, Fallback dokumentieren, Payload-Allowlist als Follow-up.** Pro: keine Breaking Change an `direct`-Rollen und am Guard-Hook, Refusal wird deterministisch an die bestehende `git`-Rolle delegiert (gestagte Dateiliste + Commit-Message), keine Nutzer-Aufforderung zum manuellen Commit. Contra: die Rollenquelle bleibt selbst-deklariert; `hook-role-field`-Provider brauchen langfristig eine Payload-Allowlist, damit der Refusal-Pfad auch ohne Sentinel-Retry attribuierbar bleibt.
- **B — Harness-Identität als alleinige Rollenquelle.** Pro: keine selbst-deklarierte Angabe mehr nötig. Contra: provider-spezifisch; nicht jede Harness liefert eine verlässliche Rollen-Identität, bricht bestehende Hook-Verträge und `#1210`/`#1335`-Semantik; Sentinel bleibt auf hooklosen Providern ohnehin Prosa.
- **C — Alle Commits über die `git`-Rolle.** Pro: ein einziger Commit-Pfad, kein Refusal-Risiko für Worker. Contra: entfernt die dokumentierte `direct`-Commit-Autorität (`#694`/`#1181`), bricht bestehende Rollenverträge und Golden-Renders; unverhältnismäßig für ein Refusal-Randverhalten.

## Entscheidung

Option **A** wird umgesetzt.

- **Sentinel bleibt unverändert** die selbst-deklarierte Konvention für `direct`-Rollen; der Guard-Hook und die Allowlist-Semantik bleiben unverändert.
- **Dokumentierter Fallback:** Lehnt ein Guard, Harness oder Classifier den sentinel-prefixten `git add`/`git commit`-Aufruf ab, gilt: **kein Retry**, **keine Aufforderung an den Nutzer, manuell zu committen**. Der Worker liefert `STATUS: partial` mit Grund und gestagter Dateiliste; der Orchestrator (bzw. im Main-Chat-Modus der Main Chat) delegiert sofort die `git`-Rolle mit gestagter Dateiliste und fertiger Commit-Message.
- **Destructive-Gate bleibt intakt:** Der Fallback umgeht weder Guard-Hook noch Secret-Scan noch Branch-Guard — die `git`-Rolle führt denselben Commit-Pfad mit denselben Checks aus.
- **Platzierung:** Der Fallback steht in der direkten `auto_commit`-Prosa (`scripts/lib/auto_commit.py`, `auto`- und `custom`-Direktpfad), in der `<constraints>` des `developer`-Templates, in der Partial-Behandlung des `orchestrator`-Templates, in der `## Git Delegation`-Regel (`rules/1-generic/use-orchestrator.md`) und im Direkt-Dispatch-Partial (`templates/direct-dispatch-section.md`).
- **Follow-up (nicht Teil dieses ADR):** Payload-Allowlist für Provider mit `hook-role-field`, damit die `git`-Rollen-Delegation nach einem Refusal ohne Sentinel-Retry attribuierbar bleibt.

## Konsequenzen

- **Rollen-Templates:** `developer` 4.9.1 → 4.10.0 (Constraints-Bullet), `orchestrator` 8.23.0 → 8.24.0 (Partial-/Refusal-Behandlung), `based-on`-Pins der 2-Platform-Developer-Overrides auf `4.10.0`; Golden-/Hash-Baselines und Context-Pins werden nachvollziehbar neu gepinnt.
- **Dokumentation:** Neuer Fallback in der generierten `auto_commit`-Prosa, in `use-orchestrator` und im Direkt-Dispatch-Partial; CHANGELOG-Eintrag unter `Unreleased`.
- **Risiko:** Der Sentinel bleibt eine selbst-deklarierte Konvention und damit keine Security Boundary (`#1210`/`#1335`); der Fallback verlässt sich darauf, dass der Orchestrator/Main Chat die Delegation tatsächlich ausführt. Die Payload-Allowlist auf `hook-role-field`-Providern bleibt als offenes Follow-up dokumentiert.
- **Risiko:** Ein Worker, der den Fallback ignoriert und den Commit wiederholt, läuft erneut in den Refusal; die Prosa verbietet Retry und manuellen Nutzer-Commit ausdrücklich.
