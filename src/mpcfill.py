import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict, deque
from typing import Iterable

import src.params as params
from src.card_names import get_words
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
MAX_OTHER_NAMES = 50
# Too many requests right after each other are refused by the server. This is enough to search for a
# two-sided card and start a deck with it without waiting.
MAX_REQUESTS = 6
PER_SECONDS = 9

UNEXPECTED = 'MPCFill gave an answer that could not be understood. Its search may have changed.'


def get_key(name: str) -> str:
    '''The same for a name and what MPCFill makes of it, which leaves out some words and punctuation'''
    words = get_words(name)
    return ''.join(word for word in words if word not in ('the', 'and', 'of', 'a', 'an')) or ''.join(words)


def get_likeness(card: dict, other: dict) -> tuple:
    '''
    How likely it is that images are the sides of the same card, higher is better. Creators usually name
    both sides in the same way, for example with the set after the name of the card.
    '''
    def get_variant(card):
        name = get_words(card['query'])
        return [word for word in get_words(card['full_name']) if word not in name and word != 'the']

    return (
        card['source'] == other['source'],
        get_variant(card) == get_variant(other),
        -abs(card['dpi'] - other['dpi']),
    )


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
                'languages': [], 'includesTags': [], 'excludesTags': [],
            },
        }

    def find_ids(self, names: Iterable[str], is_fuzzy: bool = False) -> dict[str, list[str]]:
        '''Ids of the images of each name'''
        types = ('CARD', 'TOKEN')
        results = self.request('/2/editorSearch/', {
            'searchSettings': self.get_settings(is_fuzzy),
            'queries': [{'query': name, 'cardType': type} for name in names for type in types],
        })['results']
        return {name: [id for type in types for id in results.get(name, {}).get(type, [])] for name in names}

    def get_pairs(self) -> list[tuple[str, str]]:
        '''Names of the front and back of all two-sided cards'''
        return self.remember(('pairs',), lambda: list(self.request('/2/DFCPairs/')['dfcPairs'].items()))

    def get_other_sides(self) -> dict[str, tuple[str, str]]:
        '''Which side a name is on and the name of its other side, by the key of the name'''
        def get():
            pairs = self.get_pairs()
            # Several fronts can have the same back, of which the first is used
            backs = {get_key(back): ('back', front.lower()) for front, back in reversed(pairs)}
            return backs | {get_key(front): ('front', back.lower()) for front, back in pairs}
        return self.remember(('other sides',), get)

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
            (dict): total, which is higher than the number of cards if there are too many, and cards. See
                describe, in addition they have:
                    side: front or back
                    is_two_sided
                    other_side: The best matching image for it, or None if there isn't any
        '''
        query = ' '.join(query.lower().split())
        if not query:
            raise SearchException('Enter the name of a card.')
        if len(query) > MAX_QUERY_LENGTH:
            raise SearchException('This is too long to be the name of a card.')

        return self.remember(('search', query), lambda: self.find(query))

    def find(self, query: str) -> dict:
        names = [query]
        if ' // ' in query:
            # Many images only have the name of the first half
            names.append(query.split(' // ')[0])

        other_sides = self.get_other_sides()
        others = {other_sides[get_key(name)][1] for name in names if get_key(name) in other_sides}
        # Both sides at once, to need less requests
        found = self.find_ids(list(dict.fromkeys([*names, *others])))
        ids = list(dict.fromkeys(id for name in names for id in found[name]))
        if not ids:
            ids = self.find_ids([query], is_fuzzy=True)[query]
        other_ids = [id for name in others for id in found[name]][:MAX_RESULTS]

        total = len(ids)
        ids = ids[:MAX_RESULTS]
        described = {card['id']: card for card in self.describe(list(dict.fromkeys(ids + other_ids)))}
        cards = [described[id] for id in ids if id in described]

        # Part of a name can find several two-sided cards
        missing = {
            other_sides[get_key(card['query'])][1] for card in cards if get_key(card['query']) in other_sides
        } - others
        if missing:
            found = self.find_ids(sorted(missing)[:MAX_OTHER_NAMES])
            more_ids = [id for ids in found.values() for id in ids[:MAX_RESULTS // len(found)]]
            described |= {card['id']: card for card in self.describe(more_ids)}

        by_name = {}
        for card in described.values():
            by_name.setdefault(get_key(card['query']), []).append(card)

        results = []
        for card in cards:
            side, other_name = other_sides.get(get_key(card['query']), ('front', None))
            candidates = by_name.get(get_key(other_name), []) if other_name else []
            other = max(candidates, key=lambda candidate: get_likeness(card, candidate), default=None)
            results.append(card | {'side': side, 'is_two_sided': other_name is not None, 'other_side': other})
        return {'cards': results, 'total': total}

    def get_cardback(self) -> str:
        '''Id of the back that MPCFill suggests for cards that don't have their own'''
        return self.remember(('cardback',), lambda: self.request(
            '/2/cardbacks/', {'searchSettings': self.get_settings(is_fuzzy=False)}
        )['cardbacks'][0])
