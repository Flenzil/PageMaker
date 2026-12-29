import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict, deque

import src.params as params
from src.exceptions import SearchException

'''
Searches the images that MPCFill knows about, without needing its website. This isn't an official service
for other programs, so requests are kept to a minimum and it can change at any time.
'''

logger = logging.getLogger(__name__)

TIMEOUT = 20 # seconds
CACHE_SECONDS = 60 * 60
CACHE_SIZE = 200
MAX_QUERY_LENGTH = 100
# Enough to choose from. More precise searches have less results
MAX_RESULTS = 300
# Too many requests right after each other are refused by the server
MAX_REQUESTS = 4
PER_SECONDS = 6

UNEXPECTED = 'MPCFill gave an answer that could not be understood. Its search may have changed.'


class MPCFill:
    '''Search results are remembered for a while. Can be used by several threads.'''
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.request_times = deque(maxlen=MAX_REQUESTS)
        self.cache = OrderedDict()

    def request(self, path: str, body: dict|None = None) -> dict:
        '''Send a request, waiting if there have been too many. Sends body as json if given.'''
        if len(self.request_times) == MAX_REQUESTS:
            time.sleep(max(0, self.request_times[0] + PER_SECONDS - time.monotonic()))
        self.request_times.append(time.monotonic())

        request = urllib.request.Request(
            params.mpcfill_url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0 (compatible; card printing tool)'}
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                return json.load(response)
        except urllib.error.HTTPError as e:
            logger.warning('MPCFill answered %s to %s', e.code, path)
            if e.code == 429:
                raise SearchException('MPCFill is getting too many requests. Try again in a minute.') from e
            raise SearchException(f'MPCFill is unable to search at the moment (error {e.code}).') from e
        except ValueError as e:
            raise SearchException(UNEXPECTED) from e
        except OSError as e:
            raise SearchException('Unable to reach MPCFill. Check your internet connection, or try again later.') from e

    def remember(self, key: tuple, get):
        '''Result of get, which is only called if it isn't known yet'''
        with self.lock:
            created_at, value = self.cache.get(key, (0, None))
            if value is None or time.monotonic() - created_at > CACHE_SECONDS:
                try:
                    value = get()
                except (KeyError, TypeError, AttributeError, ValueError) as e:
                    logger.exception('Unexpected answer from MPCFill')
                    raise SearchException(UNEXPECTED) from e
                self.cache[key] = (time.monotonic(), value)
                if len(self.cache) > CACHE_SIZE:
                    self.cache.popitem(last=False)
            return value

    def get_settings(self, is_fuzzy: bool) -> dict:
        '''What to search in, which is everything'''
        sources = self.remember(('sources',), lambda: [
            source['pk'] for source in self.request('/2/sources/')['results'].values()
        ])
        return {
            'searchTypeSettings': {'fuzzySearch': is_fuzzy, 'filterCardbacks': False},
            'sourceSettings': {'sources': [[source, True] for source in sources]},
            'filterSettings': {
                'minimumDPI': 0, 'maximumDPI': 1500, 'maximumSize': 30,
                'languages': [], 'includesTags': [], 'excludesTags': ['NSFW'],
            },
        }

    def find_ids(self, query: str, is_fuzzy: bool) -> list[str]:
        types = ('CARD', 'TOKEN')
        results = self.request('/2/editorSearch/', {
            'searchSettings': self.get_settings(is_fuzzy),
            'queries': [{'query': query, 'cardType': type} for type in types],
        })['results']
        by_type = results.get(query, {})
        return [id for type in types for id in by_type.get(type, [])]

    def describe(self, ids: list[str]) -> list[dict]:
        '''The images that can be used, in the same order'''
        if not ids:
            return []

        cards = self.request('/2/cards/', {'cardIdentifiers': ids})['results']
        described = []
        for id in ids:
            card = cards.get(id)
            # Others can't be downloaded, and the id becomes part of a file name
            if (
                card is None or card.get('sourceType', 'Google Drive') != 'Google Drive'
                or not re.fullmatch(r'[A-Za-z0-9_-]+', id)
            ):
                continue

            query = card['searchq'] or card['name'].lower()
            described.append({
                'id': id,
                'query': query,
                # The same as CardParser makes of it
                'name': query.title(),
                'full_name': card['name'],
                'file_name': f"{card['name']}.{card['extension']}",
                'dpi': card['dpi'],
                'source': card['sourceName'],
            })
        return described

    def search(self, query: str) -> dict:
        '''
        Find images of a card by its name. If there are none, then it finds names that contain these words.

        Returns:
            (dict): cards, see describe, and total, which is higher if there are too many to describe
        '''
        query = ' '.join(query.lower().split())
        if not query:
            raise SearchException('Enter the name of a card.')
        if len(query) > MAX_QUERY_LENGTH:
            raise SearchException('This is too long to be the name of a card.')

        def find():
            ids = self.find_ids(query, is_fuzzy=False) or self.find_ids(query, is_fuzzy=True)
            return {'cards': self.describe(ids[:MAX_RESULTS]), 'total': len(ids)}

        return self.remember(('search', query), find)

    def get_cardback(self) -> str:
        '''Id of the back that MPCFill suggests for cards that don't have their own'''
        return self.remember(('cardback',), lambda: self.request(
            '/2/cardbacks/', {'searchSettings': self.get_settings(is_fuzzy=False)}
        )['cardbacks'][0])
