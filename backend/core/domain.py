from datetime import datetime
from zoneinfo import ZoneInfo
from django.utils import timezone

UNAVAILABLE = {'cancelled','suspended','superseded','expired','application_closed'}
NEPAL = ZoneInfo('Asia/Kathmandu')

def timing(revision, now=None):
    now = now or timezone.now()
    today = now.astimezone(NEPAL).date()
    if revision.administrative_status != 'normal': return revision.administrative_status
    if (revision.scheme_expiry_at and now > revision.scheme_expiry_at) or (revision.scheme_expiry_date and today > revision.scheme_expiry_date): return 'expired'
    if any(d and d > today for d in [revision.application_open_date,revision.scheme_start_date]): return 'upcoming'
    if (revision.application_deadline_at and now > revision.application_deadline_at) or (revision.application_deadline and today > revision.application_deadline): return 'application_closed'
    if revision.deadline_type == 'rolling' or (revision.application_open_date and revision.application_open_date <= today and (revision.application_deadline or revision.application_deadline_at)):
        return 'active'
    return 'unknown'

def hierarchy_matches(user_paths, scheme_paths):
    return any(s.split('.')[-1] != 'others' and (u == s or u.startswith(s + '.')) for s in scheme_paths for u in user_paths)

def rank_scheme(profile, revision, now=None):
    if timing(revision,now) in UNAVAILABLE or revision.scheme.publication_status != 'published': return None
    signals={}
    best=0
    for area in revision.geography.all():
        scope=area.scope_level
        if scope == 'nationwide' and profile.province_id: best=max(best,.5)
        for field,level,weight in [('province','province_level',1),('district','district_level',2),('local_level','local_level',3),('ward','ward_level',4)]:
            if scope==level and getattr(profile,field+'_id') and getattr(profile,field+'_id')==getattr(area,field+'_id'): best=max(best,weight)
    if best: signals['geography']=best
    for field,reason in [('occupations','occupation'),('target_groups','target_group')]:
        if hierarchy_matches([t.code for t in getattr(profile,field).all()],[t.code for t in getattr(revision,field).all()]): signals[reason]=3
    if profile.date_of_birth and (revision.min_age is not None or revision.max_age is not None):
        today=(now or timezone.now()).astimezone(NEPAL).date()
        dob=profile.date_of_birth
        age=today.year-dob.year-((today.month,today.day)<(dob.month,dob.day))
        if (revision.min_age is None or age>=revision.min_age) and (revision.max_age is None or age<=revision.max_age): signals['age']=1
    return {'score':sum(signals.values()),'reasons':list(signals)} if signals else None
