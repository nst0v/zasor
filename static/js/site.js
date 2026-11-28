const siteHeader = document.querySelector(".site-header");
if (siteHeader) {
  let headerTicking = false;

  const updateHeaderState = () => {
    siteHeader.classList.toggle("is-scrolled", window.scrollY > 24);
    headerTicking = false;
  };

  window.addEventListener(
    "scroll",
    () => {
      if (headerTicking) return;
      headerTicking = true;
      requestAnimationFrame(updateHeaderState);
    },
    { passive: true },
  );

  updateHeaderState();
}

const toggle = document.querySelector("[data-menu-toggle]");
const menu = document.querySelector("[data-menu]");
if (toggle && menu) {
  const closeMenu = (returnFocus = false) => {
    menu.classList.remove("is-open");
    document.body.classList.remove("is-menu-open");
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-label", "Открыть меню");
    if (returnFocus) toggle.focus();
  };

  toggle.addEventListener("click", () => {
    const opened = menu.classList.toggle("is-open");
    document.body.classList.toggle("is-menu-open", opened);
    toggle.setAttribute("aria-expanded", opened);
    toggle.setAttribute("aria-label", opened ? "Закрыть меню" : "Открыть меню");
    if (opened) {
      requestAnimationFrame(() => menu.querySelector("a, button")?.focus());
    }
  });

  document.addEventListener("click", (e) => {
    if (!menu.contains(e.target) && !toggle.contains(e.target)) {
      closeMenu();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && menu.classList.contains("is-open")) {
      closeMenu(true);
    }
  });

  menu.querySelectorAll("a, button[data-open-sheet]").forEach((item) => {
    item.addEventListener("click", () => closeMenu());
  });

  window.matchMedia("(min-width: 1121px)").addEventListener("change", (event) => {
    if (event.matches) closeMenu();
  });
}

const mobileCall = document.querySelector(".mobile-call");
if (mobileCall) {
  const mobileViewport = window.matchMedia("(max-width: 640px)");
  const heroActions = document.querySelector(".hero-actions");
  let mobileCallTicking = false;

  const updateMobileCall = () => {
    if (!mobileViewport.matches) {
      mobileCall.classList.remove("is-visible");
    } else if (heroActions) {
      const rect = heroActions.getBoundingClientRect();
      const actionsAreVisible = rect.bottom > 0 && rect.top < window.innerHeight;
      mobileCall.classList.toggle("is-visible", !actionsAreVisible);
    } else {
      mobileCall.classList.toggle("is-visible", window.scrollY > 160);
    }
    mobileCallTicking = false;
  };

  const scheduleMobileCallUpdate = () => {
    if (mobileCallTicking) return;
    mobileCallTicking = true;
    requestAnimationFrame(updateMobileCall);
  };

  window.addEventListener("scroll", scheduleMobileCallUpdate, { passive: true });
  window.addEventListener("resize", scheduleMobileCallUpdate, { passive: true });
  mobileViewport.addEventListener("change", updateMobileCall);
  updateMobileCall();
}

document.querySelectorAll("[data-phone-mask]").forEach((input) => {
  const subscriberDigits = () => {
    const digits = input.value.replace(/\D/g, "");
    if (digits.length === 10) return digits;
    if (digits.length === 11 && /^[78]/.test(digits)) return digits.slice(1);
    return null;
  };

  const validatePhone = () => {
    input.setCustomValidity(
      !input.value.trim() || subscriberDigits() ? "" : "Введите номер телефона полностью.",
    );
  };

  // Leave native typing, selection, deletion and autofill intact. Format only
  // after editing, and never truncate an invalid or incomplete number.
  input.addEventListener("input", validatePhone);
  input.addEventListener("blur", () => {
    const digits = subscriberDigits();
    if (digits) {
      input.value = `+7 (${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6, 8)}-${digits.slice(8, 10)}`;
    }
    validatePhone();
  });
});

function trapFocus(container, e) {
  if (e.key !== "Tab" || !container) return;
  const focusable = container.querySelectorAll(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
  );
  const list = [...focusable].filter((el) => !el.hasAttribute("disabled") && el.offsetParent !== null);
  if (!list.length) return;
  const first = list[0];
  const last = list[list.length - 1];
  if (e.shiftKey) {
    if (document.activeElement === first) {
      e.preventDefault();
      last.focus();
    }
  } else if (document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

function initLeadSheet() {
  const sheet = document.getElementById("lead-sheet");
  const form = document.getElementById("site-lead-form");
  if (!sheet || !form) return;

  const titleEl = sheet.querySelector("[data-lead-sheet-title]");
  const subtitleEl = sheet.querySelector("[data-lead-sheet-subtitle]");
  const defaultTitle = titleEl?.textContent?.trim() || "";
  const defaultSubtitle = subtitleEl?.textContent?.trim() || "";
  let lastTrigger = null;
  let submitting = false;

  const panel = sheet.querySelector(".site-sheet__panel");
  const status = form.querySelector("[data-lead-form-status]");
  const submitButton = form.querySelector("[data-lead-submit]");
  const submitLabel = form.querySelector("[data-lead-submit-label]");

  const clearErrors = () => {
    form.querySelectorAll('[aria-invalid="true"]').forEach((field) => field.removeAttribute("aria-invalid"));
    form.querySelectorAll("[data-error-for]").forEach((error) => {
      error.hidden = true;
      error.textContent = "";
    });
  };

  const showStatus = (message, type) => {
    if (!status) return;
    status.textContent = message;
    status.hidden = false;
    status.classList.toggle("is-success", type === "success");
    status.classList.toggle("is-error", type === "error");
  };

  const showErrors = (errors = {}) => {
    Object.entries(errors).forEach(([name, messages]) => {
      const field = form.elements.namedItem(name);
      if (field && typeof field.setAttribute === "function") field.setAttribute("aria-invalid", "true");
      const error = form.querySelector(`[data-error-for="${name}"]`);
      if (error) {
        error.textContent = Array.isArray(messages) ? messages[0] : String(messages);
        error.hidden = false;
      }
    });
  };

  const applyCopy = (trigger) => {
    const t = trigger?.getAttribute("data-sheet-title");
    const s = trigger?.getAttribute("data-sheet-subtitle");
    if (titleEl) titleEl.textContent = t != null && t !== "" ? t : defaultTitle;
    if (subtitleEl) subtitleEl.textContent = s != null && s !== "" ? s : defaultSubtitle;
  };

  const applyFields = (trigger) => {
    const lt = form.querySelector('[name="lead_type"]');
    if (lt) lt.value = (trigger && trigger.getAttribute("data-lead-type")) || "general";
    const svc = form.querySelector('[name="service"]');
    if (!svc) return;
    const sid = trigger?.getAttribute("data-lead-service");
    if (sid != null && sid !== "") svc.value = sid;
    else svc.selectedIndex = 0;
  };

  const open = (trigger) => {
    lastTrigger = trigger || null;
    applyCopy(trigger);
    applyFields(trigger);
    if (status?.classList.contains("is-success")) {
      status.hidden = true;
      status.classList.remove("is-success");
      if (submitLabel) submitLabel.textContent = "Отправить заявку";
    }
    sheet.classList.add("is-open");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-sheet-open");
    window.siteAnalytics?.reachGoal("lead_form_open");
    const focusable = form.querySelector(
      'input[name="name"], input[type="text"], input:not([type="hidden"])',
    );
    window.setTimeout(() => (focusable || form).focus(), 40);
  };

  form.addEventListener("input", (event) => {
    const name = event.target?.name;
    if (!name) return;
    event.target.removeAttribute("aria-invalid");
    const error = form.querySelector(`[data-error-for="${name}"]`);
    if (error) {
      error.hidden = true;
      error.textContent = "";
    }
  });

  form.addEventListener("submit", async (event) => {
    if (!window.fetch) return;
    if (submitting) {
      event.preventDefault();
      return;
    }
    event.preventDefault();
    clearErrors();
    if (status) status.hidden = true;
    submitting = true;
    if (submitButton) submitButton.disabled = true;
    if (submitLabel) submitLabel.textContent = "Отправляем…";

    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        credentials: "same-origin",
        headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
      });
      const data = await response.json();
      if (!response.ok || !data.ok) {
        if (typeof data.form_time === "string") {
          const timingField = form.elements.namedItem("form_time");
          if (timingField) {
            // Keep the user's fields intact; retries always require a click.
            // Also update reset's value so success cannot restore an old token.
            timingField.value = data.form_time;
            timingField.defaultValue = data.form_time;
          }
        }
        showErrors(data.errors);
        showStatus(data.message || "Не удалось отправить заявку. Проверьте поля формы.", "error");
        const firstInvalid = form.querySelector('[aria-invalid="true"]:not([type="hidden"])');
        (firstInvalid || status)?.focus();
        return;
      }

      window.siteAnalytics?.reachGoal("lead_submit");
      form.reset();
      form.querySelector('[name="phone"]')?.setCustomValidity("");
      showStatus(data.message || "Заявка принята. Мы скоро перезвоним.", "success");
      if (submitLabel) submitLabel.textContent = "Заявка принята";
    } catch (error) {
      showStatus("Не удалось связаться с сервером. Попробуйте ещё раз или позвоните нам.", "error");
    } finally {
      submitting = false;
      if (submitButton) submitButton.disabled = false;
      if (submitLabel && !status?.classList.contains("is-success")) submitLabel.textContent = "Отправить заявку";
    }
  });

  const close = () => {
    sheet.classList.remove("is-open");
    sheet.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-sheet-open");
    if (lastTrigger && typeof lastTrigger.focus === "function") {
      window.setTimeout(() => lastTrigger.focus(), 0);
    }
  };

  document.querySelectorAll('[data-open-sheet="lead"]').forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      open(el);
    });
  });

  sheet.querySelectorAll("[data-sheet-close]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      close();
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && sheet.classList.contains("is-open")) {
      e.preventDefault();
      close();
    }
    if (e.key === "Tab" && sheet.classList.contains("is-open")) trapFocus(panel, e);
  });
}

function initReviewSheet() {
  const sheet = document.getElementById("review-sheet");
  if (!sheet) return;

  const panel = sheet.querySelector(".site-sheet__panel");
  const form = sheet.querySelector("form");
  let lastTrigger = null;

  sheet.querySelectorAll("[data-review-error-for]").forEach((error) => {
    const field = form?.elements.namedItem(error.dataset.reviewErrorFor);
    if (!field || typeof field.setAttribute !== "function") return;
    field.setAttribute("aria-invalid", "true");
    field.setAttribute("aria-describedby", error.id);
  });

  const open = (trigger = null) => {
    lastTrigger = trigger;
    sheet.classList.add("is-open");
    sheet.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-sheet-open");
    const first = sheet.querySelector('[aria-invalid="true"]')
      || sheet.querySelector('input[name="name"], input:not([type="hidden"])');
    window.setTimeout(() => first?.focus(), 40);
  };

  const close = () => {
    sheet.classList.remove("is-open");
    sheet.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-sheet-open");
    lastTrigger?.focus();
  };

  document.querySelectorAll("[data-open-review-sheet]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      open(el);
    });
  });

  sheet.querySelectorAll("[data-review-sheet-close]").forEach((el) => {
    el.addEventListener("click", (e) => {
      e.preventDefault();
      close();
    });
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && sheet.classList.contains("is-open")) {
      e.preventDefault();
      close();
    }
    if (e.key === "Tab" && sheet.classList.contains("is-open")) trapFocus(panel, e);
  });

  if (sheet.dataset.openOnLoad === "true") open();
}

initLeadSheet();
initReviewSheet();

document.querySelectorAll(".gallery-reel").forEach((reel) => {
  const video = reel.querySelector("video");
  const btn = reel.querySelector(".reel-play-btn");
  if (!video || !btn) return;

  const setPlaying = (playing) => btn.classList.toggle("is-playing", playing);

  btn.addEventListener("click", () => {
    video.play().catch(() => {});
    setPlaying(true);
  });

  video.addEventListener("click", () => {
    if (video.paused) {
      video.play();
      setPlaying(true);
    } else {
      video.pause();
      setPlaying(false);
    }
  });

  video.addEventListener("pause", () => setPlaying(false));
  video.addEventListener("ended", () => setPlaying(false));
});
