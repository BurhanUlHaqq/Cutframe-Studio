from io import BytesIO
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from PIL import Image

from .models import MusicTrack
from .music_covers import COVER_SIZE, CoverError, normalize_cover


class MusicCoverTests(TestCase):
    def setUp(self):
        self.client.get(reverse("session"))
        self.track = MusicTrack.objects.create(
            owner=self.client.session["studio_owner"], title="Theme", duration=50, bytes=200,
            source_url="https://www.youtube.com/watch?v=jNQXAC9IVRw",
        )

    def image(self, color):
        output = BytesIO()
        Image.new("RGB", (96, 60), color).save(output, "PNG")
        return output.getvalue()

    def upload(self, image):
        return self.client.post(reverse("music_cover", args=[self.track.pk]),
                                {"cover": SimpleUploadedFile("cover.png", image, content_type="image/png")})

    def test_favorite_is_private_and_persists_independently_of_cover_and_title(self):
        endpoint = reverse("music_favorite", args=[self.track.pk])
        other = Client()
        other.get(reverse("session"))
        self.assertEqual(other.post(endpoint, {"favorite": True}, content_type="application/json").status_code, 404)
        self.assertEqual(self.client.post(endpoint, {}, content_type="application/json").status_code, 400)
        self.assertTrue(self.client.post(endpoint, {"favorite": True}, content_type="application/json").json()["is_favorite"])
        self.assertEqual(self.upload(self.image("purple")).status_code, 200)
        edited = self.client.post(reverse("music_edit", args=[self.track.pk]), {"title": "Renamed theme"}, content_type="application/json")
        self.assertTrue(edited.json()["is_favorite"])
        self.assertTrue(edited.json()["thumbnail_url"])
        self.assertFalse(self.client.post(endpoint, {"favorite": False}, content_type="application/json").json()["is_favorite"])
        listed = self.client.get(reverse("music_library")).json()["tracks"][0]
        self.assertFalse(listed["is_favorite"])
        self.assertEqual(listed["title"], "Renamed theme")
        self.assertIsNotNone(listed["thumbnail_url"])

    def test_upload_replace_and_remove_cover_are_private(self):
        first = self.upload(self.image("red")).json()["thumbnail_url"]
        second = self.upload(self.image("blue")).json()["thumbnail_url"]
        self.assertNotEqual(first, second)
        response = self.client.get(second)
        self.assertEqual(response["Content-Type"], "image/jpeg")
        with Image.open(BytesIO(response.content)) as preview:
            self.assertEqual(preview.size, (COVER_SIZE, COVER_SIZE))
            self.assertGreater(preview.getpixel((0, 0))[2], 230)
        outsider = Client()
        outsider.get(reverse("session"))
        self.assertEqual(outsider.get(second).status_code, 404)
        self.assertEqual(self.upload(b"not an image").status_code, 422)
        self.assertEqual(self.client.get(reverse("music_library")).json()["tracks"][0]["thumbnail_url"], second)
        changed = self.client.post(reverse("music_cover", args=[self.track.pk]), {"action": "remove"}, content_type="application/json")
        self.assertIsNone(changed.json()["thumbnail_url"])
        self.assertEqual(self.client.get(second).status_code, 404)

    def test_existing_youtube_cover_can_be_restored_and_failures_keep_current_cover(self):
        endpoint = reverse("music_cover", args=[self.track.pk])
        artwork = normalize_cover(self.image("green"))
        with patch("studio.music_views.youtube_cover", return_value=artwork) as fetch:
            restored = self.client.post(endpoint, {"action": "youtube"}, content_type="application/json")
        fetch.assert_called_once_with(self.track.source_url)
        self.assertEqual(self.client.get(restored.json()["thumbnail_url"]).content, artwork)
        with patch("studio.music_views.youtube_cover", side_effect=CoverError("Thumbnail unavailable")):
            failed = self.client.post(endpoint, {"action": "youtube"}, content_type="application/json")
        self.assertEqual(failed.status_code, 422)
        self.assertEqual(self.client.get(restored.json()["thumbnail_url"]).content, artwork)
