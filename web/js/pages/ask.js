// Ask about your plan: plain-English explanations from the AI, built on the app's own figures.
import { html, useState, useRef, useEffect, useApi, stream, Page, Loading, Failed, Notice } from "../lib.js";

// A small, safe reader for the answer's formatting: paragraphs, lists and **bold**.
function inline(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) =>
    part.startsWith("**") && part.endsWith("**") && part.length > 4
      ? html`<strong key=${i}>${part.slice(2, -2)}</strong>` : part);
}

function Formatted({ text }) {
  const blocks = text.trim().split(/\n{2,}/);
  return blocks.map((block, i) => {
    const lines = block.split("\n").filter((l) => l.trim());
    const bullet = /^\s*([-*•]|\d+[.)])\s+/;
    if (lines.length && lines.every((l) => bullet.test(l))) {
      const ordered = /^\s*\d/.test(lines[0]);
      const items = lines.map((l, j) => html`<li key=${j}>${inline(l.replace(bullet, ""))}</li>`);
      return ordered ? html`<ol key=${i}>${items}</ol>` : html`<ul key=${i}>${items}</ul>`;
    }
    const heading = block.match(/^#{1,4}\s+(.*)$/);
    if (heading && lines.length === 1) return html`<h3 key=${i}>${inline(heading[1])}</h3>`;
    return html`<p key=${i}>${lines.map((l, j) => html`<span key=${j}>${j ? html`<br />` : ""}${inline(l.replace(/^#{1,4}\s+/, ""))}</span>`)}</p>`;
  });
}

export function Ask() {
  const { data, error, loading, reload } = useApi("/ask");
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const end = useRef(null);

  useEffect(() => { if (end.current && messages.length) end.current.scrollIntoView({ block: "end" }); }, [messages]);

  if (error) return html`<${Failed} error=${error} retry=${reload} />`;
  if (loading || !data) return html`<${Loading} what="the explainer" />`;

  const send = async (question) => {
    question = question.trim();
    if (!question || busy) return;
    const history = [...messages, { role: "user", content: question }];
    setMessages([...history, { role: "assistant", content: "" }]);
    setDraft(""); setProblem(null); setBusy(true);
    try {
      await stream("/ask", { messages: history }, (text) =>
        setMessages([...history, { role: "assistant", content: text }]));
    } catch (err) {
      setMessages(history.slice(0, -1));
      setDraft(question);
      setProblem(err.message);
    }
    setBusy(false);
  };

  const intro = "Ask anything about your plan. The answers are written by Claude, an AI model, "
    + "using only the figures this app has worked out for you.";

  return html`<${Page} title="Ask about your plan" intro=${intro}>
    ${!data.enabled ? html`<${Notice} tone="info">Explanations are switched off on this server.
      To turn them on, set <code>ANTHROPIC_API_KEY</code> before starting the app.<//>` : html`
    <div class="chat" aria-live="polite">
      ${messages.map((m, i) => html`<div key=${i} class=${`bubble ${m.role}`}>
        ${m.role === "user" ? m.content
          : m.content ? html`<${Formatted} text=${m.content} />`
          : html`<span class="muted">Thinking it through…</span>`}
      </div>`)}
      <div ref=${end}></div>
    </div>
    ${!messages.length && html`<div class="row suggestions">
      ${data.suggestions.map((s) => html`<button key=${s} onClick=${() => send(s)}>${s}</button>`)}
    </div>`}
    ${problem && html`<${Notice} tone="warn">${problem}<//>`}
    <form class="ask-form" onSubmit=${(e) => { e.preventDefault(); send(draft); }} noValidate>
      <label class="sr-only" for="question">Your question</label>
      <textarea id="question" rows="2" maxLength="4000" placeholder="For example: why is my home goal behind?"
        value=${draft} onInput=${(e) => setDraft(e.target.value)}
        onKeyDown=${(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(draft); } }}></textarea>
      <div class="row">
        <button class="primary" type="submit" disabled=${busy || !draft.trim()}>${busy ? "Answering…" : "Ask"}</button>
        ${messages.length > 0 && !busy && html`<button type="button" class="link" onClick=${() => { setMessages([]); setProblem(null); }}>Start a new conversation</button>`}
      </div>
    </form>
    <p class="muted small">Your figures and goals are sent to Anthropic to write each answer;
      your email is not. Answers explain the app's plan and can be wrong, so check anything
      important on the page it comes from. This is not financial advice.</p>`}
  <//>`;
}
