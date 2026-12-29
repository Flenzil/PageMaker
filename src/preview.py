from functools import lru_cache
from pathlib import Path

from PIL import ExifTags, Image

from src.card import Card
from src.card_images import get_card_area
from src.card_maker import combine_and_sort
from src.core import Project
from src.exceptions import ImageException
from src.layout import Layout
from src.options import Options
from src.page import Page
from src.page_maker import plan_pages

'''
Describes where cards end up on the pages without needing their images, to preview the pages. Uses the
same calculations as making the pages does, so that both always match.
'''


@lru_cache(maxsize=1000)
def get_custom_image_size(path: Path) -> tuple[int, int]:
    '''Width and height of an image the right way up, without decoding it'''
    try:
        with Image.open(path) as image:
            width, height = image.size
            sideways = image.getexif().get(ExifTags.Base.Orientation, 1) >= 5
    except OSError as e:
        raise ImageException('A custom image is no longer available. Add it again.') from e

    return (height, width) if sideways else (width, height)


def describe_side(side: Card, page: Page, x: int, y: int) -> dict:
    '''Position of one side of a card, and of its image within that, in percentages'''
    layout = page.layout
    bleed_x, bleed_y = (layout.card_bleed_x, layout.card_bleed_y) if page.keep_bleed else (0, 0)
    width = layout.card_width + 2 * bleed_x
    height = layout.card_height + 2 * bleed_y
    # Position of the whole image. What isn't wanted is cropped, by being outside of the card
    if side.is_custom:
        image_width, image_height = get_custom_image_size(side.image_path)
        area_left, area_top, area_width, area_height = get_card_area((image_width, image_height), side.trim)
        scale_x = layout.card_width / area_width
        scale_y = layout.card_height / area_height
        image = (
            bleed_x - area_left * scale_x, bleed_y - area_top * scale_y, image_width * scale_x, image_height * scale_y
        )
    else:
        image_bleed = layout.mpcfill_bleed
        image = (
            bleed_x - image_bleed, bleed_y - image_bleed,
            layout.card_width + 2 * image_bleed, layout.card_height + 2 * image_bleed
        )

    return {
        'id': side.id,
        'name': side.name,
        'left': 100 * x / layout.page_width,
        'top': 100 * y / layout.page_height,
        'width': 100 * width / layout.page_width,
        'height': 100 * height / layout.page_height,
        'image': {
            'left': 100 * image[0] / width,
            'top': 100 * image[1] / height,
            'width': 100 * image[2] / width,
            'height': 100 * image[3] / height,
        },
        'crop_marks': {
            'left': 100 * bleed_x / width,
            'top': 100 * bleed_y / height,
            'width': 100 * layout.crop_mark_size / width,
        } if page.keep_bleed else None,
    }


def describe_pages(project: Project, options: Options) -> list[dict]:
    '''
    Describe each side of each page, in the order: page 1, back of page 1, page 2...

    Returns:
        (list[dict]): name of each page and its cards, see describe_side, with the slot of each copy. Fronts
                      also have the number of spaces that are left for more cards.
    '''
    layout = Layout.from_options(options)
    generic_back = project.generic_back if options.use_generic_card_backs else None
    cards = combine_and_sort(project.fronts, project.backs, generic_back)
    pages = []
    # Of each card, as its copies are repeated
    remaining_slots = {id(card): iter(card.slots) for card in cards}

    for number, plan in enumerate(plan_pages(cards, layout), start=1):
        page = Page(layout, plan.has_back)
        fronts = []
        backs = []

        for card in plan.cards:
            # Which copy of which card it is, as both sides of it share this
            slot = {'slot': next(remaining_slots[id(card)])}
            fronts.append(describe_side(card.front, page, *page.paste_position(page.current_col)) | slot)
            if card.back is not None:
                backs.append(describe_side(card.back, page, *page.paste_position(page.current_col_back)) | slot)
            page.move_to_next_position()

        columns, rows = layout.grid_size(with_bleed=page.keep_bleed)
        pages.append({'name': str(number), 'cards': fronts, 'spaces': columns * rows - len(fronts)})
        if plan.has_back:
            pages.append({'name': f'{number} back', 'cards': backs})

    return pages
