from django.conf import settings
from django.core.checks import Warning, register


@register()
def check_sender_address(app_configs, **kwargs):
    if (settings.DEFAULT_FROM_EMAIL or '').strip():
        return []
    return [Warning(
        'DEFAULT_FROM_EMAIL is not set, so eduTools cannot send any e-mails.',
        hint='Set DEFAULT_FROM_EMAIL in the .env file to the sender address of your mail account.',
        id='accounts.W001',
    )]
