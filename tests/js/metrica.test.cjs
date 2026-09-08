const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const analyticsCode = fs.readFileSync(path.join(__dirname, "../../static/js/metrica.js"), "utf8");
const siteCode = fs.readFileSync(path.join(__dirname, "../../static/js/site.js"), "utf8");

function analytics({ counter = "12345678", savedLead = false, ym } = {}) {
  const calls = [];
  const listeners = {};
  const window = { ym: ym || ((...args) => calls.push(args)) };
  const document = {
    currentScript: { dataset: { metricaId: counter } },
    addEventListener: (name, callback) => { listeners[name] = callback; },
    querySelector: () => savedLead ? {} : null,
  };
  vm.runInNewContext(analyticsCode, { window, document });
  const click = (href, goal) => listeners.click({ target: { closest: () => ({
    getAttribute: () => href, dataset: { metricaGoal: goal },
  }) } });
  return { window, calls, click };
}

test("counter disabled or invalid does not attach analytics", () => {
  for (const counter of ["0", "-1", "abc", "9007199254740992"]) {
    const result = analytics({ counter, savedLead: true });
    assert.equal(result.window.siteAnalytics, undefined);
    assert.deepEqual(result.calls, []);
  }
});

test("contact clicks send only fixed goals, without contact values", () => {
  const result = analytics();
  result.click("tel:+79990000000");
  result.click("mailto:person@example.com");
  result.click("https://t.me/example", "messenger_click");
  result.click("https://avito.ru/example", "avito_click");
  result.click("/uslugi/");
  result.click("https://example.com", "lead_submit");
  assert.deepEqual(result.calls, [
    [12345678, "reachGoal", "phone_click"],
    [12345678, "reachGoal", "email_click"],
    [12345678, "reachGoal", "messenger_click"],
    [12345678, "reachGoal", "avito_click"],
  ]);
});

test("saved non-AJAX lead sends one goal; ordinary page sends none", () => {
  assert.deepEqual(analytics({ savedLead: true }).calls, [[12345678, "reachGoal", "lead_submit"]]);
  assert.deepEqual(analytics().calls, []);
});

test("blocked or throwing Metrica never interrupts site actions", () => {
  const result = analytics({ ym: () => { throw new Error("Blocked"); } });
  assert.doesNotThrow(() => result.click("tel:+79990000000"));
  delete result.window.ym;
  assert.doesNotThrow(() => result.window.siteAnalytics.reachGoal("lead_submit"));
});

test("arbitrary goals and extra payloads are not forwarded", () => {
  const result = analytics();
  result.window.siteAnalytics.reachGoal("unknown");
  result.window.siteAnalytics.reachGoal("lead_submit", { phone: "+79990000000" });
  assert.deepEqual(result.calls, [[12345678, "reachGoal", "lead_submit"]]);
});

async function submitLead(response, { enabled = true, reject = false } = {}) {
  const listeners = {};
  const goals = [];
  let reset = false;
  const form = {
    action: "/zayavka/",
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener: (name, callback) => { listeners[name] = callback; },
    reset: () => { reset = true; },
    elements: { namedItem: () => null },
  };
  const sheet = { querySelector: () => null, querySelectorAll: () => [] };
  const document = {
    querySelector: () => null,
    querySelectorAll: () => [],
    getElementById: (id) => ({ "lead-sheet": sheet, "site-lead-form": form })[id] || null,
    addEventListener: () => {},
  };
  const fetch = async () => {
    if (reject) throw new Error("Network failure");
    return { ok: response.status < 400, json: async () => response.data };
  };
  const window = { fetch, ...(enabled ? { siteAnalytics: { reachGoal: (goal) => goals.push(goal) } } : {}) };
  vm.runInNewContext(siteCode, { window, document, fetch, FormData: class {} });
  await listeners.submit({ preventDefault: () => {} });
  return { goals, reset };
}

test("AJAX success counts a lead after server confirmation", async () => {
  assert.deepEqual(await submitLead({ status: 201, data: { ok: true, lead_id: 42 } }), {
    goals: ["lead_submit"], reset: true,
  });
});

test("validation, rate limit and network failure do not count leads", async () => {
  for (const status of [422, 429, 500]) {
    assert.deepEqual(await submitLead({ status, data: { ok: false } }), { goals: [], reset: false });
  }
  assert.deepEqual(await submitLead({}, { reject: true }), { goals: [], reset: false });
});

test("successful form still works when analytics is disabled", async () => {
  assert.deepEqual(await submitLead({ status: 201, data: { ok: true } }, { enabled: false }), {
    goals: [], reset: true,
  });
});
