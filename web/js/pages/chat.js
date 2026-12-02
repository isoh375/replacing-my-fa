// The adviser chat: talk it through with Claude, which proposes changes to the plan.
// A proposal is shown as a card; nothing is saved until Accept, and the last change can be undone.
import { html, useState, useRef, useEffect, api, streamLines, Page, Loading, Failed, Notice, go } from "../lib.js";

// A small, safe reader for the reply's formatting: paragraphs, lists and **bold**.
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4
      ? html`<strong key=${i}>${part.slice(2, -2)}</strong>` : part);
}

const BULLET = /^\s*([-*•]|\d+[.)])\s+/;
const HEADING = /^#{1,4}\s+/;

// Lines are grouped into runs of the same kind, so a list straight after a line of
// text (with no blank line between) still shows as a list.
function Formatted({ text }) {
  const out = [];
  text.trim().split(/\n{2,}/).forEach((block, i) => {
    const groups = [];
    for (const line of block.split("\n").filter((l) => l.trim())) {
      const kind = BULLET.test(line) ? (/^\s*\d/.test(line) ? "ol" : "ul") : HEADING.test(line) ? "h" : "p";
      const last = groups[groups.length - 1];
      if (last && last.kind === kind && kind !== "h") last.lines.push(line);
      else groups.push({ kind, lines: [line] });
    }
    groups.forEach(({ kind, lines }, j) => {
      const key = `${i}.${j}`;
      if (kind === "ul" || kind === "ol") {
        const items = lines.map((l, k) => html`<li key=${k}>${inline(l.replace(BULLET, ""))}</li>`);
        out.push(kind === "ol" ? html`<ol key=${key}>${items}</ol>` : html`<ul key=${key}>${items}</ul>`);
      } else if (kind === "h") {
        out.push(html`<h3 key=${key}>${inline(lines[0].replace(HEADING, ""))}</h3>`);
      } else {
        out.push(html`<p key=${key}>${lines.map((l, k) => html`<span key=${k}>${k ? html`<br />` : ""}${inline(l)}</span>`)}</p>`);
      }
    });
  });
  return out;
}

const STATUS = {
  accepted: ["good", "Saved"], declined: ["info", "Declined: nothing saved"],
  superseded: ["info", "Not answered: nothing saved"], undone: ["info", "Undone: nothing saved"],
};

function Proposal({ p, busy, live, canUndo, onAccept, onDecline, onUndo }) {
  const [tone, label] = STATUS[p.status] || [];
  return html`<section class="card proposal" aria-label=${`Proposed change: ${p.summary}`}>
    <div class="proposal-head"><strong>${p.summary}</strong>
      ${label && html`<span class=${`badge ${tone}`}>${label}</span>`}</div>
    <ul class="changes">${p.lines.map((l) => html`<li key=${l}>${l}</li>`)}</ul>
    ${p.effects.length > 0 && html`<table class="effects">
      <caption>What it does to your plan, worked out by the app</caption>
      <tbody>${p.effects.map((e) => html`<tr key=${e.label}><th scope="row">${e.label}</th>
        <td>${e.before ? html`<span class="muted">${e.before} → </span>` : ""}<strong>${e.after}</strong></td></tr>`)}</tbody>
    </table>`}
    ${p.status === "pending" && html`<div class="row">
      <button class="primary" disabled=${busy || live} onClick=${() => onAccept(p)}>
        ${p.finish_setup ? "Accept and open my plan" : "Accept"}</button>
      <button disabled=${busy || live} onClick=${() => onDecline(p)}>Decline</button>
      <span class="muted small">Nothing changes until you accept.</span>
    </div>`}
    ${p.status === "accepted" && canUndo && html`<div class="row">
      <button class="link" disabled=${busy} onClick=${onUndo}>Undo this change</button></div>`}
  </section>`;
}

export function Chat({ setup = false, onFinished, refreshMe, setFlash }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [live, setLive] = useState(false);     // a reply is arriving
  const [busy, setBusy] = useState(false);     // accepting, declining or undoing
  const [problem, setProblem] = useState(null);
  const end = useRef(null);

  const show = (d) => { setData(d); setMessages(d.messages); };
  const load = () => api("/chat").then(show, setError);
  useEffect(() => { load(); }, []);
  useEffect(() => { if (end.current && messages.length) end.current.scrollIntoView({ block: "end" }); }, [messages]);

  if (error) return html`<${Failed} error=${error} retry=${() => { setError(null); load(); }} />`;
  if (!data) return html`<${Loading} what="the conversation" />`;

  const send = async (text) => {
    text = text.trim();
    if (!text || live || busy) return;
    const earlier = messages.map((m) => (m.proposal && m.proposal.status === "pending"
      ? { ...m, proposal: { ...m.proposal, status: "superseded" } } : m));
    const mine = [...earlier, { role: "user", content: text }];
    let reply = { role: "assistant", content: "" };
    setMessages([...mine, reply]);
    setDraft(""); setProblem(null); setLive(true);
    try {
      await streamLines("/chat", { message: text }, (event) => {
        if (event.type === "text") reply = { ...reply, content: reply.content + event.text };
        else if (event.type === "proposal") reply = { ...reply, proposal: event.proposal };
        else if (event.type === "error") reply = { ...reply, content: event.text, error: true };
        setMessages([...mine, reply]);
      });
      show(await api("/chat"));               // the conversation as the server saved it
    } catch (err) {
      setMessages(messages);
      setDraft(text);
      setProblem(err.message);
    }
    setLive(false);
  };

  const decide = async (path, after) => {
    setBusy(true); setProblem(null);
    try {
      const r = await api(path, { method: "POST" });
      show(r);
      await after(r);
    } catch (err) { setProblem(err.message); await load(); }
    setBusy(false);
  };
  const accept = (p) => decide(`/chat/proposals/${p.id}/accept`, async () => {
    if (p.finish_setup) {
      if (onFinished) onFinished("Your plan is set up. Come back to Your adviser any time to change it.");
      return;
    }
    if (refreshMe) await refreshMe();
    if (setFlash) setFlash("Saved. Every page now shows the change.");
  });
  const decline = (p) => decide(`/chat/proposals/${p.id}/decline`, async () => {});
  const undo = () => decide("/chat/undo", async () => {
    if (refreshMe) await refreshMe();
    if (setFlash) setFlash("Undone. Your plan is back as it was.");
  });
  const restart = async () => {
    setBusy(true); setProblem(null);
    try { show(await api("/chat", { method: "DELETE" })); } catch (err) { setProblem(err.message); }
    setBusy(false);
  };

  const lastAccepted = [...messages].reverse().find((m) => m.proposal && m.proposal.status === "accepted");
  const title = setup ? "Let's plan your money" : "Your adviser";
  const intro = setup
    ? "A conversation with Claude, an AI model, in place of a first meeting with an adviser. It suggests a plan, the app works out every figure, and nothing is saved until you accept."
    : "Ask about your plan, or say what has changed. The adviser proposes updates for you to accept, and the app works out every figure.";

  return html`<${Page} title=${title} intro=${intro}>
    ${!data.enabled ? html`<${Notice} tone="info">The adviser is switched off on this server.
      To turn it on, set <code>ANTHROPIC_API_KEY</code> before starting the app.
      ${setup && html` Meanwhile, you can <button class="link" onClick=${() => go("interview")}>answer the questions instead</button>.`}<//>` : html`
    <div class="chat" aria-live="polite">
      <div class="bubble assistant"><${Formatted} text=${data.greeting} /></div>
      ${messages.map((m, i) => html`<div key=${i} class=${`turn ${m.role}`}>
        ${(m.content || m.role === "user" || !m.proposal) && html`<div class=${`bubble ${m.role}${m.error ? " error" : ""}`}>
          ${m.role === "user" ? m.content
            : m.content ? html`<${Formatted} text=${m.content} />`
            : html`<span class="muted">Thinking it through…</span>`}
        </div>`}
        ${m.proposal && html`<${Proposal} p=${m.proposal} busy=${busy} live=${live}
          canUndo=${data.can_undo && m === lastAccepted}
          onAccept=${accept} onDecline=${decline} onUndo=${undo} />`}
      </div>`)}
      <div ref=${end}></div>
    </div>
    ${!messages.length && data.suggestions.length > 0 && html`<div class="row suggestions">
      ${data.suggestions.map((s) => html`<button key=${s} onClick=${() => send(s)}>${s}</button>`)}
    </div>`}
    ${problem && html`<${Notice} tone="warn">${problem}<//>`}
    <form class="ask-form" onSubmit=${(e) => { e.preventDefault(); send(draft); }} noValidate>
      <label class="sr-only" for="message">Your message</label>
      <textarea id="message" rows="2" maxLength=${data.max_chars}
        placeholder=${setup ? "For example: I'm 29, just engaged, and we want a BTO flat." : "For example: I got a pay rise to $6,000."}
        value=${draft} onInput=${(e) => setDraft(e.target.value)}
        onKeyDown=${(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(draft); } }}></textarea>
      <div class="row">
        <button class="primary" type="submit" disabled=${live || busy || !draft.trim()}>${live ? "Replying…" : "Send"}</button>
        ${messages.length > 0 && !live && html`<button type="button" class="link" disabled=${busy} onClick=${restart}>Start a new conversation</button>`}
      </div>
    </form>
    <p class="muted small">What you write and your plan's figures are sent to Anthropic to write
      each reply; your email is not. The adviser can be wrong, so read each change before you
      accept it. This is a student project, not financial advice.</p>`}
  <//>`;
}
