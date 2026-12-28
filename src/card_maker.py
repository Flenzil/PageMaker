from src.card import Card, DoubleSidedCard
from src.exceptions import InvalidProjectException
from src.card_parser import CardParser
from dataclasses import replace
from pathlib import Path
import xml.etree.ElementTree as ET

import src.params as params

'''
Extracts card information from the xml file of an MPCFill project, creates cards from the user's own
images and combines front and back sides into DoubleSidedCard objects.
'''

def create_custom_card(image_name: str, slots: list[str], image_dir: Path) -> Card:
    '''Create one side of a card from an image in image_dir. These are assumed to have no bleed.'''
    if image_name in ('', '.', '..') or Path(image_name).name != image_name:
        raise InvalidProjectException(f'Custom image must be a file name, not a path: {image_name}')

    return Card(
        copies=len(slots),
        slots=slots,
        name=image_name,
        id=f'custom:{image_name}',
        has_bleed=False,
        image_path=image_dir / image_name,
        is_custom=True
    )


def create_custom_cards(
    image_pairs: dict[str, str|None], cards: list[Card], image_dir: Path
) -> tuple[list[Card], list[Card]]:
    '''
    Create cards from the user's own images.

    Args:
        image_pairs (dict[str, str|None]): Maps each front to the image to use for its back, or to None
                                           for no back. Fronts are either an image or the id of one of cards.
        cards (list[Card]): Front sides of the cards that are already in the project
        image_dir (Path): Folder containing the images

    Returns:
        (list[Card]): Extra front sides
        (list[Card]): Extra back sides, which share slots with their front side
    '''
    cards_by_id = {card.id: card for card in cards}
    fronts = []
    backs = []

    for number, (front, back) in enumerate(image_pairs.items()):
        if front in cards_by_id:
            slots = cards_by_id[front].slots
        else:
            slots = [f'custom:{number}']
            fronts.append(create_custom_card(front, slots, image_dir))

        if back is not None:
            backs.append(create_custom_card(back, slots, image_dir))

    return fronts, backs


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
