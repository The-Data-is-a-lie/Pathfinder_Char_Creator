"""Shadow comparison: for every feat every generated character was shown, what did the text
matcher decide, and what would the typed requirement checker have decided?

    .venv/Scripts/python.exe Backend/scripts/build/shadow_requirements.py
    .venv/Scripts/python.exe Backend/scripts/build/shadow_requirements.py --classes cleric,fighter --no-write

Exits 0 always: it is a measurement, and it changes no character. It generates the census
population with a spy on `no_prereq_loop` and, for each (character, feat) the feat choosers
looked at, asks both engines: the text matcher (`generic_func.text_matches`) and the typed
checker with NO fallback, so a fragment nobody has read shows up as UNKNOWN rather than as
whatever the text matcher would have said. Since stage B1 the feat choosers themselves decide
through the typed checker (falling back per unread fragment); this report is what says how much
of that decision is really typed, and what the text matcher alone would have done.

THE FOUR CELLS

    both yes        the text matcher offered it and the checker agrees
    both no         neither would grant it
    WAVED THROUGH   offered today, UNMET under the checker: a requirement the filter words skip
                    (a deity, skill ranks, a caster level, "ability to cast") that this character
                    does not meet. These are feats characters hold today and should not.
    FREED           refused today, MET under the checker: a requirement the word pool has no word
                    for (a race, a class level, an alignment) that this character does meet.

and a fifth answer the checker can give that the matcher cannot: UNKNOWN, a fragment nobody has
read yet. It is tallied by what the text matcher did with the same feat, because that is the
behaviour a cut-over has to choose to keep or change.

Each disagreement is attributed to the LEAF KINDS behind it, which is the order of work: a kind
with many "freed" feats and few "unknown" is ready to move onto the checker.

Writes `docs/requirements_shadow.md` (GENERATED).
"""
import argparse
import io
import json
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
from utils.class_func.requirements import MET, UNKNOWN, UNMET, Facts, check, leaves   # noqa: E402
import test_house_invariants as invariants                                           # noqa: E402
from census_reachability import FEAT_CALLERS, patch_everywhere                        # noqa: E402

TABLE = BACKEND / 'json' / 'requirements' / 'feats.json'
OUT_DOC = REPO / 'docs' / 'requirements_shadow.md'

CELLS = ('both yes', 'both no', 'waved through', 'freed', 'unknown, offered today', 'unknown, refused today')


def cell(legacy, verdict):
    if verdict is UNKNOWN:
        return 'unknown, offered today' if legacy else 'unknown, refused today'
    if legacy and verdict is MET:
        return 'both yes'
    if not legacy and verdict is UNMET:
        return 'both no'
    return 'waved through' if legacy else 'freed'


def failing_kinds(node, facts):
    """The leaf kinds that are not MET for this character (UNMET or UNKNOWN), each once."""
    kinds = set()
    for leaf in leaves(node):
        verdict, _reason = check(leaf, facts)
        if verdict is not MET:
            kinds.add(leaf['kind'])
    return kinds


class Shadow:
    def __init__(self, table):
        self.table = table
        self.cells = Counter()                         # cell -> (character, feat) pairs
        self.feats = defaultdict(set)                  # cell -> feats seen in it
        self.kinds = defaultdict(Counter)              # cell -> leaf kind -> pairs
        self.examples = defaultdict(dict)              # cell -> feat -> one reason
        self.missing = Counter()                       # feats the table has no row for
        self.pairs = 0

    def record(self, character, dataset, result):
        facts = Facts(character)
        for name in dataset:
            lower = str(name).lower()
            if lower in facts.held:
                continue                               # already held: neither engine is deciding
            row = self.table.get(lower)
            if row is None:
                self.missing[lower] += 1
                continue
            verdict, reasons = check(row['req'], facts)
            where = cell(generic_func.text_matches(character, dataset[name]), verdict)
            self.pairs += 1
            self.cells[where] += 1
            self.feats[where].add(lower)
            if where not in ('both yes', 'both no'):
                # For a freed feat nothing fails; what freed it is the kinds the text matcher has
                # no word for, so attribute it to every typed kind the feat carries.
                kinds = (failing_kinds(row['req'], facts) if where != 'freed'
                         else {leaf['kind'] for leaf in leaves(row['req'])})
                for kind in kinds:
                    self.kinds[where][kind] += 1
                self.examples[where].setdefault(lower, '; '.join(r for r in reasons if r) or row['text'])


def observe(classes, levels, seeds, table):
    shadow = Shadow(table)
    original = generic_func.no_prereq_loop

    def spy(character, dataset, *args, **kwargs):
        result = original(character, dataset, *args, **kwargs)
        try:
            if sys._getframe(1).f_code.co_name in FEAT_CALLERS:
                shadow.record(character, dataset, result)
        except Exception as error:                     # a measurement must never change a character
            print(f'shadow spy: {error!r}', file=sys.stderr)
        return result

    touched = patch_everywhere('no_prereq_loop', spy, original)
    generated, errors = 0, 0
    try:
        for class_index, name in enumerate(classes):
            for level_index, level in enumerate(levels):
                for base_seed in seeds:
                    # A different seed per character, as in the census: race, alignment and deity
                    # are rolled before the class matters, so a shared seed is one race for all.
                    seed = base_seed + 1000 * class_index + 100 * level_index
                    try:
                        with redirect_stdout(io.StringIO()):
                            payload = invariants.main_test.generate_random_char(
                                class_choice=name, chosen_BAB='random', multi_class='N',
                                userInput_race='random', userInput_region='random',
                                alignment_input='random', userInput_gender='random', deity_flag='random',
                                high_level=level, low_level=level, gold_num=10000,
                                num_dice='4', num_sides='6', use_backstory_api='N',
                                spheres_flag='N', seed=seed)
                        errors += 1 if isinstance(payload, dict) and payload.get('error') else 0
                    except Exception:
                        errors += 1
                    generated += 1
    finally:
        for mod in touched:
            setattr(mod, 'no_prereq_loop', original)
    return shadow, generated, errors


def write_doc(shadow, generated, errors, population):
    total = max(1, shadow.pairs)
    lines = [
        '# Requirement checker: shadow comparison',
        '',
        '**Generated** by `Backend/scripts/build/shadow_requirements.py`. Do not edit by hand.',
        '',
        f'{generated} characters ({population}), {errors} failed to generate. '
        f'{shadow.pairs:,} (character, feat) decisions compared: the text matcher on its own '
        'against the typed checker with no fallback.',
        '',
        '| Outcome | Decisions | Share | Distinct feats |',
        '|---|---:|---:|---:|',
    ]
    for name in CELLS:
        lines.append(f'| {name} | {shadow.cells[name]:,} | {100 * shadow.cells[name] / total:.1f}% | '
                     f'{len(shadow.feats[name]):,} |')
    notes = {
        'waved through': 'Offered today, UNMET under the checker. The leaf kinds that fail:',
        'freed': 'Refused today, MET under the checker. The leaf kinds these feats carry:',
        'unknown, offered today': 'Offered today; the checker cannot say, because a fragment is unread:',
        'unknown, refused today': 'Refused today; the checker cannot say, because a fragment is unread:',
    }
    for name, note in notes.items():
        lines += ['', f'## {name.capitalize()}', '', note, '', '| Leaf kind | Decisions |', '|---|---:|']
        lines += [f'| {kind} | {count:,} |' for kind, count in shadow.kinds[name].most_common()]
        examples = sorted(shadow.examples[name].items())[:8]
        if examples:
            lines += ['', 'Examples:', '']
            lines += [f'- **{feat}** — {reason}' for feat, reason in examples]
    if shadow.missing:
        lines += ['', '## Feats the table has no row for', '',
                  ', '.join(f'{name} ({count})' for name, count in shadow.missing.most_common(20))]
    lines.append('')
    OUT_DOC.write_text('\n'.join(lines), encoding='utf-8', newline='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--classes', help='comma-separated class names (default: every rollable class)')
    parser.add_argument('--levels', default='1,10,20')
    parser.add_argument('--seeds', type=int, default=1)
    parser.add_argument('--no-write', action='store_true')
    args = parser.parse_args()

    table = json.loads(TABLE.read_text(encoding='utf-8'))
    classes = [c.strip() for c in args.classes.split(',')] if args.classes else invariants.generatable_classes()
    levels = [int(level) for level in args.levels.split(',')]
    seeds = [9100 + index for index in range(args.seeds)]
    print(f'shadow: {len(classes)} classes x {len(levels)} levels x {len(seeds)} seeds ...', flush=True)
    shadow, generated, errors = observe(classes, levels, seeds, table)

    print(f'\n{generated} characters, {errors} failed, {shadow.pairs:,} decisions')
    for name in CELLS:
        print(f'  {name:26} {shadow.cells[name]:9,}  {len(shadow.feats[name]):5,} feats')
    for name in ('waved through', 'freed', 'unknown, offered today', 'unknown, refused today'):
        print(f'\n{name}: ' + ', '.join(f'{kind} {count:,}' for kind, count in shadow.kinds[name].most_common(8)))
    if shadow.missing:
        print(f'\nno table row for {len(shadow.missing)} feat(s): {list(shadow.missing)[:8]}')
    if not args.no_write:
        write_doc(shadow, generated, errors,
                  f'{len(classes)} classes x levels {levels} x {len(seeds)} seed(s)')
        print(f'\nwrote {OUT_DOC.relative_to(REPO)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
