"""Schema and uniqueness tests for config/review-rules/*.yaml (Issue #778, IC-7.2).

Validates every review-rules index against schemas/review-rules.schema.json
using a stdlib-only validator (no jsonschema import), pins global rule-ID
uniqueness, one ID prefix per file (matching `domain`), and the D2 grammar of
every `standard_ref` entry.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[1]
_RULES_DIR = _REPO_ROOT / "config" / "review-rules"
_SCHEMA_PATH = _REPO_ROOT / "schemas" / "review-rules.schema.json"

# domain value in the YAML -> ID prefix
DOMAIN_PREFIX: dict[str, str] = {
    "accessibility": "A11Y",
    "ai": "AI",
    "backend": "BE",
    "code": "CR",
    "concept": "CONCEPT",
    "database": "DB",
    "dependency": "DEP",
    "frontend": "FE",
    "security": "SEC",
    "ui": "UI",
}


def _rule_files() -> list[Path]:
    return sorted((_REPO_ROOT / "config" / "review-rules").glob("*.yaml"))


def _load_index(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - surfaced with the file name
        pytest.fail(f"{path.name}: YAML load failed: {exc}")
    if not isinstance(data, dict):
        pytest.fail(
            f"{path.name}: top level must be a mapping, got {type(data).__name__}"
        )
    return data


def _parse_reference_standards_entry():
    """Import the D2-grammar parser; an import error fails the test, never skips."""
    try:
        from lib.consistency.reference_standards import parse_reference_standards_entry
    except Exception as exc:  # noqa: BLE001 - explicit red instead of skip
        pytest.fail(
            "cannot import parse_reference_standards_entry from "
            f"lib.consistency.reference_standards: {exc}"
        )
    return parse_reference_standards_entry


def _validate(instance, schema: dict, where: str, errors: list[str]) -> None:
    """Minimal stdlib JSON-schema subset validator.

    Handles: type (object/array/string/boolean/integer), required, enum,
    pattern, minLength, items, additionalProperties.
    """
    expected = schema.get("type")
    if expected == "object":
        if not isinstance(instance, dict):
            errors.append(f"{where}: expected object, got {type(instance).__name__}")
            return
        properties = schema.get("properties", {})
        for field in schema.get("required", []):
            if field not in instance:
                errors.append(f"{where}: missing required field '{field}'")
        if schema.get("additionalProperties") is False:
            for field in instance:
                if field not in properties:
                    errors.append(f"{where}: unexpected field '{field}'")
        for field, value in instance.items():
            if field in properties:
                _validate(value, properties[field], f"{where}.{field}", errors)
        return
    if expected == "array":
        if not isinstance(instance, list):
            errors.append(f"{where}: expected array, got {type(instance).__name__}")
            return
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, item in enumerate(instance):
                _validate(item, item_schema, f"{where}[{index}]", errors)
        return
    if expected == "string":
        if not isinstance(instance, str):
            errors.append(f"{where}: expected string, got {type(instance).__name__}")
            return
        min_length = schema.get("minLength")
        if min_length is not None and len(instance) < min_length:
            errors.append(f"{where}: shorter than minLength {min_length}")
        pattern = schema.get("pattern")
        if pattern is not None and re.search(pattern, instance) is None:
            errors.append(f"{where}: {instance!r} does not match pattern {pattern!r}")
    elif expected == "boolean":
        if not isinstance(instance, bool):
            errors.append(f"{where}: expected boolean, got {type(instance).__name__}")
            return
    elif expected == "integer":
        if isinstance(instance, bool) or not isinstance(instance, int):
            errors.append(f"{where}: expected integer, got {type(instance).__name__}")
            return
        minimum = schema.get("minimum")
        if minimum is not None and instance < minimum:
            errors.append(f"{where}: {instance} is less than minimum {minimum}")
    enum = schema.get("enum")
    if enum is not None and instance not in enum:
        errors.append(f"{where}: {instance!r} not in {enum!r}")


def test_all_indexes_validate_against_schema():
    schema = json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))
    files = sorted((_REPO_ROOT / "config" / "review-rules").glob("*.yaml"))
    assert files, "no review-rules index files found"
    violations: list[str] = []
    for path in files:
        data = _load_index(path)
        errors: list[str] = []
        _validate(data, schema, path.stem, errors)
        if errors:
            violations.append(f"{path.name}: " + "; ".join(errors))
    assert not violations, "schema violations:\n" + "\n".join(violations)


def test_rule_ids_are_globally_unique():
    seen: dict[str, str] = {}
    duplicates: list[str] = []
    for path in _rule_files():
        data = _load_index(path)
        for rule in data.get("rules") or []:
            rule_id = rule.get("id") if isinstance(rule, dict) else None
            if not isinstance(rule_id, str) or not rule_id:
                pytest.fail(f"{path.name}: rule without string id: {rule!r}")
            if rule_id in seen:
                duplicates.append(f"{rule_id} in {seen[rule_id]} and {path.name}")
            else:
                seen[rule_id] = path.name
    assert not duplicates, "duplicate rule ids: " + "; ".join(duplicates)


def test_one_prefix_per_file():
    for path in _rule_files():
        data = _load_index(path)
        domain = data.get("domain")
        expected_prefix = DOMAIN_PREFIX.get(domain)
        assert expected_prefix, f"{path.name}: unknown domain {domain!r}"
        prefixes: set[str] = set()
        for rule in data.get("rules") or []:
            rule_id = rule.get("id") if isinstance(rule, dict) else None
            assert isinstance(rule_id, str) and "-" in rule_id, (
                f"{path.name}: malformed rule id {rule_id!r}"
            )
            prefixes.add(rule_id.rsplit("-", 1)[0])
        assert len(prefixes) == 1, (
            f"{path.name}: expected exactly one id prefix, got {sorted(prefixes)}"
        )
        assert prefixes == {expected_prefix}, (
            f"{path.name}: id prefix {sorted(prefixes)} does not match "
            f"domain {domain!r} (expected {expected_prefix})"
        )


def test_standard_ref_is_list_in_d2_grammar():
    parse_entry = _parse_reference_standards_entry()
    problems: list[str] = []
    for path in _rule_files():
        data = _load_index(path)
        for rule in data.get("rules") or []:
            rule_id = rule.get("id", "<no-id>") if isinstance(rule, dict) else "<no-id>"
            refs = rule.get("standard_ref") if isinstance(rule, dict) else None
            if not isinstance(refs, list):
                problems.append(
                    f"{path.name}:{rule_id}: standard_ref must be a list, "
                    f"got {type(refs).__name__}"
                )
                continue
            for entry in refs:
                if not isinstance(entry, str):
                    problems.append(
                        f"{path.name}:{rule_id}: standard_ref entry {entry!r} is not a string"
                    )
                elif parse_entry(entry) is None:
                    problems.append(
                        f"{path.name}:{rule_id}: standard_ref entry {entry!r} "
                        "does not match D2 grammar <STANDARD>[@<version>][#<section>]"
                    )
    assert not problems, "standard_ref problems:\n" + "\n".join(problems)
