export type Lang = 'en' | 'ne';
export type User = {id:string;email:string;full_name:string;preferred_language:Lang;onboarding_completed:boolean;saved_count:number;demo_mode:boolean};
export type Term = {id:number;code:string;label:string;parent_path?:string|null;full_path?:string};
export type Place = {id:number;label:string;code?:string;province_id?:number;district_id?:number;local_level_id?:number};
export type Reference = {categories:Term[];occupations:Term[];target_groups:Term[];provinces:Place[];districts:Place[];local_levels:Place[];wards:Place[];benefit_types:{code:string;label:string}[];geography_limited:boolean};
export type Profile = {full_name:string;date_of_birth:string|null;date_of_birth_bs:string|null;province_id:number|null;district_id:number|null;local_level_id:number|null;ward_id:number|null;occupations:string[];target_groups:string[];sensitive_consent:boolean;eligibility_consent:boolean;gender:string|null;citizenship_status:string|null;is_dalit_community:boolean|null;is_former_karnali_district:boolean|null;marital_status:string|null;disability_status:boolean|null;disability_category:string|null;education_level:string|null;current_education_status:string|null;institution_type:string|null;is_currently_studying:boolean|null;employment_status:string|null;household_income_range:string|null;owns_agricultural_land:boolean|null;onboarding_completed_at:string|null};
export type Source = {id:string;document_title:string;source_page_url:string|null;direct_document_url:string|null;official_reference:string|null;document_type:string;publication_date_raw:string;source_status:string;reviewed:boolean;relationship_type:string;is_primary_source:boolean;evidence:string[]};
export type Scheme = {id:string;slug:string;version_number:number;is_demo:boolean;language:Lang;scheme_name:string;description:string;benefit:string;categories:Term[];occupations:Term[];target_groups:Term[];issuing_authority:string;government_level:string;amount:{type:string|null;value:string|null;currency:string|null};benefit_frequency:string|null;frequency:number|null;min_age:number|null;max_age:number|null;eligibility:string[];exclusion:string[];required_documents:string[];procedure:string[];geography:{scope_level:string;label:string;province_id:number|null;district_id:number|null;local_level_id:number|null;ward_id:number|null}[];timing_status:string;dates:Record<string,string|null>;date_originals:Record<string,string>;deadline_type:string;sources:Source[];is_saved:boolean;recommendation_reasons:string[];history?:{version_number:number;created_at:string;is_current:boolean}[]};
export type Page = {count:number;page:number;page_size:number;results:Scheme[]};

export type EligibilityResult = {
  scheme_id:string;
  scheme_name:string;
  potential_status:'potentially_eligible'|'not_eligible'|'more_information_required'|'cannot_determine';
  deterministic_pass:string[];
  deterministic_fail:string[];
  missing_information:string[];
  explanation_en:string;
  explanation_ne:string;
  benefit_amount:string|null;
  source_reference:string;
  evidence:Source[];
  geography:{scope_level:string;label:string}[];
  timing_status:string;
  score:number;
  recommendation_reasons:string[];
};
export type EligibilityResponse = {
  evaluation_id:string;
  evaluated_at:string;
  profile_age:number|null;
  total_schemes_evaluated:number;
  results:EligibilityResult[];
  summary:{potentially_eligible:number;not_eligible:number;more_information_required:number;cannot_determine:number};
};
