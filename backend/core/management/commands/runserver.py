"""Start local scraper children in the actual serving process, not the reload parent."""
from django.contrib.staticfiles.management.commands.runserver import Command as DjangoRunserver
from scraper.services import ServiceSupervisor


class Command(DjangoRunserver):
    def inner_run(self, *args, **options):
        supervisor = ServiceSupervisor().start()
        try:
            return super().inner_run(*args, **options)
        finally:
            supervisor.close()
