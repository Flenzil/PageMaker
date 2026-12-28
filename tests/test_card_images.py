import unittest

from PIL import Image

from src.card_images import transform_image
from src.layout import Layout
from src.options import Options


class TestTransformImage(unittest.TestCase):
    def make_layout(self, **options):
        return Layout.from_options(Options(quality='low', **options))

    def test_size_for_each_bleed_combination(self):
        image = Image.new('RGB', (900, 1250), 'red')

        for options in ({'never_use_bleed': True}, {'always_use_bleed': True}, {'always_use_bleed': True, 'bleed': 5}):
            for has_bleed in (True, False):
                with self.subTest(options=options, has_bleed=has_bleed):
                    layout = self.make_layout(**options)
                    keep_bleed = layout.keeps_bleed(has_back=False)
                    bleed_x, bleed_y = (layout.card_bleed_x, layout.card_bleed_y) if keep_bleed else (0, 0)

                    result = transform_image(image, layout, has_bleed, keep_bleed)

                    self.assertEqual(result.size, (layout.card_width + 2 * bleed_x, layout.card_height + 2 * bleed_y))

    def test_bleed_missing_from_image_is_black(self):
        layout = self.make_layout(always_use_bleed=True)

        result = transform_image(Image.new('RGB', (900, 1250), 'red'), layout, has_bleed=False, keep_bleed=True)

        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(result.getpixel((layout.card_bleed_x, layout.card_bleed_y)), (255, 0, 0))

    def test_downscaling_blends_fine_detail(self):
        # One pixel wide black and white stripes should average to grey
        stripes = Image.new('L', (3000, 4190))
        stripes.putdata([255 * (x % 2) for _ in range(4190) for x in range(3000)])

        result = transform_image(stripes, self.make_layout(), has_bleed=False, keep_bleed=False)

        r, _, _ = result.getpixel((result.width // 2, result.height // 2))
        self.assertAlmostEqual(r, 127, delta=20)


if __name__ == '__main__':
    unittest.main()
