import unittest

from PIL import Image, ImageDraw

from src.card_images import get_card_area, normalise_custom_image, transform_custom_image, transform_image
from src.layout import Layout
from src.options import Options


def make_layout(**options):
    return Layout.from_options(Options(quality='low', **options))


class TestTransformImage(unittest.TestCase):
    def test_size(self):
        image = Image.new('RGB', (900, 1250), 'red')

        for bleed in (0, 1, 3.175, 5):
            layout = make_layout(bleed=bleed)
            for transform in (transform_image, lambda *args: transform_custom_image(*args[:2], 0, args[2])):
                with self.subTest(bleed=bleed):
                    self.assertEqual(transform(image, layout, False).size, (layout.card_width, layout.card_height))
                    self.assertEqual(
                        transform(image, layout, True).size,
                        (layout.card_width + 2 * layout.card_bleed_x, layout.card_height + 2 * layout.card_bleed_y)
                    )

    def test_bleed_missing_from_image_is_black(self):
        result = transform_image(Image.new('RGB', (900, 1250), 'red'), make_layout(bleed=5), keep_bleed=True)

        self.assertEqual(result.getpixel((0, 0)), (0, 0, 0))
        self.assertEqual(result.getpixel((result.width // 2, result.height // 2)), (255, 0, 0))

    def test_downscaling_blends_fine_detail(self):
        # One pixel wide black and white stripes should average to grey
        stripes = Image.new('L', (3000, 4190))
        stripes.putdata([255 * (x % 2) for _ in range(4190) for x in range(3000)])

        result = transform_image(stripes, make_layout(), keep_bleed=False)

        r, _, _ = result.getpixel((result.width // 2, result.height // 2))
        self.assertAlmostEqual(r, 127, delta=20)


class TestCustomImages(unittest.TestCase):
    def test_card_area_has_the_shape_of_a_card(self):
        for size in ((745, 1040), (1000, 1000), (3000, 500), (100, 2000)):
            for trim in (0, 3.175, 12):
                with self.subTest(size=size, trim=trim):
                    left, top, width, height = get_card_area(size, trim)
                    self.assertAlmostEqual(height / width, 1.3968, places=3)
                    self.assertGreaterEqual(min(left, top), 0)
                    self.assertAlmostEqual(2 * left + width, size[0])
                    self.assertAlmostEqual(2 * top + height, size[1])

    def test_card_area_leaves_out_trim(self):
        # 10 pixels per mm, with 5mm on each side
        left, top, width, _ = get_card_area((730, 980), 5)
        self.assertAlmostEqual(left, 50, delta=1)
        self.assertAlmostEqual(top, 50, delta=1)
        self.assertAlmostEqual(width, 630, delta=1)

    def test_proportions_are_kept(self):
        # A circle in the middle of a wide image
        image = Image.new('RGB', (2000, 1000), 'white')
        ImageDraw.Draw(image).ellipse((800, 300, 1200, 700), fill='black')

        result = transform_custom_image(image, make_layout(), 0, keep_bleed=False).convert('L')
        left, top, right, bottom = result.point(lambda value: 255 * (value < 128)).getbbox()

        self.assertAlmostEqual(right - left, bottom - top, delta=2)

    def test_artwork_outside_of_card_is_used_as_bleed(self):
        layout = make_layout()
        image = Image.new('RGB', (816, 1110), 'red')
        margin = 816 * 3.175 / 69.35
        ImageDraw.Draw(image).rectangle((margin, margin, 816 - margin, 1110 - margin), fill='blue')

        with_bleed = transform_custom_image(image, layout, 3.175, keep_bleed=True)
        without_bleed = transform_custom_image(image, layout, 3.175, keep_bleed=False)

        self.assertEqual(with_bleed.getpixel((5, 500)), (255, 0, 0))
        self.assertEqual(with_bleed.getpixel((layout.card_bleed_x + 5, 500)), (0, 0, 255))
        self.assertEqual(without_bleed.getpixel((5, 500)), (0, 0, 255))

    def test_edges_are_extended_when_there_is_not_enough_bleed(self):
        layout = make_layout()
        image = Image.new('RGB', (630, 880), 'white')
        draw = ImageDraw.Draw(image)
        for box, colour in (
            ((0, 0, 314, 439), 'red'), ((315, 0, 629, 439), 'lime'),
            ((0, 440, 314, 879), 'blue'), ((315, 440, 629, 879), 'yellow')
        ):
            draw.rectangle(box, fill=colour)

        result = transform_custom_image(image, layout, 0, keep_bleed=True)
        right, bottom = result.width - 1, result.height - 1

        self.assertEqual(result.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(result.getpixel((right, 0)), (0, 255, 0))
        self.assertEqual(result.getpixel((0, bottom)), (0, 0, 255))
        self.assertEqual(result.getpixel((right, bottom)), (255, 255, 0))
        self.assertEqual(result.getpixel((right // 4, 0)), (255, 0, 0))

    def test_extreme_images(self):
        for size in ((1, 1), (5, 3000), (3000, 5)):
            with self.subTest(size=size):
                transform_custom_image(Image.new('RGB', size), make_layout(bleed=5), 20, keep_bleed=True)

    def test_sideways_photos_are_turned(self):
        image = Image.new('RGB', (200, 100))
        image.getexif()[0x0112] = 6
        self.assertEqual(normalise_custom_image(image).size, (100, 200))

    def test_transparency_is_black(self):
        image = Image.new('RGBA', (10, 10), (255, 255, 255, 0))
        self.assertEqual(normalise_custom_image(image).getpixel((0, 0)), (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
