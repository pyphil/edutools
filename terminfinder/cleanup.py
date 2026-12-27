"""
Deletes expired polls without a cron job: run_daily_cleanup() is called by the start page and
the pages of the Terminfinder and does its work once a day.
"""
import logging

from django.db import transaction
from django.utils import timezone

from .models import RETENTION_DAYS, CleanupRun, Poll

logger = logging.getLogger(__name__)


def delete_expired_polls(days=RETENTION_DAYS):
    """Delete expired polls with all names, addresses and answers. Returns the number of polls."""
    ids = list(Poll.objects.expired(days).values_list('pk', flat=True))
    Poll.objects.filter(pk__in=ids).delete()
    return len(ids)


def run_daily_cleanup():
    """Never raises: a failed cleanup must not break the page that triggered it."""
    today = timezone.localdate()
    try:
        # cheap check first, so that normal page views never write to the database
        if CleanupRun.objects.filter(pk=1, last_run__gte=today).exists():
            return
        # if the deletion fails, the date is rolled back as well and the next page view tries again
        with transaction.atomic():
            # The update comes first: SQLite then waits for other writers. A transaction that starts
            # with a query fails with "database is locked" if two requests do this at the same time.
            claimed = CleanupRun.objects.filter(pk=1, last_run__lt=today).update(last_run=today)
            if not claimed:
                claimed = CleanupRun.objects.get_or_create(pk=1, defaults={'last_run': today})[1]
            count = delete_expired_polls() if claimed else 0
        if count:
            logger.info('%s expired polls deleted.', count)
    except Exception:
        logger.exception('Expired polls could not be deleted.')
