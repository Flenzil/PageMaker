import json
import threading
from dataclasses import fields
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_file
from werkzeug.exceptions import HTTPException

import src.params as params
from frontend.custom_images import CustomImages
from frontend.jobs import Jobs
from src.card import Card, CustomImage
from src.card_maker import combine_front_and_backs
from src.core import Project, add_custom_images, read_project
from src.exceptions import InvalidOptionsException, InvalidProjectException, PageMakerException
from src.card_names import CardNames
from src.mpcfill import MPCFill
from src.options import Options
from src.preview import describe_pages

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 100 * 1000 ** 2
jobs = Jobs()
custom_images = CustomImages()
mpcfill = MPCFill()
card_names = CardNames()

# Of each custom image
MAX_COPIES = 999
MAX_TRIM = 20 # mm

def get_options_from_form() -> Options:
    '''Fields have the same names as the attributes of Options, apart from use-bleed which decides two of them'''
    options = {}
    use_bleed = request.form.get('use-bleed')

    for field in fields(Options):
        name = field.name.replace('_', '-')
        value = request.form.get(name)

        if field.name in ('always_use_bleed', 'never_use_bleed'):
            options[field.name] = field.name.startswith(f'{use_bleed}_')
        elif field.type is bool:
            options[field.name] = bool(value)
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
            and isinstance(image.front_of, str|None)
            and (image.back_of is None or image.front_of is None)
            and (
                image.slots is None
                or isinstance(image.slots, list) and all(isinstance(slot, str) for slot in image.slots)
            )
            and (image.copies is None or type(image.copies) is int and 1 <= image.copies <= MAX_COPIES)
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
    return render_template(
        'base.html', defaults=Options(), qualities={name: name for name in params.card_widths},
        max_copies=MAX_COPIES, max_trim=MAX_TRIM, params=params
    )


@app.post('/deck-sides')
def deck_sides():
    '''
    The sides of the cards in a deck, which custom images can be paired with. The other side is replaced.
    Copies of a card with different backs are separate cards.
    '''
    deck = request.files.get('deck')
    if deck is None:
        raise InvalidProjectException('Choose a deck first.')

    project = read_project(deck)
    sides = []
    for card in combine_front_and_backs(project.fronts, project.backs):
        for side, kept, replaced in (('front', card.front, card.back), ('back', card.back, card.front)):
            if kept is not None:
                sides.append({
                    'side': side,
                    'id': kept.id,
                    'name': kept.name,
                    'slots': card.slots,
                    'replaces': None if replaced is None else replaced.name,
                })
    return jsonify(sides=sides)


@app.post('/preview')
def preview():
    options = get_options_from_form()
    project = get_project_from_form()

    if project is None:
        return jsonify(pages=describe_pages(example_project(), options)[:1], deck=None)

    pages = describe_pages(project, options)
    sheets = [page for page in pages if not page['name'].endswith('back')]
    backs = [page for page in pages if page['name'].endswith('back')]
    return jsonify(pages=pages, deck={
        'cards': sum(card.copies for card in project.fronts),
        'unique': len(project.fronts),
        'two_sided': sum(len(page['cards']) for page in backs),
        'sheets': len(sheets),
        'until_new_page': sum(page['spaces'] for page in sheets),
    })


@app.get('/mpcfill/search')
def search_mpcfill():
    return jsonify(mpcfill.search(request.args.get('query', '')))


@app.post('/card-names')
def suggest_card_names():
    '''Expects the text to complete as query, and the names of the cards in the deck as deck'''
    body = request.get_json(silent=True)
    query, deck = (body.get('query'), body.get('deck')) if isinstance(body, dict) else (None, None)
    if not isinstance(query, str) or not isinstance(deck, list) or not all(isinstance(name, str) for name in deck):
        abort(400)
    return jsonify(names=card_names.suggest(query, deck))


@app.get('/mpcfill/cardback')
def mpcfill_cardback():
    return jsonify(id=mpcfill.get_cardback())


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

    # Otherwise changed templates are only used after starting again
    app.config['TEMPLATES_AUTO_RELOAD'] = True

    # Takes a while the first time, and once a week
    threading.Thread(target=card_names.load, kwargs={'refresh': True}, daemon=True).start()

    server = Server(app.wsgi_app)
    server.watch('frontend/templates/')
    server.watch('frontend/static/')
    server.serve(port=5000, debug=True)
