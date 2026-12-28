import argparse
import json
from dataclasses import fields
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

import src.params as params
from frontend.custom_images import CustomImages
from frontend.jobs import Jobs
from src.card import Card, CustomImage
from src.cli import create_parser
from src.core import Project, add_custom_images, read_project
from src.exceptions import InvalidOptionsException, InvalidProjectException, PageMakerException
from src.options import Options
from src.preview import describe_pages

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1000 ** 2
jobs = Jobs()
custom_images = CustomImages()

# Of each custom image
MAX_COPIES = 999
MAX_TRIM = 20 # mm

SLIDERS = {
    'spacing': {'min': 0, 'max': 2, 'step': 0.05, 'unit': 'mm'},
    'bleed': {'min': 0, 'max': 5, 'step': 0.005, 'unit': 'mm'},
    'brightness_adjust': {'min': 0, 'max': 2, 'step': 0.05, 'unit': ''},
    'crop_mark_size': {'min': 0, 'max': 2, 'step': 0.05, 'unit': 'mm'},
}

def get_args_from_parser(parser: argparse.ArgumentParser) -> dict[str, dict[str, str]]:

    spec = {}

    arg_names = [action.dest for action in parser._actions]
    for action in parser._actions:
        if action.dest == 'help':
            continue

        field = {
            'default': action.default,
            'name': action.dest.replace('_', '-'),
            'hover': action.help
        }

        if action.choices:
            field['type'] = 'select'
            field['opts'] = action.choices

        elif isinstance(action, argparse._StoreTrueAction) or isinstance(action, argparse._StoreFalseAction):
            field['type'] = 'checkbox'

        else:
            if not action.dest.endswith('_x') and not action.dest.endswith('_y'):
                field['type'] = 'range'
                field.update(SLIDERS[action.dest])

        if f'{action.dest}_x' in arg_names and f'{action.dest}_y' in arg_names:
            field['type'] += ' split' 

        spec[action.dest] = field

    return spec


def get_options_from_form() -> Options:
    '''Options is what decides which fields there are, so new ones only need adding there and to the parser'''
    options = {}

    for field in fields(Options):
        name = field.name.replace('_', '-')
        value = request.form.get(name)

        if field.type is bool:
            # Checkboxes are only sent if they are ticked
            options[field.name] = value is not None
        elif value is None:
            continue
        elif field.type is str:
            options[field.name] = value
        elif name[-2:] in ('-x', '-y') and f'separate-{name[:-2]}' not in request.form:
            continue
        else:
            try:
                options[field.name] = float(value)
            except ValueError:
                raise InvalidOptionsException(f'{field.name} must be a number.')

    return Options(**options)


def get_custom_images_from_form() -> list[CustomImage]:
    try:
        images = [CustomImage(**image) for image in json.loads(request.form.get('custom-images', '[]'))]
        valid = all(
            isinstance(image.file_name, str)
            and isinstance(image.back_of, str|None)
            and type(image.copies) is int and 1 <= image.copies <= MAX_COPIES
            and type(image.trim) in (int, float) and 0 <= image.trim <= MAX_TRIM
            for image in images
        )
    except (ValueError, TypeError):
        valid = False

    if not valid:
        raise InvalidProjectException('Unable to understand how to use the custom images.')
    return images


def get_project_from_form() -> Project|None:
    '''The chosen deck with any custom images added, or None if no deck is chosen'''
    deck = request.files.get('deck')
    if deck is None:
        return None

    return add_custom_images(read_project(deck), get_custom_images_from_form(), custom_images.path)


def example_project() -> Project:
    '''Something to show in the preview before a deck is chosen. Has backs, so that bleed is visible.'''
    image_path = Path(app.static_folder) / 'vma-4-black-lotus.png'

    def side(name: str, slots: list[str]) -> Card:
        return Card(len(slots), slots, name, id='example', image_path=image_path, is_custom=True)

    # Enough to fill any page
    slots = [str(i) for i in range(500)]
    return Project([side('Black Lotus', slots)], [side('Back', slots)], side('Back', ['-1']))


@app.errorhandler(PageMakerException)
def show_page_maker_exception(e: PageMakerException):
    return jsonify(error=str(e)), 400


@app.errorhandler(HTTPException)
def show_http_exception(e: HTTPException):
    return jsonify(error=e.description), e.code


@app.get('/')
def index():
    return render_template('base.html', page_kwargs=get_args_from_parser(create_parser()), max_copies=MAX_COPIES, max_trim=MAX_TRIM, params=params)


@app.post('/preview')
def preview():
    options = get_options_from_form()
    project = get_project_from_form()

    if project is None:
        return jsonify(pages=describe_pages(example_project(), options)[:1], deck=None)

    pages = describe_pages(project, options)
    return jsonify(pages=pages, deck={
        'cards': sum(card.copies for card in project.fronts),
        'sheets': sum(not page['name'].endswith('back') for page in pages),
        'fronts': [{'id': card.id, 'name': card.name} for card in project.fronts if not card.is_custom],
    })


@app.post('/custom-images')
def add_custom_image():
    file = request.files.get('image')
    if file is None:
        raise InvalidProjectException('No image was sent.')

    return jsonify(custom_images.add(file.stream, file.filename)), 201


@app.post('/jobs')
def start_job():
    options = get_options_from_form()
    project = get_project_from_form()
    if project is None:
        raise InvalidProjectException('Choose a deck first.')

    return jsonify(jobs.start(project, options).describe()), 202


def get_job(id: str):
    job = jobs.get(id)
    if job is None:
        raise InvalidProjectException('These pages are no longer available. Make them again.')
    return job


@app.get('/jobs/<id>')
def job_status(id: str):
    return jsonify(get_job(id).describe())


@app.get('/jobs/<id>/pages')
def download_pages(id: str):
    job = get_job(id)
    if job.stage != 'done':
        raise InvalidProjectException('The pages are not ready yet.')

    return send_file(job.zip_path, as_attachment=True, download_name='Pages.zip')


if __name__ == "__main__":
    from livereload import Server

    server = Server(app.wsgi_app)
    server.watch('frontend/templates/')
    server.watch('frontend/static/')
    server.serve(port=5000, debug=True)
