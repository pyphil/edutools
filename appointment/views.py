import logging
import time
from datetime import date as date_cls, datetime, timedelta

from django.conf import settings as django_settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.core.mail import EmailMessage, get_connection
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django_ratelimit.core import is_ratelimited

from accounts.mail import get_sender_address, post_email_ratelimit_key

from .forms import AppointmentForm, AppointmentSettingForm, CreateAppointmentsForm, MailText
from .models import Appointment, AppointmentMail, AppointmentSetting

logger = logging.getLogger(__name__)

BOOKING_MAIL_SUBJECT = "Buchung Anmeldetermin"
REMINDER_MAIL_SUBJECT = "Erinnerung Anmeldetermin"

# Reminders are sent in batches. A batch ends after this many mails or seconds, whichever comes first.
REMINDER_BATCH_SIZE = 10
REMINDER_BATCH_SECONDS = 20
# Pause in seconds if the mail service is throttling without saying for how long
REMINDER_DEFAULT_WAIT = 30

# Limits for public booking requests (POST). Can be overridden in settings.py.
BOOKING_RATELIMIT_IP = getattr(django_settings, "APPOINTMENT_RATELIMIT_IP", "10/m")
BOOKING_RATELIMIT_EMAIL = getattr(django_settings, "APPOINTMENT_RATELIMIT_EMAIL", "3/h")


def is_appointment_admin(user):
    # Only superusers and members of the dedicated group may see the booking data.
    # (is_staff alone is not enough: staff users of other eduTools apps must not
    # get access to the personal data of the children.)
    if not user.is_authenticated:
        return False
    return user.is_superuser or user.groups.filter(name="appointment_admin").exists()


appointment_admin_required = user_passes_test(is_appointment_admin)


# ---------------------------------------------------------------- helpers

def _now():
    return timezone.localtime()


def _is_past(appointment):
    now = _now()
    return (appointment.date, appointment.time) < (now.date(), now.time().replace(tzinfo=None))


def _upcoming_free_slots():
    """Visible, unbooked slots that are not in the past."""
    now = _now()
    return (
        Appointment.objects.filter(student_name="", visible=True, date__gte=now.date())
        .exclude(date=now.date(), time__lt=now.time())
    )


def _fill_template(template, appointment):
    return (
        template
        .replace("#KIND#", appointment.student_name)
        .replace("#DATUM#", appointment.date.strftime("%d.%m.%Y"))
        .replace("#UHRZEIT#", appointment.time.strftime("%H:%M") + " Uhr")
    )


def _mail_settings():
    return AppointmentMail.objects.first()


def send_booking_mail(appointment):
    """Send the booking confirmation. Missing configuration is logged, never fatal."""
    mail_settings = _mail_settings()
    template = mail_settings.mail_text if mail_settings else ""
    if not template or not appointment.email:
        return False
    sender = get_sender_address()
    if not sender:
        return False
    try:
        EmailMessage(BOOKING_MAIL_SUBJECT, _fill_template(template, appointment), sender,
                     [appointment.email]).send()
    except Exception:
        logger.exception("Booking confirmation for appointment %s could not be sent.", appointment.pk)
        return False
    return True


def _parse_iso_date(value):
    try:
        return date_cls.fromisoformat(value[:10]) if value else None
    except (TypeError, ValueError):
        return None


def _admin_redirect(day=None):
    url = reverse("appointment_admin")
    return redirect(f"{url}?select={day.isoformat()}" if day else url)


# ---------------------------------------------------------------- public views

def appointment(request):
    settings = AppointmentSetting.objects.first()
    free_slots = _upcoming_free_slots()

    if settings and not settings.show_empty_days:
        # only dates that still have at least one free slot
        dates = free_slots.values_list("date", flat=True)
    else:
        dates = Appointment.objects.filter(date__gte=_now().date()).values_list("date", flat=True)
    dates = sorted(set(dates))

    appointment_items = [(day, free_slots.filter(date=day)) for day in dates]
    return render(
        request,
        "appointment.html",
        {
            "appointment_items": appointment_items,
            "is_admin": is_appointment_admin(request.user),
            "settings": settings,
        },
    )


def _limited_by_ip(request):
    return is_ratelimited(request, group="appointment.book.ip", key="ip",
                          rate=BOOKING_RATELIMIT_IP, method="POST", increment=True)


def _limited_by_email(request):
    # only counted for valid booking attempts, so typos in the form do not lock out a family
    return is_ratelimited(request, group="appointment.book.email", key=post_email_ratelimit_key("email"),
                          rate=BOOKING_RATELIMIT_EMAIL, method="POST", increment=True)


def book_appointment(request, id):
    appointment = get_object_or_404(Appointment, id=id)
    is_admin = is_appointment_admin(request.user)
    settings = AppointmentSetting.objects.first()
    context = {"privacy_notice": settings.privacy_notice if settings else ""}

    def bookable():
        return appointment.visible and not appointment.is_booked and not _is_past(appointment)

    def render_public(alert=None, status=200):
        # The form is bound to the user's own input and a fresh instance that only carries
        # date/time, so data of another family who booked the slot is never shown.
        f = AppointmentForm(request.POST, instance=Appointment(date=appointment.date, time=appointment.time))
        return render(request, "book_appointment.html", {**context, "form": f, "alert": alert}, status=status)

    if request.method == "POST":
        if is_admin:
            f = AppointmentForm(request.POST, instance=appointment)
            if not f.is_valid():
                return render(request, "book_appointment.html", {**context, "form": f})
            instance = f.save()
        else:
            if not bookable():
                return render_public("booked")
            if _limited_by_ip(request):
                return render_public("limited", status=429)
            f = AppointmentForm(request.POST, instance=appointment)
            if not f.is_valid():
                return render(request, "book_appointment.html", {**context, "form": f})
            if _limited_by_email(request):
                return render_public("limited", status=429)
            # Atomic "book only if still free": the WHERE clause guarantees that two
            # simultaneous requests cannot both book (and overwrite) the same slot.
            with transaction.atomic():
                updated = Appointment.objects.filter(
                    pk=appointment.pk, student_name="", visible=True
                ).update(**f.personal_data(), reminder_sent_at=None)
            if updated != 1:
                return render_public("booked")
            instance = Appointment.objects.get(pk=appointment.pk)

        send_booking_mail(instance)
        request.session["appointment_success_id"] = instance.id
        return redirect("success_appointment")

    if is_admin or bookable():
        f = AppointmentForm(instance=appointment)
        return render(request, "book_appointment.html", {**context, "form": f})
    return redirect("appointment")


def success_appointment(request):
    id = request.session.pop("appointment_success_id", None)
    obj = Appointment.objects.filter(id=id).first() if id else None
    if obj is None:
        return redirect("appointment")
    mail_settings = _mail_settings()
    text = _fill_template(mail_settings.mail_text, obj) if mail_settings and mail_settings.mail_text else None
    return render(
        request,
        "success_appointment.html",
        {
            "text": text,
            "is_admin": is_appointment_admin(request.user),
        },
    )


# ---------------------------------------------------------------- admin views

@login_required
@appointment_admin_required
def create_appointment(request):
    if request.method == "POST":
        f = CreateAppointmentsForm(request.POST)
        if f.is_valid():
            data = f.cleaned_data
            start = datetime.combine(data["date"], data["start_time"])
            new_items = []
            for i in range(data["number"]):
                slot_time = (start + timedelta(minutes=i * data["interval"])).time()
                for _ in range(data["slots"]):
                    new_items.append(Appointment(date=data["date"], time=slot_time, visible=data["visible"]))
            Appointment.objects.bulk_create(new_items)
            return redirect("appointment")
        return render(request, "create_appointment.html", {"form": f})

    return render(request, "create_appointment.html", {})


@login_required
@appointment_admin_required
def edit_appointment(request, id):
    appointment = get_object_or_404(Appointment, id=id)
    if request.method == "POST":
        f = AppointmentForm(request.POST, instance=appointment)
        if f.is_valid():
            instance = f.save()
            send_booking_mail(instance)
            return _admin_redirect(instance.date)
        return render(request, "book_appointment.html", {"form": f, "edit": True})

    f = AppointmentForm(instance=appointment)
    return render(request, "book_appointment.html", {"form": f, "edit": True})


@login_required
@appointment_admin_required
def delete_appointment(request, id):
    appointment = get_object_or_404(Appointment, id=id)
    if request.method == "POST":
        if request.POST.get("empty") or request.POST.get("empty_hide"):
            for field in Appointment.PERSONAL_FIELDS:
                setattr(appointment, field, "")
            appointment.reminder_sent_at = None
            appointment.visible = not request.POST.get("empty_hide")
            appointment.save()
        if request.POST.get("delete"):
            appointment.delete()
        return _admin_redirect(appointment.date)
    return render(request, "delete_appointment.html", {"appointment": appointment})


@login_required
@appointment_admin_required
def delete_past_appointments(request):
    """Delete all appointments (incl. personal data) before today."""
    today = _now().date()
    past = Appointment.objects.filter(date__lt=today)
    if request.method == "POST":
        count, _ = past.delete()
        messages.success(request, f"{count} vergangene Termine wurden gelöscht.")
        return _admin_redirect()
    return render(
        request,
        "delete_past_appointments.html",
        {"count": past.count(), "booked_count": past.exclude(student_name="").count(), "today": today},
    )


@login_required
@appointment_admin_required
def appointment_admin(request):
    if request.method == "POST":
        # Toggle a single appointment's visibility
        appointment_id = request.POST.get("visible_id")
        if appointment_id:
            appointment = get_object_or_404(Appointment, id=appointment_id)
            appointment.visible = not appointment.visible
            appointment.save(update_fields=["visible"])
            return _admin_redirect(appointment.date)

        # Toggle hide/unhide for the whole selected day.
        if request.POST.get("toggle_day"):
            sel_date = _parse_iso_date(request.POST.get("select"))
            if sel_date:
                hide = request.POST.get("day_hidden") == "on"
                Appointment.objects.filter(date=sel_date).update(visible=not hide)
                return _admin_redirect(sel_date)

        return _admin_redirect()

    items = Appointment.objects.all()
    all_bookings_count = items.exclude(student_name="").count()
    dates = sorted(set(items.values_list("date", flat=True)))
    current_date = _parse_iso_date(request.GET.get("select")) or (dates[0] if dates else None)
    appointments = Appointment.objects.filter(date=current_date)

    # Determine whether this day is hidden (no visible appointments)
    if current_date:
        day_hidden = not Appointment.objects.filter(date=current_date, visible=True).exists()
    else:
        day_hidden = False

    return render(
        request,
        "appointment_admin.html",
        {
            "appointments": appointments,
            "dates": dates,
            "current_date": current_date,
            "all_bookings_count": all_bookings_count,
            "day_hidden": day_hidden,
            "past_count": items.filter(date__lt=_now().date()).count(),
        },
    )


@login_required
@appointment_admin_required
def appointment_email(request):
    mail_settings = _mail_settings()
    # reminders.js sends one batch after the other and reads the results as JSON
    wants_json = request.headers.get("Accept") == "application/json"

    if request.method == "POST":
        f = MailText(request.POST, instance=mail_settings)
        if f.is_valid():
            mail_settings = f.save()
            if request.POST.get("send_reminder"):
                result = send_reminder_batch(mail_settings.mail_text_reminder, _parse_id(request.POST.get("after")))
                if wants_json:
                    return JsonResponse(result)
                _add_reminder_messages(request, result)
            else:
                messages.success(request, "Einstellungen gespeichert")
            return redirect("appointment_email")
        if wants_json:
            return JsonResponse({"error": "Die E-Mail-Texte konnten nicht gespeichert werden."}, status=400)
    else:
        f = MailText(instance=mail_settings)

    return render(request, "appointment_email.html", {"form": f, "reminders": _reminder_counts()})


@login_required
@appointment_admin_required
@require_POST
def reset_reminders(request):
    """Mark all upcoming bookings as not reminded, so that everyone can get another reminder."""
    count = _reminder_appointments().filter(reminder_sent_at__isnull=False).update(reminder_sent_at=None)
    messages.success(request, f"{count} Termine sind wieder offen für eine Erinnerung.")
    return redirect("appointment_email")


def _parse_id(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _reminder_appointments():
    """Every booked appointment from today on."""
    return Appointment.objects.filter(date__gte=_now().date()).exclude(student_name="").exclude(email="")


def _reminder_counts():
    appointments = _reminder_appointments()
    total = appointments.count()
    pending = appointments.filter(reminder_sent_at__isnull=True).count()
    return {"total": total, "done": total - pending, "pending": pending}


def _throttle_wait(error):
    """Seconds to wait if the mail service asked us to slow down (Microsoft Graph), otherwise None."""
    if getattr(error, "status", None) not in (429, 503):
        return None
    return getattr(error, "retry_after", None) or REMINDER_DEFAULT_WAIT


def send_reminder_batch(template, after=0):
    """
    Send the reminder to the next few appointments that have not received it yet.

    A batch stays well below the timeout of the web server, even with several hundred
    bookings. `after` is the id of the last appointment handled in this run: it keeps a run
    from trying failed mails over and over. They stay pending for the next run.
    """
    result = {"sent": 0, "failed": [], "after": after, "remaining": 0, "wait": None, "error": None}

    def finish(error=None):
        result["error"] = error
        result["remaining"] = pending.filter(pk__gt=result["after"]).count()
        return {**result, **_reminder_counts()}

    pending = _reminder_appointments().filter(reminder_sent_at__isnull=True).order_by("pk")
    sender = get_sender_address()
    if not template or not sender:
        return finish("Erinnerungstext oder Absenderadresse fehlt.")

    batch = list(pending.filter(pk__gt=after)[:REMINDER_BATCH_SIZE])
    if not batch:
        return finish()
    # one SMTP connection for the whole batch instead of one per mail
    connection = get_connection()
    try:
        connection.open()
    except Exception:
        logger.exception("Reminders could not be sent: no connection to the mail server.")
        return finish("Der Mailserver ist nicht erreichbar.")

    deadline = time.monotonic() + REMINDER_BATCH_SECONDS
    try:
        for item in batch:
            if time.monotonic() > deadline:
                break
            # Reserve the appointment before sending, so that a second click or
            # another tab cannot send the same reminder again.
            reserved_at = timezone.now()
            reserved = pending.filter(pk=item.pk, email=item.email).update(reminder_sent_at=reserved_at)
            if reserved:
                try:
                    EmailMessage(REMINDER_MAIL_SUBJECT, _fill_template(template, item), sender,
                                 [item.email], connection=connection).send()
                    result["sent"] += 1
                except Exception as error:
                    Appointment.objects.filter(pk=item.pk, reminder_sent_at=reserved_at).update(reminder_sent_at=None)
                    result["wait"] = _throttle_wait(error)
                    if result["wait"]:
                        logger.warning("Sending reminders paused for %s seconds: %s", result["wait"], error)
                        break
                    logger.exception("Reminder for appointment %s could not be sent.", item.pk)
                    result["failed"].append(
                        f"{item.student_name} ({item.date:%d.%m.%Y}, {item.time:%H:%M} Uhr)")
            result["after"] = item.pk
    finally:
        try:
            connection.close()
        except Exception:
            logger.warning("Closing the mail connection failed.", exc_info=True)
    return finish()


def _add_reminder_messages(request, result):
    """Result of a single batch for browsers without JavaScript."""
    if result["error"]:
        messages.error(request, f"Es wurden keine Erinnerungsmails versendet: {result['error']}")
        return
    if result["failed"]:
        messages.warning(request, "Nicht versendet: " + ", ".join(result["failed"]))
    text = f"{result['sent']} Erinnerungsmails wurden versendet."
    if result["pending"]:
        text += f" {result['pending']} sind noch offen, bitte erneut senden."
    messages.success(request, text)


@login_required
@appointment_admin_required
def appointment_settings(request):
    settings = AppointmentSetting.objects.first()

    if request.method == "POST":
        f = AppointmentSettingForm(request.POST, instance=settings)
        if f.is_valid():
            f.save()
            messages.success(request, "Einstellungen gespeichert")
            return redirect("appointment_settings")
    else:
        f = AppointmentSettingForm(instance=settings)

    return render(request, "appointment_settings.html", {"form": f})
