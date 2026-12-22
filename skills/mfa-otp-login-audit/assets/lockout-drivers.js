// Lockout drivers for MFA login audits.
//
// Browser snippets that submit a controlled series of WRONG values to exercise
// lockout behavior, reading contracts from the interceptor (install
// http-interceptor.js first). They use only obviously-bogus inputs, never the
// real password and never a real OTP. Run them only with the owner's consent and
// on an authorized account; they lock the account.
//
// They set input values with the native setter + input/change events so
// framework-bound forms (Angular/React) register the change, then click the
// submit control found by its visible label.

// --- OTP lockout: submit N wrong codes on the current challenge -------------
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const setNative = (el, val) => {
    const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
    s.call(el, val);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  };
  const codeInput = () => Array.from(document.querySelectorAll("input"))
    .find((i) => ["text", "tel", "number"].includes(i.type) && i.offsetParent !== null);
  const verifyBtn = () => Array.from(document.querySelectorAll("button"))
    .find((b) => /verify|verificar|confirm/i.test(b.textContent || ""));

  const codes = ["000001", "000002", "000003", "000004", "000005"]; // all wrong
  const log = [];
  for (let i = 0; i < codes.length; i++) {
    const input = codeInput();
    const btn = verifyBtn();
    if (!input || !btn) { log.push({ i, note: "ui-missing", hasInput: !!input, hasBtn: !!btn }); break; }
    setNative(input, codes[i]);
    await sleep(150);
    btn.click();
    await sleep(2000);
    log.push({ i, submitted: codes[i] });
  }
  return JSON.stringify({ driver: log, auditCount: (window.__audit || []).length });
})();

// --- Password lockout: submit N wrong passwords (email already filled) ------
// (async () => {
//   const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
//   const setNative = (el, val) => {
//     const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
//     s.call(el, val);
//     el.dispatchEvent(new Event("input", { bubbles: true }));
//     el.dispatchEvent(new Event("change", { bubbles: true }));
//   };
//   const pwd = () => document.querySelector("input[type=password]");
//   const submit = () => Array.from(document.querySelectorAll("button"))
//     .find((b) => /sign ?in|log ?in|entrar|iniciar/i.test(b.textContent || ""));
//   const log = [];
//   for (let i = 1; i <= 6; i++) {
//     const p = pwd(); const b = submit();
//     if (!p || !b) { log.push({ i, note: "ui-missing" }); break; }
//     setNative(p, "WrongPwd-Audit-" + i); // bogus, never the real password
//     await sleep(150);
//     b.click();
//     await sleep(2300);
//     log.push({ i });
//   }
//   return JSON.stringify({ driver: log });
// })();
