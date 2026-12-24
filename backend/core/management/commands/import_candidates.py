import json
from django.core.management.base import BaseCommand,CommandError
from django.db import transaction
from core.models import User
from core.ingestion import validate_extraction_output,normalize_candidate,publish_scheme

class Command(BaseCommand):
    help='Validate a producer envelope. Dry run by default; staff-reviewed --apply required to publish.'
    def add_arguments(self,p):
        p.add_argument('--file',required=True); p.add_argument('--apply',action='store_true'); p.add_argument('--actor'); p.add_argument('--approve',action='store_true')
    @transaction.atomic
    def handle(self,*args,**o):
        with open(o['file'],encoding='utf-8') as f: envelope=json.load(f)
        if not envelope.get('idempotency_key'): raise CommandError('Producer idempotency_key required.')
        pairs=validate_extraction_output(envelope['output'],envelope['document_text'],envelope['schema_version'])
        drafts=[]
        for pair in pairs:
            draft=normalize_candidate(pair,{**envelope['source'],'document_text':envelope['document_text']})
            drafts.append(draft)
        self.stdout.write(f'{len(drafts)} valid candidates; {sum(bool(d.unresolved) for d in drafts)} need geography resolution. Raw envelope retained by caller; no network requests.')
        if o['apply']:
            if not o['approve'] or not o['actor']: raise CommandError('--apply requires --approve and --actor staff-email.')
            actor=User.objects.get(email=o['actor'],is_staff=True)
            if any(d.unresolved for d in drafts): raise CommandError('Resolve geography before publication.')
            # Re-import is intentionally rejected until a reviewer reconciles document identity.
            from core.models import DocumentVersion
            import hashlib
            digest=hashlib.sha256(envelope['document_text'].encode()).hexdigest()
            if DocumentVersion.objects.filter(content_hash=digest).exists(): raise CommandError('Document already published; review amendment/revision identity.')
            for draft in drafts:
                draft.approved=True
                self.stdout.write(str(publish_scheme(draft,actor).pk))
