from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Callable, Iterable

import src.card_maker as card_maker
import src.get_images as get_images
import src.params as params
from src.card import Card, CustomImage
from src.options import Options
from src.page_maker import make_pages

'''
Entry point for anything that makes pages, such as the command line or a web server.

Nothing here reads from or writes to the terminal, unless show_progress is used. Problems that the
user can fix are raised as subclasses of PageMakerException.

    project = read_project(xml_file)
    page_paths = build_pages(project, Options(quality='medium'), output_dir)
'''


@dataclass
class Project:
    '''
    Contents of an MPCFill project

    Attributes:
        fronts (list[Card]): Front sides of the cards
        backs (list[Card]): Back sides, matched to the fronts by their slots
        generic_back (Card): Back side for cards that don't have their own
    '''
    fronts: list[Card]
    backs: list[Card]
    generic_back: Card


def read_project(xml_file) -> Project:
    '''Read project from the path of, or an open, MPCFill xml file'''
    fronts, backs, generic_back = card_maker.get_cards_info_from_xml(xml_file)
    return Project(fronts, backs, generic_back)


def add_custom_images(project: Project, images: Iterable[CustomImage], image_dir: Path|None = None) -> Project:
    '''
    Add the user's own images to a project.

    Args:
        project (Project): Project to add to, which isn't changed
        images (Iterable[CustomImage]): Images to add, and how to use them
        image_dir (Path|None): Folder containing the images, CUSTOM_IMAGE_PATH if None
    '''
    fronts, backs = card_maker.create_custom_cards(
        images, project.fronts, project.backs, image_dir or params.CUSTOM_IMAGE_PATH
    )
    replaced = {slot for front in fronts for slot in front.slots}
    project_fronts = card_maker.remove_slots(project.fronts, replaced)
    # Custom backs come first so that they replace any existing back for the same slots
    return Project(project_fronts + fronts, backs + project.backs, project.generic_back)


def build_pages(
    project: Project,
    options: Options,
    output_dir: Path,
    custom_images: Iterable[CustomImage] = (),
    custom_image_dir: Path|None = None,
    show_progress: bool = False,
    on_progress: Callable[[str, int, int], None]|None = None
) -> list[Path]:
    '''
    Make the pages of a project, downloading any images that aren't already in IMAGE_PATH.

    Args:
        project (Project): Cards to place on the pages
        options (Options): How to make the pages
        output_dir (Path): Folder to save the pages to, created if needed. Use a different one for each
                           call that can happen at the same time.
        custom_images (Iterable[CustomImage]): The user's own images to add as cards
        custom_image_dir (Path|None): Folder containing those images
        show_progress (bool): Show progress of downloads in the terminal
        on_progress (Callable): Called with 'images' or 'pages', how many of them are done, and the total

    Returns:
        (list[Path]): Pages in printing order, followed by the .pdf if options.save_as_pdf is set
    '''
    def progress_of(stage: str) -> Callable[[int, int], None]|None:
        return None if on_progress is None else partial(on_progress, stage)

    project = add_custom_images(project, custom_images, custom_image_dir)

    generic_back = project.generic_back if options.use_generic_card_backs else None

    sides = project.fronts + project.backs + ([generic_back] if generic_back is not None else [])
    image_paths = get_images.get_card_images(sides, show_progress, progress_of('images'))
    card_maker.assign_image_paths_to_cards(sides, image_paths)
    get_images.trim_image_cache(keep=image_paths.values())

    cards = card_maker.combine_and_sort(project.fronts, project.backs, generic_back)

    return make_pages(options, cards, output_dir, progress_of('pages'))
