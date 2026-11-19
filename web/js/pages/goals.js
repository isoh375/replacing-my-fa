import {
  html, useState, useApi, api, go, sgd, Page, Loading, Failed, Notice, Money, NumberField,
} from "../lib.js";

function GoalForm({ goal, onSaved }) {
  const year = new Date().getFullYear();
  const [g, setG] = useState({
    name: goal.name, target: goal.target, year: goal.year, saved: goal.saved, monthly: goal.monthly,
    retire_age: goal.details.retire_age, income: goal.details.income,
    price: goal.details.price, renovation: goal.details.renovation,
  });
  const [problem, setProblem] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (v) => setG({ ...g, [k]: v });

  const send = async (method) => {
    setBusy(true); setProblem(null);
    try {
      const body = method === "PUT" ? Object.fromEntries(Object.entries(g).filter(([, v]) => v !== null && v !== undefined)) : undefined;
      onSaved(await api(`/goals/${goal.id}`, { method, body }));
    } catch (e) { setProblem(e.message); }
    setBusy(false);
  };

  return html`<form class="stack" noValidate onSubmit=${(e) => { e.preventDefault(); send("PUT"); }}>
    ${goal.details.why && html`<small class="muted">${goal.details.why}</small>`}
    <label class="field"><span>Name</span>
      <input value=${g.name} maxlength="80" onInput=${(e) => set("name")(e.target.value)} /></label>
    ${goal.kind === "retirement" ? html`<div class="grid cols-3">
        <${NumberField} label="Retire at" min=${19} max=${75} value=${g.retire_age} onChange=${set("retire_age")} />
        <${Money} label="Monthly income wanted" value=${g.income} onChange=${set("income")} />
        <${Money} label="Invested each month" step=${50} value=${g.monthly} onChange=${set("monthly")} />
      </div><small class="muted">Progress is read from the investments on your Profile page.</small>`
    : goal.kind === "protect" ? html`<small class="muted">This goal is met when the insurance on your
        Profile page covers the needs worked out on the Protection page.</small>`
    : goal.kind === "home" ? html`<div class="grid cols-3">
        <${Money} label="Flat price" step=${10000} value=${g.price} onChange=${set("price")} />
        <${Money} label="Renovation budget" step=${5000} value=${g.renovation} onChange=${set("renovation")} />
        <${NumberField} label="Year you need the money" min=${year + 1} max=${year + 40} value=${g.year} onChange=${set("year")} />
        <${Money} label="Set aside so far, CPF OA and cash" step=${1000} value=${g.saved} onChange=${set("saved")} />
        <${Money} label="Extra cash saved each month" step=${50} value=${g.monthly} onChange=${set("monthly")} />
      </div><small class="muted">Upfront amount: 25% of the price, less any grant, plus renovation = ${sgd(goal.target)}.</small>`
    : html`<div class="grid cols-2">
        <${Money} label="Target" step=${1000} value=${g.target} onChange=${set("target")} />
        <${NumberField} label="Year you need the money" min=${year + 1} max=${year + 60} value=${g.year} onChange=${set("year")} />
        ${goal.kind === "emergency"
          ? html`<small class="muted">Progress is read from the cash savings on your Profile page.</small>`
          : html`<${Money} label=${goal.kind === "debt" ? "Repaid so far" : "Saved so far"} step=${500}
              value=${g.saved} onChange=${set("saved")} />`}
        <${Money} label="Put towards it each month" step=${50} value=${g.monthly} onChange=${set("monthly")} />
      </div>`}
    ${problem && html`<${Notice} tone="warn">${problem}<//>`}
    <div class="row">
      <button class="primary" type="submit" disabled=${busy}>Save</button>
      <button type="button" class="danger" disabled=${busy} onClick=${() => send("DELETE")}>Remove goal</button>
    </div>
  </form>`;
}

export function Goals({ setFlash }) {
  const { data, error, loading, reload, set } = useApi("/overview");
  const kinds = useApi("/goal-kinds");
  const [kind, setKind] = useState("");

  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  const saved = (overview) => { set(overview); kinds.reload(); setFlash(null); };
  const available = (kinds.data || []).filter((k) => k.available);

  return html`<${Page} title="Goals">
    ${data.stage && html`<${Notice}><strong>${data.stage.label}.</strong> ${data.stage.focus}
      <a href="#/profile" style=${{ marginLeft: ".5rem" }}>Change your stage</a><//>`}
    <div class="row" style=${{ marginBottom: "1rem" }}>
      <button onClick=${() => go("interview")}>Go through the questions again</button>
    </div>
    <details class="card"><summary>Or add a single goal from a list</summary>
      <div class="row">
        <select aria-label="Goal" value=${kind} onChange=${(e) => setKind(e.target.value)} style=${{ maxWidth: 280 }}>
          <option value="">Choose a goal</option>
          ${available.map((k) => html`<option key=${k.kind} value=${k.kind}>${k.label}</option>`)}
        </select>
        <button disabled=${!kind} onClick=${() => api("/goals", { method: "POST", body: { kind } })
          .then((o) => { saved(o); setKind(""); })}>Add goal</button>
      </div>
    </details>
    ${data.goals.length > 0 && html`
      <h2>Your goals</h2>
      <p class="muted">Amounts are in today's dollars. Open a goal to change it.</p>
      ${data.goals.map((g) => html`<details class="card" key=${g.id + g.target + g.year}>
        <summary>${g.name}: ${g.kind === "retirement" ? `at ${g.details.retire_age}`
          : g.kind === "protect" ? "cover in place" : `${sgd(g.target)} by ${g.year}`}</summary>
        <${GoalForm} goal=${g} onSaved=${saved} />
      </details>`)}
      <p><a href="#/plan">See what each goal takes →</a></p>`}
  <//>`;
}
