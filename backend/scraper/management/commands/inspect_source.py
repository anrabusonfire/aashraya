import json
from dataclasses import asdict
from django.core.management.base import BaseCommand,CommandError
from scraper.models import SourceConfig,Listing
from scraper.fetcher import Fetcher
from scraper.adapters import adapter_for

class Command(BaseCommand):
    help='Low-rate public HTTP/robots inspection. Does not activate sources or create schemes.'
    def add_arguments(self,p):p.add_argument('--key',required=True);p.add_argument('--listing',default='news_notice');p.add_argument('--max-pages',type=int,default=1)
    def handle(self,*args,**o):
        source=SourceConfig.objects.get(key=o['key']);listing=Listing.objects.get(source=source,key=o['listing']);url=listing.url;results=[];visited=set()
        if not source.selectors:raise CommandError('No verified selectors: inspect raw structure offline before configuring an adapter.')
        try:
            for i in range(min(max(o['max_pages'],1),3)):
                if url in visited:break
                visited.add(url);result=Fetcher(source).fetch(url,'listing',force=True);parsed=adapter_for(source,listing).parse_listing(result.body,result.url)
                results.append({'listing_url':result.url,'count':len(parsed.items),'identities':[item.identity for item in parsed.items],'next':parsed.next_page_urls,'signature':parsed.content_signature})
                if not parsed.next_page_urls:break
                url=parsed.next_page_urls[0]
        except Exception as exc:
            raise CommandError(getattr(exc,'code',type(exc).__name__))
        self.stdout.write(json.dumps(results,indent=2))
