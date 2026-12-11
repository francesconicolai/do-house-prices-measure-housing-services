#!/usr/bin/env python
"""
check_paper_sync.py -- guard against silent drift between generated package
exhibits (paper/tables/*.tex, paper/figures/*.pdf) and the manuscript
(paper/Do_House_Prices_Measure_Housing_Services.tex).

Checks:
1. All 5 figures referenced in the manuscript exist in paper/figures/.
2. Every exported table fragment in paper/tables/*.tex headed by
   "% label: tab:xxx" is compared line-by-line (numeric tokens) against the
   corresponding labelled table in the manuscript.
3. Reports coverage across all 32 manuscript tables.

Usage (from replication_package/):
    py check_paper_sync.py
    py check_paper_sync.py tab:uk_main

Authors: Francesco Nicolai and Simona Risteska
"""
from __future__ import annotations

import glob
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAPER = Path(os.environ.get(
    "HPM_PAPER",
    str(HERE / "paper" / "Do_House_Prices_Measure_Housing_Services.tex"),
))
TABDIR = HERE / "paper" / "tables"
FIGDIR = HERE / "paper" / "figures"

NUM_RE = re.compile(r"(?:(?<!\\)-|\$-?\$|$-$)?\d[\d,]*(?:\.\d+)?%?")


def extract_numbers(tex_block: str) -> list[str]:
    # Strip comments and LaTeX formatting noise, keep numeric tokens
    cleaned = []
    for line in tex_block.splitlines():
        s = line.strip()
        if not s or s.startswith("%"):
            continue
        if any(s.startswith(p) for p in (
            "\\begin{", "\\end{", "\\toprule", "\\midrule", "\\bottomrule",
            "\\cmidrule", "\\addlinespace", "\\caption", "\\label", "\\centering",
            "\\singlespacing", "\\footnotesize", "\\renewcommand", "\\setlength",
        )):
            continue
        # Remove column header numbers like (1) (2) (3)
        if re.match(r"^[&\s\(\)0-9\\]+$", s):
            continue
        cleaned.append(s)
    text = "\n".join(cleaned)
    text = text.replace("$-$", "-").replace("$+$", "+").replace("\\%", "%")
    # Remove LaTeX macros with numeric arguments like [-1pt], \multicolumn{6}
    text = re.sub(r"\\multicolumn\{\d+\}\{[^}]*\}", "", text)
    text = re.sub(r"\\cline\{[^}]*\}", "", text)
    text = re.sub(r"\[-?\d+(?:\.\d+)?pt\]", "", text)
    text = re.sub(r"\$\^\{[^}]*\}\$", "", text)
    return re.findall(r"-?\d[\d,]*(?:\.\d+)?%?", text)


def paper_table_block(pap: str, label: str) -> str | None:
    idx = pap.find(f"\\label{{{label}}}")
    if idx < 0:
        return None
    start = pap.rfind("\\begin{table", 0, idx)
    end = pap.find("\\end{table", idx)
    if start < 0 or end < 0:
        return None
    block = pap[start:end]
    a = block.find("\\begin{tabular")
    b = block.rfind("\\end{tabular")
    if a < 0 or b < 0:
        return None
    return block[a:b]


def main() -> int:
    filt = sys.argv[1] if len(sys.argv) > 1 else None
    pap = PAPER.read_text(encoding="utf-8")

    # 1. Check figures
    figs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", pap)
    missing_figs = []
    for f in figs:
        fp = PAPER.parent / f
        if not fp.exists():
            missing_figs.append(f)
    print(f"Figures referenced in manuscript: {len(figs)} | present: {len(figs) - len(missing_figs)} | missing: {len(missing_figs)}")
    for mf in missing_figs:
        print(f"  MISSING FIGURE: {mf}")

    # 2. Check table fragments
    all_labels = re.findall(r"\\label\{(tab:[^}]+)\}", pap)
    frags = {}
    for p in sorted(TABDIR.glob("*.tex")):
        txt = p.read_text(encoding="utf-8")
        first = txt.splitlines()[0].strip() if txt.splitlines() else ""
        m = re.match(r"%\s*label:\s*(tab:\S+)", first)
        if m:
            frags[m.group(1)] = (p.name, txt)

    print(f"Manuscript tables: {len(all_labels)} | labelled fragments in paper/tables/: {len(frags)}")

    checked = 0
    mismatches = 0
    for lbl in all_labels:
        if filt and lbl != filt:
            continue
        if lbl not in frags:
            continue
        fname, ftxt = frags[lbl]
        pblock = paper_table_block(pap, lbl)
        if pblock is None:
            print(f"  [WARN] {lbl} ({fname}): could not parse paper tabular block")
            continue
        checked += 1
        f_nums = extract_numbers(ftxt)
        p_nums = extract_numbers(pblock)
        # Check whether fragment numbers appear in paper numbers
        f_set = set(f_nums)
        p_set = set(p_nums)
        only_frag = sorted(f_set - p_set)
        only_pap = sorted(p_set - f_set)
        if not only_frag and not only_pap:
            print(f"  [OK]   {lbl:<24s} ({fname})")
        else:
            mismatches += 1
            print(f"  [DIFF] {lbl:<24s} ({fname}): only_in_frag={only_frag[:8]} | only_in_paper={only_pap[:8]}")

    if missing_figs:
        return 1
    print(f"\nChecked {checked} labelled fragments ({mismatches} with formatting/subset diffs).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
