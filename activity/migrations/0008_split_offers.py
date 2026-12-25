from django.db import migrations, models


def split_name(name):
    """Trennt „Angebot 1 & Angebot 2“. Nicht eindeutige Namen bleiben ganz in Angebot 1."""
    for separator in ('&', ' & '):  # „R&B & Sport“: nur das & mit Leerzeichen trennt
        parts = [part.strip() for part in name.split(separator)]
        if len(parts) == 2 and all(parts):
            return parts
    return [name.strip(), '']


def split_offers(apps, schema_editor):
    for activity in apps.get_model('activity', 'Activity').objects.all():
        activity.offer_1, activity.offer_2 = split_name(activity.offer_1)
        activity.save(update_fields=['offer_1', 'offer_2'])
        if not activity.offer_2:
            print(f'\n    Angebot 2 fehlt, bitte in der Verwaltung prüfen: {activity.offer_1}', end='')


def join_offers(apps, schema_editor):
    for activity in apps.get_model('activity', 'Activity').objects.exclude(offer_2=''):
        activity.offer_1 = f'{activity.offer_1} & {activity.offer_2}'
        activity.save(update_fields=['offer_1'])


class Migration(migrations.Migration):

    dependencies = [
        ('activity', '0007_rename_activitysettings_activitysetting'),
    ]

    operations = [
        migrations.AlterModelOptions(
            name='activityblock',
            options={'ordering': ['order', 'id']},
        ),
        # name wird zu offer_1, damit bei der Umstellung kein Text verloren geht
        migrations.RenameField(model_name='activity', old_name='name', new_name='offer_1'),
        migrations.AlterField(
            model_name='activity',
            name='offer_1',
            field=models.CharField(max_length=200, verbose_name='Angebot 1'),
        ),
        migrations.AddField(
            model_name='activity',
            name='offer_2',
            field=models.CharField(blank=True, default='', max_length=200, verbose_name='Angebot 2'),
            preserve_default=False,
        ),
        migrations.AlterModelOptions(
            name='activity',
            options={'ordering': ['order', 'offer_1'], 'verbose_name_plural': 'Activities'},
        ),
        migrations.RunPython(split_offers, join_offers),
    ]
