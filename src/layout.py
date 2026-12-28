from dataclasses import dataclass

import src.helpers as helpers
import src.params as params
from src.exceptions import InvalidOptionsException
from src.options import Options


@dataclass(frozen=True)
class Layout:
    '''Options converted to pixels, describing the size of pages and the cards on them.'''
    card_width: int
    card_height: int
    page_width: int
    page_height: int
    spacing_x: int
    spacing_y: int
    card_bleed_x: int
    card_bleed_y: int
    mpcfill_bleed: int
    crop_mark_size: int
    always_use_bleed: bool
    never_use_bleed: bool
    brightness_adjust: float

    @classmethod
    def from_options(cls, options: Options) -> 'Layout':
        card_width = params.card_widths[options.quality]

        def pixels(mm: float) -> int:
            return helpers.convert_mm_to_pixels(card_width, mm)

        def first_given(specific: float|None, general: float) -> float:
            return general if specific is None else specific

        page_width = pixels(helpers.get_page_widths(options.page_size))

        return cls(
            card_width=card_width,
            card_height=int(params.card_ratio * card_width),
            page_width=page_width,
            page_height=int(params.page_ratio * page_width),
            spacing_x=pixels(first_given(options.spacing_x, options.spacing)),
            spacing_y=pixels(first_given(options.spacing_y, options.spacing)),
            card_bleed_x=pixels(first_given(options.bleed_x, options.bleed)),
            card_bleed_y=pixels(first_given(options.bleed_y, options.bleed)),
            mpcfill_bleed=pixels(params.mpcfill_bleed),
            crop_mark_size=pixels(options.crop_mark_size),
            always_use_bleed=options.always_use_bleed,
            never_use_bleed=options.never_use_bleed,
            brightness_adjust=options.brightness_adjust,
        )

    @property
    def card_crop_x(self) -> int:
        '''Amount to crop from the left and right of MPCFill images to leave the wanted bleed'''
        return self.mpcfill_bleed - self.card_bleed_x

    @property
    def card_crop_y(self) -> int:
        '''Amount to crop from the top and bottom of MPCFill images to leave the wanted bleed'''
        return self.mpcfill_bleed - self.card_bleed_y

    def keeps_bleed(self, has_back: bool) -> bool:
        '''True if cards have bleed on pages with (or without) a back side'''
        return self.always_use_bleed or (has_back and not self.never_use_bleed)

    def grid_size(self, with_bleed: bool) -> tuple[int, int]:
        '''Number of columns and rows of cards that fit on a page'''
        cell_width = self.card_width + self.spacing_x
        cell_height = self.card_height + self.spacing_y

        if with_bleed:
            cell_width += 2 * self.card_bleed_x
            cell_height += 2 * self.card_bleed_y

        if not (0 < cell_width <= self.page_width and 0 < cell_height <= self.page_height):
            raise InvalidOptionsException('Cards do not fit on the page. Use a larger page, or less bleed or spacing.')

        return self.page_width // cell_width, self.page_height // cell_height
