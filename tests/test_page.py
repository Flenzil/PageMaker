import unittest

from PIL import Image

from src.layout import Layout
from src.options import Options
from src.page import Page


class TestTransformImage(unittest.TestCase):
    def make_page(self, **options):
        return Page(Layout.from_options(Options(quality='low', **options)))

    def test_size_for_each_bleed_combination(self):
        image = Image.new('RGB', (900, 1250), 'red')

        for options in ({'never_use_bleed': True}, {'always_use_bleed': True}, {'always_use_bleed': True, 'bleed': 5}):
            for has_bleed in (True, False):
                with self.subTest(options=options, has_bleed=has_bleed):
                    page = self.make_page(**options)
                    layout = page.layout
                    bleed_x, bleed_y = (layout.card_bleed_x, layout.card_bleed_y) if page.keep_bleed else (0, 0)

                    result = page.transform_image(image, has_bleed)

                    self.assertEqual(result.size, (layout.card_width + 2 * bleed_x, layout.card_height + 2 * bleed_y))

    def test_bleed_missing_from_image_is_black(self):
        page = self.make_page(always_use_bleed=True)

        result = page.transform_image(Image.new('RGB', (900, 1250), 'red'), has_bleed=False)

        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(result.getpixel((page.layout.card_bleed_x, page.layout.card_bleed_y)), (255, 0, 0))

    def test_downscaling_blends_fine_detail(self):
        # One pixel wide black and white stripes should average to grey
        stripes = Image.new('L', (3000, 4190))
        stripes.putdata([255 * (x % 2) for _ in range(4190) for x in range(3000)])

        result = self.make_page(never_use_bleed=True).transform_image(stripes, has_bleed=False)

        r, _, _ = result.getpixel((result.width // 2, result.height // 2))
        self.assertAlmostEqual(r, 127, delta=20)


if __name__ == '__main__':
    unittest.main()
