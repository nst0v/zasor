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
            "name": forms.TextInput(
                attrs={
                    "placeholder": "Например, Иван",
                    "autocomplete": "name",
                    "minlength": 2,
                }
            ),
            "phone": forms.TextInput(
                attrs={
                    "placeholder": "+7 (___) ___-__-__",
                    "data-phone-mask": "1",
                    "type": "tel",
                    "inputmode": "tel",
                    "autocomplete": "tel",
                }
            ),
            "problem_description": forms.Textarea(
                attrs={"placeholder": "Например: вода не уходит в раковине", "rows": 3}
            ),
            "service": forms.Select(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from services.models import Service

        self.fields["service"].queryset = Service.objects.filter(is_published=True)
        self.fields["service"].empty_label = "Выберите услугу (необязательно)"

    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Необходимо дать согласие на обработку персональных данных."},
    )

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) == 10:
            subscriber = digits
        elif len(digits) == 11 and digits[0] in {"7", "8"}:
            subscriber = digits[1:]
        else:
            raise forms.ValidationError("Введите корректный телефон.")
        return f"+7 ({subscriber[:3]}) {subscriber[3:6]}-{subscriber[6:8]}-{subscriber[8:]}"

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Укажите имя — минимум 2 символа.")
        return name

    def clean_problem_description(self):
        return self.cleaned_data.get("problem_description", "").strip()

    def clean_lead_type(self):
        lead_type = self.cleaned_data.get("lead_type") or Lead.GENERAL
        return lead_type if lead_type in dict(Lead.LEAD_TYPES) else Lead.GENERAL
