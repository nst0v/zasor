import time

from django import forms
from django.core import signing

_MIN_FILL_SECONDS = 3
_TOKEN_MAX_AGE = 3600  # 1 hour


class HoneypotFormMixin(forms.Form):
    website = forms.CharField(required=False, widget=forms.HiddenInput)
    form_time = forms.CharField(required=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing_classes = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{existing_classes} ym-disable-keys".strip()
        if not self.is_bound:
            self.initial.setdefault("form_time", signing.dumps(time.time()))

    def clean_website(self):
        value = self.cleaned_data.get("website")
        if value:
            raise forms.ValidationError("Проверка формы не пройдена.")
        return value

    def clean_form_time(self):
        token = self.cleaned_data.get("form_time", "")
        if not token:
            raise forms.ValidationError(
                f"Не удалось проверить форму. Повторите отправку через {_MIN_FILL_SECONDS} секунды.",
                code="missing_token",
            )
        try:
            ts = signing.loads(token, max_age=_TOKEN_MAX_AGE)
        except signing.SignatureExpired:
            raise forms.ValidationError(
                f"Срок действия формы истёк. Повторите отправку через {_MIN_FILL_SECONDS} секунды.",
                code="expired_token",
            )
        except signing.BadSignature:
            raise forms.ValidationError(
                f"Не удалось проверить подлинность формы. Повторите отправку через {_MIN_FILL_SECONDS} секунды.",
                code="invalid_token",
            )
        if (time.time() - ts) < _MIN_FILL_SECONDS:
            raise forms.ValidationError(
                f"Форма заполнена слишком быстро. Подождите {_MIN_FILL_SECONDS} секунды и отправьте её ещё раз.",
                code="too_fast",
            )
        return token
