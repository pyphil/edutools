"""
E-mail backend that sends through the Microsoft Graph API with OAuth 2.0
(client credentials) instead of SMTP with a password.

Enabled with EMAIL_TRANSPORT=graph in the .env file.
"""
import base64
import json
import threading
import time
from email.utils import parseaddr
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

TOKEN_URL = 'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token'
SEND_URL = 'https://graph.microsoft.com/v1.0/users/{mailbox}/sendMail'
SCOPE = 'https://graph.microsoft.com/.default'

DEFAULT_TIMEOUT = 15
# Renew the token a bit before it expires
TOKEN_EXPIRY_MARGIN = 120
# Graph answers 429/503 if too many mails are sent at once
MAX_ATTEMPTS = 3
DEFAULT_RETRY_WAIT = 2
MAX_RETRY_WAIT = 10

# Every send_mail() call creates a new backend, so the token is kept per process
_token_cache = {}
_token_lock = threading.Lock()


class GraphMailError(Exception):
    """Sending through Microsoft Graph failed."""

    def __init__(self, message, status=None, retry_after=None):
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after


def _error_details(body):
    """Readable error from a token endpoint or Graph response."""
    try:
        data = json.loads(body)
        error = data['error']
        if isinstance(error, dict):
            return f"{error.get('code', '')}: {error.get('message', '')}"
        return f"{error}: {data.get('error_description', '')}"
    except (ValueError, KeyError, TypeError):
        return body.decode('utf-8', 'replace')[:500]


def _retry_after(headers):
    try:
        return max(0, int(headers.get('Retry-After')))
    except (TypeError, ValueError):
        return None


def _post(url, data, headers, action):
    request = Request(url, data=data, headers=headers, method='POST')
    try:
        with urlopen(request, timeout=settings.EMAIL_TIMEOUT or DEFAULT_TIMEOUT) as response:
            return response.read()
    except HTTPError as error:
        with error:
            details = _error_details(error.read())
        raise GraphMailError(
            f'{action} failed (HTTP {error.code}): {details}',
            status=error.code, retry_after=_retry_after(error.headers),
        ) from error
    except (OSError, HTTPException) as error:
        raise GraphMailError(f'{action} failed: {error}') from error


def _get_token():
    config = (settings.MS_GRAPH_TENANT_ID, settings.MS_GRAPH_CLIENT_ID, settings.MS_GRAPH_CLIENT_SECRET)
    if not all(config):
        raise GraphMailError(
            'MS_GRAPH_TENANT_ID, MS_GRAPH_CLIENT_ID and MS_GRAPH_CLIENT_SECRET must be set in the .env file.')
    tenant, client_id, client_secret = config
    with _token_lock:
        token, expires_at = _token_cache.get(config, (None, 0))
        if token and time.monotonic() < expires_at:
            return token
        body = _post(
            TOKEN_URL.format(tenant=quote(tenant, safe='')),
            urlencode({
                'grant_type': 'client_credentials',
                'client_id': client_id,
                'client_secret': client_secret,
                'scope': SCOPE,
            }).encode(),
            {'Content-Type': 'application/x-www-form-urlencoded'},
            'Requesting the Microsoft access token',
        )
        try:
            data = json.loads(body)
            token = data['access_token']
            lifetime = int(data['expires_in'])
        except (ValueError, KeyError, TypeError) as error:
            raise GraphMailError('Unexpected response from the Microsoft token endpoint.') from error
        _token_cache[config] = (token, time.monotonic() + lifetime - TOKEN_EXPIRY_MARGIN)
        return token


def _clear_tokens():
    with _token_lock:
        _token_cache.clear()


class GraphEmailBackend(BaseEmailBackend):
    """Sends each message as MIME from the mailbox in its sender address."""

    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages or []:
            if not message.recipients():
                continue
            mailbox = parseaddr(message.from_email)[1]
            mime = message.message()
            if message.bcc:
                # Django leaves Bcc out of the headers, but Graph takes all recipients from there
                mime['Bcc'] = ', '.join(message.bcc)
            payload = base64.b64encode(mime.as_bytes(linesep='\r\n'))
            try:
                self._send(mailbox, payload)
            except GraphMailError:
                if not self.fail_silently:
                    raise
            else:
                sent += 1
        return sent

    def _send(self, mailbox, payload):
        url = SEND_URL.format(mailbox=quote(mailbox, safe='@'))
        for attempt in range(1, MAX_ATTEMPTS + 1):
            headers = {'Authorization': f'Bearer {_get_token()}', 'Content-Type': 'text/plain'}
            try:
                _post(url, payload, headers, f'Sending mail from {mailbox}')
                return
            except GraphMailError as error:
                if attempt == MAX_ATTEMPTS:
                    raise
                if error.status == 401:
                    # token revoked or expired early
                    _clear_tokens()
                elif error.status in (429, 503):
                    wait = DEFAULT_RETRY_WAIT if error.retry_after is None else error.retry_after
                    if wait > MAX_RETRY_WAIT:
                        raise
                    time.sleep(wait)
                else:
                    raise
