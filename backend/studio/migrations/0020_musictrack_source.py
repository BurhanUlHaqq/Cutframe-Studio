from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0019_music_tracks"),
    ]

    operations = [
        migrations.AddField(
            model_name="musictrack",
            name="source_url",
            field=models.URLField(blank=True, db_default="", max_length=600),
        ),
        migrations.AddConstraint(
            model_name="musictrack",
            constraint=models.UniqueConstraint(
                fields=("owner", "source_url"), condition=~models.Q(source_url=""), name="unique_music_source_per_owner",
            ),
        ),
    ]
