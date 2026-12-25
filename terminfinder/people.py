"""Names, addresses and rights of eduTools users."""
from django.contrib.auth import get_user_model
from django.db.models import Q


def is_teacher(user):
    return user.is_authenticated and (user.is_staff or user.groups.filter(name='teachers').exists())


def user_abbr(user):
    profile = getattr(user, 'userprofile', None)
    return profile.abbr if profile else ''


def user_name(user):
    return user.get_full_name() or user_abbr(user) or user.username


def user_email(user):
    profile = getattr(user, 'userprofile', None)
    return (user.email or (profile.email if profile else '')).strip()


def teachers():
    """All active colleagues who can be invited."""
    return (
        get_user_model().objects.filter(is_active=True)
        .filter(Q(is_staff=True) | Q(groups__name='teachers'))
        .select_related('userprofile').distinct()
        .order_by('last_name', 'first_name', 'username')
    )
