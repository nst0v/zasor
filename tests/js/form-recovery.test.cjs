const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const siteCode = fs.readFileSync(path.join(__dirname, "../../static/js/site.js"), "utf8");

function leadForm(responses) {
  const listeners = {};
  const requests = [];
  const goals = [];
  let resetCount = 0;
  let statusFocused = false;
  const fields = Object.fromEntries(Object.entries({
    form_time: "expired-token", name: "Иван", phone: "+7 (999) 123-45-67",
    problem_description: "Вода не уходит", service: "2", consent: "on",
  }).map(([name, value]) => [name, {
    name, value, defaultValue: "", type: name === "form_time" ? "hidden" : "text", attributes: {},
    setAttribute(key, value) { this.attributes[key] = value; },
    removeAttribute(key) { delete this.attributes[key]; },
    focus() { if (this.type === "hidden") throw new Error("Cannot focus a hidden token"); },
    setCustomValidity() {},
  }]));
  fields.form_time.defaultValue = fields.form_time.value;
  const classes = new Set();
  const status = {
    hidden: true, textContent: "",
    focus() { statusFocused = true; },
    classList: {
      contains: (name) => classes.has(name),
      toggle(name, enabled) { enabled ? classes.add(name) : classes.delete(name); },
    },
  };
  const button = { disabled: false };
  const label = { textContent: "Отправить заявку" };
  const form = {
    action: "/zayavka/",
    elements: { namedItem: (name) => fields[name] || null },
    addEventListener(name, callback) { listeners[name] = callback; },
    querySelector(selector) {
      if (selector === "[data-lead-form-status]") return status;
      if (selector === "[data-lead-submit]") return button;
      if (selector === "[data-lead-submit-label]") return label;
      if (selector === '[name="phone"]') return fields.phone;
      if (selector.includes('[aria-invalid="true"]')) {
        return Object.values(fields).find((field) => field.attributes["aria-invalid"] === "true"
          && (!selector.includes(':not([type="hidden"])') || field.type !== "hidden")) || null;
      }
      return null;
    },
    querySelectorAll(selector) {
      return selector === '[aria-invalid="true"]'
        ? Object.values(fields).filter((field) => field.attributes["aria-invalid"] === "true") : [];
    },
    reset() {
      resetCount += 1;
      Object.values(fields).forEach((field) => { field.value = field.defaultValue; });
    },
  };
  const sheet = { querySelector: () => null, querySelectorAll: () => [] };
  const document = {
    querySelector: () => null, querySelectorAll: () => [], addEventListener: () => {},
    getElementById: (id) => ({ "lead-sheet": sheet, "site-lead-form": form })[id] || null,
  };
  const fetch = async (_, options) => {
    requests.push(options.body.values);
    const response = responses.shift();
    if (!response) throw new Error("Unexpected automatic retry");
    return { ok: response.status < 400, json: async () => response.data };
  };
  const window = { fetch, siteAnalytics: { reachGoal: (goal) => goals.push(goal) } };
  class FormData {
    constructor() { this.values = Object.fromEntries(Object.entries(fields).map(([name, field]) => [name, field.value])); }
  }
  vm.runInNewContext(siteCode, { window, document, fetch, FormData });
  return {
    fields, requests, goals, status, button,
    submit: () => listeners.submit({ preventDefault() {} }),
    resetCount: () => resetCount, statusFocused: () => statusFocused,
  };
}

test("expired token is refreshed without losing fields or automatically resubmitting", async () => {
  const message = "Срок действия формы истёк. Повторите отправку через 3 секунды.";
  const page = leadForm([
    { status: 422, data: { ok: false, message, errors: { form_time: [message] }, form_time: "fresh-token" } },
    { status: 201, data: { ok: true, lead_id: 42 } },
  ]);
  const original = Object.fromEntries(Object.entries(page.fields).map(([name, field]) => [name, field.value]));

  await page.submit();

  assert.equal(page.requests.length, 1);
  assert.equal(page.fields.form_time.value, "fresh-token");
  assert.equal(page.fields.form_time.defaultValue, "fresh-token");
  for (const name of ["name", "phone", "problem_description", "service", "consent"]) {
    assert.equal(page.fields[name].value, original[name]);
  }
  assert.equal(page.resetCount(), 0);
  assert.deepEqual(page.goals, []);
  assert.equal(page.status.hidden, false);
  assert.equal(page.status.textContent, message);
  assert.equal(page.statusFocused(), true);
  assert.equal(page.button.disabled, false);

  await page.submit();

  assert.equal(page.requests.length, 2);
  assert.equal(page.requests[1].form_time, "fresh-token");
  assert.equal(page.requests[1].phone, original.phone);
  assert.deepEqual(page.goals, ["lead_submit"]);
  assert.equal(page.resetCount(), 1);
  assert.equal(page.fields.form_time.value, "fresh-token");
});

test("too-fast response preserves the existing token and shows the server's wait instruction", async () => {
  const message = "Форма заполнена слишком быстро. Подождите 3 секунды и отправьте её ещё раз.";
  const page = leadForm([{ status: 422, data: { ok: false, message, errors: { form_time: [message] } } }]);

  await page.submit();

  assert.equal(page.fields.form_time.value, "expired-token");
  assert.equal(page.status.textContent, message);
  assert.equal(page.statusFocused(), true);
  assert.equal(page.requests.length, 1);
  assert.equal(page.resetCount(), 0);
  assert.deepEqual(page.goals, []);
});
