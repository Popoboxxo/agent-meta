# ADR 0026: Nutzer-freigegebener Release-Befehl im strict Main Chat — dokumentierter Fallback statt Guard-Lockerung

- Status: Accepted
- Datum: 2026-12-31
- Bezug: #1722, #1674, #1217, #1151, #683, #1721; verwandt ADR 0025 (`docs/adr/0025-commit-sentinel-refusal-fallback.md`)

## Kontext

- Der `release`-Agent orchestriert ein Release; Tag und Push gehören zur `git`-Rolle
  (`git tag -a <tag> -m "<tag>"`, `git push origin refs/tags/<tag>`).
- In `strict`-Projekten blockiert der `orchestrator-guard` jeden direkten Bash-Aufruf im
  Main-Thread mit Exit 2 (`#683`); ein Sentinel wird dort ignoriert (`#1151`). Ein freigegebener
  Release-Befehl im Main Chat kann deshalb gleichzeitig am Guard scheitern und an einem Harness,
  der den Tag-Push der `git`-Rolle verweigert — der Ablauf deadlockt: der Subagent darf nicht,
  der Main Chat auch nicht, und die Templates nannten keinen Ausweg.
- Eine Zustimmung des Nutzers zum exakten Befehl ist heute nur Prosa im Chat. Es gibt keinen
  technischen Kanal, der sie fälschungssicher an den Guard meldet; der `#1217`-`ask`-Pfad ist
  bewusst nur für reine Destruktiv-Befehle, standardmäßig deaktiviert und niemals durch Modell,
  Sentinel oder Befehlstext auslösbar.
- Guard, Sentinel und Freigabe-Semantik sollen unverändert bleiben: keine Lockerung der
  `strict`- oder Git-Mutations-Gates, kein neuer Sentinel, keine Umgehung der Freigabe.

## Optionen

- **A — Dokumentierter Standardpfad plus Handback des exakten Befehls.** `release` orchestriert,
  `git` taggt und pusht `refs/tags/<tag>`. Lehnt Harness oder Guard den Tag-Push ab, gibt die
  `git`-Rolle `STATUS: partial` mit Tag und der exakten Befehlszeile
  `git push origin refs/tags/<tag>` zurück; `release` reicht sie ebenso an den Nutzer weiter.
  Die Blockmeldungen des Guards im `strict`-Main-Chat nennen denselben Weg. Pro: keine
  Guard-/Sentinel-Änderung, deterministischer Exit 2, ein klar benannter manueller Schritt,
  sofort umsetzbar. Contra: der Nutzer muss im Ablehnungsfall einen Befehl selbst in seinem
  Terminal ausführen.
- **B — Einmalige, nutzerfreigegebene Ausführung im Main Chat über einen nativen
  Permission-/Ask-Kanal (zurückgestellt).** Der Nutzer bestätigt genau einen Befehl über den
  nativen Kanal der Harness; der Guard ließe diesen einen Aufruf durch. Pro: kein manueller
  Terminal-Schritt, echte Nutzer-Zustimmung statt Prosa. Contra: nur auf Harnesses mit
  nativem, fälschungssicheren Permission-Kanal möglich; berührt die Security-Boundary des
  Guards und braucht Audit, Einmal-Verbrauch und ein eigenes Security-Review. Zurückgestellt
  unter Bedingungen: **nur** nativer Ask-/Permission-Kanal, **niemals** Sentinel, Befehlstext
  oder `agent_id` als Freigabequelle, **einmalig** und **protokolliert**, erst nach
  Security-Review aktivierbar.
- **C — Guard/Sentinel-Regel lockern.** Sentinel im Main-Thread akzeptieren oder `git push`
  im Main Chat erlauben, optional per Befehlstext oder `agent_id` als „vom Nutzer freigegeben"
  markiert. Pro: kein manueller Schritt. Contra: bricht `#1151` (Sentinel im Main-Thread
  ignoriert), `#683` (`strict`-Main-Chat), `#1217` (kein modell-/sentinel-getriggerter
  Ask-Pfad) und macht aus einer Convention boundary einen breiten Bypass; Befehlstext oder
  `agent_id` sind vom Modell bzw. Payload-Konsumenten beeinflussbar und damit keine
  Nutzerfreigabe. Abgelehnt.

## Entscheidung

Option **A** wird umgesetzt; Option **B** wird mit den genannten Bedingungen zurückgestellt;
Option **C** wird abgelehnt.

- **Dokumentierter Release-Pfad:** `release` orchestriert, `git` taggt und pusht einzeln
  `refs/tags/<tag>`; Nachweise in `agents/1-generic/release.md` (`1.16.0`) und
  `agents/1-generic/git.md` (`2.3.2`).
- **Tag-Push-Fallback:** Terminale Ablehnung des Tag-Push durch Harness oder Guard → kein Retry,
  keine andere Rolle, `STATUS: partial` mit Tag und exakter Befehlszeile
  `git push origin refs/tags/<tag>` für den Nutzer.
- **Blockmeldungs-Hinweis:** `hooks/1-generic/orchestrator-guard-impl.sh` (`1.18.1`) ergänzt in
  der `strict`-Main-Chat-Bash-Blockmeldung und in der Git-Mutations-Blockmeldung des Main Chats
  (nur Main-Chat-Zweig, nicht Subagent) den Hinweis, bei nutzerfreigegebenem exaktem Befehl und
  fehlender Delegationsmöglichkeit nicht zu wiederholen, sondern den exakten Befehl an den
  Nutzer zum Ausführen im eigenen Terminal zu geben. Beide Gates bleiben bei Exit 2; Sentinel-
  Behandlung, Subagenten-Pfad und Freigabe-Semantik sind unverändert.
- **Doku:** `docs/RELEASE_GATES.md` beschreibt den Fallback, die Abgrenzung zu `#1217`
  (keine Modell-Selbstfreigabe, `ask` bleibt auf reine Destruktiv-Befehle beschränkt) und die
  unveränderte `#1217`-Boundary.
- **Plattform-Pins:** `hacs-release` und `sharkord-release` folgen `release.md@1.16.0`.
- **Zurückgestelltes Follow-up (Option B):** nur nativer Ask-/Permission-Kanal, einmalig,
  protokolliert, niemals Sentinel/Befehlstext/`agent_id`, mit Security-Review vor Aktivierung.

## Konsequenzen

- **Guard:** reine Meldungs-Änderung (`1.18.0` → `1.18.1`), keine Durchsetzungs-, Exit-Code- oder
  Sentinel-Änderung; Tests pinnen Exit 2 für Main-Chat-Bash, Main-Chat-Git-Mutation und
  Sentinel-Ignoranz im Main-Thread.
- **Rollen:** `release` `1.15.0` → `1.16.0`, `git` `2.3.1` → `2.3.2`, `based-on`-Pins der
  Release-Overrides auf `1.16.0`; Goldens, AC-01-Hashes, Standalone-Renders und Context-Pins
  werden nachvollziehbar neu gepinnt.
- **Risiko:** Im Ablehnungsfall bleibt ein manueller Terminal-Befehl durch den Nutzer nötig.
  Das ist bewusst sichtbar und exakt benannt statt eines stillen Retrys oder einer
  Freigabe-Umgehung.
- **Risiko:** Option B bleibt offen; bis zu einem Security-Review und einem nativen,
  fälschungssicheren Permission-Kanal gibt es keinen automatischen Main-Chat-Ausführungspfad.
