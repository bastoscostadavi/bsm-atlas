"""Serve computed exports alongside the raw data from the pinned release."""
import gzip
from hashlib import file_digest
from pathlib import Path
import shutil
import tempfile

from .snapshot import DOWNLOAD_FILES, OPTIONAL_DOWNLOAD_FILES


PUBLIC_EXPORTS = {**DOWNLOAD_FILES, **{name: OPTIONAL_DOWNLOAD_FILES[name]
                                      for name in ('authors', 'entry-authors')}}


def download_urls(release_links):
    return {**{key: 'downloads/' + filename for key, filename in PUBLIC_EXPORTS.items()},
            # The published CSV and database predate the current calculations.
            **{k: v for k, v in release_links.items() if k not in ('field-catalogue', 'sqlite')}}


def local_files(website, urls):
    """Yield only allowlisted public export paths, never research sidecars."""
    for key, filename in PUBLIC_EXPORTS.items():
        relative = Path('downloads') / filename
        if urls.get(key) == relative.as_posix():
            raw = (website / 'catalogue.json' if key == 'catalogue' else
                   (website / relative).with_suffix(''))
            yield raw, relative


def compressed_exports(website, urls, *, check):
    for raw, relative in local_files(website, urls):
        output = website / relative
        if check:
            with raw.open('rb') as source, gzip.open(output, 'rb') as downloaded:
                if file_digest(source, 'sha256').digest() != file_digest(downloaded, 'sha256').digest():
                    raise ValueError('Stale compressed export: ' + str(relative))
        else:
            with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temp:
                path = Path(temp.name)
            try:
                with raw.open('rb') as source, path.open('wb') as stream:
                    with gzip.GzipFile(fileobj=stream, filename='', mode='wb', mtime=0, compresslevel=6) as gz:
                        shutil.copyfileobj(source, gz, length=1024 * 1024)
                path.chmod(0o644)
                path.replace(output)
            finally:
                path.unlink(missing_ok=True)
