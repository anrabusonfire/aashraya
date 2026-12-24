"""Explicit source enrollment; seeding never switches on a source."""
from django.conf import settings
from django.db import transaction
from core.models import SourceWebsite
from .models import SourceConfig,Listing

SOURCES=[
 ('kapilvastu','Kapilvastu Municipality','kapilvastumun.gov.np','mofaga_cards'),
 ('banganga','Banganga Municipality','bangangamun.gov.np','mofaga_table'),
 ('krishnanagar','Krishnanagar Municipality','krishnanagarmun.gov.np','mofaga_cards'),
 ('maharajgunj','Maharajgunj Municipality','maharajgunjmun.gov.np','mofaga_cards'),
 ('shivaraj','Shivaraj Municipality','shivarajmun.gov.np','mofaga_cards'),
 ('bijaynagar','Bijaynagar Rural Municipality','bijaynagarmun.gov.np','mofaga_cards'),
 ('mayadevi','Mayadevi Rural Municipality','mayadevimunkapilvastu.gov.np',''),
 ('shuddhodhan','Shuddhodhan Rural Municipality','shuddhodhanmunkapilvastu.gov.np',''),
 ('yasodhara','Yasodhara Rural Municipality','yasodharamun.gov.np',''),
]
VERIFIED_SELECTORS={
 'kapilvastu':{'listing_container':'.category-1-grid','item':'.grid__card','title':'.card__title a','date':'.post__date','next':'.pagination .next__pagination','detail_container':'.detail__page-inner > .detail__page-inner-image','detail_title':'h1.news__title','detail_date':'.detail__page-inner .meta.date','attachment_selector':'a[href], img, iframe, object, embed'},
 'banganga':{'listing_container':'.org-table-wrapper table.table','item':'tbody tr','title':'td:nth-child(2)','date':'td:nth-child(3)','next':'.pagination .next__pagination','detail_container':'.detail__page-inner > .detail__page-inner-image','detail_title':'h1.news__title','detail_date':'.detail__page-inner .meta.date','attachment_selector':'a[href], img, iframe, object, embed'},
}

@transaction.atomic
def seed(apply=False):
    if not apply:return [{'key':key,'host':host,'status':'needs_verification','enabled':False} for key,name,host,adapter in SOURCES]
    result=[]
    for key,name,host,adapter in SOURCES:
        base=f'https://{host}/'
        existing=SourceConfig.objects.filter(key=key).first()
        if existing:
            result.append(existing);continue
        website=SourceWebsite.objects.filter(base_url=base,deleted_at__isnull=True).first() or SourceWebsite.objects.create(website_name=name,base_url=base)
        source=SourceConfig.objects.create(key=key,website=website,adapter=adapter,allowed_hosts=[host],selectors=VERIFIED_SELECTORS.get(key,{}),asset_scopes=[{'host':'lgwebprimarycdn.gov.np','path_prefix':'/media/pdf_upload/'}] if key in VERIFIED_SELECTORS else [])
        Listing.objects.create(source=source,key='news_notice',url=base+'category/news-notice/')
        result.append(source)
    return result

def assert_enabled(source):
    from .errors import ScraperError
    if not settings.SCRAPER_ENABLED:raise ScraperError('ENGINE_DISABLED','Set SCRAPER_ENABLED=true for workers.')
    source.refresh_from_db()
    if not source.enabled or source.website.deleted_at or source.status!='verified' or not source.policy_reviewed:raise ScraperError('SOURCE_DISABLED','Source requires policy and adapter approval.')
    if source.pause_until and source.pause_until>__import__('django.utils.timezone',fromlist=['now']).now():raise ScraperError('SOURCE_PAUSED','Source circuit breaker is open.',True,300)
    source.clean()
