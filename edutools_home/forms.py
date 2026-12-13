from django import forms

from .models import EdutoolsSetting


class EdutoolsSettingForm(forms.ModelForm):
    class Meta:
        model = EdutoolsSetting
        fields = ['legal_notice', 'privacy_policy', 'login_hint', 'registration_mail_text']
        labels = {
            'legal_notice': 'Impressum (URL)',
            'privacy_policy': 'Datenschutzerklärung (URL)',
            'login_hint': 'Hinweis auf der Login-Seite',
            'registration_mail_text': 'Mailtext bei Accounterstellung',
        }
        help_texts = {
            'legal_notice': 'Link zum Impressum, wird in der Fußzeile angezeigt. Leer lassen, um den Link auszublenden.',
            'privacy_policy': 'Link zur Datenschutzerklärung, wird in der Fußzeile angezeigt. Leer lassen, um den Link auszublenden.',
            'login_hint': 'Wird über dem Login-Formular angezeigt. HTML ist erlaubt.',
        }
        widgets = {
            'legal_notice': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://'}),
            'privacy_policy': forms.URLInput(attrs={'class': 'form-control', 'placeholder': 'https://'}),
            'login_hint': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
            'registration_mail_text': forms.Textarea(attrs={'class': 'form-control', 'rows': 12}),
        }

    def is_valid(self):
        valid = super().is_valid()
        for name in self.errors:
            if name in self.fields:
                widget = self.fields[name].widget
                widget.attrs['class'] = widget.attrs.get('class', '') + ' is-invalid'
        return valid

    def clean_registration_mail_text(self):
        text = self.cleaned_data.get('registration_mail_text', '')
        if '#LINK#' not in text:
            raise forms.ValidationError('Der Text muss den Platzhalter #LINK# enthalten.')
        return text
