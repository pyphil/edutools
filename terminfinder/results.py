"""Turns the votes of a poll into the data for the result table."""
from .models import Vote


def build_results(poll):
    options = list(poll.options.all())
    people = list(poll.participants.filter(responded_at__isnull=False).prefetch_related('votes'))
    columns = [{'option': option, Vote.YES: 0, Vote.MAYBE: 0, Vote.NO: 0, 'best': False} for option in options]
    rows = []
    for person in people:
        votes = {vote.option_id: vote.value for vote in person.votes.all()}
        cells = []
        for column in columns:
            # empty for suggestions that were added after this person voted
            value = votes.get(column['option'].pk, '')
            if value:
                column[value] += 1
            cells.append({'value': value, 'option': column['option']})
        rows.append({'participant': person, 'cells': cells})

    def score(column):
        return column[Vote.YES], column[Vote.MAYBE]

    top = max((score(column) for column in columns), default=(0, 0))
    for column in columns:
        column['best'] = top > (0, 0) and score(column) == top
    return {
        'columns': columns,
        'rows': rows,
        'ranking': sorted(columns, key=score, reverse=True),
        'has_comments': any(person.comment for person in people),
    }
