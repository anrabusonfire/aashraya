from django.contrib.admin.views.decorators import staff_member_required
from django.http import FileResponse,HttpResponseForbidden
from django.shortcuts import get_object_or_404
from .models import Blob
from .archive import blob_path

@staff_member_required
def archive_download(request,sha256):
    if not request.user.has_perm('scraper.view_blob'):return HttpResponseForbidden()
    blob=get_object_or_404(Blob,pk=sha256)
    response=FileResponse(blob_path(blob).open('rb'),as_attachment=True,filename=blob.sha256+'.original',content_type='application/octet-stream')
    response['X-Content-Type-Options']='nosniff'
    response['Cache-Control']='private, no-store'
    return response
