"""Picks made in the classic input fields, class rows left on Random, and the profession ranks.

    .venv/Scripts/python.exe Backend/scripts/tests/test_field_picks.py

WHAT THIS ASSERTS
-----------------
Playtesters of module 2.6.0 reported that a chosen deity, race or class "did not lock", and that a
character's professions showed their ranks among the skills. Each rule that came out of that has a
check here, on generated characters:

1. **A pick is matched forgivingly.** A race, class, region, alignment or deity spelled with
   different casing, spacing or punctuation resolves to the data's own name -- and "N" is True
   Neutral, which no client could pick before.
2. **A pick that names nothing is rolled AND reported.** The character still generates;
   ``selection_report`` carries one row per missed field. The "random" sentinels are not misses.
3. **A class row left on Random is filled at the chooser.** ``selection.classes`` may hold
   "random" or "random <group>" entries beside named ones; each is drawn without repeating a class,
   keeps its pinned level, and a group row stays inside its group.
4. **Profession ranks obey their caps.** At most one profession is past 10, and never past 15,
   in pool ranks; ordinary skill ranks reach a profession only on that one, only with Always
   Improving; the ordinary Profession skill ranks equal what was folded onto it.
5. **Profession feats are not general feats.** They are exported under ``profession_feats`` only.
6. **A blank sheet has empty profession slots** exactly when professions are on.

PROVEN BY BREAKING IT. The run ends by restoring the old exact-match deity lookup and the old
spill of Always Improving ranks, and re-running checks 1 and 4 against a scratch report. Both must
FAIL.
"""
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, Report                                                # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import backstory as _bs                                       # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''
import main_test                                                                    # noqa: E402
from utils import data                                                              # noqa: E402
from utils.class_func import alignment_and_deity, profession_chooser, selection     # noqa: E402
from utils.class_func.blank import BLANK_PROFESSIONS                                # noqa: E402
from utils.util import slug                                                         # noqa: E402

REPORT = Report('test_field_picks')
# The data's own spelling of one region, whatever it is: the test is about the match, not the key.
DUST_CAIRN = next(name for name in data.regions if slug(name) == 'dustcairn')
GENERATED = [0]
PROFESSION_FEAT_NAMES = tuple(name for name, _desc in profession_chooser.PROFESSION_FEATS)


def generate(seed, **overrides):
    args = dict(class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='random',
                userInput_region='random', alignment_input='random', userInput_gender='random',
                deity_flag='random', high_level=12, low_level=12, gold_num='', num_dice='4',
                num_sides='6', use_backstory_api='N', spheres_flag='N', seed=seed)
    args.update(overrides)
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(**args)


def pins(payload):
    return [row['pin'] for row in payload.get('selection_report') or []]


# --------------------------------------------------------------------------- #
# 1. forgiving matches
# --------------------------------------------------------------------------- #
def check_loose_matches(report):
    cases = (
        # (overrides, payload key, expected value, what)
        ({'userInput_race': 'half elf'}, 'chosen_race', 'Half-Elf', 'race "half elf"'),
        ({'userInput_race': 'HALF-ORC'}, 'chosen_race', 'Half-Orc', 'race "HALF-ORC"'),
        ({'userInput_region': 'dust cairn'}, 'region', DUST_CAIRN, 'region "dust cairn"'),
        ({'userInput_region': 'DUST-CAIRN'}, 'region', DUST_CAIRN, 'region "DUST-CAIRN"'),
        ({'alignment_input': 'n'}, 'alignment', 'True Neutral', 'alignment "n"'),
        ({'alignment_input': 'tn'}, 'alignment', 'True Neutral', 'alignment "tn"'),
        ({'alignment_input': 'Lg'}, 'alignment', 'Lawful Good', 'alignment "Lg"'),
        ({'deity_flag': 'cayden cailean'}, 'deity_name', 'Cayden Cailean', 'deity "cayden cailean"'),
        ({'deity_flag': 'ZON KUTHON'}, 'deity_name', 'Zon-Kuthon', 'deity "ZON KUTHON"'),
        ({'deity_flag': 'Zon-Kuthon', 'alignment_input': 'LG'}, 'deity_name', 'Zon-Kuthon',
         'a named deity outside the picked alignment'),
    )
    for overrides, key, expected, what in cases:
        payload = generate(101, **overrides)
        if not report.check('error' not in payload, f'{what}: generation failed: {payload.get("error")}'):
            continue
        report.check(payload.get(key) == expected, f'{what}: {key} is {payload.get(key)!r}, not {expected!r}')
        report.check(not pins(payload), f'{what}: reported as a miss: {pins(payload)}')

    for spelling, expected in (('Rogue (Unchained)', 'rogue (unchained)'), ('rogue-(unchained)', 'rogue (unchained)'),
                               ('WIZARD', 'wizard'), ('psychic-warrior', 'psychic warrior')):
        payload = generate(102, class_choice=spelling)
        names = [entry['name'] for entry in payload.get('classes') or []]
        report.check(names == [expected], f'class {spelling!r}: classes are {names}, not [{expected!r}]')
        report.check(not pins(payload), f'class {spelling!r}: reported as a miss: {pins(payload)}')


# --------------------------------------------------------------------------- #
# 2. misses are reported, sentinels are not
# --------------------------------------------------------------------------- #
def check_misses(report):
    payload = generate(103, userInput_race='Elfff', class_choice='wizzard', deity_flag='Nobody',
                       alignment_input='XX', userInput_region='Atlantis')
    if report.check('error' not in payload, f'a request of misses failed to generate: {payload.get("error")}'):
        got = pins(payload)
        for field, value in (('region', 'Atlantis'), ('race', 'Elfff'), ('class', 'wizzard'),
                             ('alignment', 'XX'), ('deity', 'Nobody')):
            report.check(f'{field}: {value}' in got, f'a missed {field} was not reported (report: {got})')
        report.check(len(got) == 5, f'five misses made {len(got)} report rows: {got}')
        report.check(all(row.get('reason') for row in payload['selection_report']), 'a miss has no reason')

    for sentinel in ('random', 'Random', '', 'none', '0'):
        payload = generate(104, userInput_race=sentinel, class_choice=sentinel, deity_flag=sentinel,
                           alignment_input=sentinel, userInput_region=sentinel)
        report.check('error' not in payload and not pins(payload),
                     f'the sentinel {sentinel!r} was reported as a miss: {pins(payload)}')
    for token in ('random-pow', 'random psionic'):
        payload = generate(105, class_choice=token)
        report.check(not pins(payload), f'the group token {token!r} was reported as a miss: {pins(payload)}')

    # A class that exists but is not being rolled yet says so, rather than "no class by that name".
    pending = [name for name in getattr(data, 'pow_classes_pending_foundry', []) if name]
    if pending:
        payload = generate(106, class_choice=pending[0])
        rows = [row for row in payload.get('selection_report') or [] if row['pin'].startswith('class: ')]
        report.check(len(rows) == 1 and 'not in the rollable class pool' in rows[0]['reason'],
                     f'a pending class ({pending[0]}) was reported as {rows}')
    else:
        report.skip('no class is parked in data.pow_classes_pending_foundry; the "not rollable yet" reason is unexercised')


# --------------------------------------------------------------------------- #
# 3. class rows left on Random
# --------------------------------------------------------------------------- #
def check_open_class_rows(report):
    groups = {token: [str(name).lower() for name in roster or []] for token, _label, roster in data.CLASS_GROUPS}
    # The family row comes AFTER a plain Random row on purpose: drawn in row order, the plain row
    # can take the one Path of War class a character has room for and leave the family row empty.
    for seed in range(200, 230):
        request = {'classes': [{'name': 'fighter', 'level': 5}, {'name': 'random', 'level': 3},
                               {'name': 'random-pow'}, 'Random']}
        payload = generate(seed, selection_request=request, high_level=16, low_level=16)
        where = f'open rows seed {seed}'
        if not report.check('error' not in payload, f'{where}: generation failed: {payload.get("error")}'):
            continue
        levels = {entry['name']: entry['level'] for entry in payload.get('classes') or []}
        report.check(len(levels) == 4, f'{where}: four rows made {len(levels)} classes: {levels} (report {pins(payload)})')
        report.check(levels.get('fighter') == 5, f'{where}: the named row lost its level: {levels}')
        report.check(3 in [level for name, level in levels.items() if name != 'fighter'],
                     f'{where}: the open row pinned at level 3 is missing: {levels}')
        report.check(sum(levels.values()) == 16, f'{where}: levels {levels} do not add up to the level asked for (16)')
        pow_rows = [name for name in levels if name in groups.get('pow', [])]
        report.check(len(pow_rows) == 1, f'{where}: the "random-pow" row gave {pow_rows} Path of War classes in {levels}')
        report.check(not pins(payload), f'{where}: an open row was reported unmet: {pins(payload)}')

    # Two rows of one single-seat family cannot both be filled: one is, the other is reported.
    payload = generate(240, selection_request={'classes': ['random-pow', 'random-pow']})
    names = [entry['name'] for entry in payload.get('classes') or []]
    report.check(len(names) == 1 and names[0] in groups.get('pow', []),
                 f'two "random-pow" rows gave {names}')
    report.check(pins(payload) == ['classes[1]: random pow'], f'the unfillable row was reported as {pins(payload)}')

    # A lone open row with a level is still a pin on the level.
    payload = generate(220, selection_request={'classes': [{'name': 'random', 'level': 7}]})
    got = [(entry['name'], entry['level']) for entry in payload.get('classes') or []]
    report.check(len(got) == 1 and got[0][1] == 7, f'one open row at level 7 gave {got}')

    # Named rows alone draw nothing new: the resolved plan is the request.
    payload = generate(221, selection_request={'classes': [{'name': 'wizard', 'level': 4}, {'name': 'rogue', 'level': 2}]})
    got = sorted((entry['name'], entry['level']) for entry in payload.get('classes') or [])
    report.check(got == [('rogue', 2), ('wizard', 4)], f'two named rows gave {got}')

    report.check('random_class_rows' in selection.FEATURES and 'field_report' in selection.FEATURES
                 and 'profession_buff_ranks' in selection.FEATURES,
                 f'selection.FEATURES no longer advertises what the clients check for: {selection.FEATURES}')


# --------------------------------------------------------------------------- #
# 4-5. professions
# --------------------------------------------------------------------------- #
def check_professions(report, seeds=range(300, 360)):
    always_improving = 0
    for seed in seeds:
        payload = generate(seed, high_level=20, low_level=14)
        where = f'professions seed {seed}'
        if not report.check('error' not in payload, f'{where}: generation failed: {payload.get("error")}'):
            continue
        rows = payload.get('profession_ranks') or []
        feats = payload.get('profession_feats') or []
        level = payload.get('level') or 0
        for index, row in enumerate(rows):
            name = row.get('name')
            report.check(row.get('ranks') == row.get('buff_ranks', -1) + row.get('skill_ranks', -1),
                         f'{where}: {name} ranks {row.get("ranks")} != buff {row.get("buff_ranks")} + skill {row.get("skill_ranks")}')
            report.check(row.get('buff_ranks', 99) <= row.get('cap', 0),
                         f'{where}: {name} has {row.get("buff_ranks")} pool ranks past its cap of {row.get("cap")}')
            report.check(row.get('cap') in (10, 15) and (row.get('cap') == 10 or index == 0),
                         f'{where}: {name} (profession {index + 1}) has a cap of {row.get("cap")}')
            if index:
                report.check(not row.get('skill_ranks'),
                             f'{where}: {name} is not the True Calling profession and holds {row.get("skill_ranks")} ordinary ranks')
        ordinary = sum(row.get('skill_ranks') or 0 for row in rows)
        if ordinary:
            always_improving += 1
            report.check(any(str(feat).startswith('Always Improving') for feat in feats),
                         f'{where}: ordinary ranks on a profession without Always Improving ({feats})')
            report.check(rows[0].get('buff_ranks') == 15, f'{where}: ordinary ranks before the True Calling profession reached 15')
            report.check(rows[0].get('ranks') <= level, f'{where}: {rows[0].get("name")} at {rows[0].get("ranks")} ranks is past level {level}')
        skill = (payload.get('skill_ranks') or {}).get('profession', 0) or 0
        report.check(skill == ordinary, f'{where}: {skill} ordinary Profession skill ranks, {ordinary} folded onto a profession')

        general = [str(name) for name in payload.get('feats') or []]
        leaked = [name for name in general if name.startswith(PROFESSION_FEAT_NAMES)]
        report.check(not leaked, f'{where}: profession feat(s) {leaked} are in the general feat list')
        report.check(all(str(name) in (payload.get('profession_feat_desc') or {}) for name in feats),
                     f'{where}: a profession feat has no description')
    report.check(always_improving >= 3, f'only {always_improving} of {len(seeds)} characters spent Always Improving ranks; '
                                        'the sweep no longer exercises that rule')


# --------------------------------------------------------------------------- #
# 6. blank sheets
# --------------------------------------------------------------------------- #
def check_blank(report):
    request = {'classes': [{'name': 'cleric', 'level': 4}]}
    for flag, expected in (('Y', BLANK_PROFESSIONS), ('N', 0)):
        payload = generate(400, blank_request='Y', selection_request=request, professions_flag=flag)
        if not report.check('error' not in payload, f'blank (professions {flag}): generation failed: {payload.get("error")}'):
            continue
        rows = [row for row in payload.get('slots') or [] if row.get('section') == 'professions']
        report.check(len(rows) == expected, f'blank (professions {flag}): {len(rows)} profession slots, expected {expected}')
        report.check(all(row.get('kind') == 'profession' and row.get('label') for row in rows),
                     f'blank (professions {flag}): a profession slot is malformed: {rows}')
        report.check(not payload.get('profession_ranks') and not payload.get('profession_feats'),
                     f'blank (professions {flag}): a rolled profession survived')


# --------------------------------------------------------------------------- #
# proven by breaking it
# --------------------------------------------------------------------------- #
def prove_the_checks_can_fail():
    scratch = Report('scratch')
    original_find = alignment_and_deity.find_deity

    def exact_find(table, wanted):
        for deity_list in table.values():
            for deity in deity_list:
                if wanted in deity.get('Name', []):
                    return deity
        return None

    alignment_and_deity.find_deity = exact_find
    try:
        check_loose_matches(scratch)
    finally:
        alignment_and_deity.find_deity = original_find
    REPORT.check(any('deity' in message for message in scratch.errors),
                 'the exact-match deity lookup was put back and check 1 still passed -- it is not testing the match')

    scratch = Report('scratch')
    original_room = profession_chooser.always_improving_room
    original_apply = main_test.apply_always_improving_ranks

    def old_spill(character, skill_ranks):
        prof_data = getattr(character, 'profession_data', None) or []
        extra = int((skill_ranks or {}).get('profession', 0) or 0)
        placed = 0
        for prof in prof_data:
            take = min(extra - placed, max(0, character.level - int(prof.get('ranks', 0) or 0)))
            if take <= 0:
                continue
            prof['ranks'] += take
            prof['skill_ranks'] = prof.get('skill_ranks', 0) + take
            placed += take
        return placed

    profession_chooser.always_improving_room = lambda character: character.level
    main_test.apply_always_improving_ranks = old_spill
    try:
        check_professions(scratch, seeds=range(300, 330))
    finally:
        profession_chooser.always_improving_room = original_room
        main_test.apply_always_improving_ranks = original_apply
    REPORT.check(scratch.errors,
                 'Always Improving was made to spill onto other professions again and check 4 still '
                 'passed -- it is not testing the caps')


def main():
    check_loose_matches(REPORT)
    check_misses(REPORT)
    check_open_class_rows(REPORT)
    check_professions(REPORT)
    check_blank(REPORT)
    prove_the_checks_can_fail()
    return REPORT.finish(f'{GENERATED[0]} generations; picks match forgivingly, misses are reported, open class '
                         f'rows are rolled, profession ranks keep their caps and their feats stay out of the '
                         f'general list; proven by breaking it', max_errors=40)


if __name__ == '__main__':
    sys.exit(main())
