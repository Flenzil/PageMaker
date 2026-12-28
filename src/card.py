from dataclasses import dataclass, field
from PIL import Image
from PIL.Image import Image as PILImageType
from pathlib import Path
from src.exceptions import ImageException


@dataclass
class Card:
    '''
    Simple data class for containing card information. Makes no distinction
    between card fronts and card backs. 

    Attributes:
        copies (int):              Number of copies of this card to be included in the project.
        slots (list[str]):         Slot(s) that this card occupies from MPCFill project, crucial 
                                   for matching to back sides.
        name (str):                Name of card.
        id (str):                  Google Drive ID for card image.
        has_bleed (bool):          True if card has extra space around card; true of all MPCFill
                                   images, assumed False otherwise.
        image_path (Path):         Path to image on disk
        is_custom (bool):          True if the image belongs to the user, rather than MPCFill.
        image (PILImageType|None): Card image, only loaded while it is being added to pages.
        resized_images (dict):     Images ready to be placed on a page, with bleed (True) and without
                                   (False), kept so that copies of the card don't resize it again.
    '''
    copies: int
    slots: list

    name: str
    id: str
    has_bleed: bool
    image_path: Path
    is_custom: bool = False
    image: PILImageType|None = None
    resized_images: dict[bool, PILImageType] = field(default_factory=dict, init=False, repr=False)

    def __repr__(self) -> str:
        return self.name

    def load_image(self) -> None:
        '''Load image from image_path into memory, if it isn't already'''
        if self.image is not None:
            return

        try:
            with Image.open(self.image_path) as file:
                image = file.copy()
        except OSError as e:
            raise ImageException(f'Image for {self.name} is damaged or missing: {self.image_path}') from e

        self.image = image

    def release_image(self) -> None:
        '''Remove image, and resized versions of it, from memory'''
        for resized_image in self.resized_images.values():
            resized_image.close()
        self.resized_images.clear()

        if self.image is not None:
            self.image.close()
            self.image = None

    def __floordiv__(self, other: 'Card|None') -> 'DoubleSidedCard':
        return DoubleSidedCard(front=self, back=other)


class DoubleSidedCard:
    '''
    Represents a physical card with front and an optional back, encapsulating both sides into a single
    object.
    
    Attributes:
        front (Card):            Front side of card
        back (Card|None):        Back side of card, can be None for single-sided cards.
        slots (list[str]):       Slot(s) that this card occupies from MPCFill, inherited from front
        copies (int):            Number of copies of this card to be included in the project, inherited 
                                 from front.
        has_generic_back (bool): True if back is a generic card back.
    '''
    def __init__(self, front: Card, back: Card|None = None) -> None:
        self.front = front
        self.back = back

        self.slots = self.front.slots
        self.copies = self.front.copies
        self.has_generic_back = False

    def __repr__(self):
        if self.back is None:
            return self.front.name
        else:
            return f'{self.front.name} // {self.back.name}'


