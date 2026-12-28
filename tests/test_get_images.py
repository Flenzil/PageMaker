import asyncio
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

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


class TestGetImageFromDisk(GetImagesTestCase):
    def test_damaged_download_is_removed(self):
        card = self.make_card('a')
        card.image_path.write_bytes(b'not an image')

        self.assertIsNone(asyncio.run(get_images.get_image_from_disk(card)))
        self.assertFalse(card.image_path.exists())

    def test_damaged_custom_image_is_kept(self):
        card = self.make_card('x')
        card.image_path = self.custom_image_path / 'mine.png'
        card.image_path.write_bytes(b'not an image')

        with self.assertRaisesRegex(Exception, 'mine.png'):
            asyncio.run(get_images.get_image_from_disk(card))
        self.assertTrue(card.image_path.exists())


if __name__ == '__main__':
    unittest.main()
