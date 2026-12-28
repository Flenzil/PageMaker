import io
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import src.params as params
from frontend.app import app
from tests.test_core import XML


class TestFrontend(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.image_path = Path(temp_dir.name)
        for colour in ('red', 'green', 'blue'):
            Image.new('RGB', (300, 420), colour).save(self.image_path / f'{colour} ({colour}).png')

        patcher = patch.object(params, 'IMAGE_PATH', self.image_path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, url, deck=XML, **options):
        data = {name.replace('_', '-'): value for name, value in options.items()}
        if deck is not None:
            data['deck'] = (io.BytesIO(deck.encode()), 'deck.xml')
        return self.client.post(url, data=data)

    def wait_for_job(self, **options):
        job = self.post('/jobs', quality='low', **options).json
        deadline = time.time() + 30
        while job['stage'] not in ('done', 'failed') and time.time() < deadline:
            time.sleep(0.05)
            job = self.client.get(f"/jobs/{job['id']}").json
        return job

    def test_index(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_example_preview(self):
        response = self.post('/preview', deck=None).json
        self.assertIsNone(response['deck'])
        self.assertEqual(len(response['pages'][0]['cards']), 9)

    def test_deck_preview(self):
        response = self.post('/preview').json
        self.assertEqual(response['deck'], {'cards': 2, 'sheets': 1})
        self.assertEqual([page['name'] for page in response['pages']], ['1', '1 back'])

    def test_options_are_used(self):
        def first_card(**options):
            return self.post('/preview', **options).json['pages'][0]['cards'][0]

        default = first_card()
        self.assertLess(first_card(page_size='a3')['width'], default['width'])
        self.assertLess(first_card(bleed='0')['width'], default['width'])
        # Only used if they are set to be separate
        self.assertEqual(first_card(bleed_x='0')['width'], default['width'])
        self.assertLess(first_card(bleed_x='0', separate_bleed='True')['width'], default['width'])

    def test_errors(self):
        for reason, options in (
            ('only available for A4', {'page_size': 'a3', 'save_as_pdf': 'True'}),
            ('must be a number', {'bleed': 'lots'}),
            ('not a valid xml file', {'deck': 'not xml'}),
        ):
            with self.subTest(reason=reason):
                response = self.post('/preview', **options)
                self.assertEqual(response.status_code, 400)
                self.assertIn(reason, response.json['error'])

        self.assertIn('Choose a deck', self.post('/jobs', deck=None).json['error'])
        self.assertIn('no longer available', self.client.get('/jobs/unknown/pages').json['error'])

    def test_make_pages(self):
        job = self.wait_for_job(save_as_pdf='True')
        self.assertEqual((job['stage'], job['error']), ('done', None))

        with self.client.get(f"/jobs/{job['id']}/pages") as response:
            with zipfile.ZipFile(io.BytesIO(response.data)) as pages:
                self.assertEqual(pages.namelist(), ['1.jpg', '1_back.jpg', 'cards.pdf'])

    def test_failed_job_gives_reason(self):
        with patch('frontend.jobs.build_pages', side_effect=OSError('secret detail')):
            with self.assertLogs('frontend.jobs', 'ERROR'):
                job = self.wait_for_job()

        self.assertEqual(job['stage'], 'failed')
        self.assertNotIn('secret', job['error'])


if __name__ == '__main__':
    unittest.main()
