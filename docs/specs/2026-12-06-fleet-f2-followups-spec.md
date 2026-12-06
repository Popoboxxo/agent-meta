# Fleet F2 Phase-4 Follow-ups (Rest) — Spec

> Status: APPROVED (2026-12-06)
> **Rev. 1.2 (2026-12-06):** Runde 2 — APPROVED, keine Änderung nötig.
> **Rev. 1.1 (2026-12-06):** Review-Runde 1 eingearbeitet — 2 Blocker (bestehender
> Test `test_traverse_non_mapping_raises_value_error` bricht; Block-Skalar-Span
> verschluckt den Header-Kommentar), 3 Major (meta_optimizer-Invariante,
> Howto-Doku, End-Semantik der Spans), 4 Minor, 3 Info, 2 Faktenfehler.
> **Issue:** #1407 (fünf Punkte; drei umgesetzt, zwei mit dokumentierter
> Entscheidung vertagt).
> **Batch:** 2026-12-06, PR-3 von 4.
> **spec-id:** `SPEC-fleet-f2-followups-2026-12-06`
> **Basis:** `main` @ `2c595183d0675e47ad09d8c0e88be3207a055163`.
> **Ablage:** Entwurf unter `.tmp/specs/`; vor der Plan-Erstellung nach
> `docs/specs/2026-12-06-fleet-f2-followups-spec.md`.

| # | Punkt | Entscheidung |
|---|---|---|
| 1 | `_count_comments` zählt `#` in mehrzeiligen Werten | **umsetzen** (AC-1–6) |
| 2 | `put-config set` in eine vorhandene `null`-Section | **umsetzen** (AC-7–10) |
| 3 | fehlender Audit-Test für `write_gate_denied` bei `put-config` | **umsetzen** (AC-11) |
| 4 | TOCTOU R-16 | **vertagen** (D-2) |
| 5 | `fleet_protocol.py` auf der 350-Zeilen-Grenze | **vertagen** (D-3) |

## Problem

### Punkt 1 — `_count_comments` verliert Kommentare in mehrzeiligen Werten

`scripts/lib/yaml_roundtrip.py:85-116` scannt zeilenweise ohne
Zeilen-übergreifenden Zustand (Docstring `:91-93`), und in
`analyze_roundtrip` laufen die beiden Aufrufe (`:166-167`) **vor** dem
`try`-Block (`:168`) — der `YAMLError`-Fallback schützt sie nicht.

Folge für einen mehrzeiligen Wert mit `#` am Zeilenanfang:

1. Original: echte Kommentarzeile **+** `#`-Zeile *innerhalb* des Werts →
   der Zeilen-Scanner zählt **beides** (zu hoch).
2. Ein `yaml.dump`-Fallback (`scripts/admin-server.py:1605`, `:1612-1624`)
   entfernt den echten Kommentar, lässt den Wertinhalt stehen.
3. Nach dem Dump zählt der Scanner erneut beide → `comments_before ==
   comments_after` → `lost_comments == 0` → `lossy is False` (`:60-67`) →
   `assert_roundtrip_preserved` schreibt **still**, Kommentar weg.

Erreichbar über den Fleet-`put-config`-Pfad (`scripts/admin-server.py:7244-7272`).

**Issue-Vorschlag korrigiert:** „count real comment tokens with the YAML
scanner" ist mit PyYAML nicht umsetzbar — es gibt keinen `CommentToken`
(Quelltext-verifiziert in PyYAML 6.0.3: `yaml/tokens.py` hat keinen,
`scan_to_next_token:778-780` überspringt Kommentare stillschweigend;
`yaml/scanner.py:985`/`:1049-1050` und `:1146`/`:1154-1156` bauen je **einen**
`ScalarToken` mit zeilenübergreifendem `start_mark`/`end_mark`). Umsetzung
deshalb: **Scalar-Spans maskieren**, mit einer präzisen End-Semantik
(siehe Vertrag) und einer Ausnahme für die Block-Skalar-**Kopfzeile**.

### Punkt 2 — `set` in eine vorhandene `null`-Section schlägt fehl

`scripts/lib/fleet_client.py:779-787`: `:780-781` legt ein Mapping nur bei
**fehlendem** Key an (`part not in node`). Ist der Key vorhanden, aber `None`,
greift das nicht; `child is None` und `:785-786` wirft
`path segment is not a mapping`. Der Handler bildet das auf
`error/invalid_args` ab (`scripts/admin-server.py:7255-7256`).

Eine faktisch leere Section verhält sich also anders als eine fehlende.

**Der Fix bricht einen bestehenden Test** (Review BLOCKER-1):
`tests/test_fleet_put_config.py:204-211`
(`test_traverse_non_mapping_raises_value_error`) prüft in `:206`
`{"model-overrides": None}` gegen **beide** Ops (`set` **und** `delete`) und
erwartet jeweils `ValueError`. Nach dem Fix wirft nur noch `delete`. Der Test
muss aufgeteilt werden — das ist expliziter Bestandteil dieses PRs (AC-1407.7),
keine stille Testlockerung.

### Punkt 3 — kein Audit-Test für `write_gate_denied` bei `put-config`

`check_write_gates` (`scripts/fleet-server.py:1325-1373`) schreibt
`write_gate_denied` in drei Zweigen (`:1340-1342`, `:1349-1351`, `:1356-1358`).
Für `put-config` gibt es **einen** Fall: `tests/test_fleet_server.py:1373-1379`
fährt beide Write-Typen gegen `write_disabled` und prüft, dass kein
`command_enqueued` entsteht. **Was fehlt, ist die `detail`-Assertion und die
Abdeckung der beiden anderen Zweige** (401 `write_reauth_required`,
403 `instance_revoked`) — nicht „kein Test überhaupt" (Review Minor-2).

## Ziel

1. `_count_comments` zählt nur echte Kommentare: `#` innerhalb eines
   YAML-Scalars zählt nicht; ein Kommentar auf der **Kopfzeile** eines
   Block-Skalars (`dev: |  # why`) zählt weiterhin.
2. `set` in eine vorhandene `null`-Section legt die Mapping-Struktur an;
   `delete` bleibt streng. Der betroffene Bestandstest wird bewusst aufgeteilt.
3. Drei server-seitige Tests belegen `write_gate_denied` für `put-config` auf
   allen drei Ablehnungszweigen inklusive `detail`.
4. Punkte 4 und 5 sind mit Entscheidung vertagt (D-2, D-3).

## Nicht-Ziele

- Kein `ruamel.yaml` (PyYAML ist die dokumentierte Ausnahme,
  `docs/adr/0001-pyyaml-runtime-ausnahme.md`).
- Kein kommentarerhaltender Writer; der Diff-Guard bleibt ein Guard.
- Keine Änderung an `assert_roundtrip_preserved`-Signatur,
  `RoundTripReport`-Feldern, `ALLOW_LOSSY_KEY` oder `YamlRoundTripLoss`.
- Keine Änderung an `patch_top_level` (`scripts/lib/yaml_patch.py`) — der
  Segment-Patch läuft **vor** dem Guard (`scripts/admin-server.py:1600-1613`).
- Keine Änderung an `REMOTE_WRITE_ALLOWLIST`, `REMOTE_NEVER_WRITABLE`,
  `MAX_CONFIG_OPS` (`:83`) oder der Prüfreihenfolge in
  `validate_put_config_args` (`:732-763`).
- Keine Änderung an `check_write_gates` (Punkt 3 ist Test-only).
- Kein Split von `fleet_protocol.py` (D-3).

## Interface Contracts

### Geändert: `_count_comments` in `scripts/lib/yaml_roundtrip.py`

```python
def _yaml_scalar_spans(text: str) -> list[tuple[int, int, int, int]]:
    """(start_line, start_col, end_line, end_col), 0-basiert, END EXKLUSIV."""
    # Implementierungsdetail in Task 2 (Spans aus den Scanner-Tokens ableiten)

def _count_comments(text: str) -> int:
    # zaehlt Kommentar-Tokens ueber _yaml_scalar_spans, Signatur unveraendert
```

Signatur und Rückgabetyp von `_count_comments` bleiben; Aufrufer unverändert
(`yaml_roundtrip.py:166-167`, `scripts/lib/meta_optimizer.py:97,1468`).

**End-Semantik (Review MAJOR-3, verbindlich):**

- `start_mark` eines `ScalarToken` liegt **vor** dem `|`/`>`-Indikator
  (`yaml/scanner.py:985`). Deshalb ist ein Block-Skalar-Span **nicht** als
  Ganzes zu maskieren.
- Für Block-Skalare gilt: **erst ab der Zeile nach der Kopfzeile maskieren**
  (`start_line + 1`). Damit bleibt `roles:\n  dev: |  # why` (Kommentar auf der
  Kopfzeile) gezählt — verlangt von
  `tests/test_meta_optimizer_applier.py:502` („the inline comment and the
  block-scalar heading count") und von AC-1407.2.
- `end_mark` eines Block-Skalars steht eine Zeile **hinter** der letzten
  Inhaltszeile mit `column == 0` (`scan_block_scalar_breaks:1121-1132`).
  Regel: ist `end_col == 0`, kollabiert das Ende auf das Zeilenende der
  vorherigen Zeile. Sonst verschluckt die Maske die folgende `# real`-Zeile.
- Ein `#` zählt nur, wenn es außerhalb **jedes** maskierten Bereichs liegt.

**Fehlerpfad (Review INFO-1):** `yaml.scan` ist ein Generator
(`yaml/__init__.py:29-38`) — `ScannerError` tritt **während der Iteration**
auf. Der `try` umschließt deshalb die **ganze Schleife**, nicht nur den
Aufruf; bei jedem Scan-Fehler fällt der Zähler auf den heutigen Zeilen-Scanner
zurück (exakt bisheriges Verhalten, nie eine Exception). Dieser Fallback ist
Pflicht, nicht Komfort: `meta_optimizer` ruft den Zähler auf einem
**Fragment** (`:1468`, `_removed_lines(...)`), das ungültiges YAML sein darf.

**Loader (Review Minor-1):** `yaml.scan(text, Loader=yaml.SafeLoader)` — das
Modul steht auf der permanenten Allowlist für direkte Loader-Aufrufe
(`tests/test_yaml_loader_parity.py:253-255`), also explizit der Safe-Loader,
nie der Default (`yaml.Loader`).

### Invariante mit `meta_optimizer` (Review MAJOR-1)

`scripts/lib/meta_optimizer.py:1484-1486` vergleicht
`roundtrip.lost_comments` (neuer, span-bewusster Zähler auf zwei **gültigen**
Dokumenten) gegen `_count_comments("".join(_removed_lines(...)))` (`:1468`) —
ein **Fragment**, das ungültig sein darf. Sind die beiden Zähler für dasselbe
Material unterschiedlich scharf, kippt die L0-Invariante und eine legitime
Remove-only-Patch bricht ab.

Vertrag: **beide Seiten nutzen denselben Scanner-Pfad.** Konkret muss
`_count_comments` für ein Fragment, das als ganzes Dokument parsbar ist,
identische Ergebnisse liefern wie für das Dokument; ist es nicht parsbar,
greift der Fallback für **beide** Seiten. AC-1407.6 pinnt das mit einem
Fixture, dessen entfernter Hunk eine `#`-Zeile innerhalb eines Block-Skalars
enthält.

### Geändert: `apply_config_ops` in `scripts/lib/fleet_client.py`

```python
for part in parents:
    child = node.get(part) if isinstance(node, dict) else None
    if op.get("op") == "set" and child is None:   # fehlend ODER null
        child = {}
        node[part] = child
    elif child is None:                            # delete
        raise ValueError(f"path does not exist: {path}")
    if not isinstance(child, dict):
        raise ValueError(f"path segment is not a mapping: {part}")
    node = child
```

- `set`: fehlend **und** `None` legen ein Mapping an.
- `delete`: unverändert streng (`path does not exist`).
- Nicht-Mapping-Zwischenknoten (String, Liste) werfen weiter
  (`path segment is not a mapping`) — `:785-786` Semantik erhalten.
- Signatur, `copy.deepcopy` (`:772`), Allowlist-Check (`:775-776`) unverändert.

### Geändert: `tests/test_fleet_put_config.py` (Review BLOCKER-1)

`test_traverse_non_mapping_raises_value_error` (`:204-211`) wird **aufgeteilt**:

- `test_traverse_non_mapping_raises_value_error` (bleibt): nur die echten
  Nicht-Mappings `{"model-overrides": "scalar"}` und
  `{"model-overrides": ["a"]}`, für `set` **und** `delete`.
- `test_set_into_null_section_creates_mapping` (neu): `{"model-overrides": None}`
  + `set model-overrides.developer` ⇒ `{"model-overrides": {"developer": ...}}`.
- `test_delete_through_null_section_raises` (neu): `{"model-overrides": None}`
  + `delete model-overrides.developer` ⇒ `ValueError("path does not exist")`.

### Neu: `write_gate_denied`-Tests für `put-config`

In `tests/test_fleet_write_server.py` (dort entsteht der Audit-Eintrag,
`scripts/fleet-server.py:1340-1358`):

- `test_write_gate_denied_put_config_missing_write_token` — 401
  `write_reauth_required`, Audit `detail="write_reauth_required"`.
- `test_write_gate_denied_put_config_write_disabled` — 403 `write_disabled`,
  `detail="write_disabled"`, kein `command_enqueued`.
- `test_write_gate_denied_put_config_revoked` — 403 `instance_revoked`,
  `detail="instance_revoked"`.

Die `write_disabled`-Variante **existiert bereits** für beide Typen
(`tests/test_fleet_server.py:1373-1379`) — der neue Test ergänzt nur die
`detail`- und Broker-Assertion; das wird im Docstring benannt, damit der Plan
keine falsche Neuheit behauptet.

### Geändert: Doku (Review MAJOR-2)

- `docs/howto/fleet-server.md:894-896` sagt wörtlich, ein `set` unterhalb eines
  leeren (`null`) Abschnitts ergebe `error/invalid_args`. Das wird auf die neue
  Semantik umgeschrieben (set legt an, delete bleibt Fehler).
- `docs/howto/fleet-server.md:935` (`invalid_args`-Tabelle): die Zeile
  „`apply_config_ops` scheitert (fehlender Pfad, Nicht-Mapping)" wird um die
  `null`-Unterscheidung ergänzt.
- `docs/api/fleet-api-reference.md` (Abschnitt zu `put-config`-Fehlercodes)
  erhält dieselbe Klarstellung.

## Datenfluss

```
put-config (Fleet)
  └─ validate_put_config_args            [unverändert: Form → Pfade → Werte]
       └─ _fleet_put_config_handler
            ├─ config_file_sha256 == base_sha256     [unverändert]
            ├─ apply_config_ops(existing, ops, allowlist)
            │    ├─ set    + Zwischenknoten fehlt/null → Mapping anlegen  [NEU]
            │    ├─ set    + Zwischenknoten kein Mapping → ValueError     [unverändert]
            │    ├─ delete + Pfad fehlt/null           → ValueError       [unverändert]
            │    └─ delete + Pfad vorhanden            → del node[leaf]   [unverändert]
            ├─ ConfigManager.write(roundtrip_guard=True)
            │    └─ assert_roundtrip_preserved
            │         └─ analyze_roundtrip → _count_comments
            │              ├─ yaml.scan(SafeLoader) → Scalar-Spans maskieren [NEU]
            │              │    ├─ Block-Skalar: Maske ab Kopfzeile+1
            │              │    ├─ end_col == 0 → Ende = Zeilenende davor
            │              │    └─ Kopfzeilen-Kommentar (dev: |  # why) zählt
            │              └─ Scan-Fehler (ganze Schleife) → Zeilen-Scanner  [Fallback]
            └─ Ack ok / error(invalid_args|comments_lost|…)
```

## Acceptance Criteria

1. **AC-1407.1:** `_count_comments('a: "x # y"') == 0` (einzeilig gequotet).
2. **AC-1407.2:** Block-Skalar: `roles:\n  dev: |  # why\n    x\n# real\n`
   ⇒ **2** — der Kopfzeilen-Kommentar `# why` **und** `# real` zählen, `x`
   nicht. Zusätzlich `roles:\n  dev: |\n    # fake\n# real\n` ⇒ 1
   (Body-`#` zählt nicht).
3. **AC-1407.3:** Mehrzeilig gequoteter Scalar: `a: "x\n# fake\ny"` ⇒ 0.
4. **AC-1407.4 (der eigentliche Fix):** Original mit echter Kommentarzeile
   **und** mehrzeiligem Wert mit `#`; nach `yaml.dump`-Fallback ohne Kommentar
   meldet `analyze_roundtrip(...).lossy` **`True`** und
   `assert_roundtrip_preserved` wirft. Gegenprobe: unveränderter Text ⇒
   `lossy is False` (`tests/test_ai_providers_roundtrip_847.py:114`).
5. **AC-1407.5:** `_count_comments` fällt bei ungültigem YAML auf den
   Zeilen-Scanner zurück und wirft nie; der `try` umschließt die ganze
   Iteration (Test mit einem Fragment, das einen `ScannerError` auslöst).
6. **AC-1407.6 (meta_optimizer-Invariante):** `pytest
   tests/test_meta_optimizer_applier.py` grün, insbesondere `:496-509`; ein
   neuer Fall mit einer `#`-Zeile **innerhalb** eines Block-Skalars im
   entfernten Hunk hält `roundtrip.lost_comments == expected_comment_loss`
   (`scripts/lib/meta_optimizer.py:1484-1486`) ein.
7. **AC-1407.7:** `apply_config_ops({"roles": None}, [set "roles.dev" "x"],
   REMOTE_WRITE_ALLOWLIST)` ⇒ `{"roles": {"dev": "x"}}`;
   `delete "roles.dev"` ⇒ `ValueError("path does not exist: roles.dev")`;
   `set` über einen String/Liste ⇒ `ValueError("path segment is not a
   mapping: …")`.
8. **AC-1407.8:** `tests/test_fleet_put_config.py` ist grün **mit** der
   Aufteilung aus dem Interface Contract; die echte
   Nicht-Mapping-Abdeckung wächst nicht (die zwei Fälle bleiben), und
   `test_traverse_non_mapping_raises_value_error` prüft `None` nicht mehr.
9. **AC-1407.9:** `pytest tests/test_fleet_protocol.py
   tests/test_fleet_put_config.py tests/test_fleet_put_config_handler.py
   tests/test_fleet_write_server.py tests/test_fleet_write.py
   tests/test_fleet_server.py tests/test_ai_providers_roundtrip_847.py
   tests/test_admin_server.py` grün; `test_ac45_*`
   (`tests/test_fleet_put_config_handler.py:372-435`) und
   `test_comment_loss_is_detected`
   (`tests/test_ai_providers_roundtrip_847.py:109`) unverändert grün.
10. **AC-1407.10:** Drei `write_gate_denied`-Tests für `put-config` (401/403
    `write_disabled`/403 `revoked`) prüfen je eine Audit-Zeile mit passendem
    `detail` und einen leeren Broker.
11. **AC-1407.11:** `docs/howto/fleet-server.md:894-896` und `:935` sowie
    `docs/api/fleet-api-reference.md` beschreiben die neue `null`-Semantik
    (set legt an, delete bleibt Fehler) und verweisen auf das nach D-2
    **empfohlene** R-16-Folgeissue (Formulierung: „the follow-up issue
    recommended in this spec's D-2" — es existiert noch keine Nummer;
    Review Minor-4).
12. **AC-1407.12:** `wc -l scripts/lib/fleet_protocol.py` == 350 (D-3: kein
    Split). Plan-verifiziert, kein Test — im Repo pinnt niemand diese Grenze
    (Review INFO-2).

## Entscheidungen (vertagte Punkte)

**D-2 (Punkt 4, TOCTOU R-16) — vertagt.**
Das Fenster liegt zwischen `base_sha256`-Prüfung
(`scripts/admin-server.py:7247-7249`) und `config_manager.write` (`:7264`).
Eine echte Behebung braucht eine Sperre über **beide** Schreibpfade; die
Admin-UI-Schreibpfade sind bewusst nicht gegated (D11, dokumentiert als
akzeptiertes Risiko in `scripts/lib/fleet_client.py:63-67`). Eine bloße
Hash-Nachprüfung verkleinert das Fenster, beseitigt es nicht — sie würde das
Risiko als „behoben" etikettieren, ohne es zu sein. Das ist eine
Nutzerentscheidung (D11 anfassen oder Risiko fortschreiben).
**Empfehlung:** eigenes Issue „Resolve R-16: ein Schreib-Lock für Admin-UI und
Fleet" mit `O_EXCL`-Lockfile in `.meta-viz/` als Alternative zu D11.

**D-3 (Punkt 5, `fleet_protocol.py` = 350 Zeilen) — vertagt.**
Die Grenze ist Spezifikation: `docs/specs/2026-10-23-fleet-server-spec.md:219`
legt `fleet_protocol.py ≤ 350 Z. (Ist-Stand 350 Z.)` fest und schließt mit
„`fleet_protocol.py` (0 Zeilen Reserve) und `redaction.py` bleiben
unverändert" — die Rev.-1.6/1.7-Anhebungen galten `fleet_client.py` (→ 900) und
`fleet-server.py` (→ 1500), **nicht** diesem Modul (Review-Faktenfehler
korrigiert). Die Spec hält die Grenze hier also bewusst, statt sie anzuheben.

Ein Split ist trotzdem nicht kostenlos: `:217` verlangt für jedes Extra-Modul
„< 100 Zeilen mit genau einem Konsumenten". Der einzige Kandidat erfüllt das
fast: `AuditLog` (`:275-350`, 76 Zeilen) → `fleet_audit.py`, konsumiert von
`scripts/lib/fleet_client.py:263-267` und `scripts/fleet-server.py:44,143,438,1057,1197`.
Trotzdem **nicht in diesem PR**: der Issue-Punkt verlangt „split before the next
feature change", und dieser PR ändert `fleet_protocol.py` nicht. Ein Split ohne
Anlass verschiebt 76 Zeilen Security-Code ohne Testgewinn.
**Empfehlung:** eigenes Issue „Split `AuditLog` out of `fleet_protocol.py`",
ausgeführt beim **nächsten** Feature, das das Modul anfasst — dann mit
Zeilenreserve als messbarem Ziel.

## Offene Fragen + Risiken

**Q1 — Zählt `#` am Zeilenanfang im Block-Skalar-Body als Kommentar?**
Nein: Scalar-Inhalt ist Inhalt. Ein geänderter Block-Skalar ist eine
Inhaltsänderung und wird nicht als Kommentarverlust gemeldet. Der
**Kopfzeilen**-Kommentar zählt dagegen (AC-1407.2,
`tests/test_meta_optimizer_applier.py:502`).

**Q2 — Ist der Span-Ansatz tragfähig?**
Ja, quelltext-verifiziert für PyYAML 6.0.3 (Review: `scanner.py:985`,
`:1049-1050`, `:1146`, `:1154-1156`, `scan_block_scalar_breaks:1121-1132`).
Die **erste** Plan-Task muss die End-Semantik gegen drei Fixtures
verifizieren (einzeilig, Block, mehrzeilig) **bevor** der Zähler ersetzt wird.

**Q3 — Soll `_count_comments` für Fragmente weiter funktionieren?**
Ja (`meta_optimizer:1468`). Der Fallback ist Pflicht; AC-1407.5 und -6 pinnen
beide Seiten.

**R1 — `_count_comments` ist privat mit zwei externen Aufrufern.**
`scripts/lib/meta_optimizer.py:97` importiert sie namentlich. Name und Signatur
bleiben; `tests/test_meta_optimizer_applier.py:501` deckt den Fragment-Pfad.

**R2 — Strengere Erkennung erzeugt neue `comments_lost`-Ablehnungen.** Gewollt.
Minderung: der Segment-Patch läuft vorher (`scripts/admin-server.py:1600-1613`),
patchbare Dateien bleiben schreibbar.

**R3 — `null`-Section anlegen kann Struktur erzeugen, die der Aufrufer nicht
wollte.** Semantisch genau das gewünschte `set`; Pfad-Tippfehler bleiben durch
die Allowlist abgefangen (`scripts/lib/fleet_client.py:728-730`, `:775-776`).

**R4 — Bestandstest wird geändert.** `test_traverse_non_mapping_raises_value_error`
verliert den `None`-Fall. Das ist eine bewusste Semantikänderung, kein
Testaufweichen: die echten Nicht-Mapping-Fälle bleiben, und zwei neue Tests
decken die neue Semantik ab (AC-1407.8).

**R5 — Test-Platzierung.** `write_gate_denied` gehört auf die Server-Seite
(`tests/test_fleet_write_server.py`, `scripts/fleet-server.py:1340-1358`);
`apply_config_ops`-Fälle nach `tests/test_fleet_put_config.py` (Unit-only,
`:5`).

## Trace-Anker

- `spec-id: SPEC-fleet-f2-followups-2026-12-06`
- Issue #1407. Verwandt: `docs/specs/2026-10-23-fleet-server-spec.md`
  (Rev. 1.7, `:217`, `:219`, `:709`),
  `docs/reviews/2026-11-30-fleet-f2-threat-model-review.md`,
  `docs/plans/2026-10-23-fleet-server-f2-plan.md`.
- Plan muss `**Spec:** docs/specs/2026-12-06-fleet-f2-followups-spec.md` und
  diesen `spec-id` referenzieren.

## Quellen (am HEAD `2c595183` gelesen)

- `scripts/lib/yaml_roundtrip.py:1-38`, `:41-46`, `:49-82` (`lossy` `:60-67`),
  `:85-116` (`:91-93` Zeilen-Scanner-Hinweis, `:112-113`),
  `:119-161`, `:164-181` (`:166-167` Aufrufe **vor** `:168`), `:184-221`.
- `scripts/lib/meta_optimizer.py:97`, `:1468`, `:1484-1486`.
- `scripts/admin-server.py:1535-1550`, `:1590-1624` (`:1612-1613`), `:7224-7275`
  (`:7247-7249`, `:7254`, `:7255-7256`, `:7264`).
- `scripts/lib/fleet_client.py:63-67`, `:76-83`, `:728-730`, `:732-763`,
  `:765-796` (`:772`, `:775-776`, `:779-787`).
- `scripts/fleet-server.py:716-732` (`:724-727`), `:1325-1373`
  (`:1340-1342`, `:1349-1351`, `:1356-1358`), `:44`, `:143`, `:438`, `:1057`,
  `:1197`.
- `scripts/lib/fleet_protocol.py:136-150`, `:264-273`, `:275-350` (Dateiende
  350 Zeilen).
- `tests/test_fleet_put_config.py:5`, `:171-263` (`:196-202`,
  `:204-211`, `:236`).
- `tests/test_fleet_put_config_handler.py:372-435`, `:460-468`.
- `tests/test_fleet_write_server.py:520-561`, `:539-561` (`:543-545`, `:556`),
  `:387`.
- `tests/test_fleet_write.py:302-319`.
- `tests/test_fleet_server.py:1361-1379` (`:1373-1379`).
- `tests/test_ai_providers_roundtrip_847.py:109-157` (`:114`).
- `tests/test_meta_optimizer_applier.py:496-509` (`:501-503`,
  „the inline comment and the block-scalar heading count").
- `tests/test_yaml_loader_parity.py:253-255` (Allowlist für
  `lib/yaml_roundtrip.py`).
- `docs/howto/fleet-server.md:890-897` (`:894-896`), `:935`.
- `docs/specs/2026-10-23-fleet-server-spec.md:217`, `:219`, `:709`.
- PyYAML 6.0.3 (quelltext-verifiziert, Review-Runde 1):
  `yaml/__init__.py:29-38` (`scan` ist Generator),
  `yaml/scanner.py:778-780` (Kommentar-Skip), `:985`, `:1049-1050`, `:1092-1104`
  (Ignored-Line), `:1121-1132` (`scan_block_scalar_breaks`), `:1146`,
  `:1154-1156`; `yaml/tokens.py` ohne `CommentToken`.
