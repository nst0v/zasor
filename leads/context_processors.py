from django.core.cache import cache

from .forms import LeadForm


def global_lead_form(request):
    form = LeadForm(initial={"source_page": request.get_full_path() or "/"})
    # Reuse cached services list to avoid a duplicate DB query.
    # This form is display-only; validation uses a fresh form in LeadCreateView.
    cached = cache.get("published_services_list")
    if cached is not None:
        form.fields["service"].choices = [("", "---------")] + [
            (s.pk, str(s)) for s in cached
        ]
    return {"global_lead_form": form}
