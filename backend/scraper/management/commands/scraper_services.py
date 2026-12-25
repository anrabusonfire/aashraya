import signal
from django.core.management.base import BaseCommand
from scraper.services import ServiceSupervisor


class Command(BaseCommand):
    help = 'Supervise the four native scraper services; runserver does this automatically.'

    def handle(self, *args, **options):
        supervisor = ServiceSupervisor().start()
        def stop(*args):
            supervisor.stop_event.set()
        signal.signal(signal.SIGINT, stop); signal.signal(signal.SIGTERM, stop)
        try:
            while not supervisor.stop_event.wait(1):
                pass
        finally:
            supervisor.close()
