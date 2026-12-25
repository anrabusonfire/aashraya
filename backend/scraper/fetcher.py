"""Allowlisted, DNS-pinned TLS transport; shared PostgreSQL host leases."""
import http.client
import ipaddress
import socket
import ssl
import time
import uuid
from datetime import timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit,urlunsplit,urljoin,unquote,quote
from urllib.robotparser import RobotFileParser
from dataclasses import dataclass
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from .archive import archive_stream,blob_path
from .errors import ScraperError
from .models import HostState,RobotsCache,Observation

def canonical_url(url):
    if len(url)>2000:raise ScraperError('UNSAFE_URL','URL exceeds storage/transport limit.')
    try:p=urlsplit(url)
    except ValueError:raise ScraperError('UNSAFE_URL','Malformed URL.')
    try:port=p.port
    except ValueError:raise ScraperError('UNSAFE_URL','Invalid port.')
    if p.scheme!='https' or not p.hostname or p.username or p.password or port not in (None,443):
        raise ScraperError('UNSAFE_URL','Only approved HTTPS URLs without credentials or custom ports are supported.')
    if any(ord(c)<33 or c=='\\' for c in url):raise ScraperError('UNSAFE_URL','Unsafe URL characters.')
    host=p.hostname.encode('idna').decode().lower()
    return urlunsplit(('https',host,quote(p.path or '/',safe="/%:@!$&'()*+,;=-._~"),quote(p.query,safe="/%?:@!$&'()*+,;=-._~"),''))

def approved_address(url,source,robots=False):
    url=canonical_url(url);p=urlsplit(url);host=p.hostname
    scope_ok=host in source.allowed_hosts
    if not scope_ok:
        path=unquote(p.path)
        if any(segment in ('.','..') for segment in path.split('/')) or '\\' in path:raise ScraperError('UNSAFE_URL','Path traversal rejected.')
        scope_ok=any(host==scope['host'] and (path.startswith(scope['path_prefix']) if scope['path_prefix'].endswith('/') else path==scope['path_prefix'] or path.startswith(scope['path_prefix']+'/')) for scope in source.asset_scopes)
        if robots and p.path=='/robots.txt':scope_ok=any(host==scope['host'] for scope in source.asset_scopes)
    if not scope_ok:raise ScraperError('UNSAFE_URL','Host/path not approved for this source.')
    try:addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
    except OSError:raise ScraperError('DNS_FAILURE','DNS resolution failed.',True)
    ips=list(dict.fromkeys(row[4][0] for row in addresses))
    if not ips:raise ScraperError('DNS_FAILURE','No DNS address.',True)
    for value in ips:
        address=ipaddress.ip_address(value)
        if address.version==6 and address.ipv4_mapped:address=address.ipv4_mapped
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise ScraperError('UNSAFE_URL','Non-public DNS address rejected.')
    return url,host,ips[0]

@transaction.atomic
def reserve_host(host,delay):
    HostState.objects.get_or_create(host=host)
    state=HostState.objects.select_for_update().get(host=host);now=timezone.now()
    wait=max((state.next_request_at-now).total_seconds(),(state.busy_until-now).total_seconds() if state.busy_until else 0)
    if wait>0:return None,min(wait,120)
    token=uuid.uuid4();state.token=token;state.busy_until=now+timedelta(seconds=110);state.next_request_at=now+timedelta(seconds=delay);state.save()
    return token,0

def _retry_after(headers):
    value=headers.get('Retry-After','')
    try:return min(86400,max(0,int(value)))
    except ValueError:
        try:return min(86400,max(0,(parsedate_to_datetime(value)-timezone.now()).total_seconds()))
        except (ValueError,TypeError):return None

@dataclass
class FetchResult:
    url:str
    blob:object
    mime:str
    observation:object
    @property
    def body(self):return blob_path(self.blob).read_bytes()

class Fetcher:
    def __init__(self,source,job=None):self.source=source;self.job=job

    def robots(self,url):
        host=urlsplit(url).hostname
        cached=RobotsCache.objects.filter(host=host,checked_at__gt=timezone.now()-timedelta(hours=12)).first()
        if not cached:
            try:
                result=self.fetch(f'https://{host}/robots.txt','robots',robots=True,force=True)
                text=result.body.decode('utf-8','replace')
                if '<html' in text.lower():raise ScraperError('ROBOTS_UNCERTAIN','Robots returned HTML.')
                status=200
            except ScraperError as exc:
                if exc.code=='HTTP_404':text='';status=404
                elif exc.code=='ACCESS_BLOCKED':text='User-agent: *\nDisallow: /';status=403
                else:raise
            cached,_=RobotsCache.objects.update_or_create(host=host,defaults={'text':text,'status':status,'checked_at':timezone.now()})
        parser=RobotFileParser();parser.parse(cached.text.splitlines())
        if not parser.can_fetch(settings.SCRAPER_USER_AGENT,url):raise ScraperError('ROBOTS_DENIED','Robots exclusion disallows this URL.')
        return max(self.source.request_delay,parser.crawl_delay(settings.SCRAPER_USER_AGENT) or parser.crawl_delay('*') or 0)

    def fetch(self,url,kind='asset',robots=False,force=False):
        requested=canonical_url(url);url=requested;chain=[];started=time.monotonic()
        previous=Observation.objects.filter(source=self.source,request_url=requested,blob__isnull=False,status__in=[200,304]).order_by('-checked_at').first()
        for hop in range(6):
            url,host,ip=approved_address(url,self.source,robots)
            delay=self.source.request_delay if robots else self.robots(url)
            token=None
            while token is None:
                token,wait=reserve_host(host,delay)
                if token is None:
                    if time.monotonic()-started+wait>90:raise ScraperError('HOST_BUSY','Host busy; retry later.',True,wait)
                    time.sleep(min(wait,.5))
            connection=None;obs=None
            try:
                connection=http.client.HTTPSConnection(host,timeout=10,context=ssl.create_default_context())
                # TCP uses the validated address; HTTPSConnection still verifies/SNIs the hostname.
                connection._create_connection=lambda address,timeout,source_address=None:socket.create_connection((ip,443),timeout,source_address)
                headers={'User-Agent':settings.SCRAPER_USER_AGENT,'Accept-Encoding':'identity','Accept':'*/*'}
                if previous and not force and url==requested:
                    if previous.etag:headers['If-None-Match']=previous.etag
                    if previous.last_modified:headers['If-Modified-Since']=previous.last_modified
                parsed=urlsplit(url);path=urlunsplit(('','',parsed.path,parsed.query,''))
                connection.request('GET',path,headers=headers)
                response=connection.getresponse();status=response.status;mime=response.getheader('Content-Type','').split(';')[0].lower()
                obs=Observation.objects.create(source=self.source,job=self.job,request_url=requested,final_url=url,kind=kind,status=status,mime=mime,redirect_chain=chain,etag=response.getheader('ETag','')[:500],last_modified=response.getheader('Last-Modified','')[:200])
                if status in (301,302,303,307,308):
                    location=response.getheader('Location')
                    if not location:raise ScraperError('HTTP_REDIRECT','Redirect missing destination.')
                    chain.append({'url':url,'status':status});url=canonical_url(urljoin(url,location));continue
                if status==304:
                    if not previous or not previous.blob_id:raise ScraperError('HTTP_CACHE_MISS','304 without archived original.',True)
                    obs.blob=previous.blob;obs.save(update_fields=['blob']);return FetchResult(url,previous.blob,previous.mime,obs)
                if status in (401,403):raise ScraperError('ACCESS_BLOCKED','Access blocked; review source policy.')
                if status==429:raise ScraperError('RATE_LIMITED','Rate limited.',True,_retry_after(dict(response.headers)))
                if status in (408,425) or status>=500:raise ScraperError('HTTP_TRANSIENT',f'HTTP {status}.',True,_retry_after(dict(response.headers)))
                if status!=200:raise ScraperError('HTTP_'+str(status),'Unexpected HTTP status.')
                if response.getheader('Content-Encoding','identity').lower() not in ('identity',''):raise ScraperError('ENCODING_UNSUPPORTED','Compressed transport refused.')
                limit=settings.SCRAPER_MAX_HTML_BYTES if kind in ('listing','detail','robots') or mime in ('text/html','application/xhtml+xml') else settings.SCRAPER_MAX_FILE_BYTES
                size=response.getheader('Content-Length')
                if size and (not size.isdigit() or int(size)>limit):raise ScraperError('SIZE_LIMIT','Declared response exceeds byte limit.')
                def chunks():
                    while True:
                        remaining=90-(time.monotonic()-started)
                        if remaining<=0:raise ScraperError('HTTP_TIMEOUT','Overall fetch deadline exceeded.',True)
                        if connection.sock:connection.sock.settimeout(min(30,remaining))
                        chunk=response.read(65536)
                        if not chunk:break
                        yield chunk
                blob=archive_stream(chunks(),limit,mime)
                obs.blob=blob;obs.duration_ms=int((time.monotonic()-started)*1000);obs.save(update_fields=['blob','duration_ms'])
                return FetchResult(url,blob,mime,obs)
            except ScraperError as exc:
                if obs:
                    obs.error_code=exc.code;obs.duration_ms=int((time.monotonic()-started)*1000);obs.save(update_fields=['error_code','duration_ms'])
                raise
            except (OSError,http.client.HTTPException) as exc:
                Observation.objects.create(source=self.source,job=self.job,request_url=requested,final_url=url,kind=kind,redirect_chain=chain,error_code='HTTP_TRANSPORT',duration_ms=int((time.monotonic()-started)*1000))
                raise ScraperError('HTTP_TIMEOUT' if isinstance(exc,TimeoutError) else 'HTTP_TRANSPORT','Transport failure (see network/TLS configuration).',True) from exc
            finally:
                if connection:connection.close()
                HostState.objects.filter(host=host,token=token).update(token=None,busy_until=None,next_request_at=timezone.now()+timedelta(seconds=delay))
        raise ScraperError('REDIRECT_LIMIT','Too many redirects.')
