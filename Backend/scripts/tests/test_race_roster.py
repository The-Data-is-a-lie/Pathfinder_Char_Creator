"""The race roster: every race the dialog offers is a race the generator really builds.

    .venv/Scripts/python.exe Backend/scripts/tests/test_race_roster.py

WHAT THIS ASSERTS
-----------------
`gates/validate_race_roster.py` holds the LISTS to one another. This holds the behaviour: on a
generated character of each race in the roster,

1. **The race asked for is the race built.** Asked for the way the dialog spells it (a slug:
   "aquatic-elf"), the payload's `chosen_race` is the roster's own name and nothing is reported as
   missed. The module finds its race Item by that exact name.
2. **Its ability modifiers are its own.** `racial_stats` is the row of racial_stat_changes.json.
3. **It speaks its own languages.** Every language the entry says the race begins play speaking is
   on the sheet, however the entry words it ("begin play speaking", "Gathlains speak").
4. **It reads the right things.** The requirement checker's size and creature type for the race
   are the ones its entry states, and a race with another race's subtype counts as that race.
5. **Its favoured-class option is offered.** Every option an entry lists for a class is offered to
   that race in that class, a two-word race and a hyphenated one included; and the SIZE line an
   entry keeps under "Medium" is never offered to a medium (the class) as an option.

PROVEN BY BREAKING IT. The run ends by (a) looking the race up the old way (`.capitalize()`), which
loses every race whose name has a second capital, and (b) blanking one race's ability row. Each
must make its check FAIL against a scratch report.
"""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from _harness import BACKEND, JSON_DIR, Report                                      # noqa: E402

sys.path.insert(0, str(BACKEND))
from utils.class_func import backstory as _bs                                       # noqa: E402
_bs.OLLAMA_AVAILABLE = False
_bs._try_ollama = lambda *a, **k: ''
import main_test                                                                    # noqa: E402
from utils.class_func import favored_class, language, names, race_func, requirements  # noqa: E402

REPORT = Report('test_race_roster')
PLAYABLE = json.loads((JSON_DIR / 'PlayableRaces.json').read_text(encoding='utf-8'))
ROSTER = {name: entry for group in ('Core', 'NonCore') for name, entry in PLAYABLE[group].items()}
STATS = {name.lower(): row for name, row in
         json.loads((JSON_DIR / 'racial_stat_changes.json').read_text(encoding='utf-8')).items()}
CLASSES = {name.lower() for name in json.loads((JSON_DIR / 'class_data.json').read_text(encoding='utf-8'))}
SIZES = ('Small', 'Medium', 'Large')
GENERATED = [0]

# What each race's entry and the module's race Item say it is; anything not listed is a humanoid.
TYPES = {'Aasimar': 'outsider', 'Fetchling': 'outsider', 'Ifrit': 'outsider', 'Oread': 'outsider',
         'Sylph': 'outsider', 'Tiefling': 'outsider', 'Undine': 'outsider', 'Triton': 'outsider',
         'Gathlain': 'fey', 'Ghoran': 'plant', 'Vine Leshy': 'plant', 'Wyrwood': 'construct',
         'Wyvaran': 'dragon', 'Sahuagin': 'monstrous humanoid', 'Yaddithian': 'aberration'}


def generate(race, cls, seed):
    GENERATED[0] += 1
    with redirect_stdout(io.StringIO()):
        return main_test.generate_random_char(
            class_choice=cls, chosen_BAB='random', multi_class='N',
            userInput_race=race.lower().replace(' ', '-'), userInput_region='Tal-Falko',
            alignment_input='random', userInput_gender='random', high_level=6, low_level=6,
            gold_num="", num_dice='4', num_sides='6', use_backstory_api='N', spheres_flag='N', seed=seed)


def check_generated(report, races=None):
    for index, (race, entry) in enumerate(sorted((races or ROSTER).items())):
        payload = generate(race, ('fighter', 'wizard', 'rogue')[index % 3], 88000 + index)
        if not isinstance(payload, dict) or payload.get('error'):
            report.error(f'{race}: generation failed: {str(payload)[:160]}')
            continue
        report.check(payload.get('chosen_race') == race,
                     f'{race}: asked for by slug, built as {payload.get("chosen_race")!r}')
        missed = [row for row in payload.get('selection_report') or [] if str(row.get('pin', '')).startswith('race')]
        report.check(not missed, f'{race}: reported as a missed pick: {missed}')

        want = {stat: 0 for stat in race_func.STAT_KEYS}
        row = STATS.get(race.lower(), {})
        if 'any' not in row:
            want.update(row)
            report.check(payload.get('racial_stats') == want,
                         f'{race}: racial_stats {payload.get("racial_stats")} is not its row {row}')
        else:
            got = payload.get('racial_stats') or {}
            report.check(sorted(got.values()) == [0, 0, 0, 0, 0, 2],
                         f'{race}: a floating +2 race got {got}')

        text = entry.get('Languages', '')
        if 'either' not in text:
            spoken = {str(name).lower() for name in payload.get('language_text') or []}
            lost = [name for name in language.automatic_languages(text) if name.lower() not in spoken]
            report.check(not lost, f'{race}: does not speak {lost}, which its entry says it begins play speaking')


def check_reads(report):
    for race, entry in sorted(ROSTER.items()):
        hero = SimpleNamespace(chosen_race=race, PlayableRaces=PLAYABLE, classes=[], level=1)
        stated = next((key for key in entry if key in SIZES), 'Medium').lower()
        size = requirements.SIZES[requirements._race_size(hero)]
        report.check(size == stated, f'{race}: the checker reads its size as {size}, the entry states {stated}')
        kind = TYPES.get(race, 'humanoid')
        report.check(names.race_type(race) == kind, f'{race}: creature type {names.race_type(race)!r}, expected {kind!r}')
    for race, counts_as in (('Aquatic Elf', 'elf'), ('Svirfneblin', 'gnome'), ('Half-Elf', 'elf'), ('Half-Orc', 'orc')):
        facts = requirements.Facts(SimpleNamespace(chosen_race=race, PlayableRaces=PLAYABLE, classes=[], level=1))
        report.check(counts_as in facts.races, f'{race} does not count as {counts_as}: {facts.races}')
    strix = requirements.Facts(SimpleNamespace(chosen_race='Strix', PlayableRaces=PLAYABLE, classes=[], level=1))
    report.check('elf' not in strix.races and 'human' not in strix.races, f'a strix counts as {strix.races}')


def check_favoured_class(report):
    offered = 0
    for race, entry in sorted(ROSTER.items()):
        trait_end = list(entry).index('Languages')
        for position, (key, text) in enumerate(entry.items()):
            if key.lower() not in CLASSES or not isinstance(text, str) or not text.strip():
                continue
            hero = SimpleNamespace(chosen_race=race, c_class=key.lower(), PlayableRaces=PLAYABLE)
            options = favored_class.favored_class_option(hero)
            if key == 'Medium' and position < trait_end and 'Medium creatures' in text:
                report.check(text.strip() not in options,
                             f'{race}: its size line is offered to a medium as a favoured-class option')
                continue
            offered += 1
            report.check(text.strip() in options,
                         f'{race} {key.lower()}: the entry lists a favoured-class option and it is not offered')
        report.check({'health', 'skill ranks'} <= set(favored_class.favored_class_option(
            SimpleNamespace(chosen_race=race, c_class='fighter', PlayableRaces=PLAYABLE))),
            f'{race}: the two universal options are missing')
    return offered


def prove_the_checks_can_fail():
    # (a) The old lookup: `.capitalize()` turns "Half-Elf" into "Half-elf" and finds nothing.
    real = race_func.full_race_data
    favored_class.full_race_data = lambda character: {
        (name if name == name.capitalize() else '\x00' + name): entry for name, entry in real(character).items()}
    scratch = Report('scratch', errors=[], warnings=[])
    try:
        check_favoured_class(scratch)
    finally:
        favored_class.full_race_data = real
    REPORT.check(any('Half-Elf' in error or 'Aquatic Elf' in error for error in scratch.errors),
                 'SABOTAGE NOT DETECTED: a race found only under a one-capital name kept its favoured-class options')

    # (b) One race loses its ability row.
    table = race_func.load_racial_stat_changes()
    held = table.pop('strix')
    scratch = Report('scratch', errors=[], warnings=[])
    try:
        with redirect_stdout(io.StringIO()):
            check_generated(scratch, {'Strix': ROSTER['Strix']})
    finally:
        table['strix'] = held
    REPORT.check(any('racial_stats' in error for error in scratch.errors),
                 'SABOTAGE NOT DETECTED: a race with no ability row passed the racial-stats check')


def main():
    check_generated(REPORT)
    check_reads(REPORT)
    offered = check_favoured_class(REPORT)
    REPORT.check(offered >= 400, f'only {offered} favoured-class options were checked: the entries were not read')
    prove_the_checks_can_fail()
    return REPORT.finish(f'{len(ROSTER)} races, {GENERATED[0]} generations: each built as itself with its own '
                         f'ability modifiers and languages; size, creature type and {offered} favoured-class '
                         f'options read from its entry; proven by breaking it', max_errors=30)


if __name__ == '__main__':
    sys.exit(main())
