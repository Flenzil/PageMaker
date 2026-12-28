import unittest
from pathlib import Path
import src.card_maker
from src.card import Card
from src.exceptions import InvalidProjectException
from tests.mock_xmls import MockXMLs
from unittest.mock import MagicMock, patch

class TestGetCardsInfoFromXML(unittest.TestCase):
    def test_2_fronts_1_back_generic_back(self):
        fronts, backs, generic_back = src.card_maker.get_cards_info_from_xml(MockXMLs().xml_2fronts_1backs_generic_back())

        self.assertEqual(len(fronts), 2)
        self.assertEqual(len(backs), 1)

        self.assertEqual(fronts[0].id, '1234abcd')
        self.assertEqual(fronts[1].slots, ['4'])
        self.assertEqual(backs[0].name, 'Black Lotus')
        self.assertEqual(generic_back.slots, ['-1'])


    def test_2_fronts_0_back_generic_back(self):
        fronts, backs, generic_back = src.card_maker.get_cards_info_from_xml(MockXMLs().xml_2fronts_0backs_generic_back())

        self.assertEqual(len(fronts), 2)
        self.assertEqual(len(backs), 0)

        self.assertEqual(fronts[0].id, '1234abcd')
        self.assertEqual(fronts[1].slots, ['4'])
        self.assertEqual(backs, [])
        self.assertEqual(generic_back.id, '1LrVx2978_dkj')


    def test_empty(self):
        with self.assertRaisesRegex(InvalidProjectException, 'XML file is empty'):
            src.card_maker.get_cards_info_from_xml(MockXMLs().xml_empty())



class TestCreateCustomCards(unittest.TestCase):
    def setUp(self):
        self.front = Card(copies=2, slots=['1', '2'], name='Sol Ring', id='1234abcd', has_bleed=True, image_path=Path('sol.png'))

    def test_custom_back_on_mpcfill_front(self):
        extra_fronts, extra_backs = src.card_maker.create_custom_cards({'1234abcd': 'my_back.png'}, [self.front])

        self.assertEqual(extra_fronts, [])
        self.assertEqual(len(extra_backs), 1)
        self.assertEqual(extra_backs[0].slots, ['1', '2'])
        self.assertEqual(extra_backs[0].image_path.name, 'my_back.png')

    def test_custom_front_and_back(self):
        extra_fronts, extra_backs = src.card_maker.create_custom_cards({'my_front.png': 'my_back.png'}, [self.front])

        self.assertEqual(extra_fronts[0].image_path.name, 'my_front.png')
        self.assertEqual(extra_backs[0].image_path.name, 'my_back.png')
        self.assertEqual(extra_fronts[0].slots, extra_backs[0].slots)
        self.assertNotEqual(extra_fronts[0].id, extra_backs[0].id)

    def test_custom_front_without_back(self):
        extra_fronts, extra_backs = src.card_maker.create_custom_cards({'a.png': None, 'b.png': None}, [self.front])

        self.assertEqual([card.name for card in extra_fronts], ['a.png', 'b.png'])
        self.assertTrue(all(card.is_custom and not card.has_bleed for card in extra_fronts))
        self.assertNotEqual(extra_fronts[0].slots, extra_fronts[1].slots)
        self.assertEqual(extra_backs, [])

    def test_custom_back_replaces_existing_back(self):
        existing_back = Card(copies=2, slots=['1', '2'], name='Old', id='old', has_bleed=True, image_path=Path('old.png'))
        custom_back = Card(copies=2, slots=['1', '2'], name='New', id='x', has_bleed=False, image_path=Path('new.png'))

        with patch.multiple(
            'src.card_maker',
            get_cards_info_from_xml=lambda xml: ([self.front], [existing_back], existing_back),
            remove_old_images=lambda exceptions: None,
            add_extra_images=lambda cards: ([], [custom_back]),
        ), patch('src.card_maker.assign_image_paths_to_cards'), patch('src.get_images.get_card_images'):
            cards = src.card_maker.create_cards(MagicMock(use_generic_card_backs=False), xml='unused')

        self.assertIs(cards[0].back, custom_back)


class TestCombineFrontAndBacks(unittest.TestCase):
    def make_card(self, name, slots):
        return Card(copies=len(slots), slots=slots, name=name, id=name, has_bleed=True, image_path=Path(name))

    def combine(self, *args, **kwargs):
        cards = src.card_maker.combine_front_and_backs(*args, **kwargs)
        return [(repr(card), card.slots, card.copies, card.has_generic_back) for card in cards]

    def test_copies_with_different_backs(self):
        front = self.make_card('front', ['0', '1', '2', '3'])
        backs = [self.make_card('a', ['1']), self.make_card('b', ['0', '2'])]

        self.assertEqual(self.combine([front], backs), [
            ('front // b', ['0', '2'], 2, False),
            ('front // a', ['1'], 1, False),
            ('front', ['3'], 1, False),
        ])
        self.assertEqual(self.combine([front], backs, generic_back=self.make_card('generic', ['-1']))[2],
            ('front // generic', ['3'], 1, True))

    def test_back_shared_by_fronts(self):
        fronts = [self.make_card('a', ['0', '1']), self.make_card('b', ['2'])]
        back = self.make_card('back', ['0', '1', '2'])

        self.assertEqual(self.combine(fronts, [back]), [
            ('a // back', ['0', '1'], 2, False),
            ('b // back', ['2'], 1, False),
        ])


if __name__ == '__main__':
    unittest.main()
