#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 wb-prompt-sea-change 主文件与子文件之间的节号引用一致性。

用法：
    python scripts/check_refs.py            # 校验本 skill
    python scripts/check_refs.py --verbose  # 同时打印每条引用的判定

退出码：0 无问题，1 有问题（逐条列出）。

查四类：
1. 悬空引用——引用了不存在的节号
2. 节名不符——编号存在，后随的节名与标题对不上
3. 缺章节名——只写编号，后面没有跟节名（简称也算合规，如「3.1 复述」）
4. 跨文件缺前缀——子文件引用主文件的节号，前面没写「主文件」

只扫正文，跳过 frontmatter、代码块、标题行本身。
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = ROOT / "SKILL.md"
SUBDIR = ROOT / "references"

HEADING = re.compile(r"^(#{2,4})[ \t]+(\d+\.\d+)[ \t]+(.+?)[ \t]*$", re.M)
NUM = re.compile(r"\d+\.\d+")
CJK = re.compile(r"[\u4e00-\u9fa5]{2,14}")
VERBS = ("按", "见", "走", "进入", "核对", "写进", "至", "照", "对")
CROSS = "主文件"


def strip_noise(text):
    """把 frontmatter、代码块、标题行替换成等长空行，保留行号。"""
    lines = text.splitlines()
    out = []
    in_fm = False
    in_code = False
    for i, line in enumerate(lines):
        s = line.strip()
        if i == 0 and s == "---":
            in_fm = True
            out.append("")
            continue
        if in_fm:
            if s == "---":
                in_fm = False
            out.append("")
            continue
        if s.startswith("```"):
            in_code = not in_code
            out.append("")
            continue
        if in_code or HEADING.match(line):
            out.append("")
            continue
        out.append(line)
    return out


def headings(text):
    return {m.group(2): m.group(3).strip() for m in HEADING.finditer(text)}


def cjk_only(s):
    return re.sub(r"[^\u4e00-\u9fa5]", "", s)


def name_matches(name, title):
    """简称、全称都算匹配：任一方是另一方的前缀即可。"""
    n, t = cjk_only(name), cjk_only(title)
    if not n or not t:
        return False
    short = min(len(n), len(t))
    return n[:short] == t[:short]


def scan(path, text, own, others, is_sub, verbose=False):
    issues = []
    rows = strip_noise(text)
    for ln, line in enumerate(rows, start=1):
        if not line:
            continue
        for m in NUM.finditer(line):
            num = m.group()
            end = m.end()
            tail = line[end : end + 14]
            name_m = CJK.match(tail.strip()) if tail.strip() else None
            name = name_m.group() if name_m else ""
            ctx = line[max(0, m.start() - 8) : m.start()]
            has_cross = CROSS in line[: m.start()]

            known = num in own or num in others
            if not known:
                if any(v in ctx for v in VERBS) or CROSS in ctx:
                    issues.append((path.name, ln, num, "悬空引用：没有这个节号"))
                elif name and not tail.strip().startswith(("节", "层", "步", "条", "页", "章", "点")):
                    # 动词不在表里的引用（如「撞 2.4 本轮范围」）靠这一条兜住
                    issues.append(
                        (path.name, ln, num, "疑似悬空引用：没有这个节号（若为普通数字可忽略）")
                    )
                continue

            if is_sub and num in others and not has_cross:
                issues.append((path.name, ln, num, "跨文件引用缺「主文件」前缀"))

            title = own.get(num) or others.get(num)
            if not name:
                issues.append((path.name, ln, num, f"缺章节名（应为「{title}」）"))
            elif not name_matches(name, title):
                issues.append(
                    (path.name, ln, num, f"节名不符：写了「{name}」，实际是「{title}」")
                )
            elif verbose:
                print(f"  ok  {path.name}:{ln}  {num} {name}")
    return issues


def main():
    verbose = "--verbose" in sys.argv
    if not MAIN.exists():
        print(f"找不到主文件：{MAIN}")
        return 1

    main_text = MAIN.read_text(encoding="utf-8")
    main_heads = headings(main_text)
    subs = sorted(SUBDIR.glob("*.md")) if SUBDIR.exists() else []
    sub_data = {p: headings(p.read_text(encoding="utf-8")) for p in subs}

    all_heads = dict(main_heads)
    for h in sub_data.values():
        all_heads.update(h)

    issues = []
    if verbose:
        print(f"主文件 {MAIN.name}：{len(main_heads)} 节")
        for p, h in sub_data.items():
            print(f"子文件 {p.name}：{len(h)} 节")

    issues += scan(
        MAIN,
        main_text,
        main_heads,
        {k: v for k, v in all_heads.items() if k not in main_heads},
        False,
        verbose,
    )
    for p, h in sub_data.items():
        others = {k: v for k, v in all_heads.items() if k not in h}
        issues += scan(p, p.read_text(encoding="utf-8"), h, others, True, verbose)

    if not issues:
        total = len(all_heads)
        print(f"OK：{total} 个节号，引用全部一致，0 问题")
        return 0

    print(f"发现 {len(issues)} 个问题：")
    for f, ln, num, msg in issues:
        print(f"  [{f}:{ln}] {num} —— {msg}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
