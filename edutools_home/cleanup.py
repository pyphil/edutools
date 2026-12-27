"""
Deletes expired sessions without a cron job: clear_old_sessions() is called by the start page.
"""
import logging
from datetime import timedelta

from django.contrib.sessions.models import Session
from django.utils import timezone

logger = logging.getLogger(__name__)


def clear_old_sessions():
    """
    Runs at most once a day: it waits until a session has been expired for a day and then deletes all
    expired ones. Never raises: a failed cleanup must not break the page that triggered it.
    """
    now = timezone.now()
    try:
        # cheap check first, so that normal page views never write to the database
        if not Session.objects.filter(expire_date__lt=now - timedelta(days=1)).exists():
            return
        count = Session.objects.filter(expire_date__lt=now).delete()[0]
        logger.info('%s expired sessions deleted.', count)
    except Exception:
        logger.exception('Expired sessions could not be deleted.')
