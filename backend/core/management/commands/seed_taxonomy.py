from django.core.management.base import BaseCommand
from django.db import transaction
from core.ingestion import vocabulary
from core.models import Term,Province

class Command(BaseCommand):
    help='Idempotently seed exact paired enums from the supplied bilingual schemas.'
    @transaction.atomic
    def handle(self,*args,**options):
        vocab=vocabulary()
        for kind in ['category','target_group','occupation']:
            for order,(code,token) in enumerate(vocab[kind].items()):
                parent=Term.objects.filter(kind=kind,code=code.rpartition('.')[0]).first()
                Term.objects.update_or_create(kind=kind,code=code,defaults={'token_ne':token,'name_en':code.split('.')[-1].replace('_',' ').capitalize(),'name_ne':token.split('.')[-1].replace('_',' '),'parent':parent,'order':order})
        for code,token in vocab['geo_province'].items():
            if code: Province.objects.update_or_create(code=code,defaults={'name_en':code.capitalize(),'name_ne':token.replace('_',' ')})
        self.stdout.write(self.style.SUCCESS(f'Seeded {Term.objects.count()} exact taxonomy nodes and seven provinces.'))
