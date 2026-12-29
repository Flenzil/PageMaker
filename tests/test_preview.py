import unittest
from pathlib import Path

from src.card import Card
from src.core import Project
from src.options import Options
from src.preview import describe_pages


def make_side(name, slots):
    return Card(copies=len(slots), slots=slots, name=name, id=name, image_path=Path(name))


class TestDescribePages(unittest.TestCase):
    def setUp(self):
        self.project = Project(
            fronts=[make_side('single', [str(i) for i in range(1, 11)]), make_side('double', ['0'])],
            backs=[make_side('back', ['0'])],
            generic_back=make_side('generic', ['-1'])
        )

    def test_pages(self):
        pages = describe_pages(self.project, Options())

        self.assertEqual([page['name'] for page in pages], ['1', '1 back', '2'])
        self.assertEqual([card['id'] for card in pages[0]['cards']], ['double'] + ['single'] * 8)
        self.assertEqual([card['id'] for card in pages[1]['cards']], ['back'])
        slots = [card['slot'] for page in (pages[0], pages[2]) for card in page['cards']]
        self.assertEqual(slots, [str(i) for i in range(11)])
        self.assertEqual(len(pages[2]['cards']), 2)
        # More cards fit on a page without bleed
        self.assertEqual((pages[0]['spaces'], pages[2]['spaces']), (0, 7))

    def test_back_is_behind_its_front(self):
        front, back = (page['cards'][0] for page in describe_pages(self.project, Options())[:2])
        self.assertAlmostEqual(front['left'], 100 - back['left'] - back['width'], delta=0.1)
        self.assertEqual(front['top'], back['top'])
        self.assertEqual((front['slot'], back['slot']), ('0', '0'))

    def test_generic_backs(self):
        pages = describe_pages(self.project, Options(use_generic_card_backs=True))
        self.assertEqual([page['name'] for page in pages], ['1', '1 back', '2', '2 back'])

    def test_image_is_cropped_to_wanted_bleed(self):
        def first_card(**options):
            return describe_pages(self.project, Options(**options))[0]['cards'][0]

        self.assertEqual(first_card()['image'], {'left': 0, 'top': 0, 'width': 100, 'height': 100})
        self.assertLess(first_card(never_use_bleed=True)['image']['left'], 0)
        self.assertGreater(first_card(bleed=5)['image']['left'], 0)
        self.assertIsNone(first_card(never_use_bleed=True)['crop_marks'])


if __name__ == '__main__':
    unittest.main()
