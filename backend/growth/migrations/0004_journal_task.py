# Generated manually for journal-to-task association.

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("growth", "0003_job_applications"),
        ("planning", "0013_subtasks_recurrence_dependencies_weekly_plan"),
    ]

    operations = [
        migrations.AddField(
            model_name="journalentry",
            name="task",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="journal",
                to="planning.task",
            ),
        ),
    ]
