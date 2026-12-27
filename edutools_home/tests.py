import re
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import Group, Permission, User
from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse

from accounts.models import UserProfile
from activity.models import ActivitySetting
from dsb.models import Key
from WLANCodesWebApp.models import Config

from .groups import DEFAULT_GROUPS
from .models import DEFAULT_REGISTRATION_MAIL_TEXT, EdutoolsSetting


class UserProfileDeleteTests(TestCase):
	def setUp(self):
		self.staff = User.objects.create_user(
			username="admin", password="password", is_staff=True
		)
		self.client.force_login(self.staff)

	def test_delete_removes_profile_and_linked_user(self):
		user = User.objects.create_user(username="teacher")
		profile = UserProfile.objects.create(
			user=user, abbr="TCH", email="teacher@example.com"
		)

		response = self.client.post(f"/userprofile_delete/{profile.id}/")

		self.assertRedirects(response, "/userprofiles/")
		self.assertFalse(UserProfile.objects.filter(pk=profile.pk).exists())
		self.assertFalse(User.objects.filter(pk=user.pk).exists())

	def test_delete_removes_profile_without_linked_user(self):
		profile = UserProfile.objects.create(abbr="TCH", email="teacher@example.com")

		response = self.client.post(f"/userprofile_delete/{profile.id}/")

		self.assertRedirects(response, "/userprofiles/")
		self.assertFalse(UserProfile.objects.filter(pk=profile.pk).exists())

	def test_add_page_renders_without_persisted_profile(self):
		response = self.client.get("/userprofile_add/")

		self.assertEqual(response.status_code, 200)

# Create your tests here.


class RegistrationMailTextMigrationTests(TestCase):
	"""Tests for the data migration that moves the registration mail text."""

	def run_migration(self):
		import importlib

		from django.apps import apps

		module = importlib.import_module(
			"edutools_home.migrations.0005_move_registration_mail_text"
		)
		module.move_registration_mail_text(apps, None)

	def test_fresh_database_contains_default_text(self):
		# the migrations ran when the test database was created
		setting = EdutoolsSetting.objects.get(name="settings")

		self.assertEqual(setting.registration_mail_text, DEFAULT_REGISTRATION_MAIL_TEXT)
		self.assertIn("#LINK#", setting.registration_mail_text)

	def test_existing_text_is_moved_from_config(self):
		EdutoolsSetting.objects.all().delete()
		Config.objects.create(name="accounts_mail_text", text="Eigener Text: #LINK#")

		self.run_migration()

		setting = EdutoolsSetting.objects.get(name="settings")
		self.assertEqual(setting.registration_mail_text, "Eigener Text: #LINK#")
		self.assertFalse(Config.objects.filter(name="accounts_mail_text").exists())

	def test_existing_settings_keep_other_fields(self):
		EdutoolsSetting.objects.filter(name="settings").update(
			login_hint="Hinweis", registration_mail_text=""
		)
		Config.objects.create(name="accounts_mail_text", text="   ")

		self.run_migration()

		setting = EdutoolsSetting.objects.get(name="settings")
		self.assertEqual(setting.login_hint, "Hinweis")
		self.assertEqual(setting.registration_mail_text, DEFAULT_REGISTRATION_MAIL_TEXT)
		self.assertEqual(EdutoolsSetting.objects.count(), 1)


class EdutoolsSettingsViewTests(TestCase):
	def setUp(self):
		self.staff = User.objects.create_user(
			username="admin", password="password", is_staff=True
		)
		self.client.force_login(self.staff)

	def valid_data(self, **overrides):
		data = {
			"legal_notice": "https://example.com/impressum",
			"privacy_policy": "https://example.com/datenschutz",
			"login_hint": "Bitte mit Schul-Account anmelden.",
			"registration_mail_text": "Hallo, hier dein Link: #LINK#",
		}
		data.update(overrides)
		return data

	def test_get_creates_settings_object_if_missing(self):
		EdutoolsSetting.objects.all().delete()

		response = self.client.get("/edutools_settings/")

		self.assertEqual(response.status_code, 200)
		self.assertEqual(EdutoolsSetting.objects.filter(name="settings").count(), 1)

	def test_post_saves_settings(self):
		response = self.client.post("/edutools_settings/", self.valid_data())

		self.assertRedirects(response, "/edutools_settings/")
		setting = EdutoolsSetting.objects.get(name="settings")
		self.assertEqual(setting.legal_notice, "https://example.com/impressum")
		self.assertEqual(setting.privacy_policy, "https://example.com/datenschutz")
		self.assertEqual(setting.login_hint, "Bitte mit Schul-Account anmelden.")
		self.assertEqual(setting.registration_mail_text, "Hallo, hier dein Link: #LINK#")

	def test_mail_text_without_placeholder_is_rejected(self):
		response = self.client.post(
			"/edutools_settings/", self.valid_data(registration_mail_text="Ohne Link")
		)

		self.assertEqual(response.status_code, 200)
		self.assertContains(response, "#LINK#")
		setting = EdutoolsSetting.objects.get(name="settings")
		self.assertNotEqual(setting.registration_mail_text, "Ohne Link")

	def test_non_staff_cannot_access(self):
		user = User.objects.create_user(username="teacher", password="password")
		self.client.force_login(user)

		response = self.client.get("/edutools_settings/")

		self.assertEqual(response.status_code, 302)

	def test_menu_shows_settings_link_for_staff(self):
		response = self.client.get("/userprofiles/")

		self.assertContains(response, 'href="/edutools_settings/"')

	def test_institution_is_shown_in_all_apps(self):
		EdutoolsSetting.objects.update_or_create(
			name="settings", defaults={"institution": "Testschule", "logo": "logo/test.png"}
		)

		for url in ("/", "/booking/", "/mkr/", "/userlist/select/"):
			with self.subTest(url=url):
				response = self.client.get(url)
				self.assertContains(response, "Testschule")
				self.assertContains(response, 'src="/logo/test.png"')
		for url in ("/wlan-codes/", "/qrcode_generator/", "/library_manager/"):
			with self.subTest(url=url):
				self.assertContains(self.client.get(url), 'src="/logo/test.png"')

	def test_logo_upload_replace_and_clear(self):
		with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media):
			logo_dir = Path(media, "logo")
			for name in ("eins.png", "zwei.png"):
				self.client.post("/edutools_settings/", self.valid_data(
					institution="Testschule", logo=SimpleUploadedFile(name, b"png")
				))
				self.assertEqual([f.name for f in logo_dir.iterdir()], [name])

			# saving without a new file keeps the logo
			self.client.post("/edutools_settings/", self.valid_data())
			self.assertEqual(EdutoolsSetting.objects.get(name="settings").logo.name, "logo/zwei.png")

			self.client.post("/edutools_settings/", self.valid_data(**{"logo-clear": "on"}))
			self.assertEqual(EdutoolsSetting.objects.get(name="settings").logo.name, "")
			self.assertEqual(list(logo_dir.iterdir()), [])

	def test_page_works_if_logo_file_is_missing(self):
		EdutoolsSetting.objects.update_or_create(
			name="settings", defaults={"logo": "logo/fehlt.png"}
		)

		self.assertEqual(self.client.get("/edutools_settings/").status_code, 200)
		self.assertRedirects(
			self.client.post("/edutools_settings/", self.valid_data()), "/edutools_settings/"
		)


class InstitutionMigrationTests(TransactionTestCase):
	"""Tests for moving the institution settings out of the booking tool."""

	before = [
		("edutools_home", "0006_edutoolssetting_institution_and_logo"),
		("buchungstool_settings", "0023_remove_setting_access_token"),
		("WLANCodesWebApp", "0018_remove_accounts_mail_text_choice"),
	]
	after = [
		("edutools_home", "0007_move_institution_settings"),
		("buchungstool_settings", "0024_remove_central_settings"),
		("WLANCodesWebApp", "0019_remove_noreply_mail"),
	]

	def migrate(self, targets):
		MigrationExecutor(connection).migrate(targets)
		return MigrationExecutor(connection).loader.project_state(targets).apps

	def tearDown(self):
		call_command("migrate", verbosity=0, skip_checks=True)

	@override_settings(DEFAULT_FROM_EMAIL="")
	def test_values_are_moved_and_old_senders_reported(self):
		apps = self.migrate(self.before)
		apps.get_model("buchungstool_settings", "Setting").objects.update_or_create(
			name="settings",
			defaults={
				"institution": "Testschule",
				"logo": "logo/test.png",
				"noreply_mail": "alt@schule.example",
			},
		)
		apps.get_model("WLANCodesWebApp", "Config").objects.create(
			name="noreply-mail", setting="wlan@schule.example"
		)

		with mock.patch("sys.stdout", new_callable=StringIO) as stdout:
			apps = self.migrate(self.after)

		self.assertIn("alt@schule.example, wlan@schule.example", stdout.getvalue())
		setting = apps.get_model("edutools_home", "EdutoolsSetting").objects.get(name="settings")
		self.assertEqual(setting.institution, "Testschule")
		self.assertEqual(setting.logo.name, "logo/test.png")
		self.assertFalse(
			apps.get_model("WLANCodesWebApp", "Config").objects.filter(name="noreply-mail").exists()
		)

		apps = self.migrate(self.before)
		old = apps.get_model("buchungstool_settings", "Setting").objects.get(name="settings")
		self.assertEqual(old.institution, "Testschule")
		self.assertEqual(old.logo.name, "logo/test.png")


class SharedDesignTests(TestCase):
	"""Every app uses the shared stylesheet and the one user menu from templates/includes."""

	PAGES = [
		'/', '/booking/', '/booking/devices/all/', '/wlan-codes/', '/mkr/', '/qrcode_generator/',
		'/library_manager/', '/appointment/', '/activity/', '/educards/', '/edutools_settings/',
		'/accounts/change_user/', '/dsb/dsb_admin/',
	]

	def setUp(self):
		ActivitySetting.objects.get_or_create(title='Tag der offenen Tür')
		self.staff = User.objects.create_user('chef', 'chef@example.org', 'pw', is_staff=True)
		UserProfile.objects.get_or_create(user=self.staff, defaults={'abbr': 'CHE', 'email': 'chef@example.org'})

	def test_shared_stylesheet_exists(self):
		self.assertIsNotNone(finders.find('css/edutools.css'))

	def test_all_apps_share_stylesheet_viewport_and_user_menu(self):
		self.client.force_login(self.staff)
		for url in self.PAGES:
			with self.subTest(url=url):
				html = self.client.get(url, follow=True).content.decode()
				self.assertIn('css/edutools.css', html)
				self.assertIn('width=device-width, initial-scale=1', html)
				self.assertEqual(html.count('ec-usermenu-toggle"'), 1)
				for target in ('change_user', 'userprofiles', 'edutools_settings', 'admin:index'):
					self.assertIn(f'href="{reverse(target)}"', html)
				self.assertIn(f'action="{reverse("logout")}"', html)

	def test_app_header_shows_the_icon_of_the_start_page_tile(self):
		self.staff.groups.set(Group.objects.all())
		Key.objects.get_or_create(key='abc')
		self.client.force_login(self.staff)
		home = self.client.get('/').content.decode()
		tiles = re.findall(r'<a href="([^"]+)" class="ec-tile ec-launch".*?<img src="([^"]+)"', home, re.S)
		self.assertEqual(len(tiles), home.count('ec-tile ec-launch'))
		self.assertGreater(len(tiles), 0)
		for url, icon in tiles:
			with self.subTest(url=url):
				html = self.client.get(url, follow=True).content.decode()
				brand = re.search(r'<a class="ec-brand".*?</a>', html, re.S)
				self.assertIsNotNone(brand)
				self.assertIn(f'<img src="{icon}"', brand.group())

	def test_administration_links_only_for_staff(self):
		user = User.objects.create_user('lehrkraft', password='pw')
		self.client.force_login(user)
		html = self.client.get('/').content.decode()
		self.assertIn(f'href="{reverse("change_user")}"', html)
		self.assertNotIn(f'href="{reverse("userprofiles")}"', html)
		self.assertNotIn(f'href="{reverse("admin:index")}"', html)

	def test_anonymous_login_link_returns_to_the_page(self):
		self.assertContains(self.client.get('/mkr/'), f'href="{reverse("login")}?next=/mkr/"')

	def test_student_list_has_no_user_menu(self):
		response = self.client.get('/userlist/select/', follow=True)
		self.assertContains(response, 'css/edutools.css')
		self.assertNotContains(response, 'ec-usermenu')


class DefaultGroupsTests(TestCase):
	def migrate(self):
		call_command("migrate", verbosity=0, skip_checks=True)

	def test_all_groups_exist_after_setup(self):
		self.assertCountEqual(Group.objects.values_list("name", flat=True), DEFAULT_GROUPS)

	def test_missing_groups_are_added_and_existing_ones_kept(self):
		Group.objects.exclude(name="teachers").delete()
		teachers = Group.objects.get(name="teachers")
		permission = Permission.objects.first()
		teachers.permissions.add(permission)
		own_group = Group.objects.create(name="eigene_gruppe")
		user = User.objects.create_user("lehrkraft")
		user.groups.add(teachers, own_group)

		self.migrate()
		self.migrate()

		self.assertCountEqual(
			Group.objects.values_list("name", flat=True), [*DEFAULT_GROUPS, "eigene_gruppe"]
		)
		self.assertEqual(Group.objects.get(name="teachers").pk, teachers.pk)
		self.assertCountEqual(teachers.permissions.all(), [permission])
		self.assertCountEqual(user.groups.all(), [teachers, own_group])

	def test_groups_can_be_selected_in_user_profile(self):
		self.client.force_login(User.objects.create_user("admin", is_staff=True))
		profile = UserProfile.objects.create(
			user=User.objects.create_user("lehrkraft"), abbr="LEH", email="leh@schule.example"
		)
		response = self.client.get(reverse("userprofile_details", args=[profile.pk]))
		for name in DEFAULT_GROUPS:
			self.assertContains(response, f">{name}</option>")
