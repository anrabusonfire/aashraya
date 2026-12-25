"""URL-only enrollment, with bounded discovery and evidence-backed activation."""
import copy
import hashlib
import re
import uuid
from difflib import SequenceMatcher
from pathlib import PurePosixPath
from urllib.parse import urlsplit, urlunsplit
from xml.etree import ElementTree
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from core.models import SourceWebsite
from .models import SourceConfig, WebsiteSetup, Listing, RobotsCache, Job
from .jobs import enqueue, assert_lease
from .fetcher import Fetcher, canonical_url, approved_address
from .adapters import ScopedAdapter, file_link, text, validate_selectors
from .detection import soup, cms_name, section_links, policy_links, infer_listing, infer_detail, best_anchor, link_url, SECTION_WORDS
from .errors import ScraperError
from .selector_ai import suggest

RESTRICTIVE = re.compile(r'(?:no|not|prohibit\w*|forbid\w*|without.{0,30}permission).{0,100}(?:scrap\w*|crawl\w*|automated.{0,20}access|data.harvest)|(?:scrap\w*|crawl\w*|automated.{0,20}access).{0,100}(?:prohibit\w*|forbid\w*|not.allowed|prior.{0,20}permission)|(?:स्वचालित|स्क्रेपिङ|क्रलिङ).{0,80}(?:निषेध|प्रतिबन्ध|अनुमति)|(?:अनुमति बिना|स्वीकृति बिना).{0,80}(?:स्वचालित|संकलन|सङ्कलन)', re.I)


def related_title(first, second):
    normalize = lambda value: ''.join(c for c in value.casefold() if c.isalnum())
    left, right = normalize(first), normalize(second)
    return bool(left and right and (left in right or right in left or SequenceMatcher(None,left,right).ratio() >= .55))


@transaction.atomic
def start_setup(website, input_url, actor=None, policy_note=''):
    website = SourceWebsite.objects.select_for_update().get(pk=website.pk, deleted_at__isnull=True)
    host = urlsplit(website.base_url).hostname
    source, _ = SourceConfig.objects.get_or_create(website=website, defaults={
        'key': (slugify(host.replace('.', '-'))[:35] or 'website') + '-' + uuid.uuid4().hex[:8],
        'allowed_hosts': [host], 'request_delay': 3})
    job, created = enqueue(source, 'onboard_website', f'onboard:{source.pk}', priority=-30, max_attempts=3)
    if not created:
        return WebsiteSetup.objects.get(job=job), False
    if policy_note:
        source.policy_reviewed = True
        source.policy_notes = f'Explicit administrator access confirmation by {actor.pk if actor else "operator"} at {timezone.now().isoformat()}: {policy_note}'
    source.allowed_hosts=[host]
    source.enabled = False; source.status = 'needs_verification'; source.save()
    setup = WebsiteSetup.objects.create(source=source, job=job, input_url=input_url, requested_by=actor,
        report={'requests': 0, 'sections': [], 'issues': [], 'checks': {}, 'ai_calls': 0,
                'ai_configured':bool(settings.SCRAPER_AI_ENABLED and settings.SCRAPER_AI_ENDPOINT and settings.SCRAPER_AI_MODEL)})
    job.payload = {'setup_id': str(setup.pk)}; job.save(update_fields=['payload'])
    return setup, True


class Inspector:
    def __init__(self, job, setup):
        self.job = job; self.setup = setup; self.source = job.source
        self.report = setup.report or {}; self.report.setdefault('sections', []); self.report.setdefault('issues', [])
        self.report.setdefault('checks', {}); self.report.setdefault('ai_calls', 0)
        self.cache = {}; self.requests = 0; self.accepted = []; self.policies = set()
        self.pending_scope_reviews = []

    def check_current(self):
        assert_lease(self.job)
        self.source.refresh_from_db()
        latest = WebsiteSetup.objects.filter(source=self.source).first()
        if self.source.website.deleted_at or not latest or latest.pk != self.setup.pk or latest.state == 'disabled':
            raise ScraperError('SETUP_CANCELLED', 'Website setup was cancelled or superseded.')

    def progress(self, state, stage):
        self.check_current()
        self.setup.state = state; self.setup.stage = stage; self.setup.report = self.report
        self.setup.save(update_fields=['state', 'stage', 'report'])

    def fetch(self, url, kind='listing', source=None):
        self.check_current()
        if url in self.cache:
            return self.cache[url]
        if self.requests >= settings.SCRAPER_SETUP_MAX_REQUESTS:
            raise ScraperError('SETUP_BUDGET', 'Automatic inspection reached its request budget.')
        self.requests += 1; self.report['requests'] = self.requests
        result = Fetcher(source or self.source, self.job).fetch(url, kind)
        self.cache[url] = result
        return result

    def ai(self, listing, detail=None):
        # Count before I/O so retries cannot silently spend the allowance again.
        if self.report['ai_calls'] >= 2 or not settings.SCRAPER_AI_ENABLED or not settings.SCRAPER_AI_ENDPOINT or not settings.SCRAPER_AI_MODEL:
            return None
        self.report['ai_calls'] += 1
        self.setup.report = self.report; self.setup.save(update_fields=['report'])
        return suggest(listing, detail)

    def bootstrap(self):
        self.progress('discovering', 'Checking website accessibility and robots rules')
        # Only the common www alias is eligible during initial canonicalization.
        probe = copy.copy(self.source)
        host = urlsplit(self.source.website.base_url).hostname
        probe.allowed_hosts = [host, host[4:] if host.startswith('www.') else 'www.' + host]
        home = self.fetch(self.source.website.base_url, 'listing', probe)
        final_host = urlsplit(home.url).hostname
        root = f'https://{final_host}/'
        if final_host != host:
            if SourceWebsite.objects.filter(base_url=root, deleted_at__isnull=True).exclude(pk=self.source.website_id).exists():
                raise ScraperError('DUPLICATE_CANONICAL_WEBSITE', 'The redirected website is already registered.')
            self.source.website.base_url = root; self.source.website.save(update_fields=['base_url'])
            self.source.allowed_hosts = [final_host]; self.source.save(update_fields=['allowed_hosts'])
        dom = soup(home.body)
        site_name = dom.find('meta', property='og:site_name')
        name = site_name.get('content', '') if site_name else text(dom.title)
        if name:
            self.source.website.website_name = name[:250]
            self.source.website.save(update_fields=['website_name'])
        self.setup.cms = cms_name(dom); self.setup.save(update_fields=['cms'])
        self.report['checks']['accessibility'] = {'passed': True, 'url': home.url}
        self.policies.update(policy_links(dom, home.url))
        candidates = section_links(dom, home.url)
        input_parts = urlsplit(self.setup.input_url)
        if input_parts.path != '/' or input_parts.query:
            selected = urlunsplit(('https', final_host, input_parts.path, input_parts.query, ''))
            candidates.insert(0, {'url': selected, 'label': 'Provided publication page', 'score': 100})
        if len(candidates) < 2:
            candidates.extend(self.sitemap_sections(root))
        if not candidates:
            candidates = [{'url': home.url, 'label': 'Homepage publications', 'score': 0}]
        found = {}; queue = candidates[:16]; visited = set()
        while queue and len(found) < settings.SCRAPER_SETUP_MAX_SECTIONS and self.requests < settings.SCRAPER_SETUP_MAX_REQUESTS - 4:
            candidate = queue.pop(0)
            if candidate['url'] in visited:
                continue
            visited.add(candidate['url'])
            self.progress('discovering', 'Inspecting publication section: ' + candidate['url'][:130])
            try:
                page = self.fetch(candidate['url'])
                page_dom = soup(page.body)
                self.policies.update(policy_links(page_dom, page.url))
                proposal = infer_listing(page.body, page.url, self.source)
                if not proposal:
                    queue.extend(item for item in section_links(page_dom, page.url)[:4] if item['url'] not in visited)
                    ai_config = self.ai(page.body)
                    if ai_config:
                        parsed = ScopedAdapter(self.source, ai_config).parse_listing(page.body, page.url)
                        proposal = ('generic_html', ai_config, parsed)
                if not proposal:
                    self.report['issues'].append({'url': page.url, 'reason': 'No reliable repeated notice structure detected'})
                    continue
                adapter, config, parsed = proposal
                if adapter.startswith('mofaga_'):
                    self.setup.cms='MoFAGA / local government portal';self.setup.save(update_fields=['cms'])
                signature = tuple(sorted(item.identity for item in parsed.items))
                if signature in found:
                    continue
                section = self.verify_section(page, candidate, adapter, config, parsed)
                found[signature] = section
            except ScraperError as exc:
                if exc.code in ['STALE_LEASE', 'SETUP_CANCELLED']:
                    raise
                self.report['issues'].append({'url': candidate['url'], 'reason': exc.code})
        self.accepted = list(found.values())
        self.report['sections'] = self.accepted
        self.report['checks']['discovery'] = {'passed': bool(self.accepted), 'verified_sections': len(self.accepted), 'bounded': bool(queue)}
        self.report['checks']['sample_extraction'] = {'passed':bool(self.accepted),
            'samples_checked':sum(len(section['samples']) for section in self.accepted),
            'note':'Checks text presence, title correspondence, stable parsing and supported attachment extraction. This is not a factual OCR accuracy certification.'}

    def sitemap_sections(self, root):
        robots = RobotsCache.objects.filter(host=urlsplit(root).hostname).first()
        maps = re.findall(r'^Sitemap:\s*(https://\S+)', robots.text if robots else '', re.I | re.M)[:2]
        maps = [url for url in maps if urlsplit(url).hostname == urlsplit(root).hostname] or [root + 'sitemap.xml']
        candidates = []
        for url in maps[:2]:
            try:
                result = self.fetch(url, 'listing')
                if b'<!DOCTYPE' in result.body.upper() or b'<!ENTITY' in result.body.upper():
                    continue
                document = ElementTree.fromstring(result.body)
                for node in document.iter():
                    if node.tag.rsplit('}', 1)[-1] != 'loc' or not node.text:
                        continue
                    target = link_url(root, node.text)
                    if target and urlsplit(target).hostname == urlsplit(root).hostname and SECTION_WORDS.search(urlsplit(target).path) and not file_link(target):
                        candidates.append({'url': target, 'label': 'Publication page from sitemap', 'score': 1})
                    if len(candidates) >= 12:
                        break
            except (ScraperError, ElementTree.ParseError):
                continue
        return candidates

    def attachment(self, url):
        host = urlsplit(url).hostname
        if host in self.source.allowed_hosts:
            return self.fetch(url, 'asset')
        path = urlsplit(url).path
        directory = str(PurePosixPath(path).parent).rstrip('/') + '/'
        if directory == '/' or '%' in directory or any(part in ['.', '..'] for part in directory.split('/')):
            raise ScraperError('ATTACHMENT_SCOPE_UNCLEAR', 'The external attachment needs a narrower validated document location.')
        scope = {'host': host, 'path_prefix': directory}
        probe = copy.copy(self.source)
        probe.asset_scopes = list(self.source.asset_scopes) + [scope]
        approved_address(url, probe)
        result = self.fetch(url, 'asset', probe)
        # MIME alone is not trusted. Detection and extraction below must accept the bytes.
        from .extractors.formats import sniff, ExtractionError
        from .archive import blob_path
        try:
            sniff(blob_path(result.blob))
        except ExtractionError as exc:
            raise ScraperError(exc.code, 'Linked external file is not a supported document.')
        if scope not in self.source.asset_scopes:
            self.source.asset_scopes = list(self.source.asset_scopes) + [scope]
            self.source.save(update_fields=['asset_scopes'])
        self.report.setdefault('attachment_locations', []).append({'scope': scope, 'linked_from_official_content': True, 'sample_url': url, 'sha256': result.blob.sha256})
        return result

    def verify_section(self, page, candidate, adapter, config, parsed):
        self.progress('verifying', 'Checking sample parsing and document extraction')
        section = {'url': page.url, 'label': candidate['label'], 'adapter': adapter, 'selectors': config,
                   'notice_count': len(parsed.items), 'sample_titles': [item.title for item in parsed.items[:3]], 'samples': []}
        if not parsed.items or any(not item.title.strip() for item in parsed.items):
            raise ScraperError('PARSING_INCOMPLETE', 'No usable notice titles detected.')
        if parsed.next_page_urls:
            following = self.fetch(parsed.next_page_urls[0])
            second = ScopedAdapter(self.source, config).parse_listing(following.body, following.url)
            if second.content_signature == parsed.content_signature:
                raise ScraperError('PAGINATION_LOOP', 'The next page repeats the same notice identities.')
            section['pagination_verified'] = True
        elif soup(page.body).select_one('.pagination a[href], .pager a[href], .nav-links a[href]'):
            raise ScraperError('PAGINATION_UNCERTAIN', 'Pagination exists but a reliable next-page selector was not found.')
        else:
            section['pagination_verified'] = 'No pagination controls observed'
        verified_config = None
        for item in parsed.items[:2]:
            sample = {'url': item.url, 'title': item.title, 'flags': []}
            blocks = []; attachments = []
            if item.direct:
                attachments = [item.url]
                verified_config = verified_config or {**config, 'detail_container': 'main', 'detail_title': 'h1'}
            else:
                detail_page = self.fetch(item.url, 'detail')
                proposal = infer_detail(detail_page.body, detail_page.url, self.source, config)
                if not proposal:
                    ai_config = self.ai(page.body, detail_page.body)
                    if ai_config and ai_config.get('detail_container'):
                        combined = {**config, **{key:value for key,value in ai_config.items() if key.startswith('detail_') or key=='attachment_selector'}}
                        validate_selectors(combined)
                        proposal = (combined, ScopedAdapter(self.source, combined).parse_detail(detail_page.body, detail_page.url))
                if not proposal:
                    raise ScraperError('DETAIL_DETECTION_FAILED', 'Could not isolate the sample notice body.')
                proposed_config, detail = proposal
                if not related_title(item.title, detail.title):
                    ai_config = self.ai(page.body, detail_page.body)
                    if ai_config:
                        proposed_config = {**config, **{key:value for key,value in ai_config.items() if key.startswith('detail_') or key=='attachment_selector'}}
                        detail = ScopedAdapter(self.source,proposed_config).parse_detail(detail_page.body,detail_page.url)
                    if not related_title(item.title,detail.title):
                        raise ScraperError('TITLE_MATCH_UNCERTAIN','The detail heading does not match the listing notice.')
                if verified_config:
                    # One listing configuration must work on both independently fetched details.
                    detail = ScopedAdapter(self.source, verified_config).parse_detail(detail_page.body, detail_page.url)
                    if not related_title(item.title,detail.title):
                        raise ScraperError('DETAIL_TEMPLATE_INCONSISTENT','One detail configuration did not match both sample notices.')
                else:
                    verified_config = proposed_config
                blocks = list(detail.body_blocks)
                attachments = [ref.url for ref in detail.attachments]
                sample['detail_title'] = detail.title
            extracted = '\n'.join(block['text'] for block in blocks)
            document_links = [url for url in attachments if file_link(url)]
            selected = (document_links or attachments)[:1]
            for url in selected:
                response = self.attachment(url)
                from .pipeline import parse_archived
                result = parse_archived(response.blob, self.job)
                flags = result.get('warnings', [])
                if result.get('error') or any(flag.startswith('PAGE_') for flag in flags):
                    raise ScraperError(result.get('error') or 'SAMPLE_EXTRACTION_INCOMPLETE', 'Sample attachment could not be completely extracted.')
                extracted += '\n' + '\n'.join(block['text'] for block in result.get('blocks', []))
                sample['flags'].extend(flags)
                sample['document_sha256'] = response.blob.sha256
                sample['attachment_url'] = url
            if sum(character.isalpha() or character.isdigit() for character in extracted) < 25:
                raise ScraperError('SAMPLE_TEXT_EMPTY', 'The sample yielded insufficient substantive text.')
            # Resolve every observed external file origin in the two samples, without bulk downloads.
            for url in document_links[1:4]:
                if urlsplit(url).hostname not in self.source.allowed_hosts and not any(urlsplit(url).hostname == scope['host'] and urlsplit(url).path.startswith(scope['path_prefix']) for scope in self.source.asset_scopes):
                    self.attachment(url)
            sample.update(characters=len(extracted), preview=extracted[:1200], text_sha256=hashlib.sha256(extracted.encode()).hexdigest(),
                          attachment_count=len(attachments), passed=True)
            section['samples'].append(sample)
        section['selectors'] = verified_config
        section['passed'] = True
        return section

    def policy(self):
        self.progress('verifying', 'Assessing robots rules and published access terms')
        restrictions = []; policy_errors = []
        for url in sorted(self.policies)[:3]:
            try:
                page = self.fetch(url, 'detail')
                policy_text=text(soup(page.body))
                if len(policy_text.strip())<100:
                    policy_errors.append({'url':url,'reason':'POLICY_TEXT_UNREADABLE'})
                match = RESTRICTIVE.search(policy_text)
                if match:
                    restrictions.append({'url': url, 'excerpt': match[0][:240]})
            except ScraperError as exc:
                policy_errors.append({'url': url, 'reason': exc.code})
        robots = RobotsCache.objects.filter(host=self.source.allowed_hosts[0]).first()
        explicit = bool(self.source.policy_reviewed and self.source.policy_notes.strip() and not self.source.policy_notes.startswith('Automatic access assessment:'))
        if (restrictions or policy_errors) and not self.source.policy_notes.startswith('Explicit administrator access confirmation by '):
            explicit=False
        allowed_robot_statuses=[200] if settings.SCRAPER_REQUIRE_EXPLICIT_POLICY else [200,404]
        automatic = bool(robots and robots.status in allowed_robot_statuses and not restrictions and (not policy_errors or not settings.SCRAPER_REQUIRE_EXPLICIT_POLICY))
        approved = explicit or automatic
        decision = {'passed': approved, 'basis': 'administrator_confirmation' if explicit else 'prototype_public_access' if automatic and not settings.SCRAPER_REQUIRE_EXPLICIT_POLICY else 'robots_and_published_terms' if automatic else 'clarification_required',
                    'robots_status': robots.status if robots else None, 'inspected_terms': sorted(self.policies)[:3],
                    'restrictions': restrictions, 'unreadable_terms': policy_errors,
                    'note': 'Access assessment only; this does not grant a republication license or prove OCR accuracy.'}
        self.report['checks']['access_policy'] = decision
        return approved

    @transaction.atomic
    def finish(self, policy_passed):
        self.check_current()
        source = SourceConfig.objects.select_for_update().get(pk=self.source.pk)
        if not self.accepted:
            state = 'needs_help'; stage = 'Automatic detection could not verify a usable publication section'
        elif not policy_passed:
            state = 'needs_policy'; stage = 'Technical checks passed; access-policy clarification is required'
        else:
            state = 'active'; stage = 'Automatic checks passed; starting the initial crawl and extraction'
        # Save verified proposals even when access review is pending, for inspection/retry.
        for index, section in enumerate(self.accepted):
            listing = source.listings.filter(url=section['url']).first()
            if listing is None:
                listing = Listing(source=source, key='auto-' + hashlib.sha256(section['url'].encode()).hexdigest()[:12], url=section['url'])
            listing.adapter = section['adapter']; listing.selectors = section['selectors']
            label = section['label']
            listing.kind = 'legal' if re.search(r'law|act|rule|provision|कानून|कानुन|ऐन|नियम|कार्यविधि', label, re.I) else 'notice'
            listing.enabled = state == 'active'; listing.save()
        if self.accepted:
            source.adapter = self.accepted[0]['adapter']; source.selectors = self.accepted[0]['selectors']
        source.enabled = state == 'active'; source.status = 'verified' if state == 'active' else 'needs_verification'
        if state == 'active':
            source.policy_reviewed = True
            if self.report['checks']['access_policy']['basis'] != 'administrator_confirmation':
                source.policy_notes = 'Automatic access assessment: public accessibility and applicable robots checks passed. Prototype accepts absent robots/unreadable terms without an explicit access prohibition. See website setup report.' if not settings.SCRAPER_REQUIRE_EXPLICIT_POLICY else 'Automatic access assessment: robots permits requests; linked access terms inspected without detected restrictions. See website setup report.'
            source.verified_at = timezone.now(); source.failure_count = 0; source.last_error = ''; source.pause_until = None
            source.full_clean()
        source.save()
        self.setup.state = state; self.setup.stage = stage; self.setup.completed_at = timezone.now(); self.setup.report = self.report
        self.setup.save()
        if state == 'active':
            from .intake import queue_initial_ingestion
            queue_initial_ingestion(source,self.setup)


def run_setup(job):
    if not settings.SCRAPER_ENABLED:
        raise ScraperError('ENGINE_DISABLED', 'Scraper runtime is disabled.', True, 60)
    setup = WebsiteSetup.objects.get(job=job)
    inspector = Inspector(job, setup)
    try:
        inspector.bootstrap()
        inspector.finish(inspector.policy())
    except ScraperError as exc:
        if exc.code == 'STALE_LEASE':
            raise
        if exc.code == 'SETUP_CANCELLED':
            WebsiteSetup.objects.filter(pk=setup.pk).update(state='disabled', stage='Setup cancelled', completed_at=timezone.now())
            return
        inspector.report['issues'].append({'reason': exc.code})
        setup.state = 'blocked' if exc.code in ['ROBOTS_DENIED', 'ACCESS_BLOCKED', 'UNSAFE_URL'] else 'needs_help'
        setup.stage = str(exc)[:200]; setup.report = inspector.report; setup.completed_at = timezone.now(); setup.save()
        if exc.retryable:
            if job.attempts<job.max_attempts:
                setup.state = 'queued'; setup.stage = 'Temporary failure; waiting for a bounded retry'; setup.save(update_fields=['state', 'stage'])
            raise
    except Exception:
        WebsiteSetup.objects.filter(pk=setup.pk).update(state='needs_help',stage='Unexpected setup error; inspect the job and retry after correction.',completed_at=timezone.now())
        raise
