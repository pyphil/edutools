from django.conf import settings
from django.db import migrations

SETTINGS_NAME = 'settings'
MOVED_FIELDS = ('institution', 'logo')


def _copy_fields(source, target):
    for field in MOVED_FIELDS:
        value = getattr(source, field)
        setattr(target, field, value.name if field == 'logo' else value)
    target.save()


def move_institution_settings(apps, schema_editor):
    """Move name and logo of the institution from the booking tool to the eduTools settings."""
    Setting = apps.get_model('buchungstool_settings', 'Setting')
    EdutoolsSetting = apps.get_model('edutools_home', 'EdutoolsSetting')

    old = Setting.objects.filter(name=SETTINGS_NAME).first()
    if old:
        new, _ = EdutoolsSetting.objects.get_or_create(name=SETTINGS_NAME)
        _copy_fields(old, new)


def restore_institution_settings(apps, schema_editor):
    Setting = apps.get_model('buchungstool_settings', 'Setting')
    EdutoolsSetting = apps.get_model('edutools_home', 'EdutoolsSetting')

    new = EdutoolsSetting.objects.filter(name=SETTINGS_NAME).first()
    if new:
        old, _ = Setting.objects.get_or_create(name=SETTINGS_NAME)
        _copy_fields(new, old)


def report_old_sender_addresses(apps, schema_editor):
    """
    The sender addresses stored in the database are removed by the following
    migrations. Show them if they differ from DEFAULT_FROM_EMAIL, so they can
    still be copied to the .env file.
    """
    Setting = apps.get_model('buchungstool_settings', 'Setting')
    Config = apps.get_model('WLANCodesWebApp', 'Config')

    addresses = {
        *Config.objects.filter(name='noreply-mail').values_list('setting', flat=True),
        *Setting.objects.filter(name=SETTINGS_NAME).values_list('noreply_mail', flat=True),
    }
    current = (settings.DEFAULT_FROM_EMAIL or '').strip()
    old_addresses = sorted({address.strip() for address in addresses} - {'', current})
    if old_addresses:
        print(
            f"\n  NOTE: E-mails are now always sent from DEFAULT_FROM_EMAIL in the .env file "
            f"(currently: {current or 'not set'}).\n"
            f"  Sender addresses used so far: {', '.join(old_addresses)}"
        )


class Migration(migrations.Migration):

    dependencies = [
        ('edutools_home', '0006_edutoolssetting_institution_and_logo'),
        ('buchungstool_settings', '0023_remove_setting_access_token'),
        ('WLANCodesWebApp', '0018_remove_accounts_mail_text_choice'),
    ]

    operations = [
        migrations.RunPython(move_institution_settings, restore_institution_settings),
        migrations.RunPython(report_old_sender_addresses, migrations.RunPython.noop),
    ]
