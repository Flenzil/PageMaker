import io
import json
import tempfile
import time
import unittest
import zipfile
from dataclasses import fields
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import src.params as params
from frontend.app import app
from src.options import Options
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
        page = self.client.get('/').text
        for field in fields(Options):
            # These two are a single choice
            name = 'use-bleed' if field.name.endswith('_use_bleed') else field.name.replace('_', '-')
            with self.subTest(option=field.name):
                self.assertIn(f'name="{name}"', page)

    def test_example_preview(self):
        response = self.post('/preview', deck=None).json
        self.assertIsNone(response['deck'])
        self.assertEqual(len(response['pages'][0]['cards']), 9)

    def test_deck_preview(self):
        response = self.post('/preview').json
        self.assertEqual(response['deck'], {
            'cards': 2,
            'unique': 2,
            'two_sided': 1,
            'sheets': 1,
            'until_new_page': 7,
        })
        self.assertEqual([page['name'] for page in response['pages']], ['1', '1 back'])

    def test_deck_sides(self):
        self.assertEqual(self.post('/deck-sides').json['sides'], [
            {'side': 'front', 'id': 'red', 'name': 'Red', 'slots': ['0'], 'replaces': 'Blue'},
            {'side': 'back', 'id': 'blue', 'name': 'Blue', 'slots': ['0'], 'replaces': 'Red'},
            {'side': 'front', 'id': 'green', 'name': 'Green', 'slots': ['1'], 'replaces': None},
        ])
        self.assertEqual(self.post('/deck-sides', deck=None).status_code, 400)
        self.assertEqual(self.post('/deck-sides', deck='not xml').status_code, 400)

    def test_options_are_used(self):
        def first_card(**options):
            return self.post('/preview', **options).json['pages'][0]['cards'][0]

        default = first_card()
        self.assertLess(first_card(page_size='a3')['width'], default['width'])
        self.assertLess(first_card(bleed='0')['width'], default['width'])
        self.assertLess(first_card(use_bleed='never')['width'], default['width'])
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

    def add_image(self, data):
        return self.client.post('/custom-images', data={'image': (io.BytesIO(data), 'mine.png')})

    def test_custom_images(self):
        added = []
        for size in ((300, 420), (816, 1110)):
            buffer = io.BytesIO()
            Image.new('RGB', size, 'yellow').save(buffer, 'PNG')
            added.append(self.add_image(buffer.getvalue()).json)

        front, back = added
        self.assertEqual([image['trim'] for image in added], [0, 3.175])

        images = json.dumps([
            {'file_name': front['name'], 'back_of': None, 'copies': 4, 'trim': 0},
            {'file_name': back['name'], 'back_of': 'green', 'copies': 1, 'trim': 3.175},
        ])

        response = self.post('/preview', custom_images=images).json
        self.assertEqual(response['deck']['cards'], 6)

        cards = [[card['id'] for card in page['cards']] for page in response['pages']]
        self.assertEqual(cards[0].count(f"custom:{front['name']}"), 4)
        self.assertEqual(cards[1].count(f"custom:{back['name']}"), 1)

        self.assertEqual(self.wait_for_job(custom_images=images)['stage'], 'done')

    def test_unusable_custom_images(self):
        buffer = io.BytesIO()
        Image.effect_noise((300, 420), 50).save(buffer, 'PNG')

        for data in (b'not an image', buffer.getvalue()[:5000]):
            response = self.add_image(data)
            self.assertEqual(response.status_code, 400)
            self.assertIn('mine.png', response.json['error'])

        for images in (
            'junk', '1', '["a.png"]', '[{}]', '[{"file_name": "../a.png"}]', '[{"file_name": "a.png", "copies": 0}]',
            '[{"file_name": "a.png", "copies": 1000000}]', '[{"file_name": "a.png", "trim": -1}]',
            '[{"file_name": "a.png", "back_of": "red", "front_of": "blue"}]', '[{"file_name": "a.png", "slots": "0"}]',
            '[{"file_name": "a.png", "back_of": "red", "slots": ["1"]}]', '[{"file_name": "a.png", "front_of": "red"}]',
            '[{"file_name": "a.png", "back_of": "missing"}]', '[{"file_name": "a.png", "back_of": "red", "copies": 2}]',
        ):
            with self.subTest(images=images):
                self.assertEqual(self.post('/preview', custom_images=images).status_code, 400)

    def test_search_mpcfill(self):
        with patch('frontend.app.mpcfill') as mpcfill:
            mpcfill.search.return_value = {'cards': [], 'total': 0}
            mpcfill.get_cardback.return_value = 'back'
            self.assertEqual(self.client.get('/mpcfill/search?query=sol+ring').json, {'cards': [], 'total': 0})
            mpcfill.search.assert_called_once_with('sol ring')
            self.assertEqual(self.client.get('/mpcfill/cardback').json, {'id': 'back'})

        self.assertEqual(self.client.get('/mpcfill/search').status_code, 400)

    def test_suggest_card_names(self):
        with patch('frontend.app.card_names') as card_names:
            card_names.suggest.return_value = ['Sol Ring']
            response = self.client.post('/card-names', json={'query': 'so', 'deck': ['mox']})
            self.assertEqual(response.json, {'names': ['Sol Ring']})
            card_names.suggest.assert_called_once_with('so', ['mox'])

            for body in ({}, [], {'query': 1, 'deck': []}, {'query': 'a', 'deck': 'b'}, {'query': 'a', 'deck': [1]}):
                self.assertEqual(self.client.post('/card-names', json=body).status_code, 400)

    def test_failed_job_gives_reason(self):
        with patch('frontend.jobs.build_pages', side_effect=OSError('secret detail')):
            with self.assertLogs('frontend.jobs', 'ERROR'):
                job = self.wait_for_job()

        self.assertEqual(job['stage'], 'failed')
        self.assertNotIn('secret', job['error'])


if __name__ == '__main__':
    unittest.main()
