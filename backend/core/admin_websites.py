"""One staff form for website identity, crawler settings and its main listing."""
from urllib.parse import urlsplit
import json
from django import forms
from django.contrib import admin
from django.db import transaction
from django.utils import timezone
from django.http import JsonResponse, HttpResponseForbidden, HttpResponseRedirect
from django.urls import path, reverse
from django.utils.html import format_html
from django.contrib import messages
from .models import SourceWebsite
from scraper.models import SourceConfig, Listing, WebsiteSetup, Job
from scraper.adapters import SELECTOR_KEYS, validate_selectors
from scraper.fetcher import canonical_url
from scraper.errors import ScraperError
from scraper.registry import VERIFIED_SELECTORS
from scraper.onboarding import start_setup
from scraper.services import runtime_summary


class RetainedDeleteAdmin(admin.ModelAdmin):
    """Remove from active use without erasing source evidence or revision history."""
    delete_confirmation_template = 'admin/retained_delete_confirmation.html'
    delete_selected_confirmation_template = 'admin/retained_delete_selected_confirmation.html'

    def get_queryset(self, request):
        return super().get_queryset(request).filter(deleted_at__isnull=True)

    def get_object(self, request, object_id, from_field=None):
        obj = super().get_object(request, object_id, from_field)
        if obj is not None and request.method == 'POST':
            obj = self.model.objects.select_for_update().get(pk=obj.pk)
        return obj

    def get_deleted_objects(self, objs, request):
        objects = list(objs)
        return ([str(obj) for obj in objects], {str(self.opts.verbose_name_plural): len(objects)}, set(), [])

    def delete_model(self, request, obj):
        self.remove_from_use(obj)

    @transaction.atomic
    def delete_queryset(self, request, queryset):
        for obj in queryset.select_for_update():
            self.remove_from_use(obj)


class WebsiteForm(forms.ModelForm):
    source_key = forms.SlugField(label='Crawler identifier', max_length=50,
                                 help_text='A unique short name, for example my-municipality.')
    listing_url = forms.URLField(label='Main notice listing URL', max_length=2000)
    adapter = forms.ChoiceField(choices=[('', 'Configure later')] + SourceConfig._meta.get_field('adapter').choices,
                               required=False, help_text='Choose the portal layout. Existing MoFAGA presets fill blank selectors.')
    enabled = forms.BooleanField(required=False, label='Enable crawling')
    status = forms.ChoiceField(choices=SourceConfig._meta.get_field('status').choices, initial='needs_verification')
    policy_reviewed = forms.BooleanField(required=False, label='I reviewed the site’s crawling policy')
    policy_notes = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}))
    verified_at = forms.DateTimeField(required=False, label='Verification date/time',
                                     help_text='Required before enabling. Example: 2026-12-25 15:00:00.')
    request_delay = forms.IntegerField(min_value=3, initial=3, label='Seconds between requests')
    attachment_locations = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}),
        help_text='One approved HTTPS directory per line, for example https://cdn.example.gov.np/media/pdf/. Leave blank if files use the website domain.')

    class Meta:
        model = SourceWebsite
        fields = ['website_name', 'base_url', 'authority']
        help_texts = {'base_url': 'The website’s HTTPS root, for example https://example.gov.np/.'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.source = SourceConfig.objects.filter(website=self.instance).first() if self.instance.pk else None
        self.listing = None
        if self.source:
            self.listing = self.source.listings.filter(key='news_notice').first() or self.source.listings.order_by('pk').first()
            for field in ['adapter', 'enabled', 'status', 'policy_reviewed', 'policy_notes', 'verified_at', 'request_delay']:
                self.initial[field] = getattr(self.source, field)
            self.initial['source_key'] = self.source.key
            self.initial['attachment_locations'] = '\n'.join('https://' + s['host'] + s['path_prefix'] for s in self.source.asset_scopes)
            for key in SELECTOR_KEYS:
                self.initial['selector_' + key] = self.source.selectors.get(key, '')
        if self.listing:
            self.initial['listing_url'] = self.listing.url

    def clean_base_url(self):
        try:
            url = canonical_url(self.cleaned_data['base_url'])
        except ScraperError as exc:
            raise forms.ValidationError(str(exc))
        parts = urlsplit(url)
        if parts.path != '/' or parts.query:
            raise forms.ValidationError('Use the website root here. Put the notice page in Main notice listing URL.')
        if self.instance.pk and self.instance.base_url != url and self.source and self.source.website.sourcedocument_set.exists():
            raise forms.ValidationError('This website already has document history. Add a new website for a different domain.')
        if SourceWebsite.objects.filter(base_url=url, deleted_at__isnull=True).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('This website is already registered. Edit the existing entry.')
        return url

    def clean_source_key(self):
        value = self.cleaned_data['source_key']
        existing = SourceConfig.objects.filter(key=value)
        if self.source:
            existing = existing.exclude(pk=self.source.pk)
            if value != self.source.key and self.source.website.sourcedocument_set.exists():
                raise forms.ValidationError('The crawler identifier cannot change after documents have been collected.')
        if existing.exists():
            raise forms.ValidationError('This crawler identifier is already used, including retained deleted sources.')
        return value

    def clean(self):
        data = super().clean()
        if self.source and self.source.setups.filter(state__in=['queued','discovering','verifying']).exists():
            self.add_error(None,'Automatic setup is in progress. Wait for it to finish, or pause it before manual repair.')
        base = data.get('base_url')
        if not base:
            return data
        try:
            listing = canonical_url(data.get('listing_url', ''))
            if urlsplit(listing).hostname != urlsplit(base).hostname:
                self.add_error('listing_url', 'The listing must belong to this website’s exact domain.')
        except ScraperError as exc:
            self.add_error('listing_url', str(exc))
        selectors = {key: data['selector_' + key] for key in SELECTOR_KEYS if data.get('selector_' + key)}
        preset = {'mofaga_cards': 'kapilvastu', 'mofaga_table': 'banganga'}.get(data.get('adapter'))
        if preset:
            selectors = {**VERIFIED_SELECTORS[preset], **selectors}
        try:
            validate_selectors(selectors)
        except forms.ValidationError as exc:
            self.add_error(None, exc)
        scopes = []
        for line in data.get('attachment_locations', '').splitlines():
            if not line.strip():
                continue
            try:
                location = canonical_url(line.strip())
                parts = urlsplit(location)
                if parts.query or parts.path == '/' or not parts.path.endswith('/') or '%' in parts.path or any(x in ('.', '..') for x in parts.path.split('/')):
                    raise forms.ValidationError('Attachment locations must be narrow directories ending in /, without queries or encoded paths.')
                scopes.append({'host': parts.hostname, 'path_prefix': parts.path})
            except (ScraperError, forms.ValidationError) as exc:
                self.add_error('attachment_locations', str(exc))
        if data.get('enabled'):
            if data.get('status') != 'verified' or not data.get('policy_reviewed') or not data.get('verified_at') or not data.get('policy_notes', '').strip():
                self.add_error('enabled', 'Record verified status, verification time and policy review notes before enabling.')
            if not data.get('adapter') or not all(selectors.get(k) for k in ['listing_container', 'item', 'title', 'detail_container']):
                self.add_error('enabled', 'Configure an adapter and the required listing/item/title/detail selectors first.')
            if data.get('verified_at') and data['verified_at'] > timezone.now():
                self.add_error('verified_at', 'Verification cannot be in the future.')
        data['resolved_selectors'] = selectors
        data['resolved_scopes'] = scopes
        return data

    def save_crawler(self, website):
        data = self.cleaned_data
        values = {key: data[key] for key in ['adapter', 'enabled', 'status', 'policy_reviewed', 'policy_notes', 'verified_at', 'request_delay']}
        values.update(key=data['source_key'], allowed_hosts=[urlsplit(website.base_url).hostname],
                      selectors=data['resolved_selectors'], asset_scopes=data['resolved_scopes'])
        source, _ = SourceConfig.objects.update_or_create(website=website, defaults=values)
        if self.listing:
            listing = Listing.objects.select_for_update().get(pk=self.listing.pk)
            if listing.url != data['listing_url']:
                listing.url = data['listing_url']
                listing.backfill_url = ''; listing.backfill_complete = False; listing.checkpoint = {}
            listing.enabled = True
            listing.adapter = data['adapter']; listing.selectors = data['resolved_selectors']
            listing.save()
        else:
            Listing.objects.create(source=source, key='news_notice', url=data['listing_url'])


for selector in sorted(SELECTOR_KEYS):
    selector_field = forms.CharField(required=False, max_length=300,
        label=selector.replace('_', ' ').capitalize() + ' selector', help_text='CSS selector; leave blank to use the selected MoFAGA preset.')
    WebsiteForm.base_fields['selector_' + selector] = selector_field
    WebsiteForm.declared_fields['selector_' + selector] = selector_field


class URLWebsiteForm(forms.ModelForm):
    base_url = forms.URLField(label='Website URL', max_length=2000, assume_scheme='https',
        help_text='Enter the website homepage or a publication section. Everything else is detected in the background.')

    class Meta:
        model = SourceWebsite
        fields = ['base_url']

    def clean_base_url(self):
        try:
            self.input_url = canonical_url(self.cleaned_data['base_url'])
        except (ScraperError, ValueError) as exc:
            raise forms.ValidationError(str(exc))
        root = 'https://' + urlsplit(self.input_url).hostname + '/'
        if len(root) > 200:
            raise forms.ValidationError('The website domain exceeds the supported length.')
        if SourceWebsite.objects.filter(base_url=root, deleted_at__isnull=True).exists():
            raise forms.ValidationError('This website is already registered. Open it and choose Retry automatic setup if needed.')
        return root


class WebsiteOverviewForm(forms.ModelForm):
    setup_token = forms.CharField(required=False,widget=forms.HiddenInput)
    enabled = forms.BooleanField(required=False, label='Crawling enabled',
        help_text='Automatic setup enables this after checks pass. Uncheck to pause an active source.')
    retry_setup = forms.BooleanField(required=False, label='Retry automatic setup')
    confirm_access = forms.BooleanField(required=False, label='I have confirmed that automated access is permitted')
    access_note = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 3}),
        help_text='When setup requests access clarification, record the policy or permission you checked. Saving queues verification again; robots exclusions are still respected.')

    class Meta:
        model = SourceWebsite
        fields = ['website_name', 'base_url', 'authority']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.source = SourceConfig.objects.filter(website=self.instance).first() if self.instance.pk else None
        self.initial['enabled'] = bool(self.source and self.source.enabled)
        current = self.source.setups.first() if self.source else None
        self.current_token = f'{current.pk}:{current.state}:{self.source.enabled}' if current else f'none:{self.source.enabled if self.source else False}'
        self.initial['setup_token'] = self.current_token
        self.fields['base_url'].disabled = True

    def clean(self):
        data = super().clean()
        if data.get('setup_token') != self.current_token:
            self.add_error(None,'Setup or crawling state changed while this page was open. Reload before saving.')
        if data.get('confirm_access') and not data.get('access_note', '').strip():
            self.add_error('access_note', 'Record the basis of your access confirmation.')
        if data.get('enabled') and not data.get('retry_setup') and not data.get('confirm_access'):
            if not self.source or self.source.status != 'verified' or not self.source.policy_reviewed:
                self.add_error('enabled', 'Setup has not passed yet. Resolve its reported issue or confirm access when requested.')
        return data


@admin.register(SourceWebsite)
class WebsiteAdmin(RetainedDeleteAdmin):
    form = WebsiteForm
    list_display = ['website_name', 'base_url', 'crawler_state', 'crawler_enabled', 'last_crawl']
    search_fields = ['website_name', 'base_url', 'scraper_config__key']
    list_filter = ['scraper_config__enabled', 'scraper_config__status']
    change_form_template = 'admin/core/sourcewebsite/change_form.html'
    actions = ['retry_automatic_setup', 'pause_crawling']
    fieldsets = [
        ('Website', {'fields': ['website_name', 'base_url', 'authority', 'source_key', 'listing_url']}),
        ('Crawling', {'fields': ['adapter', 'enabled', 'request_delay']}),
        ('Verification', {'description': 'Inspect the real pages and policy before activation. Saving does not start a worker.',
                          'fields': ['status', 'policy_reviewed', 'policy_notes', 'verified_at']}),
        ('Attachment locations', {'fields': ['attachment_locations']}),
        ('Page selectors', {'classes': ['collapse'], 'fields': ['selector_' + key for key in sorted(SELECTOR_KEYS)]}),
    ]

    class Media:
        js = ['admin/website_setup.js']
        css = {'all': ['admin/website_setup.css']}

    def get_form(self, request, obj=None, **kwargs):
        kwargs['form'] = URLWebsiteForm if obj is None else WebsiteForm if request.GET.get('advanced') == '1' else WebsiteOverviewForm
        return super().get_form(request, obj, **kwargs)

    def get_fieldsets(self, request, obj=None):
        if obj is None:
            return [(None, {'fields': ['base_url']})]
        if request.GET.get('advanced') == '1':
            return self.fieldsets
        return [
            ('Website', {'fields': ['website_name', 'base_url', 'authority']}),
            ('Automatic setup', {'fields': ['setup_summary', 'runtime_status', 'setup_token', 'enabled', 'retry_setup']}),
            ('Access clarification', {'description': 'Use this only if setup asks you to clarify access permissions.',
                                      'fields': ['confirm_access', 'access_note']}),
            ('Inspection details', {'classes': ['collapse'], 'fields': ['setup_details']}),
        ]

    def get_readonly_fields(self, request, obj=None):
        return ['setup_summary', 'runtime_status', 'setup_details'] if obj else []

    def get_urls(self):
        return [path('<path:object_id>/setup-status/', self.admin_site.admin_view(self.setup_status), name='core_sourcewebsite_setup_status')] + super().get_urls()

    def setup_status(self, request, object_id):
        obj = self.get_object(request, object_id)
        if obj is None or not self.has_view_permission(request, obj):
            return HttpResponseForbidden()
        return JsonResponse(self.status_data(obj))

    def latest_setup(self, obj):
        return next(iter(obj.scraper_config.setups.all()), None) if hasattr(obj, 'scraper_config') else None

    def status_data(self, obj):
        setup = self.latest_setup(obj)
        paused = bool(setup and setup.state == 'active' and not obj.scraper_config.enabled)
        return {'state': 'paused' if paused else setup.state if setup else 'not_started', 'stage': 'Crawling is paused by the administrator.' if paused else setup.stage if setup else 'Automatic setup has not been run for this website.',
                'cms': setup.cms if setup else '', 'report': setup.report if setup else {}, 'runtime': runtime_summary()}

    @admin.display(description='Setup progress')
    def setup_summary(self, obj):
        data = self.status_data(obj)
        url = reverse('admin:core_sourcewebsite_setup_status', args=[obj.pk])
        return format_html('<div id="website-setup" data-status-url="{}" data-state="{}"><strong class="setup-state">{}</strong><p class="setup-stage">{}</p><div class="setup-sections"></div><p><a href="?advanced=1">Advanced settings / manual repair</a></p></div>',
            url, data['state'], data['state'].replace('_', ' ').capitalize(), data['stage'])

    @admin.display(description='Background services')
    def runtime_status(self, obj):
        return runtime_summary()

    @admin.display(description='Checks, detected sections and sample extraction')
    def setup_details(self, obj):
        return format_html('<pre id="website-setup-details">{}</pre>', json.dumps(self.status_data(obj)['report'], ensure_ascii=False, indent=2))

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('scraper_config').prefetch_related('scraper_config__listings', 'scraper_config__setups')

    def crawler_state(self, obj):
        setup = self.latest_setup(obj)
        if setup and setup.state=='active' and not obj.scraper_config.enabled:return 'Paused'
        if setup:return setup.state.replace('_', ' ').capitalize()
        return obj.scraper_config.status if hasattr(obj, 'scraper_config') else 'Not configured'

    @admin.display(boolean=True)
    def crawler_enabled(self, obj):
        return hasattr(obj, 'scraper_config') and obj.scraper_config.enabled

    def last_crawl(self, obj):
        dates = [listing.last_success for listing in obj.scraper_config.listings.all() if listing.last_success] if hasattr(obj, 'scraper_config') else []
        return max(dates) if dates else None

    def save_model(self, request, obj, form, change):
        if not change:
            obj.website_name = urlsplit(obj.base_url).hostname
        super().save_model(request, obj, form, change)
        if not change:
            start_setup(obj, form.input_url, request.user)
        elif isinstance(form, WebsiteForm):
            form.save_crawler(obj)
            source = SourceConfig.objects.get(website=obj)
            if source.enabled:
                current = source.setups.first()
                if current:
                    current.state='active';current.stage='Enabled after administrator manual configuration';current.save(update_fields=['state','stage'])
            self.log_change(request,obj,'Advanced scraper configuration saved.')
        else:
            if form.cleaned_data['retry_setup'] or form.cleaned_data['confirm_access']:
                previous = self.latest_setup(obj)
                start_setup(obj, previous.input_url if previous else obj.base_url, request.user,
                            form.cleaned_data['access_note'] if form.cleaned_data['confirm_access'] else '')
                self.message_user(request, 'Automatic setup queued. This page reports progress.', messages.INFO)
                self.log_change(request,obj,'Automatic setup requested; access confirmation recorded.' if form.cleaned_data['confirm_access'] else 'Automatic setup requested.')
            elif form.source:
                form.source.enabled = form.cleaned_data['enabled']; form.source.save(update_fields=['enabled'])

    def response_add(self, request, obj, post_url_continue=None):
        self.message_user(request, 'Website added. Discovery and verification are running in the background.', messages.SUCCESS)
        return HttpResponseRedirect(reverse('admin:core_sourcewebsite_change', args=[obj.pk]))

    @admin.action(description='Retry automatic discovery and verification')
    def retry_automatic_setup(self, request, queryset):
        for website in queryset:
            previous = self.latest_setup(website)
            start_setup(website, previous.input_url if previous else website.base_url, request.user)
            self.log_change(request, website, 'Automatic website setup requested.')
        self.message_user(request, 'Website setup jobs queued.', messages.INFO)

    @admin.action(description='Pause crawling for selected websites')
    def pause_crawling(self, request, queryset):
        for website in queryset:
            SourceConfig.objects.filter(website=website).update(enabled=False)
            SourceConfig.objects.filter(website=website).exclude(status='verified').update(status='disabled')
            WebsiteSetup.objects.filter(source__website=website,state__in=['queued','discovering','verifying']).update(state='disabled',stage='Paused by administrator',completed_at=timezone.now())
            Job.objects.filter(source__website=website,kind='onboard_website',status__in=['queued','running','retry']).update(status='cancelled',lease_token=None,lease_until=None)
            self.log_change(request, website, 'Crawling paused.')

    @transaction.atomic
    def remove_from_use(self, obj):
        website = SourceWebsite.objects.select_for_update().get(pk=obj.pk)
        website.deleted_at = timezone.now(); website.save(update_fields=['deleted_at'])
        SourceConfig.objects.filter(website=website).update(enabled=False, status='disabled')
        Listing.objects.filter(source__website=website).update(enabled=False)
        WebsiteSetup.objects.filter(source__website=website,state__in=['queued','discovering','verifying']).update(state='disabled',stage='Website deleted',completed_at=timezone.now())
        Job.objects.filter(source__website=website,kind='onboard_website',status__in=['queued','running','retry']).update(status='cancelled',lease_token=None,lease_until=None)
