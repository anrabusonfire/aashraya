"""Internal service only. Never expose original documents to citizen APIs."""
from django.db.models import Q
from core.models import DocumentVersion

def get_ready_document(version_id):
    version=DocumentVersion.objects.select_related('document__website').prefetch_related('ingested_assets').get(pk=version_id,status='ready',model_approved=True,document__is_demo=False)
    document=version.document
    return {'schema_version':'scraped-document-v1','document_id':str(document.pk),'document_version_id':str(version.pk),'source':{'authority_id':str(document.website.authority_id) if document.website and document.website.authority_id else None,'source_website_id':str(document.website_id) if document.website_id else None,'document_title':version.manifest.get('title') or document.document_title,'source_page_url':document.source_page_url,'direct_document_url':document.direct_document_url,'publication_date_raw':version.manifest.get('publication_date_raw') or document.publication_date_raw,'official_reference':document.official_reference,'file_type':'mixed','content_sha256':version.content_hash,'fetched_at':version.created_at.isoformat(),'archive_storage_key':version.archive_storage_key},'document_text':version.cleaned_text,'text_sha256':version.text_sha256,'extraction_status':version.status,'extractor_version':version.extractor_version,'language_detected':'ne+en' if any('\u0900'<=c<='\u097f' for c in version.cleaned_text) else 'unknown','quality_flags':version.quality_flags,'assets':[{'asset_id':str(a.pk),'source_url':a.source_url,'sha256':a.blob_id,'page_count':a.page_count} for a in version.ingested_assets.all()]}

def iter_ready_documents(cursor=None,limit=100):
    queryset=DocumentVersion.objects.filter(status='ready',model_approved=True,document__is_demo=False).order_by('created_at','id')
    if cursor:
        previous=DocumentVersion.objects.get(pk=cursor)
        queryset=queryset.filter(Q(created_at__gt=previous.created_at)|Q(created_at=previous.created_at,id__gt=previous.pk))
    for version in queryset[:min(max(int(limit),1),500)]:yield get_ready_document(version.pk)
