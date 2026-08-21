from django.test import TestCase
from django.urls import reverse


class AboutViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("pages:about"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("pages:about"))
        self.assertTemplateUsed(response, "pages/about.html")

    def test_seo_context(self):
        response = self.client.get(reverse("pages:about"))
        self.assertIn("seo_title", response.context)
        self.assertIn("seo_description", response.context)


class ContactsViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("pages:contacts"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("pages:contacts"))
        self.assertTemplateUsed(response, "pages/contacts.html")


class PrivacyViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("pages:privacy"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("pages:privacy"))
        self.assertTemplateUsed(response, "pages/privacy.html")


class ConsentViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("pages:consent"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("pages:consent"))
        self.assertTemplateUsed(response, "pages/consent.html")
