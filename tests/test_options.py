import contextlib
import io
import unittest

from src.cli import parse_options
from src.exceptions import InvalidOptionsException
from src.layout import Layout
from src.options import Options


class TestOptions(unittest.TestCase):
    def test_invalid_options(self):
        for options in (
            {'quality': 'best'},
            {'page_size': 'a8'},
            {'page_size': 'letter'},
            {'bleed': -1},
            {'bleed_y': float('nan')},
            {'spacing': float('inf')},
            {'always_use_bleed': True, 'never_use_bleed': True},
            {'page_size': 'a3', 'save_as_pdf': True},
        ):
            with self.subTest(options=options):
                with self.assertRaises(InvalidOptionsException):
                    Options(**options)

    def test_misspelt_option(self):
        with self.assertRaises(TypeError):
            Options(blead=1)


class TestParseOptions(unittest.TestCase):
    def test_defaults_match(self):
        self.assertEqual(parse_options([]), Options())

    def test_arguments(self):
        self.assertEqual(
            parse_options(['-q', 'max', '-bx', '1', '--page-size', 'a3', '--use-generic-card-backs']),
            Options(quality='max', bleed_x=1, page_size='a3', use_generic_card_backs=True)
        )

    def test_invalid_combination_exits_with_reason(self):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit):
            parse_options(['--page-size', 'a3', '--save-as-pdf'])
        self.assertIn('only available for A4', stderr.getvalue())


class TestLayout(unittest.TestCase):
    def test_x_and_y_override_general_value(self):
        layout = Layout.from_options(Options(quality='low', bleed=1, bleed_x=2, spacing=1, spacing_y=0))
        self.assertGreater(layout.card_bleed_x, layout.card_bleed_y)
        self.assertGreater(layout.spacing_x, 0)
        self.assertEqual(layout.spacing_y, 0)

    def test_grid_size(self):
        self.assertEqual(Layout.from_options(Options()).grid_size(with_bleed=True), (3, 3))
        self.assertEqual(Layout.from_options(Options(bleed=5)).grid_size(with_bleed=True), (2, 3))
        self.assertEqual(Layout.from_options(Options(bleed=5)).grid_size(with_bleed=False), (3, 3))

    def test_smallest_pages_fit_a_card(self):
        for page_size in ('a7', 'b7', 'c7'):
            for with_bleed in (True, False):
                with self.subTest(page_size=page_size, with_bleed=with_bleed):
                    Layout.from_options(Options(page_size=page_size)).grid_size(with_bleed)

    def test_card_too_big_for_page(self):
        with self.assertRaises(InvalidOptionsException):
            Layout.from_options(Options(page_size='a7', bleed=20)).grid_size(with_bleed=True)


if __name__ == '__main__':
    unittest.main()
