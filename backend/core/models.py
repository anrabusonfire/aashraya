import uuid
from django.db import models
from django.db.models import Q, F
from django.db.models.functions import Lower
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.core.exceptions import ValidationError


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password, **extra):
        return self.create_user(email, password, is_staff=True, is_superuser=True, **extra)


class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    preferred_language = models.CharField(max_length=2, choices=[('en','English'),('ne','नेपाली')], default='en')
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']
    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(Lower('email'), name='unique_lower_email')]


class Term(models.Model):
    kind = models.CharField(max_length=30, choices=[('category','Category'),('target_group','Target group'),('occupation','Occupation')])
    code = models.CharField(max_length=180)
    token_ne = models.CharField(max_length=250)
    name_en = models.CharField(max_length=200)
    name_ne = models.CharField(max_length=250)
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.PROTECT)
    order = models.PositiveIntegerField(default=0)
    class Meta:
        constraints = [models.UniqueConstraint(fields=['kind','code'],name='unique_term')]
        ordering = ['kind','order']
    def __str__(self): return f'{self.kind}: {self.code}'


class Province(models.Model):
    code = models.CharField(max_length=30, unique=True)
    name_en = models.CharField(max_length=100)
    name_ne = models.CharField(max_length=100)


class District(models.Model):
    province = models.ForeignKey(Province,on_delete=models.PROTECT)
    code = models.CharField(max_length=50, unique=True)
    name_en = models.CharField(max_length=100)
    name_ne = models.CharField(max_length=100)


class LocalLevel(models.Model):
    district = models.ForeignKey(District,on_delete=models.PROTECT)
    code = models.CharField(max_length=60,unique=True)
    name_en = models.CharField(max_length=150)
    name_ne = models.CharField(max_length=150)
    type = models.CharField(max_length=30, choices=[(x,x) for x in ['metropolitan_city','sub_metropolitan_city','municipality','rural_municipality']])


class Ward(models.Model):
    local_level = models.ForeignKey(LocalLevel,on_delete=models.PROTECT)
    ward_number = models.PositiveSmallIntegerField()
    class Meta:
        constraints=[models.UniqueConstraint(fields=['local_level','ward_number'],name='unique_ward'),models.CheckConstraint(condition=Q(ward_number__gt=0),name='positive_ward')]


class AreaFields(models.Model):
    province = models.ForeignKey(Province,null=True,blank=True,on_delete=models.PROTECT)
    district = models.ForeignKey(District,null=True,blank=True,on_delete=models.PROTECT)
    local_level = models.ForeignKey(LocalLevel,null=True,blank=True,on_delete=models.PROTECT)
    ward = models.ForeignKey(Ward,null=True,blank=True,on_delete=models.PROTECT)
    class Meta: abstract=True
    def clean(self):
        for child, parent, field in [(self.district_id,self.province_id,'province'),(self.local_level_id,self.district_id,'district'),(self.ward_id,self.local_level_id,'local_level')]:
            if child:
                obj = { 'province': self.district, 'district': self.local_level, 'local_level':self.ward }[field]
                if not parent or getattr(obj,field+'_id') != parent:
                    raise ValidationError({'geography':'Inconsistent administrative hierarchy.'})


class Profile(AreaFields):
    GENDER_CHOICES=[('male','Male'),('female','Female'),('other','Other'),('prefer_not_to_say','Prefer not to say')]
    CITIZENSHIP_CHOICES=[('nepali_citizen','Nepali citizen'),('naturalized','Naturalized citizen'),('foreign','Foreign national'),('not_stated','Not stated')]
    MARITAL_CHOICES=[('unmarried','Unmarried'),('married','Married'),('widowed','Widowed'),('divorced','Divorced'),('judicially_separated','Judicially separated'),('not_stated','Not stated')]
    EDUCATION_CHOICES=[('below_see','Below SEE'),('see','SEE'),('plus2','+2'),('bachelors','Bachelor\'s'),('masters','Master\'s'),('other','Other'),('not_stated','Not stated')]
    EMPLOYMENT_CHOICES=[('employed','Employed'),('unemployed','Unemployed'),('self_employed','Self-employed'),('retired','Retired'),('student','Student'),('not_stated','Not stated')]

    user = models.OneToOneField(User,primary_key=True,on_delete=models.CASCADE,related_name='profile')
    date_of_birth = models.DateField(null=True,blank=True)
    birth_year = models.PositiveSmallIntegerField(null=True,blank=True)
    occupations = models.ManyToManyField(Term,related_name='occupation_profiles',blank=True)
    target_groups = models.ManyToManyField(Term,related_name='target_profiles',blank=True)
    sensitive_consent = models.BooleanField(default=False)
    eligibility_consent = models.BooleanField(default=False,help_text='Consent to use sensitive demographic data for eligibility matching.')
    onboarding_completed_at = models.DateTimeField(null=True,blank=True)
    updated_at = models.DateTimeField(auto_now=True)
    # Extended eligibility fields (all nullable — existing onboarding unaffected)
    gender = models.CharField(max_length=30,choices=GENDER_CHOICES,null=True,blank=True)
    citizenship_status = models.CharField(max_length=30,choices=CITIZENSHIP_CHOICES,null=True,blank=True)
    is_dalit_community = models.BooleanField(null=True,blank=True)
    is_former_karnali_district = models.BooleanField(null=True,blank=True)
    marital_status = models.CharField(max_length=30,choices=MARITAL_CHOICES,null=True,blank=True)
    disability_status = models.BooleanField(null=True,blank=True)
    disability_category = models.CharField(max_length=100,null=True,blank=True)
    education_level = models.CharField(max_length=30,choices=EDUCATION_CHOICES,null=True,blank=True)
    current_education_status = models.CharField(max_length=100,null=True,blank=True)
    institution_type = models.CharField(max_length=100,null=True,blank=True)
    is_currently_studying = models.BooleanField(null=True,blank=True)
    employment_status = models.CharField(max_length=30,choices=EMPLOYMENT_CHOICES,null=True,blank=True)
    household_income_range = models.CharField(max_length=50,null=True,blank=True)
    owns_agricultural_land = models.BooleanField(null=True,blank=True)
    class Meta:
        constraints=[models.CheckConstraint(condition=Q(date_of_birth__isnull=True)|Q(birth_year__isnull=True),name='one_birth_input')]


class Authority(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    parent=models.ForeignKey('self',null=True,blank=True,on_delete=models.PROTECT)
    name_en=models.CharField(max_length=250)
    name_ne=models.CharField(max_length=250)
    government_level=models.CharField(max_length=20,choices=[(x,x) for x in ['federal','provincial','local','unknown']])
    website_url=models.URLField(blank=True,null=True)
    def __str__(self): return self.name_en


class Scheme(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    slug=models.SlugField(max_length=200,unique=True)
    publication_status=models.CharField(max_length=20,choices=[(x,x) for x in ['draft','published','archived']],default='draft',db_index=True)
    is_demo=models.BooleanField(default=False,db_index=True)
    created_at=models.DateTimeField(auto_now_add=True)
    updated_at=models.DateTimeField(auto_now=True)
    deleted_at=models.DateTimeField(null=True,blank=True,editable=False,db_index=True)
    def __str__(self): return self.slug


class Revision(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    scheme=models.ForeignKey(Scheme,on_delete=models.PROTECT,related_name='versions')
    version_number=models.PositiveIntegerField()
    is_current=models.BooleanField(default=False,db_index=True)
    min_age=models.PositiveSmallIntegerField(null=True,blank=True)
    max_age=models.PositiveSmallIntegerField(null=True,blank=True)
    amount_type=models.CharField(max_length=30,null=True,blank=True,choices=[(x,x) for x in ['beneficiary_amount','no_amount','loan']])
    amount_value=models.DecimalField(max_digits=18,decimal_places=2,null=True,blank=True)
    currency=models.CharField(max_length=3,null=True,blank=True)
    benefit_frequency=models.CharField(max_length=30,null=True,blank=True)
    frequency=models.PositiveIntegerField(null=True,blank=True)
    authority=models.ForeignKey(Authority,null=True,blank=True,on_delete=models.PROTECT)
    issue_date=models.DateField(null=True,blank=True,db_index=True)
    application_open_date=models.DateField(null=True,blank=True)
    application_deadline=models.DateField(null=True,blank=True,db_index=True)
    scheme_start_date=models.DateField(null=True,blank=True)
    scheme_expiry_date=models.DateField(null=True,blank=True,db_index=True)
    application_deadline_at=models.DateTimeField(null=True,blank=True)
    scheme_expiry_at=models.DateTimeField(null=True,blank=True)
    deadline_type=models.CharField(max_length=20,choices=[(x,x) for x in ['fixed','relative','rolling','multiple','unspecified']],default='unspecified')
    administrative_status=models.CharField(max_length=20,choices=[(x,x) for x in ['normal','suspended','cancelled','superseded']],default='normal')
    categories=models.ManyToManyField(Term,related_name='category_revisions')
    occupations=models.ManyToManyField(Term,related_name='occupation_revisions',blank=True)
    target_groups=models.ManyToManyField(Term,related_name='target_revisions',blank=True)
    approved_by=models.ForeignKey(User,null=True,blank=True,on_delete=models.SET_NULL)
    created_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['scheme','version_number'],name='unique_version'),models.UniqueConstraint(fields=['scheme'],condition=Q(is_current=True),name='one_current_revision'),models.CheckConstraint(condition=Q(min_age__isnull=True)|Q(max_age__isnull=True)|Q(min_age__lte=F('max_age')),name='valid_age_bounds'),models.CheckConstraint(condition=Q(amount_value__isnull=True)|Q(amount_value__gte=0),name='nonnegative_amount'),models.CheckConstraint(condition=~Q(amount_type='no_amount')|Q(amount_value__isnull=True),name='noncash_null_amount')]


class Translation(models.Model):
    revision=models.ForeignKey(Revision,on_delete=models.CASCADE,related_name='translations')
    language=models.CharField(max_length=2,choices=[('en','English'),('ne','नेपाली')])
    scheme_name=models.TextField()
    description=models.TextField(blank=True,default='')
    benefit=models.TextField(blank=True,default='')
    eligibility=models.JSONField(default=list)
    exclusion=models.JSONField(default=list)
    required_documents=models.JSONField(default=list)
    procedure=models.JSONField(default=list)
    issue_body_display=models.TextField(blank=True,default='')
    issue_date_original=models.TextField(blank=True,default='')
    opening_date_original=models.TextField(blank=True,default='')
    deadline_original=models.TextField(blank=True,default='')
    start_date_original=models.TextField(blank=True,default='')
    expiry_date_original=models.TextField(blank=True,default='')
    class Meta:
        constraints=[models.UniqueConstraint(fields=['revision','language'],name='unique_translation')]


class Coverage(AreaFields):
    revision=models.ForeignKey(Revision,on_delete=models.CASCADE,related_name='geography')
    scope_level=models.CharField(max_length=30,choices=[(x,x) for x in ['nationwide','province_level','district_level','local_level','ward_level']])
    def clean(self):
        super().clean()
        fields=['province_id','district_id','local_level_id','ward_id']
        depth={'nationwide':0,'province_level':1,'district_level':2,'local_level':3,'ward_level':4}[self.scope_level]
        if any(bool(getattr(self,f)) != (i < depth) for i,f in enumerate(fields)):
            raise ValidationError('Coverage must have exactly the ancestors for its scope.')


class SourceWebsite(models.Model):
    authority=models.ForeignKey(Authority,null=True,blank=True,on_delete=models.PROTECT)
    website_name=models.CharField(max_length=250)
    base_url=models.URLField()
    deleted_at=models.DateTimeField(null=True,blank=True,editable=False,db_index=True)
    def __str__(self): return self.website_name


class SourceDocument(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    website=models.ForeignKey(SourceWebsite,null=True,blank=True,on_delete=models.PROTECT)
    document_title=models.TextField()
    source_page_url=models.URLField(null=True,blank=True,max_length=2000)
    direct_document_url=models.URLField(null=True,blank=True,max_length=2000)
    official_reference=models.CharField(max_length=250,null=True,blank=True)
    document_type=models.CharField(max_length=40,default='notice')
    publication_date_raw=models.TextField(blank=True,default='')
    source_status=models.CharField(max_length=20,choices=[(x,x) for x in ['available','unavailable','removed','unknown']],default='unknown')
    reviewed=models.BooleanField(default=False)
    is_demo=models.BooleanField(default=False)
    created_at=models.DateTimeField(auto_now_add=True)
    external_identity=models.CharField(max_length=210,null=True,blank=True)
    canonical_url=models.URLField(max_length=2000,null=True,blank=True)
    last_seen_at=models.DateTimeField(null=True,blank=True)
    last_fetch_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['website','external_identity'],name='unique_scraped_document_identity')]


class DocumentVersion(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid.uuid4,editable=False)
    document=models.ForeignKey(SourceDocument,on_delete=models.PROTECT,related_name='versions')
    version_number=models.PositiveIntegerField(default=1)
    content_hash=models.CharField(max_length=64,null=True,blank=True,db_index=True)
    archive_storage_key=models.CharField(max_length=500,null=True,blank=True)
    raw_extracted_text=models.TextField(blank=True,default='')
    created_at=models.DateTimeField(auto_now_add=True)
    status=models.CharField(max_length=25,default='legacy',choices=[(s,s) for s in ['legacy','pending','processing','ready','needs_review','partial','failed','unsupported']],db_index=True)
    cleaned_text=models.TextField(blank=True,default='')
    text_sha256=models.CharField(max_length=64,blank=True,default='')
    manifest=models.JSONField(default=dict,blank=True)
    extractor_version=models.CharField(max_length=80,blank=True,default='')
    reason=models.CharField(max_length=30,default='initial')
    quality_flags=models.JSONField(default=list,blank=True)
    model_approved=models.BooleanField(default=False)
    completed_at=models.DateTimeField(null=True,blank=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['document','version_number'],name='unique_document_version')]


class SchemeSource(models.Model):
    revision=models.ForeignKey(Revision,on_delete=models.CASCADE,related_name='sources')
    document_version=models.ForeignKey(DocumentVersion,on_delete=models.PROTECT)
    relationship_type=models.CharField(max_length=40,choices=[(x,x) for x in ['original_announcement','legal_provision','supporting_document','amendment','deadline_extension','cancellation']],default='original_announcement')
    is_primary_source=models.BooleanField(default=False)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['revision','document_version','relationship_type'],name='unique_source_relation'),models.UniqueConstraint(fields=['revision'],condition=Q(is_primary_source=True),name='one_primary_source')]


class Evidence(models.Model):
    source=models.ForeignKey(SchemeSource,on_delete=models.CASCADE,related_name='evidence')
    field_name=models.CharField(max_length=100,blank=True,default='')
    evidence_text=models.TextField()
    character_start=models.PositiveIntegerField(null=True,blank=True)
    character_end=models.PositiveIntegerField(null=True,blank=True)


class Bookmark(models.Model):
    user=models.ForeignKey(User,on_delete=models.CASCADE)
    scheme=models.ForeignKey(Scheme,on_delete=models.CASCADE)
    saved_at=models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints=[models.UniqueConstraint(fields=['user','scheme'],name='unique_bookmark')]
        ordering=['-saved_at']
