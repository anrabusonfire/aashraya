from datetime import date
from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from .models import User,Profile,Term,Province,District,LocalLevel,Ward
from .birth_dates import BikramSambatBirthDate

class SignupSerializer(serializers.Serializer):
    full_name=serializers.CharField(max_length=150)
    email=serializers.EmailField()
    password=serializers.CharField(write_only=True)
    password_confirm=serializers.CharField(write_only=True)
    preferred_language=serializers.ChoiceField(choices=['en','ne'],required=False,default='en')
    def validate(self,data):
        if data['password']!=data['password_confirm']: raise serializers.ValidationError({'password_confirm':'Passwords do not match.'})
        email=data['email'].strip().lower()
        if User.objects.filter(email__iexact=email).exists(): raise serializers.ValidationError('Unable to create an account with these details.')
        validate_password(data['password'],User(email=email,full_name=data['full_name']))
        data['email']=email
        return data

class LoginSerializer(serializers.Serializer):
    email=serializers.EmailField()
    password=serializers.CharField(write_only=True)

class PreferenceSerializer(serializers.Serializer):
    preferred_language=serializers.ChoiceField(choices=['en','ne'])

class DeleteSerializer(serializers.Serializer):
    password=serializers.CharField(write_only=True)
    confirmation=serializers.ChoiceField(choices=['DELETE'])

class ProfileSerializer(serializers.ModelSerializer):
    date_of_birth_bs=BikramSambatBirthDate(source='date_of_birth',required=False)
    date_of_birth=serializers.DateField(read_only=True)
    full_name=serializers.CharField(source='user.full_name',max_length=150,required=False)
    province_id=serializers.IntegerField(allow_null=True,required=False)
    district_id=serializers.IntegerField(allow_null=True,required=False)
    local_level_id=serializers.IntegerField(allow_null=True,required=False)
    ward_id=serializers.IntegerField(allow_null=True,required=False)
    occupations=serializers.SlugRelatedField(slug_field='code',many=True,queryset=Term.objects.filter(kind='occupation'),required=False)
    target_groups=serializers.SlugRelatedField(slug_field='code',many=True,queryset=Term.objects.filter(kind='target_group'),required=False)
    gender=serializers.ChoiceField(choices=Profile.GENDER_CHOICES,required=False,allow_null=True)
    citizenship_status=serializers.ChoiceField(choices=Profile.CITIZENSHIP_CHOICES,required=False,allow_null=True)
    is_dalit_community=serializers.BooleanField(required=False,allow_null=True)
    is_former_karnali_district=serializers.BooleanField(required=False,allow_null=True)
    marital_status=serializers.ChoiceField(choices=Profile.MARITAL_CHOICES,required=False,allow_null=True)
    disability_status=serializers.BooleanField(required=False,allow_null=True)
    disability_category=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    education_level=serializers.ChoiceField(choices=Profile.EDUCATION_CHOICES,required=False,allow_null=True)
    current_education_status=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    institution_type=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    is_currently_studying=serializers.BooleanField(required=False,allow_null=True)
    employment_status=serializers.ChoiceField(choices=Profile.EMPLOYMENT_CHOICES,required=False,allow_null=True)
    household_income_range=serializers.CharField(max_length=50,required=False,allow_null=True,allow_blank=True)
    owns_agricultural_land=serializers.BooleanField(required=False,allow_null=True)
    class Meta:
        model=Profile
        fields=['full_name','date_of_birth','date_of_birth_bs','province_id','district_id','local_level_id','ward_id','occupations','target_groups','sensitive_consent','eligibility_consent','gender','citizenship_status','is_dalit_community','is_former_karnali_district','marital_status','disability_status','disability_category','education_level','current_education_status','institution_type','is_currently_studying','employment_status','household_income_range','owns_agricultural_land','onboarding_completed_at']
        read_only_fields=['onboarding_completed_at']
    def to_internal_value(self,data):
        unknown=set(data)-set(self.fields)
        if unknown: raise serializers.ValidationError({'fields':'Unknown fields: '+', '.join(sorted(unknown))})
        return super().to_internal_value(data)
    def validate(self,data):
        instance=self.instance
        dob=data.get('date_of_birth',instance.date_of_birth)
        today=timezone.localdate()
        if dob and dob>today: raise serializers.ValidationError({'date_of_birth_bs':'Date of birth cannot be in the future.'})
        candidate=Profile(user=instance.user)
        for field,model in [('province_id',Province),('district_id',District),('local_level_id',LocalLevel),('ward_id',Ward)]:
            if data.get(field) and not model.objects.filter(pk=data[field]).exists():
                raise serializers.ValidationError({field:'Unknown reference ID.'})
        for field in ['province_id','district_id','local_level_id','ward_id']:
            setattr(candidate,field,data.get(field,getattr(instance,field)))
        try: candidate.clean()
        except (Exception) as exc:
            raise serializers.ValidationError({'geography':'Choose a valid, consistent address.'}) from exc
        for field in ['occupations','target_groups']:
            if field in data:
                paths=[x.code for x in data[field]]
                if len(paths)!=len(set(paths)) or any(a!=b and b.startswith(a+'.') for a in paths for b in paths):
                    raise serializers.ValidationError({field:'Choose the most specific path once per branch.'})
        targets=data.get('target_groups',list(instance.target_groups.all()))
        sensitive=('social_community','disability','health_condition','maternal_status','family_status')
        if any(t.code.split('.')[0] in sensitive for t in targets) and not data.get('sensitive_consent',instance.sensitive_consent):
            raise serializers.ValidationError({'sensitive_consent':'Consent is required for optional sensitive selections.'})
        return data
    @transaction.atomic
    def update(self,instance,data):
        instance.birth_year=None
        user_data=data.pop('user',{})
        if user_data:
            instance.user.full_name=user_data['full_name']; instance.user.save(update_fields=['full_name'])
        for field in ['occupations','target_groups']:
            if field in data: getattr(instance,field).set(data.pop(field))
        for key,value in data.items(): setattr(instance,key,value)
        instance.save()
        return instance


class EligibilityProfileSerializer(serializers.Serializer):
    """Validates a one-off profile snapshot for eligibility evaluation.
    Does not persist anything. All fields optional so missing data never
    causes a negative eligibility determination."""
    date_of_birth=serializers.DateField(required=False,allow_null=True)
    gender=serializers.ChoiceField(choices=Profile.GENDER_CHOICES,required=False,allow_null=True)
    citizenship_status=serializers.ChoiceField(choices=Profile.CITIZENSHIP_CHOICES,required=False,allow_null=True)
    province_id=serializers.IntegerField(required=False,allow_null=True)
    district_id=serializers.IntegerField(required=False,allow_null=True)
    local_level_id=serializers.IntegerField(required=False,allow_null=True)
    ward_id=serializers.IntegerField(required=False,allow_null=True)
    is_dalit_community=serializers.BooleanField(required=False,allow_null=True)
    is_former_karnali_district=serializers.BooleanField(required=False,allow_null=True)
    marital_status=serializers.ChoiceField(choices=Profile.MARITAL_CHOICES,required=False,allow_null=True)
    disability_status=serializers.BooleanField(required=False,allow_null=True)
    disability_category=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    education_level=serializers.ChoiceField(choices=Profile.EDUCATION_CHOICES,required=False,allow_null=True)
    current_education_status=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    institution_type=serializers.CharField(max_length=100,required=False,allow_null=True,allow_blank=True)
    is_currently_studying=serializers.BooleanField(required=False,allow_null=True)
    employment_status=serializers.ChoiceField(choices=Profile.EMPLOYMENT_CHOICES,required=False,allow_null=True)
    household_income_range=serializers.CharField(max_length=50,required=False,allow_null=True,allow_blank=True)
    owns_agricultural_land=serializers.BooleanField(required=False,allow_null=True)
    occupations=serializers.SlugRelatedField(slug_field='code',many=True,queryset=Term.objects.filter(kind='occupation'),required=False)
    target_groups=serializers.SlugRelatedField(slug_field='code',many=True,queryset=Term.objects.filter(kind='target_group'),required=False)
    def validate(self,data):
        for field,model in [('province_id',Province),('district_id',District),('local_level_id',LocalLevel),('ward_id',Ward)]:
            if data.get(field) and not model.objects.filter(pk=data[field]).exists():
                raise serializers.ValidationError({field:'Unknown reference ID.'})
        dob=data.get('date_of_birth')
        if dob:
            today=timezone.localdate()
            if dob>today: raise serializers.ValidationError({'date_of_birth':'Date of birth cannot be in the future.'})
        return data
