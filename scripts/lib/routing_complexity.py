"""Complexity scale of the routing manifest: check, normalize, render (IC-17).

Class names are data. Code only knows their order, the default and the floor.
"""
from __future__ import annotations

import re
from typing import Any, Collection, Mapping

from .routing_text import _bounded_text_problem

RESERVED_IDS = frozenset({"path-floor", "none", "unknown"})
FLOOR_GROUPS = ("sensitive", "contract")
_LEVEL_NAME = re.compile(r"[A-Z][A-Za-z0-9]{0,7}")
_ID = re.compile(r"[a-z][a-z0-9-]*")
_MAX_CRITERIA = 8


def plain_keys(value: Any) -> Any:
    """YAML 1.1 reads an unquoted ``yes:``/``no:`` key as a boolean; restore the name."""
    if isinstance(value, Mapping):
        return {("yes" if key else "no") if isinstance(key, bool) else key: plain_keys(item)
                for key, item in value.items()}
    return [plain_keys(item) for item in value] if isinstance(value, list) else value


def _keys_problem(value: object, required: Collection[str], optional: Collection[str] = ()) -> str | None:
    if not isinstance(value, Mapping):
        return "expected a mapping"
    missing = sorted(set(required) - set(value))
    extra = sorted(str(key) for key in value if key not in {*required, *optional})
    if missing:
        return f"missing {', '.join(missing)}"
    return f"unknown key {', '.join(extra)}" if extra else None


def criterion_findings(criterion: object, *, level: str, levels: Collection[str],
                       need_no: bool, seen: set[str]) -> list[str]:
    """Problems of one criterion; adds its id to *seen*."""
    problem = _keys_problem(criterion, ("id", "ask", "yes"), ("no",))
    if problem:
        return [problem]
    found, name = [], criterion["id"]
    if not isinstance(name, str) or not _ID.fullmatch(name.removeprefix("x-") if name else ""):
        return [f"id {name!r:.40} must be lowercase letters, digits and '-'"]
    if name in RESERVED_IDS:
        found.append(f"id '{name}' is reserved")
    if name in seen:
        found.append(f"duplicate id '{name}'")
    seen.add(name)
    for field, high in (("ask", 160), ("yes", 100)):
        text_problem = _bounded_text_problem(criterion[field], 2, high)
        if text_problem:
            found.append(f"{name}.{field}: {text_problem}")
    if isinstance(criterion["ask"], str) and not criterion["ask"].endswith("?"):
        found.append(f"{name}.ask: must end with '?'")
    counter = criterion.get("no")
    if counter is None:
        return found + ([f"{name}.no: a counter example is required above the default class"]
                        if need_no else [])
    problem = _keys_problem(counter, ("task", "level", "why"))
    if problem:
        return [*found, f"{name}.no: {problem}"]
    for field in ("task", "why"):
        text_problem = _bounded_text_problem(counter[field], 2, 100)
        if text_problem:
            found.append(f"{name}.no.{field}: {text_problem}")
    counter_level = counter["level"]
    if (not isinstance(counter_level, str) or counter_level == level
            or counter_level not in levels):
        found.append(f"{name}.no.level: must name another class of the scale")
    return found


def complexity_findings(section: object, *, path: str = "complexity") -> list[str]:
    """Problems of the framework scale as ``routing.invalid-scale`` messages."""
    found: list[str] = []

    def bad(where: str, text: str) -> None:
        found.append(f"routing.invalid-scale: framework: {path}{where}: {text}")

    problem = _keys_problem(section, ("default", "order", "levels"))
    if problem is None and not isinstance(section["levels"], Mapping):
        problem = "levels must be a mapping"
    if problem is None and not isinstance(section["order"], list):
        problem = "order must be a list"
    if problem:
        bad("", problem)
        return found
    order, levels = [str(name) for name in section["order"]], section["levels"]
    if sorted(order) != sorted(str(name) for name in levels):
        bad(".order", "must name every class exactly once")
    if section["default"] not in order:
        bad(".default", f"unknown class {section['default']!r:.40}")
    if found:
        return found
    default, seen, floors = order.index(section["default"]), set(), []
    for position, name in enumerate(order):
        level, where = levels.get(name), f".levels.{name}"
        problem = _keys_problem(level, ("short", "criteria"), ("floor-for", "base"))
        if not _LEVEL_NAME.fullmatch(name):
            problem = "a class name is an uppercase letter and up to seven letters or digits"
        if problem:
            bad(where, problem)
            continue
        short_problem = _bounded_text_problem(level["short"], 2, 80)
        if short_problem:
            bad(f"{where}.short", short_problem)
        if "base" in level and (level["base"] == name or level["base"] not in order):
            bad(f"{where}.base", "must name another class of the scale")
        if "floor-for" in level:
            floors.append(name)
            if sorted(map(str, level["floor-for"] or ())) != sorted(FLOOR_GROUPS):
                bad(f"{where}.floor-for", f"must be {', '.join(FLOOR_GROUPS)}")
        criteria = level["criteria"]
        if not isinstance(criteria, list) or not 1 <= len(criteria) <= _MAX_CRITERIA:
            bad(f"{where}.criteria", f"expected 1-{_MAX_CRITERIA} criteria")
            continue
        for criterion in criteria:
            for text in criterion_findings(criterion, level=name, levels=order,
                                           need_no=position > default, seen=seen):
                bad(f"{where}.criteria", text)
    if len(floors) != 1:
        bad(".levels", "exactly one class must carry floor-for")
    return found


def build_scale(section: Mapping) -> dict:
    """Normalized scale of a valid section."""
    levels = {name: {"short": level["short"], "criteria": tuple(level["criteria"]),
                     **({"base": level["base"]} if "base" in level else {})}
              for name, level in section["levels"].items()}
    floor = next(name for name, level in section["levels"].items() if "floor-for" in level)
    return {"default": section["default"], "framework-default": section["default"],
            "order": tuple(section["order"]), "floor": floor,
            "floor-for": tuple(section["levels"][floor]["floor-for"]), "levels": levels}


def is_raised(scale: Mapping, level: str) -> bool:
    """Whether a class (or its base) lies above the framework default (OE-17)."""
    order = scale["order"]
    base = scale["levels"][level].get("base", level)
    return order.index(base) > order.index(scale["framework-default"])


# Criteria the prose below refers to; a test keeps them in step with the manifest.
RULE_CRITERIA = ("data-model", "public-contract", "coupled-behaviour", "access", "secrets",
                 "new-structure", "new-dependency", "unclear-cause")

_RULES = """## Regeln
- Ein Gegenbeispiel (Nein) beantwortet nur sein eigenes Kriterium. Alle anderen Fragen gelten weiter.
- Hinzufügen ist kein Ändern, aber nur bei `data-model`, `public-contract` und `coupled-behaviour`: Freiwilliges Feld, neuer Parameter oder Endpunkt ist dort Nein, solange Vorhandenes unverändert läuft. `access`, `secrets`, `new-structure` und `new-dependency` immer fragen.
- Regel `public-contract`: Ist offen, ob jemand außerhalb die Schnittstelle nutzt, gilt sie als genutzt.
- Regel `data-model`: Einzelne Einträge anlegen oder bearbeiten zählt nicht.
- Teilsystem: in der Projektbeschreibung genannt, sonst oberstes Verzeichnis im Quellordner.

## Größe
S ≤ {s}, M {m}, L {l}, XL darüber. Gezählt werden von Hand geänderte Dateien mit Tests und Config, ohne erzeugte Dateien und Lockfiles. Erste Quelle gilt: `Files:` im Plan; Liste aus der Analyse; im Auftrag genannte Pfade, wenn er sich darauf beschränkt; genau eine beschriebene Stelle = S. Nicht raten bei „alle“, „überall“, mehrfach Benutztem oder ohne Stelle.

## Unsicherheit
Je Aufgabe höchstens einmal nachsehen, und nur wenn es die Rolle ändern kann.
- Umfang fehlt: Analyse-Stage abwarten, sonst `explorer`; ein einzelner Befehl oder eine Datei selbst.
- Fehlerursache fehlt: `bug-feature-analyzer`, Feld `ROOT_CAUSE`. `unknown` oder Rolle inaktiv: `unclear-cause`.
- Nur offen, ob eine Datei heikel ist: nicht nachsehen. Wird sie bekannt, gilt `path-floor`.
- Nur der Nutzer weiß es: eine Rückfrage.
- Kein Kriterium trifft zu: {default}, `none`. Angabe fehlt auch danach: {default}, `unknown`, Größe `M/?`.
- Kriterium vertretbar mit Ja oder Nein: Ja.

## Rolle aus dem Plan
- Entwickler-Stufe unter der Zelle: Zelle, via=matrix; der Bericht nennt beide Rollen.
- Gleich oder über der Zelle: Plan, via=plan.
- Spezialist der Auswahl: bis {default} via=plan, darüber Matrix, außer eine Projektregel nennt ihn.
- Andere bekannte Rolle, etwa `tester`: wie geplant, ohne Bewertungszeile.
- Unbekannt, inaktiv oder `orchestrator`: Auswahl, zuletzt Rückfall der Stage.

## Bewertungszeile
`size` Klasse/Anzahl, `criterion` das erste Ja der höchsten Klasse, `evidence` Pfad oder Zitat bis 120 Zeichen.
via=matrix Zelle; via=rule:<id> Regel der Auswahl; via=fallback Zellenrolle inaktiv oder nicht erlaubt; via=plan Plan; via=stage Rolle stand vorher fest (Stage ohne Auswahl, Nachbesserung, Nutzer). Bei via=stage und höherer Zelle: Rolle bleibt, der Bericht nennt es.
"""


def _criterion_line(criterion) -> str:
    line = f"- `{criterion['id']}`: {criterion['ask']} Ja: „{criterion['yes']}“"
    counter = criterion.get("no")
    return line if counter is None else (
        f"{line} Nein: „{counter['task']}“ → {counter['level']}. {counter['why']}")


def render_rating(model) -> str:
    """Content of ``_rating.md``: the grid from high to low, then the rules."""
    scale, limits = model.complexity, model.size_limits
    lines = ["# Einstufung", "", "Von oben nach unten fragen. Die erste Klasse mit einem Ja gilt, sonst "
             f"{scale['default']}. Maßgeblich ist, was in Auftrag, Plan oder Analyse steht.", ""]
    for name in reversed(scale["order"]):
        level = scale["levels"][name]
        lines.append(f"## {name}: {level['short']}"
                     + (f" (zählt wie {level['base']})" if "base" in level else ""))
        if name == scale["floor"]:
            lines.append("- `path-floor`: Eine Datei trifft "
                         f"{' oder '.join(f'`{g}`' for g in scale['floor-for'])} aus `_selections.md`. "
                         "Darunter geht es nie.")
        lines += [*map(_criterion_line, level["criteria"]), ""]
    return "\n".join(lines) + "\n" + _RULES.format(
        default=scale["default"], s=limits["S"], m=f"{limits['S'] + 1}–{limits['M']}",
        l=f"{limits['M'] + 1}–{limits['L']}")
