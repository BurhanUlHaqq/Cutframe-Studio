from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0020_musictrack_source"),
    ]

    operations = [
        migrations.AddField(
            model_name="musictrack",
            name="is_favorite",
            field=models.BooleanField(default=False, db_default=False),
        ),
        migrations.AddField(
            model_name="musictrack",
            name="cover_image",
            field=models.BinaryField(null=True, editable=False),
        ),
        migrations.AddField(
            model_name="musictrack",
            name="cover_revision",
            field=models.CharField(blank=True, db_default="", max_length=16),
        ),
    ]
