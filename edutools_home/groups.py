from django.apps import apps as global_apps
from django.db import DEFAULT_DB_ALIAS

# User groups that the applications check by name. A new group only has to be added here,
# it is then created by the next "manage.py migrate".
DEFAULT_GROUPS = (
    'teachers',
    'activity_admin',
    'appointment_admin',
    'clubs_admin',
    'library_admin',
    'library_assistant',
)


def create_default_groups(sender, using=DEFAULT_DB_ALIAS, apps=global_apps, verbosity=1, **kwargs):
    """Create missing groups after each migrate. Existing groups, their members and permissions stay untouched."""
    try:
        Group = apps.get_model('auth', 'Group')
    except LookupError:
        # only some of the apps have been migrated, the table does not exist yet
        return
    for name in DEFAULT_GROUPS:
        _group, created = Group.objects.using(using).get_or_create(name=name)
        if created and verbosity >= 2:
            print(f'Benutzergruppe "{name}" angelegt')
