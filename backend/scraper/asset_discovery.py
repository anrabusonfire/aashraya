"""Validate new document origins encountered on an enrolled source's real detail page."""
import copy
from pathlib import PurePosixPath
from urllib.parse import urlsplit
from django.db import transaction
from .models import SourceConfig
from .fetcher import Fetcher, approved_address
from .archive import blob_path
from .extractors.formats import sniff, ExtractionError
from .errors import ScraperError


def fetch_linked_asset(fetcher, source, url, force=False):
    try:
        return fetcher.fetch(url, 'asset', force=force)
    except ScraperError as exc:
        if exc.code != 'UNSAFE_URL' or urlsplit(url).hostname in source.allowed_hosts:
            raise
        latest = source.setups.first()
        if not latest or latest.state != 'active':
            raise
    directory = str(PurePosixPath(urlsplit(url).path).parent).rstrip('/') + '/'
    if directory == '/' or '%' in directory or any(part in ['.', '..'] for part in directory.split('/')):
        raise ScraperError('ATTACHMENT_SCOPE_UNCLEAR', 'External attachment needs a narrow document directory.')
    scope = {'host': urlsplit(url).hostname, 'path_prefix': directory}
    probe = copy.copy(source); probe.asset_scopes = list(source.asset_scopes) + [scope]
    approved_address(url, probe)
    result = Fetcher(probe, fetcher.job).fetch(url, 'asset', force=force)
    try:
        sniff(blob_path(result.blob))
    except ExtractionError as exc:
        raise ScraperError(exc.code, 'External attachment is not a supported document.')
    with transaction.atomic():
        locked = SourceConfig.objects.select_for_update().get(pk=source.pk)
        if not locked.enabled or locked.website.deleted_at:
            raise ScraperError('SOURCE_DISABLED', 'Website was paused while inspecting its attachment.')
        if scope not in locked.asset_scopes:
            if len(locked.asset_scopes) >= 64:
                raise ScraperError('ATTACHMENT_SCOPE_LIMIT', 'Review the source attachment locations before adding more.')
            locked.asset_scopes = list(locked.asset_scopes) + [scope]; locked.save(update_fields=['asset_scopes'])
        source.asset_scopes = locked.asset_scopes
    return result
