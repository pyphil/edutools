import base64
from datetime import timedelta
from functools import wraps
from io import BytesIO

import qrcode
from django.conf import settings as django_settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from django_ratelimit.core import is_ratelimited

from accounts.mail import post_email_ratelimit_key

from .cleanup import run_daily_cleanup
from .forms import InviteForm, PollForm, VoteForm
from .ics import build_ics
from .mail import send_final_date, send_invitations, send_personal_link
from .models import MAX_LESSON, RETENTION_DAYS, Participant, Poll
from .people import is_teacher, user_name
from .results import build_results

# Limits for votes without an account. Whole classes and parents' evenings share one IP address.
# Can be overridden in settings.py.
VOTE_RATELIMIT_IP = getattr(django_settings, 'TERMINFINDER_RATELIMIT_IP', '60/m')
VOTE_RATELIMIT_EMAIL = getattr(django_settings, 'TERMINFINDER_RATELIMIT_EMAIL', '3/h')

# Nobody gets more than one reminder in this time
REMINDER_PAUSE = timedelta(hours=20)


# ---------------------------------------------------------------- helpers

def teacher_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not is_teacher(request.user):
            return render(request, 'terminfinder/no_access.html', status=403)
        return view(request, *args, **kwargs)
    return wrapper


def _own_poll(request, poll_id):
    """Polls of other people do not exist for the user, not even for admins."""
    return get_object_or_404(Poll.objects.active().select_related('final_option', 'created_by'),
                             pk=poll_id, created_by=request.user)


def _polls():
    return (
        Poll.objects.active().select_related('final_option', 'created_by').prefetch_related('options')
        .annotate(answer_count=Count('participants', filter=Q(participants__responded_at__isnull=False)))
    )


def _pending(poll):
    """People who were invited but have not voted yet."""
    return poll.participants.filter(invited=True, responded_at__isnull=True).select_related('user', 'poll')


def _report_mails(request, sent, failed, singular, plural):
    if sent:
        messages.success(request, singular if sent == 1 else plural.format(sent))
    if failed:
        messages.error(request, f'{failed} E-Mail{"" if failed == 1 else "s"} konnte{"" if failed == 1 else "n"} '
                                'nicht verschickt werden.')


# ---------------------------------------------------------------- lists

@login_required
def poll_list(request):
    run_daily_cleanup()
    participations = (
        _polls().filter(pk__in=Participant.objects.filter(user=request.user).values('poll'))
        .exclude(created_by=request.user)
    )
    answered = set(Participant.objects.filter(user=request.user, responded_at__isnull=False)
                   .values_list('poll_id', flat=True))
    return render(request, 'terminfinder/poll_list.html', {
        'user_is_teacher': is_teacher(request.user),
        'own_polls': _polls().filter(created_by=request.user),
        'participations': [{'poll': poll, 'answered': poll.pk in answered, 'creator': user_name(poll.created_by)}
                           for poll in participations],
    })


@login_required
@staff_member_required
def poll_overview(request):
    """All polls for admins: who, when, how many. The answers stay with the person who created the poll."""
    run_daily_cleanup()
    return render(request, 'terminfinder/poll_overview.html', {
        'user_is_teacher': True,
        'polls': [{'poll': poll, 'creator': user_name(poll.created_by)} for poll in _polls()],
    })


# ---------------------------------------------------------------- manage polls

def _render_poll_form(request, form, poll=None):
    return render(request, 'terminfinder/poll_form.html', {
        'user_is_teacher': True,
        'form': form,
        'poll': poll,
        'lessons': range(1, MAX_LESSON + 1),
        'today': timezone.localdate(),
        'retention_days': RETENTION_DAYS,
    })


@teacher_required
def create_poll(request):
    form = PollForm(request.POST or None, instance=Poll(created_by=request.user))
    if request.method == 'POST' and form.is_valid():
        poll = form.save()
        messages.success(request, 'Die Umfrage ist angelegt. Jetzt kannst du den Link teilen oder Personen einladen.')
        return redirect('terminfinder:poll_detail', poll_id=poll.pk)
    return _render_poll_form(request, form)


@teacher_required
def edit_poll(request, poll_id):
    poll = _own_poll(request, poll_id)
    if poll.final_option_id:
        messages.info(request, 'Der Termin steht schon fest. Öffne die Umfrage wieder, um sie zu bearbeiten.')
        return redirect('terminfinder:poll_detail', poll_id=poll.pk)
    form = PollForm(request.POST or None, instance=poll)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Die Änderungen sind gespeichert.')
        return redirect('terminfinder:poll_detail', poll_id=poll.pk)
    return _render_poll_form(request, form, poll)


def _render_detail(request, poll, invite_form=None, status=200):
    url = request.build_absolute_uri(reverse('terminfinder:poll_vote', args=[poll.token]))
    buffer = BytesIO()
    qrcode.make(url, border=2).save(buffer, format='PNG')
    return render(request, 'terminfinder/poll_detail.html', {
        'user_is_teacher': True,
        'poll': poll,
        'results': build_results(poll),
        'pending': _pending(poll),
        'invite_form': invite_form or InviteForm(poll=poll),
        'poll_url': url,
        'qr_base64': base64.b64encode(buffer.getvalue()).decode(),
        'qr_filename': f'QR-{slugify(poll.title) or "Terminumfrage"}.png',
        'is_manager': True,
    }, status=status)


@teacher_required
def poll_detail(request, poll_id):
    run_daily_cleanup()
    return _render_detail(request, _own_poll(request, poll_id))


@teacher_required
def delete_poll(request, poll_id):
    """Polls are deleted by their creator or by admins, e.g. when somebody has left the school."""
    poll = get_object_or_404(_polls(), pk=poll_id)
    own = poll.created_by_id == request.user.pk
    if not own and not request.user.is_staff:
        raise Http404
    if request.method == 'POST':
        poll.delete()
        messages.success(request, f'Die Umfrage „{poll.title}“ ist gelöscht.')
        return redirect('terminfinder:poll_list' if own else 'terminfinder:poll_overview')
    return render(request, 'terminfinder/poll_delete.html', {
        'user_is_teacher': True,
        'poll': poll,
        'creator': '' if own else user_name(poll.created_by),
        'cancel_url': (reverse('terminfinder:poll_detail', args=[poll.pk]) if own
                       else reverse('terminfinder:poll_overview')),
    })


@teacher_required
@require_POST
def invite(request, poll_id):
    poll = _own_poll(request, poll_id)
    if not poll.is_open:
        messages.error(request, 'Die Abstimmung ist beendet, Einladungen sind nicht mehr möglich.')
        return redirect('terminfinder:poll_detail', poll_id=poll.pk)
    form = InviteForm(request.POST, poll=poll)
    if not form.is_valid():
        return _render_detail(request, poll, invite_form=form)
    sent, failed = send_invitations(request, poll, form.save())
    _report_mails(request, sent, failed, 'Eine Einladung wurde verschickt.', '{} Einladungen wurden verschickt.')
    return redirect('terminfinder:poll_detail', poll_id=poll.pk)


@teacher_required
@require_POST
def remind(request, poll_id):
    poll = _own_poll(request, poll_id)
    if poll.is_open:
        limit = timezone.now() - REMINDER_PAUSE
        pending = list(_pending(poll).exclude(email=''))
        # people who never got an invitation can always be written to
        due = [p for p in pending if not p.invited_at or (p.reminded_at or p.invited_at) < limit]
        if due:
            sent, failed = send_invitations(request, poll, due, reminder=True)
            _report_mails(request, sent, failed, 'Eine Erinnerung wurde verschickt.',
                          '{} Erinnerungen wurden verschickt.')
        if len(due) < len(pending):
            messages.info(request, 'Wer in den letzten 20 Stunden schon eine E-Mail zu dieser Umfrage bekommen hat, '
                                   'wird nicht noch einmal erinnert.')
    return redirect('terminfinder:poll_detail', poll_id=poll.pk)


@teacher_required
@require_POST
def finalize(request, poll_id):
    poll = _own_poll(request, poll_id)
    option_id = request.POST.get('option', '')
    option = poll.options.filter(pk=option_id).first() if option_id.isdecimal() else None
    if option is None:
        messages.error(request, 'Bitte einen Termin auswählen.')
        return redirect('terminfinder:poll_detail', poll_id=poll.pk)
    # Only the request that changes the date sends mails, a double click does not send them twice.
    changed = Poll.objects.filter(pk=poll.pk).exclude(final_option=option).update(final_option=option)
    if changed:
        poll.final_option = option
        messages.success(request, f'Der Termin steht fest: {option}.')
        if request.POST.get('notify'):
            sent, failed = send_final_date(request, poll)
            _report_mails(request, sent, failed, 'Eine Person wurde per E-Mail informiert.',
                          '{} Personen wurden per E-Mail informiert.')
    return redirect('terminfinder:poll_detail', poll_id=poll.pk)


@teacher_required
@require_POST
def reopen(request, poll_id):
    poll = _own_poll(request, poll_id)
    if poll.final_option_id:
        poll.final_option = None
        poll.save(update_fields=['final_option'])
        messages.success(request, 'Der Termin ist nicht mehr festgelegt. Die Teilnehmenden wurden darüber '
                                  'nicht informiert.')
        if not poll.is_open:
            messages.info(request, 'Die Frist ist abgelaufen. Verlängere sie unter „Bearbeiten“, wenn wieder '
                                   'abgestimmt werden soll.')
    return redirect('terminfinder:poll_detail', poll_id=poll.pk)


@teacher_required
@require_POST
def delete_participant(request, poll_id, participant_id):
    poll = _own_poll(request, poll_id)
    participant = get_object_or_404(poll.participants, pk=participant_id)
    participant.delete()
    messages.success(request, f'{participant} wurde aus der Umfrage entfernt.')
    return redirect('terminfinder:poll_detail', poll_id=poll.pk)


# ---------------------------------------------------------------- vote

def _active_poll(**lookup):
    return get_object_or_404(Poll.objects.active().select_related('final_option', 'created_by'), **lookup)


@never_cache
def poll_vote(request, token):
    """The link everybody can share. People with an account always see their own answers here."""
    run_daily_cleanup()
    poll = _active_poll(token=token)
    if request.user.is_authenticated:
        return _vote(request, poll, poll.participants.filter(user=request.user).first(), request.user)
    if poll.needs_login:
        return redirect_to_login(request.get_full_path())
    return _vote(request, poll)


@never_cache
def personal_vote(request, token):
    """Personal link for people who vote without logging in."""
    participant = get_object_or_404(Participant.objects.select_related('user'), token=token)
    poll = _active_poll(pk=participant.poll_id)
    if poll.needs_login:
        return redirect('terminfinder:poll_vote', token=poll.token)
    return _vote(request, poll, participant, participant.user, personal=True)


def _vote(request, poll, participant=None, user=None, personal=False):
    is_open = poll.is_open
    form = None
    limited = False
    if request.method == 'POST':
        if not is_open:
            messages.error(request, 'Die Abstimmung ist beendet, die Antwort wurde nicht gespeichert.')
            return redirect(request.path)
        form = VoteForm(request.POST, poll=poll, participant=participant, user=user)
        limited = not request.user.is_authenticated and is_ratelimited(
            request, group='terminfinder.vote.ip', key='ip', rate=VOTE_RATELIMIT_IP, method='POST', increment=True)
        if not limited and form.is_valid():
            is_new_guest = participant is None and user is None
            participant = form.save()
            messages.success(request, 'Vielen Dank, die Antwort ist gespeichert.')
            if not is_new_guest:
                return redirect(request.path)
            _mail_personal_link(request, participant)
            return redirect('terminfinder:personal_vote', token=participant.token)
    elif is_open:
        form = VoteForm(poll=poll, participant=participant, user=user)

    has_voted = bool(participant and participant.responded_at)
    show_results = poll.results_public
    return render(request, 'terminfinder/vote.html', {
        'user_is_teacher': is_teacher(request.user),
        'poll': poll,
        'creator': user_name(poll.created_by),
        'is_creator': request.user == poll.created_by,
        'form': form,
        'limited': limited,
        'participant': participant,
        'has_voted': has_voted,
        'results': build_results(poll) if show_results else None,
        'own_votes': (participant.votes.select_related('option').order_by('option')
                      if has_voted and not show_results else None),
        'personal_url': request.build_absolute_uri() if personal and has_voted and not user else '',
    }, status=429 if limited else 200)


def _mail_personal_link(request, participant):
    if not participant.email:
        return
    # the address is not verified, so nobody can be flooded with mails from the school
    if is_ratelimited(request, group='terminfinder.vote.email', key=post_email_ratelimit_key('email'),
                      rate=VOTE_RATELIMIT_EMAIL, method='POST', increment=True):
        return
    if not send_personal_link(request, participant):
        messages.warning(request, 'Der persönliche Link konnte nicht per E-Mail verschickt werden. '
                                  'Bitte von dieser Seite kopieren.')


def poll_ics(request, token):
    poll = _active_poll(token=token)
    if poll.needs_login and not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path())
    if not poll.final_option_id:
        raise Http404
    url = request.build_absolute_uri(reverse('terminfinder:poll_vote', args=[poll.token]))
    response = HttpResponse(build_ics(poll, url), content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="termin.ics"'
    return response
