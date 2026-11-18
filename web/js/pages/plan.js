import { html, useApi, sgd, pct, Page, Loading, Failed, Metric, Badge, Bar } from "../lib.js";

const ORDER = { emergency: 0, protect: 1, debt: 2 };

function GoalCard({ g, matched }) {
  const steps = [...g.steps];
  if (g.status === "Behind" && g.kind !== "protect") steps.unshift(`Add ${sgd(g.shortfall)} a month. ${g.pace}`);
  const helpful = g.schemes.map((name) => matched[name]).filter(Boolean);
  return html`<div class="card stack">
    <div class="row spread"><h3>${g.name}</h3><${Badge} status=${g.status} /></div>
    ${g.details.why && html`<small class="muted">${g.details.why}</small>`}
    ${g.kind === "protect" ? html`<div class="grid cols-3">
        <${Metric} label="Cover needed" value=${sgd(g.target)} />
        <${Metric} label="Cover in place" value=${sgd(g.saved)} />
        <${Metric} label="Still to arrange" value=${sgd(g.target - g.saved)} />
      </div>` : html`<div class="grid cols-4">
        <${Metric} label="Target" value=${sgd(g.target)} help="In today's dollars." />
        <${Metric} label="Saved so far" value=${sgd(g.saved)} note=${`${pct(g.progress)} of target`} />
        <${Metric} label="Needed each month" value=${sgd(g.required_monthly)}
          help=${`To be ready by ${g.year}, at ${pct(g.real_rate, 1)} a year after inflation.`} />
        <${Metric} label="Going in now" value=${sgd(g.monthly_now)}
          note=${g.status === "Achieved" ? null : g.shortfall > 0 ? `${sgd(g.shortfall)} short` : "Enough"}
          help="Includes CPF contributions where they count towards the goal." />
      </div>
      <${Bar} value=${g.progress} />`}
    <div class="grid cols-2">
      <div><strong>What you need to know</strong>
        <ul class="tight">${g.lessons.map((l, i) => html`<li key=${i}>${l}</li>`)}</ul></div>
      <div><strong>How to get there</strong>
        <ul class="tight">${steps.map((s, i) => html`<li key=${i}>${s}</li>`)}</ul>
        ${helpful.length > 0 && html`<strong>Schemes that help you</strong>
          <ul class="tight">${helpful.map((s) => html`<li key=${s.name}>
            <a href=${s.url} target="_blank" rel="noopener">${s.name}</a>
            ${s.value ? ` (${s.value_label}: ${sgd(s.value)})` : ""}</li>`)}</ul>`}
      </div>
    </div>
    ${g.page && html`<small class="muted">The full working is on the ${g.page} page.</small>`}
  </div>`;
}

export function YourPlan() {
  const { data, error, loading, reload } = useApi("/overview");
  const schemes = useApi("/schemes");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  if (!data.goals.length) {
    return html`<${Page} title="Your plan"><p>Set a goal first and this page will explain what it
      takes. <a href="#/goals">Set my goals</a></p><//>`;
  }
  const m = data.budget;
  const matched = Object.fromEntries((schemes.data || []).map((s) => [s.name, s]));
  const goals = [...data.goals].sort((a, b) =>
    (ORDER[a.kind] ?? 3) - (ORDER[b.kind] ?? 3) || a.year - b.year);

  return html`<${Page} title="Your plan">
    <h2>Can you afford all of it?</h2>
    <div class="grid cols-3">
      <${Metric} label="Left over each month" value=${sgd(m.surplus)}
        help="Take-home pay after CPF, less your monthly spending." />
      <${Metric} label="Your goals need" value=${sgd(m.needed)}
        help="From your pocket each month, after CPF contributions that count towards a home." />
      <${Metric} label="You have committed" value=${sgd(m.committed)} />
    </div>
    <p style=${{ marginTop: "1rem" }}>${m.affordable
      ? `Yes. Your goals need ${sgd(m.needed)} a month and you have ${sgd(m.surplus)} left after spending, so ${sgd(m.surplus - m.needed)} stays free.`
      : `Not as they stand. Your goals need ${sgd(m.needed)} a month and you have ${sgd(m.surplus)} left after spending. Fund them in the order below and push back the date or lower the target of the ones at the bottom.`}</p>
    <p class="muted">Order of priority: emergency fund and protection first, then debts, then goals by how soon they fall due.</p>
    ${goals.map((g) => html`<${GoalCard} key=${g.id} g=${g} matched=${matched} />`)}
  <//>`;
}
