# Lifecycle-Tasks

Beim Start prüfen: existiert die in diesem Provider-Kontext genannte pending-tasks-Datei?
Falls ja und enthält `- [ ]`: User fragen ob delegiert werden soll (`ask-user-default`: natives Frage-Tool zuerst, Plain Text/Relay nur als Fallback).
Nach Erledigung: löschen. Datei nicht committen.
