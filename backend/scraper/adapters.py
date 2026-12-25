import hashlib
import json
import re
from dataclasses import dataclass,asdict
from urllib.parse import urljoin,urlsplit
from bs4 import BeautifulSoup,Tag,NavigableString,Comment
import soupsieve
from django.core.exceptions import ValidationError
from .errors import ScraperError
from .fetcher import canonical_url

SELECTOR_KEYS={'listing_container','item','title','date','next','empty','detail_container','detail_title','detail_date','attachment_selector'}
def validate_selectors(selectors):
    if not isinstance(selectors,dict) or set(selectors)-SELECTOR_KEYS:raise ValidationError('Unknown selector configuration key.')
    for key,value in selectors.items():
        if not isinstance(value,str) or len(value)>300:raise ValidationError('Selectors must be CSS strings up to 300 characters.')
        try:soupsieve.compile(value)
        except Exception:raise ValidationError(f'Invalid CSS selector: {key}')

@dataclass(frozen=True)
class DiscoveredItem:
    url:str
    identity:str
    title:str
    publication_date_raw:str
    position:int
    direct:bool=False
    attachment_hints:tuple=()

@dataclass(frozen=True)
class ListingResult:
    items:tuple
    next_page_urls:tuple
    content_signature:str
    explicit_empty_state:bool
    warnings:tuple=()

@dataclass(frozen=True)
class AttachmentRef:
    url:str
    label:str
    order:int
    relation:str
    tag:str

@dataclass(frozen=True)
class DetailResult:
    canonical_url:str
    title:str
    published_raw:str
    body_blocks:tuple
    attachments:tuple
    warnings:tuple=()

def text(node):return node.get_text(' ',strip=True) if node else ''
def absolute(base,value):return canonical_url(urljoin(base,value.strip()))
def file_link(url):return bool(re.search(r'\.(pdf|docx?|jpe?g|png|tiff?|webp|csv|xlsx?)(?:$|[?#])',url,re.I))

def html_blocks(container,base):
    blocks=[]
    def walk(node):
        if not isinstance(node,Tag):
            if isinstance(node,NavigableString) and not isinstance(node,Comment) and str(node).strip():
                blocks.append({'text':str(node).strip(),'kind':'paragraph','method':'html','locator':f'text[{len(blocks)}]'})
            return
        if node.name in ('script','style','nav','footer','audio','video','button','form','noscript'):return
        if node.name=='table':
            rows=[]
            for tr in node.find_all('tr'):
                rows.append([{'text':text(cell),'colspan':cell.get('colspan','1'),'rowspan':cell.get('rowspan','1'),'header':cell.name=='th'} for cell in tr.find_all(['th','td'],recursive=False)])
            value='\n'.join(' | '.join(cell['text'].replace('|','\\|') for cell in row) for row in rows)
            if value:blocks.append({'text':value,'kind':'table','method':'html','table':rows,'locator':f'table[{len(blocks)}]'})
            return
        if node.name in ('p','li','h1','h2','h3','h4','h5','h6','pre','blockquote'):
            value=text(node)
            links=[]
            for a in node.select('a[href]'):
                raw=urljoin(base,a['href'].strip())
                if urlsplit(raw).scheme in ('http','https') and raw not in value:links.append(raw)
            if value:blocks.append({'text':value+(' ['+'; '.join(links)+']' if links else ''),'kind':'heading' if node.name.startswith('h') else 'paragraph','method':'html','locator':f'{node.name}[{len(blocks)}]'})
            return
        for child in node.children:walk(child)
    walk(container)
    return blocks

class ScopedAdapter:
    def __init__(self,source,selectors=None):
        self.source=source;self.config=source.selectors if selectors is None else selectors;validate_selectors(self.config)
    def soup(self,body):
        soup=BeautifulSoup(body,'lxml')
        title=text(soup.title).lower()
        if any(marker in title for marker in ['just a moment','access denied','captcha','attention required']):raise ScraperError('ACCESS_BLOCKED','Challenge/error HTML returned.')
        return soup
    def parse_listing(self,body,url):
        soup=self.soup(body);c=self.config
        if not c.get('listing_container') or not c.get('item') or not c.get('title'):raise ScraperError('SOURCE_UNVERIFIED','Listing selectors not configured.')
        container=soup.select_one(c['listing_container'])
        if not container:raise ScraperError('LISTING_LAYOUT_DRIFT','Scoped listing container missing.')
        found={}
        for position,row in enumerate(container.select(c['item'])):
            title_node=row.select_one(c['title'])
            if not title_node:continue
            link=title_node if title_node.has_attr('href') else title_node.select_one('a[href]')
            if not link:
                link=row.select_one('a.info__link[href]') or row.select_one('a[href], [data-href], [data-url]')
            if not link:continue
            raw=next((link.get(k) for k in ['href','data-href','data-url'] if link.get(k)),None)
            if not raw:continue
            try:item_url=absolute(url,raw)
            except ScraperError:continue
            if urlsplit(item_url).hostname!=urlsplit(url).hostname and not file_link(item_url):continue
            match=re.match(r'^/content/(\d+)(?:/|$)',urlsplit(item_url).path)
            identity='content:'+match[1] if match else 'url:'+hashlib.sha256(item_url.encode()).hexdigest()
            date_node=row.select_one(c['date']) if c.get('date') else None
            hints=tuple(dict.fromkeys(absolute(url,a['href']) for a in row.select('a[href]') if file_link(a['href'].strip())))
            found.setdefault(identity,DiscoveredItem(item_url,identity,text(title_node),text(date_node),position,not bool(match) and file_link(item_url),hints))
        empty=bool(c.get('empty') and container.select_one(c['empty']))
        if not found and not empty:raise ScraperError('LISTING_LAYOUT_DRIFT','Unexpected empty listing; checkpoint retained.')
        next_urls=[]
        for link in soup.select(c.get('next','.pagination a[rel=next]')):
            if link.get('href'):
                target=absolute(url,link['href'])
                if urlsplit(target).hostname==urlsplit(url).hostname:next_urls.append(target)
        signature=hashlib.sha256(json.dumps(sorted(found),ensure_ascii=False).encode()).hexdigest()
        return ListingResult(tuple(found.values()),tuple(dict.fromkeys(next_urls)),signature,empty)
    def parse_detail(self,body,url):
        soup=self.soup(body);c=self.config
        if not c.get('detail_container'):raise ScraperError('SOURCE_UNVERIFIED','Detail container not configured.')
        container=soup.select_one(c['detail_container'])
        if not container:raise ScraperError('DETAIL_LAYOUT_DRIFT','Scoped notice content missing.')
        title_node=soup.select_one(c['detail_title']) if c.get('detail_title') else container.find(['h1','h2'])
        date_node=soup.select_one(c['detail_date']) if c.get('detail_date') else None
        published=text(date_node)
        for chrome in container.select('.riri__audio, .fontsize__toggler, .share__widget, .detail__related-news, .related-posts, .related-news, nav, footer'):
            chrome.decompose()
        attachments={}
        for node in container.select(c.get('attachment_selector','a[href], img, iframe, object, embed')):
            value=None;relation='supporting_file'
            if node.name=='a':
                candidate=node.get('href','').strip()
                if not (file_link(candidate) or node.has_attr('download')):continue
                value=candidate;relation='primary_document' if not attachments else 'annex'
            elif node.name=='img':
                if node.find_parent('a') and file_link(node.find_parent('a').get('href','')):continue
                value=node.get('data-src') or node.get('src')
                if not value and node.get('srcset'):value=node['srcset'].split(',')[-1].strip().split(' ')[0]
                relation='inline_image'
                if node.get('width','').isdigit() and int(node['width'])<40:continue
            else:value=node.get('src') or node.get('data');relation='primary_document' if not attachments else 'annex'
            if not value:continue
            try:target=absolute(url,value)
            except ScraperError:continue
            attachments.setdefault(target,AttachmentRef(target,text(node) or node.get('alt',''),len(attachments),relation,node.name))
        # Verified MoFAGA flipbook embeds a literal public PDF URL. Parse the value, never execute JS.
        if container.select_one('#flipbookContainer'):
            for script in soup.find_all('script'):
                for match in re.finditer(r'''\bvar\s+pdf\s*=\s*(['"])(https://[^'"\r\n]+)\1\s*;''',script.string or ''):
                    target=absolute(url,match[2])
                    attachments.setdefault(target,AttachmentRef(target,'',len(attachments),'primary_document','verified_flipbook_literal'))
        blocks=html_blocks(container,url)
        # Title and date are metadata, not enough on their own to establish a complete notice.
        heading=text(title_node)
        blocks=[b for b in blocks if b['text']!=heading and (not date_node or b['text']!=text(date_node))]
        return DetailResult(url,heading,published,tuple(blocks),tuple(attachments.values()))

class MofagaCards(ScopedAdapter):pass
class MofagaTable(ScopedAdapter):pass
ADAPTERS={'mofaga_cards':MofagaCards,'mofaga_table':MofagaTable,'generic_html':ScopedAdapter}
def adapter_for(source,listing=None):
    adapter=(listing.adapter if listing else '') or source.adapter
    selectors=(listing.selectors if listing else None) or source.selectors
    if adapter not in ADAPTERS:raise ScraperError('SOURCE_UNVERIFIED','No verified adapter selected.')
    return ADAPTERS[adapter](source,selectors)
