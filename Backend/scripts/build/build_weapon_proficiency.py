"""Derive Backend/json/weapon_proficiency.json from class_data.json's proficiency prose.

    C:\\Python310\\python.exe -I Backend/scripts/build/build_weapon_proficiency.py
    C:\\Python310\\python.exe -I Backend/scripts/build/build_weapon_proficiency.py --print

WHY THIS EXISTS
---------------
A feat can ask for a weapon proficiency ("proficient with sling", "proficient with scimitar",
"proficient with all martial weapons"). Until 2026-11-20 nothing could answer: the requirement
checker returned "not read yet" and the old text matcher, which has no word for it, refused the
feat to everyone. Sixteen feats (Dervish Dance among them) could never be taken.

The rule is already in the repo, in prose: every class's `weapon and armor proficiency`
paragraph. This script reads that prose once, at build time, into a table; the gate
(`gates/validate_weapon_proficiency.py`) re-derives it and refuses a stale file, and holds a
hand-written sample against it. It is the same arrangement as `build_armor_proficiency.py`, for
the same reason: prose parsed at run time fails silently when a pattern stops matching.

WHAT A ROW HOLDS
----------------
    simple    bool                   every simple weapon
    martial   'all' | 'melee' | None every martial weapon / every martial MELEE weapon / none
    firearms  bool                   every firearm
    weapons   [names]                the weapons named one by one, as weapons_data.json spells them
    partial   str | None             a grant this table does not model ("one martial weapon of her
                                     choice", "light, projectile, and thrown martial weapons"); the
                                     named weapons and the flags above are still right, and the
                                     checker simply does not credit what is described here
    evidence  str                    the words the row was read out of

Read by `utils/class_func/proficiency.py`.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import JSON_DIR, REPO                                           # noqa: E402

CLASS_DATA = JSON_DIR / 'class_data.json'
WEAPON_DATA = JSON_DIR / 'weapons_data.json'
OUT_PATH = JSON_DIR / 'weapon_proficiency.json'
PROSE_KEY = 'weapon and armor proficiency'

# A grant the table cannot hold as a flag or a list. Recorded, never credited.
_PARTIAL = (
    re.compile(r'one (?:simple|martial) weapon(?: of (?:his|her|their) choice)?'),
    re.compile(r'all light, projectile, and thrown martial weapons'),
    re.compile(r'weapons from the [a-z ]+ weapon group'),
    re.compile(r'any weapon with the monk special weapon quality'),
)


def weapon_names():
    """{name as prose writes it, lower-cased: name as weapons_data.json spells it}. A name the
    data inverts ("Dorn-dergar, dwarven") is offered both ways round."""
    out = {}
    for group in json.loads(WEAPON_DATA.read_text(encoding='utf-8')).values():
        for name in group:
            lowered = name.lower()
            out.setdefault(lowered, name)
            if ', ' in lowered:
                head, tail = lowered.split(', ', 1)
                out.setdefault(f'{tail} {head}', name)
    return out


def weapon_words(prose):
    """The part of a class's paragraph that is about weapons: its opening, up to where it turns
    to armor or to what the class is NOT proficient with."""
    text = ' '.join(str(prose or '').lower().split())
    text = re.split(r'(?<=[.])\s', text, maxsplit=2)
    text = ' '.join(text[:2])
    for stop in (r'\bnot proficient\b', r'\bbut not\b', r'\barmors?\b', r'\bshields?\b'):
        found = re.search(stop, text)
        if found:
            text = text[:found.start()]
    return text.strip()


def read_row(prose, names):
    words = weapon_words(prose)
    row = {
        'simple': bool(re.search(r'\ball simple\b|\b(?:with|of) simple\b', words))
                  and not re.search(r'one simple weapon', words),
        'martial': ('melee' if re.search(r'martial melee weapons', words)
                    else 'all' if re.search(r'(?:simple and|\ball|weapons and) martial weapons', words) else None),
        'firearms': bool(re.search(r'all firearms', words)),
        'weapons': [],
        'partial': next((found.group(0) for found in (rule.search(words) for rule in _PARTIAL) if found), None),
        'evidence': words,
    }
    found = {spoken: name for spoken, name in names.items() if len(spoken) >= 3 and _said(spoken, words)}
    # A longer name that contains a shorter one names the longer weapon only: "light crossbow" is
    # not also "crossbow", "halfling sling staff" is not also "sling". The shorter one counts only
    # where it also stands on its own.
    listed = set()
    for spoken, name in found.items():
        rest = words
        for other in sorted((other for other in found if other != spoken and spoken in other), key=len, reverse=True):
            rest = rest.replace(other, ' ')
        if _said(spoken, rest):
            listed.add(name)
    # "crossbow (light or heavy)", "repeating crossbow": two weapons under one word.
    if re.search(r'crossbow \(light or heavy\)|light or heavy crossbow', words):
        listed |= {'Light crossbow', 'Heavy crossbow'}
    if re.search(r'repeating crossbow', words):
        listed |= {'Repeating light crossbow', 'Repeating heavy crossbow'}
    row['weapons'] = sorted(listed)
    return row


def _said(spoken, words):
    """`spoken` as a whole word of `words`, singular or plural ("kukris", "katanas")."""
    return bool(re.search(r'(?<![a-z-])' + re.escape(spoken) + r'e?s?(?![a-z-])', words))


def build():
    names = weapon_names()
    classes = json.loads(CLASS_DATA.read_text(encoding='utf-8'))
    return {
        '_readme': 'GENERATED by Backend/scripts/build/build_weapon_proficiency.py from class_data.json. '
                   'Do not edit: fix the prose or the builder, and re-run it.',
        'classes': {name: read_row(entry.get(PROSE_KEY), names) for name, entry in sorted(classes.items())
                    if isinstance(entry, dict)},
    }


def render(table):
    return json.dumps(table, indent=1, ensure_ascii=False) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--print', action='store_true', help='show the table without writing it')
    args = parser.parse_args()
    table = build()
    if args.print:
        for name, row in table['classes'].items():
            print(f'{name:<22} simple={row["simple"]!s:<5} martial={row["martial"]!s:<5} '
                  f'firearms={row["firearms"]!s:<5} {", ".join(row["weapons"])}'
                  + (f'   [not modelled: {row["partial"]}]' if row['partial'] else ''))
        return 0
    OUT_PATH.write_text(render(table), encoding='utf-8', newline='\n')
    print(f'wrote {OUT_PATH.relative_to(REPO)} ({len(table["classes"])} classes)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
