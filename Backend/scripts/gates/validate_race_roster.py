"""Gate the race roster: the backend's own files against one another, and against the Foundry dialog.

    C:\\Python310\\python.exe Backend/scripts/gates/validate_race_roster.py
    C:\\Python310\\python.exe Backend/scripts/gates/validate_race_roster.py --module-root <dir>

WHY. The Foundry dialog offered 48 races for as long as the backend could roll 25. Picking one of
the other 23 quietly rolled a different race, and every feat that names one of them was unreachable.
Nothing compared the two lists, so nothing said so. A second, smaller version of the same fault sat
inside the roster: the backend keyed one race "Monkey goblin", the module looks its race item up by
exact name ("Monkey Goblin"), and that race reached Foundry with no race item at all.

A race is in the roster when it is a key of PlayableRaces.json (`util.race_chooser` rolls from
those keys). This checks that everything else agrees with that:

  1. `data.races` lists exactly the roster
  2. every race has what generation reads from it: an ability line, a Languages line, and a row in
     races.json with age / height / weight dice, a size and a land speed
  3. the size in races.json (weapon sizing reads it) is the size the entry states (the requirement
     checker reads that one)
  4. no value still carries the scrape's leading ": "
  5. the module's RACE_NAMES is exactly the roster, spelling included
  6. every race has a race Item in the module's every_race.json under that exact name

The ability table is held to the roster by validate_racial_stats.py.

The module lives outside this repo, so an absent module (or one from before RACE_NAMES existed) is
a SKIP of checks 5 and 6, not a failure: validate_all.py runs this with no arguments anywhere.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from _harness import JSON_DIR, Report, read_json              # noqa: E402

from utils import data as _data                              # noqa: E402

DEFAULT_MODULE_ROOT = (Path(os.environ.get("LOCALAPPDATA", "")) /
                       "FoundryVTT/Data/modules/pf1e_random_char_generator")
LAUNCH_JS = "scripts/generator-launch.js"
BUNDLE = "templates/character_sheet_folder/every_race.json"

SIZES = ('Small', 'Medium', 'Large')
MODULE_SIZE = {'sm': 'Small', 'med': 'Medium', 'lg': 'Large'}
_ABILITY = re.compile(r'[+-]\d+ (?:Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b'
                      r'|\+2 to One Ability Score', re.I)
_DICE = re.compile(r'^\d+d\d+$')

REPORT = Report('validate_race_roster')


def roster():
    table = read_json(JSON_DIR / 'PlayableRaces.json')
    return {name: entry for group in ('Core', 'NonCore') for name, entry in table[group].items()}


def stated_size(entry):
    """The size a race entry states: its first trait named for a size. "Medium" is also the medium
    class's favoured-class key, which is why a Small race can list both; the size comes first."""
    return next((key for key in entry if key in SIZES), 'Medium')


def check_backend(races):
    listed = [name for name in _data.races if name != 'Random']
    REPORT.check(sorted(listed) == sorted(races),
                 f'data.races and PlayableRaces.json disagree: only in data.races '
                 f'{sorted(set(listed) - set(races))}, only in PlayableRaces.json {sorted(set(races) - set(listed))}')
    REPORT.check(len(listed) == len(set(listed)), 'data.races lists a race twice')

    rows = read_json(JSON_DIR / 'races.json')
    for name, entry in races.items():
        REPORT.check(any(_ABILITY.search(key) for key in entry), f'{name}: no ability-modifier line')
        REPORT.check(isinstance(entry.get('Languages'), str) and entry['Languages'].strip(),
                     f'{name}: no Languages line (the race would speak only Common)')
        for key, value in entry.items():
            if isinstance(value, str) and value.lstrip().startswith(':'):
                REPORT.error(f'{name} / {key}: value still starts with the scrape\'s ": "')

        row = rows.get(name)
        if not isinstance(row, dict):
            REPORT.error(f'{name}: no row in races.json (age, height and weight cannot be rolled)')
            continue
        for field in ('age', 'height', 'weight'):
            value = row.get(field)
            REPORT.check(isinstance(value, list) and len(value) == 2 and isinstance(value[0], int)
                         and isinstance(value[1], str) and _DICE.match(value[1]),
                         f'{name}: races.json {field} is {value!r}, expected [base, "NdM"]')
        REPORT.check(isinstance(row.get('speed'), int) and row['speed'] > 0,
                     f'{name}: races.json speed is {row.get("speed")!r}')
        REPORT.check(row.get('size') in SIZES, f'{name}: races.json size is {row.get("size")!r}')
        REPORT.check(row.get('size') == stated_size(entry),
                     f'{name}: races.json says {row.get("size")} but the entry states {stated_size(entry)}')


def module_names(module_root):
    """RACE_NAMES from the module's dialog, or None when this module does not have that list."""
    path = module_root / LAUNCH_JS
    if not path.exists():
        return None
    hit = re.search(r'RACE_NAMES\s*=\s*Object\.freeze\(\[(.*?)\]\)', path.read_text(encoding='utf-8'), re.S)
    return re.findall(r"'([^']*)'", hit.group(1)) if hit else None


def check_module(races, module_root):
    names = module_names(module_root)
    if names is None:
        REPORT.skip(f'no RACE_NAMES under {module_root}: the dialog and the race Items were not checked')
        return
    REPORT.check(sorted(names) == sorted(races),
                 f'the dialog and the backend disagree: the dialog alone offers '
                 f'{sorted(set(names) - set(races))} (picking one rolls another race), the backend alone '
                 f'rolls {sorted(set(races) - set(names))} (cannot be picked)')

    bundle = module_root / BUNDLE
    if not bundle.exists():
        REPORT.error(f'{BUNDLE} is missing: cannot check the race Items')
        return
    raw = json.loads(bundle.read_text(encoding='utf-8'))
    items = {item['name']: item for item in (raw.get('items', raw) if isinstance(raw, dict) else raw)
             if isinstance(item, dict) and item.get('type') == 'race'}
    for name, entry in sorted(races.items()):
        item = items.get(name)
        if item is None:
            close = [other for other in items if other.lower() == name.lower()]
            REPORT.error(f'{name}: no race Item of that exact name in every_race.json'
                         + (f' (it has {close[0]!r}; the module matches by exact name)' if close else ''))
            continue
        size = MODULE_SIZE.get(str((item.get('system') or {}).get('size')))
        if size and size != stated_size(entry):
            REPORT.warn(f'{name}: the race Item is {size}, the backend entry states {stated_size(entry)}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--module-root', default=str(DEFAULT_MODULE_ROOT),
                        help='the pf1e_random_char_generator module directory')
    args = parser.parse_args()
    races = roster()
    check_backend(races)
    check_module(races, Path(args.module_root))
    return REPORT.finish(f'{len(races)} playable races: the roster, data.races, races.json and the dialog agree')


if __name__ == '__main__':
    sys.exit(main())
