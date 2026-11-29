"""Bounded multipart intake and storage for uploaded source media."""

from pathlib import Path

from django.conf import settings
from django.core.files.move import file_move_safe
from django.http import JsonResponse

from .exports import job_directory
from .models import InstallationSettings, Job
from .music import UPLOAD_LIMIT as MUSIC_UPLOAD_LIMIT
from .music_covers import COVER_LIMIT


VIDEO_EXTENSIONS = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".mpg", ".mpeg", ".ts", ".mts", ".m2ts")
MIB = 1024 ** 2


def upload_limit():
    return (InstallationSettings.objects.filter(pk=1).values_list("max_upload_bytes", flat=True).first()
            or settings.STUDIO_MAX_UPLOAD_BYTES)


class UploadLimitMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        cover = path.startswith("/api/music/") and path.endswith("/cover/") and request.content_type == "multipart/form-data"
        if request.method == "POST" and (path in {"/api/jobs/upload/", "/api/music/upload/"} or cover):
            music = path == "/api/music/upload/"
            request.studio_upload_limit = COVER_LIMIT if cover else MUSIC_UPLOAD_LIMIT if music else upload_limit()
            value = request.META.get("CONTENT_LENGTH", "")
            if not value or not value.isascii() or not value.isdecimal() or len(value) > 20:
                return JsonResponse({"error": "Send the upload with a known file size."}, status=411)
            if int(value) > request.studio_upload_limit + 64 * 1024:
                if cover:
                    return JsonResponse({"error": "Choose a cover image up to 5 MB."}, status=413)
                message = "Choose an audio file up to 100 MB." if music else "This video exceeds the installation upload limit."
                return JsonResponse({"error": message}, status=413)
        return self.get_response(request)


def uploaded_source(job_id):
    return job_directory(job_id) / "input" / "source"


def stored_source(path):
    """Check a regular source file inside render-owned storage."""
    try:
        return (not path.is_symlink() and not any(parent.is_symlink() for parent in path.parents[:3])
                and path.is_file() and path.stat().st_size > 0)
    except OSError:
        return False


def source_available(job):
    if job.status == Job.Status.DELETING:
        return False
    return stored_source(uploaded_source(job.id)) if job.source_name else bool(job.source_url)


def store_upload(job_id, video):
    source = uploaded_source(job_id)
    source.parent.mkdir(parents=True, exist_ok=False)
    try:
        if hasattr(video, "temporary_file_path"):
            file_move_safe(video.temporary_file_path(), source)
        else:
            with source.open("xb") as handle:
                for chunk in video.chunks():
                    handle.write(chunk)
    except Exception:
        source.unlink(missing_ok=True)
        source.parent.rmdir()
        raise
    return source
