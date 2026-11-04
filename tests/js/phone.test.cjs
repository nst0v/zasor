const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const siteCode = fs.readFileSync(path.join(__dirname, "../../static/js/site.js"), "utf8");

function phoneInput() {
  const listeners = {};
  const input = {
    value: "",
    validityMessage: "",
    selectionStart: 0,
    selectionEnd: 0,
    addEventListener: (name, callback) => { listeners[name] = callback; },
    setCustomValidity: (message) => { input.validityMessage = message; },
  };
  const document = {
    querySelector: () => null,
    querySelectorAll: (selector) => selector === "[data-phone-mask]" ? [input] : [],
    getElementById: () => null,
    addEventListener: () => {},
  };
  vm.runInNewContext(siteCode, { document, window: {} });
  const edit = (value, start = value.length, end = start) => {
    input.value = value;
    input.selectionStart = start;
    input.selectionEnd = end;
    listeners.input();
  };
  return { input, edit, blur: () => listeners.blur() };
}

test("typing and deleting preserve the native input value, caret and selection", () => {
  const { input, edit } = phoneInput();
  for (const value of ["9", "90", "904", "+7 (904) 582-89-5", "+7 (904) 582-89-", ""]) {
    edit(value);
    assert.equal(input.value, value);
    assert.equal(input.selectionStart, value.length);
    assert.equal(input.selectionEnd, value.length);
  }
  edit("+7 (904) 582-89-52", 4, 7);
  assert.equal(input.value, "+7 (904) 582-89-52");
  assert.equal(input.selectionStart, 4);
  assert.equal(input.selectionEnd, 7);
});

test("blur normalizes complete pasted, autofilled and national numbers", () => {
  const cases = [
    ["+7 (904) 582-89-52", "+7 (904) 582-89-52"],
    ["8 904 582 89 52", "+7 (904) 582-89-52"],
    ["79045828952", "+7 (904) 582-89-52"],
    ["9045828952", "+7 (904) 582-89-52"],
    ["7045828952", "+7 (704) 582-89-52"],
    ["8045828952", "+7 (804) 582-89-52"],
  ];
  for (const [value, expected] of cases) {
    const { input, edit, blur } = phoneInput();
    edit(value);
    assert.equal(input.validityMessage, "");
    blur();
    assert.equal(input.value, expected);
    assert.equal(input.validityMessage, "");
  }
});

test("incomplete or excessive numbers remain editable without silent truncation", () => {
  const { input, edit, blur } = phoneInput();
  for (const value of ["+7", "90458", "+7 (904) 582-89-", "790458289521", "19045828952"]) {
    edit(value);
    blur();
    assert.equal(input.value, value);
    assert.notEqual(input.validityMessage, "");
  }
  edit("");
  blur();
  assert.equal(input.value, "");
  assert.equal(input.validityMessage, "");
});
