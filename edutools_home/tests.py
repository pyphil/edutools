from django.contrib.auth.models import User
from django.test import TestCase

from accounts.models import UserProfile
from WLANCodesWebApp.models import Config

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
