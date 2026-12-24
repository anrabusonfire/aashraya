"""Reviewed, transactional publication boundary. No fetching or model calls."""
import json
import hashlib
from dataclasses import dataclass,field
from urllib.parse import urlsplit
from django.conf import settings
from django.core.exceptions import ValidationError,PermissionDenied
from django.db import transaction
from django.db.models import Max
from django.utils.text import slugify
from jsonschema import Draft202012Validator
from .models import *

SCHEMA_VERSION='welfare-extraction-v1'

def schemas():
    return [json.loads((settings.BASE_DIR/'docs'/'schemas'/f'Aashraya_{language}_Schema.json').read_text(encoding='utf-8')) for language in ['English','Nepali']]

def vocabulary():
    en,ne=schemas()
    result={}
    for field in ['category','occupation','target_group']:
        a=en['properties'][field]['items']['enum']; b=ne['properties'][field]['items']['enum']
        if len(a)!=len(b) or len(set(a))!=len(a) or len(set(b))!=len(b): raise ValidationError('Vocabulary alignment failure.')
        result[field]=dict(zip(a,b))
    for field in ['benefit_frequency']:
        result[field]=dict(zip(en['properties'][field]['enum'],ne['properties'][field]['enum']))
    result['amount_type']=dict(zip(en['properties']['amount']['properties']['type']['enum'],ne['properties']['amount']['properties']['type']['enum']))
    for field in ['level','province','local_level_type']:
        result['geo_'+field]=dict(zip(en['properties']['geography']['items']['properties'][field]['enum'],ne['properties']['geography']['items']['properties'][field]['enum']))
    return result

def safe_url(url):
    if not url: return None
    parts=urlsplit(url)
    if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password:
        raise ValidationError('Source links must be absolute HTTP(S) URLs without credentials.')
    return url

def validate_extraction_output(output,document_text,schema_version=SCHEMA_VERSION):
    if schema_version!=SCHEMA_VERSION: raise ValidationError('Unsupported extraction schema version.')
    if set(output)!= {'english','nepali'} or not isinstance(output['english'],list) or not isinstance(output['nepali'],list) or not output['english'] or len(output['english'])!=len(output['nepali']):
        raise ValidationError('Nonempty, aligned English and Nepali arrays required.')
    vocab=vocabulary(); en_schema,ne_schema=schemas()
    pairs=[]
    for en,ne in zip(output['english'],output['nepali']):
        for record,schema in [(en,en_schema),(ne,ne_schema)]:
            errors=list(Draft202012Validator(schema).iter_errors(record))
            if errors: raise ValidationError([e.message for e in errors])
        for key in ['is_scheme','min_age','max_age','frequency','evidence']:
            if en[key]!=ne[key]: raise ValidationError(f'Bilingual disagreement: {key}')
        if en['amount']['value']!=ne['amount']['value'] or vocab['amount_type'][en['amount']['type']]!=ne['amount']['type']:
            raise ValidationError('Bilingual amount disagreement.')
        for key in ['category','occupation','target_group']:
            if [vocab[key][x] for x in en[key]]!=ne[key]: raise ValidationError(f'Bilingual vocabulary disagreement: {key}')
        if vocab['benefit_frequency'][en['benefit_frequency']]!=ne['benefit_frequency']: raise ValidationError('Bilingual frequency disagreement.')
        if len(en['geography'])!=len(ne['geography']): raise ValidationError('Bilingual geography disagreement.')
        for a,b in zip(en['geography'],ne['geography']):
            for key in ['level','province','local_level_type']:
                if vocab['geo_'+key][a[key]]!=b[key]: raise ValidationError('Bilingual geography code disagreement.')
            if a['ward_number']!=b['ward_number']: raise ValidationError('Bilingual ward disagreement.')
        for evidence in en['evidence']:
            if not evidence or evidence not in document_text: raise ValidationError('Evidence must be an exact excerpt of input text.')
        if en['min_age'] is not None and en['max_age'] is not None and en['min_age']>en['max_age']: raise ValidationError('Invalid age bounds.')
        if en['is_scheme']:
            if not en['scheme_name'] or not ne['scheme_name']: raise ValidationError('Publishable records need both titles.')
            pairs.append((en,ne))
    return pairs

@dataclass
class Draft:
    pair: tuple
    source: dict
    document_text: str
    facts: dict=field(default_factory=dict)
    geography: list=field(default_factory=list)
    unresolved: list=field(default_factory=list)
    approved: bool=False
    is_demo: bool=False

def normalize_candidate(record_pair,source_metadata,resolver=None):
    en,ne=record_pair
    draft=Draft(pair=record_pair,source=dict(source_metadata),document_text=source_metadata.get('document_text',''))
    for key in ['source_page_url','direct_document_url']: safe_url(draft.source.get(key))
    for raw in en['geography']:
        if raw['level']=='nationwide': draft.geography.append({'scope_level':'nationwide'})
        elif resolver:
            resolved=resolver(raw)
            if resolved: draft.geography.append(resolved)
            else: draft.unresolved.append(raw)
        else: draft.unresolved.append(raw)
    return draft

@transaction.atomic
def publish_scheme(validated_draft,actor,existing_scheme_id=None):
    draft=validated_draft
    if not actor or not actor.is_staff: raise PermissionDenied('Staff review required.')
    if not draft.approved or draft.unresolved: raise ValidationError('Explicit approval and resolution required.')
    if draft.is_demo and not settings.DEMO_MODE: raise ValidationError('Demo publication requires DEMO_MODE=true.')
    en,ne=draft.pair
    validate_extraction_output({'english':[en],'nepali':[ne]},draft.document_text)
    source=draft.source
    url=safe_url(source.get('source_page_url')) or safe_url(source.get('direct_document_url'))
    if not draft.is_demo and (not source.get('reviewed') or not url): raise ValidationError('Reviewed specific source required for production publication.')
    if not en['is_scheme']: raise ValidationError('Non-scheme records cannot be published.')
    if existing_scheme_id:
        scheme=Scheme.objects.select_for_update().get(pk=existing_scheme_id)
        if scheme.is_demo!=draft.is_demo: raise ValidationError('Demo identity cannot change.')
    else:
        scheme=Scheme.objects.create(slug=(slugify(en['scheme_name'])[:100] or 'scheme')+'-'+str(uuid.uuid4())[:8],is_demo=draft.is_demo)
    number=(scheme.versions.aggregate(n=Max('version_number'))['n'] or 0)+1
    facts={k:en[k] for k in ['min_age','max_age','frequency','benefit_frequency']}
    facts.update(amount_type=en['amount']['type'],amount_value=en['amount']['value'])
    facts.update(draft.facts)
    revision=Revision(scheme=scheme,version_number=number,approved_by=actor,**facts)
    revision.full_clean(); revision.save()
    for field,kind in [('categories','category'),('occupations','occupation'),('target_groups','target_group')]:
        terms=Term.objects.filter(kind=kind,code__in=en[kind])
        if terms.count()!=len(en[kind]): raise ValidationError('Taxonomy must be seeded and valid.')
        getattr(revision,field).set(terms)
    for lang,record in [('en',en),('ne',ne)]:
        fields={k:record[k] or '' for k in ['scheme_name','description','benefit']}
        fields.update({k:record[k] for k in ['eligibility','exclusion','required_documents','procedure']})
        fields.update(issue_body_display=record['issue_body'] or '',issue_date_original=record['issue_date'] or '',deadline_original=record['dead_line'] or '')
        Translation.objects.create(revision=revision,language=lang,**fields)
    for item in draft.geography:
        area=Coverage(revision=revision,**item); area.full_clean(); area.save()
    document=SourceDocument.objects.create(document_title=source.get('document_title','Reviewed document'),source_page_url=source.get('source_page_url'),direct_document_url=source.get('direct_document_url'),official_reference=source.get('official_reference'),reviewed=source.get('reviewed',False),source_status=source.get('source_status','unknown'),is_demo=draft.is_demo)
    dv=DocumentVersion.objects.create(document=document,raw_extracted_text=draft.document_text,content_hash=hashlib.sha256(draft.document_text.encode()).hexdigest())
    relation=SchemeSource.objects.create(revision=revision,document_version=dv,is_primary_source=True)
    for text in en['evidence']:
        start=draft.document_text.index(text)
        Evidence.objects.create(source=relation,evidence_text=text,character_start=start,character_end=start+len(text))
    scheme.versions.filter(is_current=True).update(is_current=False)
    revision.is_current=True; revision.save(update_fields=['is_current'])
    scheme.publication_status='published'; scheme.save()
    return scheme

def import_demo_fixture(draft,actor,existing_scheme_id=None):
    if not settings.DEMO_MODE or not draft.is_demo: raise ValidationError('Explicit demo context required.')
    return publish_scheme(draft,actor,existing_scheme_id)
