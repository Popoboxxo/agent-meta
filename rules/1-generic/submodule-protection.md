# Submodule-Schutzkonzept

Regeln für alle Git-Submodule (`.agent-meta/`, `external/*/`, weitere aus `.gitmodules`):

- **Keine direkten Änderungen in Submodul-Verzeichnissen:** Dateien in Submodul-Pfaden nie direkt editieren/committen. Submodule sind eigene Repos (Lifecycle, Push, Version-Tags): Änderungen dort committen/pushen, danach Pinned-Commit im Parent aktualisieren.
- **Keine Mutation von `.gitmodules` / Git Staging:** `.gitmodules` nie automatisch ändern, Submodule nie automatisch via `git add` stagen.
- **Kein Source-Code-Scaffolding in Konsumenten-Projekten:** Nur `.meta-config/project.yaml` und Managed Blocks verwalten, keinen Anwendungscode generieren.
- **Framework-Änderungen nur im agent-meta Repo:** Framework-Änderungen nur auf Feature-Branches im agent-meta Repository.
