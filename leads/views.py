import logging
from html import escape

from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import CreateView

from core.spam import is_rate_limited
from core.notifications import send_notification
from .forms import LeadForm
from .middleware import ATTRIBUTION_SESSION_KEY, source_path

logger = logging.getLogger(__name__)


def _wants_json(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _json_form_errors(form):
    return {
        field: [str(error) for error in errors]
        for field, errors in form.errors.items()
    }


def _safe_redirect(url, request, fallback="home"):
    """Перенаправляет только на безопасный внутренний URL, иначе — на fallback."""
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts=request.get_host()):
        return redirect(url)
    return redirect(fallback)


class LeadCreateView(CreateView):
    form_class = LeadForm
    http_method_names = ["post"]

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if "data" in kwargs:
            data = kwargs["data"].copy()
            # Normalize before ModelForm validates the 255-character model field.
            data["source_page"] = source_path(data.get("source_page", ""))
            kwargs["data"] = data
        return kwargs

    def form_valid(self, form):
        if is_rate_limited(self.request, "lead", limit=5, window=3600):
            message = "Слишком много заявок с вашего адреса. Попробуйте немного позже."
            if _wants_json(self.request):
                return JsonResponse({"ok": False, "message": message}, status=429)
            messages.error(self.request, message)
            next_url = self.request.POST.get("next") or self.request.META.get("HTTP_REFERER")
            return _safe_redirect(next_url, self.request, fallback="home")
        lead = form.save(commit=False)
        lead.advertising_source = self.request.session.get(ATTRIBUTION_SESSION_KEY, {}).copy()
        lead.save()
        digits = "".join(ch for ch in lead.phone if ch.isdigit())
        tel = f"+7{digits[-10:]}" if len(digits) >= 10 else digits
        lines = [
            f"📬 <b>Заявка #{lead.pk}</b>",
            f"🕒 {timezone.localtime(lead.created_at):%d.%m.%Y %H:%M}",
            f"📌 Тип: {escape(lead.get_lead_type_display())}",
            f"👤 Имя: {escape(lead.name)}",
            f"📞 Телефон: <a href=\"tel:{escape(tel, quote=True)}\">{escape(lead.phone)}</a>",
        ]
        if lead.service:
            lines.append(f"🔧 Услуга: {escape(str(lead.service))}")
        if lead.problem_description:
            lines.append(f"💬 Комментарий: {escape(lead.problem_description)}")
        send_notification("\n".join(lines))
        message = "Заявка принята. Мы перезвоним в ближайшее время."
        if _wants_json(self.request):
            return JsonResponse({"ok": True, "message": message, "lead_id": lead.pk}, status=201)
        messages.success(self.request, message, extra_tags="lead-success")
        next_url = self.request.POST.get("next") or lead.source_page
        return _safe_redirect(next_url, self.request, fallback="home")

    def form_invalid(self, form):
        message = "Проверьте отмеченные поля — заявка пока не отправлена."
        if _wants_json(self.request):
            return JsonResponse(
                {"ok": False, "message": message, "errors": _json_form_errors(form)},
                status=422,
            )
        messages.error(self.request, message)
        next_url = self.request.POST.get("next") or self.request.META.get("HTTP_REFERER")
        return _safe_redirect(next_url, self.request, fallback="home")
