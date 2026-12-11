from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Job


class MetadataDraftTests(TestCase):
    def setUp(self):
        self.list_url = reverse("metadata_drafts")
        self.client.get(reverse("session"))

    def add(self, field, name, value):
        return self.client.post(self.list_url, {"field": field, "name": name, "value": value},
                                content_type="application/json")

    def test_workspace_can_create_edit_and_delete_drafts_with_unique_names_per_field(self):
        created = self.add("title", "  Highlight   hook  ", " A   close win ")
        self.assertEqual(created.status_code, 201, created.content)
        draft = created.json()
        self.assertEqual(draft["name"], "Highlight hook")
        self.assertEqual(draft["value"], "A close win")
        self.assertEqual(self.add("title", "highlight hook", "Another title").status_code, 409)
        self.assertEqual(self.add("description", "Highlight hook", "Watch the last round.").status_code, 201)

        edit_url = reverse("edit_metadata_draft", args=[draft["id"]])
        delete_url = reverse("delete_metadata_draft", args=[draft["id"]])
        change = {"field": "title", "name": "Close finish", "value": "The closest finish"}
        other = Client()
        other.get(reverse("session"))
        self.assertEqual(other.get(self.list_url).json(), {"drafts": []})
        self.assertEqual(other.post(edit_url, change, content_type="application/json").status_code, 404)
        self.assertEqual(other.post(delete_url).status_code, 404)
        self.assertEqual(self.client.post(edit_url, change, content_type="application/json").json(),
                         {"id": draft["id"], **change})
        self.assertEqual(self.client.post(delete_url).status_code, 200)
        self.assertEqual([row["field"] for row in self.client.get(self.list_url).json()["drafts"]], ["description"])

    def test_saved_and_custom_values_apply_together_without_linking_the_clips_to_drafts(self):
        values = {
            "title": ("Hook", "Last round comeback"),
            "tags": ("Ranked", "Ranked clips, rankED clips\ncomeback"),
            "pinned_comment": ("Question", "Which round was your favorite?"),
            "category_id": ("Games", "20"),
            "game_title": ("Minecraft runs", "Minecraft"),
        }
        saved = {}
        for field, (name, value) in values.items():
            result = self.add(field, name, value)
            self.assertEqual(result.status_code, 201, result.content)
            saved[field] = result.json()
        self.assertEqual(saved["tags"]["value"], "Ranked clips\ncomeback")

        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(override_settings(STUDIO_DATA_DIR=root))
        job = Job.objects.create(owner=self.client.session["studio_owner"], status=Job.Status.COMPLETE,
                                 clip_count=2, aspect_ratio="9:16", quality="720", clips=[
            {"name": "clip-01", "title": "Original one", "description": "Original description",
             "youtube": {"tags": ["Earlier tag"], "category_id": "22", "game_title": "", "pinned_comment": ""}},
            {"name": "clip-02", "title": "Original two", "description": "A different description"},
        ])
        endpoint = reverse("edit_clips", args=[job.pk])
        data = {"indices": [0, 1], "title": {"action": "replace", "text": saved["title"]["value"]},
                "description": {"action": "append", "text": "Custom closing line."},
                "youtube": {field: row["value"] for field, row in saved.items() if field != "title"}}
        preview = self.client.post(endpoint, data, content_type="application/json")
        self.assertEqual(preview.status_code, 200, preview.content)
        edits = preview.json()
        self.client.post(reverse("delete_metadata_draft", args=[saved["title"]["id"]]))
        result = self.client.post(endpoint, {**data, "revision": edits["revision"]}, content_type="application/json")
        self.assertEqual(result.status_code, 200, result.content)
        self.assertEqual(result.json()["updated"], 2)
        job.refresh_from_db()
        self.assertEqual(job.clips[0]["title"], "Last round comeback")
        self.assertEqual(job.clips[1]["description"], "A different description\n\nCustom closing line.")
        self.assertEqual(job.clips[0]["youtube"]["tags"], ["Earlier tag", "Ranked clips", "comeback"])
        self.assertEqual(job.clips[1]["youtube"]["pinned_comment"], values["pinned_comment"][1])
        self.assertEqual(job.clips[1]["youtube"]["game_title"], "Minecraft")

    def test_invalid_metadata_cannot_be_saved_as_a_draft(self):
        for field, value in [
            ("title", "x" * 101), ("description", "x" * 1201), ("tags", " , "),
            ("tags", ",".join(letter * 100 for letter in "abcde")), ("category_id", "invalid"), ("game_title", "a"),
        ]:
            with self.subTest(field=field):
                response = self.add(field, "Invalid", value)
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("value", response.json()["fields"])
        self.assertEqual(self.client.get(self.list_url).json(), {"drafts": []})
