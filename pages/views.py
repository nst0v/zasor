from django.views.generic import TemplateView


class SeoTemplateView(TemplateView):
    seo_title = ""
    seo_description = ""

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["seo_title"] = self.seo_title
        context["seo_description"] = self.seo_description
        return context


class AboutView(SeoTemplateView):
    template_name = "pages/about.html"
    seo_title = "О компании - аварийная сантехническая служба в Омске"
    seo_description = "Рассказываем о команде, оборудовании и подходе к прочистке канализации и сантехническим работам в Омске."


class ContactsView(SeoTemplateView):
    template_name = "pages/contacts.html"
    seo_title = "Контакты службы прочистки канализации в Омске"
    seo_description = "Адрес, электронная почта, телефон, график работы и форма заявки на прочистку канализации, отогрев труб и вызов сантехника."


class PrivacyView(SeoTemplateView):
    template_name = "pages/privacy.html"
    seo_title = "Политика конфиденциальности"
    seo_description = "Политика обработки персональных данных посетителей сайта."


class ConsentView(SeoTemplateView):
    template_name = "pages/consent.html"
    seo_title = "Согласие на обработку персональных данных"
    seo_description = "Условия согласия на обработку персональных данных при отправке форм на сайте."
