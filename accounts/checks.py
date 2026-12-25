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


@register()
def check_graph_settings(app_configs, **kwargs):
    if settings.EMAIL_TRANSPORT != 'graph':
        return []
    names = ('MS_GRAPH_TENANT_ID', 'MS_GRAPH_CLIENT_ID', 'MS_GRAPH_CLIENT_SECRET')
    missing = [name for name in names if not getattr(settings, name)]
    if not missing:
        return []
    return [Warning(
        f"{', '.join(missing)} not set, so eduTools cannot send any e-mails.",
        hint='Set the values of the app registration in the .env file or use EMAIL_TRANSPORT=smtp.',
        id='accounts.W002',
    )]
