import base64
import io
import json
from email import message_from_bytes, policy
from unittest import mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

from django.core.mail import EmailMessage, get_connection, send_mail
from django.test import SimpleTestCase, override_settings

from . import graph_mail
from .graph_mail import GraphMailError

SECRET = 'top-secret-value'


class FakeGraph:
    """Stands in for urlopen: answers token requests and plays back responses for sendMail."""

    def __init__(self):
        self.token_requests = []
        self.mail_requests = []
        self.token_error = None
        # one entry per sendMail request: None = accepted, otherwise the exception to raise
        self.mail_errors = []

    def __call__(self, request, timeout):
        assert timeout
        if urlsplit(request.full_url).hostname == 'login.microsoftonline.com':
            self.token_requests.append(request)
            if self.token_error:
                raise self.token_error
            token = f'token-{len(self.token_requests)}'
            return io.BytesIO(json.dumps({'access_token': token, 'expires_in': 3599}).encode())
        self.mail_requests.append(request)
        error = self.mail_errors.pop(0) if self.mail_errors else None
        if error:
            raise error
        return io.BytesIO(b'')


def http_error(code, body, headers=None):
    return HTTPError('https://example', code, 'error', headers or {}, io.BytesIO(json.dumps(body).encode()))


def graph_error(code, name='ErrorSomething', headers=None):
    return http_error(code, {'error': {'code': name, 'message': 'Details'}}, headers)


@override_settings(
    EMAIL_BACKEND='accounts.graph_mail.GraphEmailBackend',
    DEFAULT_FROM_EMAIL='eduTools <noreply@schule.example>',
    MS_GRAPH_TENANT_ID='tenant-id', MS_GRAPH_CLIENT_ID='client-id', MS_GRAPH_CLIENT_SECRET=SECRET,
)
class GraphMailTests(SimpleTestCase):
    def setUp(self):
        graph_mail._clear_tokens()
        self.addCleanup(graph_mail._clear_tokens)
        self.graph = FakeGraph()
        for target, new in (('urlopen', self.graph), ('time.sleep', mock.Mock())):
            patcher = mock.patch(f'accounts.graph_mail.{target}', new)
            patched = patcher.start()
            self.addCleanup(patcher.stop)
        self.sleep = patched

    def send(self, **kwargs):
        return send_mail('Bestätigung', 'Schöne Grüße', None, ['eltern@example.org'], **kwargs)

    def test_sends_mime_message_with_token(self):
        self.assertEqual(self.send(), 1)

        token_request = self.graph.token_requests[0]
        self.assertEqual(token_request.full_url, 'https://login.microsoftonline.com/tenant-id/oauth2/v2.0/token')
        self.assertEqual(parse_qs(token_request.data.decode()), {
            'grant_type': ['client_credentials'],
            'client_id': ['client-id'],
            'client_secret': [SECRET],
            'scope': ['https://graph.microsoft.com/.default'],
        })
        request = self.graph.mail_requests[0]
        self.assertEqual(request.full_url, 'https://graph.microsoft.com/v1.0/users/noreply@schule.example/sendMail')
        self.assertEqual(request.get_method(), 'POST')
        self.assertEqual(request.get_header('Authorization'), 'Bearer token-1')
        self.assertEqual(request.get_header('Content-type'), 'text/plain')
        mime = message_from_bytes(base64.b64decode(request.data), policy=policy.default)
        self.assertEqual(mime['Subject'], 'Bestätigung')
        self.assertEqual(mime['From'], 'eduTools <noreply@schule.example>')
        self.assertEqual(mime['To'], 'eltern@example.org')
        self.assertEqual(mime.get_content().strip(), 'Schöne Grüße')

    def test_bcc_recipients_are_part_of_the_message(self):
        EmailMessage('Betreff', 'Text', to=['a@example.org'], bcc=['b@example.org']).send()

        mime = message_from_bytes(base64.b64decode(self.graph.mail_requests[0].data))
        self.assertEqual(mime['Bcc'], 'b@example.org')

    def test_message_without_recipients_is_skipped(self):
        self.assertEqual(get_connection().send_messages([EmailMessage('Betreff', 'Text')]), 0)
        self.assertEqual(self.graph.mail_requests, [])

    def test_token_is_reused(self):
        self.send()
        self.send()

        self.assertEqual(len(self.graph.token_requests), 1)
        self.assertEqual(len(self.graph.mail_requests), 2)

    def test_expired_token_is_renewed(self):
        self.send()
        with mock.patch('accounts.graph_mail.time.monotonic', return_value=float('inf')):
            self.send()

        self.assertEqual(len(self.graph.token_requests), 2)

    def test_rejected_token_is_renewed(self):
        self.graph.mail_errors = [graph_error(401)]

        self.assertEqual(self.send(), 1)
        self.assertEqual(self.graph.mail_requests[1].get_header('Authorization'), 'Bearer token-2')

    def test_throttled_mail_is_retried(self):
        self.graph.mail_errors = [graph_error(429, headers={'Retry-After': '3'})]

        self.assertEqual(self.send(), 1)
        self.sleep.assert_called_once_with(3)

    def test_gives_up_if_throttled_too_long(self):
        self.graph.mail_errors = [graph_error(429, headers={'Retry-After': '300'})]

        with self.assertRaises(GraphMailError):
            self.send()
        self.sleep.assert_not_called()

    def test_gives_up_after_max_attempts(self):
        self.graph.mail_errors = [graph_error(503) for _ in range(5)]

        with self.assertRaises(GraphMailError):
            self.send()
        self.assertEqual(len(self.graph.mail_requests), graph_mail.MAX_ATTEMPTS)

    def test_missing_permission_is_reported_without_retry(self):
        self.graph.mail_errors = [graph_error(403, 'ErrorAccessDenied')]

        with self.assertRaisesMessage(GraphMailError, 'HTTP 403): ErrorAccessDenied: Details'):
            self.send()
        self.assertEqual(len(self.graph.mail_requests), 1)

    def test_invalid_secret_is_reported_without_leaking_it(self):
        self.graph.token_error = http_error(
            401, {'error': 'invalid_client', 'error_description': 'AADSTS7000222: expired'})

        with self.assertRaisesMessage(GraphMailError, 'AADSTS7000222') as context:
            self.send()
        self.assertNotIn(SECRET, str(context.exception))
        self.assertEqual(self.graph.mail_requests, [])

    def test_network_error_is_reported(self):
        self.graph.mail_errors = [URLError('timed out')]

        with self.assertRaisesMessage(GraphMailError, 'timed out'):
            self.send()

    def test_fail_silently(self):
        self.graph.mail_errors = [graph_error(403)]

        self.assertEqual(self.send(fail_silently=True), 0)

    @override_settings(MS_GRAPH_CLIENT_SECRET='')
    def test_missing_settings_are_reported(self):
        with self.assertRaisesMessage(GraphMailError, 'MS_GRAPH_CLIENT_SECRET'):
            self.send()
        self.assertEqual(self.graph.token_requests, [])
