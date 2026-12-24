from django.core.management.base import BaseCommand
from django.utils import timezone
from scraper.models import Job
from scraper.jobs import enqueue

class Command(BaseCommand):
    help='Queue a new attempt for dead jobs; dry run unless --apply. Historical jobs retained.'
    def add_arguments(self,p):p.add_argument('--source',required=True);p.add_argument('--limit',type=int,default=10);p.add_argument('--apply',action='store_true')
    def handle(self,*args,**o):
        for job in Job.objects.filter(source__key=o['source'],status='dead').order_by('-updated_at')[:min(max(o['limit'],1),100)]:
            self.stdout.write(str(job.pk)+' '+job.error_code)
            if o['apply']:enqueue(job.source,job.kind,job.key,queue=job.queue,listing=job.listing,document=job.document,version=job.version,payload=job.payload,priority=job.priority)
