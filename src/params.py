from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
IMAGE_PATH = Path(ROOT / "data/images")
CUSTOM_IMAGE_PATH = Path(ROOT / "data/custom images")
PAGE_PATH = Path(ROOT / "pages")
XML_PATH = Path(ROOT / "data/xml")
CARD_INFO_PATH = Path(ROOT / "data/card_info.json")

# Resolution of cards in pixels
card_width_max = 3000    # 1200 dpi
card_width_high = 2000   # 800 dpi, the size of most MPCFill images
card_width_medium = 1500 # 600 dpi
card_width_low = 750     # 300 dpi

quality_default = 'high'

card_widths = {
    "low": card_width_low,
    "medium": card_width_medium,
    "high": card_width_high,
    "max": card_width_max,
}

# Quality of saved .jpg pages, Pillow recommends no higher than 95
jpeg_quality = 95

# Parameters in millimetres
card_width_in_mm = 63
spacing_default = 0.15
bleed_default = 3.175
margin_x_min = 1
margin_y_min = 1
crop_mark_size_default = 0.75
crop_mark_border_size_default = 0.2

mpcfill_bleed = 3.175 # MPCFill images have a 1/8" = 3.175mm bleed on all sides.
mpcfill_url = 'https://mpcfill.com' # Used to search for cards on the web page.
scryfall_url = 'https://api.scryfall.com' # Used to suggest names of cards, not for images.


# Limits on the page size number i.e the '4' in A4.
MAX_PAGE_SIZE_NUMBER = 7
MIN_PAGE_SIZE_NUMBER = 0
page_size_default = "a4"
page_size_choices = [f'{letter}{number}' for letter in ['a','b','c'] for number in range(MIN_PAGE_SIZE_NUMBER, MAX_PAGE_SIZE_NUMBER + 1)]


# Factor by which images are brightened
brightness_adjust_default = 1.0

# Add the generic magic back to each card
card_backs_default = False

#Collect cards with backs together, to minimise amount of pages that have back sides.
no_aggregate_backs_default = False

#Never add bleed
no_bleed_default = False

#Always add bleed
always_bleed_default = False

# Aggregate images into a single pdf
save_as_pdf_default = False
collate_back_pages_default = False

# Dimension Ratios
card_ratio = 1.3968
card_border_in_mm = 2.3 # Black border on the left and right of most cards, which is 2.2 or 2.5 depending on the frame
page_ratio = 1.4142135623730  # sqrt(2)


# Download paramaters
MAX_DOWNLOAD_RETRIES = 3
MAX_BACKOFF = 30
backoff_mult = 1.5
download_chunk_size = 1024 * 256
max_simultaneous_downloads = 10


# Downloaded images are kept for later runs. Once they take up more than this, the least recently
# used are removed, except those used too recently, as another run may still need them.
image_cache_max_gb = 5
image_cache_min_age = 60 * 60 # seconds

# Amount of threads preparing (decoding and resizing) card images, and how many prepared cards
# can be waiting in memory to be placed on a page
number_of_preparing_workers = 4
max_prepared_cards = 8

# Amount of background workers for saving pages concurrently
number_of_saving_workers = 2
max_pages_in_memory = 2

try:
    from src.params_local import * #NOQA
except ImportError:
    pass
