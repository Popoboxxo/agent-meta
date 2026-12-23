---
name: release
version: "1.4.0"
based-on: "1-generic/release.md@1.15.0"
description: "HACS Integration Release — Versioning, Release-Naming (Tag-Format, Pre-Release, Immutabilität), Tag↔manifest-Sync, VERSION nur mit Migrator, GitHub Release."
hint: "Versioning, changelog, Build-Artifact und GitHub Release für HACS-Integrationen"
prompt_mode: modern
extends: "1-generic/release.md"
patches:
  - op: replace
    anchor: "### Beta series"
    content: |
      ### Beta series

      Mandatory: during a beta series both `manifest.json` `version` and the top `CHANGELOG.md` heading carry the exact pre-release identifier (`X.Y.Zb<N>`, tag `vX.Y.Zb<N>`, e.g. `v1.3.0b0`); the heading must match the manifest version. A pre-release sorts below its stable target (`X.Y.Zb<N>` < `X.Y.Z`). A stable version/heading is only valid for the release that creates the matching stable tag — until then the beta label stays.
  - op: append-after
    anchor: "<persona>"
    content: |
      ## HACS Release-Regeln

      - **Tag↔manifest-Sync:** `manifest.json` `version` MUSS dem Git-Tag entsprechen (z.B. `v1.2.3` ↔ `"version": "1.2.3"`).
      - **VERSION nur mit Migrator:** Erhöhung von `manifest.VERSION` erfordert registrierten `async_migrate_entry`-Handler, sonst `Migration handler not found` beim User-Update.
      - **Release-Dreiklang:** Commit → Tag → echtes GitHub Release (mit Changelog). HACS zeigt nur echte Releases.
      - **Entity-ID-Migration:** Ändert das Release Entity-IDs, ist ein Migrations-Block **ganz oben** in den Release-Notes und `CHANGELOG.md` Pflicht (vor der Feature-Liste, unabhängig von MAJOR/MINOR): „Entity IDs change in this version“ mit Vorher/Nachher-Muster und den betroffenen Entity-Klassen. Zusätzlich README-Callout-Box „Entity IDs from `<version>`“ mit derselben Pattern-Tabelle.
      - **Recovery-Pfad dokumentieren:** Vorgängerversion wiederherstellen, welche `.storage`-Datei vorher zu sichern ist, erwarteter Zustand danach (alte IDs zurück, Entry auf alter Version). Eine MINOR-Version mit Breaking IDs ist explizit zu begründen (warum MINOR, User-Impact, Mitigation).
      - **Fehlgeschlagene Migration = P0:** Release am selben Tag durch einen PATCH ersetzen; die Notes des Fixes benennen den Failure-Mode.
      - **Publish-Checkliste vor dem Release:** Description und Topics sind Pflicht für die Store-Aufnahme, `brand/icon.png` ist Pflicht-Brand-Asset (lokal oder brands-Repo) und ein echtes GitHub Release ist Pflicht — ein Tag allein genügt HACS nicht; der `my.home-assistant.io`-Badge ist Komfort. Details: Skill `integration-development`, Abschnitt `## Publish-Checkliste`.

      ### Release-Naming (Details: Skill `integration-development`, Abschnitt Release-Naming-Best-Practice)

      - **Tag-Format:** Stable `vMAJOR.MINOR.PATCH`, Beta `vX.Y.Zb<N>` (z.B. `v1.3.0b0` als GitHub-**Pre-Release**). Der `v`-Prefix gehört nur in den Tag — `manifest.version` ist bare SemVer ohne `v` (`v1.2.3` ↔ `"version": "1.2.3"`, `v1.3.0b0` ↔ `"version": "1.3.0b0"`), sonst `Invalid version`/Sortierfehler.
      - **Immutabilität:** Tags/Releases nie verschieben, löschen oder wiederverwenden (HACS cacht Versionen); Promotion beta→stable = neuer Release, nie Tag mutieren — sonst bleiben User auf Alt-Stand.
      - **SemVer:** MAJOR = Breaking (**Entity-Umbenennung** (`entity_id`, `original_name`, `translation_key`), Object-ID-/Pinning-Änderungen und `unique_id`-Änderungen sind IMMER breaking → MAJOR), MINOR = Feature, PATCH = Fix; `v0.x` nicht ohne Hinweis als „stabil" deklarieren.
      - **Release-Notes:** Summary + ✨ New features + 💥 Breaking changes (**bei MAJOR Pflicht**; je mit Migration-Hinweis via `async_migrate_entries`-Rezept und Verweis auf den Post-Release-Orphan-Cleanup aus Workflow-Schritt 7 der Integration-Development-Regel) + Full-Changelog-Link.
---
