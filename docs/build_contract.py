"""Regenerate the committed OpenAPI document: python docs/build_contract.py."""
import yaml
from pathlib import Path

def ref(name): return {'$ref':'#/components/schemas/'+name}
def string(nullable=False,**kwargs): return {'type':'string',**({'nullable':True} if nullable else {}),**kwargs}
def integer(nullable=False,**kwargs): return {'type':'integer',**({'nullable':True} if nullable else {}),**kwargs}
def array(item): return {'type':'array','items':item}
def obj(properties,required=None,**kwargs): return {'type':'object','properties':properties,'required':list(properties) if required is None else required,**kwargs}
boolean={'type':'boolean'}
schemas={}
schemas['Error']={'description':'Field error map, detail object, or array of validation messages. UI localizes generic failure messages.','oneOf':[{'type':'object','additionalProperties':{}},array(string())]}
schemas['User']=obj({'id':string(format='uuid'),'email':string(format='email'),'full_name':string(),'preferred_language':string(enum=['en','ne']),'onboarding_completed':boolean,'saved_count':integer(),'demo_mode':boolean})
schemas['Signup']=obj({'full_name':string(maxLength=150),'email':string(format='email'),'password':string(minLength=10,writeOnly=True),'password_confirm':string(writeOnly=True),'preferred_language':string(enum=['en','ne'],default='en')},required=['full_name','email','password','password_confirm'])
schemas['Login']=obj({'email':string(format='email'),'password':string(writeOnly=True)})
schemas['Term']=obj({'id':integer(),'code':string(),'label':string(),'parent_path':string(True),'full_path':string()})
schemas['Place']=obj({'id':integer(),'label':string(),'code':string(),'province_id':integer(),'district_id':integer(),'local_level_id':integer(),'type':string()},required=['id','label'])
profile={'full_name':string(maxLength=150),'date_of_birth':string(True,format='date',readOnly=True),'date_of_birth_bs':string(True,description='Bikram Sambat YYYY-MM-DD. Required when saving a profile without an existing date of birth; invalid and future dates rejected.'),'province_id':integer(True),'district_id':integer(True),'local_level_id':integer(True),'ward_id':integer(True),'occupations':array(string()),'target_groups':array(string()),'sensitive_consent':boolean,'onboarding_completed_at':string(True,format='date-time',readOnly=True)}
schemas['Profile']=obj(profile,additionalProperties=False)
schemas['ProfilePatch']=obj({k:v for k,v in profile.items() if k not in ['onboarding_completed_at','date_of_birth']},required=[],additionalProperties=False)
schemas['Preference']=obj({'preferred_language':string(enum=['en','ne'])})
schemas['DeleteAccount']=obj({'password':string(writeOnly=True),'confirmation':string(enum=['DELETE'])})
schemas['Reference']=obj({**{k:array(ref('Term')) for k in ['categories','occupations','target_groups']},**{k:array(ref('Place')) for k in ['provinces','districts','local_levels','wards']},'benefit_types':array(obj({'code':string(),'label':string()})),'geography_limited':boolean})
schemas['Source']=obj({'id':string(format='uuid'),'document_title':string(),'source_page_url':string(True,format='uri'),'direct_document_url':string(True,format='uri'),'official_reference':string(True),'document_type':string(),'publication_date_raw':string(),'source_status':string(enum=['available','unavailable','removed','unknown']),'reviewed':boolean,'relationship_type':string(),'is_primary_source':boolean,'evidence':array(string())})
statuses=['active','unknown','upcoming','application_closed','expired','cancelled','suspended','superseded']
schemas['Coverage']=obj({'scope_level':string(enum=['nationwide','province_level','district_level','local_level','ward_level']),'label':string(),**{k:integer(True) for k in ['province_id','district_id','local_level_id','ward_id']}})
scheme={'id':string(format='uuid'),'slug':string(),'version_number':integer(),'is_demo':boolean,'language':string(enum=['en','ne']),**{k:string() for k in ['scheme_name','description','benefit','issuing_authority']},**{k:array(ref('Term')) for k in ['categories','occupations','target_groups']},'government_level':string(enum=['federal','provincial','local','unknown']),'amount':obj({'type':string(True,enum=['beneficiary_amount','no_amount','loan',None]),'value':string(True,description='Exact decimal string, never a binary floating point value.'),'currency':string(True)}),'benefit_frequency':string(True),'frequency':integer(True),'min_age':integer(True),'max_age':integer(True),**{k:array(string()) for k in ['eligibility','exclusion','required_documents','procedure']},'geography':array(ref('Coverage')),'timing_status':string(enum=statuses),'dates':obj({**{k:string(True,format='date') for k in ['issue_date','application_open_date','application_deadline','scheme_start_date','scheme_expiry_date']},**{k:string(True,format='date-time') for k in ['application_deadline_at','scheme_expiry_at']}}),'date_originals':obj({k:string() for k in ['issue_date','opening_date','deadline','start_date','expiry_date']}),'deadline_type':string(enum=['fixed','relative','rolling','multiple','unspecified']),'sources':array(ref('Source')),'is_saved':boolean,'recommendation_reasons':array(string(enum=['geography','occupation','target_group','age']))}
schemas['Scheme']=obj(scheme)
schemas['SchemeDetail']=obj({**scheme,'history':array(obj({'version_number':integer(),'created_at':string(format='date-time'),'is_current':boolean}))})
schemas['Page']=obj({'count':integer(),'page':integer(),'page_size':integer(),'results':array(ref('Scheme'))})
schemas['Csrf']=obj({'csrf_token':string()})
schemas['Health']=obj({'status':string(enum=['ok']),'database':string(enum=['postgresql'])})
schemas['Saved']=obj({'is_saved':boolean})
paths={}
def operation(path,method,response=None,request=None,public=False,status='200',description=''):
    spec={'operationId':method+'_'+path.strip('/').replace('/','_').replace('{','').replace('}',''),'description':description,'security':[] if public else [{'session':[]}],'responses':{status:{'description':'Success',**({'content':{'application/json':{'schema':ref(response)}}} if response else {})},'400':{'description':'Invalid input','content':{'application/json':{'schema':ref('Error')}}},'403':{'description':'Unauthenticated, CSRF failure or forbidden'},'429':{'description':'Rate limit exceeded'}}}
    parameters=[]
    if method not in ['get','head']:parameters.append({'name':'X-CSRFToken','in':'header','required':True,'schema':string(),'description':'Fetch /auth/csrf/ first; token is rotated at login/signup.'})
    if '{id}' in path:parameters.append({'name':'id','in':'path','required':True,'schema':string(format='uuid')})
    if method=='get' and any(s in path for s in ['schemes','reference','saved']):parameters.append({'name':'lang','in':'query','schema':string(enum=['en','ne']),'description':'Defaults to account preference.'})
    if method=='get' and path in ['/schemes/','/schemes/recommended/','/saved/']:
        for key in ['q','category','government_level','target_group','occupation','amount_type','geography_level','status','sort']:
            parameters.append({'name':key,'in':'query','schema':string(),'description':'Comma-separated codes; OR within dimensions, AND across dimensions.' if key not in ['q','sort'] else 'Bilingual substring search.' if key=='q' else 'latest (default) or relevance.'})
        for key in ['province_id','district_id','local_level_id','ward_id','page','page_size']:parameters.append({'name':key,'in':'query','schema':integer(minimum=1,**({'maximum':100} if key=='page_size' else {}))})
        for key in ['include_unavailable','recommended_only']:parameters.append({'name':key,'in':'query','schema':boolean})
    if parameters:spec['parameters']=parameters
    if request:spec['requestBody']={'required':True,'content':{'application/json':{'schema':ref(request)}}}
    paths.setdefault(path,{})[method]=spec

operation('/health/','get','Health',public=True)
operation('/auth/csrf/','get','Csrf',public=True)
operation('/auth/signup/','post','User','Signup',True,'201')
operation('/auth/login/','post','User','Login',True)
operation('/auth/logout/','post',status='204')
operation('/auth/me/','get','User')
operation('/profile/','get','Profile')
operation('/profile/','patch','Profile','ProfilePatch')
operation('/profile/complete/','post','User',description='Requires a consistent province and district; optional sensitive fields may be empty.')
operation('/profile/preferences/','patch','User','Preference')
operation('/account/','delete',request='DeleteAccount',status='204')
operation('/reference/','get','Reference',description='Consolidated localized vocabulary and cascading geography reference data.')
operation('/schemes/','get','Page',description='Current published revisions. Default excludes unavailable states. Demo records require explicit server DEMO_MODE.')
operation('/schemes/recommended/','get','Page',description='At least one matching profile dimension. Internal capped rank, no eligibility assessment.')
operation('/schemes/{id}/','get','SchemeDetail',description='Full details reused for quick preview. Closed records remain accessible; drafts are hidden.')
operation('/saved/','get','Page',description='Owner bookmarks, newest first, including closed/expired records.')
operation('/bookmarks/{id}/','put','Saved',description='Idempotent save, current owner only.')
operation('/bookmarks/{id}/','delete',status='204',description='Idempotent removal, current owner only.')
document={'openapi':'3.0.3','info':{'title':'Aashraya API','version':'1.0.0','description':'Session-cookie REST API. Same-origin browser requests; CSRF required for every mutation, including anonymous signup/login. No profile or bookmarks stored in browser persistence.'},'servers':[{'url':'/api/v1'}],'paths':paths,'components':{'securitySchemes':{'session':{'type':'apiKey','in':'cookie','name':'sessionid'}},'schemas':schemas}}
Path(__file__).with_name('openapi.yaml').write_text(yaml.safe_dump(document,sort_keys=False,allow_unicode=True),encoding='utf-8')
print('Wrote docs/openapi.yaml')
