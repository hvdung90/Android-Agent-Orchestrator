#!/usr/bin/env python3
"""Print one section of a skill-pack file, so an agent need not read all of it.

  python3 scripts/read_section.py refs/stage-contracts.md                  # list sections and sizes
  python3 scripts/read_section.py refs/stage-contracts.md "Stage 2" "Stage 2.5"
  python3 scripts/read_section.py --top refs/contracts-and-artifacts.md "Evidence Gate Matrix"

A name is what follows `§` in the docs: a heading or its start, its number, the
file name of a path heading, or the bold lead of a paragraph. Headings inside
code blocks are template text, not sections. `--top` stops at the first
sub-heading. Paths are relative to the skill pack. Exit 2 when nothing matches.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from typing import List, NamedTuple, Optional

PACK = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BOLD_LEVEL = 9  # a bold paragraph lead ends at the next lead or any heading


class Section(NamedTuple):
    level: int
    title: str
    start: int  # index of its first line
    end: int    # index after its last line


def _marks(lines: List[str]) -> List[Section]:
    """Headings and bold leads outside code blocks; `end` not filled in yet."""
    marks: List[Section] = []
    fences = 0
    for i, line in enumerate(lines):
        fence = re.match(r"\s*`{3,}(.*)", line)
        if fence:
            fences = fences + 1 if fence.group(1).strip() or not fences else fences - 1
            continue
        if fences:
            continue
        heading = re.match(r"(#+) (.+)", line)
        bold = re.match(r"\*\*([^*]+)\*\*", line)
        if heading:
            marks.append(Section(len(heading.group(1)), heading.group(2).strip(), i, i))
        elif bold:
            marks.append(Section(BOLD_LEVEL, bold.group(1).strip(), i, i))
    return marks


def sections(lines: List[str]) -> List[Section]:
    marks = _marks(lines)
    return [m._replace(end=next((n.start for n in marks[i + 1:] if n.level <= m.level), len(lines)))
            for i, m in enumerate(marks)]


def _clean(name: str) -> str:
    return name.replace("`", "").strip(" .,:").lower()


def names(title: str) -> List[str]:
    """Every exact name of a section; the full title comes first."""
    found = [title]
    number = re.match(r"(\d\w*)(?:[.)]| ·| —)? +(.+)", title)
    if number:
        found += [number.group(1), number.group(2)]
    path = re.match(r"`([^`]+)`", found[-1])
    if path:
        parts = path.group(1).split("/")
        found += [parts[-1], "/".join(parts[-2:])]
    found += [re.split(r" — | \(|:", name)[0] for name in found]
    return [_clean(name) for name in found]


def find(lines: List[str], name: str) -> Optional[Section]:
    """Exact names win over the start of a title, so `Gate E` is never `Gate E.5`;
    a start that fits several sections fits none."""
    want = _clean(name)
    if not want:
        return None
    found = sections(lines)
    exact = next((s for s in found if want in names(s.title)), None)
    if exact:
        return exact
    starts = re.compile(re.escape(want) + r"(?!\.?\w)")
    partial = [s for s in found if any(starts.match(n) for n in names(s.title)[:3])]
    return partial[0] if len(partial) == 1 else None


def text_of(lines: List[str], section: Section, top: bool = False) -> str:
    end = section.end
    if top:
        end = next((s.start for s in sections(lines)
                    if section.start < s.start < end and s.level < BOLD_LEVEL), end)
    return "\n".join(lines[section.start:end]).rstrip() + "\n"


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Print sections of a skill-pack file.")
    parser.add_argument("--top", action="store_true", help="stop at the first sub-heading")
    parser.add_argument("file")
    parser.add_argument("name", nargs="*")
    args = parser.parse_args(argv)
    try:
        with open(os.path.join(PACK, args.file), encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as exc:
        print(f"cannot read {args.file}: {exc.strerror}", file=sys.stderr)
        return 2
    if not args.name:
        for s in sections(lines):
            if s.level < BOLD_LEVEL:
                print(f"{len(text_of(lines, s).encode()):6}  {'#' * s.level} {s.title}")
        return 0
    matches = [(name, find(lines, name)) for name in args.name]
    missing = [name for name, section in matches if section is None]
    if missing:
        print(f"no such section in {args.file}: {', '.join(missing)}", file=sys.stderr)
        return 2
    print("\n".join(text_of(lines, s, args.top) for _, s in matches if s), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
