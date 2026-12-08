"""Feat chains: a random pick that needs other feats first takes them, and pays for them.

    .venv/Scripts/python.exe Backend/scripts/tests/test_feat_chains.py

WHAT THIS ASSERTS
-----------------
Without the house feat tax, a feat at the end of a chain (Greater Weapon Focus, Whirlwind Attack)
could only be rolled if the dice had already happened to deal its parents. `feats.choosing_feats`
now offers a feat the character lacks ONLY other feats for, and when one is drawn takes the feats
it needs first, with the slots that pass still has (`feats.chain_to`). On generated characters:

1. **A bought chain is whole.** Every feat of every chain is on the sheet, and the FINISHED
   character really meets the requirement of the feat the chain was bought for.
2. **A chain is paid for.** The same seed with chain buying switched off gives the same NUMBER of
   feats: a chain spends slots, it never adds any.
3. **It happens.** Chains are bought somewhere in the sample (a dead feature would pass 1 and 2).
4. **The house feat tax is left alone.** With the tax on, no chain is ever bought: there the
   chain's first feat hands the rest over free, and buying it as well would pay twice.

PROVEN BY BREAKING IT. The run ends by making `chain_to` return the drawn feat without its
parents and re-running check 1 against a scratch report. It must FAIL.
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
from utils.class_func import feats, generic_func, requirements                      # noqa: E402

REPORT = Report('test_feat_chains')
SEEDS = (67001, 67002, 67003)
CASES = [(cls, level) for cls in ('fighter', 'rogue', 'ranger', 'wizard', 'cleric', 'monk') for level in (7, 13)]
FEAT_LISTS = ('feats', 'story_feats', 'flaw_feats', 'flavor_feats', 'class_feats', 'teamwork_feats')
GENERATED = [0]


def generate(seed, cls, level, **overrides):
    args = dict(class_choice='random', chosen_BAB='random', multi_class='N',
                userInput_race='Human', userInput_region='Tal-Falko', alignment_input='random',
                userInput_gender='random', high_level=level, low_level=level, gold_num="",
                num_dice='4', num_sides='6', use_backstory_api='N', spheres_flag='N', seed=seed,
                homebrew_feat_amount='N', misc_homebrew_rules='N')
    args.update(overrides)
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            selection_request={'classes': [{'name': cls, 'level': level}]}, **args)


def held(payload):
    names = set()
    for key in FEAT_LISTS:
        names.update(str(name).lower() for name in payload.get(key) or [])
    return names | {name.split(' (')[0].strip() for name in names}


def under_a_parent(payload):
    """The feats the sheet lists UNDER a feat they follow from (Precise Shot under Point-Blank
    Shot): held, but in that list's `*_feat_tax_dict` rather than in the list itself."""
    names = set()
    for key, grouped in payload.items():
        if key.endswith('feat_tax_dict') and isinstance(grouped, dict):
            names.update(str(name).lower() for children in grouped.values() for name in children or [])
    return names


class Watch:
    """Records every chain `feats.chain_to` hands back, with the character it was bought for."""

    def __init__(self):
        self.chains, self.calls = [], 0
        self.real = feats.chain_to

    def __enter__(self):
        def spy(character, key, base, budget):
            self.calls += 1
            chain = self.real(character, key, base, budget)
            if chain:
                self.chains.append((character, list(chain)))
            return chain
        feats.chain_to = spy
        return self

    def __exit__(self, *exc):
        feats.chain_to = self.real


def check_chains(report, cases=CASES, seeds=SEEDS):
    table = requirements.feat_table()
    bought = 0
    for cls, level in cases:
        for seed in seeds:
            with Watch() as watch:
                payload = generate(seed, cls, level)
            if not isinstance(payload, dict) or payload.get('error'):
                report.error(f'{cls} {level} seed {seed}: generation failed')
                continue
            on_sheet = held(payload)
            for character, chain in watch.chains:
                bought += 1
                end = chain[-1]
                lost = [feat for feat in chain if feat not in on_sheet and feat not in under_a_parent(payload)]
                # A chain feat can be trimmed later with the rest of an over-full list; the
                # finished character must then not be left holding the end without its parents.
                if end in on_sheet:
                    report.check(not lost, f'{cls} {level} seed {seed}: bought {chain} but {lost} is not on the sheet')
                    unread = lambda leaf: generic_func.fragment_text_matches(   # noqa: E731
                        character, requirements.unread_text(leaf))
                    verdict, reasons = requirements.check(table[end]['req'], requirements.Facts(character), unread)
                    report.check(verdict is requirements.MET,
                                 f'{cls} {level} seed {seed}: holds {end!r} from a bought chain but does not '
                                 f'meet it: {reasons}')
    return bought


def check_paid_for(report):
    real = feats.chain_buying_on
    for cls, level in CASES[:6]:
        for seed in SEEDS[:2]:
            with_chains = generate(seed, cls, level)
            feats.chain_buying_on = lambda character: False
            try:
                without = generate(seed, cls, level)
            finally:
                feats.chain_buying_on = real
            for key in FEAT_LISTS:
                a, b = len(with_chains.get(key) or []), len(without.get(key) or [])
                report.check(a == b, f'{cls} {level} seed {seed}: {key} has {a} feats with chain buying and '
                                     f'{b} without -- a chain must spend slots, not add them')


def check_house_tax_untouched(report):
    for cls, level in CASES[:4]:
        with Watch() as watch:
            generate(SEEDS[0], cls, level, homebrew_feat_amount='Y')
        report.check(watch.calls == 0, f'{cls} {level}: {watch.calls} chain(s) looked up with the house feat tax on')


def prove_the_checks_can_fail():
    """Put the bug in: the drawn feat is taken WITHOUT the feats it needs."""
    real = feats.chain_to
    feats.chain_to = lambda character, key, base, budget: [key] if real(character, key, base, budget) else []
    scratch = Report('scratch', errors=[], warnings=[])
    try:
        check_chains(scratch)
    finally:
        feats.chain_to = real
    REPORT.check(bool(scratch.errors),
                 'SABOTAGE NOT DETECTED: a chain end taken without its parents passed the whole-chain check')


def main():
    bought = check_chains(REPORT)
    REPORT.check(bought >= 5, f'only {bought} chain(s) were bought across {len(CASES) * len(SEEDS)} characters: '
                              f'chain buying is not happening')
    check_paid_for(REPORT)
    check_house_tax_untouched(REPORT)
    prove_the_checks_can_fail()
    return REPORT.finish(f'{GENERATED[0]} generations; {bought} chains bought, each whole, paid for with '
                         f'slots and met by the finished character; the house feat tax untouched; '
                         f'proven by breaking it', max_errors=30)


if __name__ == '__main__':
    sys.exit(main())
