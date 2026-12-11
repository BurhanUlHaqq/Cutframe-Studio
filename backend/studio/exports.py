import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from django.conf import settings
from filelock import FileLock

from shorts_generator.local.audio_mix import AudioMixError, export_audio_args
from shorts_generator.local.thumbnails import write_thumbnail
from shorts_generator.publication import description_with_hashtags

from .youtube_metadata import CATEGORIES, upload_tags


def job_directory(job_id):
    return settings.STUDIO_DATA_DIR / "jobs" / str(job_id)


def render_music_file(job_id):
    return job_directory(job_id) / "soundtrack.m4a"


def render_lock(job_id):
    # Keep the lifecycle lock outside the media directory so it survives deletion.
    return FileLock(settings.STUDIO_DATA_DIR / ".render-locks" / f"{job_id}.lock", timeout=0)


def publication_filename(title):
    """Preserve case and spaces while making the title safe on common filesystems."""
    name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", title).split()).rstrip(".")
    name = name.encode("utf-8")[:180].decode("utf-8", errors="ignore").rstrip(" .") or "Clip"
    if re.fullmatch(r"CON|PRN|AUX|NUL|(?:COM|LPT)[1-9¹²³]", name.split(".", 1)[0].rstrip(), re.IGNORECASE):
        name = "_" + name
    return name


def thumbnail_filename(clip):
    return clip.get("thumbnail_file") or f"{clip['name']}.jpg"


def save_thumbnail_content(files, name, content):
    revision = hashlib.sha256(content).hexdigest()[:24]
    target = files / f"{name}-cover-{revision}.jpg"
    if not target.is_file():
        with TemporaryDirectory(prefix=".cover-", dir=files) as staging:
            pending = Path(staging) / target.name
            pending.write_bytes(content)
            pending.replace(target)
    return target.name


def clip_text(clip):
    sections = [clip["title"], clip["description"]]
    if clip.get("chapter_text"):
        sections.append(clip["chapter_text"])
    if clip.get("music_credit"):
        sections.append(clip["music_credit"])
    details = clip.get("youtube")
    if details:
        category = dict(CATEGORIES).get(details.get("category_id"))
        tags = upload_tags(details)
        lines = []
        if category:
            lines.append(f"YouTube category: {category}")
        if details.get("game_title"):
            lines.append(f"Game title: {details['game_title']}")
        if tags:
            lines.append("Video tags: " + ", ".join(tags))
        if details.get("pinned_comment"):
            lines.append("Pinned comment draft:\n" + details["pinned_comment"])
        if lines:
            sections.append("\n".join(lines))
    return ("\n\n".join(sections) + "\n").encode("utf-8")


def _write_titled_video(source, destination, title, *, audio=None, soundtrack=None, on_progress=None):
    command = ["ffmpeg", "-nostdin", "-loglevel", "error", "-protocol_whitelist", "file", "-i", str(source)]
    command.extend(export_audio_args(source, soundtrack, audio or {}))
    command.extend(["-map_metadata", "-1", "-metadata", f"title={title}", "-movflags", "+faststart"])
    with TemporaryDirectory(prefix=".title-", dir=destination.parent) as temporary:
        pending = Path(temporary) / "clip.mp4"
        if on_progress:
            with subprocess.Popen([*command, "-progress", "pipe:1", str(pending)], stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True) as process:
                try:
                    for line in process.stdout:
                        if line.startswith("progress="):
                            on_progress()
                    if process.wait():
                        raise AudioMixError("Cutframe could not finish the selected audio mix.")
                finally:
                    if process.poll() is None:
                        process.kill()
        else:
            subprocess.run([*command, str(pending)], check=True, capture_output=True)
        pending.replace(destination)


def open_published_video(directory, clip, *, on_change=None):
    source = directory / "files" / f"{clip['name']}.mp4"
    title = clip["title"]
    if title == clip.get("embedded_title"):
        return source.open("rb")

    # Older renders and title edits get a lossless remux for downloads.
    cache = directory / "published"
    cache.mkdir(exist_ok=True)
    revision = hashlib.sha256(title.encode("utf-8")).hexdigest()[:20]
    final = cache / f"{clip['name']}-{revision}.mp4"
    with FileLock(cache / f"{clip['name']}.lock"):
        changed = not final.is_file()
        if changed:
            if not source.is_file():
                raise FileNotFoundError(source)
            _write_titled_video(source, final, title)
        for old in cache.glob(f"{clip['name']}-*.mp4"):
            if old != final:
                try:
                    old.unlink(missing_ok=True)
                    changed = True
                except OSError:
                    pass
        if changed and on_change:
            on_change()
        return final.open("rb")


def open_archive(job_id, clips, *, on_clip=None, on_change=None):
    """Open the ZIP for this metadata revision, rebuilding it only if needed."""
    directory = job_directory(job_id)
    fingerprint = hashlib.sha256(json.dumps({"version": 2, "clips": clips}, sort_keys=True).encode()).hexdigest()[:20]
    final = directory / f"clips-{fingerprint}.zip"
    with FileLock(directory / "export.lock"):
        changed = not final.is_file()
        if changed:
            pending = final.with_suffix(".part")
            try:
                with ZipFile(pending, "w", compression=ZIP_STORED) as archive:
                    for index, clip in enumerate(clips, 1):
                        if on_clip:
                            on_clip(index, len(clips), False)
                        name = f"{index:02d}/{publication_filename(clip['title'])}"
                        with open_published_video(directory, clip) as video, archive.open(f"{name}.mp4", "w", force_zip64=True) as member:
                            if on_clip is None:
                                shutil.copyfileobj(video, member, length=1024 * 1024)
                            else:
                                while chunk := video.read(1024 * 1024):
                                    member.write(chunk)
                                    on_clip(index, len(clips), False)
                        archive.write(directory / "files" / thumbnail_filename(clip), f"{name}.jpg")
                        if clip.get("has_captions"):
                            subtitles = directory / "files" / f"{clip['name']}.srt"
                            archive.write(subtitles, f"{name}.srt")
                        archive.writestr(f"{name}.txt", clip_text(clip))
                pending.replace(final)
            finally:
                try:
                    pending.unlink(missing_ok=True)
                except OSError:
                    pass

        for old in directory.glob("clips*.zip"):
            if old != final:
                try:
                    old.unlink(missing_ok=True)
                    changed = True
                except OSError:
                    # A Windows download can keep the previous revision open.
                    pass
        if changed and on_change:
            on_change()
        return final.open("rb")


def make_export(job, shorts, *, generate_cover=None, on_activity=None):
    """Create a ZIP and a matching set of browser-previewable files."""
    directory = job_directory(job.id)
    files = directory / "files"
    files.mkdir(parents=True, exist_ok=True)
    clips = []
    audio = job.audio_settings
    soundtrack = render_music_file(job.id) if audio.get("music_track") else None
    work = (directory / "work").resolve()
    shorts = [short for short in shorts if short.get("clip_url")]
    total = len(shorts)
    for short in shorts:
        index = len(clips) + 1
        if on_activity:
            on_activity("prepare", index, total, False)
        title = " ".join(str(short.get("title") or "").split())[:180] or f"Clip {index}"
        description = next((value.strip() for value in (
            short.get("description"), short.get("hook_sentence"), short.get("virality_reason"), title,
        ) if isinstance(value, str) and value.strip()), title)
        description = description_with_hashtags(description, short.get("hashtags"))
        name = f"clip-{index:02d}"
        video = files / f"{name}.mp4"
        thumbnail = files / f"{name}.jpg"

        source = Path(short["clip_url"]).resolve()
        if not source.is_relative_to(work):
            raise ValueError("Clip was rendered outside its job directory.")
        on_mix = None
        if on_activity and audio:
            on_activity("audio", index, total, True)
            on_mix = lambda: on_activity("audio", index, total, False)
        _write_titled_video(source, video, title, audio=audio, soundtrack=soundtrack, on_progress=on_mix)
        if short.get("thumbnail_path"):
            cover = Path(short["thumbnail_path"]).resolve()
            if not cover.is_relative_to(work):
                raise ValueError("Thumbnail was rendered outside its job directory.")
            shutil.copyfile(cover, thumbnail)
        else:
            write_thumbnail(video, thumbnail)
        metadata = {
            "name": name,
            "title": title,
            "embedded_title": title,
            "description": description,
            "score": short["score"],
            "start_time": short["start_time"],
            "end_time": short["end_time"],
        }
        if audio.get("music_credit") and soundtrack:
            credit = f"Music — {audio['track_title']}"
            if audio.get("track_artist"):
                credit += f" by {audio['track_artist']}"
            metadata["music_credit"] = "\n".join(filter(None, [credit, audio.get("track_credit")]))
        if "chapters" in short:
            metadata.update(chapters=short["chapters"], chapter_text=short["chapter_text"])
        if short.get("youtube"):
            metadata["youtube"] = short["youtube"]
        if short.get("highlight_review"):
            metadata["highlight_review"] = short["highlight_review"]
        if short.get("description_context"):
            metadata["description_context"] = short["description_context"]
        if short.get("pauses_trimmed"):
            metadata.update(duration_seconds=short["duration_seconds"], pauses_trimmed=short["pauses_trimmed"])
        if short.get("thumbnail_options"):
            metadata["thumbnail_options"] = store_thumbnail_options(files, name, short["thumbnail_options"], work)
            metadata["thumbnail_design"] = short["thumbnail_design"]
        if generate_cover is not None:
            generate_cover(files, metadata, index)
        if short.get("caption_path"):
            subtitles = Path(short["caption_path"]).resolve()
            if not subtitles.is_relative_to(work):
                raise ValueError("Caption track was rendered outside its job directory.")
            shutil.copyfile(subtitles, files / f"{name}.srt")
            metadata["has_captions"] = True
        clips.append(metadata)

    if not clips:
        raise RuntimeError("No clips rendered successfully.")
    if on_activity:
        on_activity("zip", 1, total, True)
    on_clip = (lambda index, count, event: on_activity("zip", index, count, event)) if on_activity else None
    open_archive(job.id, clips, on_clip=on_clip).close()
    return clips


def store_thumbnail_options(files, name, options, work):
    stored = []
    for index, option in enumerate(options):
        source = Path(option["path"]).resolve()
        if not source.is_relative_to(work):
            raise ValueError("Thumbnail frame was rendered outside its job directory.")
        filename = f"{name}-frame-{index + 1}.jpg"
        shutil.copyfile(source, files / filename)
        stored.append({"file": filename, "time": option["time"], "placement": option["placement"]})
    return stored


def thumbnail_reference(files, clip):
    choices = clip.get("thumbnail_options", [])
    selected = (clip.get("thumbnail_design") or {}).get("frame", 0)
    if 0 <= selected < len(choices):
        return files / choices[selected]["file"]
    return files / f"{clip['name']}.jpg"


def set_ai_thumbnail(files, clip, content, model):
    clip.update(thumbnail_file=save_thumbnail_content(files, clip["name"], content),
                thumbnail_source="ai", thumbnail_model=model)
