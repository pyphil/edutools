from django.shortcuts import render, redirect
import re
from WLANCodesWebApp.models import Code, CodeDeletion, Config, Student
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.admin.views.decorators import staff_member_required
from django.db import transaction


def import_codes(codes, type, duration):
    """Adds the codes that are not known yet and returns how many were added.

    Codes are also known if they are assigned to a student or waiting for deletion in the controller.
    """
    # the transaction keeps a second import from adding the same codes at the same time
    with transaction.atomic():
        known = set(Code.objects.values_list('code', flat=True))
        known.update(Student.objects.exclude(code=None).values_list('code', flat=True))
        known.update(CodeDeletion.objects.values_list('code_to_delete', flat=True))
        # dict.fromkeys removes duplicates within the text and keeps the order
        new_codes = [code for code in dict.fromkeys(codes) if code not in known]
        Code.objects.bulk_create(
            Code(code=code, type=type, duration=duration) for code in new_codes
        )
    return len(new_codes)


@login_required
@staff_member_required
def codeimport(request):
    if request.method == 'GET':
        try:
            lnk_controller = Config.objects.get(name='lnk_controller')
            lnk_controller = lnk_controller.setting
        except Config.DoesNotExist:
            lnk_controller = "#"
        return render(request, 'codeimport.html', {'lnk_controller': lnk_controller})
    if request.method == 'POST':
        # get Codes
        text = request.POST.get('codes')
        codes = re.findall(r'\d\d\d\d\d-\d\d\d\d\d', text)
        added = import_codes(codes, request.POST.get('type'), int(request.POST.get('duration')))
        skipped = len(codes) - added
        if added:
            messages.success(request, f'Importierte Codes: {added}')
        if skipped:
            messages.warning(
                request,
                f'Übersprungene Codes: {skipped}. Sie standen doppelt im Text, sind schon vorrätig, '
                'einer Person zugewiesen oder stehen auf der Löschliste.'
            )
        if not codes:
            messages.error(request, 'Im Text wurden keine Codes im Format XXXXX-XXXXX gefunden.')
        return redirect('codeimport')
