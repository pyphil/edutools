"""
E-mails of the Terminfinder. Every person gets a separate mail, so nobody sees foreign addresses.

Mails to many people are sent in batches, so that no request runs into the timeout of the web server.
The time of sending is saved per person, everything that is missing can be sent later on.
"""
import logging
import time
from datetime import timedelta

from django.core.mail import EmailMessage, get_connection
from django.urls import reverse
from django.utils import timezone

from accounts.mail import build_absolute_link, get_sender_address

from .ics import build_ics
from .models import Participant
from .people import user_email, user_name

logger = logging.getLogger(__name__)

INVITATION = 'invitation'
REMINDER = 'reminder'
FINAL_DATE = 'final'
KINDS = (INVITATION, REMINDER, FINAL_DATE)

# A batch ends after this many mails or seconds, whichever comes first
BATCH_SIZE = 10
BATCH_SECONDS = 20
# Pause in seconds if the mail service is throttling without saying for how long
DEFAULT_WAIT = 30

# Nobody gets more than one reminder in this time
REMINDER_PAUSE = timedelta(hours=20)


def participant_path(participant):
    """Link to the own answers: the account identifies people in internal polls, the token in open ones."""
    poll = participant.poll
    if poll.needs_login:
        return reverse('terminfinder:poll_vote', args=[poll.token])
    return reverse('terminfinder:personal_vote', args=[participant.token])


def _subject(prefix, poll):
    return f'{prefix}: {" ".join(poll.title.split())}'


def _invitation_mail(request, participant, sender, remind):
    poll = participant.poll
    creator = user_name(poll.created_by)
    creator_email = user_email(poll.created_by)
    lines = [
        'Guten Tag,', '',
        f'die Antwort zur Terminabstimmung „{poll.title}“ von {creator} fehlt noch.' if remind
        else f'{creator} lädt zur Terminabstimmung „{poll.title}“ ein.',
        '',
    ]
    if poll.description and not remind:
        lines += [poll.description, '']
    lines += ['Hier geht es zur Abstimmung:', build_absolute_link(request, participant_path(participant)), '']
    if not poll.needs_login:
        lines += ['Der Link ist persönlich, bitte nicht weitergeben.', '']
    if poll.deadline:
        lines += [f'Die Abstimmung ist bis zum {poll.deadline:%d.%m.%Y} möglich.', '']
    lines.append('Diese Mail wurde automatisch von eduTools verschickt.')
    return EmailMessage(
        _subject('Erinnerung Terminabstimmung' if remind else 'Terminabstimmung', poll),
        '\n'.join(lines), sender, [participant.email], reply_to=[creator_email] if creator_email else None,
    )


def _final_date_mail(request, participant, sender):
    poll = participant.poll
    body = '\n'.join([
        'Guten Tag,', '',
        f'der Termin für „{poll.title}“ steht fest:', '',
        str(poll.final_option), '',
        'Der Termin liegt als Kalenderdatei bei. Zur Umfrage:',
        build_absolute_link(request, participant_path(participant)), '',
        'Diese Mail wurde automatisch von eduTools verschickt.',
    ])
    message = EmailMessage(_subject('Termin steht fest', poll), body, sender, [participant.email])
    poll_link = build_absolute_link(request, reverse('terminfinder:poll_vote', args=[poll.token]))
    message.attach('termin.ics', build_ics(poll, poll_link), 'text/calendar')
    return message


def _pending_with_address(poll):
    return poll.participants.filter(invited=True, responded_at__isnull=True).exclude(email='').order_by('pk')


def missing_invitations(poll):
    """People whose invitation has not been sent, e.g. because the mail server was not reachable."""
    return list(_pending_with_address(poll).filter(invited_at__isnull=True))


def due_reminders(poll):
    """Invited people who have not voted yet and did not get a mail recently."""
    limit = timezone.now() - REMINDER_PAUSE
    return [participant for participant in _pending_with_address(poll).filter(invited_at__isnull=False)
            if (participant.reminded_at or participant.invited_at) < limit]


def final_date_groups(poll):
    """
    Everybody with a known address as lists of participants with the same address: people who used an address
    twice get one mail. The first one of each list has voted if possible, the mail links to these answers.
    """
    groups = {}
    for participant in poll.participants.exclude(email='').order_by('pk'):
        groups.setdefault(participant.email.lower(), []).append(participant)
    return [sorted(group, key=lambda participant: participant.responded_at is None) for group in groups.values()]


def uninformed_groups(poll):
    """The part of final_date_groups() that has not got the final date yet."""
    return [group for group in final_date_groups(poll) if not any(p.final_sent_at for p in group)]


def _open_groups(poll, kind):
    if kind == FINAL_DATE:
        return uninformed_groups(poll)
    return [[participant] for participant in (missing_invitations if kind == INVITATION else due_reminders)(poll)]


def _reserve(poll, kind, group):
    """
    Save the time of sending before the mail is sent, so that a second click or another tab cannot send the
    same mail again. Returns a function that undoes this, or None if somebody else was faster.
    """
    now = timezone.now()
    participants = Participant.objects.filter(pk__in=[participant.pk for participant in group])
    if kind == FINAL_DATE:
        field, previous = 'final_sent_at', None
        # the date may have been changed or removed while the batch is running
        unchanged = participants.filter(poll__final_option=poll.final_option)
    else:
        field = 'invited_at' if kind == INVITATION else 'reminded_at'
        previous = getattr(group[0], field)
        unchanged = participants.filter(responded_at__isnull=True)
    if not unchanged.filter(**{field: previous}).update(**{field: now}):
        return None
    return lambda: participants.filter(**{field: now}).update(**{field: previous})


def _throttle_wait(error):
    """Seconds to wait if the mail service asked us to slow down (Microsoft Graph), otherwise None."""
    if getattr(error, 'status', None) not in (429, 503):
        return None
    return getattr(error, 'retry_after', None) or DEFAULT_WAIT


def send_batch(request, poll, kind, after=0):
    """
    Send the next few mails of a kind to people who have not received them yet.

    `after` is the position of the last person handled in this run: it keeps a run from trying failed mails
    over and over. They stay open for the next run. Returns a dictionary:
    sent (number), failed (names), after, remaining (number of people left in this run),
    wait (seconds until the mail service accepts mails again) and error (text, nothing more can be sent).
    """
    result = {'sent': 0, 'failed': [], 'after': after, 'remaining': 0, 'wait': None, 'error': None}
    if kind == FINAL_DATE and not poll.final_option:
        return {**result, 'error': 'Der Termin ist nicht mehr festgelegt.'}
    if kind != FINAL_DATE and not poll.is_open:
        return {**result, 'error': 'Die Abstimmung ist beendet.'}

    def position(group):
        return min(participant.pk for participant in group)

    groups = [group for group in _open_groups(poll, kind) if position(group) > after]
    result['remaining'] = len(groups)
    if not groups:
        return result
    sender = get_sender_address()
    if not sender:
        return {**result, 'error': 'Es ist keine Absenderadresse eingerichtet.'}
    # one SMTP connection for the whole batch instead of one per mail
    connection = get_connection()
    try:
        connection.open()
    except Exception:
        logger.exception('No connection to the mail server.')
        return {**result, 'error': 'Der Mailserver ist nicht erreichbar.'}

    deadline = time.monotonic() + BATCH_SECONDS
    try:
        for group in groups[:BATCH_SIZE]:
            if time.monotonic() > deadline:
                break
            participant = group[0]
            participant.poll = poll
            release = _reserve(poll, kind, group)
            if release:
                try:
                    if kind == FINAL_DATE:
                        message = _final_date_mail(request, participant, sender)
                    else:
                        message = _invitation_mail(request, participant, sender, remind=kind == REMINDER)
                    message.connection = connection
                    message.send()
                    result['sent'] += 1
                except Exception as error:
                    release()
                    result['wait'] = _throttle_wait(error)
                    if result['wait']:
                        logger.warning('Sending mails paused for %s seconds: %s', result['wait'], error)
                        break
                    logger.exception('Mail to participant %s could not be sent.', participant.pk)
                    result['failed'].append(str(participant))
            result['after'] = position(group)
            result['remaining'] -= 1
    finally:
        try:
            connection.close()
        except Exception:
            logger.warning('Closing the mail connection failed.', exc_info=True)
    return result


def send_personal_link(request, participant):
    """Send the link for changing the answers to people without an account. Returns True on success."""
    sender = get_sender_address()
    if not sender:
        return False
    poll = participant.poll
    body = '\n'.join([
        'Guten Tag,', '',
        f'vielen Dank für die Teilnahme an der Terminabstimmung „{poll.title}“.', '',
        'Über diesen persönlichen Link können die Antworten geändert werden:',
        build_absolute_link(request, participant_path(participant)), '',
        'Wurde nicht abgestimmt, kann diese Mail ignoriert werden.', '',
        'Diese Mail wurde automatisch von eduTools verschickt.',
    ])
    try:
        EmailMessage(_subject('Terminabstimmung', poll), body, sender, [participant.email]).send()
    except Exception:
        logger.exception('Mail to participant %s could not be sent.', participant.pk)
        return False
    return True
