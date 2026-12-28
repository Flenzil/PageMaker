import unittest
from pathlib import Path
import src.card_maker
from src.card import Card
import tests.mock_xmls
from unittest.mock import MagicMock, patch

class TestGetCardsInfoFromXML(unittest.TestCase):
    def custom_open(self, filename):
        mock_file = MagicMock()
        mock_file.__enter__.return_value = getattr(tests.mock_xmls.MockXMLs(), str(filename))()
        return mock_file


    def test_2_fronts_1_back_generic_back(self):
        with patch('builtins.open', self.custom_open):
            fronts, backs, generic_back = src.card_maker.get_cards_info_from_xml(Path('xml_2fronts_1backs_generic_back'))

        self.assertEqual(len(fronts), 2)
        self.assertEqual(len(backs), 1)

        self.assertEqual(fronts[0].id, '1234abcd')
        self.assertEqual(fronts[1].slots, ['4'])
        self.assertEqual(backs[0].name, 'Black Lotus')
        self.assertEqual(generic_back.slots, ['-1'])


    def test_2_fronts_0_back_generic_back(self):
        with patch('builtins.open', self.custom_open):
            fronts, backs, generic_back = src.card_maker.get_cards_info_from_xml(Path('xml_2fronts_0backs_generic_back'))

        self.assertEqual(len(fronts), 2)
        self.assertEqual(len(backs), 0)

        self.assertEqual(fronts[0].id, '1234abcd')
        self.assertEqual(fronts[1].slots, ['4'])
        self.assertEqual(backs, [])
        self.assertEqual(generic_back.id, '1LrVx2978_dkj')


    def test_empty(self):
        with self.assertRaises(Exception):
            with patch('builtins.open', self.custom_open):
                fronts, backs, generic_back = src.card_maker.get_cards_info_from_xml(Path('xml_empty'))



class TestAddExtraImages(unittest.TestCase):
    def setUp(self):
        self.front = Card(copies=2, slots=['1', '2'], name='Sol Ring', id='1234abcd', has_bleed=True, image_path=Path('sol.png'))

    def add_extra_images(self, image_pairs):
        with patch('src.helpers.get_all_images_from_folder', return_value=['my_back.png']):
            with patch('src.card_maker.add_image_to_page_prompt', return_value=image_pairs):
                return src.card_maker.add_extra_images([self.front])

    def test_custom_back_on_mpcfill_front(self):
        extra_fronts, extra_backs = self.add_extra_images({'1234abcd': 'my_back.png'})

        self.assertEqual(extra_fronts, [])
        self.assertEqual(len(extra_backs), 1)
        self.assertEqual(extra_backs[0].slots, ['1', '2'])
        self.assertEqual(extra_backs[0].image_path.name, 'my_back.png')

    def test_custom_front_and_back(self):
        extra_fronts, extra_backs = self.add_extra_images({'my_front.png': 'my_back.png'})

        self.assertEqual(extra_fronts[0].image_path.name, 'my_front.png')
        self.assertEqual(extra_backs[0].image_path.name, 'my_back.png')
        self.assertEqual(extra_fronts[0].slots, extra_backs[0].slots)
        self.assertNotEqual(extra_fronts[0].id, extra_backs[0].id)

    def test_custom_back_replaces_existing_back(self):
        existing_back = Card(copies=2, slots=['1', '2'], name='Old', id='old', has_bleed=True, image_path=Path('old.png'))
        custom_back = Card(copies=2, slots=['1', '2'], name='New', id='x', has_bleed=False, image_path=Path('new.png'))

        with patch.multiple(
            'src.card_maker',
            get_cards_info_from_xml=lambda xml: ([self.front], [existing_back], existing_back),
            remove_old_images=lambda exceptions: None,
            add_extra_images=lambda cards: ([], [custom_back]),
        ), patch('src.get_images.get_card_images', return_value={}):
            cards = src.card_maker.create_cards(MagicMock(use_generic_card_backs=False), xml='unused')

        self.assertIs(cards[0].back, custom_back)


if __name__ == '__main__':
    unittest.main()
