"""The typed requirement checker and the reader that feeds it.

    C:\\Python310\\python.exe Backend/scripts/tests/test_requirements.py

WHAT THIS ASSERTS
-----------------
`utils/class_func/requirements.py` answers whether a character meets a requirement tree;
`scripts/build/build_requirements.py` reads prose into those trees. Neither is in the generation
pipeline yet, so this is where their behaviour is held:

1. **Each leaf says the right thing** about a character built by hand, on both sides of its
   threshold -- including the three the text matcher got wrong for everyone: a character's own
   race (and what a half-elf counts as), its deity under any spelling, and a class level.
2. **Three answers, and UNKNOWN never flips one.** An unread leaf beside a failed one is still a
   failure; beside a met alternative it is still a pass; alone it is UNKNOWN.
3. **The reader reads what a person would.** Representative prerequisites from the two feat files,
   including "elf, half-elf, or gnome" (three comma fragments that mean ONE alternative) and a
   feat named in a spelling the data does not use.
4. **A story requirement never blocks** and gives up its text as a hook.

PROVEN BY BREAKING IT: the run ends by un-lowering the race comparison -- the original bug -- and
re-running check 1 against a scratch report. It must FAIL.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'build'))
from _harness import BACKEND, Report                                                # noqa: E402

sys.path.insert(0, str(BACKEND))
import build_requirements as builder                                                 # noqa: E402
from utils.class_func import names, requirements                                         # noqa: E402
from utils.class_func.requirements import MET, UNKNOWN, UNMET, Facts, check, story_hooks  # noqa: E402

REPORT = Report('test_requirements')


NOT_DRUID = {'kind': 'not', 'of': {'kind': 'class_level', 'class': 'druid', 'min': 1}, 'text': 'cannot be a druid'}


class Hero:
    """The slice of a character the checker reads: a half-elf cleric 7 / fighter 2 of Desna."""

    def __init__(self, **overrides):
        self.str, self.dex, self.con, self.int, self.wis, self.cha = 14, 12, 13, 10, 17, 15
        self.bab_total = 6
        self.level = 9
        self.casting_level_num = 7
        self.classes = [
            {'name': 'cleric', 'level': 7, 'casting_level_string': 'high', 'highest_spell_known': 4},
            {'name': 'fighter', 'level': 2, 'casting_level_string': 'none'},
        ]
        self.chosen_race = 'Half-Elf'
        self.alignment = 'chaotic good'
        self.deity_choice = {'Name': ['Desna'], 'Domains': ['Chaos', 'Good', 'Liberation', 'Luck', 'Travel']}
        self.chooseable = {'Power Attack', 'power attack', 'Weapon Focus (Starknife)', 'channel energy',
                           'channel energy class feature', 'Half-Elf'}
        self.class_options_chosen = {'sun blessing'}
        self.save_bases = {'fort': 8, 'ref': 2, 'will': 5}
        self.languages_known = ['Common', 'Elven']
        self.age = 34
        self.PlayableRaces = {'Core': {'Half-Elf': {'Medium': 'x'}, 'Halfling': {'Small': 'x'}}, 'NonCore': {}}
        self.homebrew_feat_amount = 'N'
        for key, value in overrides.items():
            setattr(self, key, value)


def verdict(node, hero=None):
    return check(node, Facts(hero or Hero()))[0]


def check_leaves(report):
    cases = (
        # (leaf, expected, what)
        ({'kind': 'ability', 'ability': 'wis', 'min': 17}, MET, 'Wis 17 at Wis 17'),
        ({'kind': 'ability', 'ability': 'wis', 'min': 18}, UNMET, 'Wis 18 at Wis 17'),
        ({'kind': 'bab', 'min': 6}, MET, 'BAB +6 at +6'),
        ({'kind': 'bab', 'min': 7}, UNMET, 'BAB +7 at +6'),
        ({'kind': 'character_level', 'min': 9}, MET, 'character level 9 at 9'),
        ({'kind': 'character_level', 'min': 10}, UNMET, 'character level 10 at 9'),
        ({'kind': 'class_level', 'class': 'cleric', 'min': 7}, MET, 'cleric level 7'),
        ({'kind': 'class_level', 'class': 'cleric', 'min': 8}, UNMET, 'cleric level 8 at 7'),
        ({'kind': 'class_level', 'class': 'fighter', 'min': 2}, MET, 'the second class counts'),
        ({'kind': 'class_level', 'class': 'wizard', 'min': 1}, UNMET, 'a class the character does not have'),
        ({'kind': 'caster_level', 'min': 7}, MET, 'caster level 7'),
        ({'kind': 'caster_level', 'min': 8}, UNMET, 'caster level 8 at 7'),
        ({'kind': 'spellcasting', 'level': 4}, MET, 'casts 4th-level spells'),
        ({'kind': 'spellcasting', 'level': 5}, UNMET, 'does not cast 5th-level spells'),
        ({'kind': 'spellcasting', 'level': 1, 'tradition': 'divine'}, MET, 'a cleric casts divine spells'),
        ({'kind': 'spellcasting', 'level': 1, 'tradition': 'arcane'}, UNMET, 'a cleric casts no arcane spells'),
        ({'kind': 'race', 'races': ['half-elf']}, MET, "a character's OWN race, as the data capitalises it"),
        ({'kind': 'race', 'races': ['elf']}, MET, 'a half-elf counts as an elf'),
        ({'kind': 'race', 'races': ['human', 'dwarf']}, MET, 'a half-elf counts as a human'),
        ({'kind': 'race', 'races': ['tiefling', 'sylph']}, UNMET, 'a race the character is not'),
        ({'kind': 'deity', 'name': 'Desna'}, MET, 'the deity it worships'),
        ({'kind': 'deity', 'name': 'desna'}, MET, 'the deity, in another casing'),
        ({'kind': 'deity', 'name': 'Zon-Kuthon'}, UNMET, 'a deity it does not worship'),
        ({'kind': 'alignment', 'allow': ['cg', 'cn', 'ce']}, MET, 'chaotic'),
        ({'kind': 'alignment', 'allow': ['lg', 'ln', 'le']}, UNMET, 'not lawful'),
        ({'kind': 'size', 'size': 'medium', 'compare': 'exact'}, MET, 'Medium'),
        ({'kind': 'size', 'size': 'small', 'compare': 'at_least'}, MET, 'Small or larger'),
        ({'kind': 'size', 'size': 'large', 'compare': 'at_least'}, UNMET, 'not Large or larger'),
        ({'kind': 'feat', 'name': 'power attack'}, MET, 'a held feat'),
        ({'kind': 'feat', 'name': 'weapon focus'}, MET, 'a held feat with a chosen parameter'),
        ({'kind': 'feat', 'name': 'cleave'}, UNMET, 'a feat not held'),
        ({'kind': 'class_feature', 'name': 'channel energy'}, MET, 'a class feature'),
        ({'kind': 'class_feature', 'name': 'wild shape'}, UNMET, 'a class feature it lacks'),
        ({'kind': 'race_trait', 'name': 'elf blood'}, MET, 'a racial trait its race lists'),
        ({'kind': 'race_trait', 'name': 'darkvision'}, UNMET, 'a racial trait its race does not list'),
        ({'kind': 'creature_type', 'types': ['humanoid']}, MET, 'a half-elf is a humanoid'),
        ({'kind': 'creature_type', 'types': ['fey', 'dragon']}, UNMET, 'not a fey or a dragon'),
        ({'kind': 'manifester_level', 'min': 1}, UNMET, 'no psionic class'),
        ({'kind': 'archetype', 'name': 'drunken master'}, UNMET, 'an archetype it did not roll'),
        ({'kind': 'outside_model', 'what': 'veilweaving'}, UNMET, 'something the generator does not build'),
        ({'kind': 'lost_in_data', 'text': 'benefit you gain a bonus'}, UNMET, 'a prerequisite the feat file lost'),
        ({'kind': 'maneuvers_known', 'min': 1}, UNMET, 'no martial path, so no maneuvers'),
        ({'kind': 'initiator_level', 'min': 1}, UNMET, 'no martial path, so no initiator level'),
        ({'kind': 'mythic_tier', 'min': 1}, UNMET, 'not mythic'),
        ({'kind': 'skill_ranks', 'skill': 'acrobatics', 'min': 9}, MET, '9 ranks are possible at level 9'),
        ({'kind': 'skill_ranks', 'skill': 'acrobatics', 'min': 10}, UNMET, '10 ranks are not possible at level 9'),
        ({'kind': 'story', 'text': 'you were raised by wolves'}, MET, 'a story requirement'),
        ({'kind': 'unparsed', 'text': 'able to initiate maneuvers'}, UNKNOWN, 'an unread fragment'),
        ({'kind': 'proficiency', 'with': 'heavy armor'}, MET, 'a fighter is proficient with heavy armor'),
        ({'kind': 'proficiency', 'with': 'scimitar'}, MET, 'a fighter is proficient with martial weapons'),
        ({'kind': 'proficiency', 'with': 'whip'}, UNMET, 'the whip is exotic, and neither class names it'),
        ({'kind': 'proficiency', 'with': 'weapon'}, MET, "the feat's own weapon, whichever it is"),
        ({'kind': 'proficiency', 'with': 'a skith'}, UNKNOWN, 'a weapon the tables do not know stays unread'),
        (NOT_DRUID, MET, 'a cleric / fighter is not a druid'),
        ({'kind': 'not', 'of': {'kind': 'class_level', 'class': 'cleric', 'min': 1}, 'text': 'cannot be a cleric'},
         UNMET, 'a cleric cannot meet "cannot be a cleric"'),
        ({'kind': 'not', 'of': {'kind': 'unparsed', 'text': 'has a tail'}, 'text': 'cannot have a tail'},
         UNKNOWN, 'a "not" around something unread is unread, never a pass'),
        ({'kind': 'deity', 'name': 'any deity', 'whichever': True}, MET, 'a patron deity, whichever'),
        ({'kind': 'not', 'of': {'kind': 'deity', 'name': 'any deity', 'whichever': True}, 'text': 'no patron deity'},
         UNMET, 'a worshipper of Desna has a patron deity'),
        ({'kind': 'feats_of_kind', 'tag': 'combat', 'min': 2}, MET, 'Power Attack and Weapon Focus are two combat feats'),
        ({'kind': 'feats_of_kind', 'tag': 'combat', 'min': 3}, UNMET, 'two combat feats are not three'),
        ({'kind': 'feats_of_kind', 'tag': 'metamagic', 'min': 1}, UNMET, 'no metamagic feat is held'),
        ({'kind': 'base_save', 'save': 'fort', 'min': 6}, MET, 'base Fortitude +6'),
        ({'kind': 'base_save', 'save': 'ref', 'min': 3}, UNMET, 'base Reflex is +2'),
        ({'kind': 'language', 'name': 'Elven'}, MET, 'speaks Elven'),
        ({'kind': 'language', 'name': 'Draconic'}, UNMET, 'does not speak Draconic'),
        ({'kind': 'age', 'min': 30}, MET, '34 years old'),
        ({'kind': 'age', 'min': 100}, UNMET, 'not a hundred years old'),
        ({'kind': 'class_option', 'name': 'sun blessing'}, MET, 'an option the character chose'),
        ({'kind': 'class_option', 'name': 'moon blessing'}, UNMET, 'an option it did not choose'),
        ({'kind': 'spellcasting', 'level': 4, 'mode': 'prepared'}, MET, 'a cleric prepares 4th-level spells'),
        ({'kind': 'spellcasting', 'level': 5, 'mode': 'prepared'}, UNMET, 'but not 5th'),
        ({'kind': 'spellcasting', 'level': 1, 'mode': 'spontaneous'}, UNMET, 'and casts nothing spontaneously'),
        ({'kind': 'spellcasting', 'level': 1, 'mode': 'prepared', 'tradition': 'arcane'}, UNMET, 'nor prepares arcane spells'),
    )
    for leaf, expected, what in cases:
        got = verdict(leaf)
        report.check(got is expected, f'{what}: {leaf} gave {got!r}, expected {expected!r}')
    elf_wizard = Hero(chosen_race='Elf', classes=[{'name': 'wizard', 'level': 3, 'casting_level_string': 'high',
                                                    'highest_spell_known': 2}])
    report.check(verdict({'kind': 'proficiency', 'with': 'longbow'}, elf_wizard) is MET,
                 'an elf is proficient with the longbow, whatever its class')
    report.check(verdict({'kind': 'proficiency', 'with': 'longbow'},
                         Hero(classes=elf_wizard.classes)) is UNMET, 'a half-elf wizard is not')
    report.check(verdict({'kind': 'proficiency', 'with': 'sling'}, elf_wizard) is UNMET,
                 'a wizard is proficient with five weapons, and the sling is not one')
    small = Hero(chosen_race='Halfling')
    report.check(verdict({'kind': 'size', 'size': 'small', 'compare': 'exact'}, small) is MET, 'a halfling is Small')
    report.check(verdict({'kind': 'race', 'races': ['elf']}, small) is UNMET, 'a halfling is not an elf')
    # A class feature is asked of the name registry: the class must have reached the level that
    # grants it, however the word pool was seeded -- and an archetype's feature needs the archetype.
    def warpriest(level):
        return Hero(classes=[{'name': 'warpriest', 'level': level, 'casting_level_string': 'mid',
                              'highest_spell_known': 1}],
                    chooseable={'fervor', 'fervor class feature'},
                    class_data={'warpriest': {'fervor': 'x', 'blessings': 'x'}})
    report.check(verdict({'kind': 'class_feature', 'name': 'fervor'}, warpriest(1)) is UNMET,
                 'a warpriest gains fervor at 2nd level; a 1st-level one was given it')
    report.check(verdict({'kind': 'class_feature', 'name': 'fervor'}, warpriest(2)) is MET,
                 'a 2nd-level warpriest has fervor')
    monk = dict(classes=[{'name': 'monk', 'level': 5, 'casting_level_string': 'none'}])
    report.check(verdict({'kind': 'class_feature', 'name': 'drunken ki'}, Hero(**monk)) is UNMET,
                 'drunken ki without the Drunken Master archetype')
    drunk = Hero(archetypes_per_class=[{'Drunken Master': {}}], **monk)
    report.check(verdict({'kind': 'class_feature', 'name': 'drunken ki'}, drunk) is MET,
                 'drunken ki with the Drunken Master archetype')
    report.check(verdict({'kind': 'archetype', 'name': 'drunken master'}, drunk) is MET, 'the archetype it rolled')
    report.check(verdict({'kind': 'class_feature', 'name': 'grit'},
                         Hero(chooseable={'grit', 'grit class feature'})) is MET,
                 'a feature that reached the pool from outside the class data (a feat that grants grit)')
    barbarian = Hero(classes=[{'name': 'barbarian', 'level': 4, 'casting_level_string': 'none'}])
    report.check(verdict({'kind': 'class_feature', 'name': 'rage power'}, barbarian) is MET,
                 'a requirement that says "rage power" is met by the "rage powers" a barbarian has')
    psion = Hero(classes=[{'name': 'psion', 'level': 6, 'casting_level_string': 'none'}])
    report.check(verdict({'kind': 'manifester_level', 'min': 5}, psion) is MET, 'a psion 6 has manifester level 5')
    # Path of War and mythic: what `path_of_war` and the mythic stake leave on the character.
    martial = Hero(mythic_rank=3, martial_knowledge={
        'maneuvers': {'mithral current': 3, 'golden lion': 1}, 'stances': {'mithral current': 1}, 'initiator_level': 4})
    for node, expected, why in (
            ({'kind': 'maneuvers_known', 'discipline': 'Mithral Current', 'min': 2}, MET, 'two maneuvers of a discipline it knows three of'),
            ({'kind': 'maneuvers_known', 'discipline': 'Golden Lion', 'min': 2}, UNMET, 'two maneuvers of a discipline it knows one of'),
            ({'kind': 'maneuvers_known', 'discipline': 'Mithral Current', 'min': 1, 'stance': True}, MET, 'a stance of a discipline it has one in'),
            ({'kind': 'maneuvers_known', 'discipline': 'Golden Lion', 'min': 1, 'stance': True}, UNMET, 'a stance of a discipline it has none in'),
            ({'kind': 'maneuvers_known', 'min': 4}, MET, 'four maneuvers of any discipline'),
            ({'kind': 'maneuvers_known', 'min': 5}, UNMET, 'five maneuvers of any discipline'),
            ({'kind': 'initiator_level', 'min': 4}, MET, 'its initiator level'),
            ({'kind': 'initiator_level', 'min': 5}, UNMET, 'an initiator level above its own'),
            ({'kind': 'mythic_tier', 'min': 3}, MET, 'its mythic tier'),
            ({'kind': 'mythic_tier', 'min': 4}, UNMET, 'a mythic tier above its own')):
        report.check(verdict(node, martial) is expected, f'{why}: {node}')
    report.check(verdict({'kind': 'creature_type', 'types': ['outsider']}, Hero(chosen_race='Aasimar')) is MET,
                 'an aasimar is a native outsider')
    # The type is the race entry's own type trait; a race that names none is a humanoid.
    for race, kind in (('Gathlain', 'fey'), ('Wyrwood', 'construct'), ('Vine Leshy', 'plant'),
                       ('Sahuagin', 'monstrous humanoid'), ('Yaddithian', 'aberration'), ('Strix', 'humanoid')):
        report.check(verdict({'kind': 'creature_type', 'types': [kind]}, Hero(chosen_race=race)) is MET,
                     f'a {race} is a {kind}')
    report.check(verdict({'kind': 'creature_type', 'types': ['humanoid']}, Hero(chosen_race='Gathlain')) is UNMET,
                 'a gathlain is not a humanoid')
    # A race with another race's subtype counts as it; a sense stated under "Senses" is a trait.
    report.check(verdict({'kind': 'race', 'races': ['elf']}, Hero(chosen_race='Aquatic Elf')) is MET,
                 'an aquatic elf counts as an elf')
    report.check(verdict({'kind': 'race', 'races': ['gnome']}, Hero(chosen_race='Svirfneblin')) is MET,
                 'a svirfneblin counts as a gnome')
    report.check(verdict({'kind': 'race', 'races': ['elf']}, Hero(chosen_race='Strix')) is UNMET,
                 'a strix does not count as an elf')
    report.check(verdict({'kind': 'race_trait', 'name': 'low-light vision'}, Hero(chosen_race='Tengu')) is MET,
                 'a tengu states low-light vision under Senses')
    report.check(verdict({'kind': 'race_trait', 'name': 'darkvision'}, Hero(chosen_race='Tengu')) is UNMET,
                 'a tengu has no darkvision')

    house = Hero(homebrew_feat_amount='Y')
    report.check(verdict({'kind': 'skill_ranks', 'skill': 'stealth', 'min': 20}, house) is MET,
                 'the house rules allow three ranks per level')


def check_skill_names(report):
    """A requirement's skill name is one of the skills the generator ranks, or it is not read."""
    for text, want in (
            ('Acrobatics', ['acrobatics']),
            ('Knowledge (arcana)', ['knowledge arcana']),
            ('knowledge (arcane)', ['knowledge arcana']),
            ('Knowledge (nature or planes)', ['knowledge nature', 'knowledge planes']),
            ('knowledge (religion) or (planes)', ['knowledge religion', 'knowledge planes']),
            ('Craft (alchemy)', ['craft']), ('craft (any)', ['craft']), ('any Perform skill', ['perform']),
            ('perform (acting) or bluff', ['perform', 'bluff']),
            ('jump skill', ['acrobatics']), ('and knowledge (religion)', ['knowledge religion']),
            # Not skills the generator ranks: never read as one.
            ('Knowledge (martial)', []), ('Autohypnosis', []), ('Profession (sailor)', []),
            ('acrobatics 7 ranks or fly', []), ('base attack bonus +3 or knowledge (martial)', []),
            ('knowledge (nature) or profession (gardener)', [])):
        report.check(names.skill_keys(text) == want, f'skill_keys({text!r}) = {names.skill_keys(text)}, expected {want}')
    every = names.skill_keys('any Knowledge skill')
    report.check(len(every) == 10 and all(key.startswith('knowledge ') for key in every),
                 f'"any Knowledge skill" is the ten Knowledge skills: {every}')
    known = set(names.skills())
    stray = sorted({leaf['skill'] for row in requirements.feat_table().values()
                    for leaf in requirements.leaves(row.get('req') or {})
                    if leaf.get('kind') == 'skill_ranks' and leaf['skill'] not in known})
    report.check(not stray, f'the table holds skill_ranks leaves for skills the generator does not rank: {stray}')


def check_story_hooks(report):
    """What a held feat's story requirement tells the biography."""
    curse = {'kind': 'story', 'text': 'carries a curse'}
    born = {'kind': 'story', 'text': 'has the Cursed Birth background'}
    ranks = {'kind': 'skill_ranks', 'skill': 'intimidate', 'min': 5}
    report.check(story_hooks({'all': [{'kind': 'bab', 'min': 1}, curse]}) == ['carries a curse'],
                 'a story leaf beside a mechanical one is told')
    report.check(story_hooks({'any': [curse, born]}) == ['carries a curse'],
                 f'alternatives tell ONE story, not all of them: {story_hooks({"any": [curse, born]})}')
    mixed = {'any': [{'all': [ranks, curse]}, born]}
    report.check(story_hooks(mixed) == ['has the Cursed Birth background'],
                 f'the branch that is story and nothing else is the one told: {story_hooks(mixed)}')
    report.check(story_hooks({'kind': 'bab', 'min': 1}) == [] and story_hooks({}) == [],
                 'no story requirement, no hook')
    # A story requirement never blocks, whatever it sits beside.
    report.check(verdict({'all': [{'kind': 'bab', 'min': 1}, curse]}) is MET, 'a story leaf blocked a feat')
    held = requirements.feat_story_hooks(['Accursed', 'Power Attack', 'accursed'])
    report.check(len(held) == 1 and held[0][0] == 'Accursed' and held[0][1],
                 f'the hooks of the feats a character holds, once per feat: {held}')


def check_trees(report):
    yes = {'kind': 'bab', 'min': 1}
    no = {'kind': 'bab', 'min': 99}
    unread = {'kind': 'unparsed', 'text': 'x'}
    cases = (
        ({}, MET, 'no requirement'),
        ({'all': [yes, yes]}, MET, 'all met'),
        ({'all': [yes, no]}, UNMET, 'one of all unmet'),
        ({'all': [yes, unread]}, UNKNOWN, 'all met but one unread'),
        ({'all': [no, unread]}, UNMET, 'an unread fragment does not rescue a failed requirement'),
        ({'any': [no, yes]}, MET, 'one alternative met'),
        ({'any': [no, no]}, UNMET, 'no alternative met'),
        ({'any': [unread, yes]}, MET, 'an unread alternative does not spoil a met one'),
        ({'any': [unread, no]}, UNKNOWN, 'the only hope is unread'),
        ({'all': [{'any': [no, yes]}, yes]}, MET, 'nested'),
    )
    for node, expected, what in cases:
        got, reasons = check(node, Facts(Hero()))
        report.check(got is expected, f'{what}: gave {got!r}, expected {expected!r}')
        report.check(bool(reasons) == (got is not MET), f'{what}: reasons {reasons!r} for verdict {got!r}')
    node = {'all': [{'kind': 'story', 'text': 'has a sworn enemy'}, yes]}
    report.check(verdict(node) is MET and story_hooks(node) == ['has a sworn enemy'],
                 f'a story leaf blocks nothing and yields its hook: {story_hooks(node)}')


def check_reader(report):
    rows = [(name, kind, text) for rel, _source in builder.SOURCES for name, kind, text in builder.read_rows(rel)]
    vocab = builder.Vocabulary(rows)
    read = lambda text: builder.read_prerequisite(text, vocab, {})          # noqa: E731
    cases = (
        ('Str 13, base attack bonus +6.', {'all': [{'kind': 'ability', 'ability': 'str', 'min': 13},
                                                   {'kind': 'bab', 'min': 6}]}),
        ('Elf, half-elf, or gnome', {'kind': 'race', 'races': ['elf', 'half-elf', 'gnome']}),
        ('Half-orc or orc.', {'kind': 'race', 'races': ['half-orc', 'orc']}),
        ('Worshiper of Zon-Kuthon.', {'kind': 'deity', 'name': 'Zon-Kuthon'}),
        ('Fighter level 4th', {'kind': 'class_level', 'class': 'fighter', 'min': 4}),
        ('4th-level fighter', {'kind': 'class_level', 'class': 'fighter', 'min': 4}),
        ('Character level 10th.', {'kind': 'character_level', 'min': 10}),
        ('Caster level 9th', {'kind': 'caster_level', 'min': 9}),
        ('Ability to cast 3rd-level arcane spells', {'kind': 'spellcasting', 'level': 3, 'tradition': 'arcane'}),
        ('Channel energy class feature.', {'kind': 'class_feature', 'name': 'channel energy'}),
        ('Rage power class feature', {'kind': 'class_feature', 'name': 'rage power'}),
        ('Fervor', {'kind': 'class_feature', 'name': 'fervor'}),
        ('Animal companion or mount class feature', {'any': [{'kind': 'class_feature', 'name': 'animal companion'},
                                                             {'kind': 'class_feature', 'name': 'mount'}]}),
        ('Keen senses racial trait', {'kind': 'race_trait', 'name': 'keen senses'}),
        ('Manifester level 5th', {'kind': 'manifester_level', 'min': 5}),
        ('Two Mithral Current maneuvers known', {'kind': 'maneuvers_known', 'discipline': 'Mithral Current', 'min': 2}),
        ('One Steel Serpent stance known', {'kind': 'maneuvers_known', 'discipline': 'Steel Serpent', 'min': 1,
                                            'stance': True}),
        ('Ability to initiate maneuvers', {'kind': 'maneuvers_known', 'min': 1}),
        ('Initiator level 3rd', {'kind': 'initiator_level', 'min': 3}),
        ('3rd mythic tier', {'kind': 'mythic_tier', 'min': 3}),
        ('9th level', {'kind': 'character_level', 'min': 9}),
        ('Sneak attack +3d6', {'any': [{'kind': 'class_level', 'class': 'rogue', 'min': 5},
                                       {'kind': 'class_level', 'class': 'ninja', 'min': 5},
                                       {'kind': 'class_level', 'class': 'slayer', 'min': 9}]}),
        ('Psychic strike +2d8', {'kind': 'class_level', 'class': 'soulknife', 'min': 7}),
        ('Benefit: You gain a +2 bonus on saves.', {'kind': 'lost_in_data',
                                                   'text': 'Benefit: You gain a +2 bonus on saves.'}),
        ('Fey', {'kind': 'creature_type', 'types': ['fey']}),
        ('Ability to channel energy', {'kind': 'class_feature', 'name': 'channel energy'}),
        ('Acrobatics 5 ranks', {'kind': 'skill_ranks', 'skill': 'acrobatics', 'min': 5}),
        ('Nongood alignment', {'kind': 'alignment', 'allow': ['ln', 'n', 'cn', 'le', 'ne', 'ce']}),
        ('Lawful good', {'kind': 'alignment', 'allow': ['lg']}),
        ('Size Large or larger', {'kind': 'size', 'size': 'large', 'compare': 'at_least'}),
        ('Point blank shot', {'kind': 'feat', 'name': 'point-blank shot'}),
        ('Base attack bonus +4 or monk level 4th', {'any': [{'kind': 'bab', 'min': 4},
                                                            {'kind': 'class_level', 'class': 'monk', 'min': 4}]}),
        ('You were raised by wolves.', {'kind': 'unparsed', 'text': 'you were raised by wolves'}),
        ('Cannot be a druid.', NOT_DRUID),
        # Something nobody has cannot be forbidden: "not <unknown>" would be met by everyone.
        ('You may not possess the flumph class feature.',
         {'kind': 'unparsed', 'text': 'you may not possess the flumph class feature'}),
        ('Any two critical feats', {'kind': 'feats_of_kind', 'tag': 'critical', 'min': 2}),
        ('At least three metamagic feats.', {'kind': 'feats_of_kind', 'tag': 'metamagic', 'min': 3}),
        ('Base Fortitude save +8', {'kind': 'base_save', 'save': 'fort', 'min': 8}),
        ('Speaks Draconic', {'kind': 'language', 'name': 'Draconic'}),
        ('Speaks Klingon', {'kind': 'unparsed', 'text': 'speaks klingon'}),
        ('100+ years old', {'kind': 'age', 'min': 100}),
        ('Able to prepare 5th-level spells', {'kind': 'spellcasting', 'level': 5, 'mode': 'prepared'}),
        ('Ability to spontaneously cast divine spells',
         {'kind': 'spellcasting', 'level': 1, 'mode': 'spontaneous', 'tradition': 'divine'}),
        ('Channel energy 4d6', {'any': [{'kind': 'class_level', 'class': 'cleric', 'min': 7},
                                        {'kind': 'class_level', 'class': 'warpriest', 'min': 11}]}),
        ('Arcane caster level 5th', {'all': [{'kind': 'caster_level', 'min': 5},
                                             {'kind': 'spellcasting', 'level': 1, 'tradition': 'arcane'}]}),
        ('Proficient with scimitar', {'kind': 'proficiency', 'with': 'scimitar', 'text': 'proficient with scimitar'}),
        ('', {}),
    )
    for text, expected in cases:
        got = read(text)
        report.check(got == expected, f'reading {text!r}: got {got}, expected {expected}')
    # Prose that merely CONTAINS a keyword is not read as that keyword.
    for text in ('must have defeated an evil outsider', 'gain a level in any class'):
        report.check(read(text).get('kind') == 'unparsed', f'{text!r} was read as {read(text)}')
    # An override reads a fragment once, for every feat that says it.
    overridden = builder.read_prerequisite('Con 13, you were raised by wolves', vocab,
                                           {'you were raised by wolves': {'kind': 'story', 'text': 'raised by wolves'}})
    report.check(overridden == {'all': [{'kind': 'ability', 'ability': 'con', 'min': 13},
                                        {'kind': 'story', 'text': 'raised by wolves'}]},
                 f'a fragment override was not applied: {overridden}')


def prove_the_checks_can_fail():
    """Put the original bug back: compare the race as the data spells it, un-lowered."""
    scratch = Report('scratch')
    original = requirements.Facts.__init__

    def unlowered(self, character):
        original(self, character)
        self.races = {str(character.chosen_race)}

    requirements.Facts.__init__ = unlowered
    try:
        check_leaves(scratch)
    finally:
        requirements.Facts.__init__ = original
    REPORT.check(any('race' in message for message in scratch.errors),
                 'the race comparison was un-lowered and check 1 still passed -- it is not testing the race')

    # A "not" that lets everything through, and a proficiency check that knows nothing.
    scratch = Report('scratch')
    leaf, placed = requirements._leaf, requirements.proficiency.proficient
    requirements._leaf = lambda node, facts: (MET, '') if node.get('kind') == 'not' else leaf(node, facts)
    requirements.proficiency.proficient = lambda *_args: None
    try:
        check_leaves(scratch)
    finally:
        requirements._leaf, requirements.proficiency.proficient = leaf, placed
    REPORT.check(any('cannot be a cleric' in message for message in scratch.errors),
                 'a "not" that always passes went unnoticed -- the negation is not tested')
    REPORT.check(any('heavy armor' in message for message in scratch.errors),
                 'a proficiency check that answers nothing went unnoticed')


def main():
    check_leaves(REPORT)
    check_trees(REPORT)
    check_story_hooks(REPORT)
    check_skill_names(REPORT)
    check_reader(REPORT)
    prove_the_checks_can_fail()
    return REPORT.finish('every leaf on both sides of its threshold, UNKNOWN never flips a verdict, the reader '
                         'reads representative prose; proven by breaking it')


if __name__ == '__main__':
    sys.exit(main())
