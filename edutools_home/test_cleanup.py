from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import TestCase
from django.utils import timezone

from .cleanup import clear_old_sessions


class SessionCleanupTests(TestCase):
	def make_session(self, key, **expired_ago):
		return Session.objects.create(
			session_key=key, session_data="", expire_date=timezone.now() - timedelta(**expired_ago)
		)

	def keys(self):
		return set(Session.objects.values_list("session_key", flat=True))

	def test_start_page_deletes_all_expired_sessions(self):
		self.make_session("old", hours=25)
		self.make_session("recent", hours=1)
		self.make_session("valid", hours=-1)
		self.assertEqual(self.client.get("/").status_code, 200)
		self.assertEqual(self.keys(), {"valid"})

	def test_waits_a_day_and_only_reads_until_then(self):
		self.make_session("recent", hours=23)
		with self.assertNumQueries(1):
			clear_old_sessions()
		self.assertEqual(self.keys(), {"recent"})

	def test_logged_in_user_stays_logged_in(self):
		self.client.force_login(User.objects.create_user(username="teacher"))
		self.make_session("old", days=30)
		self.client.get("/")
		self.assertIn("_auth_user_id", self.client.session)
		self.assertNotIn("old", self.keys())

	def test_error_does_not_break_the_page(self):
		with mock.patch("edutools_home.cleanup.Session.objects.filter", side_effect=RuntimeError), \
				self.assertLogs("edutools_home", "ERROR"):
			self.assertEqual(self.client.get("/").status_code, 200)
