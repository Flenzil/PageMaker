import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import src.params as params
from src.card import CustomImage
from src.core import build_pages, read_project
from src.exceptions import ImageException
from src.options import Options


def card_xml(id, slots):
    return f'<card><id>{id}</id><slots>{slots}</slots><name>{id}.png</name><query>{id}</query></card>'


XML = (
    f"<order><fronts>{card_xml('red', '0')}{card_xml('green', '1')}</fronts>"
    f"<backs>{card_xml('blue', '0')}</backs><cardback>generic</cardback></order>"
)


class TestBuildPages(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        self.custom_dir = self.root / 'my images'
        self.image_path = self.root / 'images'
        self.custom_dir.mkdir()
        self.image_path.mkdir()

        patcher = patch.object(params, 'IMAGE_PATH', self.image_path)
        patcher.start()
        self.addCleanup(patcher.stop)

        for colour in ('red', 'green', 'blue'):
            self.save_image(self.image_path / f'{colour} ({colour}).png', colour)

    def save_image(self, path, colour):
        Image.new('RGB', (300, 420), colour).save(path)

    def build(self, output='pages', options=Options(quality='low'), **kwargs):
        return build_pages(read_project(io.StringIO(XML)), options, self.root / output, **kwargs)

    def test_returns_pages_in_order(self):
        # The generic back isn't in the image folder, so this also checks that it isn't needed
        pages = self.build(options=Options(quality='low', save_as_pdf=True))

        self.assertEqual([page.name for page in pages], ['1.jpg', '1_back.jpg', 'cards.pdf'])
        self.assertTrue(all(page.parent == self.root / 'pages' and page.exists() for page in pages))

    def test_custom_images(self):
        self.save_image(self.custom_dir / 'back.png', 'yellow')
        pages = self.build(custom_images=[CustomImage('back.png', back_of='red')], custom_image_dir=self.custom_dir)

        with Image.open(pages[1]) as page:
            r, g, b = page.getpixel((int(page.width * 2.5 / 3), page.height // 6))
        self.assertGreater(r, 200)
        self.assertGreater(g, 200)
        self.assertLess(b, 50)

    def test_custom_front_keeps_back(self):
        self.save_image(self.custom_dir / 'front.png', 'yellow')
        # Not needed, as its only copy is replaced
        (self.image_path / 'red (red).png').unlink()
        pages = self.build(custom_images=[CustomImage('front.png', front_of='blue')], custom_image_dir=self.custom_dir)

        # The back is on the other side of the page
        for path, x, colour in ((pages[0], 0.5, (255, 255, 0)), (pages[1], 2.5, (0, 0, 255))):
            with Image.open(path) as page:
                pixel = page.getpixel((int(page.width * x / 3), page.height // 6))
            for actual, expected in zip(pixel, colour):
                self.assertAlmostEqual(actual, expected, delta=50)

    def test_progress(self):
        progress = []
        self.build(on_progress=lambda *args: progress.append(args))
        self.assertEqual(progress, [('images', 1, 3), ('images', 2, 3), ('images', 3, 3), ('pages', 1, 1)])

    def test_images_of_other_projects_are_kept(self):
        other = self.image_path / 'other (other).png'
        self.save_image(other, 'white')
        self.build()
        self.assertTrue(other.exists())

    def test_missing_custom_image(self):
        with self.assertRaisesRegex(ImageException, 'nothing.png'):
            self.build(custom_images=[CustomImage('nothing.png')], custom_image_dir=self.custom_dir)

    def test_builds_at_the_same_time(self):
        results = {}

        def run(name):
            results[name] = self.build(output=name)

        threads = [threading.Thread(target=run, args=(str(i),)) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        expected = [page.read_bytes() for page in self.build()]
        for i in range(4):
            self.assertEqual([page.read_bytes() for page in results[str(i)]], expected)


if __name__ == '__main__':
    unittest.main()
