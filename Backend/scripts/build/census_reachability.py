"""Reachability census: for every catalogue the generator draws from, which options can a randomly
generated character actually end up with -- and for the ones it cannot, what stops it.

    .venv/Scripts/python.exe Backend/scripts/build/census_reachability.py
    .venv/Scripts/python.exe Backend/scripts/build/census_reachability.py --levels 1,5,10,15,20 --seeds 3
    .venv/Scripts/python.exe Backend/scripts/build/census_reachability.py --classes wizard,fighter --no-write

Exits 0 always: it is a measurement. The gate is `gates/validate_reachability.py`, which reads the
JSON this writes and holds the numbers still.

WHY THIS EXISTS
---------------
The generator's prerequisite check compares lower-cased prose fragments against a pool of words
(`generic_func.no_prereq_loop`), and a fragment the pool has no word for makes its option silently
unpickable: the data is present, the pool builds, nothing errors, and no character ever rolls it.
A fragment containing one of `FILTER_WORDS` is the opposite failure -- waved through unread. The
ruling this census serves (2026-11-17) is that every option must be reachable by random generation,
granted only when the sheet mechanically qualifies, and never silently hidden. That cannot be worked
towards without first COUNTING what is hidden, and this is the count.

HOW IT MEASURES
---------------
Two methods, because the generator chooses in two ways.

* OBSERVED ELIGIBILITY, for everything that goes through `no_prereq_loop` (feats, the talent-style
  class options, sphere talents). A population of characters is generated -- every rollable class
  at several levels and seeds -- with a spy on that one function. An option counts as reachable
  the moment any character was OFFERED it (or held it). This is deliberately not "was picked":
  what a character happened to draw is luck, what it was offered is the rule. For an option nobody
  was offered, the fragments no character in the population ever satisfied are its blockers, and
  each is classified by what it is asking for.

  The population is a sample, so "never offered" is evidence, not proof: a feat at the end of a
  rare chain can be missed. Widen `--levels` / `--seeds` before trusting a small remainder; the
  blockers of a real dead end do not change when you do.

* STRUCTURE, for the choosers that roll uniformly over a table with no prerequisite test at all
  (archetypes, domains, the single-pick class features, spells by level). There the question is
  whether a table's key can be REACHED -- a class that resolves to it, a deity that grants it, a
  spell level the class can cast -- and that is read off the data without generating anything.

Both also report the other half: options whose prerequisite is never CHECKED (a filter word, or a
uniform chooser that does not read prerequisites). Those are not dead ends; they are picks handed
to characters that may not qualify, which is how one character came to hold three different
deities' feats.

NOT YET CENSUSED, named so their absence is not read as "clean": see `PENDING` below.
"""
import argparse
import hashlib
import io
import json
import re
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, REPO, SCRIPTS                                          # noqa: E402

sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(SCRIPTS / 'tests'))

from utils.class_func import backstory as _bs                                        # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''

from utils.class_func import generic_func, requirements                              # noqa: E402
from utils.class_func.generic_func import FILTER_WORDS, determine_prerequisite_name  # noqa: E402
from utils.class_func.spells import caster_formula, class_for_spells_attr            # noqa: E402

# generatable_classes() lives in the invariant sweep -- imported rather than copied, so the two
# scripts cannot disagree about which classes are rollable (the sweep script does the same).
import test_house_invariants as invariants                                           # noqa: E402

OUT_JSON = BACKEND / 'json' / 'requirements' / 'reachability_census.json'
OUT_DOC = REPO / 'docs' / 'reachability_census.md'

# The data files a census is a reading OF. Their hash is stored with the result, and the gate
# refuses a census taken from different data.
INPUT_FILES = (
    'data/feats.csv', 'data/Metzofitz_Feats.csv', 'data/spells.csv',
    'Backend/json/class_data.json', 'Backend/json/archetypes.json',
    'Backend/json/cleric_domains.json', 'Backend/json/druid_domains.json', 'Backend/json/deity.json',
)

# Catalogues with requirement rules of their own that this census does not read yet. Each needs a
# reader written against its own chooser; until then the gate lists them rather than passing them.
PENDING = {
    'path_of_war': 'maneuvers and stances: legality is code in path_of_war._maneuver_pool / _prereq_count, '
                   'including the "prereq bootstrap" relaxation',
    'mythic': 'mythic feats and path abilities: mythic._namesakes_held and _ability_prereq_ok, which is '
              'fail-open for anything it cannot read',
    'psionics': 'powers known per manifester class',
    'companions': 'companion and familiar feats: companion_feats.legal_for_companion (already fail-closed)',
    'traits_and_flaws': 'traits and mechanical flaws',
}

# Which chooser a `no_prereq_loop` call belongs to, by the function that called it.
FEAT_CALLERS = {'get_feats_without_prerequisites', 'choosing_feats', 'topup_feat_chooser',
                'e_kat_feat_chooser', 'generic_feat_chooser'}
SPHERE_CALLERS = {'_pick_talents_in_sphere', '_pick_flat_talents', '_take'}

FILTER_PATTERN = re.compile('|'.join(map(re.escape, FILTER_WORDS)))
# What each filter word is waving through, for the "never checked" tally. First match wins, so the
# specific words are listed before the substrings that would swallow them.
WAIVED_KINDS = (
    ('deity', ('worship',)),
    ('feat-tax waiver (Combat Expertise / Power Attack / Piranha Strike)',
     ('combat expertise', 'power attack', 'piranha strike')),
    ('caster level', ('caster level',)),
    ('skill ranks', ('ranks', 'rank', 'skill')),
    ('craft / profession', ('craft', 'profession')),
    ('proficiency', ('proficiency',)),
    ('spellcasting ("cast", "ability to")', ('cast', 'ability to')),
    ('membership / attunement', ('member', 'attuned')),
)

_ABILITY = re.compile(r'^(str|dex|con|int|wis|cha)\s+\d+')
_BAB = re.compile(r'base attack bonus')
_CHARACTER_LEVEL = re.compile(r'character level|\d+(st|nd|rd|th)[- ]level character')
_LEVEL_WORD = re.compile(r'\blevel\b|\b\d+(st|nd|rd|th)\b')
_CLASS_NUMBER = re.compile(r'^[a-z][a-z ()]*\s\d+$')          # "barbarian 10", "alchemist 8"
_SIZE = re.compile(r'\b(fine|diminutive|tiny|small|medium|large|huge|gargantuan|colossal)\b|\bsize\b')
_ALIGNMENT = re.compile(r'\b(lawful|chaotic|good|evil|neutral|alignment|nongood|nonevil|nonlawful|nonchaotic)\b')
_DEITY = re.compile(r'deity|patron|worship|faith')
_SPELLS = re.compile(r'\bspell|\bcast|arcane|divine|psychic')
_PROFICIENCY = re.compile(r'proficien')
_BOND = re.compile(r'companion|familiar|mount|eidolon|phantom')


def data_hash():
    digest = hashlib.sha256()
    for rel in INPUT_FILES:
        digest.update(rel.encode())
        digest.update((REPO / rel).read_bytes())
    return digest.hexdigest()[:16]


def race_names():
    """Lower-cased race names, read from a constructed character the way the generator reads them."""
    from utils.createACharacter import CreateNewCharacter
    from utils.util import full_race_data
    with redirect_stdout(io.StringIO()):
        character = CreateNewCharacter(invariants.main_test.character_json_config)
        names = {str(name).lower() for name in full_race_data(character)}
    return names


def classify(fragment, races, class_names, option_names):
    """What a prerequisite fragment is asking for. Order matters: the specific shapes first."""
    branches = [fragment] + [b.strip() for b in fragment.split(' or ') if b.strip()]
    if any(b in option_names for b in branches):
        return 'another option by name (feat / talent)'
    if _ABILITY.match(fragment):
        return 'ability score'
    if _BAB.search(fragment):
        return 'base attack bonus'
    if 'caster level' in fragment:
        return 'caster level'
    if _CHARACTER_LEVEL.search(fragment):
        return 'character level'
    words = set(re.findall(r'[a-z]+(?: \([a-z]+\))?', fragment))
    if (_CLASS_NUMBER.match(fragment) or _LEVEL_WORD.search(fragment)) and any(
            name in fragment for name in class_names):
        return 'class level'
    if any(all(part in races for part in re.split(r',| or |/', b) if part.strip()) and b.strip()
           for b in branches) or (words and words <= races):
        return 'race'
    race_hits = [race for race in races if re.search(rf'\b{re.escape(race)}\b', fragment)]
    if race_hits and len(fragment.split()) <= 6:
        return 'race'
    if 'class feature' in fragment or fragment in class_names:
        return 'class feature'
    if _DEITY.search(fragment):
        return 'deity'
    if _ALIGNMENT.search(fragment):
        return 'alignment'
    if _SIZE.search(fragment):
        return 'size'
    if _PROFICIENCY.search(fragment):
        return 'proficiency'
    if _BOND.search(fragment):
        return 'bonded creature'
    if _SPELLS.search(fragment):
        return 'spellcasting'
    if _LEVEL_WORD.search(fragment):
        return 'level (unspecified class)'
    return 'prose / other'


def waived_kind(fragment):
    for kind, words in WAIVED_KINDS:
        if any(word in fragment for word in words):
            return kind
    return 'other filter word'


# The typed checker's leaf kinds, under the names this census already uses for blockers, so a
# catalogue that has moved onto the checker and one that has not are counted in the same words.
TYPED_KIND_LABELS = {
    'ability': 'ability score', 'bab': 'base attack bonus', 'caster_level': 'caster level',
    'character_level': 'character level', 'class_level': 'class level',
    'class_feature': 'class feature', 'feat': 'another option by name (feat / talent)',
    'race': 'race', 'deity': 'deity', 'alignment': 'alignment', 'size': 'size',
    'spellcasting': 'spellcasting', 'skill_ranks': 'skill ranks',
}
# Checked only as far as "could this character ever hold the ranks"; the promise that the skill
# step then spends them is the commitment ledger, which does not exist yet.
SKILL_RANKS_PARTIAL = 'skill ranks (possible at this level; not yet committed)'


def fragments_of(info):
    """(gated fragments, waived fragments) of one option, as the runtime splits them."""
    clean = determine_prerequisite_name(info if isinstance(info, dict) else {})
    parts = [part.strip() for part in clean.split(',') if part.strip()]
    gated = [part for part in parts if not FILTER_PATTERN.search(part)]
    waived = [part for part in parts if FILTER_PATTERN.search(part)]
    return gated, waived


# --------------------------------------------------------------------------- #
# Observed eligibility: the spy on no_prereq_loop
# --------------------------------------------------------------------------- #
class Observation:
    """What the population was offered, per catalogue."""

    def __init__(self):
        self.pooled = defaultdict(dict)          # catalogue -> {name: info}
        self.offered = defaultdict(set)          # catalogue -> names any character was offered
        self.fragment_met = defaultdict(Counter)  # catalogue -> fragment -> characters satisfying it
        self.characters = Counter()              # catalogue -> characters that reached it
        self.leaf_met = defaultdict(Counter)     # feat -> leaf index -> characters meeting it
        self._last = {}                          # catalogue -> (dataset, chooseable, character)

    def catalogue_for(self, frame):
        caller = frame.f_code.co_name
        if caller in FEAT_CALLERS:
            return 'feats'
        if caller in SPHERE_CALLERS:
            return 'sphere_talents'
        if caller == 'choosing_talents':
            local = frame.f_locals
            return f'class_options:{local.get("class_name") or "?"}:{local.get("dict_name") or "?"}'
        return f'other:{caller}'

    def record(self, catalogue, character, dataset, result):
        held = character.chooseable
        offered_now = set(result)
        pooled, offered = self.pooled[catalogue], self.offered[catalogue]
        for name, info in dataset.items():
            lower = str(name).lower()
            if lower not in pooled:
                pooled[lower] = info
            if lower in offered_now or lower in held:
                offered.add(lower)
        self._last[catalogue] = (dataset, set(held), character)

    def close_generation(self):
        """Once per character: which fragments did THIS character satisfy, per catalogue. Read off
        the last call, when the character's pool of satisfied words is at its largest.

        The feat catalogue is decided by the typed checker, so it is measured leaf by leaf through
        that checker (an unread leaf by the text matcher, exactly as generation does); everything
        else is measured fragment by fragment through the text matcher."""
        for catalogue, (dataset, held, character) in self._last.items():
            self.characters[catalogue] += 1
            if catalogue == 'feats':
                table = requirements.feat_table()
                facts = requirements.Facts(character)
                unread = lambda leaf: generic_func.fragment_text_matches(          # noqa: E731
                    character, requirements.unread_text(leaf))
                # Every row of the table, not only the feats in this last call's dataset: the
                # last call is often a narrow pool (a class's bonus feats), and a leaf can only be
                # called a blocker if no character met it -- whichever pool that character was
                # last shown.
                for name, row in table.items():
                    met = self.leaf_met[name]
                    for index, leaf in enumerate(requirements.leaves(row['req'])):
                        if requirements.check(leaf, facts, unread)[0] is requirements.MET:
                            met[index] += 1
                continue
            seen = set()
            for info in dataset.values():
                for fragment in fragments_of(info)[0]:
                    if fragment in seen:
                        continue
                    seen.add(fragment)
                    if generic_func.prereq_part_satisfied(fragment, held):
                        self.fragment_met[catalogue][fragment] += 1
        self._last = {}


def patch_everywhere(name, replacement, original):
    touched = [mod for mod in list(sys.modules.values()) if getattr(mod, name, None) is original]
    for mod in touched:
        setattr(mod, name, replacement)
    return touched


def observe(classes, levels, seeds):
    observation = Observation()
    original = generic_func.no_prereq_loop

    def spy(character, dataset, *args, **kwargs):
        result = original(character, dataset, *args, **kwargs)
        try:
            observation.record(observation.catalogue_for(sys._getframe(1)), character, dataset, result)
        except Exception as error:                      # the census must never change a character
            print(f'census spy: {error!r}', file=sys.stderr)
        return result

    touched = patch_everywhere('no_prereq_loop', spy, original)
    generated, errors = 0, []
    try:
        for class_index, name in enumerate(classes):
            for level_index, level in enumerate(levels):
                for index, base_seed in enumerate(seeds):
                    # A DIFFERENT seed for every character. Race, region, alignment and deity are
                    # the first things rolled, before the class matters, so one seed shared across
                    # the classes gave all 408 characters the same two races -- and the first
                    # census blamed "race" for feats that simply never met a character of theirs.
                    seed = base_seed + 1000 * class_index + 100 * level_index
                    # Spheres on for the second seed onward: sphere talents are only chosen then, and
                    # the first seed keeps the plain-casting population the other catalogues need.
                    spheres = 'Y' if index else 'N'
                    try:
                        with redirect_stdout(io.StringIO()):
                            payload = invariants.main_test.generate_random_char(
                                class_choice=name, chosen_BAB='random', multi_class='N',
                                userInput_race='random', userInput_region='random',
                                alignment_input='random', userInput_gender='random', deity_flag='random',
                                high_level=level, low_level=level, gold_num=10000,
                                num_dice='4', num_sides='6', use_backstory_api='N',
                                spheres_flag=spheres, seed=seed)
                        if isinstance(payload, dict) and payload.get('error'):
                            errors.append(f'{name} L{level} seed {seed}: {payload["error"]}')
                    except Exception as error:
                        errors.append(f'{name} L{level} seed {seed}: {error!r}')
                    generated += 1
                    observation.close_generation()
    finally:
        for mod in touched:
            setattr(mod, 'no_prereq_loop', original)
    return observation, generated, errors


def summarise_observed(observation, races, class_names):
    """Per catalogue: totals, the dead ends with their blockers, and the never-checked tally."""
    out = {}
    for catalogue in sorted(observation.pooled):
        pooled = observation.pooled[catalogue]
        offered = observation.offered[catalogue]
        met = observation.fragment_met[catalogue]
        names = set(pooled)
        dead, blocker_kinds, waived = {}, Counter(), Counter()
        waived_options = 0
        for name in sorted(names):
            row = requirements.feat_table().get(name) if catalogue == 'feats' else None
            if row is not None:
                # Typed: a leaf is a blocker when no character in the population met it, and
                # "unchecked" when it is still an unread fragment a filter word waves through.
                found = list(requirements.leaves(row['req']))
                unread_leaves = [leaf for leaf in found if leaf['kind'] in ('unparsed', 'proficiency')]
                skipped_kinds = {waived_kind(requirements.unread_text(leaf)) for leaf in unread_leaves
                                 if FILTER_PATTERN.search(requirements.unread_text(leaf))}
                if any(leaf['kind'] == 'skill_ranks' for leaf in found):
                    skipped_kinds.add(SKILL_RANKS_PARTIAL)
                if skipped_kinds:
                    waived_options += 1
                    for kind in skipped_kinds:
                        waived[kind] += 1
                if name in offered:
                    continue
                never = [leaf for index, leaf in enumerate(found) if not observation.leaf_met[name].get(index)]
                kinds = sorted({TYPED_KIND_LABELS.get(leaf['kind'])
                                or classify(requirements.unread_text(leaf), races, class_names, names)
                                for leaf in never}) or ['no single character met every requirement']
                for kind in kinds:
                    blocker_kinds[kind] += 1
                dead[name] = {'kinds': kinds,
                              'blockers': [requirements.unread_text(leaf) or json.dumps(leaf) for leaf in never],
                              'prerequisites': determine_prerequisite_name(pooled[name])}
                continue
            gated, skipped = fragments_of(pooled[name])
            if skipped:
                waived_options += 1
                for kind in {waived_kind(fragment) for fragment in skipped}:
                    waived[kind] += 1
            if name in offered:
                continue
            blockers = [fragment for fragment in gated if not met.get(fragment)]
            # Every fragment was met by someone, just never all by one character: a real
            # combination the sample did not produce, or a genuinely narrow option.
            kinds = sorted({classify(fragment, races, class_names, names) for fragment in blockers}) \
                or ['no single character met every requirement']
            for kind in kinds:
                blocker_kinds[kind] += 1
            dead[name] = {'kinds': kinds, 'blockers': blockers,
                          'prerequisites': determine_prerequisite_name(pooled[name])}
        out[catalogue] = {
            'method': 'observed eligibility',
            'characters': observation.characters[catalogue],
            'options': len(names),
            'reachable': len(names & offered),
            'unreachable': len(dead),
            'unreachable_by_kind': dict(sorted(blocker_kinds.items(), key=lambda kv: -kv[1])),
            'unreachable_options': dead,
            'options_with_an_unchecked_requirement': waived_options,
            'unchecked_by_kind': dict(sorted(waived.items(), key=lambda kv: -kv[1])),
        }
    return out


# --------------------------------------------------------------------------- #
# Feats the chooser is never handed at all
# --------------------------------------------------------------------------- #
def feats_not_pooled(observation):
    """Rows of the two feat files that never reached `no_prereq_loop` under the feat choosers, by
    type. Some are right to be absent (Monster feats, Mythic feats chosen by their own code);
    the census lists them all and leaves the reason to the gate's exceptions."""
    import pandas as pd
    pooled = set(observation.pooled.get('feats', {}))
    by_type = defaultdict(list)
    for rel, source in (('data/feats.csv', 'feats.csv'), ('data/Metzofitz_Feats.csv', 'Metzofitz_Feats.csv')):
        frame = pd.read_csv(REPO / rel, sep='|', on_bad_lines='skip')
        for name, kind in zip(frame['name'].astype(str), frame['type'].astype(str)):
            if name.strip().lower() not in pooled:
                by_type[f'{source}: {kind}'].append(name.strip())
    return {key: {'count': len(names), 'examples': sorted(set(names))[:8]}
            for key, names in sorted(by_type.items(), key=lambda kv: -len(kv[1]))}


# --------------------------------------------------------------------------- #
# Structure: the uniform choosers
# --------------------------------------------------------------------------- #
def load(rel):
    return json.loads((REPO / rel).read_text(encoding='utf-8'))


def census_archetypes(class_data, rollable):
    """`createACharacter.archetype_data` strips " (unchained)", capitalises the class name and
    indexes archetypes.json with the result. A group nothing resolves to is never rolled."""
    table = load('Backend/json/archetypes.json')
    resolves = {name: name.replace(' (unchained)', '').capitalize() for name in rollable}
    used = set(resolves.values())
    # An empty group is not a dead end: there is nothing in it to miss.
    orphaned = {group: sorted(table[group]) for group in table if group not in used and table[group]}
    without = sorted(name for name, key in resolves.items() if key not in table)
    return {
        'method': 'structure',
        'options': sum(len(group) for group in table.values()),
        'reachable': sum(len(table[group]) for group in table if group in used),
        'unreachable': sum(len(names) for names in orphaned.values()),
        'unreachable_groups': {group: {'count': len(names), 'reason': 'no rollable class resolves to this key',
                                       'examples': names[:6]} for group, names in orphaned.items()},
        'rollable_classes_with_no_archetypes': without,
    }


def census_domains(rollable):
    """A cleric's domains are two of the deity's own `Domains`, looked up title-cased in
    cleric_domains.json. A table entry no deity lists is never rolled; a deity domain with no
    entry is rolled and then silently dropped. The subdomain table is read by nothing."""
    table = load('Backend/json/cleric_domains.json')
    deities = load('Backend/json/deity.json')
    domains = table.get('domains', {})
    listed = defaultdict(list)
    for rows in deities.values():
        for row in rows:
            for domain in row.get('Domains') or []:
                listed[str(domain).title()].append((row.get('Name') or ['?'])[0])
    never_granted = sorted(name for name in domains if name not in listed)
    dropped = {name: sorted(set(who))[:6] for name, who in sorted(listed.items()) if name not in domains}
    subdomains = table.get('subdomains', {})
    return {
        'cleric_domains': {
            'method': 'structure', 'options': len(domains),
            'reachable': len(domains) - len(never_granted), 'unreachable': len(never_granted),
            'unreachable_by_kind': {'no deity grants it': len(never_granted)} if never_granted else {},
            'unreachable_options': {name: {'kinds': ['no deity grants it']} for name in never_granted},
            'granted_by_a_deity_but_missing_from_the_table': dropped,
        },
        'cleric_subdomains': {
            'method': 'structure', 'options': len(subdomains), 'reachable': 0,
            'unreachable': len(subdomains),
            'unreachable_groups': {'subdomains': {
                'count': len(subdomains), 'reason': 'no chooser reads cleric_domains.json["subdomains"]',
                'examples': sorted(subdomains)[:6]}},
        },
        'druid_domains': {
            'method': 'structure', 'options': len(load('Backend/json/druid_domains.json')),
            'reachable': len(load('Backend/json/druid_domains.json')), 'unreachable': 0,
            'note': 'rolled uniformly (domain_inquisition.domain_chooser), no requirement read',
        },
    }


def census_uniform_class_options(observation):
    """The class-option pools `generic_class_option_chooser` / `generic_multi_chooser` roll
    uniformly. Every key is reachable; what is counted is how many carry a prerequisite that the
    chooser never reads."""
    from build_class_feature_changes import SECTIONS, dig
    class_dir = BACKEND / 'json' / 'class_data'
    observed_buckets = {key.split(':')[2] for key in observation.pooled if key.startswith('class_options:')}
    out = {}
    for bucket, sources in sorted(SECTIONS.items()):
        options, with_prereq, examples = 0, 0, []
        for filename, path in sources:
            data = json.loads((class_dir / filename).read_text(encoding='utf-8'))
            for pool in dig(data, path):
                for name, info in pool.items():
                    options += 1
                    text = determine_prerequisite_name(info) if isinstance(info, dict) else ''
                    if text:
                        with_prereq += 1
                        if len(examples) < 4:
                            examples.append(f'{name}: {text}')
        checked = any(bucket.lower() in observed.lower() or observed.lower() in bucket.lower()
                      for observed in observed_buckets)
        out[bucket] = {'options': options, 'with_a_prerequisite': with_prereq,
                       'prerequisites_read_by_a_chooser': checked, 'examples': examples}
    return {'method': 'structure', 'buckets': out,
            'note': 'a bucket whose prerequisites are not read hands its options to characters that '
                    'may not qualify; one that IS read appears above under class_options:<class>:<bucket>'}


def census_spells(class_data, rollable):
    """Per casting class: the spells on its list (its own column, or the one
    `spells.class_for_spells_attr` points it at) against the highest spell level it can ever cast."""
    import pandas as pd
    spells = pd.read_csv(REPO / 'data/spells.csv', sep='|')

    class Stub:
        classes = None

    per_class, castable_by_someone = {}, set()
    for name in sorted(rollable):
        casting = str(class_data[name].get('casting level', 'none')).lower()
        if casting == 'none':
            continue
        stub = Stub()
        stub.classes = [{'name': name}]
        class_for_spells_attr(stub)
        column = stub.classes[0].get('class_for_spells', name)
        if column not in spells.columns:
            per_class[name] = {'column': column, 'note': 'no such column in spells.csv -- its spells come '
                                                         'from another table, or it has none'}
            continue
        entry = {'casting_level_string': casting, 'level': 20, 'name': name}
        try:
            caster_formula(None, 20, entry)
            cap = int(entry.get('highest_spell_known', 0))
        except Exception as error:
            per_class[name] = {'column': column, 'note': f'caster_formula failed: {error!r}'}
            continue
        levels = pd.to_numeric(spells[column], errors='coerce')
        on_list = spells[levels.notna()]
        beyond = on_list[levels[levels.notna()] > cap]
        castable_by_someone.update(on_list[levels[levels.notna()] <= cap]['name'].astype(str))
        per_class[name] = {
            'column': column, 'highest_spell_level_at_20': cap, 'on_list': int(len(on_list)),
            'unreachable': int(len(beyond)),
            'unreachable_examples': sorted(beyond['name'].astype(str))[:6],
        }
    every = set(spells['name'].astype(str))
    stranded = sorted(every - castable_by_someone)
    return {
        'method': 'structure', 'options': len(every),
        'reachable': len(castable_by_someone), 'unreachable': len(stranded),
        'unreachable_by_kind': ({'on no rollable class list at a castable level': len(stranded)}
                                if stranded else {}),
        'unreachable_examples': stranded[:12],
        'note': 'a spell is reachable when some rollable class has it at a level that class can cast '
                'by 20th; spells granted only by a domain, bloodline or other feature are not followed',
        'per_class': per_class,
    }


# --------------------------------------------------------------------------- #
# Report
# --------------------------------------------------------------------------- #
def write_doc(census):
    lines = [
        '# Reachability census',
        '',
        '**Generated** by `Backend/scripts/build/census_reachability.py`. Do not edit by hand; '
        're-run the script. The full lists are in `Backend/json/requirements/reachability_census.json`.',
        '',
        f'Population: {census["population"]["generated"]} characters '
        f'({len(census["population"]["classes"])} classes x levels {census["population"]["levels"]} '
        f'x {len(census["population"]["seeds"])} seeds), {census["population"]["errors"]} failed to generate.',
        '',
        'An option is **reachable** when some character was offered it (observed catalogues) or its '
        'table key can be reached (structural ones). **Unchecked** counts options carrying a '
        'requirement the chooser never reads.',
        '',
        '| Catalogue | Method | Options | Reachable | Unreachable | Unchecked |',
        '|---|---|---:|---:|---:|---:|',
    ]
    for name, row in census['catalogues'].items():
        if 'options' not in row:
            continue
        lines.append(f'| `{name}` | {row.get("method", "")} | {row["options"]} | {row["reachable"]} | '
                     f'{row["unreachable"]} | {row.get("options_with_an_unchecked_requirement", "")} |')
    lines += ['', '## What blocks the unreachable options', '']
    for name, row in census['catalogues'].items():
        kinds = row.get('unreachable_by_kind')
        if not kinds:
            continue
        lines += [f'### `{name}`', '', '| Blocker | Options |', '|---|---:|']
        lines += [f'| {kind} | {count} |' for kind, count in kinds.items()]
        examples = list(row.get('unreachable_options', {}).items())[:6]
        if examples:
            lines += ['', 'Examples:', '']
            lines += [f'- **{option}** — `{info.get("prerequisites", "")}`' for option, info in examples]
        lines.append('')
    lines += ['## Requirements that are never checked', '']
    for name, row in census['catalogues'].items():
        kinds = row.get('unchecked_by_kind')
        if not kinds:
            continue
        lines += [f'### `{name}`', '', '| Waved through | Options |', '|---|---:|']
        lines += [f'| {kind} | {count} |' for kind, count in kinds.items()]
        lines.append('')
    buckets = census['catalogues'].get('uniform_class_options', {}).get('buckets', {})
    if buckets:
        lines += ['### Class-option buckets rolled uniformly', '',
                  '| Bucket | Options | With a prerequisite | Prerequisite read |', '|---|---:|---:|---|']
        lines += [f'| `{bucket}` | {row["options"]} | {row["with_a_prerequisite"]} | '
                  f'{"yes" if row["prerequisites_read_by_a_chooser"] else "no"} |' for bucket, row in buckets.items()]
        lines.append('')
    structural = [(name, row) for name, row in census['catalogues'].items() if row.get('unreachable_groups')]
    if structural:
        lines += ['## Tables nothing reaches', '']
        for name, row in structural:
            for group, info in row['unreachable_groups'].items():
                lines.append(f'- `{name}` / **{group}**: {info["count"]} options — {info["reason"]} '
                             f'(e.g. {", ".join(info["examples"][:4])})')
        lines.append('')
    not_pooled = census.get('feats_never_handed_to_the_chooser') or {}
    if not_pooled:
        lines += ['## Feat rows the chooser is never handed', '', '| File: type | Rows | Examples |', '|---|---:|---|']
        lines += [f'| {key} | {row["count"]} | {", ".join(row["examples"][:4])} |' for key, row in not_pooled.items()]
        lines.append('')
    lines += ['## Not yet censused', '']
    lines += [f'- **{name}** — {why}' for name, why in census['pending'].items()]
    lines.append('')
    OUT_DOC.write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--classes', help='comma-separated class names (default: every rollable class)')
    parser.add_argument('--levels', default='1,10,20')
    parser.add_argument('--seeds', type=int, default=2, help='seeds per class and level (the 2nd onward run with Spheres on)')
    parser.add_argument('--no-write', action='store_true', help='print the summary only')
    args = parser.parse_args()

    rollable = invariants.generatable_classes()
    classes = [c.strip() for c in args.classes.split(',')] if args.classes else rollable
    levels = [int(level) for level in args.levels.split(',')]
    seeds = [9100 + index for index in range(args.seeds)]
    class_data = load('Backend/json/class_data.json')
    races = race_names()
    class_names = {name.lower() for name in class_data} | {name.lower().replace(' (unchained)', '') for name in class_data}

    print(f'census: {len(classes)} classes x {len(levels)} levels x {len(seeds)} seeds ...', flush=True)
    observation, generated, errors = observe(classes, levels, seeds)

    catalogues = summarise_observed(observation, races, class_names)
    catalogues['archetypes'] = census_archetypes(class_data, rollable)
    catalogues.update(census_domains(rollable))
    catalogues['uniform_class_options'] = census_uniform_class_options(observation)
    catalogues['spells'] = census_spells(class_data, rollable)

    census = {
        'generated_by': 'Backend/scripts/build/census_reachability.py',
        'input_files': list(INPUT_FILES),
        'data_hash': data_hash(),
        'population': {'classes': classes, 'levels': levels, 'seeds': seeds, 'generated': generated,
                       'errors': len(errors), 'error_examples': errors[:5]},
        'catalogues': catalogues,
        'feats_never_handed_to_the_chooser': feats_not_pooled(observation),
        'pending': PENDING,
    }

    print(f'\n{generated} characters, {len(errors)} failed')
    print(f'{"catalogue":44} {"options":>8} {"reach":>7} {"dead":>6} {"unchecked":>10}')
    for name, row in catalogues.items():
        if 'options' in row:
            print(f'{name[:44]:44} {row["options"]:8} {row["reachable"]:7} {row["unreachable"]:6} '
                  f'{str(row.get("options_with_an_unchecked_requirement", "")):>10}')
    if not args.no_write:
        OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
        OUT_JSON.write_text(json.dumps(census, indent=1, sort_keys=False, ensure_ascii=False) + '\n',
                            encoding='utf-8', newline='\n')
        write_doc(census)
        print(f'\nwrote {OUT_JSON.relative_to(REPO)} and {OUT_DOC.relative_to(REPO)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
