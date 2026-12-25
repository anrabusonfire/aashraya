from django.core.management.base import BaseCommand,CommandError
from scraper.models import SourceConfig,Listing,CrawlRun
from scraper.registry import assert_enabled
from scraper.jobs import enqueue
from scraper.intake import initial_key
import uuid

class Command(BaseCommand):
    help='Queue a controlled scan for an explicitly enabled, reviewed source.'
    def add_arguments(self,p):
        p.add_argument('--key',required=True);p.add_argument('--listing',default='news_notice');p.add_argument('--mode',choices=['initial'],default='initial');p.add_argument('--max-pages',type=int,default=2)
    def handle(self,*args,**o):
        source=SourceConfig.objects.get(key=o['key'])
        try:assert_enabled(source)
        except Exception as exc:raise CommandError(str(exc))
        if not 1<=o['max_pages']<=50:raise CommandError('Page budget must be 1..50.')
        listing=Listing.objects.get(source=source,key=o['listing'])
        generation='manual-'+uuid.uuid4().hex
        job,created=enqueue(source,'scan_listing',initial_key(listing,generation,listing.url),listing=listing,priority=0,
            payload={'mode':'initial','initial_pass':generation,'start_url':listing.url,'max_pages':o['max_pages'],'refresh_existing':True})
        self.stdout.write(f'{"Queued" if created else "Already active"}: {job.pk}')
