from src.card import Card
from src.card_maker import combine_and_sort
from src.core import Project
from src.layout import Layout
from src.options import Options
from src.page import Page
from src.page_maker import plan_pages

'''
Describes where cards end up on the pages without needing their images, to preview the pages. Uses the
same calculations as making the pages does, so that both always match.
'''


def describe_side(side: Card, page: Page, x: int, y: int) -> dict:
    '''Position of one side of a card, and of its image within that, in percentages'''
    layout = page.layout
    bleed_x, bleed_y = (layout.card_bleed_x, layout.card_bleed_y) if page.keep_bleed else (0, 0)
    width = layout.card_width + 2 * bleed_x
    height = layout.card_height + 2 * bleed_y
    # Bleed that the image itself has. The part that isn't wanted is cropped, by being outside of the card
    image_bleed = layout.mpcfill_bleed if side.has_bleed else 0

    return {
        'id': side.id,
        'name': side.name,
        'left': 100 * x / layout.page_width,
        'top': 100 * y / layout.page_height,
        'width': 100 * width / layout.page_width,
        'height': 100 * height / layout.page_height,
        'image': {
            'left': 100 * (bleed_x - image_bleed) / width,
            'top': 100 * (bleed_y - image_bleed) / height,
            'width': 100 * (layout.card_width + 2 * image_bleed) / width,
            'height': 100 * (layout.card_height + 2 * image_bleed) / height,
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
        (list[dict]): name of each page and its cards, see describe_side
    '''
    layout = Layout.from_options(options)
    generic_back = project.generic_back if options.use_generic_card_backs else None
    cards = combine_and_sort(project.fronts, project.backs, generic_back)
    pages = []

    for number, plan in enumerate(plan_pages(cards, layout), start=1):
        page = Page(layout, plan.has_back)
        fronts = []
        backs = []

        for card in plan.cards:
            fronts.append(describe_side(card.front, page, *page.paste_position(page.current_col)))
            if card.back is not None:
                backs.append(describe_side(card.back, page, *page.paste_position(page.current_col_back)))
            page.move_to_next_position()

        pages.append({'name': str(number), 'cards': fronts})
        if plan.has_back:
            pages.append({'name': f'{number} back', 'cards': backs})

    return pages
