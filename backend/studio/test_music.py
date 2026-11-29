import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from shorts_generator.local.media import inspect_local_video

from .exports import _write_titled_video, job_directory, render_music_file
from .models import Job, MusicTrack
from .music import DEFAULTS
from .worker import process_next_job


class MusicTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(STUDIO_DATA_DIR=self.root))
        self.client.get(reverse("session"))
        self.audio = self.root / "track.wav"
        self.video = self.root / "source.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "sine=frequency=770:sample_rate=48000:duration=1.6", str(self.audio))
        self.ffmpeg("-f", "lavfi", "-i", "color=blue:s=160x90:r=12:d=4",
                    "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=4",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(self.video))

    def ffmpeg(self, *args):
        return subprocess.check_output(["ffmpeg", "-nostdin", "-v", "error", *args], stderr=subprocess.PIPE)

    def upload(self):
        response = self.client.post(reverse("music_upload"), {
            "audio": SimpleUploadedFile("theme.wav", self.audio.read_bytes(), content_type="audio/wav"),
            "title": "Instrumental", "artist": "Studio", "credit": "Fixture license",
        })
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def options(self, track, **settings):
        return {**DEFAULTS, "music_track": track["id"], "track_duration": track["duration"], "music_mode": "mix",
                "music_duck": "off", "music_volume": 90, "music_fade_in": 0, "music_fade_out": 0, **settings}

    def levels(self, path, start, duration=0.4):
        raw = self.ffmpeg("-ss", str(start), "-i", str(path), "-t", str(duration),
                          "-map", "0:a:0", "-ac", "1", "-ar", "48000", "-f", "f32le", "pipe:1")
        samples = np.frombuffer(raw, dtype="<f4")
        positions = np.arange(len(samples)) / 48000
        return [
            float(abs(np.mean(samples * np.exp(-2j * np.pi * frequency * positions))))
            for frequency in (330, 770)
        ]

    def test_library_owner_can_preview_edit_and_remove_track_after_queueing(self):
        track = self.upload()
        track_id = track["id"]
        self.assertEqual(self.client.get(reverse("music_library")).json()["tracks"][0]["id"], track_id)
        preview = self.client.get(track["audio_url"], HTTP_RANGE="bytes=0-31")
        self.assertEqual(preview.status_code, 206)
        self.assertEqual(len(b"".join(preview.streaming_content)), 32)
        preview.close()

        other = Client()
        other.get(reverse("session"))
        self.assertEqual(other.get(reverse("music_library")).json()["tracks"], [])
        self.assertEqual(other.get(track["audio_url"]).status_code, 404)
        self.assertEqual(other.post(reverse("music_delete", args=[track_id]), {}, content_type="application/json").status_code, 404)
        response = other.post(reverse("jobs"), {"source_url": "https://youtu.be/YE7VzlLtp-4",
                                                "music_mode": "mix", "music_track": track_id}, content_type="application/json")
        self.assertEqual(response.status_code, 422)
        self.assertIn("music_track", response.json()["fields"])
        response = self.client.post(reverse("jobs"), {"source_url": "https://youtu.be/YE7VzlLtp-4", "music_mode": "mix",
                                                      "music_track": track_id, "music_offset": 99}, content_type="application/json")
        self.assertEqual(response.status_code, 422)
        self.assertIn("music_offset", response.json()["fields"])
        self.assertEqual(Job.objects.count(), 0)

        edit = self.client.post(reverse("music_edit", args=[track_id]), {
            "title": "Renamed track", "artist": "Studio", "credit": "Fixture license",
        }, content_type="application/json")
        self.assertEqual(edit.status_code, 200, edit.content)
        render = self.client.post(reverse("upload_job"), {
            "video": SimpleUploadedFile("source.mp4", self.video.read_bytes()),
            "studio_mode": "shorts", "source_start": "0", "source_end": "3",
            "aspect_ratio": "16:9", "editing_style": "balanced", "caption_style": "off",
            "music_mode": "replace", "music_track": track_id, "music_volume": "100",
            "music_fade_in": "0", "music_fade_out": "0", "music_credit": "true",
        })
        self.assertEqual(render.status_code, 201, render.content)
        job = Job.objects.get(pk=render.json()["id"])
        self.assertEqual(job.audio_settings["track_title"], "Renamed track")
        self.assertTrue(render_music_file(job.id).is_file())
        self.assertEqual(self.client.post(reverse("music_delete", args=[track_id]), {}, content_type="application/json").status_code, 200)
        self.assertFalse(MusicTrack.objects.exists())
        self.assertTrue(process_next_job())
        job.refresh_from_db()
        self.assertEqual(job.status, Job.Status.COMPLETE, job.error)
        folder = job_directory(job.id)
        exported = folder / "files" / "clip-01.mp4"
        voice, music = self.levels(exported, 2.15)
        self.assertLess(voice, 0.003)
        self.assertGreater(music, 0.03)
        with ZipFile(next(folder.glob("clips-*.zip"))) as bundle:
            text_file = next(name for name in bundle.namelist() if name.endswith(".txt"))
            self.assertIn("Renamed track by Studio\nFixture license", bundle.read(text_file).decode())

    def test_mix_preserves_picture_and_applies_delay_offset_ducking_and_play_once(self):
        track = self.upload()
        soundtrack = self.root / "music" / (track["id"] + ".m4a")
        mixed = self.root / "mixed.mp4"
        _write_titled_video(self.video, mixed, "Mix",
                            audio=self.options(track, music_repeat="once", music_offset=0.2, music_delay=0.8,
                                               music_fade_in=0.1, music_fade_out=0.3), soundtrack=soundtrack)
        self.assertEqual(self.ffmpeg("-i", str(self.video), "-map", "0:v", "-c", "copy", "-f", "hash", "pipe:1"),
                         self.ffmpeg("-i", str(mixed), "-map", "0:v", "-c", "copy", "-f", "hash", "pipe:1"))
        for point in (0.2, 2.6):
            voice, music = self.levels(mixed, point)
            self.assertGreater(voice, 0.03)
            self.assertLess(music, 0.003)
        voice, music = self.levels(mixed, 1.0)
        self.assertGreater(voice, 0.03)
        self.assertGreater(music, 0.02)

        ducked = self.root / "ducked.mp4"
        _write_titled_video(self.video, ducked, "Ducked",
                            audio=self.options(track, music_duck="strong", music_repeat="once", music_delay=0.8),
                            soundtrack=soundtrack)
        ducked_voice, ducked_music = self.levels(ducked, 1.0)
        self.assertAlmostEqual(ducked_voice, voice, delta=0.009)
        self.assertLess(ducked_music, music * 0.8)

        silent = self.root / "silent.mp4"
        _write_titled_video(self.video, silent, "Silence", audio={"music_mode": "mute"})
        duration, has_audio, _ = inspect_local_video(silent, require_audio=False)
        self.assertFalse(has_audio)
        self.assertAlmostEqual(duration, 4, delta=0.05)

    def test_highlight_reel_can_mix_music_into_a_silent_source(self):
        track = self.upload()
        silent_source = self.root / "gameplay.mp4"
        self.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=160x90:r=10:d=14",
                    "-c:v", "libx264", "-preset", "ultrafast", str(silent_source))
        render = self.client.post(reverse("upload_job"), {
            "video": SimpleUploadedFile("gameplay.mp4", silent_source.read_bytes()),
            "studio_mode": "highlights", "highlight_method": "activity", "highlight_minutes": "1",
            "quality": "480", "caption_style": "off", "music_mode": "mix", "music_track": track["id"],
            "music_volume": "100", "music_normalize": "true", "music_duration": "2",
            "music_fade_in": "0", "music_fade_out": "0",
        })
        self.assertEqual(render.status_code, 201, render.content)
        self.assertTrue(process_next_job())
        job = Job.objects.get(pk=render.json()["id"])
        self.assertEqual(job.status, Job.Status.COMPLETE, job.error)
        self.assertTrue(job.clips[0]["chapters"])
        output = job_directory(job.id) / "files" / "clip-01.mp4"
        self.assertGreater(self.levels(output, 0.5)[1], 0.025)
        self.assertLess(self.levels(output, 2.6)[1], 0.003)
