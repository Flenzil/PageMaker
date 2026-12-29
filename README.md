# PageMaker

PageMaker is a Python script that formats MTG cards into printable pages. Designed to work with MPCFill, it supports double sided card layouts. Very flexible in page layouts and page sizes.

## Features
- Automatically download card images from `.xml` data.
- Automatically arranges cards into a grid on standard paper sizes (e.g `A4`, `B5`, `C3` etc.)
- Supports double sided cards and can optionally include generic back on every card.
- Limited support for cards from other sources - just pop them into the `data/custom images` folder.
- Outputs pages into .jpg image files or optionally as a single `.pdf` (currently only available for `A4` page size due to size limitations on the `.pdf` format).
- Flexible page layout; allows you to control the spacing, margins, bleed and image brightness.

## Requirements
- `python 3.10+`
- `pillow 11.3.0+`
- `aiohttp 3.12.14+`
- `aiofiles 24.1.0+`
- `questionary 2.1.0+`
- `rich 14.0.0+`
- `fpdf2 2.8.4+`

Install dependencies with:
```
pip install -r requirements.txt
```

## Usage
1. Download `cards.xml` from your MPCFIll project and put it into `data/xml`.
2. Put any extra card images you'd like added to the pages into the `data/custom images` folder.
3. Navigate to the `PageMaker/` folder in the command line
4. Run the script:

Linux:
```
python3 -m src.main
```

Windows:
```
python -m src.main
```


If there any images in `data/custom images`, a prompt will appear asking if you want to add the 
images found there to the project as front side or back side cards. If back side is chosen, a prompt
will then appear asking which card will the be the front side of that card, producing a list of 
all cards found in `cards.xml` as well as other images inside `data/custom images`. You can
even replace the back sides of cards that already have a back in `cards.xml`.

Then it will download any missing images of cards in `cards.xml` into `data/images`, creating the 
folder if necessary. Images are kept there, so cards that were used before don't need to be downloaded
again. Once they take up more than 5GB, the least recently used are removed. This limit is
`image_cache_max_gb` in `params.py`. It is always safe to empty the folder yourself between runs.

Developers can create a `params_local.py` in the `src` folder to override parameters in `params.py` without overwriting the original.

### Web page
There is also a web page, with a preview of the pages. Click on a card in it to change the number of copies, the picture on either side, or to remove it:
```
python3 -m frontend.app
```

Then open http://127.0.0.1:5000 and drop your `cards.xml` onto it, along with any images of your own. Or start
without an xml: "Add cards" searches the images of MPCFill and adds both sides of two-sided cards, and "Save deck" saves the result as an xml.
The names that are suggested while searching are ordered by how much they are played and how well they fit the deck. For this, about
25 MB of card data is downloaded from Scryfall once a week. The preview gets small versions of the
card images straight from Google Drive.

### Docker
Docker can be used instead of installing Python and the dependencies. Build the image once, and again after updating the code:
```
docker build -t page-maker .
```

Then run it from the `PageMaker/` folder, adding any optional arguments to the end:
```
mkdir -p pages
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/data:/page_maker/data" -v "$PWD/pages:/page_maker/pages" page-maker -q medium
```

The `-v` options share the `data` and `pages` folders with the container, `-it` allows it to ask about custom images and `--user` makes sure that you own the pages it creates.

## Optional Arguments
|Long Argument|Short Argument|Description|Default|
|:-----------:|:------------:|:---------:|:-----:|
|--quality    |    -q        |Output image quality: `max` (1200 dpi), `high` (800 dpi), `medium` (600 dpi), `low` (300 dpi). Most MPCFill images are around 800 dpi, so `max` only helps for larger images.| `high` |
|--spacing    |-s            |Horizontal and vertical space between cards on the page.| `0.15mm` |
|--spacing-x    |-sx            |Horizontal space between cards on the page. Uses --spacing if not supplied.| `None` |
|--spacing-y    |-sy           |Vertical space between cards on the page. Uses --spacing if not supplied.| `None` |
|--bleed    |-b            | Bleed around each card. MPCFill cards have 1/8" (3.175mm) of bleed. | `3.175mm` |
|--bleed-x    |-bx            |Bleed in the x direction. Uses --bleed if not supplied| `None` |
|--bleed-y    |-by            |Bleed in the y direction. Uses --bleed if not supplied| `None` |
|--page-size    |-p            |ISO 216 paper size to use. Supports `A`, `B` and `C` paper from `A0` - `A7`| `"a4"` |
|--use-generic-card-backs    |            |Use a generic card back for cards without a back side.| `False` |
|--brightness-adjust    |            |Brightness multiplier to apply to each card image.| `1.0` |
|--crop-mark-size    |            |Size of crop marks shown when bleed is retained. Useful for cutting alignment.| `0.75mm` |
|--never-use-bleed    |            |Never add bleed to any card| `False` |
|--always-use-bleed   |            |Always add bleed to every card| `False` |
|--save-as-pdf   |            |Save images as a single `.pdf` file rather than separate `.jpg` images| `False` |
|--collate-back-pages   |            |Place each back page directly after its front page in the `.pdf`, instead of all at the end.| `False` |


Example:

```
python3 -m src.main -q medium -bx 1 --use-generic-card-backs
```

## Using PageMaker from other code
`src/core.py` makes pages without using the terminal, for example from a web server:

```python
from pathlib import Path

from src.core import build_pages, read_project
from src.exceptions import PageMakerException
from src.options import Options

try:
    project = read_project('cards.xml')  # or an open file
    pages = build_pages(project, Options(quality='medium', page_size='a4'), Path('output'))
except PageMakerException as e:
    print(e)  # a message that can be shown to the user
```

- `Options` has the same options and defaults as the command line.
- `pages` lists the saved files in printing order.
- Use a different output folder for each call that can happen at the same time. Downloaded images are shared in `data/images`.
- To add custom images, pass `custom_image_dir` and `custom_images`, a list of `CustomImage` from `src/card.py`. Each is a new card, or replaces the back (`back_of`) or front (`front_of`) of another. Set `copies` to how many there should be, or to how many copies of the other card to change. Set `trim` to how many mm of artwork there are around the card, such as 3.175 for the usual 1/8" of bleed.

## Installation
Git:
```
git clone https://github.com/Flenzil/PageMaker
```

