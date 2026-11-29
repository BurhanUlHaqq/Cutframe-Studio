"""Workspace soundtracks and per-render audio settings."""

import json
import math
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from django import forms
from django.conf import settings
from filelock import FileLock, Timeout

from .exports import render_music_file
from .models import MusicTrack


UPLOAD_LIMIT = 100 * 1024**2
MAX_DURATION = 3600
EXTENSIONS = (".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".aiff", ".aif")
FORMATS = "mp3,wav,flac,mov,aac,ogg,aiff"
MODES = {"original": "Original audio", "mix": "Mix with original", "replace": "Music only", "mute": "Silence"}
DEFAULTS = {
    "music_mode": "original", "music_volume": 24, "source_volume": 100, "music_duck": "gentle",
    "music_repeat": "loop", "music_offset": 0, "music_delay": 0, "music_duration": None,
    "music_fade_in": 0.5, "music_fade_out": 1, "music_normalize": False, "music_credit": False,
}


class MusicError(ValueError):
    def __init__(self, message, *, field="music_track"):
        super().__init__(message)
        self.field = field


class MusicTrackForm(forms.Form):
    title = forms.CharField(max_length=120)
    artist = forms.CharField(max_length=100, required=False)
    credit = forms.CharField(max_length=500, required=False)

    def clean_title(self):
        return " ".join(self.cleaned_data["title"].split())


class MusicUploadForm(MusicTrackForm):
    title = forms.CharField(max_length=120, required=False)
    audio = forms.FileField(max_length=255)

    def clean_audio(self):
        audio = self.cleaned_data["audio"]
        if audio.size > UPLOAD_LIMIT:
            raise forms.ValidationError("Choose an audio file up to 100 MB.")
        if Path(audio.name).suffix.lower() not in EXTENSIONS:
            raise forms.ValidationError("Choose an MP3, WAV, FLAC, M4A, AAC, Ogg, Opus, or AIFF file.")
        return audio


class RenderMusicForm(forms.Form):
    music_mode = forms.ChoiceField(choices=MODES.items(), required=False)
    music_track = forms.UUIDField(required=False)
    music_volume = forms.IntegerField(min_value=0, max_value=150, required=False)
    source_volume = forms.IntegerField(min_value=0, max_value=150, required=False)
    music_duck = forms.ChoiceField(choices=[(name, name) for name in ("off", "gentle", "strong")], required=False)
    music_repeat = forms.ChoiceField(choices=[(name, name) for name in ("loop", "once")], required=False)
    music_offset = forms.DecimalField(min_value=0, max_value=MAX_DURATION, max_digits=7, decimal_places=3, required=False)
    music_delay = forms.DecimalField(min_value=0, max_value=1800, max_digits=7, decimal_places=3, required=False)
    music_duration = forms.DecimalField(min_value=0.05, max_value=1800, max_digits=7, decimal_places=3, required=False)
    music_fade_in = forms.DecimalField(min_value=0, max_value=30, max_digits=5, decimal_places=3, required=False)
    music_fade_out = forms.DecimalField(min_value=0, max_value=30, max_digits=5, decimal_places=3, required=False)
    music_normalize = forms.BooleanField(required=False)
    music_credit = forms.BooleanField(required=False)

    def clean(self):
        data = super().clean()
        mode = data.get("music_mode") or "original"
        if mode in {"mix", "replace"} and not data.get("music_track") and "music_track" not in self.errors:
            self.add_error("music_track", "Choose a track from your music library.")
        return data

    def soundtrack(self):
        data = self.cleaned_data
        mode = data.get("music_mode") or "original"
        if mode == "original":
            return {}
        if mode == "mute":
            return {"music_mode": mode}
        options = {key: data[key] if data.get(key) not in (None, "") else default for key, default in DEFAULTS.items()}
        for key in ("music_offset", "music_delay", "music_fade_in", "music_fade_out"):
            options[key] = float(options[key])
        if options["music_duration"] is not None:
            options["music_duration"] = float(options["music_duration"])
        options["music_track"] = str(data["music_track"])
        if mode == "replace":
            if data.get("music_volume") is None:
                options["music_volume"] = 100
            options.update(source_volume=0, music_duck="off")
        return options


def track_file(track_id):
    return settings.STUDIO_DATA_DIR / "music" / f"{track_id}.m4a"


def track_lock(track_id):
    return FileLock(settings.STUDIO_DATA_DIR / ".music-locks" / f"{track_id}.lock", timeout=0)


def audio_duration(path):
    result = subprocess.run([
        "ffprobe", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", FORMATS,
        "-select_streams", "a:0", "-show_entries", "stream=duration:format=duration", "-of", "json", str(path),
    ], check=True, capture_output=True, timeout=20)
    probe = json.loads(result.stdout)
    stream = probe["streams"][0]
    duration = float(stream.get("duration") or probe["format"]["duration"])
    if not math.isfinite(duration) or not 0.2 <= duration <= MAX_DURATION + 0.03:
        raise MusicError("Choose a playable audio track between 0.2 seconds and 60 minutes.")
    return duration


def store_track(track, upload):
    target = track_file(track.pk)
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".upload-", dir=target.parent) as folder:
        incoming = Path(folder) / "audio"
        if hasattr(upload, "temporary_file_path"):
            incoming = Path(upload.temporary_file_path())
        else:
            with incoming.open("wb") as handle:
                for chunk in upload.chunks():
                    handle.write(chunk)
        pending = Path(folder) / target.name
        try:
            audio_duration(incoming)
            subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist", "file",
                "-format_whitelist", FORMATS, "-i", str(incoming), "-map", "0:a:0", "-map_metadata", "-1",
                "-t", str(MAX_DURATION), "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-ar", "48000",
                "-movflags", "+faststart", str(pending),
            ], check=True, capture_output=True, timeout=80)
            track.duration = audio_duration(pending)
        except (subprocess.SubprocessError, IndexError, KeyError, TypeError) as exc:
            raise MusicError("Cutframe could not decode this audio file.") from exc
        track.bytes = pending.stat().st_size
        pending.replace(target)
    try:
        track.save(force_insert=True)
    except Exception:
        target.unlink(missing_ok=True)
        raise


def save_render(job):
    track_id = job.audio_settings.get("music_track")
    if not track_id:
        job.save(force_insert=True)
        return
    target = render_music_file(job.pk)
    try:
        with track_lock(track_id):
            track = MusicTrack.objects.defer("cover_image").filter(pk=track_id, owner=job.owner).first()
            source = track_file(track_id)
            if track is None or not source.is_file():
                raise MusicError("This track is unavailable. Choose another track from your library.")
            if job.audio_settings["music_offset"] >= track.duration:
                raise MusicError("The track start must be before the end of the music.", field="music_offset")
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(source, target)
                job.storage_bytes += target.stat().st_size
                job.audio_settings.update(track_title=track.title, track_artist=track.artist,
                                          track_credit=track.credit, track_duration=track.duration)
                job.save(force_insert=True)
            except Exception:
                target.unlink(missing_ok=True)
                raise
    except Timeout as exc:
        raise MusicError("This track is busy. Try again in a moment.") from exc
