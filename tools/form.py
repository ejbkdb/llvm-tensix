#!/usr/bin/env python3
"""Checks the form of the documents (docs/STANDARD.md, "Form of a page"): no paragraph or list item over 50 words, no table cell over 40, and no table row
with another number of cells than its head: a "|" in a cell splits it, also in backticks, and a reader then does not see the rest.

  tools/form.py [file ...]    all pages of README.md, PLAN.md, AGENTS.md, docs/ and spec/ without arguments

Code blocks, headings and link targets do not count. It cannot see whether a page is good, only that nothing on it is a wall of text.
"""
import pathlib, re, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT, CELL = 50, 40


def words(s):
    return len(re.sub(r'\]\([^)]*\)', ']', s).split())


def long_parts(text):
    """(line, kind, number of words) of each part over its limit."""
    found, part, start, code, head = [], [], 0, False, 0

    def end():
        if words(' '.join(part)) > TEXT:
            found.append((start, 'text', words(' '.join(part))))
        part.clear()

    for n, line in enumerate(text.split('\n'), 1):
        s = line.strip()
        if not s.startswith('|'):
            head = 0
        if s.startswith('```'):
            end()
            code = not code
        elif code:
            continue
        elif not s or s.startswith(('#', '<!--')):
            end()
        elif s.startswith('|'):
            end()
            cells = re.split(r'(?<!\\)\|', s)
            head = head or len(cells)
            found += [(n, 'cell', words(c)) for c in cells if words(c) > CELL]
            if len(cells) != head:
                found.append((n, 'row that a "|" splits', words(s)))
        elif line.startswith('    ') and not part:
            continue
        else:
            if re.match(r'([-*]|\d+\.) ', s):
                end()
            if not part:
                start = n
            part.append(s)
    end()
    return found


def main():
    names = sys.argv[1:] or subprocess.run(['git', 'ls-files', 'README.md', 'PLAN.md', 'AGENTS.md', 'docs/*.md', 'spec/*.md'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    if not names:
        sys.exit('form FAIL: no page found')
    bad = 0
    for name in names:
        parts = long_parts((ROOT / name).read_text())
        bad += bool(parts)
        if parts:
            long, split = ([p for p in parts if p[1].startswith('row') == x] for x in (False, True))
            for line, *_ in split:
                print(f'FAIL {name}:{line}: a row with another number of cells than the head of its table')
            if long:
                line, kind, most = max(long, key=lambda p: p[2])
                print(f'FAIL {name}: {len(long)} parts too long, the longest is a {kind} of {most} words in line {line}')
    print(f'form {"FAIL" if bad else "PASS"}: {bad} of {len(names)} pages')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
