import {
  html, useState, useEffect, useApi, api, sgd, pct, Page, Loading, Failed, Notice, Metric, Badge,
  Money, Chart, Donut, SERIES,
} from "../lib.js";

const PARTS = ["Needs", "Wants", "Left to save"];
const COLOURS = [SERIES[0], SERIES[1], SERIES[2]];

function Editor({ data, onSaved, open }) {
  const [amounts, setAmounts] = useState(data.amounts);
  const [busy, setBusy] = useState(false);
  const save = async (e) => {
    e.preventDefault(); setBusy(true);
    try { onSaved(await api("/spending", { method: "PUT", body: { amounts: Object.fromEntries(
      Object.entries(amounts).filter(([, v]) => v)) } })); } finally { setBusy(false); }
  };
  return html`<details class="card" open=${open}>
    <summary>${Object.keys(data.amounts).length ? "Change your spending" : "Enter your spending by category"}</summary>
    <form class="stack" noValidate onSubmit=${save}>
      ${["need", "want"].map((kind) => html`<div key=${kind}>
        <h3>${kind === "need" ? "Needs" : "Wants"}</h3>
        <div class="grid cols-4">${data.categories.filter((c) => c.kind === kind).map((c) => html`
          <${Money} key=${c.key} label=${c.label} step=${50} value=${amounts[c.key] ?? null} help=${c.help}
            onChange=${(v) => setAmounts({ ...amounts, [c.key]: v })} />`)}</div>
      </div>`)}
      <div><button class="primary" type="submit" disabled=${busy}>Save spending</button></div>
    </form>
  </details>`;
}

function WhatIf({ data, onSaved }) {
  const wants = data.categories.filter((c) => c.kind === "want" && data.amounts[c.key]);
  const [cuts, setCuts] = useState({});
  const [result, setResult] = useState(null);
  const freed = Object.values(cuts).reduce((a, b) => a + b, 0);

  useEffect(() => {
    if (!freed) { setResult(null); return; }
    const t = setTimeout(() => api("/spending/what-if", { method: "POST", body: { cuts } }).then(setResult), 250);
    return () => clearTimeout(t);
  }, [JSON.stringify(cuts)]);

  const apply = async () => {
    const amounts = Object.fromEntries(Object.entries(data.amounts)
      .map(([k, v]) => [k, v - (cuts[k] || 0)]).filter(([, v]) => v > 0));
    onSaved(await api("/spending", { method: "PUT", body: { amounts } }));
    setCuts({});
  };

  if (!wants.length) return null;
  return html`<div>
    <h2>What if you spent less on wants?</h2>
    <p class="muted">Move a slider to see what cutting back would free up for your goals and retirement.</p>
    ${wants.map((c) => html`<div class="card" key=${c.key}>
      <div class="grid cols-2">
        <div><strong>${c.label}</strong>: ${sgd(data.amounts[c.key])} a month<br /><small class="muted">${c.tip}</small></div>
        <label class="field"><span>Spend less on ${c.label.toLowerCase()} by <strong>${sgd(cuts[c.key] || 0)}</strong></span>
          <input type="range" min="0" max=${Math.round(data.amounts[c.key])} step="10" value=${cuts[c.key] || 0}
            onInput=${(e) => setCuts({ ...cuts, [c.key]: Number(e.target.value) })} /></label>
      </div>
    </div>`)}
    ${result && freed > 0 && html`<div class="card stack" style=${{ marginTop: "1rem" }}>
      <strong>What that would do</strong>
      <div class="grid cols-4">
        <${Metric} label="Freed up each month" value=${sgd(result.freed)} />
        <${Metric} label="Each year" value=${sgd(result.yearly)} />
        <${Metric} label=${`Invested until ${result.retire_age}`} value=${sgd(result.grown)}
          help="In today's dollars, invested in your model portfolio after fees." />
        <${Metric} label=${`Chance of retiring at ${result.retire_age}`} value=${pct(result.chance)}
          note=${`${result.chance >= result.chance_now ? "+" : ""}${pct(result.chance - result.chance_now)} on today`} />
      </div>
      ${result.allocation.length > 0 && html`<p>Or put it towards the goals that are behind, most urgent first:</p>
        <ul class="tight">${result.allocation.map((a) => html`<li key=${a.name}><strong>${a.name}</strong>: ${
          a.covered >= a.shortfall ? `covers the whole ${sgd(a.shortfall)} a month it is short, putting it back on track.`
          : a.covered > 0 ? `covers ${sgd(a.covered)} of the ${sgd(a.shortfall)} a month it is short.`
          : `nothing left for this one; it is still ${sgd(a.shortfall)} a month short.`}</li>`)}</ul>`}
      <div><button class="primary" onClick=${apply}>Make these my new spending figures</button></div>
      <small class="muted">Saving the new figures lowers your monthly spending everywhere in the app.
        Remember to set the money aside on payday, or it tends to get spent.</small>
    </div>`}
  </div>`;
}

export function Spending() {
  const { data, error, loading, reload, set } = useApi("/spending");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} what="your spending" />`;
  const b = data.breakdown;

  return html`<${Page} title="Spending" intro="Where your money goes each month, split into needs and wants, and what spending less on the wants would do for your goals.">
    <${Editor} key=${JSON.stringify(data.amounts)} data=${data} onSaved=${set} open=${!b} />
    ${!b ? html`<div style=${{ marginTop: "1rem" }}><${Notice}>So far you have only given a total of ${sgd(data.monthly_expenses)} a month. Split it into categories above to see where it goes and
        where you could spend less.<//></div>` : html`
      <h2>Where your take-home pay goes</h2>
      <div class="grid cols-4">
        <${Metric} label="Take-home pay" value=${sgd(b.take_home)} help="Monthly salary after your CPF contribution. Bonus excluded." />
        <${Metric} label="Needs" value=${sgd(b.needs)} note=${`${pct(b.checks.needs.share)} of take-home`} />
        <${Metric} label="Wants" value=${sgd(b.wants)} note=${`${pct(b.checks.wants.share)} of take-home`} />
        <${Metric} label="Left to save" value=${sgd(b.left)} note=${`${pct(b.checks.saving.share)} of take-home`} />
      </div>
      <div class="grid cols-2" style=${{ marginTop: "1rem" }}>
        <div><strong>Your take-home pay</strong>
          <${Donut} labels=${PARTS} values=${[b.needs, b.wants, Math.max(0, b.left)]} colours=${COLOURS}
            centre=${sgd(b.take_home)} hover=${`%{label}: $%{value:,.0f}<br>%{percent} of ${b.left >= 0 ? "take-home" : "spending"}<extra></extra>`} /></div>
        <div><strong>The 50/30/20 guide</strong>
          <${Donut} labels=${PARTS} values=${[data.guide.needs, data.guide.wants, data.guide.saving]}
            colours=${COLOURS} centre="50/30/20" hover="%{label}: %{percent}<extra></extra>" /></div>
      </div>
      ${b.left < 0 && html`<${Notice} tone="warn">You spend ${sgd(-b.left)} a month more than you take home,
        so nothing is left to save. The chart on the left shows your spending only.<//>`}
      ${[["Needs", "needs", `at most ${pct(data.guide.needs)}`], ["Wants", "wants", `at most ${pct(data.guide.wants)}`],
         ["Saving", "saving", `at least ${pct(data.guide.saving)}`]].map(([name, key, guide]) => html`
        <div class="goal-row" key=${key}><strong>${name}</strong>
          <span><${Badge} status=${b.checks[key].ok ? "ok" : "off"}>${b.checks[key].ok ? "Within the guide" : "Outside the guide"}<//></span>
          <span>${pct(b.checks[key].share)} of take-home pay; the guide is ${guide}.</span></div>`)}

      <h2>By category</h2>
      <${Chart} height=${70 + 30 * Object.keys(data.amounts).length} data=${(() => {
        const rows = data.categories.filter((c) => data.amounts[c.key])
          .sort((x, y) => data.amounts[x.key] - data.amounts[y.key]);
        return ["need", "want"].map((kind, i) => {
          const these = rows.filter((c) => c.kind === kind);
          return { type: "bar", orientation: "h", name: kind === "need" ? "Needs" : "Wants",
            y: these.map((c) => c.label), x: these.map((c) => data.amounts[c.key]), marker: { color: SERIES[i] },
            hovertemplate: "%{y}: $%{x:,.0f}<extra></extra>" };
        });
      })()} layout=${{ hovermode: "closest", barmode: "relative",
        yaxis: { tickprefix: "", tickformat: "", showgrid: false, categoryorder: "total ascending" },
        xaxis: { tickprefix: "$", tickformat: "~s", showgrid: true } }} />

      <${WhatIf} key=${JSON.stringify(data.amounts)} data=${data} onSaved=${set} />

      ${data.flags.length > 0 && html`<h2>Needs worth a second look</h2>
        ${data.flags.map((f) => html`<div class="card" key=${f.key}><h3>${f.label}</h3><p>${f.why}</p>
          <small class="muted">${f.tip}</small></div>`)}`}`}
  <//>`;
}
