from django.db import migrations


def remove_demo_data(apps,schema_editor):
    Scheme=apps.get_model('core','Scheme')
    Revision=apps.get_model('core','Revision')
    SourceDocument=apps.get_model('core','SourceDocument')
    DocumentVersion=apps.get_model('core','DocumentVersion')
    SchemeSource=apps.get_model('core','SchemeSource')
    Authority=apps.get_model('core','Authority')
    User=apps.get_model('core','User')
    Profile=apps.get_model('core','Profile')
    Bookmark=apps.get_model('core','Bookmark')
    if SchemeSource.objects.filter(revision__scheme__is_demo=False,document_version__document__is_demo=True).exists():
        raise RuntimeError('A real scheme references a demo document. Resolve that source before removing demo data.')
    Revision.objects.filter(scheme__is_demo=True).delete()
    Scheme.objects.filter(is_demo=True).delete()
    DocumentVersion.objects.filter(document__is_demo=True).delete()
    SourceDocument.objects.filter(is_demo=True).delete()
    names=['Sample federal programme office','Sample provincial programme office','Sample local programme office']
    for authority in Authority.objects.filter(name_en__in=names):
        if not authority.revision_set.exists() and not authority.sourcewebsite_set.exists() and not authority.authority_set.exists():
            authority.delete()
    for user in User.objects.filter(email='fixture-reviewer@example.invalid',is_active=False):
        if user.password.startswith('!') and not user.revision_set.exists() and not Profile.objects.filter(user=user).exists() and not Bookmark.objects.filter(user=user).exists():
            user.delete()


class Migration(migrations.Migration):
    dependencies=[('core','0004_allow_unapproved_draft_revisions'),('scraper','0004_local_qwen_scheme_extraction')]
    operations=[migrations.RunPython(remove_demo_data,migrations.RunPython.noop)]
