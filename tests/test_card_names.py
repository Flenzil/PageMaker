import unittest
from unittest.mock import patch

from src.card_names import CardNames

NAMES = [
    'Lightning Bolt', 'Lightning Blast', 'Bolt of Lightning', "Urza's Saga", 'Jace, the Mind Sculptor', 'Séance',
    'Delver of Secrets // Insectile Aberration', 'Fire // Ice', 'Twin // Twin', 'A-Lightning Bolt',
    'Emblightning Boar',
]


class TestCardNames(unittest.TestCase):
    def setUp(self):
        self.card_names = CardNames(lambda: [('Delver of Secrets', 'Insectile Aberration')])

    @patch('src.card_names.download_names', return_value=NAMES)
    def test_suggest(self, download_names):
        for text, expected in (
            ('lightning b', ['Lightning Bolt', 'Lightning Blast', 'Bolt of Lightning']),
            ('BOLT', ['Bolt of Lightning', 'Lightning Bolt']),
            ('urzas s', ["Urza's Saga"]),
            ('jace mind', ['Jace, the Mind Sculptor']),
            ('seance', ['Séance']),
            ('insect', ['Insectile Aberration']),
            ('delver', ['Delver of Secrets']),
            ('ice', ['Fire // Ice']),
            ('twin', ['Twin']),
            ('nothing', []),
            (' ,', []),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.card_names.suggest(text), expected)
        download_names.assert_called_once()

    @patch('src.card_names.logger')
    @patch('src.card_names.download_names', side_effect=OSError)
    def test_works_without_names(self, download_names, _):
        self.assertEqual(self.card_names.suggest('bolt'), [])
        self.assertEqual(self.card_names.suggest('bolt'), [])
        # Not again for every letter
        download_names.assert_called_once()


if __name__ == '__main__':
    unittest.main()
