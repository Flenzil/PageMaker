import unittest
from pathlib import Path
import src.card_maker
from src.card import Card, CustomImage
from src.exceptions import InvalidProjectException
from tests.mock_xmls import MockXMLs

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
        with self.assertRaisesRegex(InvalidProjectException, 'not a valid xml file'):
            src.card_maker.get_cards_info_from_xml(MockXMLs().xml_empty())



class TestCreateCustomCards(unittest.TestCase):
    def setUp(self):
        self.front = Card(copies=2, slots=['1', '2'], name='Sol Ring', id='1234abcd', has_bleed=True, image_path=Path('sol.png'))

    def create(self, *images):
        return src.card_maker.create_custom_cards(images, [self.front], Path('custom'))

    def test_custom_back_on_mpcfill_front(self):
        fronts, backs = self.create(CustomImage('my_back.png', back_of='1234abcd'))

        self.assertEqual(fronts, [])
        self.assertEqual(len(backs), 1)
        self.assertEqual(backs[0].slots, ['1', '2'])
        self.assertEqual(backs[0].image_path, Path('custom/my_back.png'))

    def test_custom_front_and_back(self):
        # The back comes first, as images can be given in any order
        fronts, backs = self.create(
            CustomImage('back.png', back_of='front.png'), CustomImage('front.png', copies=3, has_bleed=True)
        )

        self.assertEqual((fronts[0].name, fronts[0].copies, fronts[0].has_bleed), ('front.png', 3, True))
        self.assertEqual((backs[0].name, backs[0].copies, backs[0].has_bleed), ('back.png', 3, False))
        self.assertEqual(fronts[0].slots, backs[0].slots)
        self.assertNotEqual(fronts[0].id, backs[0].id)

    def test_custom_fronts_do_not_share_slots(self):
        fronts, backs = self.create(CustomImage('a.png', copies=2), CustomImage('b.png'))

        self.assertTrue(all(card.is_custom for card in fronts))
        self.assertEqual(len({slot for card in fronts for slot in card.slots}), 3)
        self.assertEqual(backs, [])

    def test_back_of_unknown_card(self):
        with self.assertRaisesRegex(InvalidProjectException, 'back.png'):
            self.create(CustomImage('back.png', back_of='missing'))

    def test_path_instead_of_file_name(self):
        for name in ('../secret.png', '/etc/secret.png', '', '..'):
            with self.subTest(name=name):
                with self.assertRaises(InvalidProjectException):
                    self.create(CustomImage(name))


class TestGuessBleed(unittest.TestCase):
    def test_common_sizes(self):
        for size, has_bleed in (
            ((745, 1040), False),   # Scryfall
            ((1500, 2100), False),
            ((744, 1039), False),
            ((816, 1110), True),    # MakePlayingCards
            ((2176, 2960), True),   # MPCFill
            ((3264, 4440), True),
            ((690, 940), True),     # 3mm of bleed
            ((1000, 1000), False),
            ((1040, 745), False),
        ):
            with self.subTest(size=size):
                self.assertEqual(src.card_maker.guess_bleed(*size), has_bleed)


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
