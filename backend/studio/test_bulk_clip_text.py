from io import BytesIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .exports import job_directory
from .models import Job


class BulkClipTextTests(TestCase):
    def setUp(self):
        self.client.get(reverse("session"))
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(STUDIO_DATA_DIR=root))
        self.job = Job.objects.create(owner=self.client.session["studio_owner"], status=Job.Status.COMPLETE,
                                      clip_count=3, aspect_ratio="9:16", quality="720", clips=[
            {"name": "clip-01", "title": "Launch day", "embedded_title": "Launch day", "description": "Highlights",
             "chapter_text": "00:00 Intro"},
            {"name": "clip-02", "title": "Behind the scenes", "embedded_title": "Behind the scenes", "description": "The crew"},
            {"name": "clip-03", "title": "Wrap-up", "embedded_title": "Wrap-up", "description": "Highlights"},
        ])
        self.endpoint = reverse("edit_clips", args=[self.job.pk])

    def post(self, payload, client=None):
        return (client or self.client).post(self.endpoint, payload, content_type="application/json")

    def test_bulk_edits_match_preview_and_refresh_text_mp4_and_zip_exports(self):
        directory = job_directory(self.job.pk) / "files"
        directory.mkdir(parents=True)
        sample = directory / "clip-01.mp4"
        subprocess.run([
            "ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:d=0.2",
            "-c:v", "libx264", "-metadata", "title=Launch day", str(sample),
        ], check=True, capture_output=True)
        for clip in self.job.clips:
            (directory / (clip["name"] + ".jpg")).write_bytes(b"fixture cover")
            if clip["name"] != "clip-01":
                (directory / (clip["name"] + ".mp4")).write_bytes(sample.read_bytes())

        data = {"indices": [2, 0, 0], "title": {"action": "prepend", "text": "Season 2"},
                "description": {"action": "append", "text": "More highlights tomorrow."}}
        preview = self.post(data).json()
        self.assertEqual([change["index"] for change in preview["changes"]], [0, 2])
        self.assertEqual(preview["changes"][0]["after"],
                         {"title": "Season 2 Launch day", "description": "Highlights\n\nMore highlights tomorrow."})
        self.job.refresh_from_db()
        self.assertEqual(self.job.clips[0]["title"], "Launch day")

        result = self.post({**data, "revision": preview["revision"]})
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()["updated"], 2)
        self.assertEqual(result.json()["job"]["clips"][1]["title"], "Behind the scenes")
        export = self.client.get(reverse("archive", args=[self.job.pk]))
        with ZipFile(BytesIO(b"".join(export.streaming_content))) as archive:
            self.assertIn("01/Season 2 Launch day.mp4", archive.namelist())
            self.assertIn("03/Season 2 Wrap-up.txt", archive.namelist())
            metadata = archive.read("01/Season 2 Launch day.txt").decode()
            self.assertEqual(metadata, "Season 2 Launch day\n\nHighlights\n\nMore highlights tomorrow.\n\n00:00 Intro\n")
            asset = directory / "export-check.mp4"
            asset.write_bytes(archive.read("01/Season 2 Launch day.mp4"))
            title = subprocess.check_output([
                "ffprobe", "-v", "error", "-show_entries", "format_tags=title",
                "-of", "default=noprint_wrappers=1:nokey=1", str(asset),
            ], text=True).strip()
            self.assertEqual(title, "Season 2 Launch day")
        published = self.client.get(reverse("jobs"), {"finished": "1"}).json()["jobs"][0]
        self.assertEqual(published["clips"][0]["title"], "Season 2 Launch day")
        self.assertEqual(self.post({**data, "revision": preview["revision"]}).status_code, 409)

    def test_bulk_youtube_details_add_tags_and_preserve_unspecified_clip_fields(self):
        self.job.clips[0]["youtube"] = {
            "category_id": "20", "game_title": "Minecraft", "tags": ["Speedrun"], "pinned_comment": "Clip one",
        }
        self.job.clips[1]["youtube"] = {
            "category_id": "20", "game_title": "Valorant", "tags": ["Ranked"], "pinned_comment": "Clip two",
        }
        self.job.save(update_fields=["clips"])
        data = {"indices": [0, 1], "youtube": {"tags": "speedrun, Highlights"}}
        preview = self.post(data).json()
        self.assertEqual(preview["changes"][0]["after"]["youtube"]["tags"], ["Speedrun", "Highlights"])
        self.assertEqual(preview["changes"][1]["after"]["youtube"]["tags"], ["Ranked", "speedrun", "Highlights"])
        result = self.post({**data, "revision": preview["revision"]})
        self.assertEqual(result.status_code, 200, result.content)
        clips = result.json()["job"]["clips"]
        self.assertEqual(clips[0]["youtube"]["game_title"], "Minecraft")
        self.assertEqual(clips[1]["youtube"]["pinned_comment"], "Clip two")
        self.assertEqual(clips[1]["description"], "The crew")
        self.assertNotIn("youtube", clips[2])

    def test_bulk_changes_preserve_legacy_fields_and_reject_invalid_or_stale_edits_as_a_group(self):
        self.job.clips[1]["title"] = "a" * 110
        self.job.save(update_fields=["clips"])
        caption = {"indices": [0, 1], "description": {"action": "find", "find": "Highlights", "text": "Top moments"}}
        preview = self.post(caption).json()
        self.assertEqual(len(preview["changes"]), 1)
        self.assertEqual(self.post({**caption, "revision": preview["revision"]}).status_code, 200)

        data = {"indices": [0, 2], "title": {"action": "append", "text": "replay"}}
        preview = self.post(data).json()
        self.job.refresh_from_db()
        self.job.clips[2]["title"] = "b" * 100
        self.job.save(update_fields=["clips"])
        stale = self.post({**data, "revision": preview["revision"]})
        self.assertEqual(stale.status_code, 409)
        invalid = self.post(data)
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("Clip 3 title", invalid.json()["error"])
        self.job.refresh_from_db()
        self.assertEqual(self.job.clips[0]["title"], "Launch day")
        self.assertEqual(self.job.clips[0]["description"], "Top moments")
        self.assertEqual(self.job.clips[1]["title"], "a" * 110)

        self.assertEqual(self.post(caption, Client()).status_code, 404)
        self.assertEqual(self.post({**data, "indices": [100]}).status_code, 404)
        self.assertEqual(self.post({**data, "indices": [True]}).status_code, 400)
