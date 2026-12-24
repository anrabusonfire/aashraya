import copy
from datetime import datetime,date,timedelta,timezone as dtz
from decimal import Decimal
from types import SimpleNamespace
import pytest
from django.conf import settings
from django.core.exceptions import ValidationError,PermissionDenied
from django.db import IntegrityError,transaction
from django.utils import timezone
from django.core.management import call_command
from rest_framework.test import APIClient
from core.models import *
from core.domain import timing,hierarchy_matches,rank_scheme,UNAVAILABLE,NEPAL
from core.ingestion import schemas,validate_extraction_output,normalize_candidate,publish_scheme,Draft,vocabulary,safe_url

pytestmark=pytest.mark.django_db

def test_postgres_and_exact_vocab():
    from django.db import connection
    assert connection.vendor=='postgresql'
    assert Term.objects.filter(kind='category').count()==24
    assert Term.objects.filter(kind='target_group').count()==74
    assert Term.objects.filter(kind='occupation').count()==25
    assert not Term.objects.filter(kind='occupation',code='others').exists()
    for kind,mapping in vocabulary().items():
        if kind in ['category','target_group','occupation']:
            assert dict(Term.objects.filter(kind=kind).values_list('code','token_ne'))==mapping

def test_demo_seed_idempotent():
    before=Scheme.objects.count();call_command('seed_demo',verbosity=0)
    assert Scheme.objects.count()==before==24
    assert not SourceDocument.objects.exclude(source_page_url=None).exists()

@pytest.mark.parametrize('path',['auth/me/','profile/','reference/','schemes/','saved/','schemes/recommended/'])
def test_anonymous_cannot_access(path):
    assert APIClient().get('/api/v1/'+path).status_code==403

def test_csrf_signup_and_session():
    client=APIClient(enforce_csrf_checks=True)
    body={'full_name':'Another Citizen','email':'NEW@EXAMPLE.INVALID','password':'Safe-Registration-839!','password_confirm':'Safe-Registration-839!'}
    assert client.post('/api/v1/auth/signup/',body,format='json').status_code==403
    token=client.get('/api/v1/auth/csrf/').data['csrf_token']
    response=client.post('/api/v1/auth/signup/',body,format='json',HTTP_X_CSRFTOKEN=token)
    assert response.status_code==201
    assert response.data['onboarding_completed'] is False
    user=User.objects.get(email='new@example.invalid')
    assert user.check_password(body['password']) and user.password!=body['password']
    assert client.cookies['sessionid']['httponly']
    token=client.get('/api/v1/auth/csrf/').data['csrf_token']
    assert client.post('/api/v1/auth/signup/',body,format='json',HTTP_X_CSRFTOKEN=token).status_code==400
    assert client.post('/api/v1/auth/logout/',{},format='json',HTTP_X_CSRFTOKEN=token).status_code==204
    assert client.get('/api/v1/profile/').status_code==403

def test_login_error_generic(citizen):
    client=APIClient()
    a=client.post('/api/v1/auth/login/',{'email':citizen.email,'password':'wrong'},format='json')
    b=client.post('/api/v1/auth/login/',{'email':'no-one@example.invalid','password':'wrong'},format='json')
    assert a.status_code==b.status_code==400 and a.data==b.data

def test_profile_hierarchy_consent_and_completion(client,citizen):
    bagmati=Province.objects.get(code='bagmati'); koshi=Province.objects.get(code='koshi'); district=District.objects.first()
    assert client.patch('/api/v1/profile/',{'province_id':koshi.pk,'district_id':district.pk},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'province_id':99999},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'target_groups':['disability.visual_impairment.blind']},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'is_staff':True},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'occupations':['student','student.school_education']},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'date_of_birth':'2000-01-01','birth_year':2000},format='json').status_code==400
    assert client.patch('/api/v1/profile/',{'province_id':bagmati.pk,'district_id':district.pk,'occupations':['student.higher_education.undergraduate']},format='json').status_code==200
    assert client.post('/api/v1/profile/complete/').status_code==200
    citizen.profile.refresh_from_db();assert citizen.profile.onboarding_completed_at
    assert not citizen.profile.target_groups.exists()

def test_bilingual_search_and_filter_contract(client):
    a=client.get('/api/v1/schemes/?q=Learning%20materials&lang=ne').data
    b=client.get('/api/v1/schemes/?q=शैक्षिक&lang=en').data
    assert {s['id'] for s in a['results']}=={s['id'] for s in b['results']}
    assert a['count']>0
    result=client.get('/api/v1/schemes/?category=education,health&government_level=federal&include_unavailable=true').data
    assert all(s['government_level']=='federal' and {'education','health'}&{c['code'] for c in s['categories']} for s in result['results'])
    for param in ['category=bogus','page=bad','page_size=1000','status=bogus','occupation=others','include_unavailable=maybe','nonsense=true']:
        assert client.get('/api/v1/schemes/?'+param).status_code==400

def test_production_hides_demo_and_drafts(client,settings):
    settings.DEMO_MODE=False
    assert client.get('/api/v1/schemes/').data['count']==0
    pk=Scheme.objects.first().pk
    assert client.get(f'/api/v1/schemes/{pk}/').status_code==404
    settings.DEMO_MODE=True
    scheme=Scheme.objects.first();scheme.publication_status='draft';scheme.save()
    assert client.get(f'/api/v1/schemes/{scheme.pk}/').status_code==404

def test_bookmarks_isolated_and_closed_preserved(client,citizen):
    revision=next(r for r in Revision.objects.all() if timing(r)=='expired')
    url=f'/api/v1/bookmarks/{revision.scheme_id}/'
    assert client.put(url,{},format='json').status_code==200
    assert client.put(url,{},format='json').status_code==200
    assert Bookmark.objects.filter(user=citizen).count()==1
    assert client.get('/api/v1/saved/').data['results'][0]['timing_status']=='expired'
    other=User.objects.create_user('other@example.invalid','Something-983!',full_name='Other');Profile.objects.create(user=other)
    client.force_authenticate(other)
    assert client.get('/api/v1/saved/').data['count']==0
    client.delete(url)
    assert Bookmark.objects.filter(user=citizen).count()==1

def test_account_delete_keeps_catalogue(client,citizen):
    Bookmark.objects.create(user=citizen,scheme=Scheme.objects.first())
    assert client.delete('/api/v1/account/',{'confirmation':'DELETE','password':'wrong'},format='json').status_code==400
    assert client.delete('/api/v1/account/',{'confirmation':'DELETE','password':'Strong-Password-409!'},format='json').status_code==204
    assert not Profile.objects.filter(user_id=citizen.pk).exists()
    assert not Bookmark.objects.filter(user_id=citizen.pk).exists()
    assert Scheme.objects.count()==24

def test_hierarchy_direction_and_segments():
    assert hierarchy_matches(['disability.visual_impairment.blind'],['disability'])
    assert not hierarchy_matches(['disability'],['disability.visual_impairment.blind'])
    assert not hierarchy_matches(['studentish'],['student'])
    assert not hierarchy_matches(['others'],['others'])
    assert not hierarchy_matches(['disability.others'],['disability.others'])

def test_timing_nepal_inclusive_and_priority():
    r=Revision(administrative_status='normal',deadline_type='fixed',application_deadline=date(2026,6,10))
    assert timing(r,datetime(2026,6,10,18,14,59,tzinfo=dtz.utc))=='unknown'
    assert timing(r,datetime(2026,6,10,18,15,0,tzinfo=dtz.utc))=='application_closed'
    r.scheme_expiry_date=date(2026,6,20)
    assert timing(r,datetime(2026,6,11,tzinfo=dtz.utc))=='application_closed'
    r.administrative_status='cancelled';assert timing(r)=='cancelled'
    r.administrative_status='normal';r.scheme_expiry_date=date(2026,6,9)
    r.application_open_date=date(2026,7,1)
    assert timing(r,datetime(2026,6,11,tzinfo=dtz.utc))=='expired'
    r=Revision(deadline_type='rolling');assert timing(r)=='active'
    r=Revision(application_deadline_at=datetime(2026,6,10,8,tzinfo=dtz.utc))
    assert timing(r,datetime(2026,6,10,8,0,1,tzinfo=dtz.utc))=='application_closed'

def test_recommendation_or_age_caps_and_unknown(citizen):
    profile=citizen.profile;profile.province=Province.objects.get(code='koshi');profile.date_of_birth=date(2000,2,29);profile.save()
    profile.occupations.set(Term.objects.filter(kind='occupation',code='student.higher_education.undergraduate'))
    r=Revision.objects.filter(scheme__slug='sample-01').first()
    now=datetime(2026,2,28,12,tzinfo=dtz.utc)
    r.min_age=25;r.max_age=25;r.application_open_date=None;r.application_deadline=None;r.administrative_status='normal';r.scheme_expiry_date=None
    rec=rank_scheme(profile,r,now)
    assert rec and 'occupation' in rec['reasons'] and 'age' in rec['reasons']
    assert rec['score']<=7.5
    r.min_age=26;assert 'age' not in rank_scheme(profile,r,now)['reasons']
    profile.date_of_birth=None;assert 'age' not in rank_scheme(profile,r,now)['reasons']
    r.administrative_status='suspended';assert rank_scheme(profile,r,now) is None

def pair_from_revision():
    en_schema,_=schemas()
    en={k:copy.deepcopy(v.get('default',[] if v.get('type')=='array' else None)) for k,v in en_schema['properties'].items()}
    en.update(is_scheme=True,scheme_name='Test sample',category=['education'],amount={'type':'no_amount','value':None},evidence=['Exact input evidence.'])
    ne=copy.deepcopy(en);ne['scheme_name']='परीक्षण नमुना';ne['category']=['शिक्षा'];ne['amount']['type']=vocabulary()['amount_type']['no_amount']
    return en,ne

def test_extraction_validation_and_false_records():
    en,ne=pair_from_revision()
    assert len(validate_extraction_output({'english':[en],'nepali':[ne]},'Exact input evidence.'))==1
    for change in ['min_age','evidence','category']:
        bad=copy.deepcopy(ne);bad[change]={'min_age':4,'evidence':['Invented'],'category':['स्वास्थ्य']}[change]
        with pytest.raises(ValidationError):validate_extraction_output({'english':[en],'nepali':[bad]},'Exact input evidence.')
    with pytest.raises(ValidationError):validate_extraction_output({'english':[en],'nepali':[]},'Exact input evidence.')
    en['is_scheme']=ne['is_scheme']=False
    assert validate_extraction_output({'english':[en],'nepali':[ne]},'Exact input evidence.')==[]

def test_publication_transaction_sources_and_stable_bookmarks(citizen):
    en,ne=pair_from_revision();actor=User.objects.get(email='fixture-reviewer@example.invalid')
    draft=Draft(pair=(en,ne),source={'document_title':'Test'},document_text='Exact input evidence.',approved=True,is_demo=True)
    with pytest.raises(PermissionDenied): publish_scheme(draft,citizen)
    scheme=publish_scheme(draft,actor)
    Bookmark.objects.create(user=citizen,scheme=scheme)
    en2=copy.deepcopy(en);ne2=copy.deepcopy(ne);en2['scheme_name']='Revised sample';ne2['scheme_name']='संशोधित नमुना'
    draft.pair=(en2,ne2);publish_scheme(draft,actor,scheme.pk)
    assert scheme.versions.count()==2 and scheme.versions.filter(is_current=True).count()==1
    assert Bookmark.objects.filter(user=citizen,scheme=scheme).exists()
    assert Evidence.objects.filter(source__revision__scheme=scheme).count()==2
    bad=copy.deepcopy(draft);bad.facts={'min_age':40,'max_age':20}
    with pytest.raises(ValidationError):publish_scheme(bad,actor,scheme.pk)
    assert scheme.versions.filter(is_current=True).get().version_number==2
    draft.is_demo=False
    with pytest.raises(ValidationError):publish_scheme(draft,actor)

@pytest.mark.parametrize('url',['javascript:alert(1)','file:///x','data:text/html,test','https://user:pass@example.com'])
def test_unsafe_source_url_rejected(url):
    with pytest.raises(ValidationError):safe_url(url)

def test_response_payloads_match_openapi(client):
    import json,yaml
    from jsonschema import Draft202012Validator
    contract=yaml.safe_load((settings.BASE_DIR/'docs/openapi.yaml').read_text(encoding='utf-8'))
    # OpenAPI 3.0 nullable is converted into equivalent JSON Schema types for validation.
    def convert(value):
        if isinstance(value,list):return [convert(x) for x in value]
        if not isinstance(value,dict):return value
        result={k:convert(v) for k,v in value.items() if k!='nullable'}
        if value.get('nullable') and isinstance(result.get('type'),str):result['type']=[result['type'],'null']
        return result
    definitions=convert(contract['components']['schemas'])
    def check(name,payload):
        schema={'$ref':'#/components/schemas/'+name,'components':{'schemas':definitions}}
        Draft202012Validator(schema).validate(json.loads(json.dumps(payload,default=str)))
    for path,name in [('auth/me/','User'),('profile/','Profile'),('reference/','Reference'),('schemes/','Page'),('schemes/recommended/','Page'),('saved/','Page')]:
        response=client.get('/api/v1/'+path);assert response.status_code==200;check(name,response.data)
    scheme=Scheme.objects.first()
    check('SchemeDetail',client.get(f'/api/v1/schemes/{scheme.pk}/').data)

def test_location_filter_does_not_match_other_province(client):
    koshi=Province.objects.get(code='koshi')
    result=client.get(f'/api/v1/schemes/?province_id={koshi.pk}&include_unavailable=true&page_size=100').data
    assert all(any(g['scope_level']=='nationwide' or g['province_id']==koshi.pk for g in s['geography']) for s in result['results'])

def test_profile_edit_changes_recommendations(client,citizen):
    # No geography, DOB or selected paths: no positive signal.
    assert client.get('/api/v1/schemes/recommended/').data['count']==0
    assert client.patch('/api/v1/profile/',{'occupations':['student.higher_education.undergraduate']},format='json').status_code==200
    result=client.get('/api/v1/schemes/recommended/').data
    assert result['count']>0
    assert all('occupation' in s['recommendation_reasons'] for s in result['results'])

def test_demo_benefits_and_timing_states():
    revisions=Revision.objects.filter(is_current=True)
    assert set(revisions.values_list('amount_type',flat=True))=={'beneficiary_amount','no_amount','loan'}
    assert not revisions.filter(amount_type='no_amount',amount_value__isnull=False).exists()
    assert revisions.filter(amount_type='beneficiary_amount',amount_value=Decimal('1000'),currency='NPR').exists()
    assert {'active','unknown','upcoming','application_closed','expired','suspended'} <= {timing(r) for r in revisions}
