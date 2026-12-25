"""Process website additions once. Never schedule periodic website visits."""
import hashlib
from django.conf import settings
from django.db import transaction
from django.db.models import Q,OuterRef,Subquery
from django.utils import timezone
from core.models import SourceWebsite,DocumentVersion
from .models import SourceConfig, WebsiteSetup, Job
from .jobs import enqueue


def initial_key(listing, generation, url):
    return f'initial:{generation}:{listing.pk}:' + hashlib.sha256(url.encode()).hexdigest()[:24]


@transaction.atomic
def queue_initial_ingestion(source, setup):
    source = SourceConfig.objects.select_for_update().get(pk=source.pk)
    setup = WebsiteSetup.objects.select_for_update().get(pk=setup.pk)
    report = dict(setup.report)
    if report.get('initial_ingestion') or not source.enabled or setup.state != 'active':
        return 0
    count = 0
    for listing in source.listings.filter(enabled=True):
        listing.backfill_url = ''; listing.backfill_complete = False
        listing.save(update_fields=['backfill_url','backfill_complete'])
        _, created = enqueue(source,'scan_listing',initial_key(listing,setup.pk,listing.url),listing=listing,
            priority=0,payload={'mode':'initial','initial_pass':str(setup.pk),'start_url':listing.url,'max_pages':2})
        count += created
    Job.objects.filter(source=source,kind='fetch_document',status='queued',document__last_fetch_at__isnull=True).update(available_at=timezone.now())
    report['initial_ingestion'] = {'state':'queued' if count else 'needs_help','generation':str(setup.pk),
        'queued_at':timezone.now().isoformat(),'sections':count}
    setup.report = report; setup.stage = 'Initial crawl queued; documents will be extracted into PostgreSQL' if count else 'No enabled publication listings were available; review the source configuration'
    setup.save(update_fields=['report','stage'])
    return count


@transaction.atomic
def update_progress(setup_id):
    setup = WebsiteSetup.objects.select_for_update().get(pk=setup_id)
    ingestion = dict(setup.report.get('initial_ingestion',{}))
    if not ingestion or ingestion.get('state') in ['completed','completed_with_errors','needs_help']:
        return
    active = Job.objects.filter(source=setup.source,status__in=['queued','running','retry']).exclude(kind='onboard_website').exclude(
        kind='scan_listing',payload__mode__in=['incremental','backfill']).exclude(key__startswith='recheck:').count()
    ingestion['pending_jobs'] = active
    if active:
        ingestion['state'] = 'running'
        setup.stage = f'Initial crawl/extraction in progress: {active} jobs remaining'
    else:
        failed = Job.objects.filter(source=setup.source,payload__initial_pass=str(setup.pk),status='dead').count()
        latest_status=DocumentVersion.objects.filter(document_id=OuterRef('pk')).order_by('-version_number').values('status')[:1]
        partial = setup.source.website.sourcedocument_set.annotate(latest_status=Subquery(latest_status)).filter(
            Q(latest_status__isnull=True)|Q(latest_status__in=['pending','processing','partial','failed','unsupported'])).count()
        ingestion.update(state='completed_with_errors' if failed or partial else 'completed',
                         completed_at=timezone.now().isoformat(),failed_jobs=failed,incomplete_documents=partial,
                         documents=setup.source.website.sourcedocument_set.count())
        setup.stage = 'Initial ingestion finished; inspect reported extraction errors' if failed or partial else 'Initial ingestion complete; extracted text is stored in PostgreSQL'
    setup.report = {**setup.report,'initial_ingestion':ingestion}; setup.save(update_fields=['report','stage'])


def reconcile_additions():
    """Startup recovery and a database inbox; no HTTP requests happen here."""
    if not settings.SCRAPER_ENABLED:
        return 0
    count = 0
    candidates = SourceWebsite.objects.filter(deleted_at__isnull=True).filter(
        Q(scraper_config__isnull=True)|Q(scraper_config__setups__isnull=True)).exclude(
        scraper_config__status__in=['disabled','blocked']).exclude(scraper_config__status='verified',scraper_config__enabled=False)[:50]
    from .onboarding import start_setup
    for website in candidates:
        with transaction.atomic():
            website = SourceWebsite.objects.select_for_update().get(pk=website.pk)
            source = SourceConfig.objects.filter(website=website).first()
            if source and source.setups.exists():
                continue
            if source and source.status == 'verified':
                if not source.enabled:
                    continue
                setup = WebsiteSetup.objects.create(source=source,input_url=website.base_url,state='active',
                    stage='Resuming verified source for its initial ingestion',report={'checks':{'existing_review':True}})
                count += queue_initial_ingestion(source,setup)
            else:
                _, created = start_setup(website,website.base_url)
                count += created
    for source in SourceConfig.objects.filter(enabled=True,website__deleted_at__isnull=True):
        setup = source.setups.first()
        if setup and setup.state == 'active':
            ingestion=setup.report.get('initial_ingestion')
            if not ingestion:count += queue_initial_ingestion(source,setup)
            if not ingestion or ingestion.get('state') in ['queued','running']:update_progress(setup.pk)
    from .qwen_schemes import queue_pending_versions
    count+=queue_pending_versions()
    return count
