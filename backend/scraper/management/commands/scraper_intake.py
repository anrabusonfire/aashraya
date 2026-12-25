import signal
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from threading import Event
from scraper.intake import reconcile_additions


class Command(BaseCommand):
    help='Recover pending website additions at startup and watch the database inbox. No timed website crawling.'

    def add_arguments(self, parser):
        parser.add_argument('--once',action='store_true')

    def handle(self,*args,**options):
        stopping=Event()
        signal.signal(signal.SIGTERM,lambda *args:stopping.set())
        signal.signal(signal.SIGINT,lambda *args:stopping.set())
        while not stopping.is_set():
            close_old_connections()
            count=reconcile_additions()
            if count:self.stdout.write(f'new_website_jobs={count}')
            if options['once']:break
            stopping.wait(1)  # Database inbox responsiveness, not a website crawl interval.
