import unittest

from PIL import Image

from src.cli_args_manager import CLIArgsManager
from src.page import Page


class TestTransformImage(unittest.TestCase):
    def make_page(self, *argv):
        return Page(CLIArgsManager(['--quality', 'low', *argv]).get_cli_args())

    def test_size_for_each_bleed_combination(self):
        image = Image.new('RGB', (900, 1250), 'red')

        for bleed_args in (['--never-use-bleed'], ['--always-use-bleed'], ['--always-use-bleed', '--bleed', '5']):
            for has_bleed in (True, False):
                with self.subTest(bleed_args=bleed_args, has_bleed=has_bleed):
                    page = self.make_page(*bleed_args)
                    args = page.args
                    bleed_x, bleed_y = (args.card_bleed_x, args.card_bleed_y) if page.keep_bleed else (0, 0)

                    result = page.transform_image(image, has_bleed)

                    self.assertEqual(result.size, (args.card_width + 2 * bleed_x, args.card_height + 2 * bleed_y))

    def test_bleed_missing_from_image_is_black(self):
        page = self.make_page('--always-use-bleed')

        result = page.transform_image(Image.new('RGB', (900, 1250), 'red'), has_bleed=False)

        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(result.getpixel((page.args.card_bleed_x, page.args.card_bleed_y)), (255, 0, 0))

    def test_downscaling_blends_fine_detail(self):
        # One pixel wide black and white stripes should average to grey
        stripes = Image.new('L', (3000, 4190))
        stripes.putdata([255 * (x % 2) for _ in range(4190) for x in range(3000)])

        result = self.make_page('--never-use-bleed').transform_image(stripes, has_bleed=False)

        r, _, _ = result.getpixel((result.width // 2, result.height // 2))
        self.assertAlmostEqual(r, 127, delta=20)


if __name__ == '__main__':
    unittest.main()
