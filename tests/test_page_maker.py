import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import src.card_images as card_images
import src.page_maker as page_maker
import src.params as params
from src.card import Card
from src.layout import Layout
from src.options import Options


class TestPageMaker(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.page_path = Path(temp_dir.name) / 'pages'
        self.image_path = Path(temp_dir.name) / 'images'
        self.image_path.mkdir()

        self.options = Options(quality='low')

    def make_pages(self, cards, options=None):
        return page_maker.make_pages(options or self.options, cards, self.page_path)

    def make_card(self, name, colour):
        image_path = self.image_path / f'{name}.png'
        Image.new('RGB', (300, 420), colour).save(image_path)
        return Card(copies=1, slots=['1'], name=name, id=name, has_bleed=True, image_path=image_path)

    def test_only_needed_images_are_in_memory(self):
        cards = [self.make_card(str(i), 'red') // None for i in range(30)]
        most_loaded = 0
        add_image_to_page = page_maker.Page.add_image_to_page

        def add_and_count(page, card):
            nonlocal most_loaded
            most_loaded = max(most_loaded, sum(len(c.front.images) for c in cards))
            add_image_to_page(page, card)

        with patch.object(page_maker.Page, 'add_image_to_page', add_and_count):
            self.make_pages(cards)

        # Those waiting, and the one being placed
        self.assertLessEqual(most_loaded, params.max_prepared_cards + 1)
        self.assertEqual(sum(len(card.front.images) for card in cards), 0)

    def test_copies_are_only_resized_once_per_page_type(self):
        double_sided = self.make_card('a', 'red') // self.make_card('back', 'blue')
        # Shares the first page, which has bleed, before continuing on pages without bleed
        single_sided = self.make_card('b', 'green') // None
        single_sided.copies = 20

        with patch('src.card_images.transform_image', side_effect=card_images.transform_image) as transform:
            self.make_pages([double_sided, single_sided])

        self.assertEqual(transform.call_count, 4)
        self.assertEqual(single_sided.front.images, {})

        for name in ('1', '2', '3'):
            with Image.open(self.page_path / f'{name}.jpg') as page:
                r, g, b = page.getpixel((page.width // 2, page.height // 6))
                self.assertLess(r, 50)
                self.assertGreater(g, 90)

    def test_damaged_image_names_the_file(self):
        card = self.make_card('a', 'red')
        card.image_path.write_bytes(card.image_path.read_bytes()[:60])

        with self.assertRaisesRegex(Exception, 'a.png'):
            self.make_pages([card // None])

    def test_back_shared_by_two_fronts_is_printed_on_both(self):
        back = self.make_card('back', 'blue')
        cards = [self.make_card('a', 'red') // back, self.make_card('b', 'green') // back]

        self.make_pages(cards)

        with Image.open(self.page_path / '1_back.jpg') as page:
            width, height = page.size
            # Backs are mirrored, so the first two cards are in the last two columns
            for column in (1, 2):
                r, g, b = page.getpixel((int(width * (column + 0.5) / 3), height // 6))
                self.assertLess(r, 50)
                self.assertLess(g, 50)
                self.assertGreater(b, 200)

        self.assertEqual(back.images, {})

    def test_saved_page_has_real_world_size(self):
        self.make_pages([self.make_card('a', 'red') // None])

        with Image.open(self.page_path / '1.jpg') as page:
            dpi, _ = page.info['dpi']
            self.assertAlmostEqual(page.width / dpi * 25.4, 210, delta=0.5)

    def test_pdf_page_is_a4(self):
        options = Options(quality='low', save_as_pdf=True)
        with patch.object(page_maker, 'save_pages_as_pdf') as save_pages_as_pdf:
            self.make_pages([self.make_card('a', 'red') // None], options)

        self.assertEqual(save_pages_as_pdf.call_args.kwargs, {'width': 210, 'height': 297})

    def test_no_blank_back_pages_without_bleed(self):
        # This much bleed only leaves room for 6 cards per page, if it were used
        options = Options(quality='low', bleed=5, never_use_bleed=True)
        cards = [self.make_card('a', 'red') // self.make_card('b', 'blue'), self.make_card('c', 'green') // None]
        cards[0].copies = 9
        cards[1].copies = 9

        self.make_pages(cards, options)

        self.assertEqual(sorted(path.name for path in self.page_path.iterdir()), ['1.jpg', '1_back.jpg', '2.jpg'])

    def test_brightness_only_affects_cards(self):
        self.make_pages([self.make_card('a', 'white') // None], Options(quality='low', brightness_adjust=0.5))

        with Image.open(self.page_path / '1.jpg') as page:
            self.assertAlmostEqual(page.getpixel((page.width // 6, page.height // 6))[0], 127, delta=3)
            self.assertEqual(page.getpixel((page.width - 5, page.height - 5)), (255, 255, 255))

    def test_failed_save_raises_instead_of_hanging(self):
        async def failing_save(page, path):
            raise OSError('disk full')

        # Enough pages to exhaust both the savers and the pages allowed in memory
        card = self.make_card('a', 'red')
        card.copies = 60

        async def run():
            await asyncio.wait_for(page_maker.create_pages(Layout.from_options(self.options), [card // None], self.page_path), timeout=30)

        with patch.object(page_maker, 'save_page', failing_save):
            with self.assertRaisesRegex(OSError, 'disk full'):
                asyncio.run(run())


class TestPageOrder(unittest.TestCase):
    pages = [Path(f'{name}.jpg') for name in ('10_back', '2_back', '10', '1_back', '2', '1')]

    def sorted_names(self, key):
        return [page.stem for page in sorted(self.pages, key=key)]

    def test_collated(self):
        self.assertEqual(
            self.sorted_names(page_maker.sort_pages_numerically),
            ['1', '1_back', '2', '2_back', '10', '10_back']
        )

    def test_backs_at_end(self):
        self.assertEqual(
            self.sorted_names(page_maker.place_backs_at_end),
            ['1', '2', '10', '1_back', '2_back', '10_back']
        )


if __name__ == '__main__':
    unittest.main()
