// Shared building blocks: React with htm templates, formatting, the API client
// and small UI components used on every page.
import React from "react";
import htm from "htm";

export const html = htm.bind(React.createElement);
export const { useState, useEffect, useRef, useCallback, useMemo } = React;

// ---- Formatting ------------------------------------------------------------
export const sgd = (n) => (n < 0 ? "-$" : "$") + Math.round(Math.abs(n || 0)).toLocaleString("en-SG");
export const pct = (x, places = 0) => `${((x || 0) * 100).toFixed(places)}%`;
export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
export const go = (page) => { window.location.hash = `#/${page}`; };

// ---- API -------------------------------------------------------------------
// A sign-in gives a session token. It is kept in this browser until you sign out,
// and sent with every request; the server stores only a hash of it.
const TOKEN_KEY = "fa_session";
const EMAIL_KEY = "fa_email";
let token = null;
let email = null;
let onAuthLost = () => {};

const local = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v ? localStorage.setItem(k, v) : localStorage.removeItem(k); } catch {} },
};

export const auth = {
  set(t, e = null) {
    token = t; email = t ? e : null;
    local.set(TOKEN_KEY, token); local.set(EMAIL_KEY, email);
  },
  restore() {
    token = local.get(TOKEN_KEY); email = local.get(EMAIL_KEY);
    return token;
  },
  email() { return email; },
  signedIn() { return !!token; },
  onLost(fn) { onAuthLost = fn; },
};

export class ApiError extends Error {
  constructor(message, status) { super(message); this.status = status; }
}

export async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`/api${path}`, {
    method, headers, body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) throw failure(res, data);
  return data;
}

function failure(res, data) {
  if (res.status === 401 && token) { auth.set(null); onAuthLost(); }   // the session ended
  const detail = data && data.detail;
  const message = Array.isArray(detail) ? detail.map((d) => d.msg).join("; ")
    : detail || `Something went wrong (${res.status}).`;
  return new ApiError(message, res.status);
}

// POST and read a reply that arrives as JSON lines, calling onEvent with each one.
export async function streamLines(path, body, onEvent) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`/api${path}`, { method: "POST", headers, body: JSON.stringify(body) });
  if (!res.ok) throw failure(res, await res.json().catch(() => null));
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  const flush = (all) => {
    const lines = buffer.split("\n");
    buffer = all ? "" : lines.pop();
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line));
  };
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    flush(false);
  }
  buffer += decoder.decode();
  flush(true);
}

// Load something from the API, with a way to reload or replace it.
export function useApi(path) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const load = useCallback(() => {
    setState((s) => ({ ...s, loading: true }));
    return api(path).then(
      (data) => setState({ data, error: null, loading: false }),
      (error) => setState({ data: null, error, loading: false }),
    );
  }, [path]);
  useEffect(() => { load(); }, [load]);
  const set = (data) => setState({ data, error: null, loading: false });
  return { ...state, reload: load, set };
}

// ---- Components -------------------------------------------------------------
export function Loading({ what = "your plan" }) {
  return html`<p class="muted" role="status">Working out ${what}…</p>`;
}

export function Failed({ error, retry }) {
  return html`<div class="notice warn" role="alert">
    ${error.message} ${retry && html`<button class="link" onClick=${retry}>Try again</button>`}
  </div>`;
}

export function Page({ title, intro, children }) {
  useEffect(() => {
    document.title = title === "Replacing My FA" ? title : `${title} · Replacing My FA`;
  }, [title]);
  return html`<div>
    <h1>${title}</h1>
    ${intro && html`<p class="muted">${intro}</p>`}
    ${children}
  </div>`;
}

export function Metric({ label, value, note, help, text = false }) {
  return html`<div class="metric" title=${help || ""}>
    <div class="label">${label}${help ? " ⓘ" : ""}</div>
    <div class=${"value" + (text ? " text" : "")}>${value}</div>
    ${note && html`<span class="note">${note}</span>`}
  </div>`;
}

const STATUS = {
  Achieved: ["good", "✓"], "On track": ["info", "↗"], Behind: ["warn", "!"],
  ok: ["good", "✓"], off: ["warn", "!"],
};

export function Badge({ status, children }) {
  const [tone, icon] = STATUS[status] || ["info", ""];
  return html`<span class=${`badge ${tone}`}><span aria-hidden="true">${icon}</span>${children || status}</span>`;
}

export function Notice({ tone = "info", children }) {
  return html`<div class=${`notice ${tone}`} role=${tone === "warn" ? "alert" : "status"}>${children}</div>`;
}

export function Bar({ value }) {
  return html`<div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="100"
    aria-valuenow=${Math.round(value * 100)}><span style=${{ width: pct(Math.min(1, value)) }}></span></div>`;
}

export function Money({ label, value, onChange, step = 100, help, max = 100_000_000, disabled, required }) {
  return html`<label class="field">
    <span>${label}${required ? " *" : ""}</span>
    <div class="money"><b>$</b>
      <input type="number" inputmode="decimal" min="0" max=${max} step=${step} placeholder="0"
        value=${value ?? ""} disabled=${disabled}
        onInput=${(e) => onChange(e.target.value === "" ? null : Math.max(0, Number(e.target.value)))} />
    </div>
    ${help && html`<small>${help}</small>`}
  </label>`;
}

export function NumberField({ label, value, onChange, min, max, step = 1, help }) {
  return html`<label class="field">
    <span>${label}</span>
    <input type="number" min=${min} max=${max} step=${step} value=${value ?? ""}
      onInput=${(e) => onChange(e.target.value === "" ? null : Number(e.target.value))} />
    ${help && html`<small>${help}</small>`}
  </label>`;
}

export function Choice({ legend, options, value, onChange, stacked = false, name }) {
  // options: [[value, label, caption?], ...]
  const group = name || legend;
  return html`<fieldset>
    <legend>${legend}</legend>
    <div class=${"choices" + (stacked ? " stacked" : "")}>
      ${options.map(([v, label, caption]) => html`<label class="choice" key=${String(v)}>
        <input type="radio" name=${group} checked=${value === v} onChange=${() => onChange(v)} />
        <span>${label}${caption && html`<br /><small>${caption}</small>`}</span>
      </label>`)}
    </div>
  </fieldset>`;
}

export const yesNo = (yes = "Yes", no = "No") => [[true, yes], [false, no]];

export function Disclaimer({ text }) {
  return html`<p class="disclaimer">${text}</p>`;
}

// ---- Charts -----------------------------------------------------------------
export const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"];

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function baseLayout(extra = {}) {
  const ink2 = cssVar("--ink-2"), muted = cssVar("--muted"), grid = cssVar("--line");
  return {
    paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)",
    font: { family: cssVar("--font"), color: ink2, size: 13 },
    margin: { l: 10, r: 10, t: 10, b: 10 },
    hovermode: "x unified",
    hoverlabel: { bgcolor: cssVar("--panel"), font: { color: cssVar("--ink") } },
    legend: { orientation: "h", yanchor: "bottom", y: 1.02, x: 0 },
    xaxis: { showgrid: false, linecolor: grid, tickfont: { color: muted }, automargin: true },
    yaxis: { gridcolor: grid, zeroline: false, tickprefix: "$", tickformat: "~s",
             tickfont: { color: muted }, automargin: true },
    ...extra,
  };
}

export function Chart({ data, layout = {}, height = 340 }) {
  const ref = useRef(null);
  useEffect(() => {
    let cancelled = false;
    const draw = () => {
      if (cancelled || !ref.current) return;
      if (!window.Plotly) { setTimeout(draw, 100); return; }
      const merged = baseLayout({ height, ...layout });
      merged.xaxis = { ...baseLayout().xaxis, ...(layout.xaxis || {}) };
      merged.yaxis = { ...baseLayout().yaxis, ...(layout.yaxis || {}) };
      window.Plotly.react(ref.current, data, merged, { displayModeBar: false, responsive: true });
    };
    draw();
    return () => { cancelled = true; };
  }, [data, layout, height]);
  useEffect(() => () => { if (window.Plotly && ref.current) window.Plotly.purge(ref.current); }, []);
  return html`<div class="chart" ref=${ref} style=${{ height }}></div>`;
}

// What-you-have against what-is-needed, one row per item.
export function BulletChart({ labels, need, have, haveName = "You have" }) {
  const rev = (xs) => [...xs].reverse();
  const capped = have.map((h, i) => (need[i] ? Math.min(h, need[i]) : h));
  const data = [
    { type: "bar", orientation: "h", y: rev(labels), x: rev(need), name: "Needed",
      marker: { color: cssVar("--track") }, hovertemplate: "Needed: $%{x:,.0f}<extra></extra>" },
    { type: "bar", orientation: "h", y: rev(labels), x: rev(capped), name: haveName, width: 0.35,
      marker: { color: SERIES[0] }, hovertemplate: `${haveName}: $%{x:,.0f}<extra></extra>` },
  ];
  return html`<${Chart} data=${data} height=${70 + 55 * labels.length} layout=${{
    barmode: "overlay", hovermode: "closest", bargap: 0.35,
    xaxis: { tickprefix: "$", tickformat: "~s", showgrid: true, gridcolor: cssVar("--track") },
    yaxis: { tickprefix: "", tickformat: "", showgrid: false, tickfont: { color: cssVar("--ink") } },
  }} />`;
}

export function Donut({ labels, values, colours, centre, hover }) {
  const data = [{
    type: "pie", labels, values, hole: 0.55, sort: false, direction: "clockwise",
    marker: { colors: colours, line: { color: cssVar("--bg"), width: 2 } },
    texttemplate: "%{percent:.0%}", insidetextorientation: "horizontal",
    textfont: { color: "#ffffff", size: 14 }, hovertemplate: hover,
  }];
  return html`<${Chart} data=${data} height=${300} layout=${{
    showlegend: true, hovermode: "closest",
    legend: { orientation: "h", y: -0.05, x: 0.5, xanchor: "center", traceorder: "normal" },
    annotations: [{ text: centre, showarrow: false, font: { size: 15, color: cssVar("--ink-2") } }],
  }} />`;
}
