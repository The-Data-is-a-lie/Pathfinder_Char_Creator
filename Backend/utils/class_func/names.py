"""The names a requirement can refer to, and who has them.

A prerequisite says "fervor class feature", "drunken ki class feature", "keen senses racial trait",
"fey". Whether a character meets it depends on knowing what the name IS: fervor is something a
warpriest gains at 2nd level; drunken ki belongs to the Drunken Master archetype of the monk; keen
senses is a trait a few races list; fey is a creature type no playable race has.

That knowledge was in three places that did not agree. The text matcher seeded every top-level key
of a class's data into its word pool, so a feature was "held" at 1st level whatever level grants
it and an archetype's features were held by nobody. The prose reader had a vocabulary of its own.
The typed checker asked the word pool. This module is the one place the names are read from the
data, and BOTH the reader (`scripts/build/build_requirements.py`) and the character's facts
(`requirements.Facts`) ask it, so they cannot disagree about a name.

Everything here is read from the data files and cached for the process. It parses no prerequisite
prose and looks at no character.
"""
import json
import re
from pathlib import Path

_JSON = Path(__file__).resolve().parents[2] / 'json'

# Keys of a class's data that describe the class rather than name something it can do.
_CLASS_META = frozenset({
    'main_stat', 'main_stat_2', 'manifesting_stat', 'bab', 'casting level', 'hit die', 'role',
    'alignment', 'parent class(es)', 'starting wealth', 'skill points at each level',
    'weapon and armor proficiency', 'class skills', 'bonus languages', 'spells',
})
# Keys of an archetype's body that are not features it grants.
_ARCHETYPE_META = frozenset({'source', 'class skills', 'weapon and armor proficiency', 'alignment',
                             'bonus feats', 'spells', 'skills'})

CREATURE_TYPES = ('aberration', 'animal', 'construct', 'dragon', 'fey', 'humanoid', 'magical beast',
                  'monstrous humanoid', 'ooze', 'outsider', 'plant', 'undead', 'vermin')

_SUFFIX = re.compile(r'\s*\((?:su|ex|sp)(?: or (?:su|ex|sp))?\)\s*$')
_GAINED_AT = re.compile(r'\bat (\d+)(?:st|nd|rd|th) level\b')

_cache = {}


def norm(name):
    """A name's lookup key: lower-cased, the (Su) / (Ex) / (Sp) tag dropped, whitespace collapsed."""
    text = _SUFFIX.sub('', str(name if name is not None else '').lower().replace('’', "'"))
    return re.sub(r'\s+', ' ', text).strip()


def spellings(name):
    """The lookup keys to try for a name: itself, and its plural or singular ("rage power" names
    the barbarian's "rage powers")."""
    key = norm(name)
    out = [key]
    out.append(key[:-1] if key.endswith('s') else key + 's')
    return [candidate for candidate in out if candidate]


def base_class(name):
    return str(name).lower().replace(' (unchained)', '').strip()


def _load(rel):
    return json.loads((_JSON / rel).read_text(encoding='utf-8'))


def races():
    """{race name, lower-cased: its PlayableRaces entry} for every race the generator can roll."""
    if 'races' not in _cache:
        table = _load('PlayableRaces.json')
        _cache['races'] = {str(name).lower(): entry for group in table.values()
                           if isinstance(group, dict) for name, entry in group.items()}
    return _cache['races']


def _race_like():
    """Names that are races, playable or not: a class lists a favoured-class option under each
    race's name, and those keys are not class features."""
    if 'race_like' not in _cache:
        names = set(races())
        for rel in ('races.json', 'CoreRaces.json', 'NonCoreRaces.json', 'races_json_missing_data.json'):
            try:
                data = _load(rel)
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                names |= {str(name).lower() for name in data}
        _cache['race_like'] = names
    return _cache['race_like']


def class_features():
    """{feature key: [(class, level gained)]} from class_data.json and the per-class files.

    The level is read from the feature's own text where it opens with "At Nth level"; a feature
    that does not say is taken to be there from 1st. That is the generator's own data, read more
    carefully than seeding every key at 1st level did.
    """
    if 'class_features' not in _cache:
        out = {}
        skip = _race_like()
        for cls, entry in _load('class_data.json').items():
            for key, text in entry.items():
                name = norm(key)
                if not isinstance(text, str) or name in _CLASS_META or name in skip:
                    continue
                gained = _GAINED_AT.search(text[:90].lower())
                out.setdefault(name, []).append((cls.lower(), int(gained.group(1)) if gained else 1))
        # The top-level keys of a class's own file are things that class chooses from ("terrors"
        # for the dread, "discoveries" for the alchemist): a requirement names the bucket.
        for path in sorted((_JSON / 'class_data').glob('*.json')):
            cls = path.stem.lower()
            if cls.startswith('all_'):
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except ValueError:
                continue
            for key in (data if isinstance(data, dict) else {}):
                name = norm(key)
                if name and name not in _CLASS_META and not any(owner == cls for owner, _l in out.get(name, [])):
                    out.setdefault(name, []).append((cls, 1))
        _cache['class_features'] = out
    return _cache['class_features']


def archetype_features():
    """{feature key: [(class, archetype)]} for what an archetype GRANTS: the keys of its body that
    its class does not already have (a key the class has too is a feature the archetype alters)."""
    if 'archetype_features' not in _cache:
        out = {}
        known = class_features()
        for cls, group in _load('archetypes.json').items():
            owner = base_class(cls)
            for archetype, body in (group if isinstance(group, dict) else {}).items():
                for key in (body if isinstance(body, dict) else {}):
                    name = norm(key)
                    if not name or name in _ARCHETYPE_META:
                        continue
                    if any(base_class(c) == owner for c, _level in known.get(name, [])):
                        continue
                    out.setdefault(name, []).append((owner, norm(archetype.replace('_', ' '))))
        _cache['archetype_features'] = out
    return _cache['archetype_features']


def archetypes():
    """{archetype key: [class]} for every archetype in archetypes.json."""
    if 'archetypes' not in _cache:
        out = {}
        for cls, group in _load('archetypes.json').items():
            for archetype in (group if isinstance(group, dict) else {}):
                out.setdefault(norm(archetype.replace('_', ' ')), []).append(base_class(cls))
        _cache['archetypes'] = out
    return _cache['archetypes']


# Class features a requirement asks for by SIZE ("sneak attack +3d6"): per class that has the
# feature, (the class level of its first die, class levels per further die). The class data says
# this only in prose ("1d6 at 3rd level, and increases by 1d6 every 3 levels thereafter").
SCALED_FEATURES = {
    'sneak attack': {'rogue': (1, 2), 'ninja': (1, 2), 'slayer': (3, 3)},
    # "channel energy 4d6". The warpriest channels for its fervor dice (1d6 at 2nd, +1d6 per three
    # levels), and only from 4th: every size a feat asks for (2d6 and up) falls after that.
    'channel energy': {'cleric': (1, 2), 'warpriest': (2, 3)},
    'psychic strike': {'soulknife': (3, 4)},
    'deadly strike': {'stalker': (1, 4)},
}


def scaled_feature_levels(feature, dice):
    """[(class, class level)] at which each class's `feature` reaches `dice` dice; [] when the
    feature is not one that scales by dice."""
    return [(cls, first + step * (int(dice) - 1))
            for cls, (first, step) in SCALED_FEATURES.get(norm(feature), {}).items()]


def discipline_key(name):
    """A martial discipline's comparison key: case and apostrophes dropped, as
    `path_of_war._dnorm` does ("Fool's Errand" and "fools errand" are one discipline)."""
    return re.sub(r'\s+', ' ', str(name or '').lower().replace("'", '').replace('\u2019', '').strip())


def disciplines():
    """{comparison key: display name} of every martial discipline in the data."""
    if 'disciplines' not in _cache:
        from urllib.parse import unquote
        table = _load('class_data/path_of_war/Martial_Disciplines.json')
        shown = [re.sub(r'\s+', ' ', unquote(str(key)).replace('_', ' ').strip()) for key in table]
        _cache['disciplines'] = {discipline_key(name): name for name in shown}
    return _cache['disciplines']


# --------------------------------------------------------------------------- #
# Skills
# --------------------------------------------------------------------------- #
# A skill a requirement names under another word. Jump is 3.5's name for what Acrobatics does.
_SKILL_ALIASES = {'jump': 'acrobatics', 'knowledge arcane': 'knowledge arcana'}
# Ranked as ONE skill by the generator, whatever the requirement puts in the brackets.
_ONE_KEY = ('craft', 'perform')


def skills():
    """The skills the generator ranks (`data.skills`): the only ones a sheet can show ranks in."""
    if 'skills' not in _cache:
        from utils import data
        _cache['skills'] = tuple(data.skills)
    return _cache['skills']


# The word a requirement puts after a class option to say what list it is from ("delayed bomb
# alchemist discovery", "kinetic blade wild talent"), and the word the class files put after one
# ("Sniper Style", "Mobile Blast Infusion"). Longest first.
_OPTION_WORDS = (' alchemist discovery', ' utility wild talent', ' infusion wild talent', ' vigilante talent',
                 ' rogue talent', ' magus arcana', ' combat style', ' warrior path', ' wild talent',
                 ' blade skill', ' rage power', ' ninja trick', ' discovery', ' infusion', ' element',
                 ' arcana', ' method', ' style', ' path', ' hex')


def _bare_option(name):
    for word in _OPTION_WORDS:
        if name.endswith(word) and len(name) > len(word):
            return name[:-len(word)].strip()
    return name


def class_options():
    """{option key: [(class, bucket)]} for everything a class CHOOSES from a list of its own: the
    options of each bucket in json/class_data/<class>.json (discoveries, arcana, wild talents,
    rage powers, combat styles, ...)."""
    if 'class_options' not in _cache:
        out = {}
        for path in sorted((_JSON / 'class_data').glob('*.json')):
            cls = path.stem.lower()
            if cls.startswith('all_'):
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except ValueError:
                continue
            for bucket, body in (data if isinstance(data, dict) else {}).items():
                for option in (body if isinstance(body, dict) else {}):
                    key = norm(option)
                    if key and not key.isdigit():
                        out.setdefault(key, []).append((cls, norm(bucket)))
        _cache['class_options'] = out
        bare = {}
        for key in out:
            bare.setdefault(_bare_option(key), []).append(key)
        _cache['class_options_bare'] = bare
    return _cache['class_options']


def option_key(text):
    """The class files' own key for the option a requirement names ("delayed bomb alchemist
    discovery" is the alchemist's 'delayed bomb'; "sniper combat style" the marksman's 'sniper
    style'), or None when no class file has it or the words fit more than one."""
    table, wanted = class_options(), norm(text)
    if wanted in table:
        return wanted
    bare = _bare_option(wanted)
    found = set(_cache['class_options_bare'].get(bare) or ())
    if bare in table:
        found.add(bare)
    # "sniper combat style" fits both the marksman's "Sniper Style" and a talent named "Sniper":
    # two answers is no answer, and a person reads it.
    return found.pop() if len(found) == 1 else None


def languages():
    """The languages the generator can give a character (`data.languages`), lower-cased."""
    if 'languages' not in _cache:
        from utils import data
        _cache['languages'] = tuple(str(name).lower() for name in data.languages)
    return _cache['languages']


# HOW a class casts. A requirement asks it three ways: "able to prepare 5th-level spells", "able
# to spontaneously cast spells", and "a class whose spellcasting relies on a limited list of spells
# known". The class data says it only in prose. A class in neither list (the alchemist and the
# investigator, whose extracts are not spells; a class nobody has classified) meets neither.
PREPARED_CASTERS = frozenset({
    'adept', 'antipaladin', 'arcanist', 'cleric', 'druid', 'magus', 'paladin', 'ranger', 'shaman',
    'warpriest', 'witch', 'wizard'})
SPONTANEOUS_CASTERS = frozenset({
    'bard', 'bloodrager', 'hunter', 'inquisitor', 'medium', 'mesmerist', 'occultist', 'oracle',
    'psychic', 'skald', 'sorcerer', 'spiritualist', 'summoner'})


def casting_mode(cls):
    """'prepared', 'spontaneous' or None for a class name (an Unchained class casts as its base)."""
    cls = base_class(str(cls).lower())
    return 'prepared' if cls in PREPARED_CASTERS else 'spontaneous' if cls in SPONTANEOUS_CASTERS else None


def _one_skill(text, carried=None):
    """([keys], base) for ONE skill name; [] when it is not a skill the generator ranks."""
    known = skills()
    text = re.sub(r'^(?:any (?:one )?|one )', '', text).strip()
    text = re.sub(r'\s+skills?$', '', text).strip()
    if text.startswith('(') and carried:                       # "... or (planes)"
        text = f'{carried} {text}'
    hit = re.fullmatch(r'([a-z ]+?) ?\((.+)\)', text)
    base, inner = (hit.group(1).strip(), hit.group(2).strip()) if hit else (text, None)
    if base in _ONE_KEY:
        return [base], base
    if base == 'knowledge':
        every = [key for key in known if key.startswith('knowledge ')]
        if inner is None or inner in ('any', 'any one', 'all'):
            return every, base
        fields = [part.strip() for part in re.split(r',|\bor\b|\band\b', inner) if part.strip()]
        keys = [_SKILL_ALIASES.get(f'knowledge {field}', f'knowledge {field}') for field in fields]
        return (keys if keys and all(key in known for key in keys) else []), base
    if inner is None:
        key = _SKILL_ALIASES.get(text, text)
        # Profession is a key of the allocator, but ranks there are Always Improving's alone.
        return ([key] if key in known and key != 'profession' else []), None
    return [], None


def skill_keys(text):
    """The skill(s) a requirement's skill name means, as the generator's own keys; [] when it
    names anything the generator does not rank.

    One key for an ordinary skill ('Knowledge (arcana)' -> 'knowledge arcana'; 'Craft (alchemy)' ->
    'craft', which the generator ranks as one skill). Several when ANY of them will do ('Knowledge
    (nature or planes)', 'Perform (dance) or Bluff', 'any Knowledge skill'). Profession is never
    here: it has its own rank pool, and Knowledge (martial), Autohypnosis and the like are skills
    no sheet the generator writes can show.
    """
    text = re.sub(r'^(?:and|or) ', '', norm(text))
    out, carried = [], None
    for part in re.split(r'\s+or\s+(?![^(]*\))', text):
        keys, base = _one_skill(part.strip(), carried)
        if not keys:
            return []
        carried = base or carried
        out += [key for key in keys if key not in out]
    return out


def feature_key(name):
    """The registry key a class-feature name resolves to (a class's or an archetype's), or None."""
    for candidate in spellings(name):
        if candidate in class_features() or candidate in archetype_features():
            return candidate
    return None


# A sense a race states inside a trait named "Senses" ("Tengus have low-light vision") rather than
# as a trait of its own. A requirement for the sense is met either way.
_SENSES = (('darkvision', re.compile(r'\bdarkvision\b')), ('low-light vision', re.compile(r'\blow-?light vision\b')))


def race_traits(race):
    """The racial trait names a playable race lists, lower-cased."""
    entry = races().get(str(race).lower())
    if not isinstance(entry, dict):
        return set()
    traits = {norm(key) for key in entry}
    stated = str(entry.get('Senses') or '').lower()
    return traits | {sense for sense, said in _SENSES if said.search(stated)}


# A race whose type trait is named for its SUBTYPE: the vine leshy's reads "Leshy: plants with the
# leshy subtype".
_TYPE_OF_SUBTYPE = {'leshy': 'plant'}


def race_type(race):
    """A playable race's creature type. A race states it as a trait named for the type ('Fey',
    'Construct', 'Monstrous Humanoid', 'Native Outsider'); one that names none is a humanoid."""
    traits = race_traits(race)
    for kind in CREATURE_TYPES:
        if kind != 'humanoid' and kind in traits:
            return kind
    for subtype, kind in _TYPE_OF_SUBTYPE.items():
        if subtype in traits:
            return kind
    return 'outsider' if any('outsider' in trait for trait in traits) else 'humanoid'


def all_race_traits():
    """{trait key: [race]} across the playable races."""
    if 'all_race_traits' not in _cache:
        out = {}
        for race in races():
            for trait in race_traits(race):
                out.setdefault(trait, []).append(race)
        _cache['all_race_traits'] = out
    return _cache['all_race_traits']
