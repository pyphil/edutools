from django.shortcuts import render, redirect
from .competences import build_columns
from .forms import KompetenzkarteForm
from .models import Kompetenzkarte, Fach
from django.http import FileResponse
from edutools_site.file_utils import safe_media_path
from django.contrib.auth.decorators import login_required, user_passes_test


def is_teacher(user):
    return user.is_staff or user.groups.filter(name='teachers').exists()


def home(request):
    try:
        cookiebanner = request.COOKIES['cookiebanner']
    except Exception:
        cookiebanner = True
    if request.GET.get('cookiebutton'):
        response = redirect('mkr_home')
        response.set_cookie('cookiebanner', False)
        return response

    mkr_objects = Kompetenzkarte.objects.all()

    if request.GET.get('fach_filter') and request.GET.get('fach_filter') != '0':
        mkr_objects = mkr_objects.filter(fach__fach=request.GET.get('fach_filter'))
        selected_fach = request.GET.get('fach_filter')
    else:
        selected_fach = None

    if request.GET.get('jgst_filter') and request.GET.get('jgst_filter') != '0':
        mkr_objects = mkr_objects.filter(jgst=request.GET.get('jgst_filter'))
        selected_jgst = request.GET.get('jgst_filter')
    else:
        selected_jgst = None

    # selected_jgst = None
    # if request.GET.get('fach_filter') and request.GET.get('fach_filter') != '0' and request.GET.get('jgst_filter') and request.GET.get('jgst_filter') != '0':
    #     selected_jgst = request.GET.get('jgst_filter')
    #     mkr_objects = Kompetenzkarte.objects.filter(
    #         fach=request.GET.get('fach_filter'), jgst=request.GET.get('jgst_filter')
    #     )
    # elif request.GET.get('fach_filter'):
    #     mkr_objects = Kompetenzkarte.objects.filter(fach=request.GET.get('fach_filter'))
    # elif request.GET.get('jgst_filter') and request.GET.get('jgst_filter') != '0':
    #     selected_jgst = request.GET.get('jgst_filter')
    #     mkr_objects = Kompetenzkarte.objects.filter(jgst=request.GET.get('jgst_filter'))
    # else:
    #     mkr_objects = Kompetenzkarte.objects.all()

    if request.GET.get('switch') == "on":
        switch = "off"
    else:
        switch = "on"

    return render(request, 'mkr.html', {
        'columns': build_columns(
            mkr_objects.select_related('fach', 'user', 'last_user'),
            open_all=switch == "on",
            open_matches=bool(selected_fach or selected_jgst),
        ),
        'cookiebanner': cookiebanner,
        'faecher': Fach.objects.all(),
        'selected_fach': selected_fach,
        'jgst_choices': Kompetenzkarte.JGST_CHOICES,
        'selected_jgst': selected_jgst,
        'switch': switch,
        }
    )


@login_required
@user_passes_test(is_teacher)
def karte(request):
    if request.method == 'GET':
        f = KompetenzkarteForm(label_suffix="")
        return render(request, 'karte.html', {'form': f})
    if request.method == 'POST':
        f = KompetenzkarteForm(request.POST, request.FILES)
        if f.is_valid():
            karte = f.save(commit=False)
            karte.user = request.user
            karte.save()
            return redirect('mkr_home')


@login_required
@user_passes_test(is_teacher)
def karte_bearbeiten(request, id):
    obj = Kompetenzkarte.objects.get(id=id)
    if request.method == 'GET':
        f = KompetenzkarteForm(instance=obj, label_suffix="")
        return render(request, 'karte.html', {'form': f, 'edit': True})
    if request.method == 'POST':
        f = KompetenzkarteForm(request.POST, request.FILES, instance=obj)
        if f.is_valid():
            karte = f.save(commit=False)
            karte.last_user = request.user
            karte.save()
            return redirect('mkr_home')


@login_required
@user_passes_test(is_teacher)
def download(request, filename):
    return FileResponse(
        open(safe_media_path('downloads', filename), 'rb'),
        as_attachment=True,
        filename=filename
    )


def get_image(request, filename):
    return FileResponse(
        open(safe_media_path('images', filename), 'rb'),
        as_attachment=False,
        filename=filename
    )


def get_logo(request, filename):
    return FileResponse(
        open(safe_media_path('logo', filename), 'rb'),
        as_attachment=False,
        filename=filename
    )


@login_required
@user_passes_test(is_teacher)
def lehrplanansicht(request):
    mkr_objects = Kompetenzkarte.objects.all()

    if request.GET.get('fach_filter') and request.GET.get('fach_filter') != '0':
        mkr_objects = mkr_objects.filter(fach__fach=request.GET.get('fach_filter'))
        selected_fach = request.GET.get('fach_filter')
    else:
        selected_fach = None
    # if request.GET.get('selected_fach'):
    #     selected_fach = request.GET.get('selected_fach')
    # else:
    #     selected_fach = ""

    return render(request, 'lehrplanansicht.html', {
        'mkr_objects': mkr_objects,
        'faecher': Fach.objects.all(),
        'selected_fach': selected_fach,
        }
    )

