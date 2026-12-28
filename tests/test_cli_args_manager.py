import unittest

from src.cli_args_manager import CLIArgsManager
from src.page import Page


class TestPageSize(unittest.TestCase):
    def test_smallest_pages_fit_a_card(self):
        for page_size in ('a7', 'b7', 'c7'):
            for bleed in ('--never-use-bleed', '--always-use-bleed'):
                with self.subTest(page_size=page_size, bleed=bleed):
                    args = CLIArgsManager(['--quality', 'low', '--page-size', page_size, bleed]).get_cli_args()
                    page = Page(args)
                    self.assertGreaterEqual(page.columns * page.rows, 1)


if __name__ == '__main__':
    unittest.main()
