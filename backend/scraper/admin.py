from django.contrib import admin,messages
from django.utils import timezone
from django.utils.html import format_html
from django.urls import reverse
from core.models import DocumentVersion,SourceDocument
from .models import *
from .jobs import enqueue
import uuid
from .intake import initial_key

@admin.register(SourceConfig)
class SourceConfigAdmin(admin.ModelAdmin):
    list_display=['key','status','enabled','policy_reviewed','failure_count','pause_until','last_error']
    list_filter=['status','enabled','policy_reviewed']
    readonly_fields=['failure_count','pause_until','last_error']
    exclude=['poll_seconds']
    actions=['disable_sources','queue_initial']
    @admin.action(description='Disable selected sources immediately')
    def disable_sources(self,request,queryset):
        for source in queryset:
            source.enabled=False
            if source.status!='verified':source.status='disabled'
            source.save(update_fields=['enabled','status']);self.log_change(request,source,'Scraper disabled.')
    @admin.action(description='Run one-time crawl for reviewed enabled sources')
    def queue_initial(self,request,queryset):
        for source in queryset.filter(enabled=True,status='verified',policy_reviewed=True):
            generation='manual-'+uuid.uuid4().hex
            for listing in source.listings.filter(enabled=True):enqueue(source,'scan_listing',initial_key(listing,generation,listing.url),listing=listing,
                payload={'mode':'initial','initial_pass':generation,'start_url':listing.url,'max_pages':2,'refresh_existing':True},priority=0)
            self.log_change(request,source,'One-time crawl requested.')

@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display=['source','key','enabled','last_success','initial_pages_complete']
    list_filter=['source','enabled','backfill_complete']
    readonly_fields=['checkpoint','last_attempt','last_success']
    exclude=['next_poll_at','next_reconcile_at','next_backfill_at']

    @admin.display(boolean=True,description='Initial page traversal complete')
    def initial_pages_complete(self,obj):return obj.backfill_complete

    def formfield_for_foreignkey(self,db_field,request,**kwargs):
        if db_field.name=='source':kwargs['queryset']=SourceConfig.objects.filter(website__deleted_at__isnull=True)
        return super().formfield_for_foreignkey(db_field,request,**kwargs)

class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self,request):return False
    def has_change_permission(self,request,obj=None):return False
    def has_delete_permission(self,request,obj=None):return False

@admin.register(WebsiteSetup)
class WebsiteSetupAdmin(ReadOnlyAdmin):
    list_display=['source','state','stage','cms','created_at','completed_at']
    list_filter=['state','cms']
    search_fields=['source__key','input_url']

@admin.register(SchemeExtraction)
class SchemeExtractionAdmin(ReadOnlyAdmin):
    list_display=['id','version','model','status','draft_count','created_at','completed_at']
    list_filter=['status','model']
    search_fields=['version__document__document_title','input_sha256']
    readonly_fields=['generated_schemes']
    @admin.display(description='Draft schemes')
    def draft_count(self,obj):return obj.schemes.count()
    def generated_schemes(self,obj):
        from django.utils.html import format_html_join
        return format_html_join('', '<p><a href="{}">{}</a></p>',
            ((reverse('admin:core_scheme_change',args=[scheme.pk]),scheme.slug) for scheme in obj.schemes.all()))

@admin.register(Job)
class JobAdmin(ReadOnlyAdmin):
    list_display=['id','source','kind','queue','status','attempts','available_at','error_code']
    list_filter=['source','queue','status','error_code']
    search_fields=['key','error_code']
    actions=['retry_jobs']
    def has_manage_permission(self,request):return request.user.has_perm('scraper.change_job')
    @admin.action(description='Queue new attempts for selected dead jobs',permissions=['manage'])
    def retry_jobs(self,request,queryset):
        for job in queryset.filter(status='dead'):
            enqueue(job.source,job.kind,job.key,queue=job.queue,listing=job.listing,document=job.document,version=job.version,payload=job.payload)
            self.log_change(request,job,'New attempt queued; previous failure retained.')

admin.site.unregister(DocumentVersion)
@admin.register(DocumentVersion)
class VersionAdmin(ReadOnlyAdmin):
    list_display=['id','document','version_number','status','model_approved','created_at','completed_at']
    list_filter=['status','model_approved','document__website']
    search_fields=['document__document_title','text_sha256','content_hash']
    actions=['approve_model_input','queue_reprocess']
    def has_manage_permission(self,request):return request.user.has_perm('core.change_documentversion')
    @admin.action(description='Approve reviewed complete versions as model input',permissions=['manage'])
    def approve_model_input(self,request,queryset):
        for version in queryset.filter(status__in=['ready','needs_review'],document__is_demo=False):
            if version.ingested_assets.exclude(status='extracted').exists() or not version.cleaned_text:continue
            # Review is explicit and audited. OCR/privacy flags remain visible in provenance.
            version.status='ready';version.model_approved=True;version.save(update_fields=['status','model_approved'])
            self.log_change(request,version,'Staff reviewed quality/privacy and approved exact immutable text for model handoff.')
        self.message_user(request,'Complete versions approved; partial/failed versions were skipped.',messages.INFO)
    @admin.action(description='Re-extract archived originals as a new immutable revision',permissions=['manage'])
    def queue_reprocess(self,request,queryset):
        for version in queryset:
            if not version.document.website_id:continue
            source=SourceConfig.objects.filter(website=version.document.website).first()
            if source:
                enqueue(source,'review_reprocess',f'reprocess:{version.pk}',version=version,document=version.document)
                self.log_change(request,version,'Archived reprocessing requested; old model input retained.')

admin.site.unregister(SourceDocument)
@admin.register(SourceDocument)
class DocumentAdmin(ReadOnlyAdmin):
    list_display=['id','document_title','website','source_status','last_seen_at','last_fetch_at']
    list_filter=['website','source_status','is_demo']
    search_fields=['document_title','external_identity','source_page_url']

@admin.register(CrawlRun)
class RunAdmin(ReadOnlyAdmin):
    list_display=['id','listing','mode','status','started_at','finished_at','error']
    list_filter=['status','mode','listing__source']

@admin.register(Blob)
class BlobAdmin(ReadOnlyAdmin):
    list_display=['sha256','byte_size','media_type','created_at']
    readonly_fields=['download_original']
    def download_original(self,obj):
        return format_html('<a href="{}">Download private original (attachment)</a>',reverse('scraper_archive',args=[obj.pk]))

for model in [Asset,Block,Observation,ExtractionAttempt,DocumentAlias,ListingDocument,HostState,RobotsCache]:admin.site.register(model,ReadOnlyAdmin)
