import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from src.exceptions import SearchException
from src.mpcfill import MAX_REQUESTS, MPCFill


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
            answer = {'results': {body['queries'][0]['query']: self.fuzzy if is_fuzzy else self.precise}}
        elif path == '/2/cards/':
            cards = {id: describe(id) for id in body['cardIdentifiers'] if id != 'gone'}
            if 'local' in cards:
                cards['local'] = describe('local', sourceType='Local File')
            answer = {'results': cards}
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
        })

    def test_results_are_remembered(self):
        self.assertEqual(self.mpcfill.search('sol ring'), self.mpcfill.search('Sol Ring'))
        self.mpcfill.search('mox')
        self.assertEqual(self.requests, ['/2/sources/'] + ['/2/editorSearch/', '/2/cards/'] * 2)

    def test_part_of_a_name(self):
        self.precise, self.fuzzy = {}, {'CARD': ['a1']}
        self.assertEqual(len(self.mpcfill.search('sol')['cards']), 1)

        self.fuzzy = {}
        self.assertEqual(self.mpcfill.search('nothing'), {'cards': [], 'total': 0})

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
