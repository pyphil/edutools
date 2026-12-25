from django.apps import AppConfig
from django.db.models.signals import post_migrate


class EdutoolsHomeConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'edutools_home'

    def ready(self):
        from .groups import create_default_groups
        post_migrate.connect(create_default_groups, sender=self, dispatch_uid='edutools_home.create_default_groups')
