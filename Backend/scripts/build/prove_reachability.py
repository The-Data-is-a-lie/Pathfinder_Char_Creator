"""Prove, feat by feat, that the generator can grant it -- or say exactly why it cannot.

    .venv/Scripts/python.exe Backend/scripts/build/prove_reachability.py
    .venv/Scripts/python.exe Backend/scripts/build/prove_reachability.py --only "snap shot,angel wings"
    .venv/Scripts/python.exe Backend/scripts/build/prove_reachability.py --limit 100 --no-write

Exits 0 always: it is a measurement. Minutes to run (one or two generations per feat).

WHY THIS REPLACES SAMPLING. The reachability census generates a population and calls a feat
unreachable when no character in it was offered the feat. That cannot tell "cannot be rolled" from
"was not rolled this time": a quarter of the feats the census listed were grantable all along, and
its first run blamed "race" for 225 feats because every character in it shared two races. The
ruling (2026-11-18): **a feat is reachable when it is proven by generating it.**

HOW A FEAT IS PROVEN
--------------------
1. PLAN A WITNESS from the feat's own requirement tree (and its feat parents' trees): which class
   and level, which race, alignment and deity a character would need. No dice -- it is read off
   `requirements.demanded`.
2. GENERATE that character with the feat PICKED (`selection.feats`, the same pin a build concept
   uses, which takes the feat's parents first and places high scores where it needs them).
3. The feat is on the sheet -> `proven`, and the witness is recorded so anyone can replay it.
   It is not -> the generator's own report says which requirement failed, and that is the reason.

A feat whose tree names something no character can be is not generated at all; it is filed under
the state that says so.

THE STATES (the gate, `validate_reachability.py`, allows only these)

    proven                          on the sheet of the recorded witness
    race not playable               every race it names is one the generator cannot roll
    class not in the generator      it needs levels in a class there is no data for
    for creatures, not characters   it needs a size or a creature type no playable race has
    subsystem not modelled          it needs something the generator does not build (a reading
                                    marked `outside_model`)
    unread                          blocked by a prerequisite phrase nobody has read yet
    unproven                        none of the above: a requirement the witness did not meet.
                                    Each of these is a defect to chase -- a class feature the
                                    generator does not know by that name, a witness the planner
                                    got wrong, or a bug in the chooser.

Writes `Backend/json/requirements/reachability_proof.json` and `docs/reachability_proof.md`
(both GENERATED).
"""
import argparse
import hashlib
import io
import json
import sys
import time
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from math import ceil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, REPO, SCRIPTS                                          # noqa: E402

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS / 'tests'))

from utils.class_func import backstory as _bs                                        # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''

from utils.class_func import names, proficiency, requirements                        # noqa: E402
from utils.class_func.feats import pinnable_feat_index                               # noqa: E402
from utils.class_func.requirements import RACE_COUNTS_AS, SIZES                      # noqa: E402
import test_house_invariants as invariants                                           # noqa: E402

OUT_JSON = BACKEND / 'json' / 'requirements' / 'reachability_proof.json'
OUT_DOC = REPO / 'docs' / 'reachability_proof.md'
INPUT_FILES = ('data/feats.csv', 'data/Metzofitz_Feats.csv', 'Backend/json/class_data.json',
               'Backend/json/PlayableRaces.json', 'Backend/json/deity.json',
               'Backend/json/requirements/feats.json')

STATES = ('proven', 'race not playable', 'class not in the generator',
          'for creatures, not characters', 'subsystem not modelled',
          'prerequisite lost in the data', 'unread', 'unproven')
SEED = 4242
# A bonded creature is a class feature the name registry cannot place by class alone: the feature
# is "held" only when the character really has the creature (animal_companions.BOND_PREREQS). These
# are classes that always have one, for the witness.
BOND_WITNESS = {'animal companion': 'hunter', 'familiar': 'witch', 'mount': 'cavalier'}
MAX_LEVEL = 20
# The payload lists a held feat can sit in, and the maps of feats granted free behind another.
FEAT_LISTS = ('feats', 'story_feats', 'flaw_feats', 'flavor_feats', 'class_feats', 'trainer_feats',
              'teamwork_feats', 'bloodline_feats')
FEAT_TAX_MAPS = ('feats_feat_tax_dict', 'story_feat_tax_dict', 'flaw_feat_tax_dict',
                 'flavor_feat_tax_dict', 'class_feat_tax_dict', 'trainer_feat_tax_dict')
_ALIGNMENT_INPUT = {'lg': 'LG', 'ng': 'NG', 'cg': 'CG', 'ln': 'LN', 'n': 'TN', 'cn': 'CN',
                    'le': 'LE', 'ne': 'NE', 'ce': 'CE'}


def data_hash():
    digest = hashlib.sha256()
    for rel in INPUT_FILES:
        digest.update(rel.encode())
        digest.update((REPO / rel).read_bytes())
    return digest.hexdigest()[:16]


class World:
    """What exists: the classes that can be rolled, the races, who has which class feature."""

    def __init__(self):
        self.class_data = json.loads((REPO / 'Backend/json/class_data.json').read_text(encoding='utf-8'))
        self.rollable = set(invariants.generatable_classes())
        playable = json.loads((REPO / 'Backend/json/PlayableRaces.json').read_text(encoding='utf-8'))
        self.races = {str(name).lower(): str(name) for group in playable.values() for name in group}
        # A race lists its size as one of its trait keys ('Medium', 'Small'); none listed is Medium.
        self.race_size = {}
        for group in playable.values():
            for name, entry in group.items():
                sizes = [SIZES.index(str(key).lower()) for key in (entry if isinstance(entry, dict) else {})
                         if str(key).lower() in SIZES]
                self.race_size[str(name)] = sizes[0] if sizes else SIZES.index('medium')
        self.archetype_table = json.loads((REPO / 'Backend/json/archetypes.json').read_text(encoding='utf-8'))
        # What a race starts out speaking, and the oldest it can be rolled: a "speaks Draconic" or
        # "100+ years old" requirement is met by choosing the witness's race.
        from utils.class_func.language import automatic_languages
        self.race_speaks = {str(name): {spoken.lower() for spoken in automatic_languages(
                                str((entry if isinstance(entry, dict) else {}).get('Languages') or ''))}
                            for group in playable.values() for name, entry in group.items()}
        self.race_oldest = {}
        for name, row in json.loads((REPO / 'Backend/json/races.json').read_text(encoding='utf-8')).items():
            try:
                base, dice = row['age']
                count, sides = (int(part) for part in str(dice).split('d'))
                self.race_oldest[str(name)] = int(base) + count * sides
            except (KeyError, TypeError, ValueError):
                continue
        self.table = requirements.feat_table()
        self.index = pinnable_feat_index()

    def class_named(self, name):
        """The rollable class a requirement means by `name`, or None."""
        name = str(name).lower().strip()
        for candidate in (name, f'{name} (unchained)'):
            if candidate in self.rollable:
                return candidate
        return None

    def exact_archetype(self, cls, archetype):
        """The key `createACharacter.archetype_data` would have to roll for `cls` to have this
        archetype (it indexes archetypes.json by the capitalised base class name), or None."""
        group = self.archetype_table.get(names.base_class(cls).capitalize(), {})
        wanted = names.norm(archetype)
        return next((key for key in group if names.norm(key.replace('_', ' ')) == wanted), None)

    def feature_owner(self, feature, classes):
        """(class, level, archetype or None) for a rollable way to have a class feature, preferring
        a class the witness already needs; None when the name registry places it nowhere rollable."""
        found = []
        for key in names.spellings(feature):
            for cls, level in names.class_features().get(key, ()):
                rollable = self.class_named(cls)
                if rollable:
                    found.append((rollable, level, None))
            for cls, archetype in names.archetype_features().get(key, ()):
                rollable, exact = self.class_named(cls), self.exact_archetype(cls, archetype)
                if rollable and exact:
                    found.append((rollable, 1, exact))
        bonded = BOND_WITNESS.get(names.norm(feature))
        if bonded and bonded in self.rollable:
            found.append((bonded, 1, None))
        found.sort(key=lambda row: (row[0] not in classes, row[2] is not None))
        return found[0] if found else None

    def races_that_are(self, names):
        """The playable races that satisfy a race leaf: the ones it names, and the ones that COUNT
        as one of them (a half-elf for "elf")."""
        wanted = {str(name).lower() for name in names}
        return {display for lower, display in self.races.items()
                if lower in wanted or wanted & set(RACE_COUNTS_AS.get(lower, ()))}

    def bab_at(self, name, level):
        """Base attack bonus a class contributes at `level` (full, three-quarter or half)."""
        rate = {'H': 1.0, 'M': 0.75, 'L': 0.5}.get(str(self.class_data[name].get('bab', 'M')).upper(), 0.75)
        return int(level * rate)

    def casts(self, name):
        return str(self.class_data[name].get('casting level', 'none')).lower() != 'none'


def alternatives(node, limit=12):
    """The leaf lists a tree can be met by, taking ONE alternative of each `any` at a time. The
    first list is every first alternative, which is what `requirements.demanded` reads."""
    if not node:
        return [[]]
    if 'all' in node:
        out = [[]]
        for child in node['all']:
            out = [held + more for held in out for more in alternatives(child, limit)][:limit]
        return out
    if 'any' in node:
        return [option for child in node['any'] for option in alternatives(child, limit)][:limit] or [[]]
    return [[node]]


def chain_demands(world, key, seen=None, own=None):
    """Every leaf the feat demands, its feat parents' demands included (parents first). `own` is
    the alternative of the feat's own tree to plan for (default: every first alternative)."""
    seen = seen if seen is not None else set()
    if key in seen or key not in world.table:
        return []
    seen.add(key)
    out = []
    for leaf in (own if own is not None else requirements.demanded(world.table[key]['req'])):
        if leaf['kind'] == 'feat':
            parent = leaf['name'].split(' (')[0].strip()
            out += chain_demands(world, parent, seen)
        out.append(leaf)
    return out


def plan(world, key):
    """(state or None, witness, note). A state here means "do not generate": the tree itself says
    no character can take the feat.

    "Fearless or craven racial trait" is met by a halfling through the trait halflings have, not
    the first one written: when the first alternative says no character can take the feat, the
    others are planned before that is believed. The reason kept is the first alternative's."""
    refused = None
    for own in alternatives((world.table.get(key) or {}).get('req')):
        result = plan_for(world, key, own)
        if result[0] is None:
            return result
        refused = refused or result
    return refused


def plan_for(world, key, own):
    demands = chain_demands(world, key, own=own)
    parents = sum(1 for leaf in demands if leaf['kind'] == 'feat')
    classes, level, alignment, deity = {}, 1, None, None
    forced = {}                                      # class -> the archetype the witness must have
    races = set(world.races.values())                # narrowed by every race and size leaf
    casting = {}                                     # tradition -> class level it needs
    bab = 0
    disciplines, paths, mythic = [], 0, 0            # martial paths and mythic tier to ask for
    options = []                                     # class options the witness must have chosen
    no_paths = False                                 # a requirement forbids knowing any maneuver
    for leaf in demands:
        kind = leaf['kind']
        if kind == 'class_level':
            name = world.class_named(leaf['class'])
            if name is None:
                return 'class not in the generator', {}, f'needs levels in {leaf["class"]}'
            classes[name] = max(classes.get(name, 0), leaf['min'])
        elif kind == 'class_feature':
            owner = world.feature_owner(leaf['name'], classes)
            if owner is None:
                # No class and no archetype in the data has a feature of this name: it belongs to
                # a class the generator cannot make (or to one whose data does not list it).
                return ('class not in the generator', {},
                        f'needs the {leaf["name"]} class feature, which no class or archetype in the data has')
            cls, gained, archetype = owner
            classes[cls] = max(classes.get(cls, 0), gained)
            if archetype:
                forced[cls] = archetype
        elif kind == 'archetype':
            owners = [(world.class_named(cls), world.exact_archetype(cls, leaf['name']))
                      for cls in names.archetypes().get(names.norm(leaf['name']), ())]
            owners = [(cls, exact) for cls, exact in owners if cls and exact]
            if owners:
                classes.setdefault(owners[0][0], 1)
                forced[owners[0][0]] = owners[0][1]
        elif kind == 'manifester_level':
            classes['psion'] = max(classes.get('psion', 0), leaf['min'])
        elif kind == 'race_trait':
            allowed = {display for lower, display in world.races.items()
                       if names.norm(leaf['name']) in names.race_traits(lower)}
            if not allowed:
                return 'race not playable', {}, f'needs the {leaf["name"]} racial trait, which no playable race has'
            races &= allowed
        elif kind == 'creature_type':
            allowed = {display for lower, display in world.races.items()
                       if names.race_type(lower) in leaf['types']}
            if not allowed:
                return 'for creatures, not characters', {}, f'needs to be {" or ".join(leaf["types"])}'
            races &= allowed
        elif kind == 'outside_model':
            return 'subsystem not modelled', {}, f'needs {leaf["what"]}'
        elif kind == 'lost_in_data':
            return ('prerequisite lost in the data', {},
                    f'the feat file holds rules text where the prerequisite should be: "{leaf["text"][:70]}"')
        elif kind == 'maneuvers_known':
            # A martial path in that discipline: its Martial Training chain draws only from it.
            if leaf.get('discipline') and leaf['discipline'] not in disciplines:
                disciplines.append(leaf['discipline'])
            paths = max(paths, 1)
            level = max(level, 12)
        elif kind == 'initiator_level':
            paths = max(paths, 1)
            level = max(level, 2 * leaf['min'])        # a martial path initiates at half its level
        elif kind == 'mythic_tier':
            mythic = max(mythic, leaf['min'])
        elif kind == 'character_level':
            level = max(level, leaf['min'])
        elif kind == 'bab':
            bab = max(bab, leaf['min'])
        elif kind == 'caster_level':
            casting['any'] = max(casting.get('any', 0), leaf['min'])
        elif kind == 'spellcasting' and leaf.get('mode'):
            # The way of casting names the class: a prepared full caster reaches spell level L at
            # class level 2L - 1, a spontaneous one a level later.
            divine_wanted = leaf.get('tradition') == 'divine'
            if leaf['mode'] == 'prepared':
                target, needed = ('cleric' if divine_wanted else 'wizard'), 2 * leaf.get('level', 1) - 1
            else:
                target, needed = ('oracle' if divine_wanted else 'sorcerer'), max(1, 2 * leaf.get('level', 1))
            classes[target] = max(classes.get(target, 0), needed)
        elif kind == 'spellcasting':
            tradition = leaf.get('tradition') or 'any'
            # A prepared full caster reaches spell level L at class level 2L - 1.
            casting[tradition] = max(casting.get(tradition, 0), 2 * leaf.get('level', 1) - 1)
        elif kind == 'feats_of_kind':
            parents += leaf['min']                     # each is a feat slot, like a named parent
        elif kind == 'class_option':
            # The class whose list holds the option, at a level high enough to have picks to
            # spend, with the option pinned (selection `class_options`).
            owners = [world.class_named(cls) for cls, _bucket in names.class_options().get(names.norm(leaf['name']), ())]
            owners = [cls for cls in owners if cls]
            if not owners:
                return ('class not in the generator', {},
                        f'needs the {leaf["name"]} class option, which no class the generator rolls offers')
            owner = next((cls for cls in owners if cls in classes), owners[0])
            classes[owner] = max(classes.get(owner, 0), 8)
            options.append(leaf['name'])
        elif kind == 'proficiency':
            # A class that is proficient: one the witness already needs, else the fighter, else
            # the first class in the table that names the weapon (a bard for the whip).
            nobody = lambda _name: False                                           # noqa: E731
            if proficiency.proficient(leaf.get('with'), list(classes), None, nobody) is not True:
                able = next((name for name in ['fighter', *sorted(world.rollable)]
                             if proficiency.proficient(leaf.get('with'), [name], None, nobody) is True), None)
                if able:
                    classes.setdefault(able, 1)
                else:
                    # No class names it: a race whose weapon familiarity covers it, as a fighter
                    # (a dwarf treats the dwarven dorn-dergar as a martial weapon).
                    familiar = {display for lower, display in world.races.items()
                                if proficiency.proficient(leaf.get('with'), ['fighter'], lower, nobody) is True}
                    if familiar:
                        races &= familiar
                        classes.setdefault('fighter', 1)
        elif kind == 'not':
            # "No martial maneuvers from any source": the witness asks for no martial path, or
            # the dice may hand it one.
            if any(inner.get('kind') == 'maneuvers_known' for inner in requirements.leaves(leaf.get('of') or {})):
                no_paths = True
        elif kind == 'base_save':
            level = max(level, min(MAX_LEVEL, 3 * leaf['min']))   # a poor save reaches +N at level 3N
        elif kind == 'language':
            allowed = {name for name, spoken in world.race_speaks.items() if leaf['name'].lower() in spoken}
            if not allowed:
                return 'race not playable', {}, f'needs to speak {leaf["name"]}, which no playable race starts out speaking'
            races &= allowed
        elif kind == 'age':
            allowed = {name for name, oldest in world.race_oldest.items() if oldest >= leaf['min']}
            if not allowed:
                return 'race not playable', {}, f'needs to be {leaf["min"]} years old, older than any playable race is rolled'
            races &= allowed
        elif kind == 'skill_ranks':
            level = max(level, ceil(leaf['min'] / 3))  # the house cap is three ranks per level
        elif kind == 'race':
            allowed = world.races_that_are(leaf['races'])
            if not allowed:
                return 'race not playable', {}, f'needs to be {" or ".join(leaf["races"])}'
            races &= allowed
        elif kind == 'size':
            want = SIZES.index(leaf['size'])
            compare = leaf.get('compare', 'exact')
            fits = {name for name, size in world.race_size.items()
                    if (size >= want if compare == 'at_least' else size <= want if compare == 'at_most' else size == want)}
            if not fits:
                return 'for creatures, not characters', {}, f'needs size {leaf["size"]}'
            races &= fits
        elif kind == 'alignment':
            alignment = alignment or _ALIGNMENT_INPUT.get(leaf['allow'][0])
        elif kind == 'deity':
            deity = deity or leaf['name']
    # A casting class for each tradition asked for, unless a class already needed casts.
    divine = {str(name).lower() for name in getattr(invariants.data, 'divine_casters', []) or []}
    for tradition, needed in casting.items():
        want_divine = tradition == 'divine'
        have = [name for name in classes if world.casts(name)
                and (tradition == 'any' or (name in divine) == want_divine)]
        target = have[0] if have else ('cleric' if want_divine else 'wizard')
        classes[target] = max(classes.get(target, 0), needed)
    if not classes:
        classes = {'fighter': 1}
    # Base attack bonus: what the classes give at these levels, topped up with fighter levels.
    short = bab - sum(world.bab_at(name, lvl) for name, lvl in classes.items())
    if short > 0:
        classes['fighter'] = classes.get('fighter', 0) + short
    martial = {'disciplines': disciplines, 'paths': max(paths, len(disciplines))} if paths else None
    if no_paths and not paths:
        martial = {'disciplines': [], 'paths': 0}
    if not races:
        return None, {'classes': classes, 'level': MAX_LEVEL, 'race': 'Human', 'alignment': alignment,
                      'deity': deity, 'archetypes': forced, 'path_of_war': martial,
                      'mythic': mythic}, 'its requirements name races no single character can be'
    race = 'Human' if 'Human' in races else sorted(races)[0]
    # Enough levels for the requirements, and enough feat slots for the chain behind the feat.
    floor = max(level, sum(classes.values()), min(MAX_LEVEL, 2 * (parents + 1)))
    witness = {'classes': classes, 'level': min(MAX_LEVEL, floor), 'race': race,
               'alignment': alignment, 'deity': deity, 'archetypes': forced,
               'path_of_war': martial, 'mythic': mythic, 'class_options': options}
    return None, witness, ''


def class_rows(witness, total):
    """`selection.classes` for a witness at `total` character levels: each class at the level its
    requirement asks, the first taking whatever is left."""
    rows = [{'name': name, 'level': level} for name, level in witness['classes'].items()]
    spare = total - sum(row['level'] for row in rows)
    if spare > 0:
        # Spare levels go to the fighter when there is one (more feat slots, more base attack
        # bonus), else to the first class.
        target = next((row for row in rows if row['name'] == 'fighter'), rows[0])
        target['level'] += spare
    return rows


def held_feats(payload):
    held = set()
    for key in FEAT_LISTS:
        held.update(str(name).lower() for name in payload.get(key) or [])
    for key in FEAT_TAX_MAPS:
        for children in (payload.get(key) or {}).values():
            held.update(str(name).lower() for name in children or [])
    return held | {name.split(' (')[0].strip() for name in held}


# The pinned-feat chooser records a pick the character ALREADY holds for free (Power Attack at base
# attack bonus +1 under the house rules, a wizard's Scribe Scroll) on the character, not on the
# payload: such a feat is granted, costs no slot and is listed with the free feats rather than in a
# feat row. The prover reads that record through this wrapper, set once in main().
HELD_FREE = []


def watch_free_picks():
    original = invariants.main_test.pinned_feat_chooser

    def watching(character, budget):
        picked = original(character, budget)
        HELD_FREE[:] = [str(name).lower() for name in getattr(character, 'pinned_feats_held', []) or []]
        return picked

    invariants.main_test.pinned_feat_chooser = watching


# A witness that needs an archetype's feature must HAVE that archetype, and there is no archetype
# pick yet (it is planned with the other new picks). Until there is, the prover sets the roll: the
# generator's own `archetype_data` runs (so its side effects and its dice are unchanged) and its
# answer is replaced for the class the witness names. This proves the FEAT is grantable to a
# character with that archetype -- not that a user can ask for the archetype. When the archetype
# pick exists, delete this and pass the pick.
FORCED_ARCHETYPES = {}


def force_archetypes():
    from utils.createACharacter import Character
    original = Character.archetype_data

    def forcing(self, class_name=None):
        rolled = original(self, class_name)
        cls = names.base_class(class_name if class_name is not None else self.c_class)
        wanted = FORCED_ARCHETYPES.get(cls)
        group = self.archetypes.get(cls.capitalize(), {})
        return {wanted: group[wanted]} if wanted in group else rolled

    Character.archetype_data = forcing


def attempt(feat_name, witness, total):
    rows = class_rows(witness, total)
    HELD_FREE[:] = []
    FORCED_ARCHETYPES.clear()
    FORCED_ARCHETYPES.update({names.base_class(cls): archetype
                              for cls, archetype in (witness.get('archetypes') or {}).items()})
    with redirect_stdout(io.StringIO()):
        # Six six-sided dice a score: a witness is a character built to qualify, and the pin can
        # only PLACE a rolled score where a feat needs it, not raise one.
        payload = invariants.main_test.generate_random_char(
            class_choice='random', chosen_BAB='random', multi_class='N',
            userInput_race=witness['race'], userInput_region='random',
            alignment_input=witness['alignment'] or 'random', userInput_gender='random',
            deity_flag=witness['deity'] or 'random', high_level=total, low_level=total,
            gold_num=10000, num_dice='6', num_sides='6', use_backstory_api='N', spheres_flag='N',
            seed=SEED, mythic_request=witness.get('mythic') or None,
            selection_request={'classes': rows, 'feats': [feat_name],
                               **({'class_options': witness['class_options']} if witness.get('class_options') else {}),
                               **({'path_of_war': witness['path_of_war']} if witness.get('path_of_war') else {})})
    if not isinstance(payload, dict) or payload.get('error'):
        return False, f'generation failed: {payload.get("error") if isinstance(payload, dict) else payload!r}', rows
    key = feat_name.lower()
    if key in held_feats(payload) or key.split(' (')[0].strip() in held_feats(payload) or key in HELD_FREE:
        return True, '', rows
    pin = f'feats: {feat_name}'.lower()
    reasons = [row.get('reason', '') for row in payload.get('selection_report') or []
               if str(row.get('pin', '')).lower() == pin]
    return False, (reasons[0] if reasons else 'not on the sheet, and not reported'), rows


def prove(world, key):
    info = world.index[key]
    row = world.table.get(key, {})
    unread = any(leaf['kind'] in ('unparsed', 'proficiency') for leaf in requirements.leaves(row.get('req') or {}))
    state, witness, note = plan(world, key)
    result = {'name': info['name'], 'unread_fragments': unread}
    if state:
        return {**result, 'state': state, 'reason': note}
    reason, rows = note, []
    for total in dict.fromkeys((witness['level'], MAX_LEVEL)):       # the planned level, then 20
        try:
            ok, reason, rows = attempt(info['name'], witness, total)
        except Exception as error:
            ok, reason = False, f'generation raised {error!r}'
        if ok:
            proved = {'classes': rows, 'race': witness['race'], 'alignment': witness['alignment'],
                      'deity': witness['deity'], 'level': total, 'seed': SEED}
            if witness.get('archetypes'):
                proved['archetypes_set_by_the_prover'] = witness['archetypes']
            if witness.get('path_of_war'):
                proved['path_of_war'] = witness['path_of_war']
            if witness.get('class_options'):
                proved['class_options'] = witness['class_options']
            if witness.get('mythic'):
                proved['mythic_tier'] = witness['mythic']
            return {**result, 'state': 'proven', 'witness': proved}
    state = 'unread' if reason.startswith('not read yet') or ', which not read yet' in reason else 'unproven'
    return {**result, 'state': state, 'reason': reason,
            'tried': {'classes': rows, 'race': witness['race'], 'alignment': witness['alignment'],
                      'deity': witness['deity']}}


def reason_family(reason):
    """A short family for an unproven reason, so the report groups them."""
    text = reason.lower()
    for family, needles in (
            ('needs a class feature', ('class feature',)),
            ('needs maneuvers or stances it did not learn', ('known (knows', 'initiator level')),
            ('needs a mythic tier', ('mythic tier',)),
            ('needs an ability score', (' (has ', 'needs str', 'needs dex', 'needs con', 'needs int', 'needs wis', 'needs cha')),
            ('needs a feat it could not take', ('needs the feat', ', which ')),
            ('no feat slot left', ('no feat slot left',)),
            ('needs levels', ('level',)),
            ('needs base attack bonus', ('base attack bonus',)),
            ('needs to cast', ('to cast',)),
            ('needs skill ranks', ('ranks in',)),
            ('needs a deity', ('worship',)),
            ('needs an alignment', ('alignment',)),
            ('needs a race', ('needs to be',)),
            ('homebrew off', ('homebrew',)),
            ('generation failed', ('generation',)),
            ('not on the sheet, and not reported', ('not on the sheet',))):
        if any(needle in text for needle in needles):
            return family
    return 'other'


def write_doc(proof):
    feats = proof['feats']
    lines = [
        '# Reachability proof: feats',
        '',
        '**Generated** by `Backend/scripts/build/prove_reachability.py`. Do not edit by hand. Every '
        'feat is in exactly one state; a `proven` feat records the character that holds it in '
        '`Backend/json/requirements/reachability_proof.json`.',
        '',
        f'{len(feats)} feats, {proof["generations"]} generations, {proof["seconds"]} s.',
        '',
        '| State | Feats | Of which carry an unread phrase |',
        '|---|---:|---:|',
    ]
    for state in STATES:
        rows = [row for row in feats.values() if row['state'] == state]
        lines.append(f'| {state} | {len(rows)} | {sum(1 for row in rows if row["unread_fragments"])} |')
    families = defaultdict(list)
    for key, row in feats.items():
        if row['state'] == 'unproven':
            families[reason_family(row['reason'])].append((key, row['reason']))
    if families:
        lines += ['', '## Unproven, by what the witness lacked', '', '| Family | Feats |', '|---|---:|']
        lines += [f'| {family} | {len(rows)} |' for family, rows in sorted(families.items(), key=lambda kv: -len(kv[1]))]
        for family, rows in sorted(families.items(), key=lambda kv: -len(kv[1])):
            lines += ['', f'### {family}', '']
            lines += [f'- **{name}** — {reason}' for name, reason in sorted(rows)[:12]]
            if len(rows) > 12:
                lines.append(f'- … and {len(rows) - 12} more')
    for state in ('race not playable', 'class not in the generator', 'for creatures, not characters',
                  'subsystem not modelled', 'prerequisite lost in the data', 'unread'):
        rows = sorted((key, row['reason']) for key, row in feats.items() if row['state'] == state)
        if rows:
            reasons = Counter(reason for _key, reason in rows)
            lines += ['', f'## {state.capitalize()}', '']
            lines += [f'- {reason} — {count} feat(s)' for reason, count in reasons.most_common(25)]
    lines.append('')
    OUT_DOC.write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--only', help='comma-separated feat names')
    parser.add_argument('--limit', type=int, default=0, help='prove only the first N feats')
    parser.add_argument('--no-write', action='store_true')
    args = parser.parse_args()

    world = World()
    watch_free_picks()
    force_archetypes()
    keys = sorted(world.index)
    if args.only:
        keys = [key.strip().lower() for key in args.only.split(',') if key.strip().lower() in world.index]
    if args.limit:
        keys = keys[:args.limit]

    started = time.time()
    feats, generations = {}, 0
    print(f'proving {len(keys)} feats ...', flush=True)
    for done, key in enumerate(keys, 1):
        feats[key] = prove(world, key)
        generations += 0 if 'witness' not in feats[key] and 'tried' not in feats[key] else 1
        if done % 200 == 0:
            print(f'  {done}/{len(keys)}  {dict(Counter(row["state"] for row in feats.values()))}', flush=True)

    counts = Counter(row['state'] for row in feats.values())
    proof = {
        'generated_by': 'Backend/scripts/build/prove_reachability.py',
        'input_files': list(INPUT_FILES), 'data_hash': data_hash(),
        'generations': generations, 'seconds': round(time.time() - started),
        'counts': {state: counts.get(state, 0) for state in STATES},
        'feats': feats,
    }
    print(f'\n{len(feats)} feats in {proof["seconds"]} s')
    for state in STATES:
        print(f'  {state:32} {counts.get(state, 0):5}')
    unproven = Counter(reason_family(row['reason']) for row in feats.values() if row['state'] == 'unproven')
    if unproven:
        print('\nunproven by family: ' + ', '.join(f'{family} {count}' for family, count in unproven.most_common()))
    if args.only:
        for key in keys:
            print(json.dumps(feats[key], ensure_ascii=False))
    if not args.no_write and not args.only and not args.limit:
        OUT_JSON.write_text(json.dumps(proof, indent=1, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
        write_doc(proof)
        print(f'\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_DOC.relative_to(REPO)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
