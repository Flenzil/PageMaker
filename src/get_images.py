import asyncio
import aiohttp
import aiofiles
import io
import os
import re
import time
import uuid
import base64
import logging

from PIL import Image
from pathlib import Path
from typing import Callable, Coroutine, Iterable
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeRemainingColumn, DownloadColumn, TaskID
from src.card import Card

import src.params as params
import src.helpers as helpers
import src.exceptions as exceptions

logger = logging.getLogger(__name__)

'''
This module provides asynchronous utilities for fetching and caching images
used to represent cards. Images are sourced from Google Drive, with automatic
handling of confirmation-token redirects and download quota limits. Images
are cached locally in `params.IMAGE_PATH`, and any cached image will be
reused to avoid redundant downloads.
'''

def check_image_readable(path: Path) -> None:
    '''Raise OSError if path is missing or isn't an image. Does not decode the image.'''
    with Image.open(path):
        pass


def trim_image_cache(keep: Iterable[Path]) -> None:
    '''
    Remove the least recently used images from IMAGE_PATH until it is within image_cache_max_gb.

    Args:
        keep (Iterable[Path]): Images to never remove. Those used recently are also kept.
    '''
    keep = set(keep)
    max_size = params.image_cache_max_gb * 1000 ** 3
    newest_removable = time.time() - params.image_cache_min_age
    total_size = 0
    removable = []

    for path in params.IMAGE_PATH.iterdir():
        try:
            stat = path.stat()
        except FileNotFoundError:
            # Removed or renamed by another run
            continue

        total_size += stat.st_size
        if path.is_file() and path not in keep and stat.st_mtime < newest_removable:
            removable.append((stat.st_mtime, stat.st_size, path))

    for _, size, path in sorted(removable):
        # Downloads that were interrupted are never of use
        if total_size <= max_size and path.suffix != '.part':
            continue

        try:
            path.unlink(missing_ok=True)
            total_size -= size
        except OSError as e:
            logger.warning('Unable to remove old image %s: %s', path, e)


async def find_image_on_disk(card: Card) -> Path|None:
    '''
    Find image for card in IMAGE_PATH, or CUSTOM_IMAGE_PATH for custom cards.

    Args:
        card (Card): object containing card info.

    Returns:
        (Path|None): Path to image of card or None if no image found on disk
    '''
    params.IMAGE_PATH.mkdir(exist_ok=True)
    paths = [card.image_path]

    fallback_exts = [
        '.jpg',
        '.png',
        '.jpeg',
        '.tiff',
        '.bmp',
        '.gif',
        '.webp'
    ]

    fallback_paths = [
        card.image_path.with_suffix(ext)
        for ext in fallback_exts
    ]

    paths = paths + fallback_paths

    for path in paths:
        try:
            await asyncio.to_thread(check_image_readable, path)
            if not card.is_custom:
                # Mark as recently used, see trim_image_cache
                os.utime(path)
            return path

        except FileNotFoundError:
            continue

        except OSError:
            #Never delete the user's own images, they can't be redownloaded
            if card.is_custom:
                raise exceptions.ImageException(f'Unable to read custom image {path}')

            #Truncated image, redownload image
            Path.unlink(path)
            break

    if card.is_custom:
        raise exceptions.ImageException(f'Custom image {card.image_path} not found')

    return None


async def update_progess_bar(
    response: aiohttp.ClientResponse, progress: Progress, task_id: TaskID, total: int
) -> bytearray:
    '''
    Extract image from response peicewise and update progress bar.

    Args:
        response (aiohttp.ClientResponse): Image response from Google Drive
        progress (Progress): Progress bar for download
        task_id (TaskID): Aliased int, ID for this download
        total (int): Expected total size for complete image

    Returns:
        (bytearray): Image pixel data
    '''
    progress.update(task_id, total=total, completed=0, visible=True)
    data = bytearray()
    async for chunk in response.content.iter_chunked(params.download_chunk_size):

        if not chunk:
            return data

        data.extend(chunk)
        progress.advance(task_id, advance=len(chunk))

    return data


def handle_confirmation_page_response(response_html: str, url: str) -> str:
    '''
    Find confirmation token within confirmation page

    Args:
        response_html (str): Text content of html response from Google Drive
        url (str): url for Google Drive image download

    Returns:
        (str): modified url, now with confirmation token 
    '''

    match = re.search(r'confirm=([0-9A-Za-z_]+)', response_html)
    if match:
        confirm_token = match.group(1)
        url = ''.join([url, f'&confirm={confirm_token}'])
        return url
    else:
        raise exceptions.ImageException('Unable to handle non-image response')


async def handle_quota_exceeded_response(session:aiohttp.ClientSession, card: Card, headers: dict) -> bytearray:
    '''
    Use Google Script end point to fetch image as a fall back

    Args:
        session (ClientSession): Persistent aiohttp session used to perform HTTP requests.
        card (Card): Object containing card data
        headers (dict): Browser header data for request

    Returns:
        (bytearray): Image pixel data
    '''

    logger.warning('Download failed for %s. Falling back to (slower) alternative method.', card)

    url_base = 'https://script.google.com/macros/s/AKfycbw8laScKBfxda2Wb0g63gkYDBdy8NWNxINoC4xDOwnCQ3JMFdruam1MdmNmN4wI5k4/exec'
    url = f'{url_base}?id={card.id}'

    async with session.get(url, headers=headers) as response:
        response.raise_for_status()
        data = await response.read()
        image_type = helpers.detect_b64_image_type(await response.read())

        if image_type != 'Unknown':
            return bytearray(base64.b64decode(data))
        else:
            raise exceptions.ImageException('Scripts endpoint returned non-image data')


async def handle_image_response(response: aiohttp.ClientResponse, progress: Progress, task_id: TaskID) -> bytearray|None:

    '''
    Extract image data from response.

    Args:
        response (ClientResponse): The HTTP response object from aiohttp.
        progress (Progress): Progress bar object used to display download progress
        task_id (TaskID): Aliased int, id for download

    Returns:
        (bytearray|None): Raw image data or None if the image only partially downloaded
    '''

    total = int(response.headers.get('Content-Length', 0))
    data = await update_progess_bar(response, progress, task_id, total)

    if len(data) < total:
        return None

    return data


async def handle_response(response: aiohttp.ClientResponse, progress: Progress, task_id:TaskID) -> bytearray:
    '''
    Attempts to extract image data from response. Raises various errors that are
    handled in caller to trigger workarounds for various blockers e.g confirmation
    needed page or exceeded quotas.

    Args:
        response (ClientResponse): The HTTP response object from aiohttp.
        progress (Progress): Progress bar object used to display download progress
        task_id (TaskID): Aliased int, id for download

    Returns:
        (bytearray): Raw image data
    '''
    response.raise_for_status()

    response_type = response.headers.get('Content-Type', '')

    if 'image' in response_type:
        card_data = await handle_image_response(response, progress, task_id)

        if card_data is None:
            raise exceptions.NoImageDataException()
        else:
            progress.update(task_id, visible=False)
            return card_data

    elif 'text' in response_type:
        html = await response.text()

        if 'Quota exceeded' in html:
            raise exceptions.QuotaExceededException()
        else:
            raise exceptions.ConfirmationNeededException()

    else:
        raise exceptions.ImageException(f'Unable to parse response for {response.url}')


def check_image_data(data: bytearray) -> None:
    '''Raise OSError if data is not a complete image'''
    with Image.open(io.BytesIO(data)) as image:
        image.load()


async def download_image(session: aiohttp.ClientSession, card: Card, progress: Progress, task_id: TaskID) -> bytearray:
    '''
    Get response from google drive to extract image, even if recieving a html page.

    Args:
        session (ClientSession): Persistent aiohttp session used to perform HTTP requests.
        card (Card): Object containing card information.
        progress (Progress): Progress bar object used to display download progress
        task_id (int|None): id for progress bar

    Returns:
        (bytearray): Image data of card
    '''

    url_base = 'https://drive.google.com/uc?export=download'
    url = f'{url_base}&id={card.id}'

    cookies = None

    headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
                  " AppleWebKit/537.36 (KHTML, like Gecko)"
                  " Chrome/116.0.0.0 Safari/537.36"
    }

    last_error = None

    for attempt in range(params.MAX_DOWNLOAD_RETRIES):
        try:
            async with session.get(url, cookies=cookies, headers=headers) as response:
                try:
                    card_data = await handle_response(response, progress, task_id)

                except exceptions.QuotaExceededException:
                    card_data = await handle_quota_exceeded_response(session, card, headers)

                except exceptions.ConfirmationNeededException:
                    cookies = response.cookies
                    html = await response.text()
                    url = handle_confirmation_page_response(html, url)
                    continue

            await asyncio.to_thread(check_image_data, card_data)
            return card_data

        except aiohttp.ClientResponseError as e:
            # Other client errors e.g 404 won't be fixed by trying again
            if e.status < 500 and e.status not in (408, 429):
                raise
            last_error = e

        # OSError includes images that Pillow is unable to read
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, exceptions.NoImageDataException) as e:
            last_error = e

        await asyncio.sleep(min(params.backoff_mult ** attempt, params.MAX_BACKOFF))

    raise exceptions.ImageException(f'Unable to retrieve image for {card}') from last_error


async def save_image(image: bytearray, card: Card) -> None:
    '''
    Asynchronously save image to IMAGE_PATH. Written to a temporary file first so that
    an interrupted save never leaves behind a partial image that looks complete. Its name
    is unique in case the same image is being downloaded by another run.
    '''
    temp_path = card.image_path.with_name(f'{uuid.uuid4().hex}.part')

    async with aiofiles.open(temp_path, 'wb') as f:
        await f.write(image)

    os.replace(temp_path, card.image_path)


async def get_image_from_download_or_disk(
    session: aiohttp.ClientSession, semaphore:asyncio.Semaphore, card: Card, progress: Progress, task_id: TaskID
) -> dict[str, Path]:
    '''
    Either retrieve image from disk or download image if not present

    Args:
        session (ClientSession): Persistent aiohttp session used to perform HTTP requests.
        semaphore (asyncio.Semaphore): Semaphore object limiting concurrency
        card (Card): Object containing card information.
        progress (Progress): Progress bar object used to display download progress
        task_id (int|None): id for progress bar
        
    '''
    await semaphore.acquire()

    try:
        image_path = await find_image_on_disk(card)

        if image_path is None:
            card_data = await download_image(session, card, progress, task_id)

            await save_image(card_data, card)
            image_path = card.image_path

        return {card.id : image_path}
    finally:
        semaphore.release()


def create_task(
    session: aiohttp.ClientSession, semaphore: asyncio.Semaphore, card: Card, progress: Progress, task_id: TaskID
) -> list[Coroutine]:
    return [get_image_from_download_or_disk(session, semaphore, card, progress, task_id)]


async def find_images(
    cards: list[Card], show_progress: bool = False, on_progress: Callable[[int, int], None]|None = None
) -> list[dict[str, Path]]:
    '''
    Get images for each card, either by loading from IMAGE_PATH if it exists 
    and then asynchronously downloading and saving the image otherwise. 
    Set up a progress bar to display the downloads.

    If any images can't be found, the rest are still downloaded and saved, so that they
    don't need to be downloaded again, before raising MissingImagesException.

    Args:
        cards (list of Card): list of objects containing card information.
        show_progress (bool): Show progress bars. Only one call can do so at a time.
        on_progress (Callable): Called with the number of images found so far, and the total

    Returns:
        (list[dict]): List of card ids mapped to the paths of their images
    '''

    progress_args = [
        SpinnerColumn(),
        TextColumn('[bold blue]{task.fields[name]}'),
        BarColumn(),
        DownloadColumn(),
        TimeRemainingColumn()
    ]

    semaphore = asyncio.Semaphore(params.max_simultaneous_downloads)

    async with aiohttp.ClientSession() as session:
        with Progress(*progress_args, transient=True, disable=not show_progress) as progress:
            tasks = []
            # Cards can share an image, only get it once
            unique_cards = list({card.id: card for card in cards}.values())

            for card in unique_cards:
                task_id = progress.add_task(card.name, name=card.name, visible=False)
                tasks += create_task(session, semaphore, card, progress, task_id)

            found = 0

            async def report_when_found(task: Coroutine) -> dict[str, Path]:
                nonlocal found
                result = await task
                found += 1
                if on_progress is not None:
                    on_progress(found, len(unique_cards))
                return result

            results = await asyncio.gather(*map(report_when_found, tasks), return_exceptions=True)

    errors = {
        f'{card.name} ({card.id})': result
        for card, result in zip(unique_cards, results)
        if isinstance(result, BaseException)
    }
    if errors:
        raise exceptions.MissingImagesException(errors)

    return results


def get_card_images(
    cards: list[Card], show_progress: bool = False, on_progress: Callable[[int, int], None]|None = None
) -> dict[str, Path]:
    '''
    Entry point for script

    Args:
        cards (list[Card]): list of objects containing card data
        show_progress (bool): Show progress bars in the terminal
        on_progress (Callable): Called with the number of images found so far, and the total

    Returns:
        (dict[str, Path]): Mapping of card ID to path of card image

    '''
    card_images = asyncio.run(find_images(cards, show_progress, on_progress))
    card_images_flattened = {name: img for d in card_images for name, img in d.items()}

    return card_images_flattened
