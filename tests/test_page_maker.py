import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import src.page_maker as page_maker
import src.params as params
from src.card import Card
from src.cli_args_manager import CLIArgsManager


def make_card(name, colour):
    card = Card(copies=1, slots=['1'], name=name, id=name, has_bleed=True, image_path=Path(name))
    card.set_image(Image.new('RGB', (300, 420), colour))
    return card


class TestPageMaker(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.page_path = Path(temp_dir.name)

        patcher = patch.object(params, 'PAGE_PATH', self.page_path)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.args = CLIArgsManager(['--quality', 'low']).get_cli_args()

    def test_back_shared_by_two_fronts_is_printed_on_both(self):
        back = make_card('back', 'blue')
        cards = [make_card('a', 'red') // back, make_card('b', 'green') // back]

        page_maker.page_maker(self.args, cards)

        with Image.open(self.page_path / '1_back.jpg') as page:
            width, height = page.size
            # Backs are mirrored, so the first two cards are in the last two columns
            for column in (1, 2):
                r, g, b = page.getpixel((int(width * (column + 0.5) / 3), height // 6))
                self.assertLess(r, 50)
                self.assertLess(g, 50)
                self.assertGreater(b, 200)

        self.assertIsNone(back.image)

    def test_saved_page_has_real_world_size(self):
        page_maker.page_maker(self.args, [make_card('a', 'red') // None])

        with Image.open(self.page_path / '1.jpg') as page:
            dpi, _ = page.info['dpi']
            self.assertAlmostEqual(page.width / dpi * 25.4, 210, delta=0.5)

    def test_failed_save_raises_instead_of_hanging(self):
        async def failing_save(page, name):
            raise OSError('disk full')

        # Enough pages to exhaust both the savers and the pages allowed in memory
        card = make_card('a', 'red')
        card.copies = 60

        async def run():
            await asyncio.wait_for(page_maker.create_pages(self.args, [card // None]), timeout=30)

        with patch.object(page_maker, 'save_pages', failing_save):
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
