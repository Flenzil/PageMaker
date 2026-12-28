import math
from dataclasses import dataclass

import src.params as params
from src.exceptions import InvalidOptionsException


@dataclass(frozen=True)
class Options:
    '''
    Everything that can be chosen about how the pages are made. Lengths are in millimetres.

    Raises InvalidOptionsException if created with invalid values.

    Attributes:
        quality (str):                 Resolution of the cards: low, medium, high or max
        page_size (str):               ISO 216 page size e.g a4
        spacing (float):               Space between cards
        spacing_x (float|None):        Horizontal space between cards, uses spacing if None
        spacing_y (float|None):        Vertical space between cards, uses spacing if None
        bleed (float):                 Bleed around each card
        bleed_x (float|None):          Horizontal bleed, uses bleed if None
        bleed_y (float|None):          Vertical bleed, uses bleed if None
        always_use_bleed (bool):       Add bleed to every card, not just those with backs
        never_use_bleed (bool):        Don't add bleed to any card
        crop_mark_size (float):        Size of the crop marks on cards with bleed
        brightness_adjust (float):     Brightness multiplier, helps when printers print dark
        use_generic_card_backs (bool): Use the generic card back for cards without a back
        save_as_pdf (bool):            Additionally save the pages as a single .pdf
        collate_back_pages (bool):     Place back pages after their front page in the .pdf
    '''
    quality: str = params.quality_default
    page_size: str = params.page_size_default
    spacing: float = params.spacing_default
    spacing_x: float|None = None
    spacing_y: float|None = None
    bleed: float = params.bleed_default
    bleed_x: float|None = None
    bleed_y: float|None = None
    always_use_bleed: bool = params.always_bleed_default
    never_use_bleed: bool = params.no_bleed_default
    crop_mark_size: float = params.crop_mark_size_default
    brightness_adjust: float = params.brightness_adjust_default
    use_generic_card_backs: bool = params.card_backs_default
    save_as_pdf: bool = params.save_as_pdf_default
    collate_back_pages: bool = params.collate_back_pages_default

    def __post_init__(self) -> None:
        if self.quality not in params.card_widths:
            raise InvalidOptionsException(f'Quality must be one of: {", ".join(params.card_widths)}.')

        if self.page_size.lower() not in params.page_size_choices:
            raise InvalidOptionsException(f'{self.page_size} page size not supported. Use A4, B3, C5 etc.')

        for name in ('spacing', 'spacing_x', 'spacing_y'):
            value = getattr(self, name)
            if value is not None and not math.isfinite(value):
                raise InvalidOptionsException(f'{name} must be a number.')

        for name in ('bleed', 'bleed_x', 'bleed_y', 'crop_mark_size', 'brightness_adjust'):
            value = getattr(self, name)
            if value is not None and not (math.isfinite(value) and value >= 0):
                raise InvalidOptionsException(f'{name} cannot be negative.')

        if self.always_use_bleed and self.never_use_bleed:
            raise InvalidOptionsException('Bleed cannot be both always used and never used.')

        if self.save_as_pdf and self.page_size.lower() != 'a4':
            raise InvalidOptionsException(
                'Saving as a .pdf is only available for A4. This is due to size restrictions on the .pdf format.'
            )
