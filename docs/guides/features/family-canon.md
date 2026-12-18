# Familien-Kanon als Inhaltskanal (`family:`)

> [ADR 0012](../../adr/0012-family-content-channel.md) ·
> [Spec](../../specs/2026-12-17-family-layer-877-spec.md) ·
> [Plan](../../plans/2026-12-17-family-layer-877-plan.md)

Ein Familien-Kanon bündelt bindende Inhalte einer Produktfamilie — Entity-Namen,
Attribute, Units, Options — in einem eigenen Git-Repo. Das Mitgliedsrepo bindet ihn
**opt-in** als gepinnten Checkout ein. Die Familie ist eine **Quelle** im bestehenden
Rules-/Content-Kanal, **keine Layer-Stufe**: Die Prioritätstabelle
`0-external < 1-generic < 2-platform < 3-project` bleibt unverändert, `2-platform`
gewinnt bei Rollen immer, und ohne `family:`-Key bleibt jede Ausgabe byte-identisch.

## Inhaltsklassen und Kanon-Layout

Das Kanon-Repo hat genau diese Struktur:

```
<canon>/
  family.yaml            ← Roster: Familie, Canon-Referenz, Mitglieder
  rules/
    *.md                 ← Familien-Rules (auto-geladen im Agenten-Kontext)
  snippets/
    *.md                 ← Doku-/Snippet-Fragmente (nur explizit referenziert)
  contracts/
    *.json | *.yaml      ← Vertrags-Daten (normalisiert materialisiert)
```

Klassifikationsregel: Die Klasse ergibt sich **ausschließlich** aus dem
Kanon-Verzeichnis (`rules/`, `snippets/`, `contracts/`). Dateien außerhalb dieser
Allowlist werden ignoriert und als `family.unknown-file` (WARN) gemeldet.

`family.yaml` beschreibt den Kanon und seine Mitglieder:

```yaml
family: ha-gauge
canon: https://github.com/org/ha-gauge-canon
members:
  - ha-go-gauge
  - ha-command-gauge
```

- `family` muss dem deklarierten `slug` entsprechen; `canon` (optional) muss der
  deklarierten Canon-Referenz entsprechen — sonst `family.identity-mismatch` (ERROR).
- Ein Mitglied, das nicht im Roster steht, ist erlaubt, erzeugt aber
  `family.roster-mismatch` (WARN) mit beiden Werten (Forks/Test-Mitglieder).
- Fehlt `family.yaml`, gibt es `family.roster-missing` (WARN).

## Mitglieds-Config (`family:`)

Deklaration in `.meta-config/project.yaml` des Mitgliedsrepos:

```yaml
family:
  slug: ha-gauge
  canon: https://github.com/org/ha-gauge-canon
  member: ha-go-gauge
  checkout: external/ha-gauge-canon
  pinned_commit: "<40-hex commit SHA>"
  classes: [rules, snippets, contracts]
```

| Schlüssel | Pflicht | Bedeutung |
|---|---|---|
| `slug` | ja | Familien-ID, `^[a-z][a-z0-9-]*$`, Präfix für Rules (`<slug>-<file>`). |
| `canon` | ja | Kanon-Repo-Referenz (normalisiert: Trailing `/` und `.git` ignoriert). |
| `member` | nein | Mitgliedsname für den Roster-Abgleich; Default `project.name`. |
| `checkout` | nein | Relativer Pfad **innerhalb** des Mitgliedsrepos; Default `external/<slug>-canon`. Absolute Pfade, `..` und Symlink-Escapes sind ERROR (`family.checkout-invalid`). |
| `pinned_commit` | ja | Voller 40-Hex-Commit-SHA des Kanon-Checkouts; Formatfehler = `family.pin-not-a-commit`. |
| `classes` | nein | Aktivierte Inhaltsklassen aus `rules`, `snippets`, `contracts`; Default alle drei. |

### Checkout bereitstellen

Der Kanon wird als Submodul oder gepinnter Clone unterhalb des Mitgliedsrepos
erwartet. Das Framework klont nie automatisch und greift zur Sync-Zeit nicht aufs
Netz zu:

```bash
git submodule update --init external/ha-gauge-canon
```

Fehlt das Checkout-Verzeichnis: `family.checkout-missing` (ERROR) mit dem
`git submodule update --init`-Hinweis. Zeigt der Checkout-HEAD nicht auf
`pinned_commit`: `family.pin-mismatch` (ERROR) mit Soll/Ist und
`git -C <checkout> checkout <pin>`.

## Zielrouten und Provenance

| Klasse | Ziel | Provenance |
|---|---|---|
| Rules | bestehender Rules-Kanal (Provider-Writer), Output-Name `<slug>-<file>` | Frontmatter `family-source: "<family>@<canon>@<commit>"` + Kopfzeile `> Family-Source: <family>@<canon>@<commit>` |
| Snippets | dynamische Variable `{{FAMILY_<STEM>_BLOCK}}` (z. B. `entity-naming.md` → `FAMILY_ENTITY_NAMING_BLOCK`) + `{{FAMILY_SOURCE}}` | Kopfzeile im Block; Templates/Extensions können `family-source: "{{FAMILY_SOURCE}}"` setzen |
| Contracts | `.meta-config/family/<slug>-<name>.json` + Sidecar `.meta-config/family/<slug>-<name>.meta.yaml`, Managed-Index `.meta-config/family/.agent-meta-managed` | Sidecar: `family-source`, `family`, `canon`, `pin`, `source`, `sha256` |

**Provenance-Format:** `family@canon@commit` — konkret
`<family>@<canon>@<commit>`, wobei `canon` die normalisierte Referenz und `commit`
der volle gepinnte SHA ist.

- **Rules:** Der Source-Slot wird nach `3-project` angehängt. Ein
  Namenskonflikt mit einer Framework-/Projekt-Rule ist `family.rule-collision`
  (ERROR); der Familien-Eintrag wird deterministisch übersprungen, die bestehende
  Quelle bleibt. Kein Überschreiben.
- **Snippets:** Keine Auto-Injektion in Framework-Templates. Nur Templates oder
  Projekt-Extensions (`.claude/3-project/*-ext.md`), die `{{FAMILY_<STEM>_BLOCK}}`
  explizit referenzieren, erhalten den Inhalt. Ein unbekannter Name ist
  `family.unknown-snippet-variable` (ERROR); ein nicht referenzierter Kanon-Snippet
  ist `family.snippet-unused` (INFO).
- **Contracts:** Quellen sind JSON oder YAML; sie müssen ein Mapping ergeben und
  werden deterministisch als JSON materialisiert. Kein Auto-Load in
  Agenten-Kontext. Nicht parsebare Dateien sind `family.contract-invalid` (ERROR).
- **Managed-Block `v=`:** bleibt unverändert der Body-Hash. Der Pin ist kein
  Hash-Input; die Provenance steht in Frontmatter/Kopfzeile (bzw. Sidecar).

## Pin-Bump-PR-Ablauf

Versionierung läuft über **Tags im Kanon und Commit-Pin im Mitglied**. Updates werden
als **Pin-Bump-PR** je Mitglied eingebracht — **kein Auto-Merge**:

1. **Kanon-Owner:** Inhalts-PR reviewen, mergen und einen Tag setzen (`v1.2.0`).
2. **Mitglied:** Branch anlegen, `pinned_commit` auf den Tag-Commit setzen und den
   Checkout-Submodul-Pointer nachziehen.
3. **Mitglied/CI:** `python3 scripts/sync.py --check` und
   `python3 scripts/sync.py --validate` laufen lassen; beide müssen grün sein.
4. **Mitglied:** PR reviewen und manuell mergen (kein Auto-Merge; Renovate/Dependabot
   darf den Pin-Bump-PR öffnen).
5. **Sync:** rendert Rules/Snippets/Contracts neu mit der neuen
   `family@canon@commit`-Provenance.

Für den Pin allein gilt: Ein abweichender Checkout-HEAD wird sofort als
`family.pin-mismatch` (ERROR) abgewiesen; stilles Weitertracken eines Branches ist
nicht möglich.

## Prüfen: `--check` und `--validate`

- **`python3 scripts/sync.py --check`:** Dry-Run/Drift-Prüfung.
  - Vergleicht gerenderte Rules/Snippets über die bestehenden Writer-Drifts.
  - Jede fehlende oder abweichende Materialisierung unter `.meta-config/family/`
    (inkl. Sidecars) ist Drift ⇒ Exit 1; ein Stale-Cleanup managed Dateien zählt
    ebenfalls als Drift.
  - Fehlender Checkout, Pin-Mismatch oder Pfad-Escape brechen bereits in der
    Config-Validierung mit Exit 1 ab.
  - Zwei Syncs mit identischem Pin und identischer agent-meta-Version sind
    byte-identisch (Idempotenz, kein mtime-Vergleich).
- **`python3 scripts/sync.py --validate`:** Konsistenz-/Vertragsprüfung.
  - Meldet stabile Family-Findings mit Datei/Deklaration:
    `family.invalid-config`, `family.checkout-invalid`, `family.checkout-missing`,
    `family.pin-not-a-commit`, `family.pin-mismatch`, `family.roster-missing`,
    `family.roster-invalid`, `family.roster-mismatch`, `family.identity-mismatch`,
    `family.rule-collision`, `family.unknown-file`, `family.contract-invalid`,
    `family.unknown-snippet-variable`, `family.provenance-missing`,
    `family.snippet-unused`.
  - ERROR-Findings erhöhen den Exit-Code auf 1; WARN/INFO lassen Exit 0.
  - Im Report erscheinen die betroffene Datei bzw. die `family:`-Deklaration.

## Rollback per Key

Der Kanal ist opt-in und lässt sich ohne Datenverlust zurückrollen:

- **Gesamt-Rollback:** `family:`-Block aus `.meta-config/project.yaml` entfernen und
  syncen. Der Managed-Index entfernt die zuvor verwalteten
  `.meta-config/family/*`-Dateien (inkl. Sidecars); gerenderte Familien-Rules und
  Snippets verschwinden; das Verhalten ist wieder byte-identisch zu ohne Key.
- **Klassen-Rollback:** Klasse aus `classes` streichen (z. B. nur `[rules]`), syncen.
  Nicht mehr aktivierte Klassen werden nicht mehr gerendert/entfernt.
- **Datei-Rollback:** Datei im Kanon entfernen, neuen Pin per PR setzen und syncen;
  nur deren Artefakt und Sidecar werden entfernt. Fremde Dateien unter
  `.meta-config/family/` bleiben unberührt (WARN, kein Delete).
- **Pin-Rollback:** `pinned_commit` per PR auf einen früheren Tag-Commit setzen.

## Trust-Boundary und technische Gates

**Es gibt kein `approved`-Zentralgate** wie bei External Skills: Der Meta-Maintainer
kann beliebige Familien nicht zentral prüfen. Die Vertrauenserklärung ist das
**Opt-in durch das Mitglied** (`family:` in `.meta-config/project.yaml`); Review und
Tags liegen beim **Kanon-Owner** (PR-Review im Kanon-Repo, Pin-Bump-PR im Mitglied).

Technische Gates im Framework (Convention boundary, keine Security boundary):

| Gate | Wirkung |
|---|---|
| Containment | `checkout` relativ, ohne `..`, aufgelöst unter der Projektwurzel; Symlink-Escape fail-closed (`family.checkout-invalid`) |
| Pin == Checkout | Fehlendes Checkout (`family.checkout-missing`) und HEAD ≠ Pin (`family.pin-mismatch`) sind ERROR; genau ein `git rev-parse HEAD`, Timeout ≤ 5 s, kein Netz, kein Auto-Clone |
| Klassen-Allowlist | Nur `rules/`, `snippets/`, `contracts/`; alles andere ignoriert + `family.unknown-file` WARN |
| Präfix-Namespace | Rules-Output `<slug>-<file>`; Kollision = `family.rule-collision` ERROR, kein Overwrite; `2-platform` gewinnt immer |
| Roster | `family.yaml`-Identität (Slug/Canon) = ERROR bei Konflikt; Mitglied-Mismatch = WARN |
| Provenance | Jedes gerenderte Familien-Artefakt trägt `family-source`/Kopfzeile bzw. Sidecar; fehlend = `family.provenance-missing` ERROR |
| Ausschluss | **Keine Familien-Rollen**, **keine `hooks/`**, **keine `commands/`**; Familien-Inhalte werden nicht aus Kanon-Dateien als Rollen/Hooks/Commands gerendert |

**Restrisiko Supply-Chain (R12):** Familien-Rules landen auto-geladen im
Agenten-Kontext aller Mitgliedsrepos; ein manipulierter oder fehlerhafter Kanon
bleibt ein Prompt-Injection-/Supply-Chain-Vektor — genauso wie project-owned Rules.
Das Restrisiko ist bewusst akzeptiert; Minderung sind die obigen Gates, sichtbare
Provenance und der Verzicht auf Rollen/Hooks/Commands aus dem Kanon.
