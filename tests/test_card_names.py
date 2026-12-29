import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import src.params as params
from src.card_names import MAX_AGE, CardNames


def card(name, rank=None, colours='', type='Instant', layout='normal'):
    return {'name': name, 'edhrec_rank': rank, 'color_identity': list(colours), 'type_line': type, 'layout': layout}


CARDS = [
    card('Solar Array', 2000), card('Sol Ring', 1), card('Solitude', 300, 'W', 'Creature — Elemental Incarnation'),
    card('Lightning Bolt', 161, 'R'), card('Lightning Blow', 20000, 'W'), card('Bolt of Lightning', 30000),
    card('A-Lightning Bolt', 100, 'R'), card('Emblightning Boar', 1), card("Urza's Saga", 50), card('Séance', 9000),
    card('Jace, the Mind Sculptor', 900, 'U'), card("Jace's Mindseeker", 9000, 'U'), card('Fire // Ice', 900, 'UR', layout='split'),
    card('Delver of Secrets // Insectile Aberration', 16000, 'U', 'Creature — Human // Creature — Insect', 'transform'),
    card('Twin // Twin', 10, layout='reversible_card'), card('Forest', None, 'G', 'Basic Land — Forest'),
    card('Forest Bear', 2, 'G', 'Creature — Bear'), card('Treasure', None, '', 'Card', 'front_card'),
    card('Treasure', None, '', 'Token Artifact — Treasure', 'token'), card('Treasure Cruise', 100, 'U'),
    card('Goblin King', 5000, 'R', 'Creature — Goblin'), card('Goblin Guide', 4000, 'R', 'Creature — Goblin'),
    card('Goblin Spy', 3000, 'U'), card('Go for the Throat', 1000, 'B'), card('Good Game', 1100, 'R'),
    card('Snow-Covered Forest', None, 'G', 'Basic Snow Land — Forest'),
]


class TestCardNames(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'data/card_info.json'
        for patcher in (
            patch.object(params, 'CARD_INFO_PATH', self.path),
            patch('src.card_names.logger'),
            patch('src.card_names.download_cards', side_effect=lambda: iter(CARDS)),
        ):
            self.download = patcher.start()
            self.addCleanup(patcher.stop)
        self.card_names = CardNames()

    def test_suggest(self):
        for text, expected in (
            ('sol', ['Sol Ring', 'Solitude', 'Solar Array']),
            ('lightning b', ['Lightning Bolt', 'Lightning Blow', 'Bolt of Lightning']),
            ('BOLT', ['Lightning Bolt', 'Bolt of Lightning']),
            ('urzas s', ["Urza's Saga"]),
            ('jace mind', ['Jace, the Mind Sculptor', "Jace's Mindseeker"]),
            ('seance', ['Séance']),
            ('insect', ['Insectile Aberration']),
            ('delver', ['Delver of Secrets']),
            ('ice', ['Fire // Ice']),
            ('twin', ['Twin']),
            ('fores', ['Forest', 'Forest Bear', 'Snow-Covered Forest']),
            ('treasur', ['Treasure Cruise', 'Treasure']),
            ('treasure', ['Treasure', 'Treasure Cruise']),
            ('nothing', []),
            (' ,', []),
        ):
            with self.subTest(text=text):
                self.assertEqual(self.card_names.suggest(text), expected)
        self.download.assert_called_once()

    def test_fits_the_deck(self):
        self.assertEqual(
            self.card_names.suggest('go'),
            ['Go for the Throat', 'Good Game', 'Goblin Spy', 'Goblin Guide', 'Goblin King']
        )
        # Red, without a creature type. Names are as MPCFill has them.
        red = ['lightning bolt', 'sol ring', 'urzas saga', 'solar array', 'something unknown', 'twin']
        self.assertEqual(self.card_names.suggest('go', red)[:3], ['Good Game', 'Goblin Guide', 'Goblin King'])
        goblins = red[:3] + ['goblin king', 'goblin guide', 'goblin guide']
        self.assertEqual(self.card_names.suggest('go', goblins)[:3], ['Goblin Guide', 'Goblin King', 'Good Game'])
        # Without colour is always possible
        self.assertEqual(self.card_names.suggest('sol', red)[0], 'Sol Ring')

    def test_is_kept_for_next_time(self):
        self.card_names.load(refresh=True)
        again = CardNames()
        again.load(refresh=True)
        self.assertEqual(again.suggest('sol'), self.card_names.suggest('sol'))
        self.download.assert_called_once()
        self.assertEqual(os.listdir(self.path.parent), [self.path.name])

    def test_refresh(self):
        self.card_names.load()
        os.utime(self.path, (0, self.path.stat().st_mtime - MAX_AGE - 1))
        self.card_names.load()
        self.download.assert_called_once()

        # Old ones are better than none
        self.download.side_effect = OSError
        self.card_names.load(refresh=True)
        self.assertEqual(self.download.call_count, 2)
        self.assertEqual(self.card_names.suggest('sol')[0], 'Sol Ring')

    def test_can_be_used_during_refresh(self):
        self.card_names.load()
        with self.card_names.lock:
            self.assertEqual(self.card_names.suggest('sol')[0], 'Sol Ring')

    def test_damaged_file(self):
        self.path.parent.mkdir()
        self.path.write_text('[["Sol')
        self.assertEqual(self.card_names.suggest('sol')[0], 'Sol Ring')

    def test_works_without_cards(self):
        self.download.side_effect = OSError
        self.assertEqual(self.card_names.suggest('bolt'), [])
        self.assertEqual(self.card_names.suggest('bolt'), [])
        # Not again for every letter
        self.download.assert_called_once()


if __name__ == '__main__':
    unittest.main()
