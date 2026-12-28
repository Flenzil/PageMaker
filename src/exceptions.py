class InvalidOptionsException(Exception):
    '''The chosen options are invalid, or can't be used together'''

class QuotaExceededException(Exception):
    def __init__(self):
        super().__init__()
        
class ConfirmationNeededException(Exception):
    def __init__(self):
        super().__init__()

class MissingImagesException(Exception):
    def __init__(self, errors: dict[str, Exception]):
        reasons = '\n'.join(f'  {name}: {error}' for name, error in errors.items())
        super().__init__(f'Unable to get images for {len(errors)} card(s):\n{reasons}')

class NoImageDataException(Exception):
    def __init__(self):
        super().__init__()
