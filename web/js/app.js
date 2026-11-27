// Entry point: sign-in, the welcome gate, the sidebar and page routing.
import { createRoot } from "react-dom/client";
import { html, useState, useEffect, useCallback, useRef, api, auth, go, Failed } from "./lib.js";
import { Home } from "./pages/home.js";
import { Goals } from "./pages/goals.js";
import { YourPlan } from "./pages/plan.js";
import { Spending } from "./pages/spending.js";
import { Tracker } from "./pages/tracker.js";
import { Profile } from "./pages/profile.js";
import { Protection } from "./pages/protection.js";
import { Cpf } from "./pages/cpf.js";
import { Investing } from "./pages/investing.js";
import { Schemes } from "./pages/schemes.js";
import { Welcome, Interview } from "./pages/interview.js";
import { Chat } from "./pages/chat.js";

const PAGES = {
  chat: ["Your adviser", Chat], home: ["Home", Home], goals: ["Goals", Goals], plan: ["Your plan", YourPlan], spending: ["Spending", Spending], tracker: ["Tracker", Tracker], profile: ["Profile", Profile],
  protection: ["Protection", Protection], cpf: ["CPF and retirement", Cpf],
  investing: ["Investing", Investing], schemes: ["Schemes and news", Schemes],
};
const SECTIONS = [
  ["Your money", ["chat", "home", "goals", "plan", "spending", "tracker", "profile"]],
  ["The working", ["protection", "cpf", "investing", "schemes"]],
];

function useRoute() {
  const read = () => {
    const page = (window.location.hash.replace(/^#\/?/, "") || "home").split("?")[0];
    return page === "ask" ? "chat" : page;      // the chat replaced the Ask page
  };
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

function SignIn({ config, onSession }) {
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [problem, setProblem] = useState(null);
  const [busy, setBusy] = useState(false);
  const creating = mode === "signup";

  const submit = async (e) => {
    e.preventDefault();
    setProblem(null); setBusy(true);
    try {
      const s = await api(creating ? "/signup" : "/signin", { method: "POST", body: { email, password } });
      onSession(s.token, s.email);
    } catch (err) { setProblem(err.message); setBusy(false); }
  };
  const switchTo = (m) => { setMode(m); setProblem(null); };

  return html`<main class="centre">
    <h1>Replacing My FA</h1>
    <p>A financial adviser starts by getting to know you: your situation, your money and what
      you want from life. So does this app, except it shows its working and earns no commission.</p>
    <form class="card stack signin" onSubmit=${submit} noValidate>
      <h2>${creating ? "Create an account" : "Sign in"}</h2>
      <label>Email
        <input type="email" autocomplete="email" value=${email} required
          onInput=${(e) => setEmail(e.target.value)} /></label>
      <label>Password
        <input type="password" autocomplete=${creating ? "new-password" : "current-password"}
          value=${password} required minLength="8" onInput=${(e) => setPassword(e.target.value)} />
        ${creating && html`<span class="muted">At least 8 characters.</span>`}</label>
      ${problem && html`<div class="notice warn" role="alert">${problem}</div>`}
      <div class="row">
        <button class="primary" type="submit" disabled=${busy}>
          ${busy ? "Just a moment…" : creating ? "Create account" : "Sign in"}</button>
        ${creating
          ? html`<span>Have an account? <button type="button" class="link" onClick=${() => switchTo("signin")}>Sign in</button></span>`
          : html`<span>New here? <button type="button" class="link" onClick=${() => switchTo("signup")}>Create an account</button></span>`}
      </div>
    </form>
    <p class="muted">Your plan is saved to your account, which only you can open. Your password
      is stored only as a one-way hash, and you can download or delete everything at any time.
      There is no password reset yet, so keep your password somewhere safe.</p>
    <p class="disclaimer">${config.disclaimer}</p>
  </main>`;
}

function Shell({ route, config, me, flash, setFlash, refreshMe, signOut }) {
  const [open, setOpen] = useState(false);
  const page = PAGES[route] ? route : "home";
  const [title, Component] = PAGES[page];
  const first = useRef(true);
  useEffect(() => {
    setOpen(false);
    if (first.current) first.current = false;   // keep a message set just before arriving
    else setFlash(null);
  }, [route]);

  return html`<div class="shell">
    <aside class=${"sidebar" + (open ? " open" : "")} aria-label="Pages">
      <a class="brand" href="#/home"><img src="icon.svg" alt="" />Replacing My FA</a>
      <nav class="nav">
        ${SECTIONS.map(([name, keys]) => html`<div key=${name}>
          <div class="nav-section">${name}</div>
          ${keys.map((k) => html`<a key=${k} href=${`#/${k}`}
            aria-current=${k === page ? "page" : undefined}>${PAGES[k][0]}</a>`)}
        </div>`)}
      </nav>
      <div class="account">
        ${config.accounts ? html`<p>Signed in as ${me.email || auth.email()}</p>
          <button onClick=${signOut}>Sign out</button>`
          : html`<p>Saved on ${config.storage || "this session only"}.</p>`}
        <p><a href="/docs" target="_blank" rel="noopener">API documentation</a></p>
      </div>
    </aside>
    <div>
      <div class="topbar">
        <button class="icon-button" aria-label="Open menu" onClick=${() => setOpen(!open)}>☰</button>
        <strong>${title}</strong>
      </div>
      <main class="main">
        ${flash && html`<div class="notice good" role="status">${flash}
          <button class="link" style=${{ marginLeft: ".75rem" }} onClick=${() => setFlash(null)}>Dismiss</button></div>`}
        <${Component} key=${page} config=${config} me=${me} setFlash=${setFlash} refreshMe=${refreshMe} />
        <p class="disclaimer">${config.disclaimer}</p>
      </main>
    </div>
  </div>`;
}

function App() {
  const route = useRoute();
  const [config, setConfig] = useState(null);
  const [signedIn, setSignedIn] = useState(false);
  const [me, setMe] = useState(null);
  const [error, setError] = useState(null);
  const [flash, setFlash] = useState(null);

  // A 401 means the saved session has ended; onLost already shows the sign-in form.
  const refreshMe = useCallback(() => api("/me").then(setMe, (e) => { if (e.status !== 401) setError(e); }), []);

  useEffect(() => {
    auth.onLost(() => { setSignedIn(false); setMe(null); });
    api("/config").then((c) => {
      setConfig(c);
      setSignedIn(!c.accounts || !!auth.restore());
    }, setError);
  }, []);
  useEffect(() => { if (signedIn) refreshMe(); }, [signedIn]);

  const onSession = (t, email) => { auth.set(t, email); setSignedIn(true); };
  const signOut = () => {
    api("/signout", { method: "POST" }).catch(() => {});
    auth.set(null); setMe(null); setSignedIn(false);
  };

  if (error) return html`<main class="centre"><${Failed} error=${error} retry=${() => location.reload()} /></main>`;
  if (!config) return html`<p class="booting">Loading…</p>`;
  if (!signedIn) return html`<${SignIn} config=${config} onSession=${onSession} />`;
  if (!me) return html`<p class="booting">Opening your plan…</p>`;

  const finished = (message) => { setFlash(message); refreshMe().then(() => go("home")); };
  if (!me.confirmed) {
    if (route === "chat") {
      return html`<main class="centre">
        <p><button class="link" onClick=${() => go("home")}>← Back</button></p>
        <${Chat} setup=${true} onFinished=${finished} />
        <p class="muted">Prefer a form? <button class="link" onClick=${() => go("interview")}>Answer the questions instead</button>.</p>
        <p class="disclaimer">${config.disclaimer}</p>
      </main>`;
    }
    return route === "interview"
      ? html`<main class="centre"><${Interview} first=${true} onDone=${finished} onCancel=${() => go("home")} /></main>`
      : html`<${Welcome} config=${config} onSample=${() => api("/sample", { method: "POST" })
          .then(() => finished("This is a sample client: a couple saving for a flat. Change anything, or start again from the Profile page."))} />`;
  }
  if (route === "interview") {
    return html`<main class="centre"><${Interview} first=${false} onDone=${finished}
      onCancel=${() => go("goals")} /></main>`;
  }
  return html`<${Shell} route=${route} config=${config} me=${me} flash=${flash}
    setFlash=${setFlash} refreshMe=${refreshMe} signOut=${signOut} />`;
}

createRoot(document.getElementById("root")).render(html`<${App} />`);
