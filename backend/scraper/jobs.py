import random
import threading
import uuid
from datetime import timedelta
from django.db import transaction,IntegrityError,close_old_connections,connection
from django.utils import timezone
from django.db.models import Q
from .models import Job
from .errors import ScraperError

def enqueue(source,kind,key,queue='fetch',**kwargs):
    try:
        with transaction.atomic():return Job.objects.create(source=source,kind=kind,key=key,queue=queue,**kwargs),True
    except IntegrityError:
        return Job.objects.get(key=key,status__in=['queued','running','retry']),False

@transaction.atomic
def claim(queue,job_id=None):
    now=timezone.now()
    expired=Job.objects.select_for_update(skip_locked=True).filter(status='running',lease_until__lt=now)[:50]
    for job in expired:
        obsolete=(job.kind=='scan_listing' and job.payload.get('mode') in ['incremental','backfill']) or job.key.startswith('recheck:')
        job.status='cancelled' if obsolete else 'retry' if job.attempts<job.max_attempts else 'dead'
        job.available_at=now+timedelta(seconds=30);job.lease_token=None;job.lease_until=None;job.error_code='PERIODIC_CRAWLING_DISABLED' if obsolete else 'LEASE_EXPIRED';job.save()
    candidates=Job.objects.select_for_update(skip_locked=True,of=('self',)).filter(queue=queue,status__in=['queued','retry'],available_at__lte=now,source__website__deleted_at__isnull=True).filter(Q(kind__in=['onboard_website','extract_schemes'])|Q(source__enabled=True))
    candidates=candidates.exclude(kind='scan_listing',payload__mode__in=['incremental','backfill']).exclude(key__startswith='recheck:')
    if job_id:candidates=candidates.filter(pk=job_id)
    job=candidates.order_by('priority','available_at','created_at').first()
    if not job:return None
    job.status='running';job.attempts+=1;job.lease_token=uuid.uuid4();job.lease_until=now+timedelta(seconds=180);job.heartbeat_at=now;job.save()
    return job

def assert_lease(job):
    query=Job.objects.filter(pk=job.pk,status='running',lease_token=job.lease_token,lease_until__gt=timezone.now())
    valid=query.select_for_update().first() if connection.in_atomic_block else query.first()
    if not valid:raise ScraperError('STALE_LEASE','Worker lease lost.')

class Heartbeat:
    def __init__(self,job):self.job=job;self.stop_event=threading.Event()
    def __enter__(self):
        def beat():
            while not self.stop_event.wait(30):
                close_old_connections()
                try:
                    now=timezone.now();Job.objects.filter(pk=self.job.pk,lease_token=self.job.lease_token,status='running').update(heartbeat_at=now,lease_until=now+timedelta(seconds=180))
                finally:close_old_connections()
        self.thread=threading.Thread(target=beat,daemon=True);self.thread.start();return self
    def __exit__(self,*args):self.stop_event.set();self.thread.join(timeout=2)

def finish(job,error=None):
    update={'lease_token':None,'lease_until':None,'updated_at':timezone.now()}
    if error:
        code=error.code if isinstance(error,ScraperError) else 'INTERNAL_FAILURE'
        retry=isinstance(error,ScraperError) and error.retryable and job.attempts<job.max_attempts
        seconds=(error.retry_after if getattr(error,'retry_after',None) is not None else [30,120,600,1800,3600][min(job.attempts-1,4)])+random.uniform(0,10)
        update.update(status='retry' if retry else 'dead',error_code=code,error_message=code,available_at=timezone.now()+timedelta(seconds=seconds))
    else:update.update(status='done',error_code='',error_message='')
    Job.objects.filter(pk=job.pk,lease_token=job.lease_token,status='running').update(**update)
