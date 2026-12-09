"""Typed requirements: what an option asks for, as data, and one function that answers whether a
character meets it.

WHY THIS EXISTS. The generator's first prerequisite test (`generic_func.no_prereq_loop`) compares
lower-cased prose fragments against a pool of words. A fragment the pool has no word for makes its
option unpickable for every character; a fragment containing a filter word is waved through
unread. The reachability census (`scripts/build/census_reachability.py`) counted the cost: more
than half of all feats can never be rolled, and several hundred carry a requirement nothing reads.
The ruling this module serves (2026-11-17): every option is reachable by random generation, is
granted only when the sheet mechanically qualifies, and is never silently hidden.

THE SHAPE. A requirement is a tree. Inner nodes are `{"all": [...]}` and `{"any": [...]}`; a leaf
is `{"kind": <one of LEAVES>, ...}`. The trees are GENERATED from the prose by
`scripts/build/build_requirements.py` into `Backend/json/requirements/`, with hand-authored
overrides for what a parser cannot read. Nothing in here parses prose.

THREE ANSWERS, NOT TWO. `check` returns `MET`, `UNMET` or `UNKNOWN`. `UNKNOWN` is the honest
answer for a leaf nobody has read yet (`unparsed`) and it is what keeps this from repeating the
old mistake in either direction: an unread requirement is neither waved through nor made a wall.
What a caller does with `UNKNOWN` is the caller's decision, stated at the call site.

WHERE IT STANDS (stage B1 of the plan). The FEAT choosers decide through this module
(`generic_func.no_prereq_loop(..., catalogue='feats')`): every typed leaf is this module's answer.
A fragment nobody has read yet keeps the answer the text matcher gives it -- passed in as the
`unread` callable -- so the cut-over changes only the requirements that can actually be read.
The talent pools, Spheres, Path of War and mythic are still on their own rules; the pinned-feat
chooser and the feat-tax chain resolver still read fragments themselves. Each move is measured by
the census and by `scripts/build/shadow_requirements.py`.
"""
import json
from pathlib import Path

from . import names, proficiency

MET, UNMET, UNKNOWN = True, False, None

# Every leaf kind a tree may carry. `gates/validate_requirements.py` holds the generated files to
# this list, so a kind cannot be emitted by the builder and silently ignored here.
LEAVES = (
    'ability', 'bab', 'character_level', 'class_level', 'caster_level', 'manifester_level',
    'spellcasting', 'race', 'race_trait', 'creature_type', 'deity', 'alignment', 'size', 'feat',
    'class_feature', 'archetype', 'skill_ranks', 'proficiency', 'story', 'outside_model', 'unparsed',
    'maneuvers_known', 'initiator_level', 'mythic_tier', 'lost_in_data',
    'not', 'feats_of_kind', 'base_save', 'language', 'age', 'class_option',
)
SAVES = ('fort', 'ref', 'will')

ABILITIES = ('str', 'dex', 'con', 'int', 'wis', 'cha')
SIZES = ('fine', 'diminutive', 'tiny', 'small', 'medium', 'large', 'huge', 'gargantuan', 'colossal')

# PF1e: a half-elf counts as both an elf and a human for any effect related to race (Elf Blood),
# and a half-orc as both an orc and a human (Orc Blood).
RACE_COUNTS_AS = {
    'half-elf': ('elf', 'human'),
    'half-orc': ('orc', 'human'),
    # Humanoids whose subtype is another race's: an aquatic elf has the elf subtype, a svirfneblin
    # the gnome subtype, so each meets a requirement for that race.
    'aquatic elf': ('elf',),
    'svirfneblin': ('gnome',),
}

_ALIGNMENT_CODES = {
    'lawful good': 'lg', 'neutral good': 'ng', 'chaotic good': 'cg',
    'lawful neutral': 'ln', 'true neutral': 'n', 'neutral': 'n', 'chaotic neutral': 'cn',
    'lawful evil': 'le', 'neutral evil': 'ne', 'chaotic evil': 'ce',
}


def slug(value):
    """Alphanumerics only, lower-cased: the same match key `util.slug` gives client spellings."""
    return ''.join(ch for ch in str(value).lower() if ch.isalnum())


def base_class(name):
    """'rogue (unchained)' -> 'rogue': a requirement naming a class means its unchained twin too."""
    return str(name).lower().replace(' (unchained)', '').strip()


class Facts:
    """What is known about a character at the moment a requirement is checked.

    Read once from the character and then only looked up, so a check cannot change what it reads.
    Everything is lower-cased here, in one place -- the bug behind "no character can take its own
    racial feats" was a single un-lowered comparison.
    """

    def __init__(self, character):
        self.abilities = {a: _int(getattr(character, a, 0)) for a in ABILITIES}
        self.bab = _int(getattr(character, 'bab_total', 0))
        self.level = _int(getattr(character, 'level', 0))
        self.caster_level = _int(getattr(character, 'casting_level_num', 0))

        self.classes = {}
        self.spell_levels = {'any': 0, 'arcane': 0, 'divine': 0}
        self.casters = []                # (tradition, 'prepared' / 'spontaneous' / None, highest spell level)
        divine = {str(name).lower() for name in getattr(_data(), 'divine_casters', []) or []}
        for entry in getattr(character, 'classes', None) or []:
            name = str(entry.get('name', '')).lower()
            level = _int(entry.get('level', 0))
            for key in {name, base_class(name)}:
                self.classes[key] = max(self.classes.get(key, 0), level)
            if str(entry.get('casting_level_string', 'none')).lower() != 'none':
                highest = _int(entry.get('highest_spell_known', 0))
                tradition = 'divine' if (entry.get('divine') or name in divine) else 'arcane'
                self.spell_levels['any'] = max(self.spell_levels['any'], highest)
                self.spell_levels[tradition] = max(self.spell_levels[tradition], highest)
                self.casters.append((tradition, names.casting_mode(name), highest))

        race = str(getattr(character, 'chosen_race', '') or '').lower().strip()
        self.race = race
        self.races = {race, *RACE_COUNTS_AS.get(race, ())} - {''}
        self.size = _race_size(character)
        self.race_traits = names.race_traits(race)
        self.creature_type = names.race_type(race)

        psionic = {str(name).lower() for name in getattr(_data(), 'psionic_class', []) or []}
        self.manifester_level = max([level for name, level in self.classes.items() if name in psionic] or [0])
        self._floors_pending = True

        # Path of War is settled before the first feat is chosen (`path_of_war` writes
        # `martial_knowledge`): maneuvers known per discipline -- stances count as maneuvers
        # known -- stances per discipline, and the initiator level. Mythic tier likewise.
        martial = getattr(character, 'martial_knowledge', None) or {}
        self.maneuvers = dict(martial.get('maneuvers') or {})
        self.stances = dict(martial.get('stances') or {})
        self.initiator_level = int(martial.get('initiator_level') or 0)
        self.mythic_tier = int(getattr(character, 'mythic_rank', 0) or 0)

        # SKILL RANKS (the commitment ledger). The skill step runs BEFORE feats and spends its
        # budget to zero, so by the time a feat asks for "Bluff 6 ranks" the ranks are either
        # there or have to be MOVED there from skills that can spare them. `skill_ranks` is the
        # sheet as it stands (None: the skill step has not run -- a blank sheet, a unit fixture);
        # `skill_fixed` are skills another step has already read, which neither give nor take;
        # `skill_floor` is what the feats ALREADY held rest on, derived afresh here each time
        # rather than kept up to date at the dozen places a feat is taken.
        assigned = getattr(character, 'skill_ranks_assigned', None)
        self.skill_ranks = assigned if isinstance(assigned, dict) else None
        self.skill_fixed = set(getattr(character, 'skill_ranks_fixed', None) or ())
        self.skill_floor = dict(getattr(character, 'skill_rank_floors', None) or {})

        # The archetype each class rolled, as (class, archetype) pairs: `archetypes_per_class`
        # runs parallel to `classes`, one {archetype name: body} (or {}) per class entry.
        self.archetypes = set()
        rolled = getattr(character, 'archetypes_per_class', None) or []
        for entry, info in zip(getattr(character, 'classes', None) or [], rolled):
            for archetype in (info or {}):
                self.archetypes.add((base_class(entry.get('name', '')), names.norm(str(archetype).replace('_', ' '))))
        # Every key of the character's own classes' data. The word pool seeds ALL of them at 1st
        # level, so finding one of these in the pool says nothing about whether the class has
        # reached the level that grants it; `has_feature` asks the registry for those instead.
        self.own_class_keys = set()
        class_data = getattr(character, 'class_data', None) or {}
        for entry in getattr(character, 'classes', None) or []:
            self.own_class_keys |= {names.norm(key) for key in class_data.get(entry.get('name'), {})}

        alignment = str(getattr(character, 'alignment', '') or '').lower().strip()
        self.alignment = _ALIGNMENT_CODES.get(alignment, '')

        chosen = getattr(character, 'deity_choice', None)
        aliases = chosen.get('Name', []) if isinstance(chosen, dict) else []
        self.deities = {slug(name) for name in ([aliases] if isinstance(aliases, str) else aliases)} - {''}

        # Settled before the first feat is chosen: the base saves (`level_and_bab._update_saves`),
        # the languages spoken (`language.language_chooser`) and the age rolled with the body.
        self.saves = dict(getattr(character, 'save_bases', None) or {})
        self.languages = {str(name).lower() for name in getattr(character, 'languages_known', None) or ()}
        self.age = _int(getattr(character, 'age', 0))
        # What the character chose from its classes' own lists (`generic_func` records each pick).
        # Its own set, not the word pool: the pool is seeded with every key of a class's data.
        self.options = set(getattr(character, 'class_options_chosen', None) or ())

        # Held feats, class features and chosen options: the pool the first engine already keeps.
        # Lower-cased copies only -- the pool carries each feat in four casings.
        self.held = {str(token).lower() for token in getattr(character, 'chooseable', None) or ()}
        # The house cap on ranks in one skill; read from its owner so the two cannot disagree.
        from .skill_ranks import per_skill_cap
        self.skill_cap = per_skill_cap(character) if self.level else 0

    def settle_floors(self):
        """Fold in what the feats already held rest on. Done on first use, not in __init__: it
        reads the other facts, and most characters never ask about a skill at all."""
        if not getattr(self, '_floors_pending', False):
            return
        self._floors_pending = False
        if self.skill_ranks is None:
            return
        for skill, floor in skill_floors(self.held, self, qualified_only=True).items():
            self.skill_floor[skill] = max(self.skill_floor.get(skill, 0), floor)

    def ranks_in(self, skill):
        return int((self.skill_ranks or {}).get(skill, 0) or 0)

    def can_have_ranks(self, skill, minimum):
        """(answer, reason): could this character show `minimum` ranks in `skill` once the
        settlement has run? Yes when they are there already, or when the ranks it is short --
        on top of every promise already made to a held feat -- can be taken from skills that
        have more than they have promised."""
        have = self.ranks_in(skill)
        if minimum > self.skill_cap:
            return False, f'needs {minimum} ranks in {skill} (at most {self.skill_cap} possible)'
        if have >= minimum:
            return True, ''
        if skill in self.skill_fixed:
            return False, f'needs {minimum} ranks in {skill} (has {have}, and those ranks are already spoken for)'
        floors = dict(self.skill_floor)
        floors[skill] = max(floors.get(skill, 0), minimum)
        owed = sum(max(0, floor - self.ranks_in(name)) for name, floor in floors.items())
        spare = sum(max(0, _int(ranks) - floors.get(name, 0)) for name, ranks in self.skill_ranks.items()
                    if name not in self.skill_fixed)
        if owed <= spare:
            return True, ''
        return False, (f'needs {minimum} ranks in {skill} (has {have}, and the other skills cannot '
                       f'give up the {owed} ranks already promised)')

    def has_feature(self, name):
        """True when the character has the class feature `name`.

        Asked of the name registry first: a class it has levels in grants the feature by that
        level, or an archetype it rolled grants it. Only for a name the registry does not place --
        or one that reached the word pool from somewhere other than the class's own data keys (a
        feat that grants grit, a bonded creature) -- is the pool believed.
        """
        keys = names.spellings(name)
        placed = False
        for key in keys:
            owners = names.class_features().get(key) or ()
            grants = names.archetype_features().get(key) or ()
            placed = placed or bool(owners or grants)
            if any(self.classes.get(cls, self.classes.get(base_class(cls), 0)) >= level for cls, level in owners):
                return True
            if any(pair in self.archetypes for pair in grants):
                return True
        for key in keys:
            in_pool = key in self.held or f'{key} class feature' in self.held
            if in_pool and (not placed or key not in self.own_class_keys):
                return True
        return False

    def holds(self, name):
        """True when a feat or option of this name is held.

        A chosen parameter is not compared, in either direction: 'weapon focus' is met by
        'weapon focus (longsword)', and 'weapon focus (longsword)' by 'weapon focus'. The
        generator does not record WHICH weapon a Weapon Focus is for, so a requirement that names
        one can only be read as "has the feat" -- the alternative is that no character ever
        qualifies.
        """
        name = str(name).lower().strip()
        if name in self.held:
            return True
        base = name.split(' (')[0].strip()
        if base != name and base in self.held:
            return True
        prefix = base + ' ('
        return any(token.startswith(prefix) for token in self.held)

    def count_tagged(self, tag):
        """How many feats of one kind the character holds ("any two critical feats")."""
        return sum(1 for key in feats_tagged(tag) if self.holds(key))


def _int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _data():
    from utils import data
    return data


def _race_size(character):
    """The race's size category as an index into SIZES. A race lists its size as one of its trait
    keys ('Medium', 'Small'); a race that lists none is Medium, which is what the rules assume."""
    try:
        from utils.class_func.race_func import full_race_data
        entry = full_race_data(character).get(getattr(character, 'chosen_race', None))
    except Exception:
        entry = None
    if isinstance(entry, dict):
        for key in entry:
            if str(key).lower() in SIZES:
                return SIZES.index(str(key).lower())
    return SIZES.index('medium')


# --------------------------------------------------------------------------- #
# Leaves
# --------------------------------------------------------------------------- #
def _leaf(node, facts):
    """(verdict, reason) for one leaf. The reason is written for a person: it is what a report row
    or a picker says when the answer is not MET."""
    kind = node.get('kind')
    if kind == 'ability':
        have = facts.abilities.get(node['ability'], 0)
        return have >= node['min'], f'needs {node["ability"].title()} {node["min"]} (has {have})'
    if kind == 'bab':
        return facts.bab >= node['min'], f'needs base attack bonus +{node["min"]} (has +{facts.bab})'
    if kind == 'character_level':
        return facts.level >= node['min'], f'needs character level {node["min"]} (is {facts.level})'
    if kind == 'class_level':
        have = facts.classes.get(base_class(node['class']), 0)
        return have >= node['min'], f'needs {node["class"]} level {node["min"]} (has {have})'
    if kind == 'caster_level':
        return (facts.caster_level >= node['min'],
                f'needs caster level {node["min"]} (has {facts.caster_level})')
    if kind == 'spellcasting':
        tradition = node.get('tradition') or 'any'
        level = node.get('level', 1)
        mode = node.get('mode')
        if mode:
            # "able to prepare 5th-level spells": asked of each casting class on its own, since
            # the highest spell level and the way of casting belong to the same class.
            have = max([highest for cast_as, how, highest in facts.casters
                        if how == mode and tradition in ('any', cast_as)] or [0])
            verb = 'prepare' if mode == 'prepared' else 'cast spontaneously'
            return have >= level, f'needs to {verb} level-{level} spells (does so up to level {have})'
        have = facts.spell_levels.get(tradition, 0)
        label = '' if tradition == 'any' else f'{tradition} '
        return have >= level, f'needs to cast level-{level} {label}spells (casts up to level {have})'
    if kind == 'race':
        wanted = [str(name).lower() for name in node['races']]
        return bool(facts.races & set(wanted)), f'needs to be {" or ".join(wanted)}'
    if kind == 'deity':
        if node.get('whichever'):            # a patron deity, any of them
            return bool(facts.deities), 'needs a patron deity'
        return slug(node['name']) in facts.deities, f'needs to worship {node["name"]}'
    if kind == 'alignment':
        return facts.alignment in node['allow'], f'needs alignment {"/".join(node["allow"]).upper()}'
    if kind == 'size':
        want = SIZES.index(node['size'])
        how = node.get('compare', 'exact')
        met = (facts.size >= want if how == 'at_least' else
               facts.size <= want if how == 'at_most' else facts.size == want)
        words = {'at_least': ' or larger', 'at_most': ' or smaller'}.get(how, '')
        return met, f'needs size {node["size"]}{words}'
    if kind == 'feat':
        return facts.holds(node['name']), f'needs the feat {node["name"]}'
    if kind == 'class_feature':
        return facts.has_feature(node['name']), f'needs the {node["name"]} class feature'
    if kind == 'archetype':
        wanted = names.norm(node['name'])
        return (any(archetype == wanted for _cls, archetype in facts.archetypes),
                f'needs the {node["name"]} archetype')
    if kind == 'race_trait':
        return names.norm(node['name']) in facts.race_traits, f'needs the {node["name"]} racial trait'
    if kind == 'creature_type':
        return facts.creature_type in node['types'], f'needs to be {" or ".join(node["types"])}'
    if kind == 'manifester_level':
        return (facts.manifester_level >= node['min'],
                f'needs manifester level {node["min"]} (has {facts.manifester_level})')
    if kind == 'maneuvers_known':
        known = facts.stances if node.get('stance') else facts.maneuvers
        discipline = node.get('discipline')
        have = known.get(names.discipline_key(discipline), 0) if discipline else sum(known.values())
        what = 'stance' if node.get('stance') else 'maneuver'
        which = f'{discipline} ' if discipline else ''
        return have >= node['min'], f'needs {node["min"]} {which}{what}(s) known (knows {have})'
    if kind == 'initiator_level':
        return (facts.initiator_level >= node['min'],
                f'needs initiator level {node["min"]} (has {facts.initiator_level})')
    if kind == 'mythic_tier':
        return (facts.mythic_tier >= node['min'],
                f'needs mythic tier {node["min"]} (has {facts.mythic_tier})')
    if kind == 'lost_in_data':
        # The feat file holds rules text where this feat's prerequisite should be. What it really
        # requires is unknown, so it is not granted: UNMET, never "nothing required".
        return UNMET, 'its prerequisite was lost in the feat file (the column holds rules text)'
    if kind == 'outside_model':
        # Names a class or subsystem the generator does not build. Never met, and says so.
        return UNMET, f'needs {node["what"]}, which the generator does not build'
    if kind == 'skill_ranks':
        if facts.skill_ranks is None:
            # No skill step has run for this character: only "could it ever hold them".
            return (node['min'] <= facts.skill_cap,
                    f'needs {node["min"]} ranks in {node["skill"]} (at most {facts.skill_cap} possible)')
        # A commitment: MET when the ranks are there, or can be moved there without breaking a
        # promise already made. `skill_ranks.settle_skill_commitments` is what keeps it.
        facts.settle_floors()
        return facts.can_have_ranks(node['skill'], node['min'])
    if kind == 'not':
        # "Cannot be a druid": what is inside must NOT be met. A leaf to every walker here, so
        # nothing tries to work toward (or buy) the thing a character must not have.
        verdict, _reasons = check(node.get('of') or {}, facts)
        said = node.get('text') or 'must not meet a requirement it meets'
        return (UNKNOWN if verdict is UNKNOWN else not verdict), said
    if kind == 'feats_of_kind':
        have = facts.count_tagged(node['tag'])
        return have >= node['min'], f'needs {node["min"]} {node["tag"]} feat(s) (has {have})'
    if kind == 'base_save':
        have = _int(facts.saves.get(node['save'], 0))
        return have >= node['min'], f'needs a base {node["save"]} save of +{node["min"]} (has +{have})'
    if kind == 'language':
        return str(node['name']).lower() in facts.languages, f'needs to speak {node["name"]}'
    if kind == 'age':
        return facts.age >= node['min'], f'needs to be at least {node["min"]} years old (is {facts.age})'
    if kind == 'class_option':
        # Something the character CHOSE from one of its class's lists (a discovery, an arcana, a
        # wild talent): met when it is among the choices made, which are settled before feats.
        return names.norm(node['name']) in facts.options, f'needs the {node["name"]} class option'
    if kind == 'story':
        return MET, ''                       # a story requirement never blocks; it becomes a hook
    if kind == 'proficiency':
        # Read off the class tables, the race's weapon familiarity and the proficiency feats
        # (`proficiency.proficient`). Words it cannot place stay unread, as before.
        answer = proficiency.proficient(node.get('with'), list(facts.classes), facts.race, facts.holds)
        if answer is not None:
            return answer, f'needs to be proficient with {node.get("with")}'
    if kind in ('proficiency', 'unparsed'):
        return UNKNOWN, f'not read yet: {node.get("text") or node.get("with") or ""}'.strip()
    raise ValueError(f'unknown requirement leaf kind: {kind!r}')


# --------------------------------------------------------------------------- #
# Trees
# --------------------------------------------------------------------------- #
def check(node, facts, unread=None):
    """(verdict, reasons) for a requirement tree against a character's facts.

    `reasons` lists what is not MET, in tree order. `all` is UNMET when any child is, else UNKNOWN
    when any child is, else MET; `any` is MET when any child is, else UNKNOWN when any child is,
    else UNMET -- so an unread leaf can never turn a failed requirement into a pass, nor a met
    alternative into a failure.

    `unread` decides the leaves this module cannot answer: a callable taking the leaf and
    returning MET, UNMET or UNKNOWN. Without it they stay UNKNOWN. It exists so a caller in the
    middle of a migration can say, in one place, what an unread fragment means for now.
    """
    if not node:
        return MET, []
    if 'all' in node or 'any' in node:
        children = [check(child, facts, unread) for child in node.get('all', node.get('any')) or []]
        verdicts = [verdict for verdict, _ in children]
        reasons = [reason for verdict, child in children if verdict is not MET for reason in child]
        if 'all' in node:
            if any(verdict is UNMET for verdict in verdicts):
                return UNMET, reasons
            return (UNKNOWN, reasons) if any(verdict is UNKNOWN for verdict in verdicts) else (MET, [])
        if any(verdict is MET for verdict in verdicts):
            return MET, []
        if not verdicts:
            return MET, []
        return (UNKNOWN if any(verdict is UNKNOWN for verdict in verdicts) else UNMET,
                [' or '.join(reason for reason in reasons if reason)])
    verdict, reason = _leaf(node, facts)
    if verdict is UNKNOWN and unread is not None:
        verdict = unread(node)
    return verdict, ([] if verdict is MET else [reason])


# --------------------------------------------------------------------------- #
# The generated tables
# --------------------------------------------------------------------------- #
_TABLE_DIR = Path(__file__).resolve().parents[2] / 'json' / 'requirements'
_FEAT_TABLE = None


def _met_as_things_stand(node, facts, skills=True):
    """Whether a tree is met by the character NOW: skill ranks as they stand, nothing moved
    (`skills=False`: skill ranks not asked about at all). An unread leaf counts as met -- this
    is only ever asked about a feat the character already holds."""
    if 'all' in node:
        return all(_met_as_things_stand(child, facts, skills) for child in node['all'])
    if 'any' in node:
        return any(_met_as_things_stand(child, facts, skills) for child in node['any'])
    if node.get('kind') == 'skill_ranks':
        return not skills or facts.ranks_in(node['skill']) >= node['min']
    return _leaf(node, facts)[0] is not UNMET


def skill_leaves_rested_on(node, facts):
    """The skill-rank leaves a HELD feat rests on. Under `all`, every one. Under `any`, those of
    the alternative the feat is held by: one that is met as things stand (and one that needs no
    ranks, if there is one), else the first whose other requirements are met AND whose ranks can
    still be moved in.

    That last clause is what keeps this in step with the checker. `Facts._skill_ranks` refuses a
    skill another step has already read (`skill_fixed`), so "Knowledge (arcana) 5 ranks or
    Knowledge (nature) 5 ranks" is let through on Knowledge (nature) when a skill unlock holds
    Knowledge (arcana) at 4. Taking the first alternative regardless rested the feat on the one
    skill that could not move, and the settlement came up a rank short with spare ranks all over
    the sheet."""
    if not node:
        return []
    if 'all' in node:
        return [leaf for child in node['all'] for leaf in skill_leaves_rested_on(child, facts)]
    if 'any' in node:
        met = [child for child in node['any'] if _met_as_things_stand(child, facts)]
        if met:
            needs = [skill_leaves_rested_on(child, facts) for child in met]
            return [] if any(not need for need in needs) else needs[0]
        able = [child for child in node['any'] if _met_as_things_stand(child, facts, skills=False)]
        able = able or node['any']
        fixed = getattr(facts, 'skill_fixed', None) or ()
        movable = [child for child in able
                   if not any(leaf['skill'] in fixed for leaf in skill_leaves_rested_on(child, facts))]
        return skill_leaves_rested_on((movable or able)[0], facts)
    return [node] if node.get('kind') == 'skill_ranks' else []


def skill_floors(feat_names, facts, qualified_only=False):
    """{skill: ranks} the named feats rest on: the most any of them needs in each skill. A feat
    the table has no row for (or holds under a specialisation, "Weapon Focus (Longsword)") is
    looked up by its base name; one with no row at all asks for nothing.

    `qualified_only` is for a list that is not a list of feats: the held-names pool also carries
    the feats a chain's first feat hands over free under the house feat tax ("Broken Blade
    Rhythm", Acrobatics 11, on a 1st-level character). A name counts there only when the
    character meets the rest of its requirement and could hold the ranks at all; otherwise its
    requirement was waived, and a waived requirement promises nothing."""
    table, floors = feat_table(), {}
    for name in feat_names:
        key = str(name).lower()
        row = table.get(key) or table.get(key.split(' (')[0].strip())
        if not row:
            continue
        tree = row.get('req') or {}
        rested = skill_leaves_rested_on(tree, facts)
        # More ranks than this level can hold: whoever granted the feat waived that requirement
        # (the house feat tax, a martial style, a trainer). A waived requirement promises nothing.
        if any(leaf['min'] > facts.skill_cap for leaf in rested):
            continue
        if qualified_only and rested and not _met_as_things_stand(tree, facts, skills=False):
            continue
        for leaf in rested:
            floors[leaf['skill']] = max(floors.get(leaf['skill'], 0), leaf['min'])
    return floors


def feat_table():
    """`{feat name, lower-cased: {'text', 'req', ...}}` from json/requirements/feats.json, loaded
    once per process. The file is generated (scripts/build/build_requirements.py) and static."""
    global _FEAT_TABLE
    if _FEAT_TABLE is None:
        _FEAT_TABLE = json.loads((_TABLE_DIR / 'feats.json').read_text(encoding='utf-8'))
    return _FEAT_TABLE


_TAGGED = {}


def feats_tagged(tag):
    """The feats of one kind, lower-cased and sorted: the table rows whose `tags` carry `tag`
    ("critical", "style", "metamagic", "item creation": the feat files' own type and flag
    columns, written into the table by build_requirements.py)."""
    if tag not in _TAGGED:
        _TAGGED[tag] = tuple(sorted(key for key, row in feat_table().items() if tag in (row.get('tags') or ())))
    return _TAGGED[tag]


def feat_tags():
    """Every tag a `feats_of_kind` requirement may name."""
    if None not in _TAGGED:
        _TAGGED[None] = frozenset(tag for row in feat_table().values() for tag in row.get('tags') or ())
    return _TAGGED[None]


def unread_text(leaf):
    """The prose behind a leaf this module cannot answer, for a caller's `unread` rule."""
    return str(leaf.get('text') or leaf.get('with') or '')


# Leaf kinds whose answer can change WHILE options are being chosen: a feat or feature the
# character picks up, and an unread fragment (the text matcher reads the same growing pool).
# Everything else -- scores, levels, race, deity, alignment, size -- is fixed before the first
# choice is made.
_CAN_CHANGE = frozenset({'feat', 'class_feature', 'proficiency', 'unparsed', 'feats_of_kind', 'class_option'})


def could_ever(node, facts):
    """False when this character can NEVER meet the requirement, whatever it goes on to choose:
    a leaf that is fixed for the character (see `_CAN_CHANGE`) already fails it.

    A chooser asks the same character about the same option after every pick. This is the answer
    that does not need asking twice, and it is what keeps the typed checker as fast as the word
    lookup it replaces.
    """
    if not node:
        return True
    if 'all' in node:
        return all(could_ever(child, facts) for child in node['all'])
    if 'any' in node:
        return not node['any'] or any(could_ever(child, facts) for child in node['any'])
    if node.get('kind') in _CAN_CHANGE:
        return True
    if node.get('kind') == 'not' and any(leaf.get('kind') in _CAN_CHANGE for leaf in leaves(node.get('of') or {})):
        return True
    return _leaf(node, facts)[0] is not UNMET


def missing(node, facts, unread=None):
    """The leaves a character would have to satisfy for the tree to be MET, [] when it already is.

    For `all`, everything that is not MET. For `any` with no alternative met, ONE alternative: the
    first whose missing leaves are all feats (a feat can be taken; a race cannot), else the first.
    This is what "working toward" an option reads: it says which feats to take first and which
    requirement, if any, cannot be worked toward at all.
    """
    if not node:
        return []
    if 'all' in node:
        return [leaf for child in node['all'] for leaf in missing(child, facts, unread)]
    if 'any' in node:
        options = [missing(child, facts, unread) for child in node['any']]
        if not options or any(not option for option in options):
            return []
        takeable = [option for option in options if all(leaf.get('kind') == 'feat' for leaf in option)]
        return (takeable or options)[0]
    return [] if check(node, facts, unread)[0] is MET else [node]


def demanded(node):
    """The leaves a tree asks for unconditionally, plus the FIRST alternative of each `any`:
    what a planner reads to steer toward an option before the character exists (which scores to
    place high, which feats come first, which class and race could ever take it)."""
    if not node:
        return
    if 'all' in node:
        for child in node['all']:
            yield from demanded(child)
    elif 'any' in node:
        if node['any']:
            yield from demanded(node['any'][0])
    else:
        yield node


def leaves(node):
    """Every leaf of a tree, depth first."""
    if not node:
        return
    if 'all' in node or 'any' in node:
        for child in node.get('all', node.get('any')) or []:
            yield from leaves(child)
    else:
        yield node


def feat_story_hooks(feat_names):
    """[(feat, hook)] for the story requirements behind the feats a character holds: what its
    biography now has to account for ("Nemesis: you have a sworn enemy"). A story requirement
    never blocks a feat (ruled 2026-11-17); this is where it goes instead."""
    table = feat_table()
    out, seen = [], set()
    for name in feat_names or ():
        key = str(name).lower().strip()
        row = table.get(key) or table.get(key.split(' (')[0].strip())
        if row is None or key in seen:
            continue
        seen.add(key)
        out.extend((str(name), hook) for hook in story_hooks(row['req']))
    return out


def story_hooks(node):
    """What the character's backstory now has to account for: the text of the story leaves.
    Where the requirement offers alternatives ("you must carry a curse ..., or have the Cursed
    Birth background") ONE is told, not all of them: the first branch that is story and nothing
    else, so the biography never claims a mechanical branch the sheet may not meet."""
    if not node:
        return []
    if 'all' in node:
        return [hook for child in node['all'] for hook in story_hooks(child)]
    if 'any' in node:
        told = [(child, story_hooks(child)) for child in node['any']]
        told = [(child, hooks) for child, hooks in told if hooks]
        pure = [hooks for child, hooks in told if all(leaf.get('kind') == 'story' for leaf in leaves(child))]
        return pure[0] if pure else (told[0][1] if told else [])
    return [node['text']] if node.get('kind') == 'story' and node.get('text') else []
