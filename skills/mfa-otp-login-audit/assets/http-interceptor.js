// Sanitized HTTP interceptor for MFA login audits.
//
// Paste/execute this in the login page BEFORE exercising the flow. It wraps
// fetch and XMLHttpRequest and records, for calls to the API host, only:
//   method, path (query stripped), status, request field NAMES, response shape.
// It never stores credential, OTP or token VALUES: string values are redacted
// when the key looks sensitive or the value is long. Read window.__audit via a
// follow-up snippet that returns shapes/counts, not raw bodies, so a client-side
// secret filter does not block the output.
//
// Configure API_MATCH to a substring of your API host (e.g. "api.example.com").
// Leave it "" to capture every cross-origin JSON call from this page's origin.

(() => {
  const API_MATCH = ""; // e.g. "api.example.com"
  if (window.__auditInstalled) return "already-installed";
  window.__auditInstalled = true;
  window.__audit = [];
  const MAX = 100;
  const origin = location.origin;

  const isApi = (u) => {
    try {
      const url = new URL(String(u), origin);
      if (API_MATCH) return url.host.includes(API_MATCH);
      return url.origin !== origin; // default: any cross-origin call
    } catch (_) {
      return false;
    }
  };

  const redact = (o) => {
    if (o == null) return o;
    if (Array.isArray(o)) return o.map(redact);
    if (typeof o === "object") {
      const r = {};
      for (const k of Object.keys(o)) {
        const v = o[k];
        if (typeof v === "string") {
          const sensitive = /pass|secret|token|otp|code|auth|jwt|bearer|sid|key/i.test(k) || v.length > 40;
          r[k] = sensitive ? "[REDACTED len=" + v.length + "]" : v;
        } else if (v && typeof v === "object") {
          r[k] = redact(v);
        } else {
          r[k] = v;
        }
      }
      return r;
    }
    return o;
  };

  const bodyKeys = (b) => {
    try { return Object.keys(JSON.parse(b)); } catch (_) { return b ? "[non-json-body]" : []; }
  };
  const parse = (t) => {
    try { return redact(JSON.parse(t)); } catch (_) { return t && t.length ? "[non-json len=" + t.length + "]" : null; }
  };
  const push = (e) => { try { window.__audit.push(e); if (window.__audit.length > MAX) window.__audit.shift(); } catch (_) {} };
  const path = (u) => { try { return new URL(String(u), origin).pathname; } catch (_) { return String(u); } };

  const origFetch = window.fetch;
  window.fetch = function (...args) {
    const req = args[0];
    const init = args[1] || {};
    const url = typeof req === "string" ? req : (req && req.url) || "";
    const method = (init.method || (req && req.method) || "GET").toUpperCase();
    const reqBody = init.body;
    const p = origFetch.apply(this, args);
    if (isApi(url)) {
      p.then((resp) => {
        const status = resp.status;
        resp.clone().text().then((t) =>
          push({ t: new Date().toISOString(), method, path: path(url), status, reqKeys: bodyKeys(reqBody), resp: parse(t) })
        ).catch(() => {});
      }).catch((err) => push({ t: new Date().toISOString(), method, path: path(url), error: String(err).slice(0, 120) }));
    }
    return p;
  };

  const OrigXHR = window.XMLHttpRequest;
  function AuditXHR() {
    const xhr = new OrigXHR();
    let u = "", m = "GET", b = null;
    const open = xhr.open;
    xhr.open = function (mm, uu, ...rest) { m = (mm || "GET").toUpperCase(); u = uu; return open.call(xhr, mm, uu, ...rest); };
    const send = xhr.send;
    xhr.send = function (bb) {
      b = bb;
      if (isApi(u)) {
        xhr.addEventListener("loadend", () =>
          push({ t: new Date().toISOString(), method: m, path: path(u), status: xhr.status, reqKeys: bodyKeys(b), resp: parse(xhr.responseText) })
        );
      }
      return send.call(xhr, bb);
    };
    return xhr;
  }
  AuditXHR.prototype = OrigXHR.prototype;
  window.XMLHttpRequest = AuditXHR;
  return "installed";
})();

// --- Follow-up reader (run separately; returns shapes, never raw values) ---
// (() => {
//   const shape = (v) => v === null || v === undefined ? null
//     : Array.isArray(v) ? "array[" + v.length + "]"
//     : typeof v === "object" ? Object.fromEntries(Object.keys(v).map((k) => [k, shape(v[k])]))
//     : typeof v === "string" ? "string(" + v.length + ")" : typeof v;
//   return JSON.stringify((window.__audit || []).map((e) => ({
//     t: e.t, method: e.method, path: (e.path || "").split("?")[0], status: e.status,
//     reqKeys: e.reqKeys, respShape: shape(e.resp),
//   })));
// })();
