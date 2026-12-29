import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from src.exceptions import SearchException
from src.mpcfill import MAX_REQUESTS, MPCFill, get_key


def describe(id, **changes):
    return {
        'identifier': id, 'name': 'Sol Ring (Shiny)', 'searchq': 'sol ring', 'extension': 'png', 'dpi': 800,
        'sourceName': 'Someone', 'sourceType': 'Google Drive',
    } | changes


class TestMPCFill(unittest.TestCase):
    def setUp(self):
        self.requests = []
        self.precise = {'CARD': ['a1', 'gone', 'b/2', 'local'], 'TOKEN': ['c3']}
        self.fuzzy = {}
        self.others = {}
        self.cards = {}
        self.names = []
        self.error = None

        patcher = patch('src.mpcfill.urllib.request.urlopen', self.urlopen)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.mpcfill = MPCFill()

    def urlopen(self, request, timeout):
        path = request.full_url.partition('.com')[2]
        body = json.loads(request.data) if request.data else None
        self.requests.append(path)
        if self.error is not None:
            raise self.error

        if path == '/2/sources/':
            answer = {'results': {'1': {'pk': 1}, '7': {'pk': 7}}}
        elif path == '/2/editorSearch/':
            self.assertEqual(body['searchSettings']['sourceSettings']['sources'], [[1, True], [7, True]])
            is_fuzzy = body['searchSettings']['searchTypeSettings']['fuzzySearch']
            self.names.append(list(dict.fromkeys(query['query'] for query in body['queries'])))
            answer = {'results': {
                name: self.fuzzy if is_fuzzy else self.others.get(name, self.precise) for name in self.names[-1]
            }}
        elif path == '/2/DFCPairs/':
            answer = {'dfcPairs': {'Delver of Secrets': 'Insectile Aberration', 'Rats': 'The Host', 'Bats': 'The Host'}}
        elif path == '/2/cards/':
            cards = {id: describe(id) for id in body['cardIdentifiers'] if id != 'gone'}
            if 'local' in cards:
                cards['local'] = describe('local', sourceType='Local File')
            answer = {'results': cards | {id: self.cards[id] for id in cards if id in self.cards}}
        else:
            answer = {'cardbacks': ['back', 'other']}
        return io.BytesIO(json.dumps(answer).encode())

    def test_search(self):
        result = self.mpcfill.search('  Sol   RING ')

        self.assertEqual([card['id'] for card in result['cards']], ['a1', 'c3'])
        self.assertEqual(result['total'], 5)
        self.assertEqual(result['cards'][0], {
            'id': 'a1', 'query': 'sol ring', 'name': 'Sol Ring', 'full_name': 'Sol Ring (Shiny)',
            'file_name': 'Sol Ring (Shiny).png', 'dpi': 800, 'source': 'Someone',
            'side': 'front', 'is_two_sided': False, 'other_side': None,
        })

    def test_results_are_remembered(self):
        self.assertEqual(self.mpcfill.search('sol ring'), self.mpcfill.search('Sol Ring'))
        self.mpcfill.search('mox')
        self.assertEqual(self.requests, ['/2/DFCPairs/', '/2/sources/'] + ['/2/editorSearch/', '/2/cards/'] * 2)

    def test_part_of_a_name(self):
        self.precise, self.fuzzy = {}, {'CARD': ['a1']}
        self.assertEqual(len(self.mpcfill.search('sol')['cards']), 1)

        self.fuzzy = {}
        self.assertEqual(self.mpcfill.search('nothing'), {'cards': [], 'total': 0})

    def add_two_sided(self):
        self.precise = {}
        for front, back in (('delver of secrets', 'insectile aberration'),):
            for name in (front, back):
                self.others[name] = {'CARD': [f'{name[0]}{i}' for i in range(4)]}
                for i, (source, variant, dpi) in enumerate((
                    ('X', '', 800), ('Y', ' (ISD 51)', 800), ('Y', '', 1200), ('Y', '', 600)
                )):
                    self.cards[f'{name[0]}{i}'] = describe(
                        '', name=name.title() + variant, searchq=name, sourceName=source, dpi=dpi
                    )

    def test_both_sides(self):
        self.add_two_sided()
        for query, side, first in (
            ('Delver of Secrets', 'front', 'd'), ('insectile aberration', 'back', 'i'),
            ('Delver of Secrets // Insectile Aberration', 'front', 'd'),
        ):
            with self.subTest(query=query):
                self.requests.clear()
                cards = self.mpcfill.search(query)['cards']
                other = {'d': 'i', 'i': 'd'}[first]
                self.assertEqual(
                    [(card['id'], card['side'], card['other_side']['id']) for card in cards],
                    [(f'{first}{i}', side, f'{other}{i}') for i in range(4)]
                )
                # No more than for other cards
                self.assertEqual(self.requests[-2:], ['/2/editorSearch/', '/2/cards/'])
                self.assertEqual(self.requests.count('/2/cards/'), 1)

    def test_both_sides_from_part_of_a_name(self):
        self.add_two_sided()
        self.fuzzy = {'CARD': ['i1', 'a1']}
        cards = self.mpcfill.search('insectile')['cards']
        self.assertEqual(cards[0]['other_side']['id'], 'd1')
        self.assertIsNone(cards[1]['other_side'])

    def test_other_side_without_images(self):
        self.add_two_sided()
        self.others['insectile aberration'] = {}
        card = self.mpcfill.search('delver of secrets')['cards'][0]
        self.assertTrue(card['is_two_sided'])
        self.assertIsNone(card['other_side'])

    def test_back_of_several_cards(self):
        # MPCFill leaves out some words
        self.assertEqual(self.mpcfill.get_other_sides()[get_key('host')], ('back', 'rats'))
        self.assertEqual(self.mpcfill.get_other_sides()[get_key('bats')], ('front', 'the host'))

    def test_cardback(self):
        self.assertEqual(self.mpcfill.get_cardback(), 'back')

    def test_problems(self):
        for error, reason in (
            (urllib.error.HTTPError('', 429, '', {}, None), 'too many requests'),
            (urllib.error.HTTPError('', 500, '', {}, None), 'error 500'),
            (urllib.error.URLError('offline'), 'Unable to reach'),
            (TimeoutError(), 'Unable to reach'),
        ):
            with self.subTest(reason=reason), patch('src.mpcfill.logger'):
                self.error = error
                with self.assertRaisesRegex(SearchException, reason):
                    self.mpcfill.search('sol ring')

        # Problems aren't remembered
        self.error = None
        self.assertEqual(self.mpcfill.search('sol ring')['total'], 5)

        for query in ('', '  ', 'a' * 101):
            with self.assertRaises(SearchException):
                self.mpcfill.search(query)

    def test_unexpected_answer(self):
        with patch.object(self.mpcfill, 'request', return_value={'something': 'else'}):
            with self.assertLogs('src.mpcfill', 'ERROR'), self.assertRaisesRegex(SearchException, 'may have changed'):
                self.mpcfill.search('sol ring')

    def test_waits_after_many_requests(self):
        with patch('src.mpcfill.time.sleep') as sleep:
            for _ in range(MAX_REQUESTS):
                self.mpcfill.request('/2/sources/')
            sleep.assert_not_called()
            self.mpcfill.request('/2/sources/')
            self.assertGreater(sleep.call_args.args[0], 4)


if __name__ == '__main__':
    unittest.main()
