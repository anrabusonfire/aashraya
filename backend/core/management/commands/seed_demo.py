import copy
import uuid
from datetime import timedelta
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError
from django.utils import timezone
from core.models import *
from core.ingestion import schemas,vocabulary,Draft,import_demo_fixture

DEMO_NAMESPACE=uuid.UUID('33839672-2263-4e4a-a071-37b98cda7af6')
NAMES=[('Learning materials support','शैक्षिक सामग्री सहयोग','education','student'),('Community health access','सामुदायिक स्वास्थ्य पहुँच','health','healthcare'),('Small farm equipment','साना कृषि उपकरण','agriculture','agriculture'),('Enterprise starter loan','उद्यम सुरुवात कर्जा','entrepreneurship','business'),('Skills for new careers','नयाँ पेशाका लागि सीप','skill_development','labour'),('Accessible transport support','पहुँचयोग्य यातायात सहयोग','accessibility','transport_logistics'),('Senior community services','ज्येष्ठ नागरिक सामुदायिक सेवा','social_security','public_service'),('Women in enterprise','उद्यममा महिला','women_empowerment','business'),('Research learning fellowship','अनुसन्धान अध्ययन सहयोग','research_innovation','student.higher_education.undergraduate'),('Livestock care training','पशुपालन स्याहार तालिम','livestock','agriculture'),('Youth sports equipment','युवा खेलकुद सामग्री','sports','sports'),('Community arts workshop','सामुदायिक कला कार्यशाला','arts_culture','arts_media_culture')]

class Command(BaseCommand):
    help='Publish 24 labelled synthetic records through the reviewed publication boundary. No demo passwords.'
    def add_arguments(self,parser):
        parser.add_argument('--refresh',action='store_true',help='Publish a fresh demo revision for each existing fixture; keeps stable IDs and bookmarks.')
    def handle(self,*args,**options):
        if not settings.DEMO_MODE: raise CommandError('Set DEMO_MODE=true explicitly.')
        if not Term.objects.exists() or not District.objects.exists(): raise CommandError('Run seed_taxonomy and import_geography --pilot first.')
        actor,_=User.objects.get_or_create(email='fixture-reviewer@example.invalid',defaults={'full_name':'Local fixture reviewer','is_staff':True,'is_active':False})
        actor.set_unusable_password(); actor.save()
        en_schema,ne_schema=schemas(); vocab=vocabulary(); today=timezone.localdate()
        for i in range(24):
            stable=uuid.uuid5(DEMO_NAMESPACE,str(i))
            exists=Scheme.objects.filter(pk=stable).exists()
            if exists and not options['refresh']: continue
            title,title_ne,category,occupation=NAMES[i%len(NAMES)]
            en={k:copy.deepcopy(v.get('default',[] if v.get('type')=='array' else None)) for k,v in en_schema['properties'].items()}
            en.update(is_scheme=True,scheme_name=f'Sample · {title}'+(' — pilot round' if i>=12 else ''),category=[category],occupation=[occupation],target_group=['gender.female'] if i%4==0 else ['age_based.adult'],amount={'type':'loan' if i%4==3 else 'no_amount','value':None},benefit='Illustrative repayable equipment loan; terms require source review.' if i%4==3 else 'Sample training, materials or services. No monetary amount stated.',description='Synthetic demonstration record for testing discovery and saved schemes. This is not a real government programme.',required_documents=['Sample document requirements are not an official checklist.'],eligibility=['Demonstration conditions only; consult a reviewed original notice for real requirements.'],procedure=['This sample has no application process.'],evidence=['Synthetic sample record — not an official government notice.'])
            if i%6==0: en.update(min_age=18,max_age=30)
            if i%4==0:
                en.update(amount={'type':'beneficiary_amount','value':1000},benefit='Sample NPR 1,000 per participant, one time. Illustrative only.',benefit_frequency='one_time')
            if i%3==0: en['category'].append('community_development')
            ne=copy.deepcopy(en)
            for field in ['category','occupation','target_group']: ne[field]=[vocab[field][x] for x in en[field]]
            ne['amount']['type']=vocab['amount_type'][en['amount']['type']]
            ne['benefit_frequency']=vocab['benefit_frequency'][en['benefit_frequency']]
            ne.update(scheme_name=f'नमुना · {title_ne}'+(' — परीक्षण चरण' if i>=12 else ''),benefit='उदाहरणका लागि फिर्ता गर्नुपर्ने उपकरण कर्जा; सर्तका लागि स्रोत समीक्षा आवश्यक।' if i%4==3 else 'नमुना तालिम, सामग्री वा सेवा। रकम उल्लेख छैन।',description='खोज र सङ्ग्रह परीक्षणका लागि कृत्रिम नमुना। यो वास्तविक सरकारी कार्यक्रम होइन।',required_documents=['नमुना कागजातका सर्त आधिकारिक सूची होइनन्।'],eligibility=['परीक्षणका सर्त मात्र; वास्तविक सर्तका लागि समीक्षा गरिएको मूल सूचना हेर्नुहोस्।'],procedure=['यो नमुनामा आवेदन प्रक्रिया छैन।'])
            if i%4==0: ne['benefit']='नमुना प्रति सहभागी रु. १,०००, एक पटक। उदाहरणका लागि मात्र।'
            level=['federal','provincial','local'][i%3]
            authority,_=Authority.objects.get_or_create(name_en=f'Sample {level} programme office',defaults={'name_ne':{'federal':'नमुना सङ्घीय कार्यक्रम कार्यालय','provincial':'नमुना प्रादेशिक कार्यक्रम कार्यालय','local':'नमुना स्थानीय कार्यक्रम कार्यालय'}[level],'government_level':level})
            facts={'authority':authority,'issue_date':today-timedelta(days=i)}
            if i%4==0: facts['currency']='NPR'
            state=i%8
            if state==0: facts.update(application_open_date=today-timedelta(days=4),application_deadline=today+timedelta(days=30),deadline_type='fixed')
            elif state==1: facts.update(deadline_type='rolling')
            elif state==2: facts.update(application_open_date=today+timedelta(days=10),application_deadline=today+timedelta(days=40),deadline_type='fixed')
            elif state==3: facts.update(application_deadline=today-timedelta(days=2),scheme_expiry_date=today+timedelta(days=60),deadline_type='fixed')
            elif state==4: facts.update(scheme_expiry_date=today-timedelta(days=1))
            elif state==5: facts.update(administrative_status='suspended')
            area={'scope_level':'nationwide'} if i%3==0 else {'scope_level':'province_level','province_id':Province.objects.get(code='bagmati').pk}
            if i%3==2: area.update(scope_level='district_level',district_id=District.objects.get(province__code='bagmati',name_en='Kathmandu').pk)
            draft=Draft(pair=(en,ne),source={'document_title':f'Synthetic fixture {i+1}','official_reference':f'DEMO-{i+1:03}','source_status':'unavailable'},document_text=en['evidence'][0],facts=facts,geography=[area],approved=True,is_demo=True)
            # Stable identity is inserted before publication, so rerunning is safe.
            if not exists: Scheme.objects.create(id=stable,slug=f'sample-{i+1:02}',is_demo=True)
            try: import_demo_fixture(draft,actor,stable)
            except Exception:
                Scheme.objects.filter(pk=stable,publication_status='draft').delete(); raise
            if i%7==0:
                revision=Revision.objects.get(scheme_id=stable,is_current=True)
                document=SourceDocument.objects.create(document_title='Synthetic supporting reference',source_status='unavailable',is_demo=True)
                dv=DocumentVersion.objects.create(document=document,raw_extracted_text='Sample supporting text.')
                SchemeSource.objects.create(revision=revision,document_version=dv,relationship_type='supporting_document')
        self.stdout.write(self.style.SUCCESS('24 synthetic schemes ready. Sign up through the app; no shared demo credentials.'))
