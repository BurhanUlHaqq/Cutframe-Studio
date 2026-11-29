from django.db import migrations, models
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0018_job_storage_usage"),
    ]

    operations = [
        migrations.AddField(
            model_name="job",
            name="audio_settings",
            field=models.JSONField(blank=True, db_default={}, default=dict),
        ),
        migrations.CreateModel(
            name="MusicTrack",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("owner", models.UUIDField(db_index=True)),
                ("title", models.CharField(max_length=120)),
                ("artist", models.CharField(blank=True, max_length=100)),
                ("credit", models.CharField(blank=True, max_length=500)),
                ("duration", models.FloatField()),
                ("bytes", models.PositiveBigIntegerField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["-created_at", "id"]},
        ),
    ]
