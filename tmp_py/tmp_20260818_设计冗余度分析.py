"""分析 SnapTask 各 Skill 契约之间的结构冗余度与 token 成本。

用途：一次性评审脚本，度量 Maker/Reviewer 契约的行级重复率与体积。
运行：./venv/bin/python3 tmp_py/tmp_20260818_设计冗余度分析.py
"""

from __future__ import annotations

import difflib
import re
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / "skills"

MAKERS = ["aim-make", "plan-make", "snap-spec-make", "snap-goal-make"]
REVIEWERS = ["aim-review", "plan-review", "snap-spec-review", "snap-goal-review",
             "snap-task-decompose-review"]


def load(name: str) -> str:
    """读取指定 Skill 的契约正文。"""
    return (SKILLS / name / "SKILL.md").read_text(encoding="utf-8")


def est_tokens(text: str) -> int:
    """粗略估算 token 数：CJK 字符约 1 token，其余按 4 字符 1 token。"""
    cjk = len(re.findall(r"[一-鿿]", text))
    return cjk + (len(text) - cjk) // 4


def headings(text: str) -> list[str]:
    """提取二级标题序列。"""
    return re.findall(r"^## (.+)$", text, flags=re.M)


def similarity(a: str, b: str) -> float:
    """按行计算两份契约的相似度。"""
    return difflib.SequenceMatcher(None, a.split("\n"), b.split("\n")).ratio()


def report(group: str, names: list[str]) -> None:
    """打印一组 Skill 的两两相似度与标题结构。"""
    print(f"\n===== {group} =====")
    for name in names:
        text = load(name)
        print(f"{name:24s} {len(text):6d} bytes  ~{est_tokens(text):5d} tok  "
              f"sections={len(headings(text))}")
    print("--- 两两行级相似度 ---")
    for a, b in combinations(names, 2):
        print(f"  {a:22s} vs {b:22s} {similarity(load(a), load(b)):.0%}")


def main() -> int:
    """执行冗余度分析并汇总总体 token 体积。"""
    report("Maker 契约", MAKERS)
    report("Reviewer 契约", REVIEWERS)

    total = 0
    for path in sorted(SKILLS.rglob("*.md")):
        total += est_tokens(path.read_text(encoding="utf-8"))
    print(f"\nskills/ 下全部 Markdown 估算总量: ~{total} tokens")

    print("\n--- Maker 共有标题 ---")
    common = set(headings(load(MAKERS[0])))
    for name in MAKERS[1:]:
        common &= set(headings(load(name)))
    print("  " + ", ".join(sorted(common)))

    print("\n--- Reviewer 共有标题 ---")
    common_r = set(headings(load(REVIEWERS[0])))
    for name in REVIEWERS[1:]:
        common_r &= set(headings(load(name)))
    print("  " + ", ".join(sorted(common_r)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
