import uuid
from django.db import models
from django.db.models import Q
from django.core.exceptions import ValidationError
from django.utils import timezone

class UUIDModel(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    class Meta: abstract=True

class SourceConfig(UUIDModel):
    website=models.OneToOneField('core.SourceWebsite',on_delete=models.PROTECT,related_name='scraper_config')
    key=models.SlugField(unique=True)
    adapter=models.CharField(max_length=30,choices=[('mofaga_cards','MoFAGA cards'),('mofaga_table','MoFAGA table'),('generic_html','Scoped HTML')],blank=True)
    status=models.CharField(max_length=30,default='needs_verification',choices=[(s,s) for s in ['needs_verification','verified','blocked','disabled']])
    enabled=models.BooleanField(default=False)
    policy_reviewed=models.BooleanField(default=False)
    policy_notes=models.TextField(blank=True)
    allowed_hosts=models.JSONField(default=list)
    asset_scopes=models.JSONField(default=list,blank=True,help_text='Explicit objects: {host, path_prefix}. No wildcards.')
    selectors=models.JSONField(default=dict,blank=True)
    verified_at=models.DateTimeField(null=True,blank=True)
    request_delay=models.PositiveIntegerField(default=3)
    poll_seconds=models.PositiveIntegerField(default=1800)
    failure_count=models.PositiveIntegerField(default=0)
    pause_until=models.DateTimeField(null=True,blank=True)
    last_error=models.CharField(max_length=120,blank=True)
    def __str__(self): return self.key
    def clean(self):
        from .adapters import validate_selectors
        from urllib.parse import urlsplit
        validate_selectors(self.selectors)
        if self.enabled and self.website.deleted_at:
            raise ValidationError('Deleted websites cannot be enabled for scraping.')
        host=urlsplit(self.website.base_url).hostname
        if self.allowed_hosts != [host]: raise ValidationError('Only the exact official website host belongs in allowed_hosts. Use scoped asset approvals for CDNs.')
        for scope in self.asset_scopes:
            if set(scope)!={'host','path_prefix'} or not scope['host'] or any(c in scope['host'] for c in '/*:@') or not scope['path_prefix'].startswith('/') or scope['path_prefix']=='/':
                raise ValidationError('Asset approval needs exact host and a narrow absolute path prefix.')
        if self.enabled and (self.status!='verified' or not self.policy_reviewed or not self.verified_at or not self.adapter or not all(self.selectors.get(k) for k in ['listing_container','item','title','detail_container'])):
            raise ValidationError('Enable only after recorded source/policy/selector verification.')

class Listing(UUIDModel):
    source=models.ForeignKey(SourceConfig,on_delete=models.PROTECT,related_name='listings')
    key=models.SlugField()
    url=models.URLField(max_length=2000)
    kind=models.CharField(max_length=30,default='notice')
    adapter=models.CharField(max_length=30,blank=True)
    selectors=models.JSONField(default=dict,blank=True)
    enabled=models.BooleanField(default=True)
    next_poll_at=models.DateTimeField(default=timezone.now,db_index=True)
    last_attempt=models.DateTimeField(null=True,blank=True)
    last_success=models.DateTimeField(null=True,blank=True)
    backfill_url=models.URLField(max_length=2000,blank=True)
    backfill_complete=models.BooleanField(default=False)
    checkpoint=models.JSONField(default=dict,blank=True)
    next_reconcile_at=models.DateTimeField(default=timezone.now)
    next_backfill_at=models.DateTimeField(default=timezone.now)
    class Meta: constraints=[models.UniqueConstraint(fields=['source','key'],name='unique_source_listing')]
    def __str__(self):return f'{self.source.key}/{self.key}'

class WebsiteSetup(UUIDModel):
    source=models.ForeignKey(SourceConfig,on_delete=models.PROTECT,related_name='setups')
    job=models.OneToOneField('Job',null=True,blank=True,on_delete=models.PROTECT,related_name='website_setup')
    input_url=models.URLField(max_length=2000)
    state=models.CharField(max_length=30,default='queued',db_index=True,choices=[(s,s.replace('_',' ').capitalize()) for s in ['queued','discovering','verifying','active','needs_help','needs_policy','blocked','disabled']])
    stage=models.CharField(max_length=200,default='Waiting for background worker')
    cms=models.CharField(max_length=60,blank=True)
    report=models.JSONField(default=dict,blank=True)
    requested_by=models.ForeignKey('core.User',null=True,blank=True,on_delete=models.SET_NULL)
    created_at=models.DateTimeField(auto_now_add=True)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta: ordering=['-created_at','-id']
    def __str__(self):return f'{self.source.key}: {self.state}'

class ListingDocument(UUIDModel):
    listing=models.ForeignKey(Listing,on_delete=models.PROTECT)
    document=models.ForeignKey('core.SourceDocument',on_delete=models.PROTECT)
    first_seen=models.DateTimeField(auto_now_add=True)
    last_seen=models.DateTimeField(default=timezone.now)
    position=models.PositiveIntegerField(default=0)
    class Meta: constraints=[models.UniqueConstraint(fields=['listing','document'],name='unique_listing_document')]

class DocumentAlias(UUIDModel):
    source=models.ForeignKey(SourceConfig,on_delete=models.PROTECT)
    document=models.ForeignKey('core.SourceDocument',on_delete=models.PROTECT)
    url=models.URLField(max_length=2000)
    class Meta:constraints=[models.UniqueConstraint(fields=['source','url'],name='unique_source_alias')]

class CrawlRun(UUIDModel):
    listing=models.ForeignKey(Listing,on_delete=models.PROTECT)
    mode=models.CharField(max_length=20)
    status=models.CharField(max_length=30,default='pending')
    started_at=models.DateTimeField(default=timezone.now)
    finished_at=models.DateTimeField(null=True,blank=True)
    stats=models.JSONField(default=dict,blank=True)
    error=models.CharField(max_length=200,blank=True)

class Job(UUIDModel):
    source=models.ForeignKey(SourceConfig,on_delete=models.PROTECT)
    listing=models.ForeignKey(Listing,null=True,blank=True,on_delete=models.PROTECT)
    run=models.ForeignKey(CrawlRun,null=True,blank=True,on_delete=models.PROTECT)
    document=models.ForeignKey('core.SourceDocument',null=True,blank=True,on_delete=models.PROTECT)
    version=models.ForeignKey('core.DocumentVersion',null=True,blank=True,on_delete=models.PROTECT)
    queue=models.CharField(max_length=12,choices=[('fetch','fetch'),('extract','extract'),('model','model')])
    kind=models.CharField(max_length=30)
    key=models.CharField(max_length=250)
    payload=models.JSONField(default=dict,blank=True)
    status=models.CharField(max_length=20,default='queued',db_index=True)
    priority=models.IntegerField(default=10)
    available_at=models.DateTimeField(default=timezone.now,db_index=True)
    attempts=models.PositiveIntegerField(default=0)
    max_attempts=models.PositiveIntegerField(default=5)
    lease_token=models.UUIDField(null=True,blank=True)
    lease_until=models.DateTimeField(null=True,blank=True,db_index=True)
    heartbeat_at=models.DateTimeField(null=True,blank=True)
    error_code=models.CharField(max_length=80,blank=True)
    error_message=models.CharField(max_length=300,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['key'],condition=Q(status__in=['queued','running','retry']),name='one_active_scraper_job')]
        indexes=[models.Index(fields=['queue','status','available_at','priority'])]

class HostState(models.Model):
    host=models.CharField(primary_key=True,max_length=253)
    token=models.UUIDField(null=True,blank=True)
    busy_until=models.DateTimeField(null=True,blank=True)
    next_request_at=models.DateTimeField(default=timezone.now)

class RobotsCache(models.Model):
    host=models.CharField(primary_key=True,max_length=253)
    text=models.TextField(blank=True)
    status=models.PositiveIntegerField()
    checked_at=models.DateTimeField(default=timezone.now)

class Blob(models.Model):
    sha256=models.CharField(primary_key=True,max_length=64)
    storage_key=models.CharField(max_length=100)
    byte_size=models.PositiveBigIntegerField()
    media_type=models.CharField(max_length=100,blank=True)
    created_at=models.DateTimeField(auto_now_add=True)

class Observation(UUIDModel):
    source=models.ForeignKey(SourceConfig,on_delete=models.PROTECT)
    job=models.ForeignKey(Job,null=True,blank=True,on_delete=models.PROTECT)
    request_url=models.URLField(max_length=2000)
    final_url=models.URLField(max_length=2000)
    kind=models.CharField(max_length=25)
    redirect_chain=models.JSONField(default=list)
    status=models.PositiveIntegerField(null=True)
    mime=models.CharField(max_length=100,blank=True)
    etag=models.CharField(max_length=500,blank=True)
    last_modified=models.CharField(max_length=200,blank=True)
    blob=models.ForeignKey(Blob,null=True,blank=True,on_delete=models.PROTECT)
    checked_at=models.DateTimeField(default=timezone.now)
    duration_ms=models.PositiveIntegerField(default=0)
    error_code=models.CharField(max_length=80,blank=True)

class Asset(UUIDModel):
    version=models.ForeignKey('core.DocumentVersion',on_delete=models.PROTECT,related_name='ingested_assets')
    blob=models.ForeignKey(Blob,null=True,blank=True,on_delete=models.PROTECT)
    slot=models.PositiveIntegerField()
    relation=models.CharField(max_length=30)
    source_url=models.URLField(max_length=2000)
    final_url=models.URLField(max_length=2000,blank=True)
    label=models.TextField(blank=True)
    mime=models.CharField(max_length=100,blank=True)
    status=models.CharField(max_length=30,default='pending')
    observation=models.ForeignKey(Observation,null=True,blank=True,on_delete=models.PROTECT)
    error=models.CharField(max_length=200,blank=True)
    page_count=models.PositiveIntegerField(null=True,blank=True)
    class Meta:constraints=[models.UniqueConstraint(fields=['version','slot'],name='unique_version_asset_slot')]

class Block(UUIDModel):
    asset=models.ForeignKey(Asset,on_delete=models.PROTECT,related_name='blocks')
    sequence=models.PositiveIntegerField()
    page_number=models.PositiveIntegerField(null=True,blank=True)
    kind=models.CharField(max_length=30)
    method=models.CharField(max_length=30)
    raw_text=models.TextField()
    cleaned_text=models.TextField()
    bbox=models.JSONField(null=True,blank=True)
    coordinate_space=models.CharField(max_length=30,blank=True)
    confidence=models.FloatField(null=True,blank=True)
    table=models.JSONField(null=True,blank=True)
    locator=models.CharField(max_length=250,blank=True)
    start=models.PositiveIntegerField(null=True,blank=True)
    end=models.PositiveIntegerField(null=True,blank=True)
    warnings=models.JSONField(default=list,blank=True)
    class Meta:constraints=[models.UniqueConstraint(fields=['asset','sequence'],name='unique_asset_block_order')]

class ExtractionAttempt(UUIDModel):
    version=models.ForeignKey('core.DocumentVersion',on_delete=models.PROTECT,related_name='ingestion_attempts')
    extractor_version=models.CharField(max_length=80)
    started_at=models.DateTimeField(default=timezone.now)
    finished_at=models.DateTimeField(null=True,blank=True)
    status=models.CharField(max_length=30,default='processing')
    stats=models.JSONField(default=dict,blank=True)
    error=models.CharField(max_length=200,blank=True)

class SchemeExtraction(UUIDModel):
    version=models.ForeignKey('core.DocumentVersion',on_delete=models.PROTECT,related_name='scheme_extractions')
    job=models.OneToOneField(Job,null=True,blank=True,on_delete=models.PROTECT,related_name='scheme_extraction')
    model=models.CharField(max_length=100)
    prompt_version=models.CharField(max_length=60)
    input_sha256=models.CharField(max_length=64,db_index=True)
    status=models.CharField(max_length=25,default='queued',db_index=True,choices=[(s,s.replace('_',' ').capitalize()) for s in ['queued','running','completed','no_schemes','invalid','needs_review','failed']])
    output=models.JSONField(default=dict,blank=True)
    errors=models.JSONField(default=list,blank=True)
    stats=models.JSONField(default=dict,blank=True)
    schemes=models.ManyToManyField('core.Scheme',blank=True,related_name='model_extractions')
    cached_from=models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT)
    created_at=models.DateTimeField(auto_now_add=True)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        ordering=['-created_at']
        constraints=[models.UniqueConstraint(fields=['version','model','prompt_version'],name='one_scheme_extraction_per_version_model')]
    def __str__(self):return f'{self.model}: {self.version_id} ({self.status})'
