"""E-mails of the Terminfinder. Every person gets a separate mail, so nobody sees foreign addresses."""
import logging

from django.core.mail import EmailMessage, get_connection
from django.urls import reverse
from django.utils import timezone

from accounts.mail import build_absolute_link, get_sender_address

from .ics import build_ics
from .models import Participant
from .people import user_email, user_name

logger = logging.getLogger(__name__)


def participant_path(participant):
    """Link to the own answers: the account identifies people in internal polls, the token in open ones."""
    poll = participant.poll
    if poll.needs_login:
        return reverse('terminfinder:poll_vote', args=[poll.token])
    return reverse('terminfinder:personal_vote', args=[participant.token])


def _subject(prefix, poll):
    return f'{prefix}: {" ".join(poll.title.split())}'


def _send(mails, on_delivered=None):
    """
    Send [(participant, EmailMessage)] over one connection. Returns (delivered participants, failed count).
    on_delivered(participant) is called directly after each mail.
    """
    delivered = []
    try:
        with get_connection() as connection:
            for participant, message in mails:
                message.connection = connection
                try:
                    message.send()
                except Exception:
                    logger.exception('Mail to participant %s could not be sent.', participant.pk)
                    continue
                delivered.append(participant)
                if on_delivered:
                    on_delivered(participant)
    except Exception:
        logger.exception('No connection to the mail server.')
    return delivered, len(mails) - len(delivered)


def _mark_as_sent(participant):
    # update() does not fail if the participant has been deleted in the meantime
    field = 'reminded_at' if participant.invited_at else 'invited_at'
    Participant.objects.filter(pk=participant.pk).update(**{field: timezone.now()})


def send_invitations(request, poll, participants, reminder=False):
    """Invite or remind people. Returns (sent, failed)."""
    sender = get_sender_address()
    if not sender:
        return 0, len(participants)
    creator = user_name(poll.created_by)
    reply_to = [user_email(poll.created_by)] if user_email(poll.created_by) else None
    mails = []
    for participant in participants:
        link = build_absolute_link(request, participant_path(participant))
        # somebody whose invitation failed gets the invitation now
        remind = reminder and participant.invited_at
        lines = [
            'Guten Tag,', '',
            f'die Antwort zur Terminabstimmung „{poll.title}“ von {creator} fehlt noch.' if remind
            else f'{creator} lädt zur Terminabstimmung „{poll.title}“ ein.',
            '',
        ]
        if poll.description and not remind:
            lines += [poll.description, '']
        lines += ['Hier geht es zur Abstimmung:', link, '']
        if not poll.needs_login:
            lines += ['Der Link ist persönlich, bitte nicht weitergeben.', '']
        if poll.deadline:
            lines += [f'Die Abstimmung ist bis zum {poll.deadline:%d.%m.%Y} möglich.', '']
        lines.append('Diese Mail wurde automatisch von eduTools verschickt.')
        mails.append((participant, EmailMessage(
            _subject('Erinnerung Terminabstimmung' if remind else 'Terminabstimmung', poll),
            '\n'.join(lines), sender, [participant.email], reply_to=reply_to,
        )))
    # saved after every mail: if the web server aborts a long run, nobody is invited twice later on
    delivered, failed = _send(mails, on_delivered=_mark_as_sent)
    return len(delivered), failed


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
    message = EmailMessage(_subject('Terminabstimmung', poll), body, sender, [participant.email])
    delivered, _ = _send([(participant, message)])
    return bool(delivered)


def send_final_date(request, poll):
    """Tell everybody with a known address the final date. Returns (sent, failed)."""
    recipients = {}
    for participant in poll.participants.exclude(email='').select_related('poll'):
        # people who used an address twice get one mail, preferably with the link to their answers
        key = participant.email.lower()
        if key not in recipients or (participant.responded_at and not recipients[key].responded_at):
            recipients[key] = participant
    if not recipients:
        return 0, 0
    sender = get_sender_address()
    if not sender:
        return 0, len(recipients)
    poll_link = build_absolute_link(request, reverse('terminfinder:poll_vote', args=[poll.token]))
    calendar = build_ics(poll, poll_link)
    mails = []
    for participant in recipients.values():
        body = '\n'.join([
            'Guten Tag,', '',
            f'der Termin für „{poll.title}“ steht fest:', '',
            str(poll.final_option), '',
            'Der Termin liegt als Kalenderdatei bei. Zur Umfrage:',
            build_absolute_link(request, participant_path(participant)), '',
            'Diese Mail wurde automatisch von eduTools verschickt.',
        ])
        message = EmailMessage(_subject('Termin steht fest', poll), body, sender, [participant.email])
        message.attach('termin.ics', calendar, 'text/calendar')
        mails.append((participant, message))
    delivered, failed = _send(mails)
    return len(delivered), failed
