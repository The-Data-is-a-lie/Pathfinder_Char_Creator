"""Every homebrew feat is offered, and the rule of its family holds on the characters generated.

    <repo venv python> Backend/scripts/tests/test_homebrew_families.py

WHY. Until 2026-11-21 only the Metzofitz rows typed exactly "General" or "Combat" reached the feat
chooser: 1,246 of the 1,735 rows (psionic, kineticist, style, Cerulean Seas, akashic, ...) could be
neither rolled nor pinned. They are all offered now, and what keeps a psionic feat off a fighter
is no longer the row's type but the requirement checker: the row's own prerequisite plus the GATE
of its family (`families` in json/requirements/requirement_overrides.json).

WHAT IS CHECKED
  1. the pool is the whole file: every named row is in `feats.metzofitz_feat_frame`, each with a
     slot the chooser knows, and a pin may name it
  2. every row of a gated family carries that family's gate in its requirement
  3. on generated characters: a [Psionic] or [Metapsionic] feat is held only by a character with
     a psionic class or Wild Talent, whether it was rolled or pinned
  4. no style feat is on a sheet twice (Path of War hands style chains over too)
  5. the wider pool is really drawn from: the sweep rolls feats that were hidden before
and check 3 is proven able to fail by taking the gates out of the table.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from _harness import BACKEND, Report                          # noqa: E402

sys.path.insert(0, str(BACKEND))
import main_test                                              # noqa: E402
from utils.class_func import feats, requirements              # noqa: E402

REPORT = Report('test_homebrew_families')
REPO = BACKEND.parent
OVERRIDES = BACKEND / 'json' / 'requirements' / 'requirement_overrides.json'
FEAT_LISTS = ('feats', 'story_feats', 'flaw_feats', 'flavor_feats', 'class_feats', 'teamwork_feats')
PSIONIC_TAGS = ('psionic', 'metapsionic')
GENERATED = [0]
# Psionic classes, classes that are not, a kineticist and an initiator: the families with the most
# rows, each on a character that should get them and on one that should not.
SWEEP = (('psion', 8), ('wilder', 10), ('soulknife', 8), ('aegis', 6), ('fighter', 10), ('wizard', 10),
         ('kineticist', 10), ('warder', 10), ('rogue', 12))
# (class, level, the feats pinned)
PINS = (('fighter', 6, ['Psionic Body']),
        ('fighter', 6, ['Wild Talent', 'Psionic Body']),
        ('psion', 6, ['Psionic Body', 'Extend Power']),
        ('wizard', 6, ['Extend Power']))


def generate(cls, level, seed, **pins):
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            class_choice='random', chosen_BAB='random', multi_class='N', userInput_race='Human',
            userInput_region='Tal-Falko', alignment_input='random', userInput_gender='random',
            high_level=level, low_level=level, gold_num='', num_dice='6', num_sides='6',
            use_backstory_api='N', spheres_flag='N', seed=seed,
            selection_request={'classes': [{'name': cls, 'level': level}], **pins})


def listed(payload):
    """Every feat name the sheet shows, once per place it shows it."""
    names = []
    for key in FEAT_LISTS:
        names.extend(str(name).lower() for name in payload.get(key) or [])
    for key, value in payload.items():
        if key.endswith('feat_tax_dict') and isinstance(value, dict):
            names.extend(str(name).lower() for children in value.values() for name in children or [])
    return names


def tags_of(name):
    table = requirements.feat_table()
    row = table.get(name) or table.get(name.split(' (')[0].strip()) or {}
    return row.get('tags') or []


def file_rows():
    csv.field_size_limit(10 ** 9)
    with open(REPO / 'data' / 'Metzofitz_Feats.csv', encoding='utf-8', errors='replace', newline='') as handle:
        return [row for row in csv.DictReader(handle, delimiter='|') if (row.get('name') or '').strip()]


def check_pool(report):
    rows = file_rows()
    frame = feats.metzofitz_feat_frame()
    offered = {str(name).strip().lower() for name in frame['name']}
    missing = sorted({row['name'].strip().lower() for row in rows} - offered)
    report.check(not missing, f'{len(missing)} rows of the homebrew file are not offered: {missing[:8]}')
    slots = set(frame['type'])
    report.check(slots <= {'General', 'Combat', 'Metamagic', 'Item Creation'},
                 f'a homebrew row has a slot the chooser does not know: {sorted(slots)}')
    hidden_before = [row for row in rows if row['type'].strip() not in ('General', 'Combat')]
    report.check(len(hidden_before) > 1000, f'only {len(hidden_before)} rows are typed other than General / '
                                            'Combat: the file is not the one this test was written for')
    index = feats.pinnable_feat_index()
    for name in ('psionic body', 'chain power', 'beasthide shift', 'black seraph style'):
        report.check(name in index, f'{name!r} cannot be pinned')
    return hidden_before


def check_gates(report):
    families = json.loads(OVERRIDES.read_text(encoding='utf-8')).get('families') or {}
    report.check(set(PSIONIC_TAGS) <= set(families), f'the psionic families have no gate: {sorted(families)}')
    table = requirements.feat_table()
    for tag, rule in families.items():
        tagged = [key for key, row in table.items() if tag in (row.get('tags') or [])
                  and key not in (rule.get('except') or ())]
        report.check(tagged, f'no feat carries the tag {tag!r}')
        # "Psionic Talent" asks for exactly the gate and nothing else: its tree IS the gate.
        bare = [key for key in tagged if table[key]['req'] != rule['gate']
                and rule['gate'] not in ((table[key]['req'] or {}).get('all') or [])]
        report.check(not bare, f'{len(bare)} [{tag}] feats do not carry the family gate: {bare[:6]}')


def psionic_without_a_way_in(cls, payload):
    """The [Psionic] / [Metapsionic] feats on a sheet whose character is not a psionic one."""
    psionic_classes = {str(name).lower() for name in getattr(main_test.data, 'psionic_class', [])}
    held = listed(payload)
    if cls in psionic_classes or 'wild talent' in held:
        return []
    return sorted({name for name in held if set(tags_of(name)) & set(PSIONIC_TAGS)
                   and name != 'psionic awakening'})


def check_characters(report, hidden_before, seeds=(8101, 8102)):
    hidden = {row['name'].strip().lower() for row in hidden_before}
    rolled = Counter()
    for cls, level in SWEEP:
        for seed in seeds:
            payload = generate(cls, level, seed)
            held = listed(payload)
            wrong = psionic_without_a_way_in(cls, payload)
            report.check(not wrong, f'{cls} {level} seed {seed}: psionic feats on a character who is not '
                                    f'psionic: {wrong}')
            twice = sorted(name for name, count in Counter(held).items()
                           if count > 1 and 'style' in tags_of(name))
            report.check(not twice, f'{cls} {level} seed {seed}: style feats on the sheet twice: {twice}')
            rolled.update(name for name in set(held) if name in hidden)
    report.check(len(rolled) >= 5, f'the sweep rolled only {len(rolled)} feats that were hidden before '
                                   f'2026-11-21: {sorted(rolled)}')
    return rolled


def check_pins(report, seed=8201):
    for cls, level, pins in PINS:
        payload = generate(cls, level, seed, feats=pins)
        held = set(listed(payload))
        wrong = psionic_without_a_way_in(cls, payload)
        report.check(not wrong, f'{cls} {level} pinned {pins}: psionic feats on a character who is not '
                                f'psionic: {wrong}')
        dropped = [pin for pin in pins if pin.lower() not in held]
        reported = {str(row.get('pin', '')).lower() for row in payload.get('selection_report') or []}
        silent = [pin for pin in dropped if pin.lower() not in reported]
        report.check(not silent, f'{cls} {level} pinned {pins}: dropped without a word: {silent}')
    payload = generate('psion', 6, seed, feats=['Psionic Body', 'Extend Power'])
    held = set(listed(payload))
    report.check({'psionic body', 'extend power'} <= held,
                 f'a psion pinned Psionic Body and Extend Power and holds {sorted(held)}')


def check_sabotage(report, seeds=(8101, 8102)):
    """Take the family gates out of the table: psionic feats must then reach characters who are not
    psionic, and check 3 must notice. (Unpinned characters: a PINNED psionic feat brings Wild
    Talent with it, which is the rule being met, not broken.)"""
    table = requirements.feat_table()
    families = json.loads(OVERRIDES.read_text(encoding='utf-8')).get('families') or {}
    gates = [rule['gate'] for tag, rule in families.items() if tag in PSIONIC_TAGS]
    kept = {}
    for key, row in table.items():
        parts = (row.get('req') or {}).get('all')
        if parts and any(gate in parts for gate in gates):
            kept[key] = row['req']
            rest = [part for part in parts if part not in gates]
            row['req'] = {'all': rest} if rest else {}
    try:
        noticed = [name for seed in seeds
                   for name in psionic_without_a_way_in('fighter', generate('fighter', 10, seed))]
    finally:
        for key, tree in kept.items():
            table[key]['req'] = tree
    report.check(noticed, 'with the family gates removed no fighter rolled a psionic feat: the check for '
                          'psionic feats cannot fail')


def main():
    hidden_before = check_pool(REPORT)
    check_gates(REPORT)
    rolled = check_characters(REPORT, hidden_before)
    check_pins(REPORT)
    check_sabotage(REPORT)
    return REPORT.finish(f'{GENERATED[0]} generations: the whole homebrew file is offered, every gated family '
                         f'carries its gate, no psionic feat on a character who is not psionic, no style '
                         f'feat twice; {len(rolled)} different feats rolled that were hidden before '
                         f'({", ".join(sorted(rolled)[:8])}); proven by removing the gates')


if __name__ == '__main__':
    sys.exit(main())
