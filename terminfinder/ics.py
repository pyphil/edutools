"""Calendar file (RFC 5545) for the final date of a poll."""
from datetime import datetime, timedelta, timezone as dt_timezone

from django.utils import timezone

from .models import TimeOption

DEFAULT_DURATION = timedelta(hours=1)  # for suggestions without an end time


def _escape(value):
    value = value.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,')
    return value.replace('\r\n', '\\n').replace('\n', '\\n').replace('\r', '\\n')


def _fold(line):
    """Lines may have at most 75 bytes, longer ones continue after a line break and a space."""
    parts, current = [], ''
    for char in line:
        if len((current + char).encode()) > (75 if not parts else 74):
            parts.append(current)
            current = ''
        current += char
    parts.append(current)
    return '\r\n '.join(parts)


def _utc(day, time):
    local = timezone.make_aware(datetime.combine(day, time))
    return local.astimezone(dt_timezone.utc)


def build_ics(poll, url):
    option = poll.final_option
    summary = poll.title
    stamp = '%Y%m%dT%H%M%SZ'
    if option.kind == TimeOption.KIND_TIME:
        start = _utc(option.date, option.start)
        end = _utc(option.date, option.end) if option.end else start + DEFAULT_DURATION
        times = [f'DTSTART:{start:{stamp}}', f'DTEND:{end:{stamp}}']
    else:
        times = [f'DTSTART;VALUE=DATE:{option.date:%Y%m%d}',
                 f'DTEND;VALUE=DATE:{option.date + timedelta(days=1):%Y%m%d}']
        if option.kind == TimeOption.KIND_LESSON:
            # eduTools does not know the times of the lessons: all-day entry that does not block the day
            summary = f'{poll.title} ({option.time_label})'
            times.append('TRANSP:TRANSPARENT')
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//eduTools//Terminfinder//DE',
        'METHOD:PUBLISH',
        'BEGIN:VEVENT',
        f'UID:terminfinder-{poll.pk}-{int(poll.created.timestamp())}@edutools',
        f'DTSTAMP:{datetime.now(dt_timezone.utc):{stamp}}',
        *times,
        f'SUMMARY:{_escape(summary)}',
        f'DESCRIPTION:{_escape(poll.description)}',
        f'URL:{url}',
        'END:VEVENT',
        'END:VCALENDAR',
    ]
    return '\r\n'.join(_fold(line) for line in lines) + '\r\n'
