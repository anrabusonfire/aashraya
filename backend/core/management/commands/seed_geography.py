"""Import the pinned, user-supplied community dataset without changing existing IDs."""
import json
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from core.models import Province, District, LocalLevel, Ward

PROVINCES = ['koshi','madhesh','bagmati','gandaki','lumbini','karnali','sudurpashchim']
TYPES = {1:'metropolitan_city',2:'sub_metropolitan_city',3:'municipality',4:'rural_municipality'}

class Command(BaseCommand):
    help = 'Import the pinned bibekoli Nepal geography snapshot (idempotent).'

    @transaction.atomic
    def handle(self, *args, **options):
        directory = settings.BASE_DIR / 'backend/fixtures/geography'
        def read(name):
            return json.loads((directory / (name + '.json')).read_text(encoding='utf-8'))
        provinces, districts, locals_ = read('provinces'), read('districts'), read('local_levels')
        for rows, key in [(provinces,'province_id'),(districts,'district_id'),(locals_,'municipality_id')]:
            if len({r[key] for r in rows}) != len(rows):
                raise CommandError('Duplicate source IDs; import aborted.')
        province_map = {}
        for row in provinces:
            code = PROVINCES[row['province_id']-1]
            province_map[row['province_id']], _ = Province.objects.update_or_create(code=code, defaults={'name_en':row['name'],'name_ne':row['nepali_name']})
        district_map = {}
        for row in districts:
            code = f"nepal-district-{row['district_id']}"
            # Rename the two old pilot identities in place; profile/coverage FKs remain valid.
            old = District.objects.filter(code='pilot-'+row['name'].lower()).first()
            if old and not District.objects.filter(code=code).exists():
                old.code = code
                old.save(update_fields=['code'])
            district_map[row['district_id']], _ = District.objects.update_or_create(code=code, defaults={'province':province_map[row['province_id']],'name_en':row['name'],'name_ne':row['nepali_name']})
        for row in locals_:
            count = row['ward_count']
            if type(count) is not int or count < 1 or count > 100:
                raise CommandError('Invalid ward count; import aborted.')
            local, _ = LocalLevel.objects.update_or_create(code=f"nepal-local-{row['municipality_id']}", defaults={'district':district_map[row['district_id']],'name_en':row['name'],'name_ne':row['nepali_name'],'type':TYPES[row['local_level_type_id']]})
            existing = set(Ward.objects.filter(local_level=local).values_list('ward_number',flat=True))
            if any(n > count for n in existing):
                raise CommandError('Existing wards exceed new source count; review before import.')
            Ward.objects.bulk_create([Ward(local_level=local,ward_number=n) for n in range(1,count+1) if n not in existing])
        self.stdout.write(self.style.SUCCESS(f'Imported {len(provinces)} provinces, {len(districts)} districts, {len(locals_)} local levels and {sum(r["ward_count"] for r in locals_)} wards.'))
