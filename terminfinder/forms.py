import json
import re
from datetime import datetime, timedelta

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from appointment.forms import validate_plain_text

from .models import MAX_LESSON, Participant, Poll, TimeOption, Vote
from .people import teachers, user_abbr, user_email, user_name

MAX_OPTIONS = 60
MAX_INVITATIONS = 100
MAX_DAYS_AHEAD = 730


class PollForm(forms.ModelForm):
    # Filled by static/terminfinder/poll_form.js: [{"id": 5}, {"date": "2027-01-12", "kind": "lesson", "lesson": 7}, …]
    options_json = forms.CharField(widget=forms.HiddenInput, required=False)

    class Meta:
        model = Poll
        fields = ['title', 'description', 'access', 'results_public', 'allow_maybe', 'deadline']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'z. B. Fachkonferenz Mathematik'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'access': forms.RadioSelect,
            'results_public': forms.CheckboxInput(attrs={'class': 'form-check-input', 'role': 'switch'}),
            'allow_maybe': forms.CheckboxInput(attrs={'class': 'form-check-input', 'role': 'switch'}),
            'deadline': forms.DateInput(attrs={'class': 'form-control', 'type': 'date'}, format='%Y-%m-%d'),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.existing = {option.pk: option for option in self.instance.options.all()} if self.instance.pk else {}
        self.initial['options_json'] = json.dumps([
            {
                'id': option.pk,
                'date': option.date.isoformat(),
                'kind': option.kind,
                'lesson': option.lesson,
                'start': f'{option.start:%H:%M}' if option.start else '',
                'end': f'{option.end:%H:%M}' if option.end else '',
                'votes': option.votes.exclude(value=Vote.NO).count(),
            }
            for option in self.existing.values()
        ])

    @staticmethod
    def _parse_option(item):
        """Build an unsaved TimeOption from untrusted data. Raises ValueError, TypeError or KeyError."""
        option = TimeOption(date=datetime.strptime(item['date'], '%Y-%m-%d').date(), kind=item['kind'])
        if option.kind == TimeOption.KIND_LESSON:
            option.lesson = int(item['lesson'])
            if not 1 <= option.lesson <= MAX_LESSON:
                raise ValueError
        elif option.kind == TimeOption.KIND_TIME:
            option.start = datetime.strptime(item['start'], '%H:%M').time()
            if item.get('end'):
                option.end = datetime.strptime(item['end'], '%H:%M').time()
        elif option.kind != TimeOption.KIND_DAY:
            raise ValueError
        return option

    def clean_options_json(self):
        invalid = ValidationError('Die Terminvorschläge konnten nicht gelesen werden.')
        try:
            items = json.loads(self.cleaned_data['options_json'] or '[]')
        except ValueError:
            raise invalid
        if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
            raise invalid
        if not items:
            raise ValidationError('Bitte mindestens einen Termin vorschlagen.')
        if len(items) > MAX_OPTIONS:
            raise ValidationError(f'Es sind höchstens {MAX_OPTIONS} Terminvorschläge möglich.')

        today = timezone.localdate()
        kept, new, keys = [], [], set()
        for item in items:
            if item.get('id'):
                option = next((o for pk, o in self.existing.items() if pk == item['id']), None)
                if option is None:
                    raise invalid
                target = kept
            else:
                try:
                    option = self._parse_option(item)
                except (KeyError, TypeError, ValueError, OverflowError):
                    raise invalid
                if option.date < today:
                    raise ValidationError(f'{option} liegt in der Vergangenheit.')
                if option.date > today + timedelta(days=MAX_DAYS_AHEAD):
                    raise ValidationError(f'{option} liegt zu weit in der Zukunft.')
                if option.end and option.end <= option.start:
                    raise ValidationError(f'{option}: Das Ende muss nach dem Beginn liegen.')
                target = new
            if option.key not in keys:
                keys.add(option.key)
                target.append(option)
        self.kept_options, self.new_options = kept, new
        return self.cleaned_data['options_json']

    def clean_deadline(self):
        deadline = self.cleaned_data['deadline']
        if deadline and 'deadline' in self.changed_data and deadline < timezone.localdate():
            raise ValidationError('Die Frist liegt in der Vergangenheit.')
        return deadline

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        last_date = max(option.date for option in self.kept_options + self.new_options)
        if cleaned.get('deadline') and cleaned['deadline'] > last_date:
            self.add_error('deadline', 'Die Frist liegt nach dem letzten vorgeschlagenen Termin.')
        if self.instance.pk:
            self._check_changes(cleaned)
        return cleaned

    def _check_changes(self, cleaned):
        """Settings people relied on when they answered cannot be changed to their disadvantage."""
        people = Participant.objects.filter(poll=self.instance)
        if 'access' in self.changed_data and cleaned.get('access') == Poll.ACCESS_LOGIN \
                and people.filter(user__isnull=True).exists():
            self.add_error('access', 'Es nehmen schon Personen ohne eduTools-Konto teil oder sind eingeladen.')
        if 'results_public' in self.changed_data and cleaned.get('results_public') \
                and people.filter(responded_at__isnull=False).exists():
            self.add_error('results_public', 'Es wurde schon abgestimmt mit der Zusage, dass die Antworten '
                                             'nicht für alle sichtbar sind.')
        if 'allow_maybe' in self.changed_data and not cleaned.get('allow_maybe') \
                and Vote.objects.filter(participant__poll=self.instance, value=Vote.MAYBE).exists():
            self.add_error('allow_maybe', 'Es gibt schon Antworten mit „Vielleicht“.')

    @transaction.atomic
    def save(self, commit=True):
        poll = super().save()
        poll.options.exclude(pk__in=[option.pk for option in self.kept_options]).delete()
        for option in self.new_options:
            option.poll = poll
        TimeOption.objects.bulk_create(self.new_options)
        return poll


class VoteForm(forms.Form):
    """The answers of one person: one group of radio buttons per suggestion."""
    # Honeypot: hidden from humans via CSS, bots tend to fill every field.
    website = forms.CharField(required=False, label='Bitte leer lassen',
                              widget=forms.TextInput(attrs={'tabindex': '-1', 'autocomplete': 'off'}))

    def __init__(self, *args, poll, participant=None, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.poll, self.participant, self.user = poll, participant, user
        self.options = list(poll.options.all())
        # people with an account are known by their account
        self.has_identity = user is None
        if self.has_identity:
            self.fields['name'] = forms.CharField(
                label='Name', max_length=100, validators=[validate_plain_text],
                initial=participant.name if participant else '',
                widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'name'}))
            if not (participant and participant.invited):
                self.fields['email'] = forms.EmailField(
                    label='E-Mail (freiwillig)', required=False, max_length=254,
                    initial=participant.email if participant else '',
                    widget=forms.EmailInput(attrs={'class': 'form-control', 'autocomplete': 'email'}),
                    help_text='Für den Link zum Ändern der Antworten und die Nachricht, wenn der Termin feststeht.')
        choices = [c for c in Vote.VALUE_CHOICES if poll.allow_maybe or c[0] != Vote.MAYBE]
        votes = {vote.option_id: vote.value for vote in participant.votes.all()} if participant else {}
        for option in self.options:
            self.fields[f'option_{option.pk}'] = forms.ChoiceField(
                label=str(option), choices=choices, required=False, initial=votes.get(option.pk),
                widget=forms.RadioSelect(attrs={'class': 'btn-check', 'autocomplete': 'off'}))
        self.fields['comment'] = forms.CharField(
            label='Kommentar (freiwillig)', required=False, max_length=300,
            initial=participant.comment if participant else '',
            widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'z. B. erst ab 14 Uhr'}))

    def option_fields(self):
        return [(option, self[f'option_{option.pk}']) for option in self.options]

    def clean_name(self):
        name = ' '.join(self.cleaned_data['name'].split())
        # only checked if the names are visible anyway
        if self.poll.results_public:
            others = self.poll.participants.filter(name__iexact=name, responded_at__isnull=False)
            if self.participant:
                others = others.exclude(pk=self.participant.pk)
            if others.exists():
                raise ValidationError('Unter diesem Namen wurde schon abgestimmt. Zum Ändern bitte den persönlichen '
                                      'Link verwenden, sonst den Namen ergänzen.')
        return name

    def clean_email(self):
        return self.cleaned_data['email'].lower()

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('website'):
            raise ValidationError('Die Antwort konnte nicht verarbeitet werden.')
        if not self.errors and not any(cleaned.get(f'option_{option.pk}') for option in self.options):
            raise ValidationError('Bitte mindestens bei einem Termin eine Antwort auswählen.')
        return cleaned

    def save(self):
        # All queries come before the transaction: SQLite waits for other writers only if a transaction
        # starts with a write, otherwise simultaneous votes fail with "database is locked".
        participant = self.participant
        if self.user is not None:
            identity = {'name': user_name(self.user)[:100], 'email': user_email(self.user)}
            if participant is None:
                # two simultaneous requests of the same person must not create two participations
                participant, _ = Participant.objects.get_or_create(poll=self.poll, user=self.user, defaults=identity)
            participant.name, participant.email = identity['name'], identity['email']
        else:
            participant = participant or Participant(poll=self.poll)
            participant.name = self.cleaned_data['name']
            participant.email = self.cleaned_data.get('email', participant.email)
        participant.comment = self.cleaned_data['comment']
        participant.responded_at = participant.responded_at or timezone.now()
        with transaction.atomic():
            participant.save()
            participant.votes.all().delete()
            # suggestions without a selection count as "no" (the page says so)
            Vote.objects.bulk_create([
                Vote(participant=participant, option=option,
                     value=self.cleaned_data[f'option_{option.pk}'] or Vote.NO)
                for option in self.options
            ])
        return participant


class InviteForm(forms.Form):
    users = forms.ModelMultipleChoiceField(queryset=None, required=False, label='Kollegium')
    emails = forms.CharField(
        required=False, label='E-Mail-Adressen', max_length=10000,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3,
                                     'placeholder': 'eine Adresse pro Zeile oder durch Komma getrennt'}))

    def __init__(self, *args, poll, **kwargs):
        super().__init__(*args, **kwargs)
        self.poll = poll
        known = poll.participants.filter(user__isnull=False).values('user')
        self.fields['users'].queryset = teachers().exclude(pk=poll.created_by_id).exclude(pk__in=known)
        if poll.needs_login:
            del self.fields['emails']

    def colleagues(self):
        selected = set(self.data.getlist('users')) if self.is_bound else set()
        return [
            {'user': user, 'name': user_name(user), 'abbr': user_abbr(user), 'email': user_email(user),
             'checked': str(user.pk) in selected}
            for user in self.fields['users'].queryset
        ]

    def clean_users(self):
        users = self.cleaned_data['users']
        missing = [user_name(user) for user in users if not user_email(user)]
        if missing:
            raise ValidationError(f'Keine E-Mail-Adresse hinterlegt: {", ".join(missing)}')
        return users

    def clean_emails(self):
        addresses = [a.lower() for a in re.split(r'[\s,;]+', self.cleaned_data['emails']) if a]
        invalid = []
        for address in addresses:
            try:
                validate_email(address)
            except ValidationError:
                invalid.append(address)
        if invalid:
            raise ValidationError(f'Keine gültige E-Mail-Adresse: {", ".join(invalid[:5])}')
        known = {e.lower() for e in self.poll.participants.filter(invited=True).values_list('email', flat=True)}
        return [a for a in dict.fromkeys(addresses) if a not in known]

    def clean(self):
        cleaned = super().clean()
        if self.errors:
            return cleaned
        count = len(cleaned['users']) + len(cleaned.get('emails', []))
        if not count:
            raise ValidationError('Bitte mindestens eine Person auswählen, die noch nicht eingeladen ist.')
        if count > MAX_INVITATIONS:
            raise ValidationError(f'Bitte höchstens {MAX_INVITATIONS} Personen auf einmal einladen.')
        return cleaned

    @transaction.atomic
    def save(self):
        new = [Participant(poll=self.poll, user=user, name=user_name(user)[:100], email=user_email(user), invited=True)
               for user in self.cleaned_data['users']]
        addresses = {participant.email.lower() for participant in new}
        new += [Participant(poll=self.poll, email=address, invited=True)
                for address in self.cleaned_data.get('emails', []) if address not in addresses]
        return Participant.objects.bulk_create(new)
