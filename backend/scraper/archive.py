import hashlib
import os
import re
import tempfile
from pathlib import Path
from django.conf import settings
from .errors import ScraperError
from .models import Blob

def root():
    directory=Path(settings.SCRAPER_ARCHIVE_ROOT).resolve()
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    return directory

def blob_path(blob):
    digest=blob.sha256 if isinstance(blob,Blob) else str(blob)
    if not re.fullmatch('[a-f0-9]{64}',digest):raise ScraperError('STORAGE_FAILURE','Invalid archive key.')
    return root()/'blobs'/digest[:2]/digest

def archive_stream(chunks,limit,mime=''):
    directory=root()
    fd,name=tempfile.mkstemp(prefix='incoming-',dir=directory)
    sha=hashlib.sha256();length=0
    try:
        with os.fdopen(fd,'wb') as stream:
            for chunk in chunks:
                length+=len(chunk)
                if length>limit:raise ScraperError('SIZE_LIMIT','Response exceeds configured byte limit.')
                sha.update(chunk);stream.write(chunk)
            stream.flush();os.fsync(stream.fileno())
        digest=sha.hexdigest();target=blob_path(digest)
        target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        if target.exists():
            with target.open('rb') as existing:
                matches=target.stat().st_size==length and hashlib.file_digest(existing,'sha256').hexdigest()==digest
            if not matches:
                raise ScraperError('STORAGE_FAILURE','Existing archive integrity mismatch.')
            os.unlink(name)
        else:
            os.chmod(name,0o600);os.replace(name,target)
        blob,_=Blob.objects.get_or_create(sha256=digest,defaults={'storage_key':f'blobs/{digest[:2]}/{digest}','byte_size':length,'media_type':mime})
        return blob
    finally:
        if os.path.exists(name):os.unlink(name)

def archive_bytes(data,mime=''):
    return archive_stream([data],max(len(data),1),mime)
