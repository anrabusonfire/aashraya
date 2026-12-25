from django.db import migrations


def disable_periodic_jobs(apps,schema_editor):
    Job=apps.get_model('scraper','Job')
    pending=Job.objects.filter(status__in=['queued','retry'])
    pending.filter(kind='scan_listing',payload__mode__in=['incremental','backfill']).update(
        status='cancelled',error_code='PERIODIC_CRAWLING_DISABLED',error_message='Prototype uses one-time website ingestion.')
    pending.filter(key__startswith='recheck:').update(status='cancelled',error_code='PERIODIC_CRAWLING_DISABLED')
    pending.filter(kind='fetch_document',document__last_fetch_at__isnull=False).exclude(payload__has_key='initial_pass').update(
        status='cancelled',error_code='PERIODIC_CRAWLING_DISABLED')


class Migration(migrations.Migration):
    dependencies=[('scraper','0002_automatic_website_setup')]
    operations=[migrations.RunPython(disable_periodic_jobs,migrations.RunPython.noop)]
