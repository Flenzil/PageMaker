from dataclasses import dataclass, field
from PIL.Image import Image as PILImageType
from pathlib import Path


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
        images (dict):             Images ready to be placed on a page, with bleed (True) and without
                                   (False). Only set while the card is being added to pages.
    '''
    copies: int
    slots: list

    name: str
    id: str
    has_bleed: bool
    image_path: Path
    is_custom: bool = False
    images: dict[bool, PILImageType] = field(default_factory=dict, init=False, repr=False)

    def __repr__(self) -> str:
        return self.name

    def release_images(self) -> None:
        '''Remove images from memory'''
        for image in self.images.values():
            image.close()
        self.images.clear()

    def __floordiv__(self, other: 'Card|None') -> 'DoubleSidedCard':
        return DoubleSidedCard(front=self, back=other)


@dataclass(frozen=True)
class CustomImage:
    '''
    One of the user's own images, to add to a project

    Attributes:
        file_name (str):    Name of the file, without its folder.
        back_of (str|None): Which card to use it as the back of, replacing any back it already has: the id
                            of a card in the project or the file_name of another custom image. None makes
                            it the front of a new card.
        copies (int):       Number of copies of a new card. Backs have as many as their front.
        has_bleed (bool):   True if the image has the usual 1/8" of bleed around the card, see guess_bleed.
    '''
    file_name: str
    back_of: str|None = None
    copies: int = 1
    has_bleed: bool = False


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


