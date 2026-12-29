import gzip
import json
import logging
import math
import os
import re
import threading
import time
import unicodedata
import urllib.request
from collections import Counter
from dataclasses import astuple, dataclass
from functools import lru_cache
from typing import Iterable, Iterator

import src.params as params

'''
Suggests names of cards while typing, with the most relevant first. What is known about the cards is from
Scryfall, which includes how much they are played according to EDHREC.
'''

logger = logging.getLogger(__name__)

TIMEOUT = 20 # seconds
RETRY_SECONDS = 60
MAX_AGE = 7 * 24 * 60 * 60 # seconds
MAX_SUGGESTIONS = 8

# These have one name for each side, the others have both names on the front
TWO_SIDED_LAYOUTS = ('transform', 'modal_dfc', 'double_faced_token', 'reversible_card')
TOKEN_LAYOUTS = ('token', 'double_faced_token')
IGNORED_LAYOUTS = ('art_series', 'front_card', 'emblem')

# Places in the ranking of EDHREC, for cards that it doesn't have
TOKEN_RANK = 3000
UNKNOWN_RANK = 40000

# How much less relevant a card is. With 10, a card has to be ten times higher in the ranking to make up for it.
NOT_AT_START = 4
NOT_TOGETHER = 4
WRONG_COLOUR = 20
# And how much more relevant it is, if at least half of the deck has the same subtype
SAME_SUBTYPE = 10
# Until there are this many cards, not much is known about the deck
ENOUGH_CARDS = 5


@dataclass
class CardInfo:
    name: str # Of one side, if it is two-sided
    rank: int
    colours: str
    subtypes: list[str]


def get_words(text: str) -> list[str]:
    '''Lowercase words without accents and punctuation, such that names can be compared'''
    text = unicodedata.normalize('NFKD', text.lower().replace('æ', 'ae'))
    text = ''.join(character for character in text if not unicodedata.combining(character))
    return re.sub(r'[^a-z0-9]+', ' ', re.sub(r"['’]", '', text)).split()


def get_key(name: str) -> str:
    '''The same for a name and what MPCFill makes of it, which leaves out some words and punctuation'''
    words = get_words(name)
    return ''.join(word for word in words if word not in ('the', 'and', 'of', 'a', 'an')) or ''.join(words)


def request(url: str):
    headers = {'Accept': '*/*', 'User-Agent': 'Mozilla/5.0 (compatible; card printing tool)'}
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=TIMEOUT)


def download_cards() -> Iterator[dict]:
    '''All cards as described by Scryfall, one at a time since there are many'''
    with request(params.scryfall_url + '/bulk-data/oracle-cards') as response:
        url = json.load(response)['jsonl_download_uri']
    with request(url) as response, gzip.open(response, 'rt', encoding='utf-8') as lines:
        for line in lines:
            yield json.loads(line)


def describe(card: dict) -> list[CardInfo]:
    '''What is needed to suggest it, for each side'''
    name, layout, type = card['name'], card['layout'], card.get('type_line', '')
    # Those starting with A- only exist online
    if layout in IGNORED_LAYOUTS or name.startswith('A-'):
        return []

    colours = ''.join(card['color_identity'])
    if layout in TOKEN_LAYOUTS:
        # Often exist in several colours
        rank, colours = TOKEN_RANK, ''
    elif type.startswith('Basic Land'):
        rank = 1
    else:
        rank = card.get('edhrec_rank') or UNKNOWN_RANK

    subtypes = []
    if 'Land' not in type:
        subtypes = sorted({subtype for side in type.split(' // ') for subtype in side.partition(' — ')[2].split()})

    sides = name.split(' // ')
    if layout not in TWO_SIDED_LAYOUTS and len(set(sides)) > 1:
        sides = [name]
    return [CardInfo(side, rank, colours, subtypes) for side in dict.fromkeys(sides)]


class CardNames:
    '''The cards are kept in a file, and downloaded again once a week. Can be used by several threads.'''
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.cards: list[tuple[str, CardInfo]] = []
        self.by_key: dict[str, CardInfo] = {}
        self.retry_at = 0
        self.get_profile = lru_cache(maxsize=8)(self._get_profile)

    def use(self, cards: Iterable[CardInfo]) -> None:
        by_name = {}
        for card in cards:
            if card.name not in by_name or card.rank < by_name[card.name].rank:
                by_name[card.name] = card
        self.by_key = {get_key(card.name): card for card in by_name.values()}
        self.cards = [(' ' + ' '.join(get_words(card.name)), card) for card in by_name.values()]
        self.get_profile.cache_clear()

    def download(self) -> None:
        cards = [side for card in download_cards() for side in describe(card)]
        if not cards:
            raise ValueError('There are no cards')
        self.use(cards)

        path = params.CARD_INFO_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(f'.{os.getpid()}.part')
        part.write_text(json.dumps([astuple(card) for card in cards], ensure_ascii=False), encoding='utf-8')
        part.replace(path)

    def load(self, refresh: bool = False) -> None:
        '''
        Args:
            refresh (bool): Whether to replace cards that are too old, which takes a while
        '''
        if self.cards and not refresh:
            # Without waiting for new ones that are being downloaded
            return

        with self.lock:
            if not self.cards:
                try:
                    cards = json.loads(params.CARD_INFO_PATH.read_text(encoding='utf-8'))
                    self.use([CardInfo(*card) for card in cards])
                except (OSError, ValueError, TypeError):
                    # Isn't there yet, or is damaged
                    pass

            try:
                is_old = refresh and time.time() - params.CARD_INFO_PATH.stat().st_mtime > MAX_AGE
            except OSError:
                is_old = refresh
            if (self.cards and not is_old) or time.monotonic() < self.retry_at:
                return

            try:
                self.download()
            except (OSError, EOFError, ValueError, KeyError, TypeError) as e:
                logger.warning('Unable to get the names of cards: %s', e)
                self.retry_at = time.monotonic() + RETRY_SECONDS

    def _get_profile(self, deck: tuple[str, ...]) -> tuple[set[str], dict[str, float], float]:
        '''
        What is typical for a deck.

        Returns:
            (tuple): Its colours, which part of it has each subtype, and from 0 to 1 how sure this is
        '''
        cards = {key: self.by_key[key] for key in map(get_key, deck) if key in self.by_key}.values()
        subtypes = Counter(subtype for card in cards for subtype in card.subtypes)
        return (
            {colour for card in cards for colour in card.colours},
            # One card doesn't make a theme
            {subtype: count / len(cards) for subtype, count in subtypes.items() if count > 1},
            min(1, len(cards) / ENOUGH_CARDS),
        )

    def suggest(self, text: str, deck: Iterable[str] = ()) -> list[str]:
        '''
        Names that have words starting with each word of text, with the most relevant first.

        Args:
            deck (Iterable[str]): Names of the cards that are already in the deck
        '''
        self.load()
        words = get_words(text)
        if not words:
            return []

        phrase = ' ' + ' '.join(words)
        colours, subtypes, certainty = self.get_profile(tuple(deck))

        def get_place(match: tuple[str, CardInfo]) -> tuple:
            '''Lower is more relevant'''
            searchable, card = match
            # Compares ratios of ranks, as the difference between 1 and 100 is larger than between 9001 and 9100
            place = math.log(card.rank)
            if not searchable.startswith(phrase):
                place += math.log(NOT_AT_START)
            if phrase not in searchable:
                place += math.log(NOT_TOGETHER)
            if colours and not colours.issuperset(card.colours):
                place += math.log(WRONG_COLOUR) * certainty
            share = max((subtypes.get(subtype, 0) for subtype in card.subtypes), default=0)
            place -= math.log(SAME_SUBTYPE) * certainty * min(1, share * 2)
            # A name that is complete is what was meant
            return searchable != phrase, place, len(card.name), card.name

        found = [match for match in self.cards if all(' ' + word in match[0] for word in words)]
        return [card.name for _, card in sorted(found, key=get_place)[:MAX_SUGGESTIONS]]
