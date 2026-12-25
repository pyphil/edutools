import json
from datetime import time, timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth.models import Group, User
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.graph_mail import GraphMailError
from accounts.models import UserProfile

from .cleanup import run_daily_cleanup
from .ics import build_ics
from .mail import _reserve
from .models import CleanupRun, Participant, Poll, TimeOption, Vote
from .results import build_results


def day(offset):
    return timezone.localdate() + timedelta(days=offset)


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
                   DEFAULT_FROM_EMAIL='noreply@schule.example', EMAIL_LINKS_USE_HTTPS=True)
class TerminfinderTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.group = Group.objects.create(name='teachers')
        cls.owner = cls.make_teacher('lehrer', 'Erika', 'Muster')
        cls.colleague = cls.make_teacher('kollege', 'Max', 'Beispiel')
        cls.pupil = User.objects.create_user('schueler')
        cls.admin = User.objects.create_user('admin', is_staff=True)

    def setUp(self):
        cache.clear()

    @classmethod
    def make_teacher(cls, username, first='', last='', email=None):
        user = User.objects.create_user(username, first_name=first, last_name=last,
                                        email=f'{username}@schule.example' if email is None else email)
        user.groups.add(cls.group)
        return user

    def make_poll(self, access=Poll.ACCESS_OPEN, offsets=(7, 8), **kwargs):
        poll = Poll.objects.create(title='Fachkonferenz', created_by=self.owner, access=access, **kwargs)
        for offset in offsets:
            TimeOption.objects.create(poll=poll, date=day(offset), kind='lesson', lesson=7)
        return poll

    def url(self, name, *args):
        return reverse(f'terminfinder:{name}', args=args)

    def vote_url(self, poll):
        return self.url('poll_vote', poll.token)

    def answers(self, poll, *values, **data):
        for option, value in zip(poll.options.all(), values):
            if value:
                data[f'option_{option.pk}'] = value
        return data

    def guest_vote(self, poll, *values, name='Anna Gast', **data):
        return self.client.post(self.vote_url(poll), self.answers(poll, *values, name=name, **data))

    def poll_data(self, options, **data):
        return {'title': 'Elternabend', 'access': 'login', 'results_public': 'on', 'allow_maybe': 'on',
                'options_json': json.dumps(options), **data}


class ManagePollTests(TerminfinderTestCase):
    def test_only_teachers_can_create(self):
        self.assertEqual(self.client.get(self.url('create_poll')).status_code, 302)
        self.client.force_login(self.pupil)
        self.assertEqual(self.client.get(self.url('create_poll')).status_code, 403)
        self.assertEqual(self.client.get(self.url('poll_list')).status_code, 200)
        for user in (self.owner, self.admin):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url('create_poll')).status_code, 200)

    def test_create_with_all_kinds(self):
        self.client.force_login(self.owner)
        date = day(5).isoformat()
        response = self.client.post(self.url('create_poll'), self.poll_data([
            {'date': date, 'kind': 'lesson', 'lesson': 7},
            {'date': date, 'kind': 'lesson', 'lesson': 7},  # duplicate
            {'date': date, 'kind': 'time', 'start': '14:30', 'end': '16:00'},
            {'date': date, 'kind': 'time', 'start': '17:00', 'end': ''},
            {'date': date, 'kind': 'day'},
        ], deadline=day(3).isoformat()))
        poll = Poll.objects.get()
        self.assertRedirects(response, self.url('poll_detail', poll.pk))
        self.assertEqual(poll.created_by, self.owner)
        self.assertEqual([o.time_label for o in poll.options.all()],
                         ['ganztägig', '7. Stunde', '14:30–16:00 Uhr', '17:00 Uhr'])

    def test_invalid_options(self):
        self.client.force_login(self.owner)
        date = day(5).isoformat()
        for options in (
            [], {}, ['x'], [{'id': 999}], [{'kind': 'day'}], [{'date': 'x', 'kind': 'day'}],
            [{'date': day(-1).isoformat(), 'kind': 'day'}], [{'date': '9999-12-31', 'kind': 'day'}],
            [{'date': date, 'kind': 'lesson', 'lesson': 12}], [{'date': date, 'kind': 'lesson'}],
            [{'date': date, 'kind': 'time', 'start': '15:00', 'end': '14:00'}],
            [{'date': date, 'kind': 'time', 'start': '25:00'}], [{'date': date, 'kind': ['day']}],
            [{'date': date, 'kind': 'lesson', 'lesson': None}], [{'date': 5, 'kind': 'day'}],
        ):
            with self.subTest(options=options):
                response = self.client.post(self.url('create_poll'), self.poll_data(options))
                self.assertEqual(response.status_code, 200)
                self.assertIn('options_json', response.context['form'].errors)
        response = self.client.post(self.url('create_poll'), {**self.poll_data([]), 'options_json': '{kaputt'})
        self.assertIn('options_json', response.context['form'].errors)
        self.assertFalse(Poll.objects.exists())

    def test_deadline_must_fit(self):
        self.client.force_login(self.owner)
        for offset in (-1, 6):
            response = self.client.post(self.url('create_poll'), self.poll_data(
                [{'date': day(5).isoformat(), 'kind': 'day'}], deadline=day(offset).isoformat()))
            self.assertIn('deadline', response.context['form'].errors)

    def edit(self, poll, options=None, **changes):
        data = {'title': poll.title, 'access': poll.access, 'results_public': 'on' if poll.results_public else '',
                'allow_maybe': 'on' if poll.allow_maybe else '',
                'options_json': json.dumps(options or [{'id': o.pk} for o in poll.options.all()]), **changes}
        self.client.force_login(self.owner)
        return self.client.post(self.url('edit_poll', poll.pk), data)

    def test_edit_keeps_votes_of_remaining_options(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes', 'yes')
        keep, drop = poll.options.all()
        response = self.edit(poll, [{'id': keep.pk}, {'date': day(20).isoformat(), 'kind': 'day'}], title='Neu')
        self.assertRedirects(response, self.url('poll_detail', poll.pk))
        self.assertEqual(list(Vote.objects.values_list('option', flat=True)), [keep.pk])
        self.assertEqual(poll.options.count(), 2)
        # the person has not answered the new suggestion yet
        self.assertEqual(build_results(poll)['rows'][0]['cells'][1]['value'], '')

    def test_promises_to_participants_cannot_be_broken(self):
        poll = self.make_poll(results_public=False)
        self.guest_vote(poll, 'maybe')
        for field, change in (('results_public', {'results_public': 'on'}), ('access', {'access': 'login'}),
                              ('allow_maybe', {'allow_maybe': ''})):
            response = self.edit(poll, **change)
            self.assertIn(field, response.context['form'].errors)

    def test_edit_blocked_when_final(self):
        poll = self.make_poll()
        poll.final_option = poll.options.first()
        poll.save()
        self.client.force_login(self.owner)
        self.assertRedirects(self.client.get(self.url('edit_poll', poll.pk)), self.url('poll_detail', poll.pk))

    def test_other_users_have_no_access(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes')
        participant = poll.participants.get()
        for user in (self.colleague, self.admin):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url('poll_detail', poll.pk)).status_code, 404)
            self.assertEqual(self.client.get(self.url('edit_poll', poll.pk)).status_code, 404)
            for name, args in (('invite', [poll.pk]), ('finalize', [poll.pk]),
                               ('reopen', [poll.pk]), ('delete_participant', [poll.pk, participant.pk])):
                self.assertEqual(self.client.post(self.url(name, *args)).status_code, 404, name)
        self.assertEqual(poll.participants.count(), 1)

    def test_changes_need_post(self):
        poll = self.make_poll()
        self.client.force_login(self.owner)
        for name in ('invite', 'finalize', 'reopen'):
            self.assertEqual(self.client.get(self.url(name, poll.pk)).status_code, 405)

    def test_delete(self):
        poll = self.make_poll()
        self.client.force_login(self.colleague)
        self.assertEqual(self.client.post(self.url('delete_poll', poll.pk)).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.url('delete_poll', poll.pk)).status_code, 200)
        self.assertRedirects(self.client.post(self.url('delete_poll', poll.pk)), self.url('poll_list'))
        self.assertFalse(Poll.objects.exists())

    def test_admin_overview(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes', name='Geheime Person')
        self.client.force_login(self.colleague)
        self.assertEqual(self.client.get(self.url('poll_overview')).status_code, 302)
        self.client.force_login(self.admin)
        response = self.client.get(self.url('poll_overview'))
        self.assertContains(response, 'Fachkonferenz')
        self.assertContains(response, 'Erika Muster')
        self.assertNotContains(response, 'Geheime Person')
        self.assertRedirects(self.client.post(self.url('delete_poll', poll.pk)), self.url('poll_overview'))
        self.assertFalse(Poll.objects.exists())

    def test_delete_participant(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes')
        self.client.force_login(self.owner)
        self.client.post(self.url('delete_participant', poll.pk, poll.participants.get().pk))
        self.assertFalse(Vote.objects.exists())

    def test_list_shows_own_polls_and_participations(self):
        self.make_poll(access=Poll.ACCESS_LOGIN)
        self.client.force_login(self.colleague)
        self.assertNotContains(self.client.get(self.url('poll_list')), 'Fachkonferenz')
        Participant.objects.create(poll=Poll.objects.get(), user=self.colleague, invited=True)
        self.assertContains(self.client.get(self.url('poll_list')), 'fehlt noch')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.url('poll_list')), 'Fachkonferenz')


class VoteTests(TerminfinderTestCase):
    def test_internal_poll_needs_login(self):
        poll = self.make_poll(access=Poll.ACCESS_LOGIN)
        self.assertRedirects(self.client.get(self.vote_url(poll)),
                             f'{reverse("login")}?next={self.vote_url(poll)}', fetch_redirect_response=False)
        self.guest_vote(poll, 'yes')
        self.assertFalse(Participant.objects.exists())

    def test_vote_and_change_with_account(self):
        poll = self.make_poll(access=Poll.ACCESS_LOGIN)
        self.client.force_login(self.colleague)
        self.assertNotContains(self.client.get(self.vote_url(poll)), 'name="name"')
        self.client.post(self.vote_url(poll), self.answers(poll, 'yes', 'maybe', comment='gern früh'))
        self.client.post(self.vote_url(poll), self.answers(poll, 'no', 'yes'))
        participant = Participant.objects.get()
        self.assertEqual((participant.user, participant.name, participant.email, participant.comment),
                         (self.colleague, 'Max Beispiel', 'kollege@schule.example', ''))
        self.assertEqual(list(participant.votes.order_by('option__date').values_list('value', flat=True)),
                         ['no', 'yes'])

    def test_guest_gets_personal_link(self):
        poll = self.make_poll()
        response = self.guest_vote(poll, 'yes', email='Anna@Example.org')
        participant = Participant.objects.get()
        personal = self.url('personal_vote', participant.token)
        self.assertRedirects(response, personal, fetch_redirect_response=False)
        self.assertContains(self.client.get(personal), f'http://testserver{personal}')
        self.assertEqual(participant.email, 'anna@example.org')
        # missing selection counts as "no"
        self.assertEqual(sorted(participant.votes.values_list('value', flat=True)), ['no', 'yes'])
        self.assertEqual(mail.outbox[0].to, ['anna@example.org'])
        self.assertIn(f'https://testserver{personal}', mail.outbox[0].body)

        self.client.post(personal, self.answers(poll, 'maybe', 'maybe', name='Anna G.', email='anna@example.org'))
        participant.refresh_from_db()
        self.assertEqual(participant.name, 'Anna G.')
        self.assertEqual(set(participant.votes.values_list('value', flat=True)), {'maybe'})
        self.assertEqual(Participant.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)

    def test_without_address_no_mail(self):
        self.guest_vote(self.make_poll(), 'yes')
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(Participant.objects.count(), 1)

    def test_vote_is_saved_if_mail_fails(self):
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=OSError), \
                self.assertLogs('terminfinder', 'ERROR'):
            self.guest_vote(self.make_poll(), 'yes', email='anna@example.org')
        self.assertEqual(Vote.objects.count(), 2)

    def test_mails_to_one_address_are_limited(self):
        poll = self.make_poll()
        for number in range(5):
            self.guest_vote(poll, 'yes', name=f'Gast {number}', email='opfer@example.org')
        self.assertEqual(Participant.objects.count(), 5)
        self.assertEqual(len(mail.outbox), 3)

    @mock.patch('terminfinder.views.VOTE_RATELIMIT_IP', '2/m')
    def test_votes_per_ip_are_limited(self):
        poll = self.make_poll()
        codes = [self.guest_vote(poll, 'yes', name=f'Gast {n}').status_code for n in range(3)]
        self.assertEqual(codes, [302, 302, 429])
        self.assertEqual(Participant.objects.count(), 2)

    def test_invalid_answers(self):
        poll = self.make_poll(allow_maybe=False)
        for values, data in ((['maybe'], {}), ([], {}), (['yes'], {'name': ''}), (['yes'], {'website': 'x'}),
                             (['yes'], {'name': 'https://spam.example'}), (['yes'], {'email': 'kaputt'})):
            with self.subTest(values=values, data=data):
                response = self.guest_vote(poll, *values, **data)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['form'].errors)
        self.assertFalse(Participant.objects.exists())

    def test_same_name_is_rejected_only_if_names_are_visible(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes')
        self.assertIn('name', self.guest_vote(poll, 'yes', name='anna  gast').context['form'].errors)
        hidden = self.make_poll(results_public=False)
        self.guest_vote(hidden, 'yes')
        self.assertEqual(self.guest_vote(hidden, 'yes').status_code, 302)

    def test_no_votes_after_the_end(self):
        closed = [self.make_poll(deadline=day(-1)), self.make_poll(offsets=(-2,)), self.make_poll()]
        closed[2].final_option = closed[2].options.first()
        closed[2].save()
        for poll in closed:
            self.assertNotContains(self.client.get(self.vote_url(poll)), 'Antwort absenden')
            self.guest_vote(poll, 'yes')
        self.assertFalse(Participant.objects.exists())
        self.assertTrue(self.make_poll(deadline=day(0)).is_open)

    def test_hidden_results(self):
        poll = self.make_poll(results_public=False)
        self.guest_vote(poll, 'yes', name='Geheime Person', comment='privat')
        personal = self.url('personal_vote', Participant.objects.get().token)
        self.assertNotContains(self.client.get(self.vote_url(poll)), 'Geheime Person')
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.url('poll_detail', poll.pk)), 'Geheime Person')
        self.client.logout()
        Poll.objects.update(deadline=day(-1))
        self.assertContains(self.client.get(personal), 'Meine Antworten')

    def test_addresses_are_never_shown_to_others(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes', email='privat@example.org')
        response = self.client.get(self.vote_url(poll))
        self.assertContains(response, 'Anna Gast')
        self.assertNotContains(response, 'privat@example.org')
        self.assertNotContains(response, Participant.objects.get().token)

    def test_user_input_is_escaped(self):
        poll = self.make_poll(description='<script>alert(1)</script> https://schule.example')
        self.guest_vote(poll, 'yes', comment='<img src=x>')
        response = self.client.get(self.vote_url(poll))
        self.assertNotContains(response, '<script>alert')
        self.assertNotContains(response, '<img src=x>')

    def test_best_option(self):
        poll = self.make_poll(offsets=(7, 8, 9))
        self.guest_vote(poll, 'yes', 'yes', 'no', name='A')
        self.guest_vote(poll, 'maybe', 'no', 'yes', name='B')
        results = build_results(poll)
        self.assertEqual([c['best'] for c in results['columns']], [True, False, False])
        self.assertEqual(results['ranking'][0]['option'], poll.options.first())


class InvitationTests(TerminfinderTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)

    def invite(self, poll, users=(), emails=''):
        return self.client.post(self.url('invite', poll.pk), {'users': [u.pk for u in users], 'emails': emails})

    def test_invite_colleagues_and_guests(self):
        poll = self.make_poll()
        self.invite(poll, [self.colleague], 'eltern@example.org, Eltern@example.org\nzwei@example.org')
        self.assertEqual([m.to for m in mail.outbox],
                         [['kollege@schule.example'], ['eltern@example.org'], ['zwei@example.org']])
        self.assertEqual(mail.outbox[0].from_email, 'noreply@schule.example')
        self.assertEqual(mail.outbox[0].reply_to, ['lehrer@schule.example'])
        for participant in poll.participants.all():
            sent = next(m for m in mail.outbox if m.to == [participant.email])
            self.assertIn(self.url('personal_vote', participant.token), sent.body)
        # nobody is invited twice
        self.assertIn('Bitte mindestens eine Person',
                      self.invite(poll, emails='eltern@example.org').content.decode())
        self.assertIn('users', self.invite(poll, [self.colleague]).context['invite_form'].errors)
        self.assertEqual(len(mail.outbox), 3)

    def test_internal_poll_ignores_addresses_and_uses_the_common_link(self):
        poll = self.make_poll(access=Poll.ACCESS_LOGIN)
        self.invite(poll, [self.colleague], 'fremd@example.org')
        self.assertEqual([m.to for m in mail.outbox], [['kollege@schule.example']])
        self.assertIn(self.vote_url(poll), mail.outbox[0].body)
        self.assertRedirects(self.client.get(self.url('personal_vote', poll.participants.get().token)),
                             self.vote_url(poll))

    def test_invalid_invitations(self):
        poll = self.make_poll()
        no_mail = self.make_teacher('ohnemail', email='')
        for users, emails in (([], ''), ([], 'kaputt'), ([self.pupil], ''), ([self.owner], ''), ([no_mail], '')):
            response = self.invite(poll, users, emails)
            self.assertTrue(response.context['invite_form'].errors)
        self.assertFalse(poll.participants.exists())

    def test_address_from_profile(self):
        user = self.make_teacher('profil', email='')
        UserProfile.objects.create(abbr='PRO', email='profil@schule.example', user=user)
        self.invite(self.make_poll(), [user])
        self.assertEqual(mail.outbox[0].to, ['profil@schule.example'])

    def test_answer_of_invited_people(self):
        poll = self.make_poll()
        self.invite(poll, [self.colleague], 'eltern@example.org')
        self.client.logout()
        guest = poll.participants.get(user=None)
        colleague = poll.participants.get(user=self.colleague)
        self.client.post(self.url('personal_vote', guest.token), self.answers(poll, 'yes', name='Eltern', email='x@y.de'))
        self.client.post(self.url('personal_vote', colleague.token), self.answers(poll, 'yes', name='Fremd'))
        guest.refresh_from_db()
        colleague.refresh_from_db()
        self.assertEqual((guest.name, guest.email), ('Eltern', 'eltern@example.org'))
        self.assertEqual(colleague.name, 'Max Beispiel')
        self.assertEqual(poll.participants.count(), 2)

    def test_reminder(self):
        poll = self.make_poll()
        self.invite(poll, [self.colleague], 'eltern@example.org')
        answered = poll.participants.get(user=self.colleague)
        self.client.post(self.url('personal_vote', answered.token), self.answers(poll, 'yes'))
        mail.outbox.clear()
        # not on the day of the invitation ...
        self.client.post(self.url('send_mails', poll.pk, 'reminder'))
        self.assertEqual(len(mail.outbox), 0)
        # ... later once, and only to people who have not voted
        poll.participants.update(invited_at=timezone.now() - timedelta(days=2))
        self.client.post(self.url('send_mails', poll.pk, 'reminder'))
        self.client.post(self.url('send_mails', poll.pk, 'reminder'))
        self.assertEqual([m.to for m in mail.outbox], [['eltern@example.org']])
        self.assertIn('Erinnerung', mail.outbox[0].subject)

    def test_failed_invitation_can_be_sent_later_on(self):
        poll = self.make_poll()
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=OSError), \
                self.assertLogs('terminfinder', 'ERROR'):
            response = self.client.post(self.url('invite', poll.pk), {'emails': 'eltern@example.org'}, follow=True)
        self.assertContains(response, 'Nicht verschickt: eltern@example.org')
        self.assertContains(response, 'Einladung nicht verschickt')
        self.assertContains(response, 'Fehlende Einladungen verschicken (1)')
        self.client.post(self.url('send_mails', poll.pk, 'reminder'))
        self.assertEqual(len(mail.outbox), 0)
        self.client.post(self.url('send_mails', poll.pk, 'invitation'))
        self.client.post(self.url('send_mails', poll.pk, 'invitation'))
        self.assertEqual([m.subject for m in mail.outbox], ['Terminabstimmung: Fachkonferenz'])
        self.assertNotContains(self.client.get(self.url('poll_detail', poll.pk)), 'Fehlende Einladungen')

    def test_new_invitations_do_not_include_earlier_failures(self):
        poll = self.make_poll()
        Participant.objects.create(poll=poll, email='kaputt@example.org', invited=True)
        self.invite(poll, emails='neu@example.org')
        self.assertEqual([m.to for m in mail.outbox], [['neu@example.org']])

    def test_aborted_run_does_not_invite_twice(self):
        poll = self.make_poll()
        # the web server stops the request while the second mail is being sent
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=[1, SystemExit]), \
                self.assertRaises(SystemExit):
            self.invite(poll, emails='a@example.org b@example.org c@example.org')
        # nobody knows whether the second mail has been sent, so only the third one is missing
        missing = poll.participants.get(invited_at=None)
        self.client.post(self.url('send_mails', poll.pk, 'invitation'))
        self.assertEqual([m.to for m in mail.outbox], [[missing.email]])

    def test_mail_server_not_reachable(self):
        poll = self.make_poll()
        with mock.patch('django.core.mail.backends.locmem.EmailBackend.open', side_effect=OSError), \
                self.assertLogs('terminfinder', 'ERROR'):
            response = self.invite(poll, emails='eltern@example.org')
        self.assertRedirects(response, self.url('poll_detail', poll.pk))
        self.assertIsNone(poll.participants.get().invited_at)

    def test_no_mails_after_the_end(self):
        poll = self.make_poll(deadline=day(-1))
        Participant.objects.create(poll=poll, email='eltern@example.org', invited=True)
        for kind in ('invitation', 'reminder', 'final'):
            self.client.post(self.url('send_mails', poll.pk, kind))
        self.invite(poll, [self.colleague])
        self.assertEqual(len(mail.outbox), 0)


class MailBatchTests(TerminfinderTestCase):
    """Mails to many people are sent in batches (mails.js or one batch per click)."""

    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.poll = self.make_poll()

    def add_people(self, count, **data):
        return [Participant.objects.create(poll=self.poll, email=f'p{number}@example.org', invited=True, **data)
                for number in range(count)]

    def send(self, kind='invitation', after=0):
        response = self.client.post(self.url('send_mails', self.poll.pk, kind), {'after': after},
                                    headers={'Accept': 'application/json'})
        return response.json()

    def recipients(self):
        return [m.to[0] for m in mail.outbox]

    def test_page_continues_after_the_first_batch(self):
        emails = [f'p{number}@example.org' for number in range(23)]
        response = self.client.post(self.url('invite', self.poll.pk), {'emails': ' '.join(emails)}, follow=True)
        self.assertEqual(len(mail.outbox), 10)
        run = response.context['mail_run']
        self.assertEqual((run['kind'], run['sent'], run['remaining']), ('invitation', 10, 13))
        self.assertContains(response, 'id="mail-continue"')
        result = self.send(after=run['after'])
        self.assertEqual((result['sent'], result['remaining']), (10, 3))
        result = self.send(after=result['after'])
        self.assertEqual((result['sent'], result['remaining'], result['error']), (3, 0, None))
        self.assertEqual(sorted(self.recipients()), sorted(emails))
        # opening the page again does not start anything
        self.assertNotContains(self.client.get(self.url('poll_detail', self.poll.pk)), 'id="mail-continue"')

    def test_without_javascript(self):
        self.add_people(12)
        url = self.url('send_mails', self.poll.pk, 'invitation')
        run = self.client.post(url, follow=True).context['mail_run']
        response = self.client.post(url, {'after': run['after']}, follow=True)
        self.assertContains(response, '2 Einladungen wurden verschickt.')
        self.assertIsNone(response.context['mail_run'])
        self.assertEqual(len(set(self.recipients())), 12)

    def test_run_does_not_start_much_later(self):
        self.add_people(12)
        url = self.url('send_mails', self.poll.pk, 'invitation')
        self.client.post(url)
        session = self.client.session
        session['terminfinder_mail_run'] = {**session['terminfinder_mail_run'], 'time': 0}
        session.save()
        self.assertIsNone(self.client.get(self.url('poll_detail', self.poll.pk)).context['mail_run'])

    def test_batch_ends_after_some_seconds(self):
        self.add_people(5)
        with mock.patch('terminfinder.mail.time.monotonic', side_effect=[0, 1, 15, 21]):
            result = self.send()
        self.assertEqual((result['sent'], result['remaining']), (2, 3))

    def test_failed_mails_are_skipped_in_this_run_only(self):
        people = self.add_people(2)
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=[OSError, 1]), \
                self.assertLogs('terminfinder', 'ERROR'):
            result = self.send()
        self.assertEqual((result['sent'], result['failed'], result['remaining']), (1, ['p0@example.org'], 0))
        self.assertEqual(self.send(after=result['after'])['sent'], 0)
        self.assertEqual(self.send()['sent'], 1)
        self.assertEqual(self.recipients(), [people[0].email])

    def test_throttling(self):
        people = self.add_people(3)
        error = GraphMailError('slow down', status=429, retry_after=45)
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=[1, error]), \
                self.assertLogs('terminfinder', 'WARNING'):
            result = self.send()
        self.assertEqual((result['sent'], result['failed'], result['remaining'], result['wait']), (1, [], 2, 45))
        self.assertEqual(result['after'], people[0].pk)
        self.assertEqual(self.send(after=result['after'])['sent'], 2)

    def test_second_tab_does_not_send_the_same_mail(self):
        person, = self.add_people(1)

        def other_tab(poll, kind, group):
            Participant.objects.filter(pk=person.pk).update(invited_at=timezone.now())
            return _reserve(poll, kind, group)

        with mock.patch('terminfinder.mail._reserve', other_tab):
            result = self.send()
        self.assertEqual((result['sent'], result['failed'], result['remaining']), (0, [], 0))
        self.assertEqual(len(mail.outbox), 0)

    def test_failed_reminder_keeps_the_time_of_the_last_one(self):
        before = timezone.now() - timedelta(days=2)
        person, = self.add_people(1, invited_at=before, reminded_at=before)
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=OSError), \
                self.assertLogs('terminfinder', 'ERROR'):
            self.send('reminder')
        person.refresh_from_db()
        self.assertEqual(person.reminded_at, before)
        self.assertEqual(self.send('reminder')['sent'], 1)
        self.assertIn('Erinnerung', mail.outbox[0].subject)

    def test_only_the_owner_can_send(self):
        self.add_people(1)
        url = self.url('send_mails', self.poll.pk, 'invitation')
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(self.url('send_mails', self.poll.pk, 'x')).status_code, 404)
        for user, status in ((self.colleague, 404), (self.admin, 404), (self.pupil, 403)):
            self.client.force_login(user)
            self.assertEqual(self.client.post(url).status_code, status)
        self.client.logout()
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertEqual(len(mail.outbox), 0)


class FinalDateTests(TerminfinderTestCase):
    def finalize(self, poll, option, **data):
        self.client.force_login(self.owner)
        return self.client.post(self.url('finalize', poll.pk), {'option': option.pk, **data})

    def test_finalize_informs_everybody_once(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes', email='anna@example.org')
        Participant.objects.create(poll=poll, email='Anna@example.org', invited=True)
        Participant.objects.create(poll=poll, email='offen@example.org', invited=True)
        self.guest_vote(poll, 'yes', name='Ohne Mail')
        mail.outbox.clear()
        option = poll.options.first()
        self.finalize(poll, option, notify='1')
        self.finalize(poll, option, notify='1')
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ['anna@example.org', 'offen@example.org'])
        self.assertIn('7. Stunde', mail.outbox[0].body)
        name, content, mimetype = mail.outbox[0].attachments[0]
        self.assertEqual((name, mimetype), ('termin.ics', 'text/calendar'))
        self.assertContains(self.client.get(self.vote_url(poll)), 'Der Termin steht fest')

    def test_without_notification_and_reopen(self):
        poll = self.make_poll()
        self.guest_vote(poll, 'yes', email='anna@example.org')
        mail.outbox.clear()
        self.finalize(poll, poll.options.first())
        self.assertEqual(len(mail.outbox), 0)
        self.client.post(self.url('reopen', poll.pk))
        poll.refresh_from_db()
        self.assertTrue(poll.is_open)

    def test_missing_mails_can_be_sent_later_on(self):
        poll = self.make_poll()
        for address in ('a@example.org', 'b@example.org', 'B@example.org'):
            Participant.objects.create(poll=poll, email=address, invited=True)
        with mock.patch('terminfinder.mail.EmailMessage.send', side_effect=[1, OSError]), \
                self.assertLogs('terminfinder', 'ERROR'):
            self.finalize(poll, poll.options.first(), notify='1')
        page = self.client.get(self.url('poll_detail', poll.pk))
        self.assertContains(page, 'Noch nicht per E-Mail informiert (1 von 2)')
        self.assertContains(page, 'Fehlende informieren (1)')
        for _ in range(2):
            self.client.post(self.url('send_mails', poll.pk, 'final'))
        self.assertEqual([m.to for m in mail.outbox], [['b@example.org']])
        self.assertContains(self.client.get(self.url('poll_detail', poll.pk)), 'sind informiert (2)')

    def test_many_people_and_new_date(self):
        poll = self.make_poll()
        for number in range(12):
            Participant.objects.create(poll=poll, email=f'p{number}@example.org', invited=True)
        first, second = poll.options.all()
        self.finalize(poll, first, notify='1')
        self.assertEqual(len(mail.outbox), 10)
        self.client.post(self.url('reopen', poll.pk))
        # the rest of the first run is obsolete
        response = self.client.post(self.url('send_mails', poll.pk, 'final'), headers={'Accept': 'application/json'})
        self.assertIn('nicht mehr festgelegt', response.json()['error'])
        mail.outbox.clear()
        self.finalize(poll, second, notify='1')
        self.client.post(self.url('send_mails', poll.pk, 'final'))
        self.assertEqual(len({m.to[0] for m in mail.outbox}), 12)
        self.assertEqual(len(mail.outbox), 12)
        self.assertTrue(all(str(second) in m.body for m in mail.outbox))

    def test_inform_later_on(self):
        poll = self.make_poll()
        Participant.objects.create(poll=poll, email='a@example.org', invited=True)
        self.finalize(poll, poll.options.first())
        self.assertContains(self.client.get(self.url('poll_detail', poll.pk)), 'Alle informieren (1)')
        self.assertEqual(len(mail.outbox), 0)

    def test_foreign_option_is_rejected(self):
        poll, other = self.make_poll(), self.make_poll()
        self.finalize(poll, other.options.first())
        self.client.post(self.url('finalize', poll.pk), {'option': 'x'})
        self.client.post(self.url('finalize', poll.pk))
        poll.refresh_from_db()
        self.assertIsNone(poll.final_option)

    def ics(self, **option):
        poll = Poll.objects.create(title='Konferenz; Teil 1, äöü ' + 'x' * 80, created_by=self.owner,
                                   description='Zeile 1\nZeile 2')
        poll.final_option = TimeOption.objects.create(poll=poll, **option)
        content = build_ics(poll, 'https://schule.example/x')
        self.assertTrue(all(len(line.encode()) <= 75 for line in content.split('\r\n')))
        return content.replace('\r\n ', '')

    def test_ics_contents(self):
        winter, summer = timezone.datetime(2027, 1, 12).date(), timezone.datetime(2027, 7, 1).date()
        content = self.ics(date=winter, kind='time', start=time(14, 30), end=time(16, 0))
        self.assertIn('DTSTART:20270112T133000Z\r\nDTEND:20270112T150000Z', content)
        self.assertIn('SUMMARY:Konferenz\\; Teil 1\\, äöü', content)
        self.assertIn('DESCRIPTION:Zeile 1\\nZeile 2', content)
        content = self.ics(date=summer, kind='time', start=time(14, 30))
        self.assertIn('DTSTART:20270701T123000Z\r\nDTEND:20270701T133000Z', content)
        content = self.ics(date=winter, kind='lesson', lesson=7)
        self.assertIn('DTSTART;VALUE=DATE:20270112\r\nDTEND;VALUE=DATE:20270113', content)
        self.assertIn('(7. Stunde)', content)

    def test_ics_download(self):
        poll = self.make_poll(access=Poll.ACCESS_LOGIN)
        url = self.url('poll_ics', poll.token)
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.colleague)
        self.assertEqual(self.client.get(url).status_code, 404)
        Poll.objects.update(final_option=poll.options.first())
        response = self.client.get(url)
        self.assertEqual(response['Content-Type'], 'text/calendar; charset=utf-8')


class CleanupTests(TerminfinderTestCase):
    def setUp(self):
        super().setUp()
        self.expired = self.make_poll(offsets=(-60, -31))
        self.recent = self.make_poll(offsets=(-60, -30))

    def test_expired_polls_are_hidden_immediately(self):
        self.assertEqual(list(Poll.objects.active()), [self.recent])
        participant = Participant.objects.create(poll=self.expired, name='A')
        CleanupRun.objects.create(pk=1, last_run=day(0))
        self.assertEqual(self.client.get(self.vote_url(self.expired)).status_code, 404)
        self.assertEqual(self.client.get(self.url('personal_vote', participant.token)).status_code, 404)
        self.assertEqual(self.expired.delete_date, day(0))
        self.assertEqual(self.recent.delete_date, day(1))

    def test_start_page_deletes_once_a_day(self):
        Participant.objects.create(poll=self.expired, name='A')
        self.client.get(reverse('edutools_home'))
        self.assertEqual(list(Poll.objects.all()), [self.recent])
        self.assertFalse(Participant.objects.exists())
        late = self.make_poll(offsets=(-40,))
        self.client.get(reverse('edutools_home'))
        self.assertTrue(Poll.objects.filter(pk=late.pk).exists())
        CleanupRun.objects.update(last_run=day(-1))
        self.client.get(reverse('edutools_home'))
        self.assertFalse(Poll.objects.filter(pk=late.pk).exists())

    def test_only_a_read_if_already_done(self):
        run_daily_cleanup()
        with self.assertNumQueries(1):
            run_daily_cleanup()

    def test_error_does_not_break_the_page_and_is_retried(self):
        with mock.patch('terminfinder.cleanup.delete_expired_polls', side_effect=RuntimeError), \
                self.assertLogs('terminfinder', 'ERROR'):
            self.assertEqual(self.client.get(reverse('edutools_home')).status_code, 200)
        self.assertFalse(CleanupRun.objects.exists())
        run_daily_cleanup()
        self.assertEqual(Poll.objects.count(), 1)

    def test_command(self):
        out = StringIO()
        call_command('delete_expired_polls', '--dry-run', stdout=out)
        self.assertIn('1 Umfragen würden', out.getvalue())
        self.assertEqual(Poll.objects.count(), 2)
        call_command('delete_expired_polls', stdout=out)
        self.assertEqual(list(Poll.objects.all()), [self.recent])
