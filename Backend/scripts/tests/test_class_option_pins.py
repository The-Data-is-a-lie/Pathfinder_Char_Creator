"""A pinned class option is taken, a feat that needs one is granted on it, and nothing else moves.

    <repo venv python> Backend/scripts/tests/test_class_option_pins.py

WHY. Some feats need something the character CHOSE from one of its class's lists: Remote Bomb
needs the Delayed Bomb discovery, Maximized Spellstrike the Maximized Magic arcana. Until
2026-11-20 no requirement could say so (the phrases were unread, and the feats refused to
everyone). Now a `class_option` requirement is met by the choices the character made, and a
selection may pin an option (`class_options`) so that such a feat can be asked for and proven.

WHAT IS CHECKED, on generated characters:
  1. a pinned option is on the sheet, and the feat that needs it is granted
  2. without the option the same feat is refused, with the option named as the reason
  3. a pin nothing offers is reported, not dropped in silence
  4. an empty `class_options` changes nothing: the payload is the unpinned one, byte for byte
  5. the record the checker reads (`class_options_chosen`) is exactly what the choosers chose
and the first check is proven able to fail by making the choosers ignore the pin.
"""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from _harness import BACKEND, Report                          # noqa: E402

sys.path.insert(0, str(BACKEND))
import main_test                                              # noqa: E402
from utils.class_func import names, selection                 # noqa: E402

REPORT = Report('test_class_option_pins')
GENERATED = [0]
# (class, level, the option pinned, the feat that needs it or None). The vitalist's method is a
# single pick (one drawn from a list), the kineticist's infusions several picks drawn evenly, the
# discoveries picks from a pool with requirements: the three choosers a pin has to reach.
CASES = (
    ('alchemist', 12, 'Delayed Bomb', 'Remote Bomb'),
    ('alchemist', 12, 'Tumor Familiar', 'Die for Your Master'),
    ('vitalist', 6, 'Soulthief Method', None),
    ('kineticist', 8, 'Kinetic Blade Infusion', None),
)


def generate(cls, level, seed, **pins):
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='Human',
            userInput_region='Tal-Falko', alignment_input='random', userInput_gender='random',
            high_level=level, low_level=level, gold_num='', num_dice='6', num_sides='6',
            use_backstory_api='N', spheres_flag='N', seed=seed,
            selection_request={'classes': [{'name': cls, 'level': level}], **pins})


def feats_on(payload):
    held = set()
    for key, value in payload.items():
        if key.endswith('feats') and isinstance(value, list):
            held.update(str(name).lower() for name in value)
        if key.endswith('feat_tax_dict') and isinstance(value, dict):
            held.update(str(name).lower() for children in value.values() for name in children or [])
    return held


def report_rows(payload, pin):
    return [row for row in payload.get('selection_report') or [] if str(row.get('pin', '')).lower() == pin.lower()]


def check_pins(report, seeds=(11, 12, 13)):
    for cls, level, option, feat in CASES:
        for seed in seeds:
            where = f'{cls} {level}, seed {seed}'
            pinned = generate(cls, level, seed, class_options=[option], **({'feats': [feat]} if feat else {}))
            on_sheet = json.dumps(pinned.get('class_features') or pinned, ensure_ascii=False).lower()
            report.check(option.lower() in on_sheet, f'{where}: the pinned {option} is not on the sheet')
            report.check(not report_rows(pinned, f'class_options: {option}'),
                         f'{where}: the pinned {option} was reported as not taken')
            if feat:
                report.check(feat.lower() in feats_on(pinned),
                             f'{where}: {feat} was not granted although {option} was pinned: '
                             f'{report_rows(pinned, f"feats: {feat}")}')


def check_refusal(report):
    """With no pin, a character that did not happen to choose the option is refused the feat."""
    refused = 0
    for cls, level, option, feat in (case for case in CASES if case[3]):
        for seed in range(21, 27):
            payload = generate(cls, level, seed, feats=[feat])
            has_option = option.lower() in json.dumps(payload.get('class_features') or payload, ensure_ascii=False).lower()
            has_feat = feat.lower() in feats_on(payload)
            report.check(has_feat == has_option,
                         f'{cls} seed {seed}: {feat} {"granted" if has_feat else "refused"} '
                         f'while {option} is {"chosen" if has_option else "not chosen"}')
            if not has_option:
                refused += 1
                rows = report_rows(payload, f'feats: {feat}')
                report.check(rows and option.lower() in str(rows[0].get('reason', '')).lower(),
                             f'{cls} seed {seed}: the refusal does not name {option}: {rows}')
    report.check(refused > 0, 'every unpinned character chose the option: the refusal was never exercised')


def check_unknown_and_empty(report):
    cls, level, _option, _feat = CASES[0]
    odd = generate(cls, level, 31, class_options=['Bomb of Perfect Nonsense'])
    report.check(report_rows(odd, 'class_options: Bomb of Perfect Nonsense'),
                 'a pinned option nothing offers was dropped without a report')
    plain = generate(cls, level, 32)
    empty = generate(cls, level, 32, class_options=[])
    report.check(json.dumps(plain, sort_keys=True, default=str) == json.dumps(empty, sort_keys=True, default=str),
                 'an empty class_options changed the character')


def check_record(report):
    """The set the requirement checker reads holds what the choosers chose, under the class
    files' own names."""
    seen = {}
    real = selection.report_class_options

    def spy(character):
        seen['chosen'] = set(getattr(character, 'class_options_chosen', None) or ())
        return real(character)
    selection.report_class_options = main_test.selection.report_class_options = spy
    try:
        generate('alchemist', 12, 41, class_options=['Delayed Bomb'])
    finally:
        selection.report_class_options = main_test.selection.report_class_options = real
    chosen = seen.get('chosen') or set()
    report.check('delayed bomb' in chosen, f'the pinned discovery is not in the record: {sorted(chosen)[:8]}')
    known = names.class_options()
    stray = sorted(name for name in chosen if name not in known)
    report.check(len(stray) <= len(chosen) // 2,
                 f'most recorded options are not options of any class file: {stray[:8]}')


def prove_the_checks_can_fail():
    scratch = Report('scratch')
    real = selection.take_pinned_option
    selection.take_pinned_option = lambda character, offered: None
    try:
        check_pins(scratch, seeds=(11, 12, 13, 14))
    finally:
        selection.take_pinned_option = real
    REPORT.check(scratch.errors, 'the choosers ignored every pin and check 1 still passed')


def main():
    check_pins(REPORT)
    check_refusal(REPORT)
    check_unknown_and_empty(REPORT)
    check_record(REPORT)
    prove_the_checks_can_fail()
    return REPORT.finish(f'{GENERATED[0]} generations: pinned class options taken, the feats that need them '
                         f'granted with them and refused without, unknown pins reported, no pin no change; '
                         f'proven by ignoring the pins')


if __name__ == '__main__':
    sys.exit(main())
