from unittest.mock import patch

from django.shortcuts import get_object_or_404
from django.test import RequestFactory, TestCase, override_settings

from .models import Service
from .views import ServiceDetailView


ORIGIN = "https://xn--80aafbeghwdm3cxacme.xn--p1ai"
WINTER_SLUGS = (
    "otogrev-kanalizacii",
    "otogrev-vodoprovoda-parogeneratorom",
    "otogrev-livnevoy-kanalizacii",
)
HYDRO = "gidrodinamicheskaya-prochistka"
MECHANICAL = "mekhanicheskaya-prochistka"
DIAGNOSTICS = "videoinspetsiya-kanalizacionnyh-trub"
PLUMBING = "santehnik-v-kvartire"


def make_service(slug, *, published=True, sort_order=100):
    return Service.objects.create(
        title=slug, slug=slug, short_description="Описание", full_description="Описание услуги",
        hero_title="Услуга в Омске", hero_subtitle="Описание", is_published=published, sort_order=sort_order,
    )


def case_insensitive_object(view, queryset=None):
    """Emulate the production MySQL collation with SQLite's explicit iexact."""
    return get_object_or_404(view.get_queryset(), slug__iexact=view.kwargs["slug"])


@override_settings(PUBLIC_SITE_URL=ORIGIN)
class ServiceCanonicalUrlTest(TestCase):
    def setUp(self):
        self.service = make_service(HYDRO)

    def test_case_insensitive_match_redirects_with_original_tracking_query(self):
        with patch.object(ServiceDetailView, "get_object", case_insensitive_object):
            response = self.client.get(
                f"/{HYDRO.upper()}/?utm_source=direct&utm_term=a%2Bb&yclid=123&etext=abc&tag=1&tag=2"
            )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(
            response["Location"],
            f"/{HYDRO}/?utm_source=direct&utm_term=a%2Bb&yclid=123&etext=abc&tag=1&tag=2",
        )

    def test_head_redirects_to_the_same_object_url(self):
        with patch.object(ServiceDetailView, "get_object", case_insensitive_object):
            response = self.client.head(f"/{HYDRO.upper()}/?yclid=123")
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], self.service.get_absolute_url() + "?yclid=123")

    def test_canonical_service_page_stays_200_and_has_clean_canonical_and_og(self):
        response = self.client.get(self.service.get_absolute_url() + "?utm_source=direct&yclid=123")
        expected = ORIGIN + self.service.get_absolute_url()
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'<link rel="canonical" href="{expected}">', count=1)
        self.assertContains(response, f'<meta property="og:url" content="{expected}">', count=1)

    def test_context_uses_the_object_url_even_for_an_alias_request(self):
        request = RequestFactory().get(f"/{HYDRO.upper()}/?utm_source=direct")
        view = ServiceDetailView()
        view.setup(request, slug=HYDRO.upper())
        view.object = self.service
        context = view.get_context_data()
        self.assertEqual(context["canonical_url"], ORIGIN + self.service.get_absolute_url())

    def test_draft_service_is_not_redirected_or_exposed_by_case_insensitive_lookup(self):
        make_service("hidden-service", published=False)
        with patch.object(ServiceDetailView, "get_object", case_insensitive_object):
            response = self.client.get("/HIDDEN-SERVICE/")
        self.assertEqual(response.status_code, 404)
        self.assertNotIn("Location", response)

    def test_unknown_slug_stays_404_with_case_insensitive_lookup(self):
        with patch.object(ServiceDetailView, "get_object", case_insensitive_object):
            response = self.client.get("/NOT-A-SERVICE/")
        self.assertEqual(response.status_code, 404)


class RelatedServiceTopicsTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for index, slug in enumerate((HYDRO, MECHANICAL, DIAGNOSTICS, PLUMBING, *WINTER_SLUGS)):
            make_service(slug, sort_order=index)

    def related_slugs(self, slug):
        response = self.client.get(f"/{slug}/")
        self.assertEqual(response.status_code, 200)
        return list(response.context["related_services"].values_list("slug", flat=True))

    def test_every_winter_page_prioritizes_the_other_two_winter_services(self):
        for slug in WINTER_SLUGS:
            with self.subTest(slug=slug):
                self.assertEqual(
                    self.related_slugs(slug),
                    [item for item in WINTER_SLUGS if item != slug] + [DIAGNOSTICS],
                )

    def test_cleaning_and_diagnostics_pages_keep_relevant_methods(self):
        expectations = {
            HYDRO: [MECHANICAL, DIAGNOSTICS, PLUMBING],
            MECHANICAL: [HYDRO, DIAGNOSTICS, PLUMBING],
            DIAGNOSTICS: [HYDRO, MECHANICAL, PLUMBING],
            PLUMBING: [MECHANICAL, HYDRO, DIAGNOSTICS],
        }
        for slug, related in expectations.items():
            with self.subTest(slug=slug):
                self.assertEqual(self.related_slugs(slug), related)

    def test_draft_or_deleted_preferences_are_replaced_by_published_fallbacks(self):
        Service.objects.filter(slug__in=(WINTER_SLUGS[1], DIAGNOSTICS, HYDRO)).update(is_published=False)
        Service.objects.filter(slug=MECHANICAL).delete()
        make_service("fallback-service", sort_order=0)
        self.assertEqual(self.related_slugs(WINTER_SLUGS[0]), [WINTER_SLUGS[2], "fallback-service", PLUMBING])

    def test_related_services_never_repeat_or_include_the_current_or_a_draft(self):
        make_service("unpublished-fallback", published=False, sort_order=0)
        for slug in (HYDRO, MECHANICAL, DIAGNOSTICS, PLUMBING, *WINTER_SLUGS):
            with self.subTest(slug=slug):
                related = self.related_slugs(slug)
                self.assertLessEqual(len(related), 3)
                self.assertEqual(len(related), len(set(related)))
                self.assertNotIn(slug, related)
                self.assertNotIn("unpublished-fallback", related)

    def test_unknown_service_uses_stable_published_fallback_order(self):
        current = make_service("custom-service", sort_order=0)
        make_service("unpublished-fallback", published=False, sort_order=0)
        self.assertEqual(self.related_slugs(current.slug), [HYDRO, MECHANICAL, DIAGNOSTICS])

    def test_related_services_allow_fewer_than_three_when_no_fallback_exists(self):
        Service.objects.exclude(slug__in=WINTER_SLUGS[:2]).delete()
        self.assertEqual(self.related_slugs(WINTER_SLUGS[0]), [WINTER_SLUGS[1]])
