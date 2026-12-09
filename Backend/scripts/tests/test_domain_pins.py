"""A pinned domain is taken when the deity grants it, a pinned bloodline is taken, nothing else moves.

    C:\\Python310\\python.exe Backend/scripts/tests/test_domain_pins.py

WHY. The playtest asked for the "focus stuff" -- domains and bloodlines among it -- to be pickable
on a random character. Bloodlines were already reachable through ``class_options``; domains had no
key at all. A domain is also the one focus pick the ONE-GOD rule governs: a cleric's domains are
its deity's, so a pin chooses AMONG them and never adds to them.

WHAT IS CHECKED, on generated characters:
  1. two pinned domains the deity grants are the character's two domains, in pin order
  2. one pinned domain is taken and the other is rolled from the deity's remaining domains
  3. a pinned domain the deity does not grant is not taken, and is reported
  4. a pinned domain on a class that takes none is reported
  5. an inquisitor, who takes a domain only one time in ten, takes a pinned one
  6. an empty ``domains`` changes nothing: the payload is the unpinned one
  7. a pinned bloodline (``class_options``) is the sorcerer's and the bloodrager's bloodline
  8. ``selection.options`` lists what a picker needs, and every listed name is one a pin can take
and checks 1 and 7 are proven able to fail by making the choosers ignore the pin.
"""
from __future__ import annotations

import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from _harness import BACKEND, Report, read_json               # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import backstory as _bs                 # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''
import main_test                                              # noqa: E402
from utils.class_func import selection                        # noqa: E402
from utils.createACharacter import CreateNewCharacter         # noqa: E402

REPORT = Report('test_domain_pins')
GENERATED = [0]
DEITY = 'Sarenrae'


def deity_domains(name):
    for rows in read_json(BACKEND / 'json' / 'deity.json').values():
        for row in rows:
            if name in row['Name']:
                return list(row['Domains'])
    raise LookupError(name)


def generate(cls, seed, deity=DEITY, level=8, **pins):
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='Human',
            userInput_region='random', alignment_input='random', userInput_gender='random',
            deity_flag=deity, high_level=level, low_level=level, gold_num='', num_dice='4', num_sides='6',
            use_backstory_api='N', spheres_flag='N', seed=seed,
            selection_request={'classes': [{'name': cls, 'level': level}], **pins})


def domains_of(payload):
    return [str(name).lower() for name in payload.get('full_domain') or []]


def report_rows(payload, pin):
    return [row for row in payload.get('selection_report') or [] if str(row.get('pin', '')).lower() == pin.lower()]


def check_pinned_domains(report, seeds=(51, 52, 53)):
    granted = deity_domains(DEITY)
    first, second, third = granted[-1], granted[0], granted[1]
    for seed in seeds:
        where = f'cleric of {DEITY}, seed {seed}'
        both = generate('cleric', seed, domains=[first, second])
        report.check(domains_of(both) == [first.lower(), second.lower()],
                     f'{where}: pinned {first} and {second}, got {both.get("full_domain")}')
        report.check(not report_rows(both, f'domains: {first}') and not report_rows(both, f'domains: {second}'),
                     f'{where}: a domain that was taken is reported as not taken')

        one = generate('cleric', seed, domains=[third])
        got = domains_of(one)
        report.check(got[:1] == [third.lower()] and len(set(got)) == 2,
                     f'{where}: pinned {third} alone, got {one.get("full_domain")}')
        report.check(all(name in [d.lower() for d in granted] for name in got),
                     f'{where}: a rolled domain is not one of {DEITY}\'s: {got}')


def check_refusals(report):
    granted = [name.lower() for name in deity_domains(DEITY)]
    foreign = next(name for name in sorted(CreateNewCharacter(main_test.character_json_config).cleric_domains['domains'])
                   if name.lower() not in granted)
    payload = generate('cleric', 61, domains=[foreign])
    report.check(foreign.lower() not in domains_of(payload),
                 f'{foreign} is not one of {DEITY}\'s domains and a pin put it on the sheet')
    report.check(all(name in granted for name in domains_of(payload)) and len(domains_of(payload)) == 2,
                 f'a refused pin left the cleric without two of {DEITY}\'s domains: {payload.get("full_domain")}')
    rows = report_rows(payload, f'domains: {foreign}')
    report.check(rows and DEITY.lower() in str(rows[0].get('reason', '')).lower(),
                 f'the refused domain was not reported with the deity named: {rows}')

    fighter = generate('fighter', 62, domains=[deity_domains(DEITY)[0]])
    report.check(not domains_of(fighter), f'a fighter has domains: {fighter.get("full_domain")}')
    report.check(report_rows(fighter, f'domains: {deity_domains(DEITY)[0]}'),
                 'a domain pinned on a class that takes none was dropped without a report')

    odd = generate('cleric', 63, domains={'not': 'a list'})
    report.check(report_rows(odd, 'domains'), 'a malformed domains pin was dropped without a report')


def check_inquisitor(report):
    wanted = deity_domains(DEITY)[0]
    for seed in (71, 72, 73):
        payload = generate('inquisitor', seed, domains=[wanted])
        report.check(wanted.lower() in domains_of(payload),
                     f'inquisitor seed {seed}: the pinned {wanted} was not taken: {payload.get("full_domain")}')


def check_empty_changes_nothing(report):
    plain = generate('cleric', 81)
    empty = generate('cleric', 81, domains=[])
    report.check(json.dumps(plain, sort_keys=True, default=str) == json.dumps(empty, sort_keys=True, default=str),
                 'an empty domains pin changed the character')


def check_bloodlines(report, listing, seeds=(91, 92)):
    for cls in ('sorcerer', 'bloodrager'):
        offered = listing['bloodlines'][cls]
        if not report.check(len(offered) >= 2, f'no {cls} bloodlines are listed'):
            continue
        for seed, wanted in zip(seeds, (offered[0], offered[-1])):
            payload = generate(cls, seed, class_options=[wanted])
            on_sheet = json.dumps(payload.get('class features') or {}, ensure_ascii=False, default=str).lower()
            report.check(f'"{wanted.lower()}"' in on_sheet,
                         f'{cls} seed {seed}: the pinned {wanted} bloodline is not on the sheet')
            report.check(not report_rows(payload, f'class_options: {wanted}'),
                         f'{cls} seed {seed}: the pinned {wanted} bloodline was reported as not taken')


def check_options(report, listing):
    report.check('domains' in listing['keys'], 'options() does not list the domains key')
    for feature in ('domain_pins', 'bloodline_options'):
        report.check(feature in listing['features'], f'options() does not advertise {feature}')
    domains = listing.get('domains') or {}
    report.check(len(domains.get('cleric') or []) > 20, 'options() lists no cleric domains')
    report.check(len(domains.get('druid') or []) > 3, 'options() lists no druid domains')
    by_deity = domains.get('by_deity') or {}
    report.check(sorted(by_deity.get(DEITY) or []) == sorted(deity_domains(DEITY)),
                 f'options() does not give {DEITY}\'s domains: {by_deity.get(DEITY)}')
    known = {name.lower() for name in domains.get('cleric') or []}
    stray = sorted({name for granted in by_deity.values() for name in granted if name.lower() not in known})
    report.check(not stray, f'a deity grants domains the cleric list does not have: {stray[:8]}')


def prove_the_checks_can_fail():
    scratch = Report('scratch')
    real = selection.take_pinned_domains
    selection.take_pinned_domains = lambda character, offered, count: []
    try:
        check_pinned_domains(scratch, seeds=(51, 52, 53, 54))
    finally:
        selection.take_pinned_domains = real
    REPORT.check(scratch.errors, 'the domain chooser ignored every pin and check 1 still passed')

    scratch = Report('scratch')
    real = selection.take_pinned_option
    selection.take_pinned_option = lambda character, offered: None
    try:
        check_bloodlines(scratch, selection.options(CreateNewCharacter(main_test.character_json_config)),
                         seeds=(91, 92))
    finally:
        selection.take_pinned_option = real
    REPORT.check(scratch.errors, 'the bloodline chooser ignored every pin and check 7 still passed')


def main():
    listing = selection.options(CreateNewCharacter(main_test.character_json_config))
    check_options(REPORT, listing)
    check_pinned_domains(REPORT)
    check_refusals(REPORT)
    check_inquisitor(REPORT)
    check_empty_changes_nothing(REPORT)
    check_bloodlines(REPORT, listing)
    prove_the_checks_can_fail()
    return REPORT.finish(f'{GENERATED[0]} generations: pinned domains taken from the deity\'s own, foreign and '
                         f'unusable pins reported, pinned bloodlines taken, no pin no change; proven by ignoring '
                         f'the pins', max_errors=30)


if __name__ == '__main__':
    sys.exit(main())
