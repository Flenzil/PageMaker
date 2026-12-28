import argparse

import questionary

import src.params as params
from src.card import Card, CustomImage
from src.exceptions import InvalidOptionsException
from src.options import Options

'''
Command-line interface: everything that reads from or writes to the terminal.
'''

def create_parser() -> argparse.ArgumentParser:
    '''Create parser with an argument for each of the attributes of Options.'''
    parser = argparse.ArgumentParser(description="Page Maker")
    parser.add_argument("-q", "--quality", choices=list(params.card_widths), default=params.quality_default, help='Card image quality')
    parser.add_argument("-s", "--spacing", type=float, default=params.spacing_default, help='Spacing between cards in mm')
    parser.add_argument("-sx", "--spacing-x", type=float, default=None, help='Horizontal spacing between cards in mm')
    parser.add_argument("-sy", "--spacing-y", type=float, default=None, help='Vertical spacing between cards in mm')
    parser.add_argument("-b", "--bleed", type=float, default=params.bleed_default, help='Desired amount of bleed around card images')
    parser.add_argument("-bx", "--bleed-x", type=float, default=None, help='Desired amount of horizontal bleed around card images')
    parser.add_argument("-by", "--bleed-y", type=float, default=None, help='Desired amount of veritcal bleed around card images')
    parser.add_argument("-p", "--page-size", choices= params.page_size_choices, default=params.page_size_default, help='Page size e.g A4, B3, C2 etc.')
    parser.add_argument("--brightness-adjust", type=float, default=params.brightness_adjust_default, help='Optional brightness adjustment for pages')
    parser.add_argument("--use-generic-card-backs", action="store_true", default=params.card_backs_default, help='Use generic card back images')
    parser.add_argument("--always-use-bleed", action="store_true", default=params.always_bleed_default, help='Apply bleed to every card image')
    parser.add_argument("--never-use-bleed", action="store_true", default=params.no_bleed_default, help='Crop bleed from every card image')
    parser.add_argument("--save-as-pdf", action="store_true", default=params.save_as_pdf_default, help='Additionally save pages as a single .pdf')
    parser.add_argument("--collate-back-pages", action="store_true", default=params.collate_back_pages_default, help='Place back pages after its corrosponding front page')
    parser.add_argument("--crop-mark-size", type=float, default=params.crop_mark_size_default, help='Size of crop marks on cards with bleed')
    return parser


def parse_options(argv: list[str]|None = None) -> Options:
    '''
    Get options from command-line arguments. Exits with a message if they are invalid.

    Args:
        argv (list[str]|None): Arguments to use, or None for those given to the script
    '''
    parser = create_parser()
    args = vars(parser.parse_args(argv))

    try:
        options = Options(**args)
    except InvalidOptionsException as e:
        parser.error(str(e))

    bleed_is_given = options.bleed != params.bleed_default or options.bleed_x is not None or options.bleed_y is not None

    if options.never_use_bleed and bleed_is_given:
        print('WARNING: Bleed is specified but --never-use-bleed is set. Bleed value will be ignored.')

    if options.always_use_bleed and options.bleed == 0:
        print('WARNING: --always-use-bleed is set but bleed is 0. Consider using --never-use-bleed.')

    return options


def ask_custom_images(extra_images: list[str], cards: list[Card]) -> list[CustomImage]:
    '''Prompt user to assign images that don't have an id to be
    added or added as a back to another card.

    Args:
        extra_images list(str): list of images that don't have an id
        cards (list[Card]): list of Card objects

    Returns:
        (list[CustomImage]): The images, and how to use them
    '''
    # Maps the front of each card to its back, or to None for no back
    image_pairs = {}
    for image in extra_images:
        if image in image_pairs:
            #Image has been chosen as front face of a previous image
            continue

        add_to_page = questionary.select(f'Would you like to add {image} as a front face or a back face?',
                choices=['front', 'back']).unsafe_ask()

        if add_to_page == 'front':
            image_pairs[image] = None

        elif add_to_page == 'back':
            card_name_map = {card.name:card for card in cards}
            choices = []
            for card_name in card_name_map:
                if card_name not in image_pairs:
                    choices.append(card_name)

            for other_image in extra_images:
                if other_image not in image_pairs.values() and other_image != image:
                    if image_pairs.get(other_image) is None:
                        choices.append(other_image)

            front_image = questionary.select(f'Which card would you like to add {image} to the back of?',
                    choices=sorted(choices)).unsafe_ask()
            
            try:
                image_pairs[card_name_map[front_image].id] = image
            except KeyError:
                image_pairs[front_image] = image

    images = []
    for front, back in image_pairs.items():
        if front in extra_images:
            images.append(CustomImage(front))
        if back is not None:
            images.append(CustomImage(back, back_of=front))

    return images
