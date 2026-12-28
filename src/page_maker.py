import fpdf
import asyncio
import logging

from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from src.page import Page 
from src.card import Card, DoubleSidedCard
from src.card_images import prepare_card
from src.layout import Layout
from src.options import Options
from typing import Callable

import src.params as params
import src.helpers as helpers

logger = logging.getLogger(__name__)

'''
Organises DoubleSidedCard objects from src.card_maker onto pages using Page objects. 
Asynchronously adds card images to pages and saves them using a producer-consumer pattern.

Optionally also aggregates page images into a single .pdf file if set in command-line args.
'''


@dataclass
class PagePlan:
    '''The cards that go on one page. Cards with several copies are repeated.'''
    has_back: bool
    cards: list[DoubleSidedCard]

    @property
    def sides(self) -> list[Card]:
        '''Every side of a card that is placed on this page, in the order that they are placed'''
        return [
            side
            for card in self.cards
            for side in (card.front, card.back)
            if side is not None
        ]


def plan_pages(cards: list[DoubleSidedCard], layout: Layout) -> list[PagePlan]:
    '''Divide cards over pages. Cards with backs must come first.'''
    pages_with_backs = count_pages_with_backs(cards, layout)
    copies = [card for card in cards for _ in range(card.copies)]
    plans = []

    while copies:
        has_back = len(plans) < pages_with_backs
        columns, rows = layout.grid_size(with_bleed=layout.keeps_bleed(has_back))
        plans.append(PagePlan(has_back, copies[:columns * rows]))
        copies = copies[columns * rows:]

    return plans


class CardPreparer:
    '''
    Prepares the images of cards in background threads, a few cards ahead of when they are needed, and
    releases them after their last use. Use as a context manager, and call get and release for each side
    in the order given by plans.
    '''
    def __init__(self, plans: list[PagePlan], layout: Layout) -> None:
        self.layout = layout
        self.sides = {}
        self.bleeds = defaultdict(set)
        # Sides can be shared e.g by cards with the same back
        self.remaining_uses = Counter()

        for plan in plans:
            for side in plan.sides:
                self.sides[id(side)] = side
                self.bleeds[id(side)].add(layout.keeps_bleed(plan.has_back))
                self.remaining_uses[id(side)] += 1

        self.not_started = iter(self.sides.values())
        self.preparing = {}

    def __enter__(self) -> 'CardPreparer':
        self.executor = ThreadPoolExecutor(params.number_of_preparing_workers)
        self.start_next()
        return self

    def __exit__(self, *_) -> None:
        for future in self.preparing.values():
            future.cancel()
        self.executor.shutdown(cancel_futures=True)

    def start_next(self) -> None:
        '''Start preparing more cards, up to the limit of how many can be waiting to be used'''
        while len(self.preparing) < params.max_prepared_cards:
            side = next(self.not_started, None)
            if side is None:
                break
            self.preparing[id(side)] = self.executor.submit(prepare_card, side, self.layout, self.bleeds[id(side)])

    async def get(self, side: Card) -> None:
        '''Wait until side is prepared'''
        if id(side) in self.preparing:
            await asyncio.wrap_future(self.preparing[id(side)])
            del self.preparing[id(side)]
            self.start_next()

    def release(self, side: Card) -> None:
        '''Remove images of side from memory if this was its last use'''
        self.remaining_uses[id(side)] -= 1
        if self.remaining_uses[id(side)] == 0:
            side.release_images()


async def fill_pages(plans: list[PagePlan], layout: Layout, page_sem: asyncio.Semaphore, save_queue: asyncio.Queue) -> None:
    '''Add card images to pages and enqueues pages to be saved by background workers concurrently.'''
    with CardPreparer(plans, layout) as preparer:
        for number, plan in enumerate(plans, start=1):
            await page_sem.acquire()
            page = Page(layout, plan.has_back)

            for card in plan.cards:
                logger.info('Adding %s', card)
                sides = [side for side in (card.front, card.back) if side is not None]

                for side in sides:
                    await preparer.get(side)

                await asyncio.to_thread(page.add_image_to_page, card)

                for side in sides:
                    preparer.release(side)

            save_queue.put_nowait((page, str(number), page_sem))


def parse_page_name(page_path: Path) -> tuple[int, bool]:
    '''Get page number and whether it is a back page from (number).jpg or (number)_back.jpg'''
    number, _, suffix = page_path.stem.partition('_')
    return int(number), suffix == 'back'


def sort_pages_numerically(page_path: Path) -> tuple[int, bool]:
    '''Sort key placing each back page directly after its front page'''
    return parse_page_name(page_path)


def place_backs_at_end(page_path: Path) -> tuple[bool, int]:
    '''Sort key placing all back pages, in order, after all front pages'''
    number, is_back = parse_page_name(page_path)
    return is_back, number


def save_pages_as_pdf(pages: list[Path], pdf_path: Path, width: int, height: int) -> None:
    '''
    Save page images into a single pdf

    Args:
        pages (list[Path]): Page images, in order
        pdf_path (Path): Where to save the pdf
        width (int): width of each page in pdf in mm
        height (int): height of each page in pdf in mm
    '''
    pdf = fpdf.FPDF(format=(width, height))

    for page in pages:
        pdf.add_page()
        pdf.image(str(page), x=0, y=0, w=width, h=height)

    pdf.output(str(pdf_path))


async def save_page(page: Page, path: Path) -> list[Path]:
    '''Asynchronously save page to path, and its back side (if any) to (name)_back.jpg'''
    return await asyncio.to_thread(page.save_page, path)


async def page_saver(
    queue: asyncio.Queue, output_dir: Path, saved_pages: list[Path], on_saved: Callable[[], None]
) -> None:
    '''
    Saves pages to output_dir and adds their paths to saved_pages. Worker consumes pages from queue
    and calls on_saved after each
    '''
    while True:
        page, name, page_sem = await queue.get()
        if page is None:
            break
        try:
            saved_pages += await save_page(page, output_dir / f'{name}.jpg')
            on_saved()
        finally:
            page_sem.release()
            queue.task_done()


def create_workers(worker_coroutine: Callable, number_of_workers: int, *args) -> list[asyncio.Task]:
    '''Create list of workers, each running worker_coroutine with args.'''
    workers = [asyncio.create_task(worker_coroutine(*args)) for _ in range(number_of_workers)]
    return workers


async def shut_down_workers(workers: list[asyncio.Task]) -> None:
    '''Stops all workers'''
    for worker in workers:
        worker.cancel()

    await asyncio.gather(*workers, return_exceptions=True)


def count_pages_with_backs(cards: list[DoubleSidedCard], layout: Layout) -> int:
    '''
    Number of pages that need a back side, given that cards with backs are placed first.

    Args:
        cards (list[DoubleSidedCard]): List of card objects containing card information
        layout (Layout): Sizes of the page and the cards on it
    '''
    cards_with_backs = sum(card.copies for card in cards if card.back is not None)
    if cards_with_backs == 0:
        return 0

    columns, rows = layout.grid_size(with_bleed=layout.keeps_bleed(has_back=True))
    return helpers.ceiling_divide(cards_with_backs, columns * rows)


async def create_pages(
    layout: Layout, cards: list[DoubleSidedCard], output_dir: Path,
    on_progress: Callable[[int, int], None]|None = None
) -> list[Path]:
    '''Creates pages and asynchronously populates them with card images, then saves them as a jpg
    using a producer-consumer system. 

    Args:
        layout (Layout): Sizes of the page and the cards on it
        cards (list of Card): list of Card objects
        output_dir (Path): Folder to save the pages to
        on_progress (Callable): Called with the number of pages saved so far, and the total

    Returns:
        (list[Path]): Saved pages, in no particular order
    '''
    plans = plan_pages(cards, layout)

    # Create queue and workers for saving pages
    save_queue = asyncio.Queue()
    saved_pages = []
    number_saved = 0

    def on_saved():
        nonlocal number_saved
        number_saved += 1
        if on_progress is not None:
            on_progress(number_saved, len(plans))

    savers = create_workers(
        page_saver, params.number_of_saving_workers, save_queue, output_dir, saved_pages, on_saved
    )

    page_sem = asyncio.Semaphore(params.max_pages_in_memory)

    async def fill_and_save_pages():
        await fill_pages(plans, layout, page_sem, save_queue)
        await save_queue.join()

    filler = asyncio.create_task(fill_and_save_pages())

    try:
        # Savers only finish early if they fail, in which case stop and raise their error
        await asyncio.wait([filler, *savers], return_when=asyncio.FIRST_COMPLETED)
        for saver in savers:
            if saver.done():
                saver.result()

        await filler
    finally:
        await shut_down_workers([filler, *savers])

    return saved_pages


def make_pages(
    options: Options, cards: list[DoubleSidedCard], output_dir: Path,
    on_progress: Callable[[int, int], None]|None = None
) -> list[Path]:
    '''
    Place cards onto pages and save them to output_dir.

    Returns:
        (list[Path]): Pages in printing order, followed by the .pdf if options.save_as_pdf is set
    '''
    output_dir.mkdir(parents=True, exist_ok=True)

    layout = Layout.from_options(options)
    pages = asyncio.run(create_pages(layout, cards, output_dir, on_progress))
    pages.sort(key=sort_pages_numerically if options.collate_back_pages else place_backs_at_end)

    if not options.save_as_pdf:
        return pages

    pdf_path = output_dir / 'cards.pdf'
    save_pages_as_pdf(
        pages,
        pdf_path,
        width=round(helpers.convert_pixels_to_mm(layout.card_width, layout.page_width)),
        height=round(helpers.convert_pixels_to_mm(layout.card_width, layout.page_height))
    )
    return [*pages, pdf_path]
