from django.conf import settings
from django.db import migrations, models


def delete_noreply_mail(apps, schema_editor):
    """The sender address is now only configured by DEFAULT_FROM_EMAIL in the .env file."""
    apps.get_model('WLANCodesWebApp', 'Config').objects.filter(name='noreply-mail').delete()


def restore_noreply_mail(apps, schema_editor):
    if settings.DEFAULT_FROM_EMAIL:
        apps.get_model('WLANCodesWebApp', 'Config').objects.create(
            name='noreply-mail', setting=settings.DEFAULT_FROM_EMAIL)


class Migration(migrations.Migration):

    dependencies = [
        ('WLANCodesWebApp', '0018_remove_accounts_mail_text_choice'),
        # reports the old sender addresses before they are deleted
        ('edutools_home', '0007_move_institution_settings'),
    ]

    operations = [
        migrations.RunPython(delete_noreply_mail, restore_noreply_mail),
        migrations.AlterField(
            model_name='config',
            name='name',
            field=models.CharField(
                choices=[
                    ('mail_text', 'Mailtext zum Versand der Codes'),
                    ('lnk_controller', 'Link zum WLAN-Controller'),
                    ('access', 'Access Key'),
                ],
                max_length=50,
            ),
        ),
    ]
