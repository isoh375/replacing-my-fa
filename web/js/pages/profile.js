import {
  html, useState, useApi, api, auth, sgd, Page, Loading, Failed, Notice, Metric, Money, NumberField,
  Choice, yesNo,
} from "../lib.js";

function Section({ title, items, link }) {
  return html`<div class="card"><div class="row spread"><h3>${title}</h3>${link}</div>
    <div class="grid cols-3">${items.map(([label, value, text]) =>
      html`<${Metric} key=${label} label=${label} value=${value} text=${text} />`)}</div></div>`;
}

function Editor({ p, questions, stages, bases, onSaved }) {
  // Salaries are shown the way the user prefers to give them; the server stores them before CPF.
  const shown = (basis) => basis === "net"
    ? { monthly_income: p.derived.take_home, partner_income: p.derived.partner_take_home }
    : { monthly_income: p.monthly_income, partner_income: p.partner_income };
  const [f, setF] = useState({ ...p, ...shown(p.salary_basis) });
  const [problem, setProblem] = useState(null);
  const set = (k) => (v) => setF({ ...f, [k]: v ?? 0 });
  const hasBreakdown = Object.keys(p.spending || {}).length > 0;
  const FIELDS = ["age", "life_stage", "salary_basis", "citizen", "married", "dependants", "years_of_support", "owns_property", "first_timer",
    "monthly_income", "partner_income", "annual_bonus", "monthly_expenses", "cash_savings", "investments",
    "cpf_oa", "cpf_sa", "cpf_ma", "debts", "oa_housing_monthly", "cover_death", "cover_ci", "has_shield_plan",
    "risk_answers"];

  const submit = async (e) => {
    e.preventDefault(); setProblem(null);
    try {
      onSaved(await api("/profile", { method: "PUT", body: Object.fromEntries(FIELDS.map((k) => [k, f[k]])) }));
    } catch (err) { setProblem(err.message); }
  };
  return html`<details class="card"><summary>Edit your details</summary>
    <form class="stack" noValidate onSubmit=${submit}>
      <h3>About you</h3>
      <div class="grid cols-3">
        <${NumberField} label="Age" min=${18} max=${70} value=${f.age} onChange=${set("age")} />
        <${NumberField} label="People relying on your income" min=${0} max=${10} value=${f.dependants} onChange=${set("dependants")} />
        <${NumberField} label="Years they'd need support" min=${0} max=${40} value=${f.years_of_support} onChange=${set("years_of_support")} />
      </div>
      <${Choice} legend="Stage of life" value=${f.life_stage} onChange=${set("life_stage")}
        options=${stages.map((st) => [st.key, st.label])} />
      <div class="grid cols-2">
        <${Choice} legend="Singapore citizen" value=${f.citizen} onChange=${set("citizen")} options=${yesNo()} />
        <${Choice} legend="Married or planning a home with a partner" value=${f.married} onChange=${set("married")} options=${yesNo()} />
        <${Choice} legend="Own a home" value=${f.owns_property} onChange=${set("owns_property")} options=${yesNo()} />
        <${Choice} legend="First-time buyer of a subsidised flat" value=${f.first_timer} onChange=${set("first_timer")} options=${yesNo()} />
      </div>
      <h3>Income and spending</h3>
      <${Choice} legend="Enter salaries as" value=${f.salary_basis}
        onChange=${(v) => setF({ ...f, salary_basis: v, ...shown(v) })} options=${Object.entries(bases)} />
      <div class="grid cols-4">
        <${Money} label=${f.salary_basis === "net" ? "Monthly take-home pay" : "Monthly salary, before CPF"}
          value=${f.monthly_income} onChange=${set("monthly_income")} />
        <${Money} label=${f.salary_basis === "net" ? "Partner's take-home pay" : "Partner's salary, before CPF"}
          value=${f.partner_income} onChange=${set("partner_income")} />
        <${Money} label="Yearly bonus" step=${500} value=${f.annual_bonus} onChange=${set("annual_bonus")} />
        <${Money} label="Monthly spending" value=${f.monthly_expenses} onChange=${set("monthly_expenses")}
          disabled=${hasBreakdown} help=${hasBreakdown ? "Set by your categories on the Spending page." : null} />
      </div>
      <h3>What you own and owe</h3>
      <div class="grid cols-4">
        <${Money} label="Cash savings" step=${1000} value=${f.cash_savings} onChange=${set("cash_savings")} />
        <${Money} label="Investments" step=${1000} value=${f.investments} onChange=${set("investments")} />
        <${Money} label="Loans outstanding" step=${1000} value=${f.debts} onChange=${set("debts")} />
        <${Money} label="CPF for the mortgage each month" value=${f.oa_housing_monthly} onChange=${set("oa_housing_monthly")} />
        <${Money} label="CPF Ordinary" step=${1000} value=${f.cpf_oa} onChange=${set("cpf_oa")} />
        <${Money} label=${f.age >= 55 ? "CPF Retirement" : "CPF Special"} step=${1000} value=${f.cpf_sa} onChange=${set("cpf_sa")} />
        <${Money} label="CPF MediSave" step=${1000} value=${f.cpf_ma} onChange=${set("cpf_ma")} />
      </div>
      <h3>Insurance</h3>
      <div class="grid cols-3">
        <${Money} label="Death and disability cover" step=${10000} value=${f.cover_death} onChange=${set("cover_death")} />
        <${Money} label="Critical illness cover" step=${10000} value=${f.cover_ci} onChange=${set("cover_ci")} />
        <${Choice} legend="Integrated Shield Plan" value=${f.has_shield_plan} onChange=${set("has_shield_plan")} options=${yesNo()} />
      </div>
      <h3>How you handle risk</h3>
      ${questions.map((q, i) => html`<${Choice} key=${i} name=${`p_risk_${i}`} legend=${q.question}
        value=${f.risk_answers[i]} options=${q.options.map((o, j) => [j + 1, o])}
        onChange=${(v) => { const r = [...f.risk_answers]; r[i] = v; setF({ ...f, risk_answers: r }); }} />`)}
      ${problem && html`<${Notice} tone="warn">${problem}<//>`}
      <div><button class="primary" type="submit">Save profile</button></div>
    </form>
  </details>`;
}

function YourData({ config }) {
  const [problem, setProblem] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const signedIn = !!config.accounts;

  const download = async () => {
    const data = await api("/export");
    const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
    const a = Object.assign(document.createElement("a"), { href: url, download: "my_plan.json" });
    a.click(); URL.revokeObjectURL(url);
  };
  const restore = async (e) => {
    const file = e.target.files[0]; if (!file) return;
    try {
      await api("/import", { method: "POST", body: JSON.parse(await file.text()) });
      location.reload();
    } catch { setProblem("That file is not a saved plan."); }
  };
  const remove = async () => {
    await api("/me", { method: "DELETE" });
    if (signedIn) auth.set(null);
    location.hash = "#/home"; location.reload();
  };

  return html`<div>
    <h2>Your data</h2>
    <p>${signedIn ? "Your profile, goals and check-ins are saved to your account, which only you can open."
      : config.storage ? `Your answers are saved on ${config.storage}.` : "Your data lives only while this server runs."} You can download them or delete them at any time.</p>
    <div class="row">
      <button onClick=${download}>Download my plan</button>
      <label class="button">Restore a plan<input type="file" accept="application/json" hidden onChange=${restore} /></label>
      ${confirming
        ? html`<span>${signedIn ? "This permanently deletes your account, profile, goals and check-ins." : "This permanently removes your profile, goals and check-ins."}</span>
            <button class="danger" onClick=${remove}>Delete everything</button>
            <button class="link" onClick=${() => setConfirming(false)}>Keep my data</button>`
        : html`<button class="danger" onClick=${() => setConfirming(true)}>${signedIn ? "Delete my account" : "Start again"}</button>`}
    </div>
    ${problem && html`<div style=${{ marginTop: ".75rem" }}><${Notice} tone="warn">${problem}<//></div>`}
  </div>`;
}

export function Profile({ config }) {
  const { data: p, error, loading, reload, set } = useApi("/profile");
  const setup = useApi("/interview");
  const [saved, setSaved] = useState(false);
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !p || !setup.data) return html`<${Loading} what="your profile" />`;
  const d = p.derived;
  const yes = (v) => (v ? "Yes" : "No");

  return html`<${Page} title="Profile" intro=${`Everything the app knows about you. Last updated ${p.updated || "never"}.`}>
    ${saved && html`<${Notice} tone="good">Profile saved. Every page now uses these figures.<//>`}
    <div class="stack">
      <${Section} title="About you" items=${[["Age", p.age], ["Stage of life", d.stage.label || "Not set", true], ["Singapore citizen", yes(p.citizen), true],
        ["With a partner", yes(p.married), true], ["People relying on you", p.dependants],
        ["Own a home", yes(p.owns_property), true], ["First-time buyer", yes(p.first_timer), true]]} />
      <${Section} title="Income and spending" link=${html`<a href="#/spending">Spending →</a>`} items=${[
        ["Monthly salary, before CPF", sgd(p.monthly_income)], ["Take-home pay", sgd(d.take_home)],
        ["Yearly bonus", sgd(p.annual_bonus)], ["Household income", sgd(d.household_income)],
        ["Monthly spending", sgd(p.monthly_expenses)],
        ["Spending split", Object.keys(p.spending || {}).length ? `${Object.keys(p.spending).length} categories` : "Total only", true]]} />
      <${Section} title="What you own and owe" items=${[["Net worth, including CPF", sgd(d.net_worth)],
        ["Cash savings", sgd(p.cash_savings)], ["Investments", sgd(p.investments)], ["CPF in total", sgd(d.cpf_total)],
        ["Loans outstanding", sgd(p.debts)], ["CPF for the mortgage", `${sgd(p.oa_housing_monthly)} a month`]]} />
      <${Section} title="Insurance" link=${html`<a href="#/protection">Protection →</a>`} items=${[
        ["Death and disability cover", sgd(p.cover_death)], ["Critical illness cover", sgd(p.cover_ci)],
        ["Integrated Shield Plan", yes(p.has_shield_plan), true]]} />
      <${Section} title="Investing and retirement" link=${html`<a href="#/investing">Investing →</a>`} items=${[
        ["Risk profile", d.risk_label, true], ["Retire at", p.retire_age],
        ["Invested each month", sgd(p.monthly_investment)]]} />
      <${Editor} key=${p.updated + JSON.stringify(p.derived)} p=${p} questions=${setup.data.risk_questions}
        stages=${setup.data.stages} bases=${setup.data.salary_bases}
        onSaved=${(np) => { set(np); setSaved(true); window.scrollTo(0, 0); }} />
    </div>
    <${YourData} config=${config} />
  <//>`;
}
