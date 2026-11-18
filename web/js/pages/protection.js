import { html, useApi, sgd, pct, Page, Loading, Failed, BulletChart } from "../lib.js";

export function Protection({ config }) {
  const { data, error, loading, reload } = useApi("/protection");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  const rows = [data.emergency, ...data.gaps];
  const [rule, actual] = data.gaps;

  return html`<${Page} title="Protection" intro="The question an adviser should answer is how much cover you need, not which product to buy. Each bar shows what you have against what the guideline says you need.">
    <${BulletChart} labels=${rows.map((g) => g.name)} need=${rows.map((g) => g.need)} have=${rows.map((g) => g.have)} />
    <div class="table-wrap"><table>
      <thead><tr><th>Need</th><th>Guideline</th><th>You have</th><th>Gap</th><th>How it is worked out</th></tr></thead>
      <tbody>${rows.map((g) => html`<tr key=${g.name}><td>${g.name}</td><td>${sgd(g.need)}</td>
        <td>${sgd(g.have)}</td><td>${sgd(g.gap)}</td><td style=${{ textAlign: "left" }}>${g.basis}</td></tr>`)}</tbody>
    </table></div>
    <h2>Why there are two death cover figures</h2>
    <p>The rule of thumb gives ${sgd(rule.need)}. Working from your own debts, dependants and savings
      gives ${sgd(actual.need)}. The rule of thumb assumes someone relies on your income for about nine
      years; if nobody does, it overstates what you need, and cover you don't need is money not invested.</p>
    <h2>Hospital bills</h2>
    <p>${data.has_shield_plan
      ? "You have an Integrated Shield Plan on top of MediShield Life. Check that the ward class it covers is the one you would actually choose."
      : "You are covered by MediShield Life only. It is sized for B2 and C wards in public hospitals; a private hospital stay would be mostly out of pocket."}</p>
    <h2>What it should cost</h2>
    <p>MoneySense suggests spending no more than ${pct(data.budget_share)} of income on protection, which
      is ${sgd(data.premium_budget)} a year for you. Term insurance usually covers these gaps for a fraction
      of that; a quote far above it is likely bundling an investment you could buy more cheaply yourself.</p>
    <small class="muted">Benchmarks: MAS and MoneySense Basic Financial Planning Guide. Checked ${config.as_of}.</small>
  <//>`;
}
