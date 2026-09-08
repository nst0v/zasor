(() => {
  const counterId = Number(document.currentScript?.dataset.metricaId);
  if (!Number.isSafeInteger(counterId) || counterId <= 0) return;

  const goals = new Set([
    "lead_submit", "lead_form_open", "phone_click", "messenger_click", "avito_click", "email_click",
  ]);

  // Only fixed event names leave the page; no form values or arbitrary parameters.
  const reachGoal = (goal) => {
    if (!goals.has(goal) || typeof window.ym !== "function") return;
    try {
      window.ym(counterId, "reachGoal", goal);
    } catch (_) {
      // Analytics must never interrupt a call or a successfully submitted form.
    }
  };
  window.siteAnalytics = { reachGoal };

  document.addEventListener("click", (event) => {
    const link = event.target.closest?.("a[href]");
    if (!link) return;
    const href = link.getAttribute("href") || "";
    if (/^tel:/i.test(href)) reachGoal("phone_click");
    else if (/^mailto:/i.test(href)) reachGoal("email_click");
    else if (["messenger_click", "avito_click"].includes(link.dataset.metricaGoal)) {
      reachGoal(link.dataset.metricaGoal);
    }
  });

  // Non-AJAX fallback: the server marks only a saved lead with this flash message.
  if (document.querySelector(".messages .lead-success")) reachGoal("lead_submit");
})();
