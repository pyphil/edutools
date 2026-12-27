def get_abbr(user):
    """The abbreviation (Kürzel) stored in the user's profile, '' if there is none."""
    profile = getattr(user, 'userprofile', None)
    return profile.abbr.strip().upper() if profile else ''


def is_owner(user, krzl):
    """True if krzl is the stored abbreviation of the user."""
    abbr = get_abbr(user)
    return bool(abbr) and abbr == krzl.strip().upper()


def can_edit(user, krzl):
    """Entries belong to the person whose abbreviation they carry, staff may edit all of them."""
    return user.is_staff or is_owner(user, krzl)
