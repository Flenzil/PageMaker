from src.card import Card, CustomImage, DoubleSidedCard
from src.exceptions import InvalidProjectException
from src.card_parser import CardParser
from dataclasses import replace
from pathlib import Path
from typing import Iterable
import xml.etree.ElementTree as ET

import src.params as params

'''
Extracts card information from the xml file of an MPCFill project, creates cards from the user's own
images and combines front and back sides into DoubleSidedCard objects.
'''

def guess_trim(width: int, height: int) -> float:
    '''
    Guess how much of an image lies outside of the card from its size, see CustomImage. The same amount on every side makes the shape of a card
    a bit wider: from 1.40 times as high as it is wide without, to 1.36 with the usual 1/8" of bleed.
    '''
    ratio_with_bleed = (
        (params.card_ratio * params.card_width_in_mm + 2 * params.mpcfill_bleed)
        / (params.card_width_in_mm + 2 * params.mpcfill_bleed)
    )
    # Halfway between both, and as much on the other side. Anything else isn't the shape of a card
    margin = (params.card_ratio - ratio_with_bleed) / 2
    has_bleed = abs(height / width - ratio_with_bleed) < margin
    return params.mpcfill_bleed if has_bleed else 0


def create_custom_card(image: CustomImage, slots: list[str], image_dir: Path) -> Card:
    '''Create one side of a card from an image in image_dir.'''
    if image.file_name in ('', '.', '..') or Path(image.file_name).name != image.file_name:
        raise InvalidProjectException(f'Custom image must be a file name, not a path: {image.file_name}')

    return Card(
        copies=len(slots),
        slots=slots,
        name=image.file_name,
        id=f'custom:{image.file_name}',
        image_path=image_dir / image.file_name,
        is_custom=True,
        trim=image.trim
    )


def create_custom_cards(
    images: Iterable[CustomImage], cards: list[Card], card_backs: list[Card], image_dir: Path
) -> tuple[list[Card], list[Card]]:
    '''
    Create cards from the user's own images.

    Args:
        images (Iterable[CustomImage]): Images to use, and how
        cards (list[Card]): Front sides of the cards that are already in the project
        card_backs (list[Card]): Back sides of those cards
        image_dir (Path): Folder containing the images

    Returns:
        (list[Card]): Extra front sides. Those that share slots with an existing one replace it
        (list[Card]): Extra back sides, which share slots with their front side
    '''
    images = list(images)
    front_slots = {card.id: card.slots for card in cards}
    # Backs without a front aren't on any page
    slots_with_front = {slot for card in cards for slot in card.slots}
    back_slots = {back.id: [slot for slot in back.slots if slot in slots_with_front] for back in card_backs}
    fronts = []
    backs = []

    for number, image in enumerate(images):
        if image.back_of is None and image.front_of is None:
            slots = [f'custom:{number}:{copy}' for copy in range(image.copies or 1)]
            front_slots[image.file_name] = slots
            fronts.append(create_custom_card(image, slots, image_dir))

    # Each copy of a card can only be used once, whichever side is replaced
    used_slots = set()

    # Those that use all copies that are left have to be last
    for image in sorted(images, key=lambda image: image.copies is None):
        if image.back_of is not None:
            slots, sides = front_slots.get(image.back_of), backs
        elif image.front_of is not None:
            slots, sides = back_slots.get(image.front_of), fronts
        else:
            continue

        if slots is None:
            raise InvalidProjectException(f'There is no card to pair {image.file_name} with.')

        slots = [
            slot for slot in slots
            if slot not in used_slots and (image.slots is None or slot in image.slots)
        ]
        copies = len(slots) if image.copies is None else image.copies
        if not 1 <= copies <= len(slots):
            raise InvalidProjectException(f'There are not enough copies of the card to pair {image.file_name} with.')

        sides.append(create_custom_card(image, slots[:copies], image_dir))
        used_slots.update(slots[:copies])

    return fronts, backs


def remove_slots(cards: list[Card], slots: set[str]) -> list[Card]:
    '''Remove the copies of cards that are in any of the slots, and cards that have none left.'''
    remaining = []
    for card in cards:
        kept = [slot for slot in card.slots if slot not in slots]
        if len(kept) == len(card.slots):
            remaining.append(card)
        elif kept:
            remaining.append(replace(card, slots=kept, copies=len(kept)))
    return remaining


def get_cards_info_from_xml(xml_file) -> tuple[list[Card], list[Card], Card]:
    '''
    Extracts card information from xml file

    Args:
        xml (Path): Path object containing path to xml file

    Returns:
        cards (ET.Element): XML object containing card information
        backs (ET.Element|None): XML object containing card information for back side of cards 
                                 or None if backs is absent
        generic_card_back (ET.Element): XML object containing information for generic back side of cards
    '''
    try:
        root = ET.parse(xml_file).getroot()
        cards_xml = root.find('fronts')
        backs_xml = root.find('backs')
        generic_card_back_id_xml = root.findtext('cardback')
    except ET.ParseError:
        raise InvalidProjectException('This is not a valid xml file. Use the one exported by MPCFill.')

    if cards_xml is None:
        raise InvalidProjectException('No cards found.')
    else:
        cards = []
        for card_xml in cards_xml.findall("card"):
            card = CardParser(card_xml).extract_card()
            cards.append(card)

    if not cards:
        raise InvalidProjectException('No cards found.')

    if backs_xml is None:
        backs = []
    else:
        backs = []
        for back_xml in backs_xml.findall("card"):
            back = CardParser(back_xml).extract_card()
            backs.append(back)

    if generic_card_back_id_xml is None:
        raise InvalidProjectException('Generic card back id is missing.')
    else:
        generic_card_back_xml = ET.Element('card')
        for tag, text in (
            ('id', generic_card_back_id_xml),
            ('slots', '-1'),
            ('name', 'Generic card back.jpg'),
            ('query', 'Generic card back')
        ):
            ET.SubElement(generic_card_back_xml, tag).text = text
        generic_card_back = CardParser(generic_card_back_xml).extract_card()

    return cards, backs, generic_card_back


def assign_image_paths_to_cards(cards: list[Card], image_paths: dict[str, Path]) -> None:
    '''
    Points cards at their images on disk, which may have a different file extension than expected.

    Args:
        cards (list[Card]): List of card objects containing card information
        image_paths (dict[str, Path]): dict mapping card IDs to the paths of their images
    '''
    for card in cards:
        card.image_path = image_paths[card.id]


def combine_front_and_backs(fronts: list[Card], backs: list[Card], generic_back: Card|None = None) -> list[DoubleSidedCard]:
    '''
    Combine Card objects describing the fron and the back of a card into one single
    Card object using the `slots` parameter as the matching criterion.

    Args:
        fronts (list[Card]): list of Card objects representing front sides
        backs (list[Card]): list of Card objects representing back sides
        generic_back (Card|None): Card object representing the generic back side of the cards
    Returns:
        (list[DoubleSidedCard]): list of DoubleSidedCard objects representin front and back cards
    '''
    # The first back given for a slot takes priority
    back_by_slot = {}
    for back in backs:
        for slot in back.slots:
            back_by_slot.setdefault(slot, back)

    cards = []
    for front in fronts:
        # Copies of the same front can have different backs, so group its slots by back
        groups = {}
        for slot in front.slots:
            back = back_by_slot.get(slot, generic_back)
            groups.setdefault(id(back), (back, []))[1].append(slot)

        for back, slots in groups.values():
            card = replace(front, slots=slots, copies=len(slots)) // back
            card.has_generic_back = back is not None and back is generic_back
            cards.append(card)

    return cards


def combine_and_sort(fronts: list[Card], backs: list[Card], generic_back: Card|None = None) -> list[DoubleSidedCard]:
    '''Combine fronts and backs, placing cards with backs first to minimise the number of 2-sided pages.'''
    return sorted(combine_front_and_backs(fronts, backs, generic_back), key=lambda card: card.back is None)
