from django import forms
from .models import ActivityBlock, Activity, ActivitySetting


class ActivitySettingForm(forms.ModelForm):
    class Meta:
        model = ActivitySetting
        fields = ['title']
        widgets = {
            'title': forms.TextInput(attrs={'class': 'form-control'}),
        }


class ActivityBlockForm(forms.ModelForm):
    class Meta:
        model = ActivityBlock
        fields = ['name', 'order']
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control'}),
            'order': forms.NumberInput(attrs={'class': 'form-control'}),
        }


class ActivityForm(forms.ModelForm):
    class Meta:
        model = Activity
        fields = ['offer_1', 'offer_2', 'order']
        widgets = {
            'offer_1': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Angebot 1', 'aria-label': 'Angebot 1'}),
            'offer_2': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Angebot 2', 'aria-label': 'Angebot 2'}),
            'order': forms.NumberInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['offer_2'].required = True
