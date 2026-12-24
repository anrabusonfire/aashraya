"""Staff catalogue editor: each save writes a new revision, never edits old evidence."""
import hashlib
import uuid
from django import forms
from django.conf import settings
from django.contrib import admin
from django.contrib.admin.widgets import FilteredSelectMultiple, AdminDateWidget, AdminSplitDateTime
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.html import format_html
from django.urls import reverse
from django.utils.text import slugify
from .models import (Scheme, Revision, Translation, Term, Coverage, Province, District,
                     LocalLevel, Ward, DocumentVersion, SourceDocument, SchemeSource, Evidence)
from .ingestion import safe_url
from .admin_websites import RetainedDeleteAdmin

FACT_FIELDS = ['min_age', 'max_age', 'amount_type', 'amount_value', 'currency', 'benefit_frequency',
               'frequency', 'authority', 'issue_date', 'application_open_date', 'application_deadline',
               'scheme_start_date', 'scheme_expiry_date', 'application_deadline_at', 'scheme_expiry_at',
               'deadline_type', 'administrative_status']
TEXT_FIELDS = ['scheme_name', 'description', 'benefit', 'eligibility', 'exclusion', 'required_documents',
               'procedure', 'issue_body_display', 'issue_date_original', 'opening_date_original',
               'deadline_original', 'start_date_original', 'expiry_date_original']
LIST_FIELDS = ['eligibility', 'exclusion', 'required_documents', 'procedure']
TERM_FIELDS = {'categories': 'category', 'occupations': 'occupation', 'target_groups': 'target_group'}


class LinesField(forms.CharField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', forms.Textarea(attrs={'rows': 4, 'cols': 80}))
        kwargs.setdefault('help_text', 'One item per line.')
        super().__init__(*args, **kwargs)

    def to_python(self, value):
        if isinstance(value, list):
            return value
        return [line.strip() for line in (value or '').splitlines() if line.strip()]

    def prepare_value(self, value):
        return '\n'.join(value) if isinstance(value, list) else value


class NamedChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, obj):
        if isinstance(obj, DocumentVersion):
            return f'{obj.document.document_title[:100]} — v{obj.version_number} ({obj.status})'
        return f'{obj.name_en} / {obj.name_ne}'


class SchemeForm(forms.ModelForm):
    slug = forms.SlugField(required=False, max_length=200, help_text='Leave blank to generate a unique identifier from the English title.')
    editor_version = forms.CharField(required=False, widget=forms.HiddenInput)
    coverage_action = forms.ChoiceField(choices=[('keep', 'Keep existing coverage'), ('replace', 'Replace coverage with the selected area'), ('add', 'Add the selected area')],
        help_text='To cover several areas, save one area, then edit and add another. Replacing removes previous areas from the new revision only.')
    scope_level = forms.ChoiceField(choices=[('', 'Select coverage')] + Coverage._meta.get_field('scope_level').choices, required=False)
    province = NamedChoiceField(queryset=Province.objects.order_by('name_en'), required=False)
    district = NamedChoiceField(queryset=District.objects.select_related('province').order_by('name_en'), required=False)
    local_level = NamedChoiceField(queryset=LocalLevel.objects.select_related('district').order_by('name_en'), required=False)
    ward_number = forms.IntegerField(required=False, min_value=1)
    document_version = NamedChoiceField(queryset=DocumentVersion.objects.select_related('document').order_by('-created_at'), required=False,
        label='Existing source document version', help_text='Choose an archived source, or enter a source URL and original text below.')
    source_url = forms.URLField(required=False, max_length=2000, label='New source URL')
    source_title = forms.CharField(required=False, label='New source document title')
    source_text = forms.CharField(required=False, strip=False, widget=forms.Textarea(attrs={'rows': 6, 'cols': 90}),
        label='New source original text', help_text='Paste the actual source text. It is retained verbatim for evidence; saving does not fetch the URL.')
    source_reviewed = forms.BooleanField(required=False, label='I reviewed the source and checked the scheme against it')
    source_relationship_type = forms.ChoiceField(choices=SchemeSource._meta.get_field('relationship_type').choices, initial='original_announcement', label='Source relationship')
    evidence_quotes = LinesField(required=False, label='Exact evidence quotes', help_text='One exact source quote per line. Every quote must occur in the source text.')

    class Meta:
        model = Scheme
        fields = ['slug', 'publication_status', 'is_demo']
        help_texts = {'publication_status': 'Draft stays private. Published appears in the app after validation. Archived stays private.',
                      'is_demo': 'Demo schemes are shown only when the application runs in demo mode. This cannot change for an existing scheme.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.revision = None
        self.primary_source = None
        if not settings.DEMO_MODE:
            self.fields['is_demo'].disabled = True
        if self.instance.pk and not self.instance._state.adding:
            self.revision = self.instance.versions.filter(is_current=True).first() or self.instance.versions.order_by('-version_number').first()
            self.fields['is_demo'].disabled = True
        if self.revision:
            self.initial['editor_version'] = str(self.revision.pk)
            for field in FACT_FIELDS:
                self.initial[field] = getattr(self.revision, field)
            for field in TERM_FIELDS:
                self.initial[field] = list(getattr(self.revision, field).all())
            for translation in self.revision.translations.all():
                for field in TEXT_FIELDS:
                    self.initial[translation.language + '_' + field] = getattr(translation, field)
            self.primary_source = self.revision.sources.filter(is_primary_source=True).select_related('document_version__document').first()
            if self.primary_source:
                self.initial['document_version'] = self.primary_source.document_version_id
                self.initial['source_relationship_type'] = self.primary_source.relationship_type
                self.initial['source_reviewed'] = self.primary_source.document_version.document.reviewed
                self.initial['evidence_quotes'] = list(self.primary_source.evidence.values_list('evidence_text', flat=True))
        else:
            self.initial['coverage_action'] = 'replace'
        self.fields['coverage_action'].help_text += self.coverage_description()

    def coverage_description(self):
        if not self.revision:
            return ''
        labels = []
        for area in self.revision.geography.select_related('province', 'district', 'local_level', 'ward'):
            place = area.local_level or area.district or area.province
            label = place.name_en if place else 'Nationwide'
            if area.ward_id:
                label += f', Ward {area.ward.ward_number}'
            labels.append(label)
        return ' Current coverage: ' + (', '.join(labels) or 'None') + '.'

    def clean(self):
        data = super().clean()
        published = data.get('publication_status') == 'published'
        if self.revision and data.get('editor_version') != str(self.revision.pk):
            self.add_error(None, 'Another editor saved a newer revision. Reload this page before saving your changes.')
        if data.get('is_demo') and not settings.DEMO_MODE:
            self.add_error('is_demo', 'Demo editing requires DEMO_MODE=true.')
        for language in ['en', 'ne']:
            if published and not data.get(language + '_scheme_name'):
                self.add_error(language + '_scheme_name', 'A published scheme needs both English and Nepali names.')
        if published and not data.get('categories'):
            self.add_error('categories', 'Choose at least one category before publishing.')
        if data.get('min_age') is not None and data.get('max_age') is not None and data['min_age'] > data['max_age']:
            self.add_error('max_age', 'Maximum age must be at least the minimum age.')
        if data.get('amount_type') == 'no_amount' and data.get('amount_value') is not None:
            self.add_error('amount_value', 'Noncash benefits cannot have a cash amount.')
        if data.get('amount_value') is not None and data['amount_value'] < 0:
            self.add_error('amount_value', 'The amount cannot be negative.')
        for start, end in [('application_open_date', 'application_deadline'), ('scheme_start_date', 'scheme_expiry_date'), ('application_deadline_at', 'scheme_expiry_at')]:
            if data.get(start) and data.get(end) and data[start] > data[end]:
                self.add_error(end, 'The end must be on or after the start.')
        self._clean_coverage(data, published)
        self._clean_source(data, published)
        if not data.get('slug'):
            data['slug'] = (slugify(data.get('en_scheme_name', ''))[:150] or 'scheme') + '-' + uuid.uuid4().hex[:8]
        return data

    def _clean_coverage(self, data, published):
        data['coverage_rows'] = None
        if data.get('coverage_action') == 'keep':
            if published and (not self.revision or not self.revision.geography.exists()):
                self.add_error('coverage_action', 'Choose a geographic coverage before publishing.')
            return
        scope = data.get('scope_level')
        if not scope:
            data['coverage_rows'] = []
            if published:
                self.add_error('scope_level', 'Explicitly select geographic coverage before publishing.')
            return
        province, district, local = data.get('province'), data.get('district'), data.get('local_level')
        # Resolve ancestors from the most specific selected place, without guessing coverage.
        if local:
            if district and district.pk != local.district_id:
                self.add_error('local_level', 'This local level is outside the selected district.')
            district = local.district
        if district:
            if province and province.pk != district.province_id:
                self.add_error('district', 'This district is outside the selected province.')
            province = district.province
        depth = {'nationwide': 0, 'province_level': 1, 'district_level': 2, 'local_level': 3, 'ward_level': 4}[scope]
        values = {'scope_level': scope}
        for index, (name, obj) in enumerate([('province', province), ('district', district), ('local_level', local)]):
            if index < depth:
                if not obj:
                    self.add_error(name, 'Select this area for the chosen coverage level.')
                else:
                    values[name + '_id'] = obj.pk
        if depth == 4:
            ward = Ward.objects.filter(local_level=local, ward_number=data.get('ward_number')).first() if local and data.get('ward_number') else None
            if not ward:
                self.add_error('ward_number', 'Choose an existing ward of the selected local level.')
            else:
                values['ward_id'] = ward.pk
        data['coverage_rows'] = [values]

    def _clean_source(self, data, published):
        version = data.get('document_version')
        new_source = bool(data.get('source_url') or data.get('source_text') or data.get('source_title'))
        if version and new_source:
            self.add_error('document_version', 'Choose an existing document OR enter a new source, then clear the other option.')
        if new_source and (not data.get('source_url') or not data.get('source_text')):
            self.add_error('source_url', 'A new source requires both its URL and original text.')
        if data.get('source_url'):
            try:
                safe_url(data['source_url'])
            except ValidationError as exc:
                self.add_error('source_url', exc)
        text = (version.cleaned_text or version.raw_extracted_text) if version else data.get('source_text', '')
        for quote in data.get('evidence_quotes', []):
            if quote not in text:
                self.add_error('evidence_quotes', 'Every evidence quote must be an exact excerpt of the selected source text.')
                break
        if published and not data.get('is_demo'):
            if not version and not new_source:
                self.add_error('document_version', 'Select an archived source or enter a new source before publishing.')
            if not data.get('source_reviewed'):
                self.add_error('source_reviewed', 'Explicit source review is required before publication.')
            if not text.strip():
                self.add_error('source_text', 'The source must contain original text.')
            if not data.get('evidence_quotes'):
                self.add_error('evidence_quotes', 'Provide at least one exact source quote before publishing.')
            if version:
                document = version.document
                if document.is_demo:
                    self.add_error('document_version', 'A real scheme cannot cite a demo document.')
                if version.status in ['pending', 'processing', 'partial', 'failed', 'unsupported']:
                    self.add_error('document_version', 'This document extraction is incomplete. Review/reprocess it first.')
                try:
                    url = safe_url(document.source_page_url) or safe_url(document.direct_document_url)
                    if not url:
                        self.add_error('document_version', 'The source needs a specific document URL.')
                except ValidationError as exc:
                    self.add_error('document_version', exc)


def declare(name, field):
    SchemeForm.base_fields[name] = field
    SchemeForm.declared_fields[name] = field


for field in FACT_FIELDS:
    model_field = Revision._meta.get_field(field)
    options = {}
    if field == 'benefit_frequency':
        declare(field, forms.ChoiceField(required=False, choices=[('', 'Unspecified')] + [(value, value.replace('_', ' ').capitalize()) for value in ['one_time', 'daily', 'weekly', 'fortnightly', 'monthly', 'quarterly', 'half_yearly', 'annually', 'others']]))
        continue
    if model_field.get_internal_type() == 'DateField':
        options['widget'] = AdminDateWidget()
    elif model_field.get_internal_type() == 'DateTimeField':
        options['form_class'] = forms.SplitDateTimeField
        options['widget'] = AdminSplitDateTime()
    declare(field, model_field.formfield(**options))
for field, kind in TERM_FIELDS.items():
    declare(field, forms.ModelMultipleChoiceField(queryset=Term.objects.filter(kind=kind), required=False,
        widget=FilteredSelectMultiple(field.replace('_', ' ').capitalize(), False)))
for language in ['en', 'ne']:
    for field in TEXT_FIELDS:
        label = field.replace('_', ' ').capitalize()
        if field in LIST_FIELDS:
            form_field = LinesField(required=False, label=label)
        else:
            form_field = forms.CharField(required=False, label=label,
                widget=forms.TextInput(attrs={'size': 90}) if field == 'scheme_name' else forms.Textarea(attrs={'rows': 3, 'cols': 90}))
        declare(language + '_' + field, form_field)


@transaction.atomic
def save_revision(scheme, form, actor):
    Scheme.objects.select_for_update().get(pk=scheme.pk)
    data = form.cleaned_data
    old = form.revision
    number = (scheme.versions.aggregate(n=Max('version_number'))['n'] or 0) + 1
    facts = {field: data.get(field) for field in FACT_FIELDS}
    for field in FACT_FIELDS:
        if facts[field] == '' and Revision._meta.get_field(field).null:
            facts[field] = None
    revision = Revision(scheme=scheme, version_number=number, approved_by=actor if scheme.publication_status == 'published' else None, **facts)
    revision.full_clean(); revision.save()
    for field in TERM_FIELDS:
        getattr(revision, field).set(data[field])
    for language in ['en', 'ne']:
        Translation.objects.create(revision=revision, language=language,
            **{field: data.get(language + '_' + field, [] if field in LIST_FIELDS else '') for field in TEXT_FIELDS})
    rows = data.get('coverage_rows')
    if rows is None or data.get('coverage_action') == 'add':
        existing = list(old.geography.values('scope_level', 'province_id', 'district_id', 'local_level_id', 'ward_id')) if old else []
        rows = existing + (rows or [])
    seen = set()
    for values in rows:
        signature = tuple(values.get(key) for key in ['scope_level', 'province_id', 'district_id', 'local_level_id', 'ward_id'])
        if signature in seen:
            continue
        seen.add(signature)
        coverage = Coverage(revision=revision, **values); coverage.full_clean(); coverage.save()
    version = data.get('document_version')
    if data.get('source_url') and data.get('source_text'):
        document = SourceDocument.objects.create(document_title=data.get('source_title') or data.get('en_scheme_name') or 'Reviewed source',
            source_page_url=data['source_url'], reviewed=data['source_reviewed'], source_status='unknown', is_demo=scheme.is_demo)
        text = data['source_text']
        version = DocumentVersion.objects.create(document=document, raw_extracted_text=text, cleaned_text=text,
            content_hash=hashlib.sha256(text.encode()).hexdigest(), text_sha256=hashlib.sha256(text.encode()).hexdigest(),
            status='legacy', reason='staff_entry')
    if version:
        if data['source_reviewed']:
            SourceDocument.objects.filter(pk=version.document_id).update(reviewed=True)
        relation = SchemeSource.objects.create(revision=revision, document_version=version, is_primary_source=True,
            relationship_type=data['source_relationship_type'])
        text = version.cleaned_text or version.raw_extracted_text
        for quote in data['evidence_quotes']:
            start = text.index(quote)
            previous = form.primary_source.evidence.filter(evidence_text=quote).first() if form.primary_source and form.primary_source.document_version_id == version.pk else None
            Evidence.objects.create(source=relation, field_name=previous.field_name if previous else '', evidence_text=quote, character_start=start, character_end=start + len(quote))
    if old:
        for source in old.sources.filter(is_primary_source=False):
            if version and source.document_version_id == version.pk and source.relationship_type == data['source_relationship_type']:
                continue
            relation = SchemeSource.objects.create(revision=revision, document_version=source.document_version,
                relationship_type=source.relationship_type, is_primary_source=False)
            for evidence in source.evidence.all():
                Evidence.objects.create(source=relation, field_name=evidence.field_name, evidence_text=evidence.evidence_text,
                    character_start=evidence.character_start, character_end=evidence.character_end)
    scheme.versions.filter(is_current=True).update(is_current=False)
    revision.is_current = True; revision.save(update_fields=['is_current'])


@admin.register(Scheme)
class SchemeAdmin(RetainedDeleteAdmin):
    form = SchemeForm
    list_display = ['title', 'publication_status', 'is_demo', 'current_version', 'updated_at']
    search_fields = ['slug', 'versions__translations__scheme_name']
    list_filter = ['publication_status', 'is_demo']
    readonly_fields = ['revision_history']
    fieldsets = [
        ('Publication', {'description': 'Every save creates a new revision. Publish only after checking both languages and the source.',
                         'fields': ['slug', 'publication_status', 'is_demo', 'editor_version']}),
        ('English', {'fields': ['en_' + field for field in TEXT_FIELDS[:8]]}),
        ('नेपाली', {'fields': ['ne_' + field for field in TEXT_FIELDS[:8]]}),
        ('Categories and eligibility', {'fields': ['categories', 'occupations', 'target_groups', 'min_age', 'max_age']}),
        ('Benefit and issuing authority', {'fields': ['authority', 'amount_type', 'amount_value', 'currency', 'benefit_frequency', 'frequency']}),
        ('Dates', {'description': 'Normalized dates are AD. Keep the source’s exact BS/AD wording in Original date wording below.',
                   'fields': FACT_FIELDS[8:]}),
        ('Geographic coverage', {'fields': ['coverage_action', 'scope_level', 'province', 'district', 'local_level', 'ward_number']}),
        ('Source and evidence', {'fields': ['document_version', 'source_url', 'source_title', 'source_text', 'source_relationship_type', 'source_reviewed', 'evidence_quotes']}),
        ('Original date wording', {'classes': ['collapse'], 'fields': [language + '_' + field for language in ['en', 'ne'] for field in TEXT_FIELDS[8:]]}),
        ('History', {'fields': ['revision_history']}),
    ]

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('versions__translations')

    def title(self, obj):
        revision = next((r for r in obj.versions.all() if r.is_current), None)
        translation = next((t for t in revision.translations.all() if t.language == 'en'), None) if revision else None
        return translation.scheme_name if translation and translation.scheme_name else obj.slug

    def current_version(self, obj):
        return next((r.version_number for r in obj.versions.all() if r.is_current), None)

    def revision_history(self, obj):
        if not obj or obj._state.adding:
            return 'History appears after the first save.'
        return format_html('<a href="{}?scheme__id__exact={}">View saved revisions and evidence</a>', reverse('admin:core_revision_changelist'), obj.pk)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        save_revision(form.instance, form, request.user)

    @transaction.atomic
    def remove_from_use(self, obj):
        Scheme.objects.select_for_update().filter(pk=obj.pk).update(publication_status='archived', deleted_at=timezone.now(), updated_at=timezone.now())
