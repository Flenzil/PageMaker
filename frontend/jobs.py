import logging
import secrets
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from src.core import Project, build_pages
from src.exceptions import PageMakerException
from src.options import Options

logger = logging.getLogger(__name__)

# How long finished pages can be downloaded for
KEEP_SECONDS = 60 * 60


class Job:
    '''
    Pages being made in the background

    Attributes:
        stage (str): waiting, images, pages, zipping, done or failed
        done (int): Number of images or pages that are finished
        total (int): Total number of images or pages
        error (str|None): What went wrong, if failed
        zip_path (Path): Where the pages are once done
    '''
    def __init__(self) -> None:
        self.id = secrets.token_urlsafe(16)
        self.directory = tempfile.TemporaryDirectory(prefix='page_maker_')
        self.zip_path = Path(self.directory.name) / 'Pages.zip'
        self.error = None
        self.finished_at = None
        self.set_progress('waiting', 0, 0)

    def set_progress(self, stage: str, done: int, total: int) -> None:
        self.stage = stage
        self.done = done
        self.total = total

    def run(self, project: Project, options: Options) -> None:
        try:
            pages = build_pages(
                project, options, Path(self.directory.name) / 'pages', on_progress=self.set_progress
            )

            self.set_progress('zipping', 0, 0)
            # Pages are already compressed, so are only stored
            with zipfile.ZipFile(self.zip_path, 'w') as z:
                for page in pages:
                    z.write(page, page.name)
                    page.unlink()

            self.set_progress('done', 1, 1)

        except PageMakerException as e:
            self.fail(str(e))

        except Exception:
            logger.exception('Unable to make pages')
            self.fail('Something went wrong while making the pages.')

        finally:
            self.finished_at = time.time()

    def fail(self, error: str) -> None:
        self.error = error
        self.set_progress('failed', 0, 0)

    def describe(self) -> dict:
        return {'id': self.id, 'stage': self.stage, 'done': self.done, 'total': self.total, 'error': self.error}


class Jobs:
    '''Runs one job at a time, as each already uses several threads and a lot of memory'''
    def __init__(self) -> None:
        self.jobs = {}
        self.executor = ThreadPoolExecutor(max_workers=1)

    def start(self, project: Project, options: Options) -> Job:
        self.remove_old()
        job = Job()
        self.jobs[job.id] = job
        self.executor.submit(job.run, project, options)
        return job

    def get(self, id: str) -> Job|None:
        return self.jobs.get(id)

    def remove_old(self) -> None:
        for job in list(self.jobs.values()):
            if job.finished_at is not None and time.time() - job.finished_at > KEEP_SECONDS:
                del self.jobs[job.id]
                job.directory.cleanup()
