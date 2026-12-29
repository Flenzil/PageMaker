class PageMakerException(Exception):
    '''Base of all problems that should be shown to the user, rather than bugs'''

class InvalidOptionsException(PageMakerException):
    '''The chosen options are invalid, or can't be used together'''

class InvalidProjectException(PageMakerException):
    '''The MPCFill xml can't be used'''

class ImageException(PageMakerException):
    '''A card image is damaged, missing or can't be downloaded'''

class MissingImagesException(ImageException):
    def __init__(self, errors: dict[str, Exception]):
        reasons = '\n'.join(f'  {name}: {error}' for name, error in errors.items())
        super().__init__(f'Unable to get images for {len(errors)} card(s):\n{reasons}')

class SearchException(PageMakerException):
    '''Unable to search for cards'''

# Used internally to choose how to continue a download
class QuotaExceededException(Exception):
    pass

class ConfirmationNeededException(Exception):
    pass

class NoImageDataException(Exception):
    pass
