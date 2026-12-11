import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from django import forms

from shorts_generator.local.cover_design import ACCENTS, clean_headline
from shorts_generator.timestamps import parse_source_timestamp
from shorts_generator.url_validation import validate_youtube_url

from .models import (
    ASPECT_RATIOS, CAPTION_STYLES, DEFAULT_VIRAL_SCORE, EDITING_STYLES, FRAMING_MODES, SOURCE_QUALITIES,
    ClipSelection, StudioMode, HighlightMethod, WorkspacePreferences,
)
from .music import RenderMusicForm
from .uploads import VIDEO_EXTENSIONS, upload_limit
from .youtube_metadata import YouTubeDetailsField


class RenderOptionsForm(forms.Form):
    studio_mode = forms.ChoiceField(choices=StudioMode.choices)
    highlight_minutes = forms.IntegerField(min_value=1, max_value=30)
    highlight_method = forms.ChoiceField(choices=HighlightMethod.choices)
    editing_style = forms.ChoiceField(choices=EDITING_STYLES)
    selection_mode = forms.ChoiceField(choices=ClipSelection.choices)
    clip_count = forms.IntegerField(min_value=1, max_value=10)
    min_viral_score = forms.IntegerField(required=False, min_value=0, max_value=100)
    aspect_ratio = forms.ChoiceField(choices=ASPECT_RATIOS)
    quality = forms.ChoiceField(choices=SOURCE_QUALITIES)
    language = forms.RegexField(r"^[a-z]{2}$", max_length=2, required=False)
    framing = forms.ChoiceField(choices=FRAMING_MODES)
    caption_style = forms.ChoiceField(choices=CAPTION_STYLES)
    min_clip_seconds = forms.IntegerField(required=False, min_value=1, max_value=180)
    max_clip_seconds = forms.IntegerField(required=False, min_value=1, max_value=180)

    def clean(self):
        data = super().clean()
        if "min_viral_score" in data and data["min_viral_score"] is None:
            if data.get("selection_mode") == ClipSelection.SCORE:
                self.add_error("min_viral_score", "Enter a minimum viral score.")
            else:
                data["min_viral_score"] = DEFAULT_VIRAL_SCORE
        minimum, maximum = data.get("min_clip_seconds"), data.get("max_clip_seconds")
        if minimum is not None and maximum is not None and minimum > maximum:
            self.add_error("max_clip_seconds", "The maximum clip length must be at least the minimum.")
        return data


class PreferencesForm(RenderOptionsForm):
    theme = forms.ChoiceField(choices=WorkspacePreferences.Theme.choices)
    show_scores = forms.TypedChoiceField(
        choices=[("True", "Show"), ("False", "Hide")], coerce=lambda value: value == "True",
    )


class SourceTimestampField(forms.CharField):
    def __init__(self):
        super().__init__(max_length=24, required=False)

    def clean(self, value):
        value = super().clean(value)
        try:
            return parse_source_timestamp(value)
        except ValueError as exc:
            raise forms.ValidationError(str(exc)) from exc


class RenderJobForm(RenderOptionsForm, RenderMusicForm):
    source_start = SourceTimestampField()
    source_end = SourceTimestampField()

    def clean(self):
        data = super().clean()
        start, end = data.pop("source_start", None), data.pop("source_end", None)
        if "source_start" not in self.errors and "source_end" not in self.errors:
            if start is None and end is not None:
                self.add_error("source_start", "Enter a start time for this source range.")
            elif end is None and start is not None:
                self.add_error("source_end", "Enter an end time for this source range.")
            elif start is not None and end <= start:
                self.add_error("source_end", "The end time must be after the start time.")
        data.update(source_start_ms=start, source_end_ms=end)
        if data.get("studio_mode") == StudioMode.HIGHLIGHTS:
            data.update(aspect_ratio="16:9", editing_style="balanced")
        if data.get("studio_mode") == StudioMode.HIGHLIGHTS or (start is not None and end is not None):
            data.update(clip_count=1, selection_mode=ClipSelection.COUNT, min_clip_seconds=None, max_clip_seconds=None)
        return data

    def render_values(self):
        data = {key: value for key, value in self.cleaned_data.items() if key not in RenderMusicForm.base_fields}
        return {**data, "audio_settings": self.soundtrack()}


class JobForm(RenderJobForm):
    source_url = forms.CharField(max_length=2048)

    def clean_source_url(self):
        try:
            url = urlsplit(validate_youtube_url(self.cleaned_data["source_url"]))
        except ValueError as exc:
            raise forms.ValidationError("Enter an HTTPS link to one YouTube video.") from exc

        parts = url.path.strip("/").split("/")
        if url.hostname in {"youtu.be", "www.youtu.be"} and len(parts) == 1:
            video_id = parts[0]
        elif parts == ["watch"]:
            video_id = parse_qs(url.query).get("v", [""])[0]
        elif len(parts) == 2 and parts[0] in {"shorts", "live", "embed"}:
            video_id = parts[1]
        else:
            video_id = ""
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise forms.ValidationError("Enter a link to one YouTube video.")
        return f"https://www.youtube.com/watch?v={video_id}"


class ClipTextForm(forms.Form):
    title = forms.CharField(max_length=100)
    description = forms.CharField(max_length=1200)
    youtube = YouTubeDetailsField(required=False)

    def __init__(self, *args, only=None, **kwargs):
        super().__init__(*args, **kwargs)
        if only is not None:
            self.fields = {field: self.fields[field] for field in only}

    def clean_title(self):
        return " ".join(self.cleaned_data["title"].split())

    def clean(self):
        data = super().clean()
        if data.get("youtube") is None:
            data.pop("youtube", None)
        return data


class ClipTextChangeForm(forms.Form):
    action = forms.ChoiceField(choices=[
        ("replace", "Replace all text"), ("prepend", "Add to beginning"), ("append", "Add to end"),
        ("find", "Find and replace"),
    ])
    text = forms.CharField(max_length=1200, required=False, strip=False)
    find = forms.CharField(max_length=1200, required=False, strip=False)

    def clean(self):
        data = super().clean()
        if data.get("action") == "find":
            if "find" in data and not data["find"]:
                self.add_error("find", "Enter the text to find.")
        elif data.get("action") and "text" in data:
            data["text"] = data["text"].strip()
            if not data["text"]:
                self.add_error("text", "Enter the new text.")
        return data


class BulkClipTextForm(forms.Form):
    indices = forms.JSONField()
    title = forms.JSONField(required=False)
    description = forms.JSONField(required=False)
    youtube = YouTubeDetailsField(required=False, partial=True)
    revision = forms.RegexField(r"\A[a-f0-9]{64}\Z", max_length=64, required=False)

    def clean_indices(self):
        indices = self.cleaned_data["indices"]
        if not isinstance(indices, list) or not indices:
            raise forms.ValidationError("Select the clips to edit.")
        if any(type(index) is not int or index < 0 for index in indices):
            raise forms.ValidationError("The clip selection is invalid.")
        return sorted(set(indices))

    def clean(self):
        data = super().clean()
        fields = ("title", "description", "youtube")
        if not any(field in self.errors or data.get(field) for field in fields):
            raise forms.ValidationError("Choose a title, description or YouTube details change.")
        for field in ("title", "description"):
            change = data.get(field)
            if change is None:
                continue
            if not isinstance(change, dict):
                self.add_error(field, "Choose a valid text change.")
                continue
            form = ClipTextChangeForm(change)
            if form.is_valid():
                data[field] = form.cleaned_data
            else:
                self.add_error(field, next(iter(form.errors.values()))[0])
        return data


class ThumbnailDesignForm(forms.Form):
    frame = forms.IntegerField(min_value=0, max_value=2)
    headline = forms.CharField(required=False, max_length=52)
    accent = forms.ChoiceField(choices=[(name, name) for name in ACCENTS])
    placement = forms.ChoiceField(choices=[(name, name) for name in ("auto", "top", "bottom")])

    def clean_headline(self):
        return clean_headline(self.cleaned_data["headline"])


class UploadJobForm(RenderJobForm):
    video = forms.FileField(max_length=255)

    def __init__(self, *args, max_upload_bytes=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_upload_bytes = max_upload_bytes

    def clean_video(self):
        video = self.cleaned_data["video"]
        if Path(video.name).suffix.lower() not in VIDEO_EXTENSIONS:
            raise forms.ValidationError("Choose a supported video file, such as MP4, MOV, MKV, or WebM.")
        if video.size > (self.max_upload_bytes or upload_limit()):
            raise forms.ValidationError("This video exceeds the installation upload limit.")
        return video


class AlternateRenderForm(RenderJobForm):
    pass


class StorageSettingsForm(forms.Form):
    max_upload_mib = forms.IntegerField(min_value=1, max_value=16384)
