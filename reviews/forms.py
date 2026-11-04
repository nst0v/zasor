from django import forms

from core.forms import HoneypotFormMixin
from .models import Review


class ReviewForm(HoneypotFormMixin, forms.ModelForm):
    consent = forms.BooleanField(
        required=True,
        error_messages={"required": "Необходимо дать согласие на обработку персональных данных."},
    )

    def __init__(self, *args, **kwargs):
        # The global lead form appears on this page as well.
        kwargs.setdefault("auto_id", "id_review_%s")
        super().__init__(*args, **kwargs)

    class Meta:
        model = Review
        fields = ("name", "text", "rating")
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "Ваше имя", "autocomplete": "name"}),
            "text": forms.Textarea(attrs={"placeholder": "Расскажите, как прошла работа", "rows": 4}),
        }
