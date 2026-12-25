"""
Removes uploaded files from the media folder when their card, column or board is deleted.

Django keeps the files of deleted objects. The copy of a duplicated board uses the same files as the
original, so a file may only be removed if no other card refers to it.
"""
import logging

from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Card, CardAttachment

logger = logging.getLogger(__name__)

UPLOAD_DIR = CardAttachment._meta.get_field('file').upload_to


def is_in_use(name):
    return CardAttachment.objects.filter(file=name).exists() or Card.objects.filter(attachment=name).exists()


def delete_unused_file(storage, name):
    """Never raises: the card is already gone, a file that cannot be removed must not break the page."""
    try:
        if not is_in_use(name):
            storage.delete(name)
    except Exception:
        logger.exception('The file %s could not be deleted.', name)


def _delete_after_commit(field_file, using):
    if field_file:
        storage, name = field_file.storage, field_file.name
        # after the commit: if the deletion is rolled back, the files are still needed
        transaction.on_commit(lambda: delete_unused_file(storage, name), using=using)


@receiver(post_delete, sender=CardAttachment, dispatch_uid='educards_delete_attachment_file')
def attachment_deleted(sender, instance, using, **kwargs):
    _delete_after_commit(instance.file, using)


@receiver(post_delete, sender=Card, dispatch_uid='educards_delete_card_file')
def card_deleted(sender, instance, using, **kwargs):
    _delete_after_commit(instance.attachment, using)
