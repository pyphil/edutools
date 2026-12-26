import secrets
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.db.models import Max, Q
from django.utils import timezone
from django.utils.formats import date_format

# Polls are deleted this many days after the last suggested date
RETENTION_DAYS = 30
MAX_LESSON = 11


def make_token():
    return secrets.token_urlsafe(24)


def retention_cutoff(days=RETENTION_DAYS):
    """Polls whose last suggested date is before this day are expired."""
    return timezone.localdate() - timedelta(days=days)


class PollQuerySet(models.QuerySet):
    def expired(self, days=RETENTION_DAYS):
        cutoff = retention_cutoff(days)
        return self.annotate(last_option_date=Max('options__date')).filter(
            Q(last_option_date__lt=cutoff) | Q(last_option_date__isnull=True, created__date__lt=cutoff)
        )

    def active(self):
        """Expired polls are never shown, even if they have not been deleted yet."""
        return self.exclude(pk__in=Poll.objects.expired().values('pk'))


class Poll(models.Model):
    ACCESS_LOGIN = 'login'
    ACCESS_OPEN = 'open'
    ACCESS_CHOICES = [
        (ACCESS_LOGIN, 'Nur mit eduTools-Konto'),
        (ACCESS_OPEN, 'Alle mit dem Link'),
    ]

    title = models.CharField('Titel', max_length=150)
    description = models.TextField('Beschreibung', blank=True, max_length=2000)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='terminfinder_polls')
    created = models.DateTimeField(auto_now_add=True)
    token = models.CharField(max_length=64, unique=True, default=make_token, editable=False)
    access = models.CharField('Teilnahme', max_length=10, choices=ACCESS_CHOICES, default=ACCESS_LOGIN)
    allow_maybe = models.BooleanField('Antwort „Vielleicht“ anbieten', default=True)
    results_public = models.BooleanField('Teilnehmende sehen alle Antworten', default=True)
    deadline = models.DateField('Abstimmen bis', null=True, blank=True)
    final_option = models.ForeignKey('TimeOption', on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='+', verbose_name='Finaler Termin')

    objects = PollQuerySet.as_manager()

    class Meta:
        verbose_name = 'Terminumfrage'
        verbose_name_plural = 'Terminumfragen'
        ordering = ['-created']

    def __str__(self):
        return self.title

    @property
    def last_date(self):
        return max((option.date for option in self.options.all()), default=None)

    @property
    def delete_date(self):
        """The day from which on the poll is no longer available."""
        base = self.last_date or timezone.localdate(self.created)
        return base + timedelta(days=RETENTION_DAYS + 1)

    @property
    def is_open(self):
        """Votes are accepted until the deadline (inclusive) and as long as no final date is set."""
        today = timezone.localdate()
        if self.final_option_id or (self.deadline and self.deadline < today):
            return False
        last_date = self.last_date
        return last_date is not None and last_date >= today

    @property
    def needs_login(self):
        return self.access == self.ACCESS_LOGIN


class TimeOption(models.Model):
    KIND_LESSON = 'lesson'
    KIND_TIME = 'time'
    KIND_DAY = 'day'
    KIND_CHOICES = [
        (KIND_LESSON, 'Unterrichtsstunde'),
        (KIND_TIME, 'Uhrzeit'),
        (KIND_DAY, 'Ganzer Tag'),
    ]

    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name='options')
    date = models.DateField('Datum')
    kind = models.CharField('Art', max_length=10, choices=KIND_CHOICES)
    lesson = models.PositiveSmallIntegerField('Stunde', null=True, blank=True)
    start = models.TimeField('Beginn', null=True, blank=True)
    end = models.TimeField('Ende', null=True, blank=True)

    class Meta:
        verbose_name = 'Terminvorschlag'
        verbose_name_plural = 'Terminvorschläge'
        ordering = ['date', 'kind', 'lesson', 'start', 'end', 'id']  # per day: whole day, lessons, times

    def __str__(self):
        return f'{date_format(self.date, "D, d.m.Y")}, {self.time_label}'

    @property
    def key(self):
        """Two options with the same key are the same suggestion."""
        return self.date, self.kind, self.lesson, self.start, self.end

    @property
    def time_label(self):
        if self.kind == self.KIND_LESSON:
            return f'{self.lesson}. Stunde'
        if self.kind == self.KIND_TIME:
            if self.end:
                return f'{self.start:%H:%M}–{self.end:%H:%M} Uhr'
            return f'{self.start:%H:%M} Uhr'
        return 'ganztägig'


class Participant(models.Model):
    """Somebody who was invited and/or has voted. Without a user the token is the key to the own answers."""
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE, related_name='participants')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
                             related_name='terminfinder_participations')
    name = models.CharField('Name', max_length=100, blank=True)
    email = models.EmailField('E-Mail', blank=True)
    token = models.CharField(max_length=64, unique=True, default=make_token, editable=False)
    comment = models.CharField('Kommentar', max_length=300, blank=True)
    invited = models.BooleanField('eingeladen', default=False)
    invited_at = models.DateTimeField('Einladung verschickt', null=True, blank=True)
    reminded_at = models.DateTimeField('Erinnerung verschickt', null=True, blank=True)
    responded_at = models.DateTimeField('abgestimmt', null=True, blank=True)
    final_sent_at = models.DateTimeField('über den finalen Termin informiert', null=True, blank=True)

    class Meta:
        verbose_name = 'Teilnahme'
        verbose_name_plural = 'Teilnahmen'
        ordering = ['responded_at', 'id']
        constraints = [
            models.UniqueConstraint(fields=['poll', 'user'], condition=Q(user__isnull=False),
                                    name='terminfinder_one_participation_per_user'),
        ]

    def __str__(self):
        return self.name or self.email


class Vote(models.Model):
    YES = 'yes'
    MAYBE = 'maybe'
    NO = 'no'
    VALUE_CHOICES = [(YES, 'Ja'), (MAYBE, 'Vielleicht'), (NO, 'Nein')]

    participant = models.ForeignKey(Participant, on_delete=models.CASCADE, related_name='votes')
    option = models.ForeignKey(TimeOption, on_delete=models.CASCADE, related_name='votes')
    value = models.CharField(max_length=5, choices=VALUE_CHOICES)

    class Meta:
        verbose_name = 'Antwort'
        verbose_name_plural = 'Antworten'
        constraints = [
            models.UniqueConstraint(fields=['participant', 'option'], name='terminfinder_one_vote_per_option'),
        ]


class CleanupRun(models.Model):
    """Single row that remembers when expired polls were last deleted (see cleanup.py)."""
    last_run = models.DateField()
