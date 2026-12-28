import math
from typing import Iterable

from PIL import Image, ImageOps
from PIL.Image import Image as PILImageType

import src.params as params
from src.card import Card
from src.exceptions import ImageException
from src.layout import Layout

'''
Gets card images ready to be placed on pages. This is the slowest part of making pages. Pillow doesn't
hold the GIL while decoding or resizing, so several cards can be prepared at once in threads.
'''


def transform_image(image: PILImageType, layout: Layout, keep_bleed: bool) -> PILImageType:
    '''
    Crop and resize an MPCFill image, which always has the same amount of bleed. The crop is defined in
    resized coordinates, so it is scaled to the original image and done as part of the resize, which is
    faster than resizing the whole image and then cropping.

    Args:
        image (PILImageType): Image of card
        layout (Layout): Sizes of the card
        keep_bleed (bool): True if the result should have bleed

    Returns:
        (PILImageType): Resized and cropped card image.
    '''
    target_size = (
        layout.card_width + 2 * layout.mpcfill_bleed,
        layout.card_height + 2 * layout.mpcfill_bleed,
    )
    crop_x = layout.card_crop_x if keep_bleed else layout.mpcfill_bleed
    crop_y = layout.card_crop_y if keep_bleed else layout.mpcfill_bleed
    left, right = crop_x, target_size[0] - crop_x
    upper, lower = crop_y, target_size[1] - crop_y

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


def normalise_custom_image(image: PILImageType) -> PILImageType:
    '''Make an image from anywhere look the way that browsers show it in the preview'''
    # Photos can be stored sideways, along with how to turn them
    image = ImageOps.exif_transpose(image)

    if image.has_transparency_data:
        background = Image.new('RGBA', image.size, 'black')
        image = Image.alpha_composite(background, image.convert('RGBA'))

    return image.convert('RGB')


def get_card_area(image_size: tuple[int, int], trim: float) -> tuple[float, float, float, float]:
    '''
    Find which part of a custom image is the card. This is always the shape of a card and in the centre,
    as large as possible while leaving trim around it.

    Args:
        image_size (tuple[int, int]): Width and height of the image
        trim (float): How much lies outside of the card on each side, in mm once printed

    Returns:
        (tuple[float, float, float, float]): left, top, width and height in pixels of the image
    '''
    card_width = params.card_width_in_mm
    card_height = params.card_width_in_mm * params.card_ratio
    pixels_per_mm = min(image_size[0] / (card_width + 2 * trim), image_size[1] / (card_height + 2 * trim))
    width = card_width * pixels_per_mm
    height = card_height * pixels_per_mm

    return (image_size[0] - width) / 2, (image_size[1] - height) / 2, width, height


def transform_custom_image(image: PILImageType, layout: Layout, trim: float, keep_bleed: bool) -> PILImageType:
    '''
    Crop and resize one of the user's own images, without changing its proportions. What is outside of
    the card is used as bleed. If that isn't enough, the edges of the image are extended.

    Args:
        image (PILImageType): Image from normalise_custom_image
        layout (Layout): Sizes of the card
        trim (float): How much lies outside of the card, see get_card_area
        keep_bleed (bool): True if the result should have bleed
    '''
    left, top, width, height = get_card_area(image.size, trim)
    bleed_x, bleed_y = (layout.card_bleed_x, layout.card_bleed_y) if keep_bleed else (0, 0)
    size = (layout.card_width + 2 * bleed_x, layout.card_height + 2 * bleed_y)

    def find_overlap(start: float, scale: float, image_length: int, length: int) -> tuple[int, int, float, float]:
        '''Which pixels of the result are inside of the image, and where in the image those are'''
        first = max(0, math.ceil(-start / scale - 0.001))
        last = min(length, math.floor((image_length - start) / scale + 0.001))
        return first, last, max(0, start + first * scale), min(image_length, start + last * scale)

    scale_x = width / layout.card_width
    scale_y = height / layout.card_height
    x0, x1, box_left, box_right = find_overlap(left - bleed_x * scale_x, scale_x, image.width, size[0])
    y0, y1, box_top, box_bottom = find_overlap(top - bleed_y * scale_y, scale_y, image.height, size[1])

    resized = image.resize(
        (x1 - x0, y1 - y0), Image.Resampling.LANCZOS, box=(box_left, box_top, box_right, box_bottom)
    )
    if resized.size == size:
        return resized

    result = Image.new('RGB', size)
    result.paste(resized, (x0, y0))

    def extend(edge: tuple[int, int, int, int], area: tuple[int, int, int, int]) -> None:
        '''Stretch the pixels in edge over area'''
        area_size = (area[2] - area[0], area[3] - area[1])
        if min(area_size) > 0:
            result.paste(result.crop(edge).resize(area_size, Image.Resampling.NEAREST), area[:2])

    # Sides first, so that the corners are filled by extending those up and down
    extend((x0, y0, x0 + 1, y1), (0, y0, x0, y1))
    extend((x1 - 1, y0, x1, y1), (x1, y0, size[0], y1))
    extend((0, y0, size[0], y0 + 1), (0, 0, size[0], y0))
    extend((0, y1 - 1, size[0], y1), (0, y1, size[0], size[1]))
    return result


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
            if card.is_custom:
                image = normalise_custom_image(image)

            for keep_bleed in bleeds:
                if card.is_custom:
                    resized = transform_custom_image(image, layout, card.trim, keep_bleed)
                else:
                    resized = transform_image(image, layout, keep_bleed)
                card.images[keep_bleed] = adjust_brightness(resized, layout.brightness_adjust)
    except OSError as e:
        raise ImageException(f'Image for {card.name} is damaged or missing: {card.image_path}') from e
