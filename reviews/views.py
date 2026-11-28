from html import escape

from django.contrib import messages
from django.shortcuts import redirect
from django.views.generic import ListView

from core.spam import is_rate_limited
from core.notifications import send_notification
from core.seo import public_url
from .forms import ReviewForm
from .models import Review


class ReviewListView(ListView):
    model = Review
    context_object_name = "reviews"
    template_name = "reviews/review_list.html"
    paginate_by = 8
    queryset = Review.objects.filter(is_published=True).order_by("-created_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.setdefault("form", ReviewForm())
        context["seo_title"] = "Отзывы клиентов о прочистке канализации в Омске"
        context["seo_description"] = "Отзывы частных и коммерческих клиентов о сантехнических работах, прочистке и диагностике канализации."
        page = context["page_obj"].number
        context["canonical_url"] = public_url(self.request.path) + (f"?page={page}" if page > 1 else "")
        if page > 1:
            context["seo_title"] += f" — страница {page}"
            context["seo_description"] += f" Страница {page}."
        return context

    def _render_form_errors(self, form, *, status=422):
        if "form_time" in form.errors:
            # Keep the input and original error, but let the next attempt use a
            # fresh token instead of repeatedly submitting an expired one.
            form.data = form.data.copy()
            form.data["form_time"] = ReviewForm().initial["form_time"]
        self.object_list = self.get_queryset()
        return self.render_to_response(
            self.get_context_data(form=form, review_form_open=True),
            status=status,
        )

    def post(self, request, *args, **kwargs):
        form = ReviewForm(request.POST)
        if is_rate_limited(request, "review", limit=3, window=3600):
            form.add_error(None, "Слишком много отзывов с вашего адреса. Попробуйте позже.")
            return self._render_form_errors(form, status=429)
        if form.is_valid():
            review = form.save()
            stars = "⭐" * min(5, max(1, review.rating))
            send_notification(
                f"{stars} <b>Новый отзыв</b>\n"
                f"👤 {escape(review.name)}  •  🌟 {review.rating}/5\n"
                f"💬 {escape(review.text)}"
            )
            messages.success(request, "Спасибо! Отзыв появится на сайте после проверки.")
        else:
            return self._render_form_errors(form)
        return redirect("reviews:list")
