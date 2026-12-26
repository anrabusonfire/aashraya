from django.conf import settings
from django.contrib.auth import authenticate,login,logout
from django.db import transaction,IntegrityError
from django.db.models import Q,F
from django.http import Http404
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny,IsAuthenticated
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.exceptions import ValidationError
from .models import *
from .serializers import *
from .security import ExplicitCSRF
from .domain import timing,rank_scheme,UNAVAILABLE,NEPAL
from jsonschema import Draft202012Validator
import hashlib,uuid,json,copy
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, ProxyHandler, build_opener

def lang(request):
    value=request.query_params.get('lang',getattr(request.user,'preferred_language','en'))
    if value not in ('en','ne'): raise ValidationError({'lang':'Use en or ne.'})
    return value

def me(user):
    profile,_=Profile.objects.get_or_create(user=user)
    return {'id':str(user.pk),'email':user.email,'full_name':user.full_name,'preferred_language':user.preferred_language,'onboarding_completed':bool(profile.onboarding_completed_at and profile.date_of_birth),'saved_count':Bookmark.objects.filter(user=user).count(),'demo_mode':settings.DEMO_MODE}

class Base(APIView):
    authentication_classes=[ExplicitCSRF]

class Csrf(Base):
    permission_classes=[AllowAny]
    def get(self,request): return Response({'csrf_token':get_token(request)})

class Auth(Base):
    permission_classes=[AllowAny]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='auth'
    def post(self,request,action):
        serializer=(SignupSerializer if action=='signup' else LoginSerializer)(data=request.data)
        serializer.is_valid(raise_exception=True)
        data=serializer.validated_data
        if action=='signup':
            try:
                with transaction.atomic():
                    user=User.objects.create_user(data['email'],data['password'],full_name=data['full_name'],preferred_language=data['preferred_language'])
                    Profile.objects.create(user=user)
            except IntegrityError: raise ValidationError('Unable to create an account with these details.')
        else:
            user=authenticate(request,email=data['email'].lower(),password=data['password'])
            if not user: raise ValidationError('Unable to sign in with these details.')
        login(request,user)
        return Response(me(user),status=201 if action=='signup' else 200)

class Me(Base):
    def get(self,request): return Response(me(request.user))

class Logout(Base):
    def post(self,request): logout(request); return Response(status=204)

class Account(Base):
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='auth'
    def delete(self,request):
        serializer=DeleteSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data['password']): raise ValidationError('Unable to confirm account deletion.')
        user=request.user
        logout(request); user.delete()
        return Response(status=204)

class ProfileView(Base):
    def get(self,request): return Response(ProfileSerializer(request.user.profile).data)
    def patch(self,request):
        serializer=ProfileSerializer(request.user.profile,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True); serializer.save()
        return Response(serializer.data)

class Complete(Base):
    def post(self,request):
        profile=request.user.profile
        if not profile.date_of_birth: raise ValidationError({'date_of_birth_bs':'Date of birth is required.'})
        if not profile.province_id or not profile.district_id: raise ValidationError({'geography':'Province and district are required.'})
        profile.onboarding_completed_at=timezone.now(); profile.save()
        return Response(me(request.user))

class Preferences(Base):
    def patch(self,request):
        serializer=PreferenceSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        request.user.preferred_language=serializer.validated_data['preferred_language']; request.user.save(update_fields=['preferred_language'])
        return Response(me(request.user))

def term_dto(term,language):
    return {'id':term.pk,'code':term.code,'label':getattr(term,'name_'+language),'parent_path':term.code.rpartition('.')[0] or None,'full_path':term.code}

class Reference(Base):
    def get(self,request):
        language=lang(request)
        terms=list(Term.objects.all())
        def items(qs,extra=()):
            return [{'id':x.pk,'label':getattr(x,'name_'+language),**{k:getattr(x,k) for k in extra}} for x in qs]
        from .ingestion import vocabulary
        vocab=vocabulary()
        return Response({
            'categories':[term_dto(t,language) for t in terms if t.kind=='category'],
            'target_groups':[term_dto(t,language) for t in terms if t.kind=='target_group'],
            'occupations':[term_dto(t,language) for t in terms if t.kind=='occupation'],
            'provinces':items(Province.objects.all(),('code',)),
            'districts':items(District.objects.all(),('province_id',)),
            'local_levels':items(LocalLevel.objects.all(),('district_id','type')),
            'wards':[{'id':x.pk,'label':str(x.ward_number),'local_level_id':x.local_level_id} for x in Ward.objects.all()],
            'benefit_types':[{'code':code,'label':(token if language=='ne' else {'beneficiary_amount':'Cash benefit','no_amount':'Noncash benefit','loan':'Repayable loan'}[code]).replace('_',' ')} for code,token in vocab['amount_type'].items() if code],
            'geography_limited':not LocalLevel.objects.filter(code__startswith='nepal-local-').exists(),
        })

def revisions():
    qs=Revision.objects.filter(is_current=True,scheme__publication_status='published',scheme__deleted_at__isnull=True)
    if not settings.DEMO_MODE: qs=qs.filter(scheme__is_demo=False)
    return qs.select_related('scheme','authority').prefetch_related('translations','categories','target_groups','occupations','geography__province','geography__district','geography__local_level','geography__ward','sources__document_version__document','sources__evidence').order_by(F('issue_date').desc(nulls_last=True),'scheme_id')


class PublicCatalogue(Base):
    permission_classes=[AllowAny]
    def get(self,request):
        language=lang(request)
        queryset=revisions().filter(scheme__is_demo=False)
        category=request.query_params.get('category','')
        if category:queryset=queryset.filter(categories__code=category).distinct()
        return Response({'count':queryset.count(),'results':[scheme_dto(revision,language,set()) for revision in queryset[:6]]})

def scheme_dto(revision,language,saved,relevance=None):
    translations={t.language:t for t in revision.translations.all()}
    t=translations[language]
    authority=revision.authority
    sources=[]
    for relation in revision.sources.all():
        dv=relation.document_version; document=dv.document
        sources.append({'id':str(document.pk),'document_title':document.document_title,'source_page_url':document.source_page_url,'direct_document_url':document.direct_document_url,'official_reference':document.official_reference,'document_type':document.document_type,'publication_date_raw':document.publication_date_raw,'source_status':document.source_status,'reviewed':document.reviewed,'relationship_type':relation.relationship_type,'is_primary_source':relation.is_primary_source,'evidence':[e.evidence_text for e in relation.evidence.all()]})
    geography=[]
    for area in revision.geography.all():
        labels=[getattr(getattr(area,f),'name_'+language) for f in ['province','district','local_level'] if getattr(area,f+'_id')]
        if area.ward_id: labels.append(str(area.ward.ward_number))
        geography.append({'scope_level':area.scope_level,'province_id':area.province_id,'district_id':area.district_id,'local_level_id':area.local_level_id,'ward_id':area.ward_id,'label':', '.join(labels) or ('देशव्यापी' if language=='ne' else 'Nationwide')})
    return {'id':str(revision.scheme_id),'slug':revision.scheme.slug,'version_number':revision.version_number,'is_demo':revision.scheme.is_demo,'language':language,'scheme_name':t.scheme_name,'description':t.description,'benefit':t.benefit,'categories':[term_dto(x,language) for x in revision.categories.all()],'occupations':[term_dto(x,language) for x in revision.occupations.all()],'target_groups':[term_dto(x,language) for x in revision.target_groups.all()],'issuing_authority':getattr(authority,'name_'+language) if authority else t.issue_body_display,'government_level':authority.government_level if authority else 'unknown','amount':{'type':revision.amount_type,'value':str(revision.amount_value) if revision.amount_value is not None else None,'currency':revision.currency},'benefit_frequency':revision.benefit_frequency,'frequency':revision.frequency,'min_age':revision.min_age,'max_age':revision.max_age,'eligibility':t.eligibility,'exclusion':t.exclusion,'required_documents':t.required_documents,'procedure':t.procedure,'geography':geography,'timing_status':timing(revision),'dates':{k:getattr(revision,k) for k in ['issue_date','application_open_date','application_deadline','scheme_start_date','scheme_expiry_date','application_deadline_at','scheme_expiry_at']},'date_originals':{k:getattr(t,k+'_original') for k in ['issue_date','opening_date','deadline','start_date','expiry_date']},'deadline_type':revision.deadline_type,'sources':sources,'is_saved':str(revision.scheme_id) in saved,'recommendation_reasons':relevance['reasons'] if relevance else []}

def positive_int(value,default,maximum):
    try: number=int(value or default)
    except (ValueError,TypeError): raise ValidationError('Expected a positive integer.')
    if number<1 or number>maximum: raise ValidationError('Integer outside permitted range.')
    return number

class Catalogue(Base):
    def get(self,request,recommended=False,saved_only=False):
        language=lang(request); params=request.query_params
        allowed={'q','category','government_level','target_group','occupation','amount_type','geography_level','province_id','district_id','local_level_id','ward_id','status','include_unavailable','recommended_only','sort','page','page_size','lang'}
        if set(params)-allowed: raise ValidationError({'query':'Unknown filter.'})
        qs=revisions()
        for flag in ['include_unavailable','recommended_only']:
            if flag in params and params[flag] not in ('true','false'): raise ValidationError({flag:'Use true or false.'})
        for param,field,choices in [('category','categories__code',set(Term.objects.filter(kind='category').values_list('code',flat=True))),('target_group','target_groups__code',set(Term.objects.filter(kind='target_group').values_list('code',flat=True))),('occupation','occupations__code',set(Term.objects.filter(kind='occupation').values_list('code',flat=True))),('government_level','authority__government_level',{'federal','provincial','local','unknown'}),('amount_type','amount_type',{'beneficiary_amount','no_amount','loan'}),('geography_level','geography__scope_level',{'nationwide','province_level','district_level','local_level','ward_level'})]:
            if params.get(param):
                codes=params[param].split(',')
                if not set(codes)<=choices: raise ValidationError({param:'Unknown code.'})
                qs=qs.filter(**{field+'__in':codes})
        chosen={}
        for field,model in [('province',Province),('district',District),('local_level',LocalLevel),('ward',Ward)]:
            if params.get(field+'_id'):
                pk=positive_int(params[field+'_id'],1,1000000)
                obj=get_object_or_404(model,pk=pk); chosen[field]=obj
                # Build a single relation predicate with the selected area's known ancestors.
        if chosen:
            deepest=next(name for name in ['ward','local_level','district','province'] if name in chosen)
            obj=chosen[deepest]
            ancestors={deepest:obj.pk}
            while deepest!='province':
                parent={'ward':'local_level','local_level':'district','district':'province'}[deepest]
                obj=getattr(obj,parent); ancestors[parent]=obj.pk; deepest=parent
            area_condition=Q(geography__scope_level='nationwide')
            for field,pk in ancestors.items():
                scope={'province':'province_level','district':'district_level','local_level':'local_level','ward':'ward_level'}[field]
                area_condition|=Q(**{'geography__scope_level':scope,'geography__'+field+'_id':pk})
            # A broad filter also includes more specific areas within its boundaries.
            selected=next(name for name in ['ward','local_level','district','province'] if name in chosen)
            area_condition|=Q(**{'geography__'+selected+'_id':chosen[selected].pk})
            qs=qs.filter(area_condition)
        for child,parent in [('district','province'),('local_level','district'),('ward','local_level')]:
            if child in chosen and parent in chosen and getattr(chosen[child],parent+'_id')!=chosen[parent].pk: raise ValidationError('Contradictory geography filters.')
        search=params.get('q','').strip()
        if search:
            condition=Q()
            for field in ['translations__scheme_name','translations__description','translations__benefit','translations__issue_body_display','authority__name_en','authority__name_ne','sources__document_version__document__official_reference']:
                condition|=Q(**{field+'__icontains':search})
            qs=qs.filter(condition)
        saved_ids=set(str(x) for x in Bookmark.objects.filter(user=request.user).values_list('scheme_id',flat=True))
        if saved_only: qs=qs.filter(scheme_id__in=saved_ids)
        profile=Profile.objects.prefetch_related('occupations','target_groups').get(user=request.user)
        matches=[]
        statuses=set(params.get('status','').split(','))-{''}
        if statuses-UNAVAILABLE-{'active','unknown','upcoming'}: raise ValidationError({'status':'Unknown timing state.'})
        for revision in qs.distinct():
            status=timing(revision)
            if statuses and status not in statuses: continue
            if not saved_only and not statuses and params.get('include_unavailable')!='true' and status in UNAVAILABLE: continue
            relevance=rank_scheme(profile,revision)
            if (recommended or params.get('recommended_only')=='true') and not relevance: continue
            matches.append((revision,relevance))
        sort=params.get('sort','latest')
        if sort not in ('latest','relevance'): raise ValidationError({'sort':'Use latest or relevance.'})
        if recommended or sort=='relevance': matches.sort(key=lambda x:-(x[1]['score'] if x[1] else 0))
        if saved_only:
            order={str(x.scheme_id):i for i,x in enumerate(Bookmark.objects.filter(user=request.user))}
            matches.sort(key=lambda x:order[str(x[0].scheme_id)])
        page=positive_int(params.get('page'),1,1000000); size=positive_int(params.get('page_size'),12,100)
        return Response({'count':len(matches),'page':page,'page_size':size,'results':[scheme_dto(r,language,saved_ids,rec) for r,rec in matches[(page-1)*size:page*size]]})

class Detail(Base):
    def get(self,request,pk):
        revision=get_object_or_404(revisions(),scheme_id=pk)
        saved=set(str(x) for x in Bookmark.objects.filter(user=request.user).values_list('scheme_id',flat=True))
        result=scheme_dto(revision,lang(request),saved)
        result['history']=list(revision.scheme.versions.order_by('-version_number').values('version_number','created_at','is_current'))
        return Response(result)

class Save(Base):
    def put(self,request,pk):
        revision=get_object_or_404(revisions(),scheme_id=pk)
        Bookmark.objects.get_or_create(user=request.user,scheme=revision.scheme)
        return Response({'is_saved':True})
    def delete(self,request,pk):
        Bookmark.objects.filter(user=request.user,scheme_id=pk).delete()
        return Response(status=204)

class Health(Base):
    permission_classes=[AllowAny]
    def get(self,request):
        from django.db import connection
        with connection.cursor() as cursor: cursor.execute('SELECT 1')
        return Response({'status':'ok','database':connection.vendor})


class BirthCalendar(Base):
    def get(self,request):
        import nepali_datetime
        today=timezone.localdate()
        current=nepali_datetime.date.from_datetime_date(today)
        try:
            year=int(request.query_params.get('year',current.year))
            month=int(request.query_params.get('month',current.month))
            first=nepali_datetime.date(year,month,1)
            if first.to_datetime_date()>today: raise ValueError()
        except (ValueError,TypeError,OverflowError):
            raise ValidationError('Invalid birth calendar month.')
        days=[]
        for day in range(1,33):
            try: converted=nepali_datetime.date(year,month,day).to_datetime_date()
            except ValueError: break
            days.append({'day':day,'selectable':converted<=today})
        return Response({'year':year,'month':month,'first_weekday':(first.to_datetime_date().weekday()+1)%7,'days':days,'min_year':nepali_datetime.MINYEAR,'today':{'year':current.year,'month':current.month,'day':current.day}})


ELIGIBILITY_SCHEMA={
  'type':'object',
  'properties':{
    'scheme_interpretations':{
      'type':'array',
      'items':{
        'type':'object',
        'properties':{
          'scheme_id':{'type':'string'},
          'potential_status':{'type':'string','enum':['potentially_eligible','not_eligible','more_information_required','cannot_determine']},
          'matching_conditions':{'type':'array','items':{'type':'string'}},
          'unmet_conditions':{'type':'array','items':{'type':'string'}},
          'missing_information':{'type':'array','items':{'type':'string'}},
          'explanation_en':{'type':'string'},
          'explanation_ne':{'type':'string'},
          'benefit_amount':{'type':['string','null']},
          'source_reference':{'type':'string'}
        },
        'required':['scheme_id','potential_status','matching_conditions','unmet_conditions','missing_information','explanation_en','explanation_ne','source_reference'],
        'additionalProperties':False
      }
    }
  },
  'required':['scheme_interpretations'],
  'additionalProperties':False
}

def _qwen_endpoint():
    value=settings.QWEN_ENDPOINT.rstrip('/')
    parts=urlsplit(value)
    if parts.scheme not in ['http','https'] or parts.hostname not in ['127.0.0.1','localhost','::1'] or parts.username or parts.password or parts.path not in ['','/'] or parts.query or parts.fragment:
        raise ValidationError({'qwen':'Qwen scheme extraction requires a local Ollama endpoint.'})
    return value

def _qwen_local_request(path,payload,timeout=10):
    request=Request(_qwen_endpoint()+path,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json'},method='POST')
    try:
        with build_opener(ProxyHandler({})).open(request,timeout=timeout) as response:
            data=response.read(512*1024+1)
        if len(data)>512*1024:raise ValidationError({'qwen':'Model response exceeded its byte limit.'})
        return json.loads(data,parse_constant=lambda value:(_ for _ in ()).throw(ValueError('Nonfinite JSON number')))
    except HTTPError as exc:
        raise ValidationError({'qwen':'Local Qwen server rejected the request.'}) from exc
    except (URLError,TimeoutError,OSError) as exc:
        raise ValidationError({'qwen':'Local Qwen server is not ready.'}) from exc

def _compute_age(dob):
    today=timezone.now().astimezone(NEPAL).date()
    return today.year-dob.year-((today.month,today.day)<(dob.month,dob.day))

def _deterministic_evaluate(profile_data,revision,language):
    """Return (bucket, pass_conditions, fail_conditions, missing_info, age).
    bucket: 'pass' | 'fail' | 'review'"""
    pass_cond=[];fail_cond=[];missing=[]
    age=None
    dob=profile_data.get('date_of_birth')
    if dob: age=_compute_age(dob)
    # Age
    if revision.min_age is not None or revision.max_age is not None:
        if age is None:
            missing.append('Age (date of birth not provided)')
        else:
            if revision.min_age is not None and age<revision.min_age: fail_cond.append(f'Minimum age {revision.min_age} required (you are {age})')
            elif revision.max_age is not None and age>revision.max_age: fail_cond.append(f'Maximum age {revision.max_age} required (you are {age})')
            else: pass_cond.append(f'Age {age} within required range')
    # Citizenship
    cs=profile_data.get('citizenship_status')
    eligibility_list=revision.translations.filter(language=language).first()
    elig_text=' '.join((eligibility_list.eligibility or [])) if eligibility_list else ''
    excl_text=' '.join((eligibility_list.exclusion or [])) if eligibility_list else ''
    if 'nepali citizen' in (elig_text+' '+excl_text).lower() and cs!='nepali_citizen':
        fail_cond.append('Nepali citizenship required')
    elif cs=='nepali_citizen': pass_cond.append('Nepali citizenship')
    elif cs is None: missing.append('Citizenship status')
    # Geography
    covered=False
    for area in revision.geography.all():
        if area.scope_level=='nationwide': covered=True; pass_cond.append('Nationwide coverage'); break
        for field,model in [('province',Province),('district',District),('local_level',LocalLevel),('ward',Ward)]:
            if getattr(area,field+'_id') and profile_data.get(field+'_id')==getattr(area,field+'_id'):
                covered=True; pass_cond.append(f'{field.capitalize()} coverage matched'); break
        if covered: break
    if not covered and revision.geography.exists():
        missing.append('Geography coverage not confirmed')
    # Occupation / target group
    occ_codes=[t.code for t in revision.occupations.all()]
    tg_codes=[t.code for t in revision.target_groups.all()]
    user_occ=[t.code for t in profile_data.get('occupations') or []]
    user_tg=[t.code for t in profile_data.get('target_groups') or []]
    if occ_codes and not any(o in user_occ for o in occ_codes): missing.append('Matching occupation')
    elif occ_codes: pass_cond.append('Occupation matched')
    if tg_codes and not any(t in user_tg for t in tg_codes): missing.append('Matching target group')
    elif tg_codes: pass_cond.append('Target group matched')
    # Dalit / Karnali / disability / marital sensitive
    if profile_data.get('is_dalit_community') and any('dalit' in t.code for t in revision.target_groups.all()): pass_cond.append('Dalit community')
    if profile_data.get('is_former_karnali_district') and any('karnali' in t.code for t in revision.target_groups.all()): pass_cond.append('Former Karnali district')
    if fail_cond: return 'fail',pass_cond,fail_cond,missing,age
    if missing: return 'review',pass_cond,fail_cond,missing,age
    return 'pass',pass_cond,fail_cond,missing,age

class EligibilityView(Base):
    permission_classes=[IsAuthenticated]
    throttle_classes=[ScopedRateThrottle]
    throttle_scope='eligibility'
    def post(self,request):
        language=lang(request)
        serializer=EligibilityProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        profile_data=serializer.validated_data
        # Consent gate: sensitive fields ignored unless eligibility_consent given
        consent=bool(getattr(request.user.profile,'eligibility_consent',False))
        if not consent:
            for f in ['is_dalit_community','is_former_karnali_district','disability_status','disability_category','marital_status']:
                profile_data.pop(f,None)
        revisions_qs=revisions()
        results=[];review_items=[]
        for revision in revisions_qs.distinct():
            bucket,pass_cond,fail_cond,missing,age=_deterministic_evaluate(profile_data,revision,language)
            if bucket=='fail':
                results.append(self._build_result(revision,'not_eligible_based_on_available_information',pass_cond,fail_cond,missing,None,None,language,request.user.profile))
                continue
            if bucket=='pass':
                results.append(self._build_result(revision,'potentially_eligible',pass_cond,[],[],None,None,language,request.user.profile))
                continue
            review_items.append((revision,pass_cond,missing,language))
        # Qwen LLM for review bucket
        if review_items and settings.QWEN_ENABLED:
            try:
                llm_output=self._qwen_eligibility(profile_data,review_items,language,consent)
                by_id={item['scheme_id']:item for item in llm_output.get('scheme_interpretations',[])}
                for revision,pass_cond,missing,lang in review_items:
                    interp=by_id.get(str(revision.scheme_id))
                    if not interp:
                        results.append(self._build_result(revision,'cannot_determine',pass_cond,[],missing,None,None,lang,request.user.profile)); continue
                    status=interp.get('potential_status','cannot_determine')
                    evidence=[]
                    for relation in revision.sources.all():
                        document=relation.document_version.document
                        evidence.append({'document_title':document.document_title,'source_page_url':document.source_page_url,'direct_document_url':document.direct_document_url,'official_reference':document.official_reference,'evidence':[e.evidence_text for e in relation.evidence.all()]})
                    results.append(self._build_result(revision,status,pass_cond+interp.get('matching_conditions',[]),interp.get('unmet_conditions',[]),missing+interp.get('missing_information',[]),interp.get('explanation_en'),interp.get('explanation_ne'),lang,request.user.profile,evidence=evidence,benefit_amount=interp.get('benefit_amount'),source_reference=interp.get('source_reference')))
            except ValidationError:
                for revision,pass_cond,missing,lang in review_items:
                    results.append(self._build_result(revision,'cannot_determine',pass_cond,[],missing,None,None,lang,request.user.profile))
        elif review_items:
            for revision,pass_cond,missing,lang in review_items:
                results.append(self._build_result(revision,'cannot_determine',pass_cond,[],missing,None,None,lang,request.user.profile))
        results.sort(key=lambda r:-(r.get('score',0)))
        return Response({'evaluation_id':uuid.uuid4().hex,'evaluated_at':timezone.now().isoformat(),'profile_age':_compute_age(profile_data['date_of_birth']) if profile_data.get('date_of_birth') else None,'total_schemes_evaluated':len(results),'results':results,'summary':{'potentially_eligible':sum(1 for r in results if r['potential_status']=='potentially_eligible'),'not_eligible':sum(1 for r in results if r['potential_status']=='not_eligible'),'more_information_required':sum(1 for r in results if r['potential_status']=='more_information_required'),'cannot_determine':sum(1 for r in results if r['potential_status']=='cannot_determine')}})
    def _build_result(self,revision,status,pass_cond,fail_cond,missing,explanation_en,explanation_ne,language,profile,evidence=None,benefit_amount=None,source_reference=None):
        translations={t.language:t for t in revision.translations.all()}
        t=translations.get(language)
        authority=revision.authority
        src=[]
        for relation in (evidence or revision.sources.all()):
            document=relation.document_version.document if hasattr(relation,'document_version') else relation.document_version.document
            src.append({'id':str(document.pk),'document_title':document.document_title,'source_page_url':document.source_page_url,'direct_document_url':document.direct_document_url,'official_reference':document.official_reference,'relationship_type':relation.relationship_type,'is_primary_source':relation.is_primary_source,'evidence':[e.evidence_text for e in relation.evidence.all()]})
        geo=[]
        for area in revision.geography.all():
            labels=[getattr(getattr(area,f),'name_'+language) for f in ['province','district','local_level'] if getattr(area,f+'_id')]
            if area.ward_id: labels.append(str(area.ward.ward_number))
            geo.append({'scope_level':area.scope_level,'label':', '.join(labels) or ('देशव्यापी' if language=='ne' else 'Nationwide')})
        from .domain import rank_scheme
        rec=rank_scheme(profile,revision)
        return {'scheme_id':str(revision.scheme_id),'scheme_name':t.scheme_name if t else revision.scheme.slug,'potential_status':status,'deterministic_pass':pass_cond,'deterministic_fail':fail_cond,'missing_information':missing,'explanation_en':explanation_en or (t.description[:200] if t else ''),'explanation_ne':explanation_ne or '','benefit_amount':benefit_amount or (str(revision.amount_value) if revision.amount_value else None),'source_reference':source_reference or (src[0]['document_title'] if src else ''),'evidence':src,'geography':geo,'timing_status':timing(revision),'score':rec['score'] if rec else 0,'recommendation_reasons':rec['reasons'] if rec else []}
