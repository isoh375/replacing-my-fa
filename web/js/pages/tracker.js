import {
  html, useState, useApi, api, sgd, Page, Loading, Failed, Notice, Metric, Badge, Bar, Money, Chart, SERIES,
} from "../lib.js";

const MANUAL = new Set(["home", "wedding", "education", "debt", "purchase", "wealth"]);

function CheckIn({ profile, goals, onSaved, open }) {
  const now = new Date();
  const today = new Date(now - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 10);
  const [f, setF] = useState({
    when: today, cash_savings: profile.cash_savings, investments: profile.investments, debts: profile.debts,
    cpf_oa: profile.cpf_oa, cpf_sa: profile.cpf_sa, cpf_ma: profile.cpf_ma,
  });
  const manual = goals.filter((g) => MANUAL.has(g.kind));
  const [saved, setSaved] = useState(Object.fromEntries(manual.map((g) => [g.id, g.saved])));
  const [problem, setProblem] = useState(null);
  const set = (k) => (v) => setF({ ...f, [k]: v ?? 0 });

  const submit = async (e) => {
    e.preventDefault(); setProblem(null);
    try { onSaved(await api("/checkins", { method: "POST", body: { ...f, goals: saved } })); }
    catch (err) { setProblem(err.message); }
  };
  return html`<details class="card" open=${open}><summary>Monthly check-in</summary>
    <form class="stack" noValidate onSubmit=${submit}>
      <label class="field" style=${{ maxWidth: 220 }}><span>Balances as at</span>
        <input type="date" max=${today} value=${f.when} onInput=${(e) => setF({ ...f, when: e.target.value })} /></label>
      <div class="grid cols-3">
        <${Money} label="Cash savings" step=${500} value=${f.cash_savings} onChange=${set("cash_savings")} />
        <${Money} label="Investments" step=${500} value=${f.investments} onChange=${set("investments")} />
        <${Money} label="Outstanding loans" step=${500} value=${f.debts} onChange=${set("debts")} />
        <${Money} label="CPF Ordinary" step=${500} value=${f.cpf_oa} onChange=${set("cpf_oa")} />
        <${Money} label="CPF Special" step=${500} value=${f.cpf_sa} onChange=${set("cpf_sa")} />
        <${Money} label="CPF MediSave" step=${500} value=${f.cpf_ma} onChange=${set("cpf_ma")} />
      </div>
      ${manual.length > 0 && html`<strong>Set aside for each goal</strong>
        <div class="grid cols-3">${manual.map((g) => html`<${Money} key=${g.id} step=${500}
          label=${`${g.name}, ${g.kind === "debt" ? "repaid" : "saved"}`} value=${saved[g.id]}
          onChange=${(v) => setSaved({ ...saved, [g.id]: v ?? 0 })} />`)}</div>
        <small class="muted">Your emergency fund and retirement goals are read from the cash and investment balances above.</small>`}
      ${problem && html`<${Notice} tone="warn">${problem}<//>`}
      <div><button class="primary" type="submit">Save check-in</button></div>
    </form>
  </details>`;
}

export function Tracker() {
  const t = useApi("/tracker");
  const profile = useApi("/profile");
  const [chosen, setChosen] = useState(null);
  if (t.error || profile.error) return html`<${Failed} error=${t.error || profile.error} retry=${t.reload} />`;
  if (!t.data || !profile.data) return html`<${Loading} what="your history" />`;
  const snaps = t.data.snapshots;
  const latest = snaps[snaps.length - 1];
  const tracked = t.data.goals.filter((g) => g.kind !== "protect");
  const goal = tracked.find((g) => g.id === chosen) || tracked[0];
  const months = snaps.map((s) => `${s.month}-01`);
  const saved = (data) => { t.set(data); profile.reload(); };

  return html`<${Page} title="Tracker" intro="Check in once a month with your balances. Each check-in is saved, so you can see where your money is going and whether your goals are keeping pace.">
    ${latest && html`<div class="grid cols-3" style=${{ marginBottom: "1rem" }}>
      <${Metric} label="Net worth at last check-in" value=${sgd(latest.net)}
        note=${snaps.length > 1 ? `${latest.net - snaps[snaps.length - 2].net >= 0 ? "+" : ""}${sgd(latest.net - snaps[snaps.length - 2].net)} since the one before` : null} />
      <${Metric} label="Check-ins recorded" value=${snaps.length} />
      ${snaps.length > 1 && html`<${Metric} label="Average change a month" value=${sgd((latest.net - snaps[0].net) / (snaps.length - 1))} />`}
    </div>`}
    <${CheckIn} key=${snaps.length + (latest ? latest.month + latest.net : "")} profile=${profile.data}
      goals=${t.data.goals} onSaved=${saved} open=${!snaps.length} />
    ${!snaps.length ? html`<${Notice}>Save your first check-in to start your history.<//>` : html`
      <h2>What you own</h2>
      ${snaps.length < 2 ? html`<p class="muted">The chart appears after your second check-in.</p>` : html`
        <${Chart} height=${360} data=${["cash", "investments", "cpf"].map((k, i) => ({
          type: "scatter", mode: "lines", stackgroup: "assets", x: months, y: snaps.map((s) => s[k]),
          name: ["Cash", "Investments", "CPF"][i], fillcolor: SERIES[i], line: { width: 2, color: SERIES[i] },
          hovertemplate: "$%{y:,.0f}" }))}
          layout=${{ xaxis: { dtick: "M1", tickformat: "%b %Y" } }} />`}
      <details class="card"><summary>Show the check-ins as a table</summary>
        <div class="table-wrap"><table>
          <thead><tr><th>Month</th><th>Cash</th><th>Investments</th><th>CPF</th><th>Loans</th><th>Net worth</th></tr></thead>
          <tbody>${snaps.map((s) => html`<tr key=${s.month}><td>${s.month}</td><td>${sgd(s.cash)}</td>
            <td>${sgd(s.investments)}</td><td>${sgd(s.cpf)}</td><td>${sgd(s.debts)}</td><td>${sgd(s.net)}</td></tr>`)}</tbody>
        </table></div>
      </details>`}
    ${t.data.goals.length > 0 && html`<h2>Goal progress</h2>
      ${t.data.goals.map((g) => html`<div class="goal-row" key=${g.id}><strong>${g.name}</strong>
        <span><${Badge} status=${g.status} /></span>
        <div><${Bar} value=${g.progress} /><small class="muted">${sgd(g.saved)} of ${sgd(g.target)}</small></div></div>`)}
      ${goal && snaps.length > 1 && html`<div style=${{ marginTop: "1rem" }}>
        <label class="field" style=${{ maxWidth: 320 }}><span>History of one goal</span>
          <select value=${goal.id} onChange=${(e) => setChosen(e.target.value)}>
            ${tracked.map((g) => html`<option key=${g.id} value=${g.id}>${g.name}</option>`)}</select></label>
        <${Chart} height=${300} data=${[{ type: "scatter", mode: "lines+markers", x: months,
          y: snaps.map((s) => (s.goals || {})[goal.id] ?? null), line: { width: 2, color: SERIES[0] },
          marker: { size: 8 }, name: "Saved", hovertemplate: "$%{y:,.0f}" }]}
          layout=${{ showlegend: false, xaxis: { dtick: "M1", tickformat: "%b %Y" }, yaxis: { rangemode: "tozero" },
            shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: goal.target, y1: goal.target,
              line: { dash: "dash", width: 1, color: "#898781" } }],
            annotations: [{ xref: "paper", x: 0, y: goal.target, text: `Target ${sgd(goal.target)}`,
              showarrow: false, yanchor: "bottom", xanchor: "left" }] }} />
      </div>`}`}
  <//>`;
}
