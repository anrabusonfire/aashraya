import json
from django.core.management.base import BaseCommand,CommandError
from core.models import SourceDocument,User

class Command(BaseCommand):
    help='Inspect ingested document provenance/status; --text requires a staff actor.'
    def add_arguments(self,p):p.add_argument('--id',required=True);p.add_argument('--text',action='store_true');p.add_argument('--actor')
    def handle(self,*args,**o):
        doc=SourceDocument.objects.get(pk=o['id'])
        result={'id':str(doc.pk),'url':doc.source_page_url,'direct_url':doc.direct_document_url,'versions':[{'id':str(v.pk),'number':v.version_number,'status':v.status,'bundle_sha256':v.content_hash,'text_sha256':v.text_sha256,'quality_flags':v.quality_flags,'asset_count':v.ingested_assets.count()} for v in doc.versions.order_by('version_number')]}
        if o['text']:
            if not o['actor'] or not User.objects.filter(email=o['actor'],is_staff=True,is_active=True).exists():raise CommandError('Active staff --actor required to inspect private text.')
            result['text']={str(v.pk):v.cleaned_text for v in doc.versions.all()}
        self.stdout.write(json.dumps(result,ensure_ascii=True,indent=2))
