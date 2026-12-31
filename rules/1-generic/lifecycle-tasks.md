# Lifecycle-Tasks

Beim Start prüfen: existiert die in diesem Provider-Kontext genannte pending-tasks-Datei?
Falls ja und enthält `- [ ]`: User fragen ob delegiert werden soll (`ask-user-default`).
Nach Erledigung: löschen. Datei nicht committen.
