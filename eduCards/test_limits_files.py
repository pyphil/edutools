import os
import shutil
import time
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import transaction
from django.test import Client, override_settings

from .files import UPLOAD_DIR
from .models import Card, CardAttachment, CardComment, CardReaction, CardsPage, CardsPageAccessToken, Category
from .tests import EduCardsTestCase


class GuestLimitTests(EduCardsTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        # all requests of a test fall into the same time window
        patcher = mock.patch('django_ratelimit.core.time.time', return_value=time.time())
        patcher.start()
        self.addCleanup(patcher.stop)

    def guest(self):
        client = Client()
        self.grant_qr(client=client)
        return client

    def create(self, client, category=None, **data):
        category = category or self.category
        return client.post(self.url('create_card', category_id=category.id),
                           {'title': 'Titel', 'content': 'Mein langer Text', 'category': category.id, **data})

    @override_settings(EDUCARDS_RATELIMITS={'card': ('2/m', '100/m')})
    def test_card_limit_per_guest_keeps_the_text(self):
        guest = self.guest()
        for _ in range(2):
            self.assertRedirects(self.create(guest), self.board_url())
        response = self.create(guest)
        self.assertContains(response, 'Mein langer Text', status_code=429)
        self.assertContains(response, 'Bitte warte eine Minute', status_code=429)
        self.assertEqual(Card.objects.count(), 2)
        # others in the class are not affected
        self.assertRedirects(self.create(self.guest()), self.board_url())

    @override_settings(EDUCARDS_RATELIMITS={'card': ('2/m', '100/m')})
    def test_editing_counts_and_does_not_save(self):
        guest = self.guest()
        self.create(guest)
        self.create(guest)
        card = Card.objects.first()
        response = guest.post(self.url('edit_card', card_id=card.id),
                              {'title': 'Neu', 'content': 'Neu', 'category': self.category.id})
        self.assertEqual(response.status_code, 429)
        card.refresh_from_db()
        self.assertEqual(card.title, 'Titel')

    @override_settings(EDUCARDS_RATELIMITS={'card': ('2/m', '100/m')})
    def test_invalid_forms_do_not_count(self):
        guest = self.guest()
        for _ in range(5):
            self.assertEqual(self.create(guest, title='').status_code, 200)
        self.assertRedirects(self.create(guest), self.board_url())

    @override_settings(EDUCARDS_RATELIMITS={'card': ('1/m', '3/m')})
    def test_shared_ip_limit_stops_new_sessions_only_on_this_board(self):
        flooder = self.guest()
        for _ in range(10):
            self.create(flooder)
        # rejected requests of one guest do not use up the shared limit
        for _ in range(2):
            self.assertRedirects(self.create(self.guest()), self.board_url())
        self.assertEqual(self.create(self.guest()).status_code, 429)

        other_page = CardsPage.objects.create(title='Other', created_by=self.teacher)
        other_category = Category.objects.create(cards_page=other_page, name='Other')
        token = CardsPageAccessToken.objects.create(cards_page=other_page, token='other', created_by=self.teacher)
        client = Client()
        client.get(self.url('access_page_via_qr', page_id=other_page.id, token=token.token))
        self.assertEqual(self.create(client, other_category).status_code, 302)

    @override_settings(EDUCARDS_RATELIMITS={'upload': ('1/h', '100/h')})
    def test_upload_limit(self):
        guest = self.guest()
        self.assertEqual(self.create(guest, attachments=SimpleUploadedFile('a.txt', b'a')).status_code, 302)
        response = self.create(guest, attachments=SimpleUploadedFile('b.txt', b'b'))
        self.assertContains(response, 'ohne Datei', status_code=429)
        self.assertEqual(CardAttachment.objects.count(), 1)
        self.assertEqual(self.create(guest).status_code, 302)

    @override_settings(EDUCARDS_RATELIMITS={'comment': ('1/m', '100/m'), 'reaction': ('2/m', '100/m')})
    def test_comment_and_reaction_limit(self):
        card = self.make_card()
        guest = self.guest()
        comment_url = self.url('add_comment', card_id=card.id)
        guest.post(comment_url, {'text': 'eins'})
        response = guest.post(comment_url, {'text': 'zwei'}, follow=True)
        self.assertContains(response, 'sehr viele Kommentare')
        self.assertEqual(CardComment.objects.count(), 1)

        react_url = self.url('react_card', card_id=card.id)
        self.assertEqual([guest.post(react_url).status_code for _ in range(3)], [200, 200, 429])
        self.assertEqual(CardReaction.objects.count(), 0)

    @override_settings(EDUCARDS_RATELIMITS={
        'card': ('0/m', '0/m'), 'upload': ('0/m', '0/m'), 'comment': ('0/m', '0/m'), 'reaction': ('0/m', '0/m')})
    def test_members_are_never_limited(self):
        self.login_teacher()
        response = self.create(self.client, attachments=SimpleUploadedFile('a.txt', b'a'))
        self.assertRedirects(response, self.board_url())
        card = Card.objects.get()
        self.client.post(self.url('add_comment', card_id=card.id), {'text': 'Hallo'})
        self.assertEqual(CardComment.objects.count(), 1)
        self.assertEqual(self.client.post(self.url('react_card', card_id=card.id)).status_code, 200)

    def test_several_classes_can_post_at_the_same_time(self):
        card = self.make_card()
        for _ in range(100):
            guest = self.guest()
            self.assertEqual(self.create(guest).status_code, 302)
            self.assertEqual(guest.post(self.url('react_card', card_id=card.id)).status_code, 200)
            guest.post(self.url('add_comment', card_id=card.id), {'text': 'Hallo'})
        self.assertEqual(Card.objects.count(), 101)
        self.assertEqual(CardReaction.objects.count(), 100)
        self.assertEqual(CardComment.objects.count(), 100)


class FileCleanupTests(EduCardsTestCase):
    def setUp(self):
        super().setUp()
        self.card = self.make_card()
        self.attachment = self.add_file(self.card)

    def add_file(self, card, name='bild.png'):
        return CardAttachment.objects.create(card=card, file=ContentFile(b'data', name=name))

    def files(self):
        try:
            return sorted(os.listdir(os.path.join(self.media_root, UPLOAD_DIR)))
        except FileNotFoundError:
            return []

    def post(self, name, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url(name, **kwargs))

    def test_deleting_card_column_and_board_removes_only_their_files(self):
        self.login_teacher()
        keep_page = CardsPage.objects.create(title='Keep', created_by=self.teacher)
        keep = self.add_file(self.make_card(category=Category.objects.create(cards_page=keep_page, name='x')))
        second = Category.objects.create(cards_page=self.page, name='Second')
        in_column = self.add_file(self.make_card(category=second))
        legacy = self.make_card()
        legacy.attachment.save('alt.pdf', ContentFile(b'data'))
        self.assertEqual(len(self.files()), 4)

        def names(*fields):
            return sorted(os.path.basename(field.name) for field in fields)

        self.post('delete_card', card_id=self.card.id)
        self.assertEqual(self.files(), names(keep.file, in_column.file, legacy.attachment))
        self.post('delete_category', category_id=second.id)
        self.assertEqual(self.files(), names(keep.file, legacy.attachment))
        self.post('delete_cards_page', page_id=self.page.id)
        self.assertEqual(self.files(), names(keep.file))

    def test_deleting_single_attachment_removes_file(self):
        self.login_teacher()
        self.post('delete_attachment', card_id=self.card.id, attachment_id=self.attachment.id)
        self.assertEqual(self.files(), [])

    def test_files_shared_with_duplicated_board_are_kept_until_last_use(self):
        self.login_teacher()
        self.post('duplicate_cards_page', page_id=self.page.id)
        copy = CardsPage.objects.exclude(pk=self.page.pk).get()
        self.post('delete_cards_page', page_id=self.page.id)
        self.assertEqual(self.files(), ['bild.png'])
        card = Card.objects.get(category__cards_page=copy)
        response = self.client.get(self.url('download_attachment', card_id=card.id),
                                   {'attachment_id': card.attachments.get().id})
        self.assertEqual(b''.join(response.streaming_content), b'data')
        self.post('delete_cards_page', page_id=copy.id)
        self.assertEqual(self.files(), [])

    def test_rolled_back_deletion_keeps_files(self):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(ZeroDivisionError), transaction.atomic():
                self.page.delete()
                raise ZeroDivisionError
        self.assertEqual(self.files(), ['bild.png'])

    def test_storage_error_does_not_break_the_page(self):
        self.login_teacher()
        with mock.patch('django.core.files.storage.FileSystemStorage.delete', side_effect=PermissionError), \
                self.assertLogs('eduCards.files', 'ERROR'):
            response = self.post('delete_card', card_id=self.card.id)
        self.assertRedirects(response, self.board_url())

    def test_missing_file_is_ignored(self):
        os.remove(self.attachment.file.path)
        self.login_teacher()
        self.assertRedirects(self.post('delete_card', card_id=self.card.id), self.board_url())

    def test_cleanup_command(self):
        def run(*args):
            out = StringIO()
            call_command('educards_cleanup_files', *args, stdout=out)
            return out.getvalue()

        legacy = self.make_card()
        legacy.attachment.save('alt.pdf', ContentFile(b'data'))
        folder = os.path.join(self.media_root, UPLOAD_DIR)
        for name in ('verwaist.pdf', 'gerade-hochgeladen.pdf'):
            with open(os.path.join(folder, name), 'wb') as file:
                file.write(b'data')
        old = time.time() - 7200
        for name in ('bild.png', 'alt.pdf', 'verwaist.pdf'):
            os.utime(os.path.join(folder, name), (old, old))

        output = run()
        self.assertIn('verwaist.pdf', output)
        self.assertIn('1 nicht mehr verwendete', output)
        self.assertEqual(len(self.files()), 4)
        run('--delete')
        self.assertEqual(self.files(), ['alt.pdf', 'bild.png', 'gerade-hochgeladen.pdf'])

    def test_cleanup_command_without_upload_folder(self):
        shutil.rmtree(os.path.join(self.media_root, UPLOAD_DIR))
        out = StringIO()
        call_command('educards_cleanup_files', stdout=out)
        self.assertIn('0 nicht mehr verwendete', out.getvalue())
