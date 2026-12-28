from PIL import Image, ImageDraw
from PIL.Image import Image as PILImageType
from src.card import Card, DoubleSidedCard
from pathlib import Path

import src.params as params
import src.helpers as helpers
from src.layout import Layout

class Page():
    '''A virtual page onto which the card images are placed

    This represents a single page containing cards and is used to
    manipulate the images (cropping, resizing etc.) and ensuring 
    that the cards print out to the right size. 

    Attributes:
        layout (Layout): Sizes, in pixels, of the page and the cards on it
        has_back (bool): True is this page has a back side
        keep_bleed (bool): True if the bleed on cards is not to be cropped off
    '''
    def __init__(self, layout: Layout, has_back: bool=False) -> None:
        '''Initialise the page.
            
        Args:
            layout (Layout): Sizes, in pixels, of the page and the cards on it.
            has_back (bool): True if this page has a back side.
        '''

        self.has_back = has_back
        self.layout = layout

        self.keep_bleed = layout.keeps_bleed(has_back)

        #Reset page
        self.clear_page()


    def calculate_margins(self) -> tuple[int, int]:
        '''Margins around edge of page, derived by the negative space left by other
        variables.
        '''
        margin_x = int(
            0.5
            * (
                self.layout.page_width
                - self.columns * self.layout.card_width
                - (self.columns - 1) * self.layout.spacing_x
            )
        )
        margin_x = max(params.margin_x_min, margin_x)

        margin_y = int(
            0.5
            * (
                self.layout.page_height
                - self.rows * self.layout.card_height
                - (self.rows - 1) * self.layout.spacing_y
            )
        )
        margin_y = max(params.margin_y_min, margin_y)

        return margin_x, margin_y


    def clear_page(self) -> None:
        '''Create empty page and reset associated variables'''
        self.page = None
        self.back = None
        self.is_empty = True
        self.is_full = False
        self.columns, self.rows = self.layout.grid_size(with_bleed=self.keep_bleed)
        self.margin_x, self.margin_y = self.calculate_margins()
        self.current_row = 0
        self.current_col = 0
        self.current_col_back = self.columns - self.current_col - 1



    def add_crop_marks(self, page: PILImageType, x: int, y: int) -> None:
        '''Add visual crop marks to guide cutting when bleed is present.
        
        Draws small squares at each corner of the card using a black border
        with a white interior, ensuring visibility on any background.

        Args:
            x (int): x pixel position of top left corner of card
            y (int): y pixel position of top left corner of card
        '''

        x_b = x + self.layout.card_bleed_x
        y_b = y + self.layout.card_bleed_y
        crop_marks = [
            (x_b, y_b),
            (x_b + self.layout.card_width, y_b),
            (x_b, y_b + self.layout.card_height),
            (x_b + self.layout.card_width, y_b + self.layout.card_height),
        ]

        crop_mark_size = max(2, self.layout.crop_mark_size)
        outline_width = max(2, self.layout.crop_mark_size // 4)

        draw = ImageDraw.Draw(page)
        ch = crop_mark_size // 2

        for cx, cy in crop_marks:
            box_corners = [cx - ch, cy - ch, cx + ch, cy + ch]
            draw.rectangle(
                box_corners,
                fill='white',
                outline='black',
                width=outline_width
            )

    def adjust_brightness(self, image: PILImageType) -> PILImageType:
        '''Adjust brightness of card image'''
        if self.layout.brightness_adjust == 1:
            return image

        #Define look-up table
        lut = [min(255, int(i * self.layout.brightness_adjust)) for i in range(256)] * 3
        image = image.point(lut)

        return image


    def paste_position(self, current_col: int) -> tuple[int, int]:
        '''Finds the x and y pixel position on the page to paste the card

        Args:
            current_col (int): Current column on page; different for front and back

        Returns:
            (int): x pixel position to which to paste card image
            (int): y pixel position to which to paste card image
        '''
        if self.keep_bleed:
            x = (
                self.margin_x
                - self.columns * self.layout.card_bleed_x
                + current_col
                * (self.layout.card_width + 2 * self.layout.card_bleed_x + self.layout.spacing_x)
            )
            y = (
                self.margin_y
                - self.rows * self.layout.card_bleed_y
                + self.current_row
                * (self.layout.card_height + 2 * self.layout.card_bleed_y + self.layout.spacing_y)
            )
        else:
            x = self.margin_x + current_col * (self.layout.card_width + self.layout.spacing_x)
            y = self.margin_y + self.current_row * (self.layout.card_height + self.layout.spacing_y)

        return x, y


    def paste_image(self, card: Card, page: PILImageType, x_pos: int, y_pos: int) -> None:
        '''Paste card image to page

        Args:
            card (Card): Front or back side of card, with its images prepared
            page (PILImageType): Page image
            x_pos (int): top-right x pixel position to which to paste card image on page
            y_pos (int): top-right y pixel position to which to paste card image on page
        '''
        #Place card image onto page
        page.paste(card.images[self.keep_bleed], (x_pos, y_pos))

        self.is_empty = False
        if self.keep_bleed:
            self.add_crop_marks(page, x_pos, y_pos)


    def update_position_on_page(self) -> tuple[int, int, int]:
        '''Calculate in which row and column next image should placed'''
        current_col = self.current_col + 1
        current_row = self.current_row

        if current_col >= self.columns:
            current_col = 0
            current_row += 1

        current_col_back = self.columns - current_col - 1

        return current_col, current_row, current_col_back


    def add_image_to_page(self, card: DoubleSidedCard) -> None:
        '''Paste a card image onto the page at the correct size.

        Args:
            card (DoubleSidedCard): Object containing data for card front and back side
        '''
        if self.page is None:
            self.page = Image.new(
                mode='RGB',
                size=(self.layout.page_width, self.layout.page_height),
                color=(255,255,255)
            )
        if self.has_back and self.back is None:
            self.back = Image.new(
                mode='RGB',
                size=(self.layout.page_width, self.layout.page_height),
                color=(255,255,255) 
            )

        #x and y are the pixel positions on the page which define where the
        #top left corner of the image will be placed.
        x, y = self.paste_position(current_col=self.current_col)
        self.paste_image(card.front, page=self.page, x_pos=x, y_pos=y)

        if self.back is not None and card.back is not None:
            x, y = self.paste_position(current_col=self.current_col_back)
            self.paste_image(card.back, page=self.back, x_pos=x, y_pos=y)

        self.current_col, self.current_row, self.current_col_back = self.update_position_on_page()

        if self.current_row >= self.rows:
            self.is_full = True


    def save_page(self, filename: Path) -> list[Path]:
        '''Save page, and its back side if it has one, then clear the image data to save memory. Returns saved files.'''
        saved = [filename]
        dpi = helpers.get_dpi(self.layout.card_width)

        if self.page is not None:
            self.page = self.adjust_brightness(self.page)

            self.page.save(
                filename,
                quality=params.jpeg_quality,
                dpi=(dpi, dpi),
                subsampling=0,
                optimize=False,
                progressive=False
            )
            self.page.close()
        else:
            raise Exception("Page image is blank!")

        if self.has_back:
            if self.back is not None:
                self.back = self.adjust_brightness(self.back)

                back_filename = filename.with_name(f'{filename.stem}_back{filename.suffix}')
                saved.append(back_filename)

                self.back.save(
                    back_filename,
                    quality=params.jpeg_quality,
                    dpi=(dpi, dpi),
                    subsampling=0,
                    optimize=False,
                    progressive=False
                )
                self.back.close()
            else: 
                raise Exception("Page back image is blank!")

        return saved
