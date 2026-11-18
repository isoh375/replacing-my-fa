import { html, useApi, sgd, pct, Page, Loading, Failed, Metric, Chart, SERIES } from "../lib.js";

export function Investing() {
  const { data: d, error, loading, reload } = useApi("/investing");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !d) return html`<${Loading} />`;
  const ages = d.fan.p50.map((_, i) => d.age + i);
  const weights = Object.entries(d.weights).filter(([, w]) => w > 0);
  const surplus = d.monthly_investment - d.required_monthly;
  const cheap = d.fees.cheap[d.fees.cheap.length - 1], costly = d.fees.costly[d.fees.costly.length - 1];
  const line = (y, name, colour, extra = {}) => ({ type: "scatter", mode: "lines", x: ages, y, name,
    line: { width: 2, color: colour }, hovertemplate: "$%{y:,.0f}", ...extra });

  return html`<${Page} title="Investing">
    <h2>Your risk profile: ${d.risk_label}</h2>
    <p>From your answers on the Profile page and ${d.years} years until you need the money, the model portfolio
      holds ${pct(d.equity_share)} in equities.${d.equity_capped ? " Your answers pointed higher, but the time horizon is too short to ride out a bad stretch, so it is capped." : ""}</p>
    <${Chart} height=${110} data=${weights.map(([name, w], i) => ({
      type: "bar", orientation: "h", x: [w], y: [""], name, marker: { color: SERIES[i] },
      text: pct(w), textposition: "inside", insidetextfont: { color: "#fff" },
      hovertemplate: `${name}: ${pct(w)}<extra></extra>` }))}
      layout=${{ barmode: "stack", hovermode: "closest", xaxis: { visible: false, range: [0, 1] }, yaxis: { visible: false } }} />
    <div class="grid cols-3">
      <${Metric} label="Expected return, before inflation" value=${pct(d.expected_return, 1)} />
      <${Metric} label="Expected return, after inflation and fees" value=${pct(d.real_return, 1)} />
      <${Metric} label="Typical yearly swing" value=${`±${pct(d.volatility)}`} />
    </div>
    <small class="muted">Each part can be bought as one low-cost fund: a global equity index ETF, a Singapore
      government bond ETF, and Singapore Savings Bonds or a cash fund.</small>

    <h2>Will you reach ${sgd(d.target)} by ${d.retire_age}?</h2>
    <${Chart} height=${400} data=${[
      line(d.fan.p90, "", "rgba(0,0,0,0)", { showlegend: false, hoverinfo: "skip", line: { width: 0 } }),
      line(d.fan.p10, "8 in 10 outcomes", "rgba(0,0,0,0)", { fill: "tonexty", fillcolor: "rgba(42,120,214,.22)", line: { width: 0 }, hoverinfo: "skip" }),
      line(d.fan.p90, "Good markets", SERIES[0], { showlegend: false, line: { width: 0 } }),
      line(d.fan.p50, "Median outcome", SERIES[0]),
      line(d.fan.p10, "Poor markets", SERIES[0], { showlegend: false, line: { width: 0 } }),
    ]} layout=${{ xaxis: { title: { text: "Age" } },
      shapes: [{ type: "line", xref: "paper", x0: 0, x1: 1, y0: d.target, y1: d.target, line: { dash: "dash", width: 1, color: "#898781" } }],
      annotations: [{ xref: "paper", x: 0, y: d.target, text: `Target ${sgd(d.target)}`, showarrow: false, yanchor: "bottom", xanchor: "left" }] }} />
    <div class="grid cols-3">
      <${Metric} label="Chance of reaching the target" value=${pct(d.success)} />
      <${Metric} label="Median outcome" value=${sgd(d.fan.p50[d.fan.p50.length - 1])} />
      <${Metric} label="Monthly investment for a 3-in-4 chance" value=${sgd(d.required_monthly)}
        note=${surplus >= 0 ? `You invest ${sgd(surplus)} more than this` : `${sgd(-surplus)} short each month`} />
    </div>
    <small class="muted">Today's dollars. 2,000 simulated market paths with ${sgd(d.investments)} invested now and ${sgd(d.monthly_investment)} added each month, rising with inflation. The target funds ${sgd(d.retirement_income)} a month to age ${d.planning_age} after CPF LIFE.</small>

    <h2>What fees cost you</h2>
    <${Chart} height=${320} data=${[
      line(d.fees.cheap, `Low-cost funds (${pct(d.fees.low, 1)} a year)`, SERIES[0]),
      line(d.fees.costly, `Typical advised product (${pct(d.fees.typical, 1)} a year)`, SERIES[1]),
    ]} layout=${{ xaxis: { title: { text: "Age" } } }} />
    <p>Same portfolio, same contributions. Paying ${pct(d.fees.typical, 1)} a year instead of ${pct(d.fees.low, 1)} leaves you with ${sgd(cheap - costly)} less at ${d.retire_age}, which is ${pct(cheap ? (cheap - costly) / cheap : 0)} of the pot. This is the main cost of a commission-paid adviser, and it rarely appears on a statement.</p>
  <//>`;
}
