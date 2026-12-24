import json
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from core.models import Province,District,LocalLevel,Ward

class Command(BaseCommand):
    help='Import reviewed geography JSON, or the explicitly limited demo pilot district set.'
    def add_arguments(self,parser):
        parser.add_argument('--file')
        parser.add_argument('--pilot',action='store_true')
    @transaction.atomic
    def handle(self,*args,**options):
        if options['pilot']:
            if not settings.DEMO_MODE: raise CommandError('Pilot geography requires DEMO_MODE=true.')
            data={'districts':[{'code':'pilot-kathmandu','province':'bagmati','name_en':'Kathmandu','name_ne':'काठमाडौं'},{'code':'pilot-lalitpur','province':'bagmati','name_en':'Lalitpur','name_ne':'ललितपुर'}],'local_levels':[],'wards':[]}
        elif options['file']:
            with open(options['file'],encoding='utf-8') as stream: data=json.load(stream)
            if not data.get('reviewed') or not data.get('source'): raise CommandError('Import requires reviewed=true and a source reference.')
        else: raise CommandError('Specify --file or --pilot.')
        for item in data.get('districts',[]):
            item=dict(item); province=Province.objects.get(code=item.pop('province')); code=item.pop('code')
            District.objects.update_or_create(code=code,defaults={'province':province,**item})
        for item in data.get('local_levels',[]):
            item=dict(item); district=District.objects.get(code=item.pop('district')); code=item.pop('code')
            row=LocalLevel(code=code,district=district,**item); row.full_clean(exclude=['id'],validate_unique=False)
            LocalLevel.objects.update_or_create(code=code,defaults={'district':district,**item})
        for item in data.get('wards',[]):
            ward=Ward(local_level=LocalLevel.objects.get(code=item['local_level']),ward_number=item['ward_number']); ward.full_clean(validate_unique=False,validate_constraints=False)
            Ward.objects.get_or_create(local_level=ward.local_level,ward_number=ward.ward_number)
        self.stdout.write(self.style.SUCCESS('Geography imported. Pilot mode includes only two districts; no local levels or wards invented.'))
