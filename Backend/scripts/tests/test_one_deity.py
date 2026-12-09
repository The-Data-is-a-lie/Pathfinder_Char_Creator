"""One god: nothing a generated character is given names a deity other than its own.

    C:\\Python310\\python.exe Backend/scripts/tests/test_one_deity.py
    C:\\Python310\\python.exe Backend/scripts/tests/test_one_deity.py --seeds 2

WHY THIS EXISTS
---------------
A playtester picked a deity and got a character with "feats and abilities for 3-4 other gods".
The ruling (Daniel, 2026-12-07) is to assume only one god can ever be expressed, everywhere:
feats, traits, a warpriest's blessings, a cleric's domains. ``utils/class_func/faith.py`` is the
gate; this is the sweep that holds it.

WHAT IT CHECKS, per generated character, each worked out HERE from the data files rather than by
asking ``faith.py`` (a check that asks the code under test agrees with it by construction):

  1. TRAITS     every selected trait whose ``requirement_faith`` is filled names the character's
                own deity: the column equals the deity's Portfolio list, or is its name.
  2. BLESSINGS  every "<Domain> Blessing" among the class features is one of the deity's domains.
  3. DOMAINS    a cleric's or inquisitor's domains are the deity's.
  4. FEATS      no feat in any feat list has a prerequisite that names ANOTHER deity, or a kind of
                god the deity table cannot vouch for (a demon lord, an empyreal lord, the Fire God).

And two things about the reader itself:

  5. THE PHRASES  ``faith.phrase`` answers the prose it was written for, for a known deity.
  6. PROVEN BY BREAKING IT  the run ends by switching the gate off (every faith "serves", every
                blessing is "granted") and re-running checks 1 and 2 against a scratch report. Both
                must FAIL, or the sweep was not looking at anything.
"""
import argparse
import io
import json
import re
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, Report                                                # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import backstory as _bs                                       # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''
import main_test                                                                    # noqa: E402
from utils.class_func import faith                                                  # noqa: E402

REPORT = Report('test_one_deity')
REPO = BACKEND.parent
GENERATED = [0]
SEEN = {'blessings': 0, 'domains': 0}          # what the sweep actually looked at (see main)

# Every feat list a payload carries (a feat's source decides the list, never what it requires).
FEAT_LISTS = ('feats', 'class_feats', 'story_feats', 'flaw_feats', 'flavor_feats',
              'teamwork_feats', 'bloodline_feats', 'trainer_feats', 'profession_feats')
# A kind of god the deity table has no column for. A prerequisite asking for one cannot be shown
# to be the character's own deity, so a feat carrying it is a second god on the sheet.
UNVOUCHED = re.compile(r'demon lord|empyreal lord|archdevil|fire god|the destroyer|horsem[ae]n|great old one')


def key(text):
    return re.sub(r'[^a-z0-9]+', '', str(text or '').lower())


def load_deities():
    """{match key of any alias: {'names', 'portfolio', 'domains'}} from deity.json."""
    table = json.loads((BACKEND / 'json' / 'deity.json').read_text(encoding='utf-8'))
    by_alias = {}
    for rows in table.values():
        for row in rows:
            names = row['Name'] if isinstance(row['Name'], list) else [row['Name']]
            record = {
                'names': {key(name) for name in names},
                'spellings': [str(name).lower() for name in names],
                'portfolio': frozenset(key(part) for part in row.get('Portfolio', [])),
                'domains': {key(name) for name in row.get('Domains', [])},
            }
            for name in names:
                by_alias.setdefault(key(name), record)
    return by_alias


DEITIES = load_deities()
TRAIT_FAITH = {str(row['name']): str(row['requirement_faith'])
               for _, row in pd.read_csv(REPO / 'data' / 'traits.csv', sep='|').iterrows()
               if not pd.isna(row['requirement_faith'])}
FEAT_PREREQS = {}
for _, _row in pd.read_csv(REPO / 'data' / 'feats.csv', sep='|', dtype=str).fillna('').iterrows():
    FEAT_PREREQS.setdefault(_row['name'].lower(), []).append(_row['prerequisites'].lower())
# Every deity spelling long enough to be searched for as a word without matching ordinary prose.
DEITY_WORDS = sorted({spelling for record in DEITIES.values() for spelling in record['spellings']
                      if len(spelling) >= 4})


def generate(seed, cls, **overrides):
    args = dict(class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='random',
                userInput_region='random', alignment_input='random', userInput_gender='random',
                deity_flag='random', high_level=9, low_level=9, gold_num='', num_dice='4',
                num_sides='6', use_backstory_api='N', spheres_flag='N', seed=seed)
    args.update(overrides)
    GENERATED[0] += 1
    request = None if cls == 'random' else {'classes': [{'name': cls, 'level': 9}]}
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(selection_request=request, **args)


def listed(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return [value]
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def own(payload):
    return DEITIES.get(key(payload.get('deity_name')))


def check_traits(report, payload, where):
    deity = own(payload)
    for trait in listed(payload.get('selected_traits')):
        wanted = TRAIT_FAITH.get(trait)
        if wanted is None or deity is None:
            continue
        tokens = frozenset(key(part) for part in wanted.split(','))
        report.check(tokens == deity['portfolio'] or key(wanted) in deity['names'],
                     f'{where}: trait {trait!r} is for the faith "{wanted}", not {payload.get("deity_name")}')


def check_blessings(report, payload, where):
    deity = own(payload)
    features = payload.get('class features') or {}
    if isinstance(features, str):
        features = json.loads(features)
    # A warpriest's blessings are filed in the "Talents" bucket, each named "<Domain> Blessing".
    talents = features.get('Talents') if isinstance(features, dict) else None
    for name in (talents if isinstance(talents, dict) else []):
        if not re.search(r'\bblessing$', str(name).lower()) or deity is None:
            continue
        SEEN['blessings'] += 1
        domain = key(re.sub(r'\bblessing\b', '', str(name), flags=re.I))
        report.check(domain in deity['domains'],
                     f'{where}: {name!r} is not one of {payload.get("deity_name")}\'s domains')


def check_domains(report, payload, where, cls):
    deity = own(payload)
    if deity is None or cls not in ('cleric', 'inquisitor'):
        return
    for name in listed(payload.get('full_domain')):
        SEEN['domains'] += 1
        report.check(key(name) in deity['domains'],
                     f'{where}: domain {name!r} is not one of {payload.get("deity_name")}\'s domains')


def check_feats(report, payload, where):
    deity = own(payload)
    mine = deity['spellings'] if deity else []
    for feats in FEAT_LISTS:
        for feat in listed(payload.get(feats)):
            base = re.sub(r'\s*\([^)]*\)\s*$', '', feat).lower()
            for text in FEAT_PREREQS.get(feat.lower()) or FEAT_PREREQS.get(base) or []:
                if 'worship' not in text and 'patron deity' not in text:
                    continue
                others = [word for word in DEITY_WORDS
                          if word not in mine and re.search(rf'\b{re.escape(word)}\b', text)]
                report.check(not others,
                             f'{where}: {feats} has {feat!r}, which needs {", ".join(others)} '
                             f'(character worships {payload.get("deity_name")})')
                kind = UNVOUCHED.search(text)
                report.check(not kind,
                             f'{where}: {feats} has {feat!r}, which needs a {kind.group(0) if kind else ""} '
                             f'-- a kind of god the deity table cannot vouch for')


def sweep(report, seeds, checks=('traits', 'blessings', 'domains', 'feats')):
    classes = ('warpriest', 'cleric', 'inquisitor', 'paladin', 'bard', 'barbarian', 'random')
    pinned = ('random', 'Sarenrae', 'Asmodeus', 'Desna')
    for cls in classes:
        for deity in pinned:
            for seed in range(seeds):
                run = 71000 + seed
                payload = generate(run, cls, deity_flag=deity)
                where = f'{cls} / deity {deity} / seed {run}'
                if not report.check('error' not in payload, f'{where}: generation failed: {payload.get("error")}'):
                    continue
                if deity != 'random':
                    report.check(key(payload.get('deity_name')) == key(deity),
                                 f'{where}: asked for {deity}, the sheet says {payload.get("deity_name")}')
                if 'traits' in checks:
                    check_traits(report, payload, where)
                if 'blessings' in checks:
                    check_blessings(report, payload, where)
                if 'domains' in checks:
                    check_domains(report, payload, where, cls)
                if 'feats' in checks:
                    check_feats(report, payload, where)


class Worshipper:
    """The least a character needs for ``faith`` to read its god."""

    def __init__(self, name, alignment):
        table = json.loads((BACKEND / 'json' / 'deity.json').read_text(encoding='utf-8'))
        self.deity = table
        self.deity_choice = next(row for row in table[alignment]
                                 if key(name) in {key(alias) for alias in row['Name']})


def check_phrases(report):
    sarenrae = Worshipper('Sarenrae', 'neutral good')
    asmodeus = Worshipper('Asmodeus', 'lawful evil')
    cases = (
        (sarenrae, 'worshiper of sarenrae', True),
        (sarenrae, 'Worshiper of Sarenrae.', True),
        (sarenrae, 'worshiper of asmodeus', False),
        (sarenrae, 'patron deity zon-kuthon', False),
        (sarenrae, 'worshiper of a good deity', True),
        (asmodeus, 'worshiper of a good deity', False),
        (asmodeus, 'worshiper of an evil deity', True),
        (asmodeus, 'worshiper of a lawful deity', True),
        (sarenrae, 'must worship a demon lord', False),
        (sarenrae, 'must worship an empyreal lord', False),
        (sarenrae, 'worshiper of the fire god', False),
        (sarenrae, 'worshiper of the destroyer', False),
        (sarenrae, 'must worship nature', None),
        (sarenrae, 'follower of the green faith', None),
        (sarenrae, 'base attack bonus +6', None),
        (sarenrae, "proficiency with your deity's favored weapon", None),
        (sarenrae, 'cannot have a patron deity', None),
    )
    for character, fragment, expected in cases:
        got = faith.phrase(character, fragment)
        report.check(got is expected,
                     f'faith.phrase({fragment!r}) for a worshipper of {character.deity_choice["Name"][0]} '
                     f'is {got!r}, not {expected!r}')
    report.check(faith.alignment(sarenrae) == 'ng', f'Sarenrae reads as {faith.alignment(sarenrae)!r}, not ng')
    report.check(faith.serves(sarenrae, 'Sun, redemption, honesty, healing'), "Sarenrae's portfolio is not hers")
    report.check(not faith.serves(sarenrae, 'Trickery, lust, revenge'), "Calistria's portfolio serves Sarenrae")
    report.check(faith.serves(asmodeus, 'Asmodeus'), 'a faith column naming the deity is not matched')
    report.check(not faith.serves(sarenrae, 'Demon Lords'), 'a kind of god serves a named deity')
    report.check(faith.grants_blessing(sarenrae, 'Fire Blessing'), 'Sarenrae does not grant Fire')
    report.check(not faith.grants_blessing(sarenrae, 'Charm Blessing'), 'Sarenrae grants Charm')


def check_the_matcher_asks_first(report):
    """The text matcher asks the gate BEFORE its filter words -- "worship" is one of them.

    Proven by breaking it: with the gate answering "not mine", the same fragment is waved through,
    which is the bug (Demonic Obedience offered to a worshipper of Sarenrae).
    """
    from utils.class_func import generic_func
    sarenrae = Worshipper('Sarenrae', 'neutral good')
    sarenrae.filter_pattern = re.compile('|'.join(map(re.escape, generic_func.FILTER_WORDS)))
    sarenrae.chooseable = set()
    for fragment in ('must worship a demon lord', 'worshiper of the fire god', 'worshiper of asmodeus'):
        report.check(not generic_func.fragment_text_matches(sarenrae, fragment),
                     f'the fragment matcher lets a worshipper of Sarenrae through {fragment!r}')
        report.check(not generic_func.text_matches(sarenrae, {'prerequisites': f'Iron Will, {fragment}.'}),
                     f'the text matcher lets a worshipper of Sarenrae through {fragment!r}')
    report.check(generic_func.fragment_text_matches(sarenrae, 'worshiper of sarenrae'),
                 "the fragment matcher turns away the character's own deity")
    report.check(generic_func.text_matches(sarenrae, {'prerequisites': 'Worshiper of Sarenrae.'}),
                 "the text matcher turns away the character's own deity")
    original = faith.phrase
    faith.phrase = lambda character, fragment: None
    try:
        report.check(generic_func.fragment_text_matches(sarenrae, 'must worship a demon lord'),
                     'with the gate off the filter word does not wave the fragment through -- '
                     'this proof is not testing what it says')
    finally:
        faith.phrase = original


def prove_the_checks_can_fail(seeds):
    """Switch the gate off and re-run the trait and blessing checks: both must fail."""
    for label, attribute, checks in (('traits', 'serves', ('traits',)),
                                     ('blessings', 'grants_blessing', ('blessings',))):
        original = getattr(faith, attribute)
        setattr(faith, attribute, lambda character, value: True)
        scratch = Report('scratch')
        try:
            sweep(scratch, max(seeds, 2), checks=checks)
        finally:
            setattr(faith, attribute, original)
        REPORT.check(scratch.errors,
                     f'the gate for {label} was switched off and the sweep still passed -- it is not '
                     f'looking at {label}')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--seeds', type=int, default=2, help='seeds per class and deity (default 2)')
    args = parser.parse_args()
    check_phrases(REPORT)
    check_the_matcher_asks_first(REPORT)
    sweep(REPORT, args.seeds)
    for what, count in SEEN.items():
        REPORT.check(count > 0, f'the sweep never saw any {what}: that check is looking in the wrong place')
    prove_the_checks_can_fail(args.seeds)
    return REPORT.finish(f'{GENERATED[0]} generations; traits, blessings, domains and feats name only the '
                         f"character's own deity; proven by breaking it", max_errors=40)


if __name__ == '__main__':
    sys.exit(main())
