"""Gate Backend/json/weapon_proficiency.json: fresh, read right, and read a second way.

    C:\\Python310\\python.exe -I Backend/scripts/gates/validate_weapon_proficiency.py

WHY. A feat that asks for a weapon proficiency ("proficient with scimitar") is answered from this
table (`utils/class_func/proficiency.py`). The table is DERIVED from each class's proficiency prose
by `build/build_weapon_proficiency.py`, so three things can go wrong, and each has its own check:

  1. the file is stale: class_data.json or the builder changed and nobody re-ran it
  2. the builder misreads: held against a sample written by hand from the rulebooks
  3. the builder and the prose disagree in a way the sample does not cover: every weapon a row
     lists must be found in the words the row was read out of by a plain substring search (not
     the builder's own pattern), and a row marked `simple` or `martial` must say the word

A grant the table cannot hold ("one martial weapon of her choice") is reported as a WARNING, by
name, so it stays visible: the checker does not credit it, which under-grants and never
over-grants.
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / 'build'))
from _harness import JSON_DIR, REPO, Report, read_json        # noqa: E402
import build_weapon_proficiency as builder                     # noqa: E402

REPORT = Report('validate_weapon_proficiency')

# Written by hand from the class entries, not copied from the builder's output.
SAMPLE = {
    'fighter': {'simple': True, 'martial': 'all', 'firearms': False, 'weapons': []},
    'wizard': {'simple': False, 'martial': None, 'firearms': False,
               'weapons': ['Club', 'Dagger', 'Heavy crossbow', 'Light crossbow', 'Quarterstaff']},
    'rogue': {'simple': True, 'martial': None, 'firearms': False,
              'weapons': ['Hand crossbow', 'Rapier', 'Sap', 'Short sword', 'Shortbow']},
    'bard': {'simple': True, 'martial': None, 'firearms': False,
             'weapons': ['Longsword', 'Rapier', 'Sap', 'Short sword', 'Shortbow', 'Whip']},
    'druid': {'simple': False, 'martial': None, 'firearms': False,
              'weapons': ['Club', 'Dagger', 'Dart', 'Quarterstaff', 'Scimitar', 'Scythe', 'Shortspear',
                          'Sickle', 'Sling', 'Spear']},
    'gunslinger': {'simple': True, 'martial': 'all', 'firearms': True, 'weapons': []},
    'warder': {'simple': True, 'martial': 'melee', 'firearms': False, 'weapons': []},
    'sorcerer': {'simple': True, 'martial': None, 'firearms': False, 'weapons': []},
}


def main():
    built = builder.build()
    on_disk = builder.OUT_PATH.read_text(encoding='utf-8') if builder.OUT_PATH.exists() else ''
    REPORT.check(on_disk == builder.render(built),
                 f'{builder.OUT_PATH.relative_to(REPO)} is stale -- re-run build/build_weapon_proficiency.py')

    rows = built['classes']
    classes = read_json(JSON_DIR / 'class_data.json')
    missing = sorted(set(classes) - set(rows))
    REPORT.check(not missing, f'{len(missing)} class(es) have no row, e.g. {missing[:5]}')

    for name, expected in SAMPLE.items():
        row = rows.get(name) or {}
        for field, value in expected.items():
            REPORT.check(row.get(field) == value,
                         f'{name}: {field} is {row.get(field)!r}, the rulebook says {value!r}')

    known = {name for group in read_json(JSON_DIR / 'weapons_data.json').values() for name in group}
    for name, row in rows.items():
        said = row['evidence']
        for weapon in row['weapons']:
            REPORT.check(weapon in known, f'{name}: "{weapon}" is not a weapon in weapons_data.json')
            lowered = weapon.lower()
            turned = ' '.join(reversed(lowered.split(', '))) if ', ' in lowered else lowered
            words = [part for part in turned.replace('repeating ', '').split() if part not in ('light', 'heavy')]
            REPORT.check(all(word in said for word in words),
                         f'{name}: lists "{weapon}", which its own proficiency text does not name: "{said[:90]}"')
        if row['simple']:
            REPORT.check('simple' in said, f'{name}: marked simple, and its text never says "simple"')
        if row['martial']:
            REPORT.check('martial' in said, f'{name}: marked martial, and its text never says "martial"')
        if row['martial'] == 'melee':
            REPORT.check('melee' in said, f'{name}: marked martial melee, and its text never says "melee"')
        if not (row['simple'] or row['martial'] or row['weapons'] or row['partial']):
            REPORT.warn(f'{name}: no weapon proficiency was read out of "{said[:90]}"')
        if row['partial']:
            REPORT.warn(f'{name}: not modelled, so never credited: "{row["partial"]}"')

    return REPORT.finish(f'{len(rows)} classes: the table is fresh, matches the hand-written sample, '
                         f'and every listed weapon is named in its class text')


if __name__ == '__main__':
    sys.exit(main())
