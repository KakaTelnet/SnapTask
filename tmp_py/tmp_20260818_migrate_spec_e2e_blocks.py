"""Migrate spec-e2e fixtures from z-prefixed keys to an ordered block array.

The harness joined `architecture_decisions` with every `architecture_decisions_*`
key in `sorted()` order, so each new supplement had to be named with one more
leading `z` to land at the end. That produced 30 keys ending in
`architecture_decisions_zzzzzzzzzzzzzzzzzzzzzzzzzzzzz_...`.

An ordered JSON array carries the same content with the same order and no naming
hack. This script rewrites the fixture and asserts the joined payload the Maker
receives is byte-identical before and after.

Run: ./venv/bin/python3 tmp_py/tmp_20260818_migrate_spec_e2e_blocks.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "spec-e2e-cases.json"


def legacy_join(case: dict) -> str:
    """Reproduce the original joining rule exactly."""
    parts = [str(case["architecture_decisions"])]
    keys = sorted(k for k in case if k.startswith("architecture_decisions_"))
    parts.extend(str(case[k]).strip() for k in keys if str(case[k]).strip())
    return "\n\n".join(parts)


def main() -> int:
    """Rewrite the fixture, preserving the joined payload byte for byte."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    migrated = 0

    for case in payload["cases"]:
        if "architecture_decision_blocks" in case:
            print(f"SKIP {case['id']}: already migrated")
            continue

        before = legacy_join(case)
        keys = sorted(k for k in case if k.startswith("architecture_decisions_"))
        blocks = [str(case["architecture_decisions"])]
        blocks.extend(str(case[k]).strip() for k in keys if str(case[k]).strip())

        for key in [*keys, "architecture_decisions"]:
            del case[key]
        case["architecture_decision_blocks"] = blocks

        after = "\n\n".join(blocks)
        assert after == before, f"{case['id']}: payload changed during migration"
        print(f"OK {case['id']}: {len(keys) + 1} keys -> {len(blocks)} ordered blocks")
        migrated += 1

    if migrated:
        FIXTURE.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"rewrote {FIXTURE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
