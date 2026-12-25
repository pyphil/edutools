from datetime import datetime
from django.http import Http404
from django.utils import timezone
from django.shortcuts import render, redirect
from buchungstool.models import Booking, Room
from .models import Userlist
from buchungstool_settings.models import Setting


def select(request):
    # Access only with student_access_token in production
    if not request.session.get("student_has_access"):
        try:
            settings = Setting.objects.filter(name="settings").first()
            student_access_token = settings.student_access_token
        except AttributeError:
            # development (no settings yet)
            request.session["student_has_access"] = True
        else:
            if student_access_token == "":
                # development (no access_token set in settings)
                request.session["student_has_access"] = True
            elif request.GET.get("access") != student_access_token:
                # production (no or wrong access_token)
                return render(request, "buchungstoolNoAccess.html")
            else:
                # production - correct access_token, save right to access in session
                request.session["student_has_access"] = True
                return redirect("/userlist/select/")
    elif request.GET.get("access") and request.session.get("student_has_access"):
        return redirect("/userlist/select/")

    # delete objects that are more than 20 min old
    lists = Userlist.objects.all()
    for i in lists:
        # diff = datetime.now() - i.created.replace(tzinfo=None)
        diff = timezone.now() - i.created
        if diff.total_seconds() / 60 > 20:
            i.delete()

    # only show objects made for today's date
    lists = Userlist.objects.filter(datum=datetime.now().date())

    return render(request, "userlistSelect.html", {"lists": lists})


def entry(request):
    # Access only with student_access_token in production
    if not request.session.get("student_has_access"):
        return render(
            request,
            "buchungstoolNoAccess.html",
        )

    selection_query = Userlist.objects.get(id=request.POST.get("selection"))
    obj = Room.objects.get(short_name=selection_query.short_name)

    numbers = [""]
    for i in range(1, int(obj.device_count) + 1):
        numbers.append(("%02d" % i))

    error = False

    if request.POST.get("students"):
        ipad = request.POST.get("iPad")
        pencil = request.POST.get("pencil")
        # update() does not validate, so limit the name to the length of the field
        students = request.POST.get("students")[:120]

        if pencil not in numbers:
            pencil = ""

        # the number becomes part of a field name: only accept the ones offered in the form
        if not ipad or ipad not in numbers:
            error = True
        else:
            booking_id = Booking.objects.filter(
                room=selection_query.short_name,
                datum=selection_query.datum,
                stunde=selection_query.stunde,
            ).values_list("pk", flat=True).first()

            # Only write the two fields of this iPad. Saving the whole booking would
            # overwrite entries that others have made in the meantime.
            updated = Booking.objects.filter(pk=booking_id).update(
                **{f"iPad_{ipad}": students, f"pen_{ipad}": pencil}
            )
            if not updated:
                raise Http404("Die Buchung existiert nicht mehr.")
            return redirect("userlistSuccess")

    selection_data = {
        "short_name": selection_query.short_name,
        "stunde": selection_query.stunde,
        "lerngruppe": selection_query.lerngruppe,
        "krzl": selection_query.krzl,
    }

    return render(
        request, "userlistEntry.html", {
            "numbers": numbers,
            "selection_data": selection_data,
            "selection_id": request.POST.get("selection"),
            "error": error,
        }
    )


def success(request):
    # Access only with student_access_token in production
    if not request.session.get("student_has_access"):
        return render(
            request,
            "buchungstoolNoAccess.html",
        )

    return render(request, "userlistSuccess.html", {"numbers": 0})
