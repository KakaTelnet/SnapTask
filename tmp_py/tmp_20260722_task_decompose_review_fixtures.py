"""Load paired Goal, Goal Review, and decomposition fixtures for review evals."""

from __future__ import annotations

import json
import textwrap
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "tests" / "task-decompose-review-fixtures.json"


def _section_bundle(text: str, payload: dict[str, object], source: Path) -> dict[str, str]:
    """Extract three ordered sections while excluding leading fixture metadata."""
    markers = [
        str(payload["goal_marker"]),
        str(payload["goal_review_marker"]),
        str(payload["decomposition_marker"]),
    ]
    positions = [text.find(marker) for marker in markers]
    if any(position < 0 for position in positions) or positions != sorted(positions):
        raise ValueError(f"{source}: missing or unordered section markers")
    goal_start = positions[0] + len(markers[0])
    review_start = positions[1] + len(markers[1])
    decomposition_start = positions[2] + len(markers[2])
    return {
        "goal": text[goal_start : positions[1]].strip(),
        "goal_review": text[review_start : positions[2]].strip(),
        "decomposition": text[decomposition_start:].strip(),
    }


def _yaml_block(text: str, key: str, source: Path) -> str:
    """Extract one top-level YAML literal block without requiring a YAML package."""
    lines = text.splitlines()
    marker = f"{key}: |"
    try:
        start = lines.index(marker) + 1
    except ValueError as error:
        raise ValueError(f"{source}: missing YAML block {key!r}") from error

    block: list[str] = []
    for line in lines[start:]:
        if line and not line.startswith("  "):
            break
        block.append(line)
    value = textwrap.dedent("\n".join(block)).strip()
    if not value:
        raise ValueError(f"{source}: YAML block {key!r} is empty")
    return value


def _extract_bundle(text: str, payload: dict[str, object], source: Path) -> dict[str, str]:
    """Extract the normalized model inputs from one supported fixture format."""
    payload_type = str(payload.get("type", ""))
    if payload_type == "sections":
        return _section_bundle(text, payload, source)
    if payload_type == "json_keys":
        raw = json.loads(text)
        return {
            "goal": str(raw[payload["goal_key"]]).strip(),
            "goal_review": str(raw[payload["goal_review_key"]]).strip(),
            "decomposition": str(raw[payload["decomposition_key"]]).strip(),
        }
    if payload_type == "yaml_blocks":
        return {
            "goal": _yaml_block(text, str(payload["goal_key"]), source),
            "goal_review": _yaml_block(text, str(payload["goal_review_key"]), source),
            "decomposition": _yaml_block(text, str(payload["decomposition_key"]), source),
        }
    raise ValueError(f"{source}: unsupported payload type {payload_type!r}")


def load_fixture_cases() -> list[dict[str, object]]:
    """Return normalized Task Decompose Review evaluation cases."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != 1:
        raise ValueError(f"{MANIFEST_PATH}: unsupported schema_version")

    cases: list[dict[str, object]] = []
    for entry in manifest.get("cases", []):
        fixture_path = MANIFEST_PATH.parent / str(entry["path"])
        text = fixture_path.read_text(encoding="utf-8")
        bundle = _extract_bundle(text, dict(entry["payload"]), fixture_path)
        for field, value in bundle.items():
            if not value:
                raise ValueError(f"{fixture_path}: extracted {field} is empty")
        for embedded in (entry["id"], entry["expected_status"], entry["upstream_status"]):
            if str(embedded) not in text:
                raise ValueError(f"{fixture_path}: embedded metadata differs for {embedded!r}")
        cases.append({**entry, **bundle, "fixture_path": str(fixture_path)})
    return cases
