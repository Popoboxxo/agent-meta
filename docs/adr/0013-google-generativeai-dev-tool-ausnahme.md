# ADR 0013: `google-generativeai` als dokumentierte Dev-/Tool-Ausnahme

- Status: Accepted
- Datum: 2026-12-18
- Issue: #1593
- Bezug: [ADR 0001](0001-pyyaml-runtime-ausnahme.md) (PyYAML als dokumentierte Runtime-Ausnahme), `scripts/translate_docs.py`

## Kontext

Die Konvention lautet „keine externen Python-Dependencies außer Stdlib" mit
PyYAML als einziger dokumentierter Runtime-Ausnahme (ADR 0001). Der Audit zu
#1593 fand in `scripts/translate_docs.py` einen harten Top-Level-Import von
`google.generativeai`, verbunden mit `sys.exit(1)` beim Import, wenn das Paket
fehlt. Das verletzt die Konvention doppelt: eine undokumentierte externe
Dependency und ein Import, der das gesamte Modul unbenutzbar macht.

`translate_docs.py` ist ein **optionales manuelles Entwickler-/Tooling-Skript**
zum Übersetzen der deutschen Doku nach Englisch. Es liegt nicht im
Sync-/Runtime-Importpfad: `scripts/sync.py` und `scripts/lib/` importieren es
nicht; es wird von nichts zur Laufzeit geladen. Das Paket steht entsprechend
nicht in `requirements.txt` (dort weiterhin nur PyYAML).

## Entscheidung

- `google-generativeai` wird **nicht** in `requirements.txt` aufgenommen und
  bleibt **keine** Runtime-Dependency. Der Kern-Runtime bleibt Stdlib + PyYAML.
- Der Import erfolgt **lazy und guarded** in `_load_model()`: Beim Import/Exec
  des Moduls wird `google.generativeai` nicht angefasst; das Modul lässt sich
  immer laden.
- Fehlt das Paket bei der **tatsächlichen Nutzung**, gibt es eine klare
  Meldung mit Installationshinweis (`pip install google-generativeai`), und
  `main()` liefert einen Non-Zero-Exitcode, ohne Dateien anzufassen. Kein
  `sys.exit()` zur Importzeit.
- Das Modell wird genau einmal erzeugt und über Dateien hinweg wiederverwendet.

## Konsequenzen

- Die Konvention aus ADR 0001 bleibt unverändert: keine weitere
  **Runtime**-Dependency; diese Ausnahme betrifft ausschließlich ein optionales
  Dev-/Tool-Skript.
- Wer das Skript nutzt, installiert das Paket manuell und setzt
  `GEMINI_API_KEY`; die Doku dazu steht im Modul-Docstring.
- Wird das Skript jemals in den Sync-/Runtime-Pfad aufgenommen, ist diese
  Ausnahme hinfällig und ein neuer ADR nötig.
- Tests simulieren das Fehlen des Pakets (`tests/test_translate_docs_optional_dependency.py`)
  und sichern Import-Freiheit, Fehlermeldung, Dateischutz und Modell-Reuse ab.
