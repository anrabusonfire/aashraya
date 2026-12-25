"""Bounded DOM inspection. Proposals are data and must pass actual parsing checks."""
import re
from collections import defaultdict
from urllib.parse import urlsplit, urljoin
from bs4 import BeautifulSoup, Tag
from .adapters import ScopedAdapter, text, file_link, validate_selectors
from .errors import ScraperError
from .fetcher import canonical_url
from .registry import VERIFIED_SELECTORS

SECTION_WORDS = re.compile(r'notice|notification|publication|downloads?|laws?|legislation|acts?|rules?|regulations?|provisions?|directives?|circulars?|polic(?:y|ies)|guidelines?|news|सूचना|समाचार|प्रकाशन|कानून|कानुन|ऐन|नियम|कार्यविधि|निर्देशिका|परिपत्र|नीति|दस्तावेज', re.I)
POLICY_WORDS = re.compile(r'terms|acceptable.use|usage.policy|सर्त|शर्त|प्रयोगका', re.I)
DATE_PATTERN = re.compile(r'[0-9०-९]{2,4}\s*[-/।.]\s*[0-9०-९]{1,2}\s*[-/।.]\s*[0-9०-९]{1,4}|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b|बैशाख|वैशाख|जेठ|असार|श्रावण|भाद्र|आश्विन|कार्तिक|मंसिर|पौष|माघ|फाल्गुन|चैत्र', re.I)
NAV_WORDS = re.compile(r'^(home|about|contact|login|register|search|download|view|read more|details|next|previous|गृहपृष्ठ|सम्पर्क|डाउनलोड|थप)$', re.I)


def soup(body):
    return BeautifulSoup(body, 'lxml')


def link_url(base, value):
    try:
        return canonical_url(urljoin(base, value.strip()))
    except (ScraperError, ValueError, AttributeError):
        return None


def cms_name(dom):
    generator = dom.find('meta', attrs={'name': re.compile('^generator$', re.I)})
    value = (generator.get('content', '') if generator else '').lower()
    markup = str(dom)[:100000].lower()
    if dom.select_one('.category-1-grid, .org-table-wrapper, #flipbookContainer'):
        return 'MoFAGA / local government portal'
    if 'wordpress' in value or '/wp-content/' in markup:
        return 'WordPress'
    if 'drupal' in value or 'drupalsettings' in markup:
        return 'Drupal'
    if 'joomla' in value:
        return 'Joomla'
    return 'HTML / custom template'


def section_links(dom, base):
    found = {}
    host = urlsplit(base).hostname
    for anchor in dom.select('a[href]')[:2000]:
        url = link_url(base, anchor['href'])
        label = text(anchor)
        if not url or urlsplit(url).hostname != host or file_link(url):
            continue
        path = urlsplit(url).path
        if re.search(r'/content/\d+|/\d{4}/\d{2}/|login|logout|search|mailto', path, re.I):
            continue
        combined = label + ' ' + path
        if not SECTION_WORDS.search(combined):
            continue
        score = 3 * len(SECTION_WORDS.findall(combined))
        if anchor.find_parent(['nav', 'header', 'footer']):
            score += 5
        if re.search(r'category|notices?|publications?|downloads?|laws?|legislation|acts?|regulations?|circulars?', path, re.I):
            score += 5
        if len(label) > 100 or len(path.split('/')) > 6:
            score -= 8
        if score > 0:
            current = found.get(url)
            if not current or score > current['score']:
                found[url] = {'url': url, 'label': label[:150] or path, 'score': score}
    return sorted(found.values(), key=lambda row: -row['score'])


def policy_links(dom, base):
    found = []
    for anchor in dom.select('a[href]')[:2000]:
        if not POLICY_WORDS.search(text(anchor) + ' ' + anchor['href']):
            continue
        url = link_url(base, anchor['href'])
        if url and urlsplit(url).hostname == urlsplit(base).hostname and not file_link(url):
            found.append(url)
    return list(dict.fromkeys(found))[:3]


def identifier(value):
    return bool(re.fullmatch(r'[A-Za-z_][A-Za-z0-9_-]{0,90}', value or ''))


def token(node):
    classes = [c for c in node.get('class', []) if identifier(c) and c not in ['active', 'odd', 'even', 'first', 'last']][:3]
    return node.name + ''.join('.' + c for c in classes)


def css_path(node, stop=None):
    parts = []
    while isinstance(node, Tag) and node is not stop and node.name != '[document]':
        if stop is None and identifier(node.get('id')):
            parts.insert(0, '#' + node['id'])
            break
        segment = token(node)
        if node.parent:
            siblings = [n for n in node.parent.find_all(node.name, recursive=False)]
            if len(siblings) > 1:
                position = next((i for i, n in enumerate(siblings, 1) if n is node), 1)
                segment += f':nth-of-type({position})'
        parts.insert(0, segment)
        node = node.parent
    result = ' > '.join(parts)
    return result if len(result) <= 300 else ''


def best_anchor(row, base):
    candidates = []
    for anchor in row.select('a[href]')[:40]:
        url = link_url(base, anchor['href'])
        label = text(anchor)
        if not url or not label or NAV_WORDS.fullmatch(label) or url == base:
            continue
        if urlsplit(url).hostname != urlsplit(base).hostname and not file_link(url):
            continue
        score = min(len(label), 180) + (40 if anchor.find_parent(['h1', 'h2', 'h3', 'h4']) else 0)
        score += 15 if file_link(url) else 0
        candidates.append((score, anchor))
    return max(candidates, key=lambda item: item[0])[1] if candidates else None


def next_selector(dom):
    for selector in ['a[rel~="next"]', '.pagination .next__pagination', '.pagination a.next',
                     '.nav-links a.next', '.pager__item--next a', '.pagination .active + li a',
                     '.pager__item.is-active + li a']:
        if dom.select_one(selector):
            return selector
    for anchor in dom.select('a[href]'):
        label = text(anchor)
        if label and re.fullmatch(r'(next(?: page)?|अर्को(?: पृष्ठ)?|अगाडि|›|»|→)', label, re.I):
            value = label.replace('\\', '\\\\').replace('"', '\\"')
            return f'a:-soup-contains("{value}")'
    return ''


def date_selector(row):
    for selector in ['time[datetime]', '.post__date', '.date', '.post-date', '.entry-date', '.views-field-created', '.published', '[itemprop="datePublished"]']:
        if row.select_one(selector):
            return selector
    for node in row.find_all(['td', 'span', 'small', 'time']):
        if DATE_PATTERN.search(text(node)) and len(text(node)) < 100:
            return css_path(node, row)
    return ''


def infer_listing(body, url, source):
    dom = soup(body)
    proposals = []
    for key, adapter in [('kapilvastu', 'mofaga_cards'), ('banganga', 'mofaga_table')]:
        if dom.select_one(VERIFIED_SELECTORS[key]['listing_container']):
            proposals.append((adapter, dict(VERIFIED_SELECTORS[key]), 1000))
    groups = {}
    for anchor in dom.select('a[href]')[:1500]:
        if anchor.find_parent(['nav', 'footer']) or (anchor.find_parent('header') and not anchor.find_parent('article')):
            continue
        row = anchor.parent
        for _ in range(4):
            if not isinstance(row, Tag) or not isinstance(row.parent, Tag) or row.name in ['body', 'html', 'nav', 'footer']:
                break
            groups[id(row.parent)] = row.parent
            row = row.parent
    for parent in groups.values():
        children = [child for child in parent.find_all(recursive=False) if isinstance(child, Tag) and child.name not in ['script', 'style']]
        by_tag = defaultdict(list)
        for child in children:
            if best_anchor(child, url) is not None:
                by_tag[child.name].append(child)
        for tag, rows in by_tag.items():
            if len(rows) < 2 or len(rows) > 150:
                continue
            first = rows[0]
            anchor = best_anchor(first, url)
            common = set(first.get('class', []))
            for row in rows[1:]:
                common &= set(row.get('class', []))
            item = tag + ''.join('.' + c for c in sorted(common) if identifier(c) and c not in ['active', 'odd', 'even', 'first', 'last'])
            container = css_path(parent)
            title = css_path(anchor, first)
            if tag == 'tr':
                cells = first.find_all(['td', 'th'], recursive=False)
                if cells:
                    index = max(range(len(cells)), key=lambda i: len(text(cells[i])))
                    title = f'{cells[index].name}:nth-child({index + 1})'
            if not container or not title or len(item) > 300:
                continue
            config = {'listing_container': container, 'item': item, 'title': title, 'attachment_selector': 'a[href], img, iframe, object, embed'}
            date = date_selector(first)
            if date:
                config['date'] = date
            following = next_selector(dom)
            if following:
                config['next'] = following
            score = min(len(rows), 25) * 3 + (30 if date else 0) + (25 if tag in ['tr', 'article'] else 0)
            score += 30 if any(SECTION_WORDS.search(text(row)) for row in rows[:5]) else 0
            link_density = sum(len(row.select('a[href]')) for row in rows) / len(rows)
            score -= max(0, link_density - 4) * 12
            if score > 10:
                proposals.append(('generic_html', config, score))
    for adapter, config, score in sorted(proposals, key=lambda item: -item[2]):
        try:
            parsed = ScopedAdapter(source, config).parse_listing(body, url)
            if len(parsed.items) >= (1 if score>=1000 else 2) and all(len(item.title) >= 4 for item in parsed.items):
                return adapter, config, parsed
        except (ScraperError, ValueError):
            continue
    return None


def infer_detail(body, url, source, listing_config):
    dom = soup(body)
    config = dict(listing_config)
    title = dom.select_one('h1.news__title, article h1, main h1, h1.entry-title') or dom.find('h1') or dom.find('h2')
    if title:
        config['detail_title'] = css_path(title)
    candidates = []
    for priority, selector in enumerate(['.detail__page-inner > .detail__page-inner-image', '.entry-content',
                                         '.field--name-body', '.node__content', '[itemprop="articleBody"]',
                                         '.article-content', '.post-content', 'main article', 'article', 'main', '#content', '#main-content']):
        for container in dom.select(selector)[:4]:
            if container.find_parent(['nav', 'footer', 'header']):
                continue
            cleaned = soup(str(container))
            for node in cleaned.select('nav, footer, script, style, .related-posts, .related-news, .detail__related-news, .share__widget, .riri__audio'):
                node.decompose()
            words = text(cleaned)
            links = sum(len(text(a)) for a in container.select('a[href]'))
            density = links / max(len(words), 1)
            files = len([a for a in container.select('a[href]') if file_link(a.get('href', ''))]) + len(container.select('iframe, object, embed, img'))
            if density > .85 and not files:
                continue
            score = min(len(words), 12000) * (1 - density) + min(files, 4) * 200 + (1000 if priority < 5 else 0)
            candidates.append((score, container))
    if not candidates:
        # Plain custom pages sometimes have only an identified content wrapper.
        for paragraph in dom.find_all('p')[:150]:
            if len(text(paragraph)) > 80 and paragraph.parent and paragraph.parent.name not in ['body', 'html']:
                candidates.append((len(text(paragraph.parent)), paragraph.parent))
    if not candidates:
        return None
    container = max(candidates, key=lambda item: item[0])[1]
    config['detail_container'] = css_path(container)
    if not config['detail_container']:
        return None
    date = next((selector for selector in ['.detail__page-inner .meta.date', 'time[datetime]', '.entry-date', '[itemprop="datePublished"]', '.date'] if dom.select_one(selector)), '')
    if date:
        config['detail_date'] = date
    validate_selectors(config)
    detail = ScopedAdapter(source, config).parse_detail(body, url)
    if not detail.title or (not detail.attachments and sum(len(block['text']) for block in detail.body_blocks) < 25):
        return None
    return config, detail
