import random

from utils.class_func import selection
from utils.class_func.generic_func import class_entry_for, record_bucket_owner


def _two_deity_domains(character, deity_choice_list):
    """Two of the deity's domains: the pinned ones first (selection `domains`), the rest rolled.

    ONE GOD: the pool is the deity's own list and nothing else, so a pin can only choose AMONG its
    domains. With nothing pinned the draw is exactly what it was."""
    pinned = selection.take_pinned_domains(character, deity_choice_list, 2)
    if not pinned:
        return random.sample(deity_choice_list, k=2)
    rest = [name for name in deity_choice_list if name not in pinned]
    return pinned + random.sample(rest, k=min(2 - len(pinned), len(rest)))


def domain_chooser(character):
    chosen = _choose_domains(character)
    # Every pinned domain that did not land is reported, whether or not this character takes
    # domains at all -- a pin on a fighter is a pick that was not honoured, too.
    selection.report_domains(character, character.chosen_domain)
    return chosen


def _choose_domains(character):
    chosen_dict = {}
    character.chosen_domain = []
    has_cleric = class_entry_for(character, 'cleric') is not None
    has_druid = class_entry_for(character, 'druid') is not None
    has_inquisitor = class_entry_for(character, 'inquisitor') is not None

    if has_cleric:
        deity_choice_list = list(character.deity_choice['Domains'])
        character.deity_choice_list = deity_choice_list
        character.chosen_domain = _two_deity_domains(character, deity_choice_list)
        chosen_first = character.chosen_domain[0].capitalize()
        chosen_second = character.chosen_domain[1].capitalize()
    # The druid's domain-vs-companion flip is owned by animal_companions.resolve_bonded_creatures,
    # which runs first and records its outcome. Reading `domain_chance` here as well would roll the
    # question twice: the resolver now draws per grantor row, so the two answers would agree only by
    # luck -- ~9% of druids would get both a companion and a domain, and ~9% neither. `domain_chance`
    # is left untouched for the inquisitor gate below, which is a separate question.
    if has_druid and getattr(character, 'bond_outcomes', {}).get('druid') == 'domain':

        druid_domains_list = list(character.druid_domains.keys())
        pinned = selection.take_pinned_domains(character, druid_domains_list, 1)
        chosen_domain = pinned[0] if pinned else random.choice(druid_domains_list)
        character.chosen_domain.append(chosen_domain)

    # An inquisitor takes a domain one time in ten -- or when one of its deity's is pinned: a pin
    # is a pick, and the roll gives way to it.
    inquisitor_domains = list(character.deity_choice['Domains']) if has_inquisitor and not has_cleric else []
    if inquisitor_domains and (character.domain_chance > 90
                               or selection.take_pinned_domains(character, inquisitor_domains, 2)):

        deity_choice_list = inquisitor_domains
        character.chosen_domain = _two_deity_domains(character, deity_choice_list)
        chosen_first = character.chosen_domain[0].capitalize()
        chosen_second = character.chosen_domain[1].capitalize()

    if len(character.chosen_domain) <= 0:
        return

    # Grabbing full domain info from their respetive domain lists (a multiclass cleric/druid can
    # have domains from both lists in chosen_domain, so only keep the hits from each lookup)
    if has_cleric or has_inquisitor:
        for d in character.chosen_domain:
            domain_info = character.cleric_domains.get("domains", {}).get(d.title(), None)
            if domain_info is not None:
                chosen_dict[d.title()] = domain_info
                record_bucket_owner(character, d.title(), 'cleric' if has_cleric else 'inquisitor')

    if has_druid:
        for d in character.chosen_domain:
            domain_info = character.druid_domains.get(d, None)
            if domain_info is not None:
                chosen_dict[d] = domain_info
                record_bucket_owner(character, d, 'druid')

    # Adding to the base class features
    if character.data_dict['class features'] == [] or character.data_dict['class features']== {}:
        character.data_dict['class features'] = chosen_dict
    else:
        character.data_dict['class features'].update(chosen_dict)
    
    return character.chosen_domain    

def domain_chance(character):
    """
    Some druids choose a domain, some choose an animal companion. This decides which they do
    Some inquisitors go domains instead of inquisitions
    """
    #chance to get a domain vs an animal companion
    character.domain_chance = random.randint(1,100)
    return character.domain_chance