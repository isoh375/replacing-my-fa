import { html, useState, useApi, api, sgd, Page, Loading, Failed, Metric, Notice } from "../lib.js";

function News() {
  const [state, setState] = useState({ data: null, loading: false, error: null });
  const load = () => {
    setState({ data: null, loading: true, error: null });
    api("/news").then((data) => setState({ data, loading: false, error: null }),
                      (error) => setState({ data: null, loading: false, error }));
  };
  const date = (s) => new Date(s).toLocaleDateString("en-SG", { day: "numeric", month: "short", year: "numeric" });
  return html`<div>
    <h2>Recent news on your schemes</h2>
    ${!state.data && html`<p><button onClick=${load} disabled=${state.loading}>
      ${state.loading ? "Fetching headlines…" : "Load headlines"}</button>
      <small class="muted"> Fetches the past 30 days from Google News. Only the scheme names are sent.</small></p>`}
    ${state.error && html`<${Failed} error=${state.error} retry=${load} />`}
    ${state.data && !state.data.length && html`<${Notice}>No headlines could be loaded. Try again later.<//>`}
    ${state.data && state.data.map((n) => html`<div key=${n.scheme} class="card"><h3>${n.scheme}</h3>
      <ul class="tight">${n.headlines.map((h) => html`<li key=${h.link}>
        <a href=${h.link} target="_blank" rel="noopener noreferrer">${h.title}</a><br />
        <small class="muted">${h.source} · ${date(h.published)}</small></li>`)}</ul></div>`)}
  </div>`;
}

export function Schemes({ config }) {
  const { data, error, loading, reload } = useApi("/schemes");
  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} />`;
  const categories = [...new Set(data.map((s) => s.category))];

  return html`<${Page} title="Schemes and news" intro="Schemes that apply to you, picked by rules run against your fact-find, with the reason in your own numbers. Each is a screen, not an eligibility ruling: follow the official link before acting.">
    ${categories.map((cat) => html`<div key=${cat}><h2>${cat}</h2>
      ${data.filter((s) => s.category === cat).map((s) => html`<div class="card" key=${s.name}>
        <div class="row spread" style=${{ alignItems: "flex-start" }}>
          <div style=${{ flex: "1 1 320px" }}><h3>${s.name}</h3><p>${s.summary}</p>
            <p><em>Why it applies to you:</em> ${s.why}</p>
            <a href=${s.url} target="_blank" rel="noopener">Official page</a></div>
          ${s.value ? html`<${Metric} label=${s.value_label[0].toUpperCase() + s.value_label.slice(1)} value=${sgd(s.value)} />` : null}
        </div></div>`)}</div>`)}
    <${News} />
    <small class="muted">Scheme rules and amounts from HDB, CPF Board, IRAS and MAS. Checked ${config.as_of}.</small>
  <//>`;
}
