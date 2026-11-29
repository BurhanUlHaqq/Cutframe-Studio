from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image
from yt_dlp.utils import DownloadError

from studio.models import Job, MusicTrack
from studio.music import track_file
from studio.music_covers import CoverError, normalize_cover

from .models import Download
from .worker import Progress, asset_directory, fetch_video, process_next


VIDEO = "https://www.youtube.com/watch?v=YE7VzlLtp-4"
SECOND = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
PLAYLIST = "https://www.youtube.com/playlist?list=PLabcdefghijk"


class MusicImportTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(STUDIO_DATA_DIR=self.root))
        self.audio = self.root / "track.m4a"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
            "-c:a", "aac", str(self.audio),
        ], check=True, capture_output=True)
        self.url = reverse("music_imports:list")
        self.client.get(reverse("session"))
        cover = BytesIO()
        Image.new("RGB", (160, 90), "purple").save(cover, "PNG")
        self.artwork = normalize_cover(cover.getvalue())
        self.fetch_cover = self.enterContext(patch("downloads.music.youtube_cover", return_value=self.artwork))

    def queue(self, url, **extra):
        response = self.client.post(self.url, {"urls": [url], **extra}, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["downloads"][0]

    def fixture_audio(self, job, directory, progress):
        target = directory / "video.m4a"
        target.write_bytes(self.audio.read_bytes())
        return {"track": "Fixture music", "artist": "Fixture artist"}, target

    def test_single_import_has_preview_and_download_and_is_available_to_render(self):
        job = self.queue(VIDEO + "&list=PLabcdefghijk")
        self.assertEqual(job["url"], VIDEO)
        self.assertFalse(job["is_playlist"])
        with patch("downloads.worker.fetch_video", side_effect=self.fixture_audio) as transfer:
            self.assertTrue(process_next())
            duplicate = self.queue("https://youtu.be/YE7VzlLtp-4")
            self.assertTrue(process_next())
        transfer.assert_called_once()
        self.fetch_cover.assert_called_once_with(VIDEO, timeout=2)
        self.assertEqual(Download.objects.get(pk=duplicate["id"]).activity, "Already in Music Library")
        track = MusicTrack.objects.get()
        self.assertEqual((track.title, track.artist, track.source_url), ("Fixture music", "Fixture artist", VIDEO))
        self.assertTrue(track_file(track.pk).is_file())
        self.assertEqual(track.cover_image, self.artwork)
        self.assertFalse(asset_directory(Download.objects.get(pk=job["id"])).exists())

        preview = self.client.get(reverse("music_audio", args=[track.pk]), HTTP_RANGE="bytes=0-31")
        self.assertEqual(preview.status_code, 206)
        self.assertEqual(len(b"".join(preview.streaming_content)), 32)
        download = self.client.head(reverse("music_audio", args=[track.pk]) + "?download=1")
        self.assertIn('attachment; filename="Fixture music.m4a"', download["Content-Disposition"])

        render = self.client.post(reverse("jobs"), {"source_url": SECOND, "music_mode": "mix",
                                                    "music_track": str(track.pk)}, content_type="application/json")
        self.assertEqual(render.status_code, 201, render.content)
        self.assertEqual(Job.objects.get(pk=render.json()["id"]).audio_settings["track_title"], track.title)

    def test_playlist_tracks_keep_order_retry_and_can_be_downloaded_as_zip(self):
        job = self.queue(VIDEO + "&list=PLabcdefghijk", linked_playlist=True, playlist_start=5, playlist_end=8)
        self.assertEqual(job["url"], PLAYLIST)
        selection = {"title": "Playlist fixture", "entries": [
            {"url": VIDEO, "title": "First"}, {"url": "jNQXAC9IVRw", "title": "Second"},
            {"url": VIDEO, "title": "Repeat"}, None,
        ]}

        def first_transfer(job, directory, progress):
            if job.source_url == SECOND:
                raise DownloadError("This video is temporarily unavailable")
            return self.fixture_audio(job, directory, progress)

        with (patch("downloads.worker.PlatformDownloader") as provider,
              patch("downloads.worker.fetch_video", side_effect=first_transfer) as transfer):
            provider.return_value.__enter__.return_value.extract_info.return_value = selection
            self.assertTrue(process_next())
            self.assertEqual(provider.call_args.args[0]["playlist_items"], "5:8")
        self.assertEqual(transfer.call_count, 2)
        pending = self.client.get(self.url).json()["downloads"][0]
        self.assertEqual(pending["status"], "partial")
        items = self.client.get(pending["playlist"]["items_url"]).json()["items"]
        self.assertEqual([item["position"] for item in items], [5, 6, 7, 8])
        self.assertEqual([item["status"] for item in items], ["complete", "failed", "complete", "failed"])

        action = reverse("music_imports:action", args=[job["id"], "retry"])
        self.assertEqual(self.client.post(action).status_code, 200)
        with patch("downloads.worker.fetch_video", side_effect=self.fixture_audio) as transfer:
            self.assertTrue(process_next())
            transfer.assert_called_once()
        self.assertEqual(MusicTrack.objects.count(), 2)
        listed = self.client.get(self.url).json()["downloads"][0]
        self.assertEqual(listed["playlist"]["ready"], 3)
        archive = self.client.get(listed["playlist"]["zip_url"])
        with ZipFile(BytesIO(b"".join(archive.streaming_content))) as files:
            self.assertEqual(files.namelist(), ["005 - Fixture music.m4a", "006 - Fixture music.m4a"])
            self.assertEqual(files.read(files.namelist()[0]), self.audio.read_bytes())

        other = Client()
        self.assertEqual(other.get(listed["playlist"]["zip_url"]).status_code, 404)
        self.assertEqual(other.get(listed["playlist"]["items_url"]).status_code, 404)
        self.assertEqual(self.client.get(reverse("downloads:list")).json()["downloads"], [])
        self.assertEqual(self.client.post(reverse("downloads:action", args=[job["id"], "delete"])).status_code, 404)
        self.assertEqual(self.client.post(reverse("music_imports:action", args=[job["id"], "delete"])).status_code, 200)
        self.assertEqual(MusicTrack.objects.count(), 2)
        self.assertTrue(all(track_file(track.pk).exists() for track in MusicTrack.objects.all()))

    def test_audio_selector_retries_a_public_segmented_stream_after_cdn_denial(self):
        queued = self.queue(VIDEO)
        job = Download.objects.get(pk=queued["id"])
        folder = asset_directory(job)
        folder.mkdir(parents=True)
        attempts = []

        def provider_result(_url, *, download):
            self.assertTrue(download)
            attempts.append(provider.call_args.args[0]["format"])
            if len(attempts) == 1:
                raise DownloadError("HTTP Error 403: Forbidden")
            (folder / "video.m4a").write_bytes(self.audio.read_bytes())
            return {"duration": 1, "title": "Test music"}

        with patch("downloads.worker.PlatformDownloader") as provider:
            provider.return_value.__enter__.return_value.extract_info.side_effect = provider_result
            job.status = Download.Status.RUNNING
            job.save(update_fields=["status"])
            _info, asset = fetch_video(job, folder, Progress(job))
        self.assertEqual(asset.suffix, ".m4a")
        self.assertTrue(all(selector.startswith("ba[") for selector in attempts))
        self.assertEqual(attempts[-1], "ba[protocol=m3u8_native]")
        self.assertEqual(provider.call_args.args[0]["postprocessors"][0]["preferredcodec"], "m4a")

    def test_audio_import_remains_available_if_youtube_cover_is_missing(self):
        job = self.queue(VIDEO)
        self.fetch_cover.side_effect = CoverError("Thumbnail unavailable")
        with patch("downloads.worker.fetch_video", side_effect=self.fixture_audio):
            self.assertTrue(process_next())
        self.assertEqual(Download.objects.get(pk=job["id"]).status, "complete")
        self.assertIsNone(MusicTrack.objects.get(pk=job["id"]).cover_image)

    def test_non_youtube_and_invalid_ranges_are_rejected(self):
        for body in ({"urls": ["https://vimeo.com/12314"]}, {"urls": [PLAYLIST], "playlist_end": 101},
                     {"urls": [VIDEO], "source_start": "2", "source_end": "12"}):
            response = self.client.post(self.url, body, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        self.assertFalse(Download.objects.exists())
