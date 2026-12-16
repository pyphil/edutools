from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('buchungstool_settings', '0023_remove_setting_access_token'),
        # name and logo are copied to the eduTools settings first
        ('edutools_home', '0007_move_institution_settings'),
    ]

    operations = [
        migrations.RemoveField(model_name='setting', name='institution'),
        migrations.RemoveField(model_name='setting', name='logo'),
        migrations.RemoveField(model_name='setting', name='noreply_mail'),
    ]
