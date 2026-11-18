import { html, useApi, sgd, pct, Page, Loading, Failed, Metric, Chart, SERIES } from "../lib.js";

const ACCOUNTS = [["oa", "Ordinary"], ["sa", "Special"], ["ma", "MediSave"], ["ra", "Retirement"]];

export function Cpf({ config }) {
  const { data, error, loading, reload } = useApi("/cpf");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  const con = data.contribution;
  const rows = data.projection;
  const shortfall = Math.max(0, data.retirement_income - data.cpf_life_today);

  return html`<${Page} title="CPF and retirement">
    <h2>This year's contributions</h2>
    <div class="grid cols-4">
      <${Metric} label="You pay in" value=${sgd(con.employee)} />
      <${Metric} label="Your employer pays in" value=${sgd(con.employer)} />
      <${Metric} label="To Ordinary Account" value=${sgd(con.oa)} />
      <${Metric} label="To Special and MediSave" value=${sgd(con.sa_ra + con.ma)} />
    </div>
    ${data.monthly_income > data.ow_ceiling && html`<small class="muted">CPF is only paid on the first ${sgd(data.ow_ceiling)} of monthly salary.</small>`}

    <h2>Where your balances are heading</h2>
    <${Chart} height=${400} data=${ACCOUNTS.map(([k, name], i) => ({
      type: "scatter", mode: "lines", stackgroup: "cpf", x: rows.map((r) => r.age), y: rows.map((r) => r[k]),
      name, fillcolor: SERIES[i], line: { width: 2, color: SERIES[i] }, hovertemplate: "$%{y:,.0f}" }))}
      layout=${{ xaxis: { title: { text: "Age" } } }} />
    <small class="muted">Dollars of the day, not adjusted for inflation. At 55 the Special Account closes and
      savings up to the Full Retirement Sum move into the Retirement Account.</small>
    <details class="card" style=${{ marginTop: "1rem" }}><summary>Show the figures as a table</summary>
      <div class="table-wrap"><table>
        <thead><tr><th>Age</th>${ACCOUNTS.map(([, n]) => html`<th key=${n}>${n}</th>`)}<th>Full Retirement Sum</th></tr></thead>
        <tbody>${rows.map((r) => html`<tr key=${r.age}><td>${r.age}</td>${ACCOUNTS.map(([k]) => html`<td key=${k}>${sgd(r[k])}</td>`)}
          <td>${sgd(r.full_retirement_sum)}</td></tr>`)}</tbody>
      </table></div>
    </details>

    <h2>What CPF LIFE should pay you</h2>
    <div class="grid cols-3">
      <${Metric} label=${`Retirement Account at ${data.payout_age}`} value=${sgd(data.ra_at_65)} />
      <${Metric} label=${`Monthly payout from ${data.payout_age}`} value=${sgd(data.cpf_life_monthly)} />
      <${Metric} label="In today's dollars" value=${sgd(data.cpf_life_today)}
        help=${`Deflated at ${pct(data.inflation)} a year from now until you turn ${data.payout_age}.`} />
    </div>
    <p style=${{ marginTop: "1rem" }}>You want ${sgd(data.retirement_income)} a month in today's dollars. CPF LIFE
      covers about ${sgd(data.cpf_life_today)} of that, leaving ${sgd(shortfall)} a month to come from your own
      investments${data.retire_age < data.payout_age
        ? `, plus all of it for the ${data.payout_age - data.retire_age} years before payouts start at ${data.payout_age}.` : "."} That works out to a target of ${sgd(data.target)} at ${data.retire_age}; the <a href="#/investing">Investing page</a> shows whether you are on track.</p>
    <small class="muted">Sources: CPF Board contribution, allocation and interest rate tables. Checked ${config.as_of}.</small>
  <//>`;
}
