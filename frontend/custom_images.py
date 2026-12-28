import secrets
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageOps

from src.card_maker import guess_trim
from src.exceptions import ImageException

# How long images can be used for after adding them
KEEP_SECONDS = 24 * 60 * 60
# Those that browsers can show
EXTENSIONS = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp', 'BMP': '.bmp', 'GIF': '.gif'}


class CustomImages:
    '''
    Stores images that users added on the web page

    Attributes:
        path (Path): Folder containing the images
    '''
    def __init__(self) -> None:
        self.directory = tempfile.TemporaryDirectory(prefix='page_maker_images_')
        self.path = Path(self.directory.name)

    def add(self, file, original_name: str) -> dict:
        '''
        Check and store an image.

        Args:
            file: Open file containing the image
            original_name (str): Only used to tell the user which image can't be used

        Returns:
            (dict): name that it is stored as, which can't be guessed so that it is only known to its
                    owner, and trim, which is only likely to be right
        '''
        self.remove_old()

        try:
            with Image.open(file, formats=list(EXTENSIONS)) as image:
                # Finds images that are damaged further on
                image.load()
                extension = EXTENSIONS[image.format]
                trim = guess_trim(*ImageOps.exif_transpose(image).size)
        except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
            raise ImageException(f'{original_name} is not an image that can be used.') from e

        name = secrets.token_hex(16) + extension
        file.seek(0)
        (self.path / name).write_bytes(file.read())
        return {'name': name, 'trim': trim}

    def remove_old(self) -> None:
        for path in self.path.iterdir():
            if time.time() - path.stat().st_mtime > KEEP_SECONDS:
                path.unlink(missing_ok=True)
