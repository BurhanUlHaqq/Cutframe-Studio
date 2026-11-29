"""Prepare public YouTube audio for the workspace music library."""

import subprocess

from studio.models import MusicTrack
from studio.music import MAX_DURATION, UPLOAD_LIMIT, MusicError, audio_duration, track_file
from studio.music_covers import CoverError, cover_fields, youtube_cover


SIZE_MESSAGE = "This audio exceeds the Music Library limit of 100 MB."
DURATION_MESSAGE = "This track exceeds the Music Library limit of 60 minutes."


def saved_track(job):
    return MusicTrack.objects.defer("cover_image").filter(owner=job.owner, source_url=job.source_url).first()


def reusable_track(track):
    if track is None:
        return False
    asset = track_file(track.pk)
    return not asset.is_symlink() and asset.is_file() and asset.stat().st_size == track.bytes


def describe_track(job, path, info, existing):
    size = path.stat().st_size
    if size > UPLOAD_LIMIT:
        raise MusicError(SIZE_MESSAGE)
    try:
        duration = audio_duration(path)
    except MusicError:
        raise
    except (subprocess.SubprocessError, ValueError, TypeError, KeyError, IndexError) as exc:
        raise MusicError("The audio returned by YouTube could not be played.") from exc
    title = " ".join(str(info.get("track") or info.get("title") or job.title or "YouTube audio").split())[:120]
    artist = " ".join(str(info.get("artist") or info.get("creator") or info.get("uploader") or "").split())[:100]
    track = existing or MusicTrack(id=job.pk, owner=job.owner, source_url=job.source_url, title=title, artist=artist)
    if existing is None:
        try:
            fields = cover_fields(youtube_cover(job.source_url, timeout=2))
        except CoverError:
            pass  # Public artwork is optional and must not hold up the audio.
        else:
            track.cover_image = fields["cover_image"]
            track.cover_revision = fields["cover_revision"]
    track.duration = duration
    track.bytes = size
    return track


def duration_issue(info):
    duration = info.get("duration")
    if isinstance(duration, (int, float)) and duration > MAX_DURATION:
        return DURATION_MESSAGE
    return None
