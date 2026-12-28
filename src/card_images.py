from typing import Iterable

from PIL import Image
from PIL.Image import Image as PILImageType

import src.params as params
from src.card import Card
from src.exceptions import ImageException
from src.layout import Layout

'''
Gets card images ready to be placed on pages. This is the slowest part of making pages. Pillow doesn't
hold the GIL while decoding or resizing, so several cards can be prepared at once in threads.
'''


def transform_image(image: PILImageType, layout: Layout, has_bleed: bool, keep_bleed: bool) -> PILImageType:
    '''
    Crop and resize image. The crop is defined in resized coordinates, so it is scaled
    to the original image and done as part of the resize, which is faster than resizing
    the whole image and then cropping.

    Args:
        image (PILImageType): Image of card
        layout (Layout): Sizes of the card
        has_bleed (bool): True if the card image has bleed around the card
        keep_bleed (bool): True if the result should have bleed

    Returns:
        (PILImageType): Resized and cropped card image.
    '''
    if has_bleed:
        target_size = (
                layout.card_width + 2 * layout.mpcfill_bleed,
                layout.card_height + 2 * layout.mpcfill_bleed,
            )
    else:
        target_size = (layout.card_width, layout.card_height)

    if keep_bleed and has_bleed:
        left = layout.card_crop_x
        right = layout.card_width + 2 * layout.mpcfill_bleed - layout.card_crop_x
        upper = layout.card_crop_y
        lower = layout.card_height + 2 * layout.mpcfill_bleed - layout.card_crop_y
    elif keep_bleed and not has_bleed:
        left = -layout.card_bleed_x
        right = layout.card_width + layout.card_bleed_x
        upper = -layout.card_bleed_y
        lower = layout.card_height + layout.card_bleed_y
    elif not keep_bleed and has_bleed:
        left = layout.mpcfill_bleed
        right = layout.card_width + layout.mpcfill_bleed
        upper = layout.mpcfill_bleed
        lower = layout.card_height + layout.mpcfill_bleed
    else:
        left = 0
        right = layout.card_width
        upper = 0
        lower = layout.card_height

    if image.mode != 'RGB':
        image = image.convert('RGB')

    # The crop can extend past the image when more bleed is wanted than the image
    # has. Only resize the part inside the image and leave the rest black.
    inner_left = max(left, 0)
    inner_upper = max(upper, 0)
    inner_right = min(right, target_size[0])
    inner_lower = min(lower, target_size[1])

    # Scale cropping to original image coords
    w_orig, h_orig = image.size
    scale_x = w_orig / target_size[0]
    scale_y = h_orig / target_size[1]

    crop_box = (
        inner_left * scale_x,
        inner_upper * scale_y,
        min(inner_right * scale_x, w_orig),
        min(inner_lower * scale_y, h_orig)
    )

    resized = image.resize(
        size=(inner_right - inner_left, inner_lower - inner_upper),
        resample=Image.Resampling.LANCZOS,
        box=crop_box
    )

    size = (right - left, lower - upper)
    if resized.size == size:
        return resized

    padded = Image.new(mode='RGB', size=size)
    padded.paste(resized, (inner_left - left, inner_upper - upper))
    return padded


def adjust_brightness(image: PILImageType, brightness: float) -> PILImageType:
    '''Multiply the brightness of an RGB image'''
    if brightness == 1:
        return image

    # Define look-up table
    return image.point([min(255, int(i * brightness)) for i in range(256)] * 3)


def prepare_card(card: Card, layout: Layout, bleeds: Iterable[bool]) -> None:
    '''
    Load the image of a card and set card.images to versions of it that are ready to place on a page.

    Args:
        card (Card): One side of a card
        layout (Layout): Sizes of the card
        bleeds (Iterable[bool]): Versions to make: with bleed (True) and/or without (False)
    '''
    try:
        with Image.open(card.image_path) as image:
            for keep_bleed in bleeds:
                resized = transform_image(image, layout, card.has_bleed, keep_bleed)
                card.images[keep_bleed] = adjust_brightness(resized, layout.brightness_adjust)
    except OSError as e:
        raise ImageException(f'Image for {card.name} is damaged or missing: {card.image_path}') from e
