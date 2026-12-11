import uuid

from django.db import migrations, models
from django.db.models.functions import Lower


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0021_musictrack_covers_and_favorites"),
    ]

    operations = [
        migrations.CreateModel(
            name="MetadataDraft",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("owner", models.UUIDField()),
                ("field", models.CharField(choices=[
                    ("title", "Title"), ("description", "Description"), ("tags", "Video tags"),
                    ("pinned_comment", "Pinned comment"), ("category_id", "YouTube category"), ("game_title", "Game title"),
                ], max_length=16)),
                ("name", models.CharField(max_length=80)),
                ("value", models.TextField()),
            ],
            options={
                "ordering": ["field", Lower("name"), "id"],
                "constraints": [
                    models.UniqueConstraint("owner", "field", Lower("name"), name="unique_metadata_draft_name"),
                ],
            },
        ),
    ]
