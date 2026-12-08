"""Is a character proficient with something a feat names?

    proficient('sling', classes={'druid': 3}, race='elf', holds=facts.holds)  ->  True / False / None

One question, three answers: True, False, or None for words this module cannot place ("a skith",
"emplacement tower shields"). None is the honest one: the caller leaves such a requirement unread
instead of guessing.

WHERE THE ANSWER COMES FROM
    weapons   json/weapon_proficiency.json (derived from each class's proficiency prose by
              scripts/build/build_weapon_proficiency.py) and json/weapons_data.json (which weapons
              are simple, martial or exotic, and which are melee)
    armor     json/armor_proficiency.json (derived the same way; the table the gear choosers obey)
    race      the race's own "Weapon Familiarity" trait in PlayableRaces.json
    feats     Martial / Exotic Weapon Proficiency, the armor and shield proficiency feats

A proficiency FEAT is believed without asking which weapon it was taken for: the generator does
not record that (see `requirements.Facts.holds`), so the alternative is that it never counts.
"""
import json
import re
from pathlib import Path

from . import names

_JSON = Path(__file__).resolve().parents[2] / 'json'
_cache = {}

# The weapon the feat itself is taken for, whichever that turns out to be: a character is
# proficient with something, and the generator settles the choice on a weapon it can use.
_ITS_OWN_WEAPON = frozenset({'weapon', 'weapons', 'selected weapon', 'chosen weapon',
                             "your deity's favored weapon", "deity's favored weapon"})
_ARMOR_LADDER = ('L', 'M', 'H')
_ARMOR_WORDS = {'light armor': 'L', 'light armors': 'L', 'medium armor': 'M', 'heavy armor': 'H', 'armor': 'L'}
_SHIELD_LADDER = ('buckler', 'shield', 'tower')
_SHIELD_WORDS = {'buckler': 'buckler', 'bucklers': 'buckler', 'shield': 'shield', 'shields': 'shield',
                 'tower shield': 'tower', 'tower shields': 'tower'}
_ARMOR_FEATS = {'L': 'light armor proficiency', 'M': 'medium armor proficiency', 'H': 'heavy armor proficiency'}
_SHIELD_FEATS = {'buckler': 'shield proficiency', 'shield': 'shield proficiency', 'tower': 'tower shield proficiency'}
# A kind of weapon a requirement names by a word: any ONE of these will do.
_GROUPS = {
    'bows': ('Longbow', 'Shortbow'), 'bow': ('Longbow', 'Shortbow'),
    'hammer': ('Warhammer', 'Light hammer'), 'hammers': ('Warhammer', 'Light hammer'),
    'double weapons': ('Quarterstaff',), 'double weapon': ('Quarterstaff',),
}
# A weapon the prose names the other way round from the weapon table.
_ALIASES = {'armor spikes': 'spiked armor'}
_FIREARMS = frozenset({'firearm', 'firearms', 'one-handed firearms', 'two-handed firearms'})
_ARTICLE = re.compile(r'^(?:the|an?|all|any|one or more|at least one|one)\s+')


def _load(name):
    if name not in _cache:
        _cache[name] = json.loads((_JSON / name).read_text(encoding='utf-8'))
    return _cache[name]


def weapons():
    """{weapon as written, lower-cased: (kind, melee)} where kind is 'simple', 'martial' or
    'exotic'. A name the data inverts ("Dorn-dergar, dwarven") is listed both ways round."""
    if 'weapons' not in _cache:
        out = {}
        for kind, group in _load('weapons_data.json').items():
            if kind.lower() not in ('simple', 'martial', 'exotic'):
                continue
            for name, entry in group.items():
                melee = str((entry or {}).get('category', '')).lower() != 'ranged'
                lowered = name.lower()
                out.setdefault(lowered, (kind.lower(), melee, name))
                if ', ' in lowered:
                    head, tail = lowered.split(', ', 1)
                    out.setdefault(f'{tail} {head}', (kind.lower(), melee, name))
        _cache['weapons'] = out
    return _cache['weapons']


def _rows(classes):
    table = _load('weapon_proficiency.json')['classes']
    return [row for row in (table.get(name) or table.get(names.base_class(name)) for name in classes) if row]


def _armor_rows(classes):
    table = _load('armor_proficiency.json')['classes']
    return [row for row in (table.get(name) or table.get(names.base_class(name)) for name in classes) if row]


def _familiar(race):
    """The race's Weapon Familiarity text, lower-cased ('' when it has none)."""
    entry = names.races().get(str(race or '').lower()) or {}
    return ' '.join(str(entry.get('Weapon Familiarity') or '').lower().split())


def _weapon(key, classes, race, holds):
    kind, melee, name = weapons()[key]
    rows = _rows(classes)
    if any(name in row['weapons'] for row in rows):
        return True
    said = _familiar(race)
    singular = key[:-1] if key.endswith('s') else key
    if said and re.search(r'(?<![a-z-])' + re.escape(singular) + r'e?s?(?![a-z-])', said.split(', and treat')[0].split(' and treat')[0]):
        return True
    # "...treat any weapon with the word 'dwarven' in its name as a martial weapon."
    word = re.search(r'the word ["\']?([a-z]+)', said)
    if kind == 'exotic' and word and word.group(1) in key.split():
        kind = 'martial'
    if kind == 'simple':
        return any(row['simple'] for row in rows) or holds('simple weapon proficiency')
    if kind == 'martial':
        return (any(row['martial'] == 'all' or (row['martial'] == 'melee' and melee) for row in rows)
                or holds('martial weapon proficiency'))
    return holds('exotic weapon proficiency')


def proficient(what, classes, race, holds):
    """True / False / None (cannot be placed) for a proficiency a requirement names.

    `classes` is the character's class names, `race` its race, `holds(feat name)` whether it holds
    a feat. "A or B" is met by either."""
    text = _ARTICLE.sub('', ' '.join(str(what or '').lower().split()))
    if ' or ' in text:
        answers = [proficient(part, classes, race, holds) for part in text.split(' or ')]
        return True if any(answer is True for answer in answers) else None if None in answers else False
    text = _ALIASES.get(text, text)
    if text in _ITS_OWN_WEAPON:
        return True
    if text in _ARMOR_WORDS:
        want = _ARMOR_LADDER.index(_ARMOR_WORDS[text])
        have = max([_ARMOR_LADDER.index(row['armor']) for row in _armor_rows(classes) if row.get('armor')] or [-1])
        return have >= want or holds(_ARMOR_FEATS[_ARMOR_LADDER[want]])
    if text in _SHIELD_WORDS:
        want = _SHIELD_LADDER.index(_SHIELD_WORDS[text])
        have = max([_SHIELD_LADDER.index(row['shield']) for row in _armor_rows(classes)
                    if row.get('shield') in _SHIELD_LADDER] or [-1])
        return have >= want or holds(_SHIELD_FEATS[_SHIELD_LADDER[want]])
    if text == 'martial weapons':
        return any(row['martial'] == 'all' for row in _rows(classes))
    if text == 'simple weapons':
        return any(row['simple'] for row in _rows(classes))
    # "Martial weapon proficiency" with no weapon named: proficient with martial weapons at all.
    if text in ('martial weapon', 'simple weapon', 'exotic weapon'):
        kind = text.split()[0]
        granted = any(row['martial'] if kind == 'martial' else row['simple'] if kind == 'simple' else False
                      for row in _rows(classes))
        return bool(granted) or holds(f'{kind} weapon proficiency')
    if text in _FIREARMS:
        return any(row['firearms'] for row in _rows(classes)) or holds('exotic weapon proficiency')
    if text in _GROUPS:
        return any(_weapon(name.lower(), classes, race, holds) for name in _GROUPS[text])
    for key in (text, text[:-1] if text.endswith('s') else text):
        if key in weapons():
            return _weapon(key, classes, race, holds)
    return None
