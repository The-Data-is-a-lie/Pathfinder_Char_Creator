"""Skill-rank commitments: a feat that needs ranks has them on the sheet.

    .venv/Scripts/python.exe Backend/scripts/tests/test_skill_commitments.py

WHAT THIS ASSERTS
-----------------
A feat's "Bluff 6 ranks" used to be checked against the rank CAP alone: could this character ever
have six ranks. Whether it had them was never asked, and on a sample of 160 characters about half
held a feat whose ranks were not on the sheet. The skill step runs before feats and spends its
budget to zero, so the fix is not to reserve ranks but to MOVE them
(`skill_ranks.settle_skill_commitments`), behind a check that the move is still possible
(`requirements.Facts.can_have_ranks`).

1. **The check.** Ranks that are there: met. Ranks that can be moved there: met. Not when the
   other skills have nothing left to give, not when the skill's ranks are spoken for
   (Linguistics, the skill-unlock skill), and each promise already made to a held feat narrows
   the next. A feat the house feat tax handed over free promises nothing.
2. **The settlement.** Ranks move, none are created; a fixed skill is never touched; a skill a
   held feat rests on is never drained below what it needs; the same input moves the same ranks.
3. **On generated characters** (the audit): every feat on the sheet that rests on skill ranks has
   them, the ranks still sum to the budget, no skill is over its cap, and nothing is reported as
   a shortfall. And it happens: ranks are moved somewhere in the sample.
4. **A pinned feat** that needs ranks the class would not have rolled gets them.

PROVEN BY BREAKING IT. The run ends by making the settlement do nothing and re-running the audit
against a scratch report. It must FAIL.
"""
import io
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, Report                                                # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import backstory as _bs                                       # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''
import main_test                                                                    # noqa: E402
from utils.class_func import names, requirements, skill_ranks                       # noqa: E402

REPORT = Report('test_skill_commitments')
MET, UNMET = requirements.MET, requirements.UNMET
FEAT_LISTS = ('feats', 'story_feats', 'flaw_feats', 'flavor_feats', 'class_feats', 'trainer_feats')
CLASSES = ('fighter', 'rogue', 'wizard', 'cleric', 'bard', 'ranger', 'monk', 'druid', 'sorcerer',
           'barbarian', 'alchemist', 'oracle', 'warder', 'psion')
GENERATED = [0]


def hero(ranks, level=6, fixed=(), floors=None, held=()):
    """A 6th-level fighter with these ranks, as the requirement checker sees one."""
    return SimpleNamespace(
        level=level, classes=[{'name': 'fighter', 'level': level, 'casting_level_string': 'none'}],
        chosen_race='Human', PlayableRaces={'Core': {'Human': {}}, 'NonCore': {}}, chooseable=set(held),
        homebrew_feat_amount='N', misc_homebrew_rules='N', str=14, dex=14, con=14, int=14, wis=14, cha=14,
        bab_total=level, skill_ranks_assigned=dict(ranks), skill_ranks_fixed=set(fixed),
        skill_rank_floors=dict(floors or {}))


def verdict(node, character):
    return requirements.check(node, requirements.Facts(character))[0]


def need(skill, ranks):
    return {'kind': 'skill_ranks', 'skill': skill, 'min': ranks}


def check_the_check(report):
    plain = {'acrobatics': 2, 'bluff': 6, 'climb': 4, 'linguistics': 6, 'stealth': 0}
    report.check(verdict(need('bluff', 6), hero(plain)) is MET, 'ranks that are there')
    report.check(verdict(need('stealth', 6), hero(plain)) is MET, 'six ranks that can be moved in')
    report.check(verdict(need('stealth', 7), hero(plain)) is UNMET, 'seven ranks: over the cap of a 6th-level character')
    # 12 ranks outside Linguistics; Stealth 6 needs 6 of them, a second skill at 6 would need 12.
    report.check(verdict({'all': [need('stealth', 6), need('climb', 6)]}, hero(plain)) is MET,
                 'each of two needs fits on its own (the ledger, not this check, holds them together)')
    report.check(verdict(need('stealth', 6), hero({'bluff': 3, 'linguistics': 6, 'stealth': 0}, fixed={'linguistics'})) is UNMET,
                 'three spare ranks cannot become six')
    report.check(verdict(need('linguistics', 6), hero({'bluff': 6, 'linguistics': 2}, fixed={'linguistics'})) is UNMET,
                 'a fixed skill takes no more ranks')
    report.check(verdict(need('stealth', 6), hero({'linguistics': 6, 'stealth': 0}, fixed={'linguistics'})) is UNMET,
                 'a fixed skill gives none up')
    report.check(verdict(need('linguistics', 2), hero({'linguistics': 2}, fixed={'linguistics'})) is MET,
                 'a fixed skill that already has the ranks')
    # What is already promised narrows what is left: 8 ranks in all, 6 of them held for Bluff.
    promised = hero({'bluff': 6, 'climb': 2, 'stealth': 0}, floors={'bluff': 6})
    report.check(verdict(need('stealth', 2), promised) is MET, 'two spare ranks, two needed')
    report.check(verdict(need('stealth', 3), promised) is UNMET, 'Bluff is held at 6, so only two ranks can move')
    # ...and a HELD feat makes that promise by itself. Find one that rests on ranks alone.
    table = requirements.feat_table()
    name, leaf = next((name, row['req']) for name, row in sorted(table.items())
                      if row.get('req', {}).get('kind') == 'skill_ranks' and row['req']['min'] <= 6)
    held = hero({leaf['skill']: leaf['min'], 'climb': 2, 'swim': 0}, held={name})
    facts = requirements.Facts(held)
    facts.settle_floors()
    report.check(facts.skill_floor.get(leaf['skill']) == leaf['min'],
                 f'holding {name!r} holds {leaf["min"]} ranks in {leaf["skill"]}: {facts.skill_floor}')
    report.check(verdict(need('swim', 3), held) is UNMET, f'{name!r} keeps its ranks; only Climb 2 can move')
    # A feat handed over free by the house feat tax cannot hold ranks its level does not allow.
    over = next(name for name, row in sorted(table.items())
                if any(l.get('kind') == 'skill_ranks' and l['min'] >= 11 for l in requirements.leaves(row.get('req') or {})))
    waived = requirements.Facts(hero({'climb': 2}, level=1, held={over}))
    waived.settle_floors()
    report.check(not waived.skill_floor, f'a 1st-level character "holding" {over!r} promises no ranks: {waived.skill_floor}')
    # No skill step run (a blank sheet, a unit fixture): only "could it ever".
    bare = hero({})
    del bare.skill_ranks_assigned
    report.check(verdict(need('stealth', 6), bare) is MET and verdict(need('stealth', 7), bare) is UNMET,
                 'with no ranks assigned the question is the cap alone')


def check_the_settlement(report):
    table = requirements.feat_table()
    rows = [(name, row['req']) for name, row in sorted(table.items())
            if row.get('req', {}).get('kind') == 'skill_ranks' and row['req']['min'] <= 6
            and row['req']['skill'] not in ('linguistics', 'climb', 'swim')]
    (first, a), (second, b) = rows[0], next(r for r in rows if r[1]['skill'] != rows[0][1]['skill'])
    start = {a['skill']: 0, b['skill']: 1, 'climb': 6, 'swim': 5, 'linguistics': 6, 'ride': 3}
    character = hero(start, fixed={'linguistics'})
    short = skill_ranks.settle_skill_commitments(character, [first, second])
    after = character.skill_ranks_assigned
    report.check(not short, f'settlement fell short: {short}')
    report.check(after[a['skill']] >= a['min'] and after[b['skill']] >= b['min'],
                 f'{first!r} and {second!r} did not get their ranks: {after}')
    report.check(sum(after.values()) == sum(start.values()), f'ranks were created or lost: {start} -> {after}')
    report.check(after['linguistics'] == 6, f'a fixed skill was touched: {after}')
    again = hero(start, fixed={'linguistics'})
    skill_ranks.settle_skill_commitments(again, [second, first])
    report.check(again.skill_ranks_assigned == after, 'the same feats in another order moved different ranks')
    before = dict(after)
    skill_ranks.settle_skill_commitments(character, [first, second])
    report.check(character.skill_ranks_assigned == before, 'settling twice moved ranks twice')
    # More asked than the sheet holds: the shortfall is returned, not hidden.
    poor = hero({a['skill']: 0, 'climb': 1})
    short = skill_ranks.settle_skill_commitments(poor, [first])
    report.check(short and short[0][0] == a['skill'], f'a need that cannot be met returned no shortfall: {short}')
    # EITHER OF TWO SKILLS, AND ONE OF THEM CANNOT MOVE. "Knowledge (arcana) 5 ranks or Knowledge
    # (nature) 5 ranks": the checker lets the feat through on the skill that can still take ranks,
    # so the settlement has to rest it on that one. It rested on whichever was written first, and
    # a wizard whose skill unlock had already read Knowledge (arcana) came out a rank short with
    # 98 ranks on the sheet.
    either = next((name for name, row in sorted(table.items())
                   if len(row.get('req', {}).get('any') or []) == 2
                   and all(leaf.get('kind') == 'skill_ranks' and leaf['min'] <= 6 for leaf in row['req']['any'])
                   and row['req']['any'][0]['skill'] != row['req']['any'][1]['skill']), None)
    report.check(either is not None, 'no feat in the table rests on either of two skills alone: this case tests nothing')
    if either:
        one, other = table[either]['req']['any']
        torn = hero({one['skill']: one['min'] - 1, other['skill']: 0, 'climb': 6, 'swim': 6}, fixed={one['skill']})
        report.check(verdict(table[either]['req'], torn) is MET, f'{either!r}: the checker takes the skill that can move')
        short = skill_ranks.settle_skill_commitments(torn, [either])
        report.check(not short, f'{either!r}: settled against the skill that cannot move: {short}')
        report.check(torn.skill_ranks_assigned[other['skill']] >= other['min']
                     and torn.skill_ranks_assigned[one['skill']] == one['min'] - 1,
                     f'{either!r}: the ranks did not go to the skill that can move: {torn.skill_ranks_assigned}')
    # A skill a feat names is held where it is.
    named = hero({'stealth': 10, 'climb': 0})
    skill_ranks.hold_named_skills(named, ['Skill Focus (Stealth)', 'Weapon Focus (Longsword)'])
    report.check(named.skill_rank_floors == {'stealth': 10}, f'Skill Focus (Stealth) holds Stealth: {named.skill_rank_floors}')


def generate(cls, level, seed, **extra):
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            class_choice=cls, chosen_BAB='random', multi_class='N', userInput_race='random',
            userInput_region='Tal-Falko', alignment_input='random', userInput_gender='random',
            high_level=level, low_level=level, gold_num="", num_dice='4', num_sides='6',
            use_backstory_api='N', spheres_flag='N', seed=seed, **extra)


class Watch:
    """Keeps the character of the generation in hand, so the audit can ask the checker about it."""

    def __enter__(self):
        self.real = main_test.settle_skill_commitments

        def spy(character, feat_names):
            self.character = character
            return self.real(character, feat_names)
        main_test.settle_skill_commitments = spy
        return self

    def __exit__(self, *exc):
        main_test.settle_skill_commitments = self.real


def check_generated(report, classes=CLASSES, levels=(1, 7, 14)):
    moved = rested = 0
    for index, cls in enumerate(classes):
        for level in levels:
            for house in ('Y', 'N'):
                where = f'{cls} L{level} house {house}'
                with Watch() as watch:
                    payload = generate(cls, level, 84000 + index * 97 + level * 3 + (house == 'Y'),
                                       homebrew_feat_amount=house)
                if not isinstance(payload, dict) or payload.get('error'):
                    report.error(f'{where}: generation failed')
                    continue
                ranks = payload['skill_ranks']
                held = [feat for key in FEAT_LISTS for feat in payload.get(key) or []]
                facts = requirements.Facts(watch.character)
                for skill, floor in requirements.skill_floors(held, facts).items():
                    rested += 1
                    report.check(ranks.get(skill, 0) >= floor,
                                 f'{where}: a feat on the sheet needs {floor} ranks in {skill} and the sheet has '
                                 f'{ranks.get(skill, 0)}')
                report.check(sum(ranks.values()) == payload['skill_rank_budget'],
                             f'{where}: ranks sum to {sum(ranks.values())}, the budget is {payload["skill_rank_budget"]}')
                cap = skill_ranks.per_skill_cap(watch.character)
                over = {skill: n for skill, n in ranks.items() if n > cap}
                report.check(not over, f'{where}: over the cap of {cap}: {over}')
                short = getattr(watch.character, 'skill_rank_shortfalls', None)
                report.check(not short, f'{where}: the settlement fell short: {short}')
                moved += bool(getattr(watch.character, 'skill_ranks_moved', None))
    return moved, rested


def check_pinned(report):
    """A feat that rests on ranks alone, pinned on a class that would not have rolled them."""
    from utils.class_func import feats as feat_module
    index = feat_module.pinnable_feat_index()
    table = requirements.feat_table()
    done = 0
    for name, row in sorted(table.items()):
        leaf = row.get('req') or {}
        if leaf.get('kind') != 'skill_ranks' or leaf['min'] > 5 or name not in index or done >= 4:
            continue
        if index[name].get('homebrew'):
            continue          # generated below with the house feat rules off: homebrew pins are refused
        done += 1
        display = index[name]['name'] if isinstance(index[name], dict) and 'name' in index[name] else name
        GENERATED[0] += 1
        with redirect_stdout(io.StringIO()):
            payload = main_test.generate_random_char(
                class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='Human',
                userInput_region='Tal-Falko', alignment_input='random', userInput_gender='random',
                high_level=6, low_level=6, gold_num="", num_dice='4', num_sides='6', use_backstory_api='N',
                spheres_flag='N', seed=85000 + done, homebrew_feat_amount='N',
                selection_request={'classes': [{'name': 'fighter', 'level': 6}], 'feats': [display]})
        held = {str(feat).lower().split(' (')[0] for key in FEAT_LISTS for feat in payload.get(key) or []}
        report.check(name in held, f'pinned {display!r} is not on the sheet: {payload.get("selection_report")}')
        got = payload['skill_ranks'].get(leaf['skill'], 0)
        report.check(got >= leaf['min'], f'pinned {display!r} needs {leaf["min"]} ranks in {leaf["skill"]}; the sheet has {got}')
    report.check(done >= 2, f'only {done} pinnable feat(s) rest on skill ranks alone: the case was not exercised')


def prove_the_checks_can_fail():
    real = main_test.settle_skill_commitments
    main_test.settle_skill_commitments = lambda character, feat_names: []
    scratch = Report('scratch', errors=[], warnings=[])
    try:
        check_generated(scratch, classes=CLASSES[:6], levels=(7, 14))
    finally:
        main_test.settle_skill_commitments = real
    REPORT.check(any('needs' in error and 'ranks in' in error for error in scratch.errors),
                 'SABOTAGE NOT DETECTED: with the settlement switched off, every feat still had its ranks')


def main():
    check_the_check(REPORT)
    check_the_settlement(REPORT)
    moved, rested = check_generated(REPORT)
    total = len(CLASSES) * 3 * 2
    REPORT.check(moved >= total // 6, f'ranks were moved for only {moved} of {total} characters: the ledger is not running')
    REPORT.check(rested >= total // 2, f'only {rested} skill requirements were audited across {total} characters')
    check_pinned(REPORT)
    prove_the_checks_can_fail()
    return REPORT.finish(f'{GENERATED[0]} generations; {rested} skill requirements of held feats all on the sheet, '
                         f'ranks moved for {moved} of {total} characters, none created; proven by breaking it',
                         max_errors=30)


if __name__ == '__main__':
    sys.exit(main())
