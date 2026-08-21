from django import forms

from core.forms import HoneypotFormMixin
from .models import Lead


class LeadForm(HoneypotFormMixin, forms.ModelForm):
    source_page = forms.CharField(required=False, widget=forms.HiddenInput)
    lead_type = forms.CharField(required=False, widget=forms.HiddenInput)

    class Meta:
        model = Lead
        fields = ("lead_type", "name", "phone", "problem_description", "service", "source_page")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ваше имя", "autocomplete": "name"}),
            "phone": forms.TextInput(
                attrs={
                    "placeholder": "+7 (___) ___-__-__",
                    "data-phone-mask": "1",
                    "type": "tel",
                    "inputmode": "tel",
                    "autocomplete": "tel",
                }
            ),
            "problem_description": forms.Textarea(attrs={"placeholder": "Что случилось?", "rows": 3}),
            "service": forms.Select(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from services.models import Service
        self.fields["service"].queryset = Service.objects.filter(is_published=True)

    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Необходимо дать согласие на обработку персональных данных."},
    )

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = [ch for ch in phone if ch.isdigit()]
        if len(digits) < 10:
            raise forms.ValidationError("Введите корректный телефон.")
        return phone

    def clean_lead_type(self):
        lead_type = self.cleaned_data.get("lead_type") or Lead.GENERAL
        return lead_type if lead_type in dict(Lead.LEAD_TYPES) else Lead.GENERAL
