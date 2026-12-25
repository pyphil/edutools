import os
import shutil
import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse

from upload.models import Upload, UploadKey

from .models import Key
from .views import PLAN_FOLDERS

PAGES = ['dsb1', 'dsb2', 'dsb1_sus', 'dsb2_sus', 'dsb1_info', 'dsb2_info', 'dsb_kplan']


class PlanPagesTests(TestCase):
    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root)
        override = override_settings(MEDIA_ROOT=self.media_root)
        override.enable()
        self.addCleanup(override.disable)
        Key.objects.create(key='test')

    def add_folder(self, subfolder, *names):
        folder = os.path.join(self.media_root, subfolder)
        os.makedirs(folder)
        for name in names:
            open(os.path.join(folder, name), 'wb').close()

    def assert_demo(self, shown):
        for page in PAGES:
            with self.subTest(page=page):
                response = self.client.get(reverse(page, args=['test']))
                self.assertEqual(response.status_code, 200)
                self.assertEqual('Demodaten' in response.content.decode(), shown)

    def test_demo_before_first_upload(self):
        self.assert_demo(True)

    def test_every_area_has_the_demo_note(self):
        for page, areas in [('dsb1', 4), ('dsb1_sus', 4), ('dsb2', 3), ('dsb2_sus', 3)]:
            with self.subTest(page=page):
                response = self.client.get(reverse(page, args=['test']))
                self.assertContains(response, 'Demodaten', count=areas)

    def test_no_demo_with_empty_folders(self):
        """pyVplantrans empties a folder if there is no plan, this is normal operation."""
        for folder in PLAN_FOLDERS:
            self.add_folder(folder)
        self.assert_demo(False)

    def test_no_demo_during_first_run(self):
        """Folders that are not uploaded yet must not cause an error."""
        self.add_folder('VheuteDSB1', 'image00_a.png')
        self.assert_demo(False)

    def test_no_demo_if_folders_got_lost(self):
        Upload.objects.create(name='VheuteDSB1')
        self.assert_demo(False)

    def test_upload_without_file_ends_demo(self):
        UploadKey.objects.create(key='up')
        self.client.post(reverse('upload', args=['up']), {'name': 'kplan'})
        self.assert_demo(False)

    def test_uploaded_pages_are_shown_in_order(self):
        self.add_folder('VheuteDSB1', 'image02_a.png', 'image00_c.png', 'image01_b.png')
        response = self.client.get(reverse('dsb1', args=['test']))
        self.assertEqual(
            response.context['files_vheutedsb1'],
            ['image00_c.png', 'image01_b.png', 'image02_a.png'],
        )
        self.assertContains(response, 'image00_c.png')
