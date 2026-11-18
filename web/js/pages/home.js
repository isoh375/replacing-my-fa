import { html, useApi, sgd, Page, Loading, Failed, Metric, Badge, BulletChart } from "../lib.js";

function detail(g) {
  if (g.status === "Achieved") return "Done. Keep it topped up.";
  if (g.kind === "protect") return `${sgd(g.target - g.saved)} of cover still to arrange.`;
  if (g.status === "On track") return `${sgd(g.saved)} of ${sgd(g.target)}, due ${g.year}.`;
  return `Needs ${sgd(g.required_monthly)} a month; ${sgd(g.monthly_now)} goes in now. ${sgd(g.shortfall)} a month short.`;
}

export function Home() {
  const { data, error, loading, reload } = useApi("/overview");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  const goals = data.goals;

  return html`<${Page} title="Replacing My FA">
    <div class="row" style=${{ marginBottom: "1rem" }}>
      <a href="#/profile">Your profile</a><a href="#/spending">Your spending</a><a href="#/goals">Your goals</a>
    </div>
    ${!goals.length ? html`<p>You have no goals yet. Add some on the <a href="#/goals">Goals page</a>,
      or go through the questions again there.</p>` : html`
    <div class="grid cols-4">
      <${Metric} label="Net worth, including CPF" value=${sgd(data.net_worth)} />
      <${Metric} label="Left over each month" value=${sgd(data.budget.surplus)}
        help="Take-home pay after CPF, less your monthly spending. Bonus excluded." />
      <${Metric} label="Going to your goals" value=${sgd(data.budget.committed)}
        help="The monthly amounts you have set against your goals." />
      <${Metric} label="Goals on track" value=${`${data.on_track} of ${goals.length}`} />
    </div>

    <h2>Your goals</h2>
    <${BulletChart} labels=${goals.map((g) => g.name)} need=${goals.map((g) => g.target)}
      have=${goals.map((g) => g.saved)} haveName="Saved" />
    <div>${goals.map((g) => html`<div class="goal-row" key=${g.id}>
      <strong>${g.name}</strong><span><${Badge} status=${g.status} /></span><span>${detail(g)}</span>
    </div>`)}</div>

    <h2>What to do next</h2>
    ${data.todo.map((t, i) => html`<div class="card" key=${i}>
      <h3>${i + 1}. ${t.title}</h3><p>${t.detail}</p><small>More on the ${t.page} page</small>
    </div>`)}`}
  <//>`;
}
