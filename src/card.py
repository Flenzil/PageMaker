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
        image_path (Path):         Path to image on disk
        is_custom (bool):          True if the image belongs to the user, rather than MPCFill.
        trim (float):              How much to cut off of a custom image, see CustomImage.
        images (dict):             Images ready to be placed on a page, with bleed (True) and without
                                   (False). Only set while the card is being added to pages.
    '''
    copies: int
    slots: list

    name: str
    id: str
    image_path: Path
    is_custom: bool = False
    trim: float = 0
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
        front_of (str|None): Which card to use it as the front of, by the id of the back in the project that
                            it keeps. Replaces the front that it had. Can't be combined with back_of.
        slots (list[str]|None): Only use the copies of that card in these slots, such as those with a certain
                            other side. None can use all of them.
        copies (int|None):  Number of copies. For a side of an existing card this is how many copies of that
                            card to use it for, the others stay as they are. None is one copy of a new card,
                            or all that are left of the existing one.
        trim (float):       How much lies outside of the card on each side of the image, in mm once printed.
                            0 if the image is just the card, or 3.175 for the usual 1/8" of bleed.
    '''
    file_name: str
    back_of: str|None = None
    front_of: str|None = None
    slots: list[str]|None = None
    copies: int|None = None
    trim: float = 0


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


