from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import *

@admin.register(User)
class AccountAdmin(UserAdmin):
    ordering=['email']; list_display=['email','full_name','is_staff','is_active']
    fieldsets=((None,{'fields':('email','full_name','password','preferred_language')}),('Permissions',{'fields':('is_active','is_staff','is_superuser','groups','user_permissions')}))
    add_fieldsets=((None,{'classes':('wide',),'fields':('email','full_name','password1','password2')}),)
    search_fields=['email','full_name']

class ImmutableAdmin(admin.ModelAdmin):
    def has_add_permission(self,request): return False
    def has_change_permission(self,request,obj=None): return False
    def has_delete_permission(self,request,obj=None): return False

@admin.register(Revision)
class RevisionHistoryAdmin(ImmutableAdmin):
    list_display=['scheme','version_number','is_current','approved_by','created_at']
    list_filter=['is_current']
    search_fields=['scheme__slug','translations__scheme_name']
    ordering=['-created_at']

for model in [Term,Province,District,LocalLevel,Ward,Translation,Coverage,SourceDocument,DocumentVersion,SchemeSource,Evidence]:
    admin.site.register(model,ImmutableAdmin)
admin.site.register(Authority)
from . import admin_websites, admin_schemes

admin.site.site_header='Aashraya administration'
admin.site.site_title='Aashraya admin'
admin.site.index_title='Manage websites and schemes'
admin.site.index_template='admin/aashraya_index.html'
