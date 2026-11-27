// The welcome screen and the guided interview. The rules live in fa/discovery.py;
// this page only asks the questions and shows the goals the server drafts.
import {
  html, useState, useEffect, api, go, sgd, plural, Loading, Failed, Notice, Money, NumberField,
  Choice, yesNo, Metric,
} from "../lib.js";

export function Welcome({ config, onSample }) {
  const [busy, setBusy] = useState(false);
  return html`<main class="centre">
    <h1>Replacing My FA</h1>
    <p>A financial adviser starts by getting to know you: your situation, your money and what
      you want from life. So does this app, except it shows its working and earns no commission.</p>
    <div class="grid cols-3" style=${{ margin: "1.5rem 0" }}>
      <div class="card"><h3>1. Talk it through</h3>
        <p>${config.ai
          ? "Chat with the adviser about your situation, your money and what you want from life. It suggests goals that fit, and sets up your plan once you accept."
          : "About ten minutes of questions on your situation, your money and your plans. You don't need a list of goals; the app works them out with you."}</p></div>
      <div class="card"><h3>2. See your plan</h3>
        <p>For each goal: what it costs, how much to put aside each month, where to keep the
          money, and which schemes help. Plus where you could spend less.</p></div>
      <div class="card"><h3>3. Keep it up to date</h3>
        <p>See and change everything on the app's pages, or tell the adviser what has
          changed. Check in once a month to track your net worth and your goals.</p></div>
    </div>
    <p><strong>Have these to hand if you can:</strong> your payslip, your bank app's spending
      summary, and the CPF app. Rough figures are fine.</p>
    <div class="row">
      ${config.ai
        ? html`<button class="primary" onClick=${() => go("chat")}>Talk to the adviser →</button>
          <button onClick=${() => go("interview")}>Answer questions instead</button>`
        : html`<button class="primary" onClick=${() => go("interview")}>Get started →</button>`}
      <button disabled=${busy} onClick=${() => { setBusy(true); onSample(); }}>
        Explore with a sample client</button>
    </div>
    <p class="disclaimer">${config.disclaimer}</p>
  </main>`;
}

function goalSummary(g) {
  if (g.kind === "retirement") return `at ${g.details.retire_age}, on ${sgd(g.details.income)} a month`;
  if (g.kind === "protect") return "insurance for the people who rely on you";
  return `${sgd(g.target)} by ${g.year}`;
}

export function Interview({ first, onDone, onCancel }) {
  const [setup, setSetup] = useState(null);
  const [error, setError] = useState(null);
  const [a, setA] = useState(null);
  const [step, setStep] = useState(0);
  const [problem, setProblem] = useState(null);
  const [review, setReview] = useState(null);
  const [chosen, setChosen] = useState(new Set());
  const [estimate, setEstimate] = useState(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api("/interview").then((s) => { setSetup(s); setA(s.answers); }, setError);
  }, []);
  const set = (name) => (value) => setA((prev) => ({ ...prev, [name]: value }));

  useEffect(() => {
    if (!a || !a.cpf_estimate || !a.age || !a.monthly_income) { setEstimate(null); return; }
    const q = `age=${a.age}&monthly_income=${a.monthly_income}&annual_bonus=${a.annual_bonus || 0}&salary_basis=${a.salary_basis}`;
    const t = setTimeout(() => api(`/interview/cpf-estimate?${q}`).then(setEstimate, () => {}), 300);
    return () => clearTimeout(t);
  }, [a && a.cpf_estimate, a && a.age, a && a.monthly_income, a && a.annual_bonus, a && a.salary_basis]);

  if (error) return html`<${Failed} error=${error} />`;
  if (!setup || !a) return html`<${Loading} what="the questions" />`;

  const steps = setup.steps;
  const REVIEW = steps.length;
  const spendTotal = setup.categories.reduce((t, c) => t + (a[`spend_${c.key}`] || 0), 0);
  const answers = a.spend_mode === "breakdown" ? { ...a, monthly_expenses: spendTotal || null } : a;

  const missing = (s) => (setup.required[String(s)] || [])
    .filter(([name]) => answers[name] === null || answers[name] === undefined || answers[name] === "")
    .map(([, label]) => label);

  const next = async () => {
    const gaps = missing(step);
    if (gaps.length) { setProblem(`Please fill in ${gaps.join(" and ")} to carry on.`); return; }
    setProblem(null);
    if (step === REVIEW - 1) {
      try {
        const r = await api("/interview/preview", { method: "POST", body: { answers } });
        setReview(r); setChosen(new Set(r.goals.map((g) => g.index)));
      } catch (e) { setProblem(e.message); return; }
    }
    setStep(step + 1); window.scrollTo(0, 0);
  };
  const back = () => { setProblem(null); setStep(step - 1); window.scrollTo(0, 0); };

  const save = async () => {
    setSaving(true);
    try {
      const r = await api("/interview", { method: "POST", body: { answers, chosen: [...chosen] } });
      const parts = [r.added && `added ${plural(r.added, "goal")}`,
                     r.updated && `updated ${plural(r.updated, "goal")}`, "saved your profile"]
        .filter(Boolean).join(", ");
      onDone(r.first_time
        ? "Your plan is ready. Everything you entered is on the Profile, Spending and Goals pages, where you can change it at any time."
        : parts[0].toUpperCase() + parts.slice(1) + ".");
    } catch (e) { setProblem(e.message); setSaving(false); }
  };

  const title = step < REVIEW ? steps[step].title : "Your goals";
  const partner = a.situation === "partner";
  const net = a.salary_basis === "net";
  const stage = setup.stages.find((st) => st.key === a.life_stage);

  return html`<div>
    <p class="muted">Step ${step + 1} of ${REVIEW + 1}: ${title}</p>
    <div class="progress-steps"><span style=${{ width: `${((step + 1) / (REVIEW + 1)) * 100}%` }}></span></div>
    <h1>${title}</h1>
    ${step < REVIEW && html`<p class="muted">${steps[step].intro}</p>`}
    ${!first && step === 0 && html`<${Notice}>Your earlier answers are filled in. Change whatever has
      changed; your goals are updated without losing the progress you've tracked.<//>`}

    ${step === 0 && html`<div class="card stack">
      <${NumberField} label="How old are you? *" value=${a.age} min=${18} max=${70} onChange=${set("age")} />
      <${Choice} legend="Are you a Singapore citizen?" value=${a.citizen} onChange=${set("citizen")}
        options=${yesNo("Yes", "No, a permanent resident or foreigner")} />
      <${Choice} legend="Which describes you best?" value=${a.situation} onChange=${set("situation")}
        stacked options=${Object.entries(setup.situations)} />
      <${Choice} legend="Which stage of life are you in? *" value=${a.life_stage} onChange=${set("life_stage")}
        stacked options=${setup.stages.map((st) => [st.key, st.label, st.hint])} />
      <small class="muted">This shapes which goals the app suggests and what it tells you to focus on.</small>
      <${Choice} legend="Do you own a home?" value=${a.owns_property} onChange=${set("owns_property")}
        options=${yesNo()} />
      ${!a.owns_property && html`<${Choice}
        legend="Have you bought a subsidised flat or had a housing grant before?"
        value=${a.first_timer} onChange=${set("first_timer")} options=${[[true, "No, never"], [false, "Yes"]]} />
        <small class="muted">First-timers get the largest HDB grants.</small>`}
    </div>`}

    ${step === 1 && html`<div class="stack">
      <div class="card stack"><h3>Income</h3>
        <div class="grid cols-2">
          <${Choice} legend="How would you like to give your salary?" value=${a.salary_basis}
            onChange=${set("salary_basis")} options=${Object.entries(setup.salary_bases)} />
          <span></span>
          <${Money} label=${net ? "Monthly take-home pay, after CPF" : "Monthly salary, before CPF"} required
            value=${a.monthly_income} onChange=${set("monthly_income")}
            help=${net ? "What lands in your bank each month, without the bonus. The app works out the salary before CPF." : "The gross figure on your payslip."} />
          <${Money} label="Yearly bonus" step=${500} value=${a.annual_bonus} onChange=${set("annual_bonus")}
            help="Leave blank if you don't get one." />
          ${partner && html`<${Money} label=${net ? "Your partner's monthly take-home pay" : "Your partner's monthly salary, before CPF"} value=${a.partner_income}
            onChange=${set("partner_income")} help="Used for HDB income ceilings and grants." />`}
        </div>
      </div>
      <div class="card stack"><h3>Spending in a typical month</h3>
        <${Choice} legend="How would you like to give it?" value=${a.spend_mode} onChange=${set("spend_mode")}
          options=${[["breakdown", "By category, so I can see where I could spend less"], ["total", "Just the total"]]} />
        ${a.spend_mode === "total"
          ? html`<${Money} label="Total monthly spending" required value=${a.monthly_expenses}
              onChange=${set("monthly_expenses")}
              help="Everything: rent, food, transport, subscriptions, allowance to family." />`
          : html`<p class="muted">Rough figures are fine; leave blank anything you don't spend on.
              Your bank app's spending summary is a good place to look.</p>
            ${["need", "want"].map((kind) => html`<div key=${kind}>
              <h3>${kind === "need" ? "Needs" : "Wants"}</h3>
              <div class="grid cols-4">
                ${setup.categories.filter((c) => c.kind === kind).map((c) => html`<${Money} key=${c.key}
                  label=${c.label} step=${50} value=${a[`spend_${c.key}`]} help=${c.help}
                  onChange=${set(`spend_${c.key}`)} />`)}
              </div></div>`)}
            <p><strong>Total: ${sgd(spendTotal)} a month</strong></p>`}
      </div>
      <div class="card stack"><h3>Savings and investments</h3>
        <div class="grid cols-3">
          <${Money} label="Cash savings" required step=${1000} value=${a.cash_savings} onChange=${set("cash_savings")}
            help="Bank accounts, Singapore Savings Bonds and T-bills." />
          <${Money} label="Investments" step=${1000} value=${a.investments} onChange=${set("investments")}
            help="Shares, funds, ETFs and robo-advisers. Not CPF." />
          <${Money} label="Invested each month now" step=${50} value=${a.monthly_investment}
            onChange=${set("monthly_investment")} />
        </div>
        ${a.owns_property && html`<div class="grid cols-2">
          <${Money} label="Home loan still owed" step=${10000} value=${a.home_loan} onChange=${set("home_loan")} />
          <${Money} label="CPF used for the loan each month" value=${a.oa_housing_monthly}
            onChange=${set("oa_housing_monthly")} />
        </div>`}
      </div>
      <div class="card stack"><h3>CPF</h3>
        <label class="choice"><input type="checkbox" checked=${a.cpf_estimate}
          onChange=${(e) => set("cpf_estimate")(e.target.checked)} />
          I don't know my CPF balances. Estimate them from my age and salary.</label>
        ${a.cpf_estimate
          ? estimate && html`<p class="muted">Estimate: Ordinary ${sgd(estimate.cpf_oa)}, Special ${sgd(estimate.cpf_sa)}, MediSave ${sgd(estimate.cpf_ma)}. Your real balances are in the
              CPF app; you can enter them later.</p>`
          : html`<div class="grid cols-3">
              <${Money} label="Ordinary Account" step=${1000} value=${a.cpf_oa} onChange=${set("cpf_oa")} />
              <${Money} label=${(a.age || 0) >= 55 ? "Retirement Account" : "Special Account"} step=${1000}
                value=${a.cpf_sa} onChange=${set("cpf_sa")} />
              <${Money} label="MediSave Account" step=${1000} value=${a.cpf_ma} onChange=${set("cpf_ma")} />
            </div>
            <small class="muted">Find these in the CPF app or at cpf.gov.sg after logging in with Singpass.</small>`}
      </div>
    </div>`}

    ${step === 2 && html`<div class="card stack">
      ${answers.monthly_expenses ? html`<${Notice}>Your cash savings would pay your bills for about ${((a.cash_savings || 0) / answers.monthly_expenses).toFixed(1)} months if your income stopped.<//>` : null}
      <${Choice} legend="Does anyone rely on your income, such as a child, a partner or a parent?"
        value=${a.dependants} onChange=${set("dependants")} stacked options=${Object.entries(setup.dependants)} />
      ${a.dependants === "now" && html`<div class="grid cols-2">
        <${NumberField} label="How many people?" min=${1} max=${10} value=${a.dependants_count} onChange=${set("dependants_count")} />
        <${NumberField} label="For roughly how many more years?" min=${1} max=${40} value=${a.support_years} onChange=${set("support_years")} />
      </div>`}
      <h3>Insurance you already have</h3>
      <div class="grid cols-2">
        <${Money} label="Cover if you die or are permanently disabled" step=${10000} value=${a.cover_death}
          onChange=${set("cover_death")} help="Add up term, whole life and group policies from work. Leave blank if none." />
        <${Money} label="Cover for critical illness" step=${10000} value=${a.cover_ci} onChange=${set("cover_ci")}
          help="The lump sum paid if you are diagnosed with, for example, cancer." />
      </div>
      <${Choice} legend="Do you have an Integrated Shield Plan on top of MediShield Life?"
        value=${a.has_shield_plan} onChange=${set("has_shield_plan")} options=${yesNo("Yes", "No, or I'm not sure")} />
      <${Choice} legend="Do you owe money on anything other than a home?" value=${a.debt}
        onChange=${set("debt")} stacked options=${Object.entries(setup.debt)} />
      ${a.debt !== "none" && html`<${Money} label="About how much in total?" step=${1000}
        value=${a.debt_amount} onChange=${set("debt_amount")} />`}
    </div>`}

    ${step === 3 && html`<div class="card stack">
      <fieldset><legend>Which of these do you expect in the next five years? Pick any that apply.</legend>
        <div class="choices">${Object.entries(setup.events).map(([k, label]) => html`<label class="choice" key=${k}>
          <input type="checkbox" checked=${a.events.includes(k)} onChange=${(e) => set("events")(
            e.target.checked ? [...a.events, k] : a.events.filter((x) => x !== k))} />${label}</label>`)}
        </div></fieldset>
      ${stage && stage.events.length > 0 && html`<p class="muted">People who are ${stage.label.toLowerCase()} often plan for: ${stage.events.map((k) => setup.events[k].toLowerCase()).join(", ")}.</p>`}
      ${!a.events.length && html`<p class="muted">Nothing planned is a fine answer. Carry on to the next step.</p>`}
      ${a.events.includes("wedding") && html`<div class="grid cols-2">
        <${NumberField} label="Getting married: in how many years?" min=${1} max=${5} value=${a.wedding_years} onChange=${set("wedding_years")} />
        <${Money} label="Rough budget for the wedding" step=${1000} value=${a.wedding_amount} onChange=${set("wedding_amount")}
          help="Use what you expect to pay yourselves, after any help from family." />
      </div>`}
      ${a.events.includes("home") && html`<div class="grid cols-2">
        <${NumberField} label="Buying a home: in how many years?" min=${1} max=${5} value=${a.home_years} onChange=${set("home_years")} />
        <${Money} label="Rough price of the home" step=${10000} value=${a.home_price} onChange=${set("home_price")}
          help="You only need to save the part a loan won't cover; the app works that out." />
      </div>`}
      ${a.events.includes("child") && html`<div>
        <${NumberField} label="Having a child: in how many years?" min=${1} max=${5} value=${a.child_years} onChange=${set("child_years")} />
        <small class="muted">This adds a goal for their education and one to protect them.</small></div>`}
      ${a.events.includes("purchase") && html`<div class="grid cols-3">
        <label class="field"><span>What is the purchase or trip?</span>
          <input value=${a.purchase_name} maxlength="80" placeholder="A car, a honeymoon, a course"
            onInput=${(e) => set("purchase_name")(e.target.value)} /></label>
        <${NumberField} label="In how many years?" min=${1} max=${5} value=${a.purchase_years} onChange=${set("purchase_years")} />
        <${Money} label="Rough cost" step=${1000} value=${a.purchase_amount} onChange=${set("purchase_amount")} />
      </div>`}
    </div>`}

    ${step === 4 && html`<div class="card stack">
      <label class="field"><span>At what age would you like working to become a choice? <strong>${a.retire_age}</strong></span>
        <input type="range" min=${(a.age || 18) + 1} max="75" value=${Math.max((a.age || 18) + 1, a.retire_age)}
          onInput=${(e) => set("retire_age")(Number(e.target.value))} /></label>
      <${Choice} legend="What kind of life would you want then?" value=${a.lifestyle} onChange=${set("lifestyle")}
        options=${Object.entries(setup.lifestyles).map(([k, v]) => [k, k, `About ${sgd(v)} a month in today's money`])} />
      <small class="muted">These are starting points; you can set an exact figure afterwards.</small>
      <h3>How you handle risk</h3>
      ${setup.risk_questions.map((q, i) => html`<${Choice} key=${i} name=${`risk_${i}`} legend=${q.question}
        value=${a[`risk_${i}`]} onChange=${set(`risk_${i}`)} options=${q.options.map((o, j) => [j + 1, o])} />`)}
    </div>`}

    ${step === 5 && html`<div class="card stack">
      <label class="choice"><input type="checkbox" checked=${a.wealth} onChange=${(e) => set("wealth")(e.target.checked)} />
        Once everything above is covered, I want spare money to keep growing</label>
      <label class="field"><span>Is there anything else you want your money to do? (optional)</span>
        <textarea rows="3" maxlength="500" value=${a.extra_text} onInput=${(e) => set("extra_text")(e.target.value)}
          placeholder="In your own words, for example: support my parents with $20k for their renovation in 3 years"></textarea>
      </label>
    </div>`}

    ${step === REVIEW && review && html`<div class="stack">
      <h2>Here is what I heard</h2>
      ${review.stage && html`<${Notice}><strong>${review.stage.label}.</strong> ${review.stage.focus}<//>`}
      <div class="card"><p><strong>About you</strong>, saved to your Profile page</p>
        <div class="grid cols-4">
          <${Metric} label="Monthly salary, before CPF" value=${sgd(review.profile.monthly_income)}
            help=${`About ${sgd(review.profile.take_home)} a month after CPF.`} />
          <${Metric} label="Monthly spending" value=${sgd(review.profile.monthly_expenses)} />
          <${Metric} label="Cash and investments" value=${sgd(review.profile.liquid_assets)} />
          <${Metric} label="CPF" value=${sgd(review.profile.cpf_total)} />
        </div></div>
      <p><strong>Your goals</strong>, in the order they should be funded. Untick any you don't want.
        The amounts are first estimates you can change afterwards.</p>
      ${review.goals.map((g) => html`<label class="card" key=${g.index} style=${{ display: "block" }}>
        <input type="checkbox" checked=${chosen.has(g.index)} onChange=${(e) => {
          const s = new Set(chosen); e.target.checked ? s.add(g.index) : s.delete(g.index); setChosen(s);
        }} /> <strong>${g.name}</strong>: ${goalSummary(g)}${g.updates ? " (updates your existing goal)" : ""}
        <br /><small class="muted">${g.why}</small></label>`)}
    </div>`}

    ${problem && html`<div style=${{ marginTop: "1rem" }}><${Notice} tone="warn">${problem}<//></div>`}
    <div class="row" style=${{ marginTop: "1.25rem" }}>
      ${step > 0 && html`<button onClick=${back}>Back</button>`}
      ${step < REVIEW
        ? html`<button class="primary" onClick=${next}>${step < REVIEW - 1 ? "Next" : "See my goals"}</button>`
        : html`<button class="primary" disabled=${saving} onClick=${save}>${saving ? "Saving…" : "Save my plan"}</button>`}
      <button class="link" onClick=${onCancel}>Cancel</button>
    </div>
  </div>`;
}
