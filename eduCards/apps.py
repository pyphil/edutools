from django.apps import AppConfig


class EducardsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'eduCards'

    def ready(self):
        from . import files  # noqa: F401  connects the signals
