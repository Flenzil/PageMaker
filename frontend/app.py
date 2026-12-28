from flask import Flask, render_template, request, send_file
from livereload import Server
import argparse
from pathlib import Path
from src.cli import create_parser, parse_options
from src.core import build_pages, read_project
from src.exceptions import PageMakerException

import io
import tempfile
import zipfile

app = Flask(__name__)

SLIDERS = {
    'spacing': {'min': 0, 'max': 2, 'step': 0.1, 'unit': 'mm'},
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


def extract_args_from_page(page_kwargs: dict) -> list[str]:
    args = []
    form = request.form

    for kwarg in page_kwargs:
        kwarg = kwarg.replace('_', '-')
        args.append(f'--{kwarg}')
        form_value = form.get(kwarg)

        if '-x' in kwarg or '-y' in kwarg:
            if form.get(f'separate-{kwarg[:-2]}') is None:
                args.pop()
                continue

        if form_value == 'True':
            continue

        if form_value is None:
            args.pop()
            continue

        args.append(f'{form_value}')

    return args


@app.route('/', methods=['GET', 'POST'])
def index():
    page_kwargs = get_args_from_parser(create_parser())

    if request.method == 'POST':

        args = extract_args_from_page(page_kwargs)
        xml = request.files['uploaded_xml']

        try:
            # Exits on invalid combinations of options, which would otherwise stop the server
            options = parse_options(args)
        except SystemExit:
            return 'Invalid combination of options. Note that .pdf output is only available for A4.', 400

        buffer = io.BytesIO()
        with tempfile.TemporaryDirectory() as output_dir:
            try:
                pages = build_pages(read_project(xml), options, Path(output_dir))
            except PageMakerException as e:
                return str(e), 400, {'Content-Type': 'text/plain'}

            with zipfile.ZipFile(buffer, 'w') as z:
                for page in pages:
                    z.write(page, page.name)
        buffer.seek(0)

        return send_file(
            buffer,
            as_attachment=True,
            download_name='Pages.zip',
            mimetype='application/zip'
        )
    
    return render_template('base.html', page_kwargs=page_kwargs)


if __name__ == "__main__":
    server = Server(app.wsgi_app)
    server.watch('frontend/templates/')
    server.watch('frontend/static/')
    server.serve(port=5000, debug=True)
    
