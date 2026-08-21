from django import forms

from core.forms import HoneypotFormMixin
from .models import Review


class ReviewForm(HoneypotFormMixin, forms.ModelForm):
    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Необходимо дать согласие на обработку персональных данных."},
    )

    class Meta:
        model = Review
        fields = ("name", "text", "rating")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ваше имя", "autocomplete": "name"}),
            "text": forms.Textarea(attrs={"placeholder": "Расскажите, как прошла работа", "rows": 4}),
            "rating": forms.Select(choices=[(5, "5 - отлично"), (4, "4 - хорошо"), (3, "3 - нормально")]),
        }
