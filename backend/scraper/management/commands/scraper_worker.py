import json
import signal
import time
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.db import close_old_connections
from django.utils import timezone
from scraper.jobs import claim,finish,Heartbeat
from scraper.models import SourceConfig
from scraper.pipeline import execute
from scraper.errors import ScraperError

class Command(BaseCommand):
    help='Run bounded fetch or extraction jobs with durable leases and heartbeats.'
    def add_arguments(self,p):p.add_argument('--queue',choices=['fetch','extract','model'],required=True);p.add_argument('--once',action='store_true');p.add_argument('--limit',type=int,default=0);p.add_argument('--raise-errors',action='store_true',help='Developer terminal only: re-raise failures after recording job outcome.')
    def handle(self,*args,**o):
        self.stopping=False
        def stop(*args):self.stopping=True
        signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
        if not settings.SCRAPER_ENABLED:
            self.stdout.write('SCRAPER_ENABLED=false: worker is idle.')
            if o['once'] or o['limit']:return
            while not self.stopping:time.sleep(1)
            return
        completed=0
        while not self.stopping:
            close_old_connections();job=claim(o['queue'])
            if not job:
                if o['once'] or o['limit']:break
                time.sleep(1);continue
            error=None
            try:
                with Heartbeat(job):execute(job)
                if job.kind!='extract_schemes':SourceConfig.objects.filter(pk=job.source_id).update(failure_count=0,last_error='')
            except Exception as exc:
                error=exc
                if isinstance(exc,ScraperError) and job.kind!='extract_schemes':
                    source=SourceConfig.objects.get(pk=job.source_id)
                    source.failure_count+=1;source.last_error=exc.code
                    if source.failure_count>=3:source.pause_until=timezone.now()+timedelta(minutes=30)
                    source.save()
            finally:
                finish(job,error)
                self.stdout.write(json.dumps({'job_id':str(job.pk),'source_id':str(job.source_id),'stage':job.kind,'result':getattr(error,'code','INTERNAL_FAILURE') if error else 'done'}))
                close_old_connections()
            completed+=1
            if error and o['raise_errors']:raise error
            if o['once'] or (o['limit'] and completed>=o['limit']):break
