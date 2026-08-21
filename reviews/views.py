from html import escape

from django.contrib import messages
from django.shortcuts import redirect
from django.views.generic import ListView

from core.spam import is_rate_limited
from core.notifications import send_notification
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
        context["form"] = ReviewForm()
        context["seo_title"] = "Отзывы клиентов о прочистке канализации в Омске"
        context["seo_description"] = "Отзывы частных и коммерческих клиентов о сантехнических работах, прочистке и диагностике канализации."
        return context

    def post(self, request, *args, **kwargs):
        if is_rate_limited(request, "review", limit=3, window=3600):
            messages.error(request, "Слишком много отзывов с вашего адреса. Попробуйте позже.")
            return redirect("reviews:list")
        form = ReviewForm(request.POST)
        if form.is_valid():
            review = form.save()
            stars = "⭐" * review.rating
            send_notification(
                f"{stars} <b>Новый отзыв</b>\n"
                f"👤 {escape(review.name)}  •  🌟 {review.rating}/5\n"
                f"💬 {escape(review.text)}"
            )
            messages.success(request, "Спасибо! Отзыв появится на сайте после проверки.")
        else:
            messages.error(request, "Проверьте поля формы.")
        return redirect("reviews:list")
