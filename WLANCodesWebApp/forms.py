from django.forms import ModelForm
from django import forms
from .models import Student, Config


class StudentForm(ModelForm):
    class Meta:
        model = Student
        fields = (
            'name',
            'firstname',
            'group',
            'email',
            'date',
            'code',
        )
        labels = {
            'name': 'Name',
            'firstname': 'Vorname',
            'group': 'Gruppe',
            'email': 'E-Mail',
            'date': 'Datum (automatisch)',
            'code': 'Code (automatisch)',
        }
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'firstname': forms.TextInput(attrs={'class': 'form-control'}),
            'group': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'date': forms.DateTimeInput(attrs={'class': 'form-control'}),
            'code': forms.TextInput(attrs={'class': 'form-control'}),
        }


class MailForm(ModelForm):
    class Meta:
        model = Config
        fields = (
            'text',
        )
        labels = {
            'text': 'E-Mail-Text für den Codeversand',
        }
        widgets = {
            'text': forms.Textarea(attrs={'class': 'form-control'}),
        }
