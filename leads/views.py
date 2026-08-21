import logging
from html import escape

from django.contrib import messages
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.generic import CreateView

from core.spam import is_rate_limited
from core.notifications import send_notification
from .forms import LeadForm

logger = logging.getLogger(__name__)


def _safe_redirect(url, request, fallback="home"):
    """Перенаправляет только на безопасный внутренний URL, иначе — на fallback."""
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts=request.get_host()):
        return redirect(url)
    return redirect(fallback)


class LeadCreateView(CreateView):
    form_class = LeadForm
    http_method_names = ["post"]

    def form_valid(self, form):
        if is_rate_limited(self.request, "lead", limit=5, window=3600):
            messages.error(self.request, "Слишком много заявок с вашего адреса. Попробуйте позже.")
            next_url = self.request.POST.get("next") or self.request.META.get("HTTP_REFERER")
            return _safe_redirect(next_url, self.request, fallback="home")
        lead = form.save()
        digits = "".join(ch for ch in lead.phone if ch.isdigit())
        tel = f"+7{digits[-10:]}" if len(digits) >= 10 else digits
        lines = [
            f"📬 <b>Заявка #{lead.pk}</b>",
            f"👤 {escape(lead.name)}",
            f"📞 <a href=\"tel:{escape(tel, quote=True)}\">{escape(lead.phone)}</a>",
        ]
        if lead.service:
            lines.append(f"🔧 {escape(str(lead.service))}")
        if lead.problem_description:
            lines.append(f"💬 {escape(lead.problem_description)}")
        send_notification("\n".join(lines))
        messages.success(self.request, "Заявка отправлена. Мы перезвоним в ближайшее время.")
        next_url = self.request.POST.get("next") or lead.source_page
        return _safe_redirect(next_url, self.request, fallback="home")

    def form_invalid(self, form):
        messages.error(self.request, "Проверьте имя и телефон. Заявка не отправлена.")
        next_url = self.request.POST.get("next") or self.request.META.get("HTTP_REFERER")
        return _safe_redirect(next_url, self.request, fallback="home")
