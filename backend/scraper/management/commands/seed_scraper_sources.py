import json
from django.core.management.base import BaseCommand
from scraper.registry import seed

class Command(BaseCommand):
    help='Record nine official listing seeds; defaults to dry run, all new sources disabled.'
    def add_arguments(self,p):
        group=p.add_mutually_exclusive_group();group.add_argument('--apply',action='store_true');group.add_argument('--dry-run',action='store_true')
    def handle(self,*args,**options):
        rows=seed(options['apply'])
        self.stdout.write(json.dumps([{'key':s.key,'status':s.status,'enabled':s.enabled} for s in rows] if options['apply'] else rows,indent=2))
