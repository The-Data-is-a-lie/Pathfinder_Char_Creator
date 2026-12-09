"""Gate the data the one-god rule reads: faith traits, warpriest blessings, worship prerequisites.

    C:\\Python310\\python.exe Backend/scripts/gates/validate_one_deity.py
    C:\\Python310\\python.exe Backend/scripts/gates/validate_one_deity.py --list     # the unplaced faiths

WHY. A character has one deity and nothing it is given may name another
(``utils/class_func/faith.py``). That rule is answered from three pieces of scraped data, and each
can drift in a way that breaks it without an error:

  1. FAITH TRAITS. ``data/traits.csv``'s ``requirement_faith`` names a god by its PORTFOLIO, and a
     trait is dealt only to a worshipper of the deity whose ``Portfolio`` in ``deity.json`` is that
     list. A faith that matches NO deity is a trait nobody can ever be dealt. That is the right
     answer for a god the deity table does not have -- but it must be a known answer, so every
     such faith is written down in ``Backend/json/requirements/faith_unplaced.json``. A new one
     (a re-scrape, a reworded portfolio) fails here until it is placed or added to the ledger; a
     ledger entry that has since been placed, or is gone from the CSV, fails too. A faith that
     matches TWO deities would deal one god's trait to another's worshipper, and always fails.
  2. BLESSINGS. A warpriest draws its blessings from its deity's domains and takes two at 1st
     level. A deity with fewer than two blessings among its domains would leave a warpriest short.
  3. WORSHIP PREREQUISITES. A feat prerequisite the requirement builder could not type falls back
     to the text matcher, whose filter word "worship" grants it to everybody. ``faith.phrase`` is
     asked first, so every such phrase must be one it reads.

``tests/test_one_deity.py`` is the other half: it generates characters and looks for a second god.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from _harness import BACKEND, JSON_DIR, Report, read_json     # noqa: E402

from utils.class_func import faith                            # noqa: E402

REPORT = Report('validate_one_deity')
REPO = BACKEND.parent
LEDGER = JSON_DIR / 'requirements' / 'faith_unplaced.json'
BLESSINGS_OWED = 2          # class_choice_schedule.json: a warpriest's two 1st-level blessings


class Worshipper:
    """A character reduced to what ``faith`` reads: its deity row and the deity table."""

    def __init__(self, row, table):
        self.deity_choice = row
        self.deity = table


def worshippers():
    """One per distinct deity (the table's "All" list repeats the alignment lists)."""
    table = read_json(JSON_DIR / 'deity.json')
    seen, out = set(), []
    for rows in table.values():
        for row in rows:
            names = row['Name'] if isinstance(row['Name'], list) else [row['Name']]
            first = faith.key(names[0])
            if first not in seen:
                seen.add(first)
                out.append((str(names[0]), Worshipper(row, table)))
    return out


def check_faith_traits(everyone, list_only):
    traits = pd.read_csv(REPO / 'data' / 'traits.csv', sep='|')
    faiths = Counter(str(value) for value in traits['requirement_faith'].dropna())
    ledger = read_json(LEDGER)['faiths'] if LEDGER.exists() else []
    unplaced = []
    for wanted in sorted(faiths):
        served = [name for name, worshipper in everyone if faith.serves(worshipper, wanted)]
        REPORT.check(len(served) <= 1,
                     f'the faith "{wanted}" is matched by {len(served)} deities ({", ".join(served)}): '
                     f'its traits would be dealt to more than one god\'s worshippers')
        if not served:
            unplaced.append(wanted)
    if list_only:
        for wanted in unplaced:
            print(f'{faiths[wanted]:3}  {wanted}')
        return len(faiths), len(unplaced)
    for wanted in unplaced:
        REPORT.check(wanted in ledger,
                     f'the faith "{wanted}" ({faiths[wanted]} trait(s)) matches no deity in deity.json, so '
                     f'nobody can be dealt it. Add the deity, or record the faith in {LEDGER.name}')
    for wanted in ledger:
        REPORT.check(wanted in faiths, f'{LEDGER.name} lists "{wanted}", which is no longer in traits.csv')
        REPORT.check(wanted in unplaced or wanted not in faiths,
                     f'{LEDGER.name} lists "{wanted}", which now matches a deity: remove it')
    return len(faiths), len(unplaced)


def check_blessings(everyone):
    blessings = list(read_json(JSON_DIR / 'class_data' / 'warpriest.json')['blessing'])
    REPORT.check(len(blessings) >= BLESSINGS_OWED, f'warpriest.json has only {len(blessings)} blessings')
    for name, worshipper in everyone:
        granted = [blessing for blessing in blessings if faith.grants_blessing(worshipper, blessing)]
        REPORT.check(len(granted) >= BLESSINGS_OWED,
                     f'{name} grants {len(granted)} warpriest blessing(s) ({", ".join(granted) or "none"}); '
                     f'a warpriest takes {BLESSINGS_OWED}')
    return len(blessings)


def unread_leaves(node):
    if isinstance(node, dict):
        if node.get('kind') == 'unparsed':
            yield str(node.get('text') or '')
        for value in node.values():
            yield from unread_leaves(value)
    elif isinstance(node, list):
        for item in node:
            yield from unread_leaves(item)


def check_worship_phrases():
    phrases = sorted({text.lower() for text in unread_leaves(read_json(JSON_DIR / 'requirements' / 'feats.json'))
                      if 'worship' in text.lower() or 'patron deity' in text.lower()})
    for text in phrases:
        REPORT.check(faith.reads(text),
                     f'the unread prerequisite "{text}" is about worship and faith.phrase does not read it: '
                     f'the text matcher\'s filter word grants it to everybody')
    return len(phrases)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--list', action='store_true', help='print the faiths that match no deity, and stop')
    args = parser.parse_args()
    everyone = worshippers()
    faiths, unplaced = check_faith_traits(everyone, args.list)
    if args.list:
        return 0
    blessings = check_blessings(everyone)
    phrases = check_worship_phrases()
    return REPORT.finish(f'{len(everyone)} deities; {faiths} trait faiths ({unplaced} recorded as unplaced), '
                         f'{blessings} blessings, {phrases} unread worship prerequisites')


if __name__ == '__main__':
    sys.exit(main())
