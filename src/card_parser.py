from src.card import Card
from src.exceptions import InvalidProjectException
from pathlib import Path

import re
import xml.etree.ElementTree as ET

import src.params as params

class CardParser:
    '''
    Class for extracting values from MPCFill's XML file, containing project information.
    Can instantiate a Card object to contain these values.
    '''
    def __init__(self, card_data: ET.Element) -> None:
        self.card_xml = card_data

    def extract_card(self) -> Card:
        card = Card(
            name=self.get_name(),
            id=self.get_id(),
            slots=self.get_slots(),
            copies=self.get_copies(),
            has_bleed=True, # True of all MPCFill images
            image_path=self.get_image_path()
        )

        return card

    def get_id(self) -> str:
        id = self.card_xml.findtext("id")
        if id is None:
            raise InvalidProjectException(f"ID missing from {self.get_name()}")
        # Used as part of a file name, so must not contain a path
        if not re.fullmatch(r'[A-Za-z0-9_-]+', id):
            raise InvalidProjectException(f"Invalid ID for {self.get_name()}: {id}")
        return id

    def get_name(self) -> str:
        name = self.card_xml.findtext("query")
        if name is None:
            raise InvalidProjectException("A card is missing query data")
        return name.title()

    def get_slots(self) -> list[str]:
        slots = self.card_xml.findtext("slots")
        if slots is None:
            raise InvalidProjectException(f"Slots data missing from {self.get_name()}")
        return slots.split(",")

    def get_copies(self) -> int:
         return len(self.get_slots())

    def get_image_path(self) -> Path:
        image_name = self.card_xml.findtext("name")
        if image_name is None:
            raise InvalidProjectException(f"Name data missing from {self.get_name()}")


        image_stem = Path(image_name).stem
        image_ext = Path(image_name).suffix

        return params.IMAGE_PATH / f"{image_stem} ({self.get_id()}){image_ext}"
