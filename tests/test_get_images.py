import asyncio
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import ClientSession, web
from PIL import Image
from rich.progress import Progress

import src.exceptions as exceptions
import src.get_images as get_images
import src.params as params
from src.card import Card


def image_bytes():
    buffer = io.BytesIO()
    Image.effect_noise((60, 84), 50).convert('RGB').save(buffer, 'PNG')
    return buffer.getvalue()


class GetImagesTestCase(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.image_path = Path(temp_dir.name) / 'images'
        self.custom_image_path = Path(temp_dir.name) / 'custom images'
        self.image_path.mkdir()
        self.custom_image_path.mkdir()

        patcher = patch.multiple(
            params, IMAGE_PATH=self.image_path, CUSTOM_IMAGE_PATH=self.custom_image_path, MAX_BACKOFF=0
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def make_card(self, id):
        return Card(copies=1, slots=['1'], name=id, id=id, has_bleed=True, image_path=self.image_path / f'{id}.png')


class TestSaveImage(GetImagesTestCase):
    def test_saves_image(self):
        card = self.make_card('a')
        asyncio.run(get_images.save_image(bytearray(b'data'), card))

        self.assertEqual(card.image_path.read_bytes(), b'data')
        self.assertEqual(list(self.image_path.iterdir()), [card.image_path])

    def test_interrupted_save_leaves_no_image(self):
        card = self.make_card('a')
        with patch('os.replace', side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                asyncio.run(get_images.save_image(bytearray(b'data'), card))

        self.assertFalse(card.image_path.exists())


class TestFindImageOnDisk(GetImagesTestCase):
    def test_damaged_download_is_removed(self):
        card = self.make_card('a')
        card.image_path.write_bytes(b'not an image')

        self.assertIsNone(asyncio.run(get_images.find_image_on_disk(card)))
        self.assertFalse(card.image_path.exists())

    def test_damaged_custom_image_is_kept(self):
        card = self.make_card('x')
        card.is_custom = True
        card.image_path = self.custom_image_path / 'mine.png'
        card.image_path.write_bytes(b'not an image')

        with self.assertRaisesRegex(Exception, 'mine.png'):
            asyncio.run(get_images.find_image_on_disk(card))
        self.assertTrue(card.image_path.exists())

    def test_missing_custom_image_is_not_downloaded(self):
        card = self.make_card('x')
        card.is_custom = True

        with self.assertRaisesRegex(Exception, 'not found'):
            asyncio.run(get_images.find_image_on_disk(card))


class TestTrimImageCache(GetImagesTestCase):
    def setUp(self):
        super().setUp()
        patcher = patch.object(params, 'image_cache_max_gb', 250 / 1000 ** 3)
        patcher.start()
        self.addCleanup(patcher.stop)

    def add_file(self, name, hours_old):
        path = self.image_path / name
        path.write_bytes(b'x' * 100)
        used = time.time() - hours_old * 60 * 60
        os.utime(path, (used, used))
        return path

    def trim(self, keep=()):
        get_images.trim_image_cache(keep)
        return sorted(path.name for path in self.image_path.iterdir())

    def test_removes_least_recently_used(self):
        for name, hours_old in (('a', 3), ('b', 5), ('c', 2), ('d', 4)):
            self.add_file(name, hours_old)
        self.assertEqual(self.trim(), ['a', 'c'])

    def test_removes_nothing_within_limit(self):
        self.add_file('a', 1000)
        self.add_file('b', 2000)
        self.assertEqual(self.trim(), ['a', 'b'])

    def test_keeps_images_in_use(self):
        needed = self.add_file('needed', 9)
        self.add_file('old', 8)
        for name in ('recent 1', 'recent 2', 'recent 3'):
            self.add_file(name, 0.5)
        self.assertEqual(self.trim(keep=[needed]), ['needed', 'recent 1', 'recent 2', 'recent 3'])

    def test_removes_interrupted_downloads(self):
        self.add_file('old.part', 2)
        self.add_file('in progress.part', 0)
        self.assertEqual(self.trim(), ['in progress.part'])

    def test_using_an_image_marks_it_as_recent(self):
        card = self.make_card('a')
        card.image_path.write_bytes(image_bytes())
        os.utime(card.image_path, (0, 0))

        asyncio.run(get_images.find_image_on_disk(card))

        self.assertGreater(card.image_path.stat().st_mtime, time.time() - 60)


class TestDownloads(GetImagesTestCase):
    '''Downloads from a local server standing in for Google Drive.

    self.responses maps card ids to a list of responses, given in order: bytes for an image,
    an int for a http status or 'disconnect' to drop the connection.
    '''
    def setUp(self):
        super().setUp()
        self.responses = {}
        self.requests = []

    async def handle_request(self, request):
        id = request.query['id']
        self.requests.append(id)
        response = self.responses[id].pop(0)

        if response == 'disconnect':
            request.transport.close()
            return web.Response()
        if isinstance(response, int):
            return web.Response(status=response)
        return web.Response(body=response, content_type='image/png')

    def run_with_server(self, coroutine_function, *args):
        async def run():
            app = web.Application()
            app.router.add_get('/', self.handle_request)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, '127.0.0.1', 0)
            await site.start()
            port = site._server.sockets[0].getsockname()[1]
            real_get = ClientSession.get

            def local_get(session, url, **kwargs):
                return real_get(session, f"http://127.0.0.1:{port}/?{url.split('?')[1]}", **kwargs)

            try:
                with patch.object(ClientSession, 'get', local_get):
                    return await coroutine_function(*args)
            finally:
                await runner.cleanup()

        return asyncio.run(run())

    def download(self, card):
        async def run():
            async with ClientSession() as session:
                progress = Progress()
                task_id = progress.add_task('', name='')
                return await get_images.download_image(session, card, progress, task_id)

        return self.run_with_server(run)

    def test_temporary_failures_are_retried(self):
        data = image_bytes()
        for failure in (503, 429, 'disconnect', data[:len(data) // 2]):
            with self.subTest(failure=failure if not isinstance(failure, bytes) else 'truncated'):
                self.responses = {'a': [failure, data]}
                self.assertEqual(self.download(self.make_card('a')), data)

    def test_gives_up_after_max_retries(self):
        self.responses = {'a': [503] * 10}
        with self.assertRaisesRegex(Exception, 'Unable to retrieve image for a'):
            self.download(self.make_card('a'))
        self.assertEqual(len(self.requests), params.MAX_DOWNLOAD_RETRIES)

    def test_missing_image_is_not_retried(self):
        self.responses = {'a': [404] * 10}
        with self.assertRaises(Exception):
            self.download(self.make_card('a'))
        self.assertEqual(len(self.requests), 1)

    def test_failures_are_reported_after_other_downloads_finish(self):
        self.responses = {'a': [404], 'b': [image_bytes()], 'c': [404]}
        cards = [self.make_card(id) for id in 'abc']

        with self.assertRaises(exceptions.MissingImagesException) as context:
            self.run_with_server(get_images.find_images, cards)

        self.assertIn('a (a)', str(context.exception))
        self.assertIn('c (c)', str(context.exception))
        self.assertNotIn('b (b)', str(context.exception))
        self.assertTrue(cards[1].image_path.exists())

    def test_shared_image_is_downloaded_once(self):
        self.responses = {'a': [image_bytes()]}
        self.run_with_server(get_images.find_images, [self.make_card('a'), self.make_card('a')])
        self.assertEqual(self.requests, ['a'])


if __name__ == '__main__':
    unittest.main()
