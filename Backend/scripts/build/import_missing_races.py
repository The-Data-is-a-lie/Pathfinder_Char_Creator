"""Bring the races the Foundry dialog offers, but the generator could not roll, into the roster.

    C:/Python310/python.exe -I Backend/scripts/build/import_missing_races.py          # write
    C:/Python310/python.exe -I Backend/scripts/build/import_missing_races.py --check  # report only

WHY THIS EXISTS
---------------
The Foundry dialog offered 48 races and the backend could roll 25. Picking one of the other 23
reported "no race by that name; one was rolled", and every feat that names one of them (Strix,
Grippli, Nagaji, ...) was unreachable with the reason "race not playable".

Their data was already in the repo: `json/races_json_missing_data.json` holds the Archive of Nethys
scrape of each one (traits, languages, favoured-class options, subraces). It was never usable
because the file is a run of fragments with `//` comments rather than one JSON document, and the
scrape carries the usual defects: a leading ": " on every value, an en dash in the ability line,
link text dropped (so "can cast  once per day"), a source citation glued to the Languages line.
This script reads the fragments, cleans them, applies the hand fixes below, and writes the three
files the generator reads a race from:

    json/PlayableRaces.json        the entry (traits, Languages, favoured-class options)
    json/racial_stat_changes.json  the ability modifiers, read from the entry's own ability line
    json/races.json                age / height / weight dice, size and land speed

It is idempotent: a race already in PlayableRaces.json is rewritten from the same inputs.

WHERE EACH FACT COMES FROM
--------------------------
* Trait text, languages, favoured-class options: the checked-in Archive of Nethys scrape.
* Ability modifiers: the entry's ability line, and they were compared by hand (2026-11-19) with the
  pf1 race items the Foundry module ships in `every_race.json`. All 23 agree.
* `FIXES`: spell and ability names the scrape dropped, re-read from the race's Archive of Nethys
  page on 2026-11-19. Each fix is the smallest edit that restores the name.
* `VITALS`: age, height and weight. `ARG` rows are the Advanced Race Guide tables (via d20pfsrd),
  folded into this file's one-row shape (the male and female rows averaged, the weight multiplier
  written as dice of the same range). `EST` rows have NO published table: they are estimates by
  likeness to a similar race, for the appearance block only, and nothing mechanical reads them.
* Size and land speed: the size trait of the entry and, where the scrape has none (Syrinx,
  Triaxian, Yaddithian), the module's race item.
"""
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2]
JSON_DIR = BACKEND / 'json'

RACES = ('Aquatic Elf', 'Changeling', 'Gathlain', 'Ghoran', 'Gillman', 'Grippli', 'Locathah',
         'Merfolk', 'Nagaji', 'Sahuagin', 'Skinwalker', 'Strix', 'Svirfneblin', 'Syrinx',
         'Triaxian', 'Triton', 'Undine', 'Vanara', 'Vine Leshy', 'Vishkanya', 'Wyrwood', 'Wyvaran',
         'Yaddithian')

FLAVOUR = ('Physical Description', 'Society', 'Relations', 'Alignment and Religion', 'Adventurers',
           'Names', 'Male Names', 'Female Names')

# Keys of a scraped entry that are not the race's own traits. The heritage keys are one arbitrary
# row of the page's variant-heritage table (a winter-hag changeling, a rimesoul undine), and the
# named ones are traits only that variant has: left in, a requirement for "Mist Affinity" would be
# met by every undine.
_DROP = frozenset({
    'Source', 'Monster Entry', 'CL', 'Price', 'Requirements', 'Skill', 'Cost',
    'Ancestry', 'Typical Alignment', 'Ability Modifiers', 'Alternate Skill Modifiers',
    'Alternate Spell-Like Ability', 'Awakened Hag Heritage', 'Pyrophile', 'Mist Affinity',
    'Ice Affinity',
})
_LEVEL_ROW = re.compile(r'^\d+(?:st|nd|rd|th) Level$')
_RACE_POINTS = re.compile(r'\s*\(\d+ RP\)$')
_CITATION = re.compile(r"(?<=[.)])[A-Z][A-Za-z' -]*pg\. \d+(?:,[A-Za-z' -]*pg\. \d+)*$")
_ABILITY = re.compile(r'([+-]\d+) (Strength|Dexterity|Constitution|Intelligence|Wisdom|Charisma)\b')

# (race, key): [(what the scrape has, what the page says)]. Each `old` must be found exactly once.
FIXES = {
    ('Gathlain', 'Spell-Like Abilities'): [('1/day\u2014,(caster', '1/day\u2014entangle, feather step (caster')],
    ('Gathlain', 'Sorcerer'): [('verdantbloodlines', 'verdant bloodlines')],
    ('Ghoran', 'Natural Magic (Sp)'): [
        ('1/day\u2014,(created berries bud from the ghoran\'s own body), and.',
         '1/day\u2014detect poison, goodberry (created berries bud from the ghoran\'s own body), '
         'and purify food and drink.')],
    ('Ghoran', 'Witch'): [('using,, and similar', 'using dispel magic, break enchantment, and similar')],
    ('Skinwalker', 'Spell-Like Ability'): [('usespeak with animalsonce', 'use speak with animals once')],
    ('Svirfneblin', 'Svirfneblin Magic'): [
        ('constant\u2014; 1/day\u2014,,;', 'constant\u2014nondetection; 1/day\u2014blindness/deafness, blur, disguise self;')],
    ('Triton', 'Spell-Like Ability'): [('can castonce per day', "can cast summon nature's ally II once per day")],
    ('Undine', 'Spell-Like Ability'): [('can castonce per day', 'can cast hydraulic push once per day')],
    ('Vine Leshy', 'Pass without Trace'): [('haveas a constant', 'have pass without trace as a constant')],
    ('Vine Leshy', 'Change Shape'): [('similar to. In', 'similar to tree shape. In')],
    ('Vine Leshy', 'Plantspeech'): [('a continualspell', 'a continual speak with plants spell')],
    ('Yaddithian', 'Defensive Abilities'): [('theno breathability', 'the no breath ability')],
}

# Whole values the scrape got wrong or does not have. `after` names the key the new one follows
# (None: first of the traits, i.e. where the ability line belongs).
SET = {
    # The scrape kept one hag heritage's version; the base race picks by the mother's hag type.
    ('Changeling', 'Hag Racial Trait', 'Normal Speed'):
        "The changeling inherits one racial trait from her mother's hag type: Crawling Skin (blood "
        "hag), Dead Eyes (mute hag), Frostlaced Flesh (winter hag), Green Widow (green hag), "
        "Hulking Changeling (annis hag), Into the Wind (storm hag), Moon Daughter (moon hag) or "
        "Sea Lungs (sea hag).",
    ('Merfolk', 'Medium', '+2 Dexterity, +2 Constitution, +2 Charisma'):
        'Merfolk are Medium creatures and have no bonuses or penalties due to their size.',
    # The page lists the modifiers without a sentence, and no type: Bestiary 6 has it an aberration.
    ('Yaddithian', '+2 Constitution, +2 Intelligence, -2 Wisdom', None):
        'Yaddithians gain +2 Constitution, +2 Intelligence and -2 Wisdom.',
    ('Yaddithian', 'Aberration', '+2 Constitution, +2 Intelligence, -2 Wisdom'):
        'Yaddithians are aberrations.',
}

# race: (source, age [base, dice], height in inches [base, dice], weight in lbs [base, dice])
VITALS = {
    'Aquatic Elf': ('EST', [10, '20d10'], [53, '2d10'], [75, '3d31']),      # the Elf row
    'Changeling':  ('ARG', [15, '5d6'],   [62, '2d4'],  [85, '2d20']),
    'Gathlain':    ('EST', [20, '5d20'],  [30, '2d4'],  [25, '2d6']),
    'Ghoran':      ('EST', [2, '3d6'],    [58, '2d10'], [110, '3d31']),     # a body lasts ~20 years
    'Gillman':     ('ARG', [20, '5d8'],   [56, '2d10'], [102, '2d50']),
    'Grippli':     ('ARG', [12, '5d6'],   [18, '2d4'],  [22, '2d4']),
    'Locathah':    ('EST', [10, '5d6'],   [56, '2d8'],  [150, '2d40']),
    'Merfolk':     ('ARG', [15, '5d8'],   [69, '2d10'], [140, '2d50']),
    'Nagaji':      ('ARG', [20, '5d8'],   [68, '2d10'], [170, '2d70']),
    'Sahuagin':    ('EST', [10, '5d6'],   [74, '2d10'], [200, '2d50']),
    'Skinwalker':  ('EST', [15, '5d8'],   [58, '2d10'], [120, '4d31']),     # as a human
    'Strix':       ('ARG', [12, '4d6'],   [63, '2d8'],  [120, '2d40']),
    'Svirfneblin': ('ARG', [40, '9d6'],   [35, '2d4'],  [32, '2d4']),
    'Syrinx':      ('EST', [18, '5d6'],   [60, '2d10'], [95, '3d31']),
    'Triaxian':    ('EST', [15, '5d8'],   [58, '2d10'], [115, '4d31']),     # as a human
    'Triton':      ('EST', [20, '5d20'],  [62, '2d10'], [130, '2d50']),
    'Vanara':      ('ARG', [14, '5d6'],   [53, '2d8'],  [98, '2d40']),
    'Vine Leshy':  ('EST', [1, '4d10'],   [30, '2d4'],  [25, '2d6']),
    'Vishkanya':   ('ARG', [15, '5d6'],   [62, '2d8'],  [80, '2d40']),
    'Wyrwood':     ('EST', [1, '10d20'],  [38, '2d4'],  [35, '2d6']),
    'Wyvaran':     ('EST', [12, '5d6'],   [66, '2d10'], [150, '2d50']),
    'Yaddithian':  ('EST', [100, '10d100'], [66, '2d10'], [160, '2d50']),
}
# Land speed where the entry does not state "base speed of N feet" in a speed trait of its own.
LAND_SPEED = {'Ghoran': 30, 'Merfolk': 5, 'Triaxian': 30, 'Triton': 5}
ABILITY_KEYS = {'Strength': 'str', 'Dexterity': 'dex', 'Constitution': 'con',
                'Intelligence': 'int', 'Wisdom': 'wis', 'Charisma': 'cha'}


def scraped():
    """{race: its scraped entry}, from the fragments of races_json_missing_data.json."""
    text = (JSON_DIR / 'races_json_missing_data.json').read_text(encoding='utf-8')
    decoder, found, at = json.JSONDecoder(), {}, 0
    while True:
        brace = text.find('{', at)
        if brace < 0:
            return found
        try:
            block, at = decoder.raw_decode(text, brace)
        except ValueError:
            at = brace + 1
            continue
        for name, entry in block.items():
            if isinstance(entry, dict) and any('Languages' == key for key in entry):
                found.setdefault(name, entry)


def tidy_key(key, race):
    key = _RACE_POINTS.sub('', key.replace('\u2013', '-')).strip()
    return 'Adventurers' if key.endswith(' Adventurers') else key


def tidy_value(value):
    if not isinstance(value, str):
        return value
    value = re.sub(r'^\s*:\s*', '', value)
    value = re.sub(r'\u2013(?=\d)', '-', value)
    return _CITATION.sub('', value).strip()


def clean(race, raw, classes):
    """The scraped entry in the order the generator reads one: flavour, the ability line, the
    traits down to Languages, then the favoured-class options and the subraces."""
    entry = {}
    for key, value in raw.items():
        if key in _DROP or _LEVEL_ROW.match(key):
            continue
        entry[tidy_key(key, race)] = tidy_value(value)

    if race == 'Vine Leshy':                         # a crafting block ran into the Names text
        entry['Names'] = entry['Names'].split('For more information about growing leshys')[0].strip()

    for (owner, key), swaps in FIXES.items():
        if owner != race:
            continue
        for old, new in swaps:
            if entry[key].count(old) != 1:
                raise SystemExit(f'{race} / {key}: expected one {old!r}, found {entry[key].count(old)}')
            entry[key] = entry[key].replace(old, new)

    for (owner, key, after), value in SET.items():
        if owner != race:
            continue
        entry.pop(key, None)
        rebuilt, placed = {}, False
        if after is None:
            first_trait = next(k for k in entry if k not in FLAVOUR)
        for existing, held in entry.items():
            if after is None and existing == first_trait:
                rebuilt[key], placed = value, True
            rebuilt[existing] = held
            if after is not None and existing == after:
                rebuilt[key], placed = value, True
        if not placed:
            raise SystemExit(f'{race}: nowhere to put {key!r} (after {after!r})')
        entry = rebuilt

    keys = list(entry)
    if 'Languages' not in keys or not any(_ABILITY.search(key) for key in keys):
        raise SystemExit(f'{race}: no ability line or no Languages')
    languages = keys.index('Languages')
    options = [key for key in keys[languages + 1:] if key.lower() in classes]
    tail = [key for key in keys[languages + 1:] if key == 'Subraces']
    stray = [key for key in keys[languages + 1:] if key not in options and key not in tail]
    if stray:
        raise SystemExit(f'{race}: keys after Languages that are neither a class nor Subraces: {stray}')
    order = ([key for key in keys[:languages + 1] if key in FLAVOUR]
             + [key for key in keys[:languages + 1] if key not in FLAVOUR] + options + tail)
    return {key: entry[key] for key in order}


def ability_mods(entry):
    line = next(key for key in entry if _ABILITY.search(key))
    return {ABILITY_KEYS[name]: int(amount) for amount, name in _ABILITY.findall(line)}


def size_of(entry):
    return next((key for key in entry if key in ('Small', 'Medium', 'Large')), 'Medium')


def land_speed(race, entry):
    if race in LAND_SPEED:
        return LAND_SPEED[race]
    for key in ('Normal Speed', 'Slow Speed', 'Slow'):
        hit = re.search(r'(?:base|land) speed of (?:only )?(\d+) feet', str(entry.get(key, '')))
        if hit:
            return int(hit.group(1))
    raise SystemExit(f'{race}: no land speed found; add it to LAND_SPEED')


def vital_row(race, entry):
    _source, age, height, weight = VITALS[race]
    line = next(key for key in entry if _ABILITY.search(key))
    speaks = re.search(r'(?:begin play speaking|speak) (.*?)(?:\.|$)', entry['Languages'])
    spoken = [word.strip() for word in re.split(r',| and ', speaks.group(1) if speaks else 'Common')
              if word.strip() and word.strip()[0].isupper()]
    traits = keys_between(entry)
    return {
        'age': age, 'height': height, 'weight': weight, 'size': size_of(entry),
        'speed': land_speed(race, entry),
        'traits': traits,
        'languages': spoken or ['Common'],
        'ability scores': {name: f'{int(amount):+d}' for amount, name in _ABILITY.findall(line)},
    }


def keys_between(entry):
    """The trait names: after the ability line, down to (not including) Languages."""
    keys = list(entry)
    start = next(i for i, key in enumerate(keys) if _ABILITY.search(key))
    return keys[start + 1:keys.index('Languages')]


# --------------------------------------------------------------------------- #
# Writing. Both files are hand-laid-out, so a race is spliced into the text rather than the whole
# file being dumped again: the diff is the 23 races and nothing else.
# --------------------------------------------------------------------------- #
def _object_span(text, name, indent):
    """(start of the key's line, end of its object) for `name` at that indent, or None."""
    hit = re.search(rf'^{indent}{re.escape(json.dumps(name, ensure_ascii=False))}: *\{{', text, re.M)
    if not hit:
        return None
    _value, end = json.JSONDecoder().raw_decode(text, hit.end() - 1)
    return hit.start(), end


def upsert(text, name, block, indent, parent_close):
    """`text` with `name`'s object replaced by `block`, or added as the last one before the
    closing brace at `parent_close`."""
    span = _object_span(text, name, indent)
    if span:
        return text[:span[0]] + block + text[span[1]:]
    last = len(text[:parent_close].rstrip())
    return text[:last] + ',\n' + block + text[last:]


def entry_block(name, entry):
    body = json.dumps(entry, indent=2, ensure_ascii=False).replace('\n', '\n  ')
    return f'  {json.dumps(name, ensure_ascii=False)}: {body}'


def vital_block(name, row):
    lines = [f'    {json.dumps(name)}: {{']
    for key in ('age', 'height', 'weight', 'size', 'speed', 'traits', 'languages'):
        lines.append(f'        {json.dumps(key)}: {json.dumps(row[key], ensure_ascii=False)},')
    lines.append('        "ability scores": {')
    scores = list(row['ability scores'].items())
    lines += [f'            {json.dumps(k)}: {json.dumps(v)}{"," if i < len(scores) - 1 else ""}'
              for i, (k, v) in enumerate(scores)]
    lines += ['        }', '    }']
    return '\n'.join(lines)


def stat_table_text(table):
    width = max(len(name) for name in table) + 3
    rows = [f'  {json.dumps(name) + ":":<{width}} {{ ' + ', '.join(f'"{k}": {v}' for k, v in mods.items()) + ' }'
            for name, mods in table.items()]
    return '{\n' + ',\n'.join(rows) + '\n}\n'


def settle(path, text, check):
    """Write `text`, or under --check say whether the file already holds it. Parsed first: a
    splice that broke the JSON must never reach the disk."""
    json.loads(text)
    same = path.read_text(encoding='utf-8') == text
    if check:
        print(f'  {path.name}: {"up to date" if same else "WOULD CHANGE"}')
    elif not same:
        path.write_text(text, encoding='utf-8', newline='\n')
    return same


def main(argv):
    check = '--check' in argv
    classes = {name.lower() for name in json.loads((JSON_DIR / 'class_data.json').read_text(encoding='utf-8'))}
    source = scraped()
    missing = [race for race in RACES if race not in source]
    if missing:
        raise SystemExit(f'not in races_json_missing_data.json: {missing}')
    entries = {race: clean(race, source[race], classes) for race in RACES}

    # The one existing key the module could never match: it looks its race item up by exact name.
    rename = ('"Monkey goblin": {', '"Monkey Goblin": {')

    playable_path = JSON_DIR / 'PlayableRaces.json'
    playable = playable_path.read_text(encoding='utf-8').replace(*rename)
    for race in RACES:
        start = playable.index('{', playable.index('"NonCore"'))
        _group, close = json.JSONDecoder().raw_decode(playable, start)
        playable = upsert(playable, race, entry_block(race, entries[race]), '  ', close - 1)

    vitals_path = JSON_DIR / 'races.json'
    vitals = vitals_path.read_text(encoding='utf-8').replace(*rename)
    already = json.loads(vitals)
    for race in RACES:
        if race not in VITALS:                       # Undine: the table has had its row all along
            if race not in already:
                raise SystemExit(f'{race}: no row in races.json and none in VITALS')
            continue
        vitals = upsert(vitals, race, vital_block(race, vital_row(race, entries[race])), '    ',
                        vitals.rstrip().rindex('}'))

    stat_path = JSON_DIR / 'racial_stat_changes.json'
    stats = json.loads(stat_path.read_text(encoding='utf-8'))
    for race in RACES:
        stats[race] = ability_mods(entries[race])
    core = list(json.loads(playable)['Core'])
    stats = {name: stats[name] for name in [n for n in stats if n in core]
             + sorted(n for n in stats if n not in core)}

    same = [settle(playable_path, playable, check), settle(vitals_path, vitals, check),
            settle(stat_path, stat_table_text(stats), check)]
    roster = json.loads(playable)
    estimated = sorted(race for race, row in VITALS.items() if row[0] == 'EST')
    print(f'{len(RACES)} races {"checked" if check else "written"}; '
          f'{len(roster["Core"]) + len(roster["NonCore"])} playable in all. Age, height and weight '
          f'are ESTIMATES (no published table) for {len(estimated)}: {", ".join(estimated)}')
    return 0 if (all(same) or not check) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
