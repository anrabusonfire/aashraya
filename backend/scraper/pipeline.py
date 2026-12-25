import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import asdict
from pathlib import Path
from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from core.models import SourceDocument,DocumentVersion
from .models import *
from .adapters import adapter_for,AttachmentRef
from .archive import blob_path
from .fetcher import Fetcher,canonical_url
from .errors import ScraperError
from .jobs import enqueue,assert_lease
from .registry import assert_enabled
from .asset_discovery import fetch_linked_asset
from .extractors.formats import clean,VERSION

def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()

@transaction.atomic
def discover(job,item,listing_url):
    assert_lease(job);now=timezone.now()
    doc,created=SourceDocument.objects.get_or_create(website=job.source.website,external_identity=item.identity,defaults={'document_title':item.title,'source_page_url':listing_url if item.direct else item.url,'direct_document_url':item.url if item.direct else None,'canonical_url':item.url,'publication_date_raw':item.publication_date_raw,'last_seen_at':now})
    SourceDocument.objects.filter(pk=doc.pk).update(last_seen_at=now)
    DocumentAlias.objects.get_or_create(source=job.source,url=item.url,defaults={'document':doc})
    ListingDocument.objects.update_or_create(listing=job.listing,document=doc,defaults={'last_seen':now,'position':item.position})
    if created or not doc.last_fetch_at or job.payload.get('refresh_existing'):
        pending,_=enqueue(job.source,'fetch_document',f'document:{doc.pk}',listing=job.listing,run=job.run,document=doc,priority=5,
            payload={'direct':item.direct,'hints':list(item.attachment_hints),'initial_pass':job.payload.get('initial_pass')})
        if pending.status=='queued' and pending.available_at>now:
            pending.available_at=now;pending.save(update_fields=['available_at'])
    return created

def scan_listing(job):
    source=job.source;listing=job.listing;assert_enabled(source)
    if job.payload.get('mode')!='initial':raise ScraperError('LEGACY_SCHEDULE_DISABLED','Periodic scans are disabled; request a one-time crawl.')
    maximum=min(max(int(job.payload.get('max_pages',2)),1),50)
    generation=job.payload.get('initial_pass',str(job.pk));url=job.payload.get('start_url') or listing.url
    fetcher=Fetcher(source,job);adapter=adapter_for(source,listing);visited=set();signatures=set();pages=0;new=0;total=0;continuation='';complete=False
    run=job.run or CrawlRun.objects.create(listing=listing,mode='initial',status='running')
    if run.status=='done':return
    if job.run_id is None:job.run=run;job.save(update_fields=['run'])
    try:
        for _ in range(maximum):
            assert_enabled(source);assert_lease(job)
            if url in visited:raise ScraperError('PAGINATION_LOOP','Repeated pagination URL.')
            visited.add(url);result=fetcher.fetch(url,'listing',force=True)
            parsed=adapter.parse_listing(result.body,result.url)
            if parsed.content_signature in signatures and not parsed.explicit_empty_state:raise ScraperError('PAGINATION_LOOP','Repeated notice identity set.')
            if not parsed.explicit_empty_state and CrawlRun.objects.filter(listing=listing,stats__initial_pass=generation,stats__signatures__contains=[parsed.content_signature]).exclude(pk=run.pk).exists():
                raise ScraperError('PAGINATION_LOOP','A previous batch already covered this notice set.')
            signatures.add(parsed.content_signature);page_new=0
            for item in parsed.items:
                page_new+=bool(discover(job,item,result.url));total+=1
            pages+=1;new+=page_new
            continuation=parsed.next_page_urls[0] if parsed.next_page_urls else ''
            with transaction.atomic():
                assert_lease(job)
                current=Listing.objects.select_for_update().get(pk=listing.pk)
                current.checkpoint={'last_page':result.url,'signature':parsed.content_signature,'run':str(run.pk),'initial_pass':generation,'coverage_complete':not bool(continuation)}
                current.backfill_url=continuation;current.backfill_complete=not bool(continuation)
                current.last_attempt=timezone.now();current.save()
            if parsed.explicit_empty_state or not continuation:complete=True;break
            url=continuation
        with transaction.atomic():
            assert_lease(job)
            Listing.objects.filter(pk=listing.pk).update(last_success=timezone.now())
            if continuation and not complete:
                from .intake import initial_key
                key=initial_key(listing,generation,continuation)
                if Job.objects.filter(key=key).exists():raise ScraperError('PAGINATION_LOOP','The initial crawl already queued this page.')
                enqueue(source,'scan_listing',key,listing=listing,priority=20,
                    payload={'mode':'initial','initial_pass':generation,'start_url':continuation,'max_pages':maximum,'refresh_existing':job.payload.get('refresh_existing',False)})
            run.status='done';run.finished_at=timezone.now();run.stats={'pages':pages,'items':total,'new':new,'continuation':continuation,'initial_pass':generation,'signatures':list(signatures)};run.save()
    except ScraperError as exc:
        run.status='failed';run.error=exc.code;run.finished_at=timezone.now();run.stats={'pages':pages,'items':total,'new':new,'initial_pass':generation,'signatures':list(signatures)};run.save();raise

def fetch_document(job):
    source=job.source;assert_enabled(source);doc=job.document;fetcher=Fetcher(source,job)
    direct=job.payload.get('direct',False) or bool(doc.direct_document_url and not doc.canonical_url or (doc.external_identity or '').startswith('url:') and doc.direct_document_url)
    primary=doc.direct_document_url if direct else doc.canonical_url or doc.source_page_url
    observation=fetcher.fetch(primary,'asset' if direct else 'detail',force=bool(job.payload.get('force')))
    title=doc.document_title;date=doc.publication_date_raw;body=[];refs=[];files=[]
    if direct:refs=[AttachmentRef(primary,title,0,'primary_document','direct_listing')];fetched={primary:observation}
    else:
        listing=job.listing or next((relation.listing for relation in ListingDocument.objects.filter(document=doc).select_related('listing')[:1]),None)
        detail=adapter_for(source,listing).parse_detail(observation.body,observation.url)
        title=detail.title or title;date=detail.published_raw or date;body=list(detail.body_blocks);refs=list(detail.attachments);fetched={}
    urls={r.url for r in refs}
    for hint in job.payload.get('hints',[]):
        if hint not in urls:refs.append(AttachmentRef(hint,'',len(refs),'annex','listing_hint'));urls.add(hint)
    if len(refs)>32:raise ScraperError('ASSET_LIMIT','More than 32 attachments; controlled review required.')
    for ref in refs:
        try:
            result=fetched.get(ref.url) or fetch_linked_asset(fetcher,source,ref.url,force=bool(job.payload.get('force')))
            files.append({'url':ref.url,'label':ref.label,'relation':ref.relation,'sha256':result.blob.sha256,'mime':result.mime,'status':'fetched','final_url':result.url,'observation_id':str(result.observation.pk)})
        except ScraperError as exc:
            files.append({'url':ref.url,'label':ref.label,'relation':ref.relation,'sha256':None,'status':'missing','error':exc.code})
    manifest={'algorithm':'notice-bundle-v1','title':title,'publication_date_raw':date,'body_blocks':body,'attachments':[{k:v for k,v in f.items() if k not in ('observation_id','mime')} for f in files]}
    bundle_hash=digest(manifest)
    with transaction.atomic():
        assert_lease(job);locked=SourceDocument.objects.select_for_update().get(pk=doc.pk)
        latest=locked.versions.exclude(status='legacy').order_by('-version_number').first()
        existing=latest if latest and latest.content_hash==bundle_hash else None
        locked.last_fetch_at=timezone.now();locked.source_status='available';locked.save(update_fields=['last_fetch_at','source_status'])
        if existing:
            if existing.status=='pending':enqueue(source,'extract_document',f'extract:{existing.pk}',queue='extract',version=existing,document=locked,listing=job.listing,priority=15)
            return existing
        number=(locked.versions.aggregate(n=Max('version_number'))['n'] or 0)+1
        version=DocumentVersion.objects.create(document=locked,version_number=number,content_hash=bundle_hash,manifest=manifest,status='pending',archive_storage_key=observation.blob.storage_key,reason='initial' if number==1 else 'source_changed',extractor_version=VERSION)
        if not direct:
            page=Asset.objects.create(version=version,slot=0,relation='notice_page',source_url=primary,final_url=observation.url,blob=observation.blob,mime='text/html',status='extracted',observation=observation.observation)
            for index,b in enumerate(body):
                Block.objects.create(asset=page,sequence=index,kind=b['kind'],method='html',raw_text=b['text'],cleaned_text=clean(b['text']),table=b.get('table'),locator=b.get('locator',''))
        for index,file in enumerate(files):
            Asset.objects.create(version=version,slot=index+1,relation=file['relation'],source_url=file['url'],final_url=file.get('final_url',''),blob_id=file.get('sha256'),label=file.get('label',''),mime=file.get('mime',''),status=file['status'],error=file.get('error',''),observation_id=file.get('observation_id'))
        enqueue(source,'extract_document',f'extract:{version.pk}',queue='extract',version=version,document=locked,listing=job.listing,priority=15,payload={'initial_pass':job.payload.get('initial_pass')})
        return version

def parse_archived(blob,job):
    token=uuid.uuid4().hex
    directory=Path(settings.SCRAPER_IPC_ROOT);directory.mkdir(parents=True,exist_ok=True)
    result=directory/(token+'.result.json')
    if settings.SCRAPER_PARSER_MODE=='ipc':
        health=directory/'health.json'
        if not health.exists() or time.time()-health.stat().st_mtime>1000:
            raise ScraperError('PARSER_UNAVAILABLE','Offline parser is not healthy.',True,60)
        request=directory/(token+'.request.json');temporary=request.with_suffix('.tmp')
        temporary.write_text(json.dumps({'token':token,'sha256':blob.sha256}),encoding='utf-8');temporary.replace(request)
        deadline=time.monotonic()+930
        while not result.exists():
            assert_lease(job)
            if time.monotonic()>deadline:raise ScraperError('PARSER_UNAVAILABLE','Offline parser did not respond.',True)
            time.sleep(.5)
    elif settings.SCRAPER_PARSER_MODE=='local' and settings.DEBUG:
        env={k:v for k,v in os.environ.items() if k.upper() in ('PATH','SYSTEMROOT','WINDIR','TEMP','TMP','TESSERACT_CMD','TESSDATA_PREFIX','PYTHONPATH')}
        env['PYTHONPATH']=str(settings.BASE_DIR/'backend')
        try:
            subprocess.run([sys.executable,'-m','scraper.extractors.runner','--input',str(blob_path(blob)),'--output',str(result)],env=env,timeout=900,check=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        except subprocess.SubprocessError:raise ScraperError('PARSER_TIMEOUT_OR_CRASH','Bounded parser failed.')
    else:raise ScraperError('PARSER_CONFIGURATION','Production requires an isolated offline parser.')
    try:
        if result.stat().st_size>80*1024*1024:raise ScraperError('PARSER_OUTPUT_LIMIT','Parser output exceeds limit.')
        return json.loads(result.read_text(encoding='utf-8'))
    finally:
        if result.exists():result.unlink()

def extract_document(job):
    assert_enabled(job.source);version=job.version
    if version.status not in ('pending','processing','failed'):return
    attempt=ExtractionAttempt.objects.create(version=version,extractor_version=VERSION)
    DocumentVersion.objects.filter(pk=version.pk,status__in=['pending','failed']).update(status='processing')
    flags=[]
    if settings.SCRAPER_PARSER_MODE=='local' or settings.SCRAPER_PARSER_ISOLATION!='container':flags.append('LOCAL_PARSER_ISOLATION_REVIEW')
    try:
        for asset in version.ingested_assets.order_by('slot'):
            assert_enabled(job.source);assert_lease(job)
            if asset.status=='extracted':continue
            if not asset.blob_id:flags.append(asset.error or 'MISSING_ASSET');continue
            result=parse_archived(asset.blob,job)
            with transaction.atomic():
                assert_lease(job)
                if result.get('error'):
                    asset.status='unsupported' if any(k in result['error'] for k in ['UNSUPPORTED','ENCRYPTED','LEGACY','MACROS']) else 'failed';asset.error=result['error'];asset.save();flags.append(result['error']);continue
                if asset.blocks.exists():raise ScraperError('IMMUTABILITY_CONFLICT','Asset already has committed extraction blocks.')
                flags.extend(result.get('warnings',[]))
                for index,b in enumerate(result['blocks']):
                    Block.objects.create(asset=asset,sequence=index,raw_text=b['text'],cleaned_text=clean(b['text']),kind=b.get('kind','paragraph'),method=b.get('method','native'),page_number=b.get('page_number'),bbox=b.get('bbox'),coordinate_space=b.get('coordinate_space',''),confidence=b.get('confidence'),table=b.get('table'),locator=b.get('locator',''),warnings=b.get('warnings',[]))
                page_errors=[flag for flag in result.get('warnings',[]) if flag.startswith('PAGE_')]
                asset.page_count=result.get('page_count');asset.status='partial' if page_errors else 'extracted';asset.error=';'.join(page_errors)[:200];asset.save()
        finalize(version,job,flags)
        attempt.status=DocumentVersion.objects.get(pk=version.pk).status;attempt.finished_at=timezone.now();attempt.stats={'flags':flags};attempt.save()
        from .qwen_schemes import queue_version,ready
        if ready():queue_version(DocumentVersion.objects.select_related('document').get(pk=version.pk),job.source)
    except Exception as exc:
        attempt.status='failed';attempt.error=exc.code if isinstance(exc,ScraperError) else 'INTERNAL_FAILURE';attempt.finished_at=timezone.now();attempt.save();raise

@transaction.atomic
def finalize(version,job,flags):
    assert_lease(job);version=DocumentVersion.objects.select_for_update().get(pk=version.pk)
    if version.status not in ('pending','processing'):return
    title=version.manifest.get('title','');raw='[NOTICE TITLE]\n'+title+'\n\n';cleaned=raw;mapping=[{'start':0,'end':len('[NOTICE TITLE]\n'),'generated':True}]
    if title:mapping.append({'start':len('[NOTICE TITLE]\n'),'end':len('[NOTICE TITLE]\n')+len(title),'kind':'source_title'})
    substantive=0;failed=False
    for asset in version.ingested_assets.order_by('slot'):
        if asset.status!='extracted':failed=True;flags.append(asset.error or 'MISSING_ASSET')
        marker=f'[ASSET {asset.slot}: {asset.relation}]\n';start=len(cleaned);cleaned+=marker;raw+=marker;mapping.append({'start':start,'end':len(cleaned),'generated':True})
        page=None
        for b in asset.blocks.order_by('sequence'):
            flags.extend(b.warnings)
            if b.page_number and page!=b.page_number:
                page=b.page_number;marker=f'[PAGE {page}]\n';start=len(cleaned);cleaned+=marker;raw+=marker;mapping.append({'start':start,'end':len(cleaned),'generated':True})
            b.start=len(cleaned);cleaned+=b.cleaned_text;b.end=len(cleaned);b.save(update_fields=['start','end'])
            mapping.append({'start':b.start,'end':b.end,'asset_id':str(asset.pk),'block_id':str(b.pk),'page':b.page_number,'generated':False})
            cleaned+='\n\n';raw+=b.raw_text+'\n\n';substantive+=sum(c.isalpha() or c.isdigit() for c in b.cleaned_text)
    if re.search(r'(?:citizenship\s*(?:no|number)|नागरिकता\s*(?:नं|नम्बर)|beneficiary\s+list|लाभग्राही.*नामावली|\b9[678]\d{8}\b|[९][६७८][०-९]{8})',cleaned,re.I):flags.append('PRIVACY_REVIEW_REQUIRED')
    if substantive<25:flags.append('INSUFFICIENT_SUBSTANTIVE_TEXT')
    partial=failed or any(flag.startswith('PAGE_') or flag in ['OCR_ENGINE_MISSING','OCR_LANG_MISSING','DOCX_IMAGE_UNSUPPORTED'] for flag in flags)
    version.status='partial' if partial else 'needs_review' if flags else 'ready'
    if not substantive:version.status='unsupported' if version.ingested_assets.exclude(status='unsupported').count()==0 else 'failed'
    version.raw_extracted_text=raw;version.cleaned_text=cleaned;version.text_sha256=hashlib.sha256(cleaned.encode()).hexdigest();version.quality_flags=sorted(set(flags));version.completed_at=timezone.now();version.manifest={**version.manifest,'text_map':mapping};version.save()

def reprocess(job):
    old=job.version
    with transaction.atomic():
        assert_lease(job);doc=SourceDocument.objects.select_for_update().get(pk=old.document_id)
        number=(doc.versions.aggregate(n=Max('version_number'))['n'] or 0)+1
        new=DocumentVersion.objects.create(document=doc,version_number=number,content_hash=old.content_hash,manifest={k:v for k,v in old.manifest.items() if k!='text_map'},archive_storage_key=old.archive_storage_key,status='pending',reason='extraction_revision',extractor_version=VERSION)
        for asset in old.ingested_assets.all():
            duplicate=Asset.objects.create(version=new,blob=asset.blob,slot=asset.slot,relation=asset.relation,source_url=asset.source_url,final_url=asset.final_url,label=asset.label,mime=asset.mime,status='extracted' if asset.relation=='notice_page' else 'fetched' if asset.blob_id else 'missing',observation=asset.observation)
            if asset.relation=='notice_page':
                for b in asset.blocks.all():Block.objects.create(asset=duplicate,sequence=b.sequence,kind=b.kind,method=b.method,raw_text=b.raw_text,cleaned_text=b.cleaned_text,table=b.table,locator=b.locator)
        enqueue(job.source,'extract_document',f'extract:{new.pk}',queue='extract',version=new,document=doc)

def execute(job):
    if job.kind=='extract_schemes':
        from .qwen_schemes import extract_schemes
        return extract_schemes(job)
    if job.kind=='onboard_website':
        from .onboarding import run_setup
        return run_setup(job)
    functions={'scan_listing':scan_listing,'fetch_document':fetch_document,'extract_document':extract_document,'review_reprocess':reprocess}
    if job.kind not in functions:raise ScraperError('UNKNOWN_JOB','Unsupported job type.')
    return functions[job.kind](job)
