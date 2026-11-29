"""Manage a workspace's uploaded soundtrack files."""

from pathlib import Path

from django import forms
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.http import content_disposition_header
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST, require_safe
from filelock import Timeout

from .exports import publication_filename
from .models import MusicTrack
from .music import EXTENSIONS, UPLOAD_LIMIT, MusicError, MusicTrackForm, MusicUploadForm, store_track, track_file, track_lock
from .music_covers import COVER_LIMIT, CoverError, cover_fields, normalize_cover, youtube_cover
from .views import ensure_owner, form_data, range_response


class FavoriteForm(forms.Form):
    favorite = forms.TypedChoiceField(
        choices=[("True", "Favorite"), ("False", "Unstarred")], coerce=lambda value: value == "True",
    )


class CoverFileForm(forms.Form):
    cover = forms.FileField(max_length=255)


class CoverActionForm(forms.Form):
    action = forms.ChoiceField(choices=[("remove", "Remove"), ("youtube", "YouTube thumbnail")])


def cover_url(track_id, revision):
    return reverse("music_cover", args=[track_id]) + f"?v={revision}" if revision else None


def serialize(track):
    return {"id": str(track.pk), "title": track.title, "artist": track.artist, "credit": track.credit,
            "source_url": track.source_url, "duration": track.duration, "bytes": track.bytes, "created_at": track.created_at,
            "audio_url": reverse("music_audio", args=[track.pk]), "is_favorite": track.is_favorite,
            "thumbnail_url": cover_url(track.pk, track.cover_revision)}


def owned_track(request, track_id, *, include_cover=False):
    owner = request.session.get("studio_owner")
    if not owner:
        raise Http404
    tracks = MusicTrack.objects.all() if include_cover else MusicTrack.objects.defer("cover_image")
    return get_object_or_404(tracks, pk=track_id, owner=owner)


@require_GET
@never_cache
def library(request):
    owner = request.session.get("studio_owner")
    tracks = MusicTrack.objects.defer("cover_image").filter(owner=owner) if owner else MusicTrack.objects.none()
    return JsonResponse({"tracks": [serialize(track) for track in tracks],
                         "upload": {"max_bytes": UPLOAD_LIMIT, "extensions": EXTENSIONS},
                         "cover": {"max_bytes": COVER_LIMIT}})


@require_POST
@never_cache
def upload(request):
    if request.content_type != "multipart/form-data":
        return JsonResponse({"error": "Send the track as a multipart upload."}, status=415)
    form = MusicUploadForm(request.POST, request.FILES)
    if not form.is_valid():
        return JsonResponse({"fields": form.errors.get_json_data()}, status=400)
    data = form.cleaned_data
    audio = data.pop("audio")
    data["title"] = data["title"] or Path(audio.name).stem[:120] or "Untitled track"
    track = MusicTrack(owner=ensure_owner(request), **data)
    try:
        store_track(track, audio)
    except ValueError as exc:
        message = str(exc) if isinstance(exc, MusicError) else "Cutframe could not read the audio duration."
        return JsonResponse({"fields": {"audio": [{"message": message}]}}, status=422)
    except OSError:
        return JsonResponse({"error": "Cutframe could not store the audio. Check available disk space."}, status=507)
    return JsonResponse(serialize(track), status=201)


@require_POST
@never_cache
def edit(request, track_id):
    owned_track(request, track_id)
    try:
        with track_lock(track_id):
            track = owned_track(request, track_id)
            data, error = form_data(request, MusicTrackForm)
            if error is not None:
                return error
            for key, value in data.items():
                setattr(track, key, value)
            track.save(update_fields=list(data))
    except Timeout:
        return JsonResponse({"error": "This track is busy. Try again in a moment."}, status=409)
    return JsonResponse(serialize(track))


@require_POST
@never_cache
def delete(request, track_id):
    owned_track(request, track_id)
    try:
        with track_lock(track_id):
            track = owned_track(request, track_id)
            track_file(track.pk).unlink(missing_ok=True)
            track.delete()
    except (OSError, Timeout):
        return JsonResponse({"error": "Cutframe could not remove this track. Close its preview and try again."}, status=409)
    return JsonResponse({"deleted": True})


@require_POST
@never_cache
def favorite(request, track_id):
    track = owned_track(request, track_id)
    data, error = form_data(request, FavoriteForm)
    if error is not None:
        return error
    if not MusicTrack.objects.filter(pk=track.pk, owner=track.owner).update(is_favorite=data["favorite"]):
        raise Http404
    return JsonResponse({"id": str(track.pk), "is_favorite": data["favorite"]})


@require_http_methods(["GET", "HEAD", "POST"])
@never_cache
def cover(request, track_id):
    if request.method in {"GET", "HEAD"}:
        track = owned_track(request, track_id, include_cover=True)
        if not track.cover_image:
            raise Http404
        return HttpResponse(bytes(track.cover_image), content_type="image/jpeg")

    track = owned_track(request, track_id)
    try:
        if request.content_type == "multipart/form-data":
            form = CoverFileForm(request.POST, request.FILES)
            if not form.is_valid():
                return JsonResponse({"fields": form.errors.get_json_data()}, status=400)
            content = normalize_cover(form.cleaned_data["cover"].read(COVER_LIMIT + 1))
        else:
            data, error = form_data(request, CoverActionForm)
            if error is not None:
                return error
            content = youtube_cover(track.source_url) if data["action"] == "youtube" else None
    except CoverError as exc:
        return JsonResponse({"error": str(exc)}, status=422)

    fields = cover_fields(content)
    if not MusicTrack.objects.filter(pk=track.pk, owner=track.owner).update(**fields):
        raise Http404
    return JsonResponse({"id": str(track.pk), "thumbnail_url": cover_url(track.pk, fields["cover_revision"])})


@require_safe
@never_cache
def audio(request, track_id):
    track = owned_track(request, track_id)
    try:
        path = track_file(track.pk)
        if path.is_symlink():
            raise FileNotFoundError
        response = range_response(request, path, content_type="audio/mp4")
    except FileNotFoundError as exc:
        raise Http404 from exc
    if request.GET.get("download") == "1":
        response["Content-Disposition"] = content_disposition_header(True, publication_filename(track.title) + ".m4a")
    return response
