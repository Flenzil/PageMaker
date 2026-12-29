import json
import logging
import re
import threading
import time
import unicodedata
import urllib.request
from typing import Callable, Iterable

import src.params as params
from src.exceptions import SearchException

'''Suggests names of cards while typing. The names are from Scryfall, which has a list of all of them.'''

logger = logging.getLogger(__name__)

TIMEOUT = 20 # seconds
RETRY_SECONDS = 60
MAX_SUGGESTIONS = 8


def get_words(text: str) -> list[str]:
    '''Lowercase words without accents and punctuation, such that names can be compared'''
    text = unicodedata.normalize('NFKD', text.lower().replace('æ', 'ae'))
    text = ''.join(character for character in text if not unicodedata.combining(character))
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r"['’]", '', text)).split()


def download_names() -> list[str]:
    request = urllib.request.Request(
        params.scryfall_url + '/catalog/card-names',
        headers={'Accept': 'application/json', 'User-Agent': 'Mozilla/5.0 (compatible; card printing tool)'}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.load(response)['data']


class CardNames:
    '''The names are downloaded once, when they are first needed. Can be used by several threads.'''
    def __init__(self, get_pairs: Callable[[], Iterable[tuple[str, str]]]) -> None:
        '''
        Args:
            get_pairs: Gives the names of both sides of all two-sided cards
        '''
        self.get_pairs = get_pairs
        self.lock = threading.Lock()
        self.names = []
        self.retry_at = 0

    def load(self) -> None:
        with self.lock:
            if self.names or time.monotonic() < self.retry_at:
                return
            try:
                pairs = list(self.get_pairs())
                names = {side for pair in pairs for side in pair}
                fronts = {front for front, _ in pairs}
                for name in download_names():
                    front, _, back = name.partition(' // ')
                    # Those starting with A- only exist online
                    if front not in fronts and not name.startswith('A-'):
                        # Both halves are on the same side, unless they are two-sided
                        names.add(front if front == back else name)
            except (OSError, ValueError, KeyError, TypeError, SearchException) as e:
                logger.warning('Unable to get the names of cards: %s', e)
                self.retry_at = time.monotonic() + RETRY_SECONDS
                return

            self.names = [(' ' + ' '.join(get_words(name)), name) for name in sorted(names, key=lambda n: (len(n), n))]

    def suggest(self, text: str) -> list[str]:
        '''Names that have words starting with each word of text. Those starting with text are first.'''
        self.load()
        words = get_words(text)
        if not words:
            return []

        start = ' ' + ' '.join(words)
        found = [
            (not searchable.startswith(start), start not in searchable, name)
            for searchable, name in self.names
            if all(' ' + word in searchable for word in words)
        ]
        # Shorter names stay first if they are equally good
        found.sort(key=lambda match: match[:2])
        return [name for *_, name in found[:MAX_SUGGESTIONS]]
