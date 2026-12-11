from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("studio", "0022_metadata_drafts"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspaceaisettings",
            name="publication_metadata_automatic",
            field=models.BooleanField(default=False, db_default=False),
        ),
    ]
