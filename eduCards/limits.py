"""
Rate limits for people who joined a board by QR code or link. Members of a board are never limited.

Each action has two limits:
- per person (browser session or account): stops a single guest from flooding a board
- per IP address and board: stops guests who keep getting new sessions by scanning the code again.
  Schools usually have one public IP address, so this limit has room for several classes that work on the
  same board at the same moment. Other boards are not affected.

The limits can be changed in settings.py, e.g. EDUCARDS_RATELIMITS = {'card': ('20/m', '400/m')}
"""
from django.conf import settings
from django_ratelimit.core import is_ratelimited

# action: (limit per person, limit per IP address and board)
DEFAULT_LIMITS = {
    'card': ('10/m', '200/m'),        # create or edit a card
    'upload': ('40/h', '1000/h'),     # cards that are saved with new files
    'comment': ('15/m', '300/m'),
    'reaction': ('60/m', '1200/m'),
}


def guest_is_limited(request, action, page_id, viewer_key):
    """Count one action of a guest. Returns True if it must be rejected."""
    per_person, per_ip = {**DEFAULT_LIMITS, **getattr(settings, 'EDUCARDS_RATELIMITS', {})}[action]
    # The order matters: what is rejected here does not count for the shared IP address,
    # so a single guest cannot lock out the rest of the class.
    if is_ratelimited(request, group=f'eduCards.{action}.person', key=lambda group, r: viewer_key,
                      rate=per_person, increment=True):
        return True
    return is_ratelimited(request, group=f'eduCards.{action}.ip.{page_id}', key='ip',
                          rate=per_ip, increment=True)
