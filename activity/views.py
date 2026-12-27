from django.contrib import messages
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import render, redirect, get_object_or_404
from .models import Activity, ActivityBlock, BookedActivity, ActivitySetting
from .forms import ActivityBlockForm, ActivityForm, ActivitySettingForm
from django.contrib.auth.decorators import login_required, user_passes_test
from django.urls import reverse


# Plätze je Angebotskombination und Block
MAX_BOOKINGS = 5


def is_activity_admin(user):
    return user.is_staff or user.groups.filter(name="activity_admin").exists()


# @login_required
def activity(request):
    blocks = ActivityBlock.objects.all()
    setting = ActivitySetting.get()
    is_admin = is_activity_admin(request.user)
    if not setting.booking_open and not is_admin:
        return render(request, "booking_closed.html", {"title": setting.title})
    if blocks:
        current_block_id = int(request.GET.get("block", blocks.first().id))
    else:
        current_block_id = None
    alert_full = None
    alert_exists = None
    if request.method == "POST":
        selected_block = ActivityBlock.objects.get(id=current_block_id)
        selected_activity = Activity.objects.get(id=request.POST.get("select_activity"))
        student_name = request.POST.get("student_name").strip()
        parents_name = request.POST.get("parents_name").strip()
        exists = BookedActivity.objects.filter(
            block=selected_block,
            activity=selected_activity,
            student_name=student_name,
            parents_name=parents_name,
        ).exists()

        count = BookedActivity.objects.filter(
            block=selected_block, activity=selected_activity
        ).count()
        if count < MAX_BOOKINGS and not exists:
            alert_exists = False
            booking = BookedActivity.objects.create(
                block=selected_block,
                activity=selected_activity,
                student_name=student_name,
                parents_name=parents_name,
            )
            request.session["last_booking_id"] = booking.id
            return redirect("success")
        elif exists:
            alert_exists = True
        else:
            alert_full = selected_activity

    activities = Activity.objects.annotate(
        bookings=Count("bookedactivity", filter=Q(bookedactivity__block=current_block_id))
    )
    for item in activities:
        item.is_full = item.bookings >= MAX_BOOKINGS

    return render(
        request,
        "activity.html",
        {
            "title": setting.title,
            "booking_open": setting.booking_open,
            "is_activity_admin": is_admin,
            "activities": activities,
            "blocks": blocks,
            "current_block_id": current_block_id,
            "alert_full": alert_full,
            "alert_exists": alert_exists,
        },
    )


def success(request):
    obj = BookedActivity.objects.filter(id=request.session.get("last_booking_id")).first()
    if obj is None:  # noch nichts gebucht oder Buchung inzwischen gelöscht
        return redirect("activity")
    return render(
        request,
        "success.html",
        {
            "title": ActivitySetting.get().title,
            "is_activity_admin": is_activity_admin(request.user),
            "activity_block": obj.block,
            "activity": obj.activity,
        },
    )


@login_required
def activity_lists(request):
    blocks = ActivityBlock.objects.all()
    if blocks:
        current_block_id = int(request.GET.get("block", blocks.first().id))
    else:
        current_block_id = None
    activities = Activity.objects.all()
    if (
        request.GET.get("select_activity")
        and not request.GET.get("select_activity") == "all"
    ):
        current_activity = Activity.objects.get(id=request.GET.get("select_activity"))
        bookings = BookedActivity.objects.filter(
            block=current_block_id, activity=current_activity
        )
    else:
        current_activity = "all"
        bookings = BookedActivity.objects.filter(block=current_block_id).select_related('activity')

    return render(
        request,
        "activity_lists.html",
        {
            "blocks": blocks,
            "current_block_id": current_block_id,
            "activities": activities,
            "bookings": bookings,
            "current_activity": current_activity,
            "is_activity_admin": is_activity_admin(request.user),
        },
    )


def renumber_items(model):
    """Hilfsfunktion zum Neunummerieren von Items eines Models."""
    items = model.objects.all().order_by('order', 'id')
    for index, item in enumerate(items, start=1):
        if item.order != index:  # nur speichern, wenn nötig
            item.order = index
            item.save()


def update_order_on_save(instance, new_position, model):
    """Passt die Reihenfolge so an, dass das aktuelle Element an new_position steht."""
    items = list(model.objects.exclude(pk=instance.pk).order_by('order'))
    new_position = max(1, min(new_position, len(items) + 1))  # Sicherheits-Check

    # Baue neue Liste mit dem Element an der gewünschten Position
    items.insert(new_position - 1, instance)

    # Speichere neue Reihenfolge
    for index, item in enumerate(items, start=1):
        if item.order != index:
            item.order = index
            item.save()


def delete_unless_booked(request, instance):
    """Löscht einen Block oder eine Kombination, solange es dafür keine Anmeldungen gibt."""
    try:
        instance.delete()
    except ProtectedError:
        count = instance.bookedactivity_set.count()
        anmeldungen = '1 Anmeldung' if count == 1 else f'{count} Anmeldungen'
        messages.error(request, f'„{instance}“ wurde nicht gelöscht: Es gibt dafür bereits {anmeldungen}.')


@login_required
@user_passes_test(is_activity_admin)
def manage_blocks_and_activities(request):
    block_form = ActivityBlockForm()
    activity_form = ActivityForm()
    # Use the resolved URL of this view instead of request.path for redirects
    manage_url = reverse('manage_blocks_and_activities')

    if request.method == "POST":
        # -------- Title --------
        if 'save_title' in request.POST:
            title_form = ActivitySettingForm(request.POST, instance=ActivitySetting.get())
            if title_form.is_valid():
                title_form.save()
                # Optionally: show success message, handle further logic
            return redirect(manage_url)

        # -------- Blocks --------
        if 'add_block' in request.POST:
            block_form = ActivityBlockForm(request.POST)
            if block_form.is_valid():
                new_block = block_form.save()
                update_order_on_save(new_block, new_block.order, ActivityBlock)
                return redirect(f"{manage_url}#block-{new_block.id}")
            return redirect(manage_url)

        if 'save_block' in request.POST:
            block = get_object_or_404(ActivityBlock, pk=request.POST.get('block_id'))
            block.name = request.POST.get('name', block.name)
            try:
                new_position = int(request.POST.get('order', block.order))
            except ValueError:
                new_position = block.order
            block.save()  # Zuerst Name speichern
            update_order_on_save(block, new_position, ActivityBlock)
            return redirect(f"{manage_url}#block-{block.id}")

        if 'delete_block' in request.POST:
            block = get_object_or_404(ActivityBlock, pk=request.POST.get('block_id'))
            delete_unless_booked(request, block)
            renumber_items(ActivityBlock)
            return redirect(f"{manage_url}#block-list")

        # -------- Activities --------
        if 'add_activity' in request.POST:
            activity_form = ActivityForm(request.POST)
            if activity_form.is_valid():
                new_activity = activity_form.save()
                update_order_on_save(new_activity, new_activity.order, Activity)
                return redirect(f"{manage_url}#activity-{new_activity.id}")
            return redirect(manage_url)

        if 'save_activity' in request.POST:
            activity = get_object_or_404(Activity, pk=request.POST.get('activity_id'))
            activity_form = ActivityForm(request.POST, instance=activity)
            if activity_form.is_valid():
                activity = activity_form.save()
                update_order_on_save(activity, activity.order, Activity)
            else:
                messages.error(request, 'Nicht gespeichert: Bitte Angebot 1, Angebot 2 und die Reihenfolge ausfüllen.')
            return redirect(f"{manage_url}#activity-{activity.id}")

        if 'delete_activity' in request.POST:
            activity = get_object_or_404(Activity, pk=request.POST.get('activity_id'))
            delete_unless_booked(request, activity)
            renumber_items(Activity)
            return redirect(f"{manage_url}#activity-list")

    # GET
    blocks = ActivityBlock.objects.all().order_by('order')
    activities = Activity.objects.all().order_by('order')
    title_form = ActivitySettingForm(instance=ActivitySetting.get())

    context = {
        'title_form': title_form,
        'block_form': block_form,
        'activity_form': activity_form,
        'blocks': blocks,
        'activities': activities,
        'is_activity_admin': True,
    }
    return render(request, "manage_activities.html", context)


@login_required
@user_passes_test(is_activity_admin)
def manage_bookings(request):
    manage_url = reverse('manage_bookings')

    if request.method == "POST":
        # -------- Booking open/closed --------
        if 'set_booking_open' in request.POST:
            setting = ActivitySetting.get()
            setting.booking_open = request.POST['set_booking_open'] == '1'
            setting.save()
            if setting.booking_open:
                messages.success(request, 'Die Buchung ist jetzt nach außen freigeschaltet.')
            else:
                messages.success(request, 'Die Buchung ist jetzt nach außen gesperrt.')
            return redirect(manage_url)

        # -------- Bookings --------
        if 'delete_booking' in request.POST:
            # filter statt get: bei doppeltem Klick ist die Buchung schon weg
            BookedActivity.objects.filter(pk=request.POST['delete_booking']).delete()
            return redirect(f"{manage_url}#booking-list")

        if 'delete_all_bookings' in request.POST:
            if request.POST.get('confirm', '').strip().upper() == 'LÖSCHEN':
                count, _ = BookedActivity.objects.all().delete()
                buchungen = '1 Buchung wurde' if count == 1 else f'{count} Buchungen wurden'
                messages.success(request, f'{buchungen} gelöscht.')
            else:
                messages.error(request, 'Nichts gelöscht: Bitte zur Bestätigung LÖSCHEN eingeben.')
            return redirect(manage_url)

    return render(request, "manage_bookings.html", {
        'booking_open': ActivitySetting.get().booking_open,
        'bookings': BookedActivity.objects.select_related('block', 'activity').order_by(
            'block__order', 'block_id', 'student_name'),
        'is_activity_admin': True,
    })
