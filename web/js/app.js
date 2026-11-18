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

const PAGES = {
  home: ["Home", Home], goals: ["Goals", Goals], plan: ["Your plan", YourPlan],
  spending: ["Spending", Spending], tracker: ["Tracker", Tracker], profile: ["Profile", Profile],
  protection: ["Protection", Protection], cpf: ["CPF and retirement", Cpf],
  investing: ["Investing", Investing], schemes: ["Schemes and news", Schemes],
};
const SECTIONS = [
  ["Your money", ["home", "goals", "plan", "spending", "tracker", "profile"]],
  ["The working", ["protection", "cpf", "investing", "schemes"]],
];

function useRoute() {
  const read = () => (window.location.hash.replace(/^#\/?/, "") || "home").split("?")[0];
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => { setRoute(read()); window.scrollTo(0, 0); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

function SignIn({ config, onToken }) {
  const [error, setError] = useState(null);
  useEffect(() => {
    let tries = 0;
    const setup = () => {
      const g = window.google && window.google.accounts && window.google.accounts.id;
      if (!g) {
        if (++tries > 50) setError("Google sign-in couldn't load. Check your connection and refresh.");
        else setTimeout(setup, 100);
        return;
      }
      g.initialize({ client_id: config.google_client_id, auto_select: true,
                     callback: (r) => onToken(r.credential) });
      g.renderButton(document.getElementById("google-button"),
                     { theme: "outline", size: "large", text: "signin_with", shape: "pill" });
      g.prompt();
    };
    setup();
  }, []);
  return html`<main class="centre">
    <h1>Replacing My FA</h1>
    <p>A financial adviser starts by getting to know you: your situation, your money and what
      you want from life. So does this app, except it shows its working and earns no commission.</p>
    <p class="muted">Sign in to keep your plan between visits. Only you can see what you enter,
      and you can download or delete it at any time.</p>
    <div id="google-button" style=${{ margin: "1.5rem 0" }}></div>
    ${error && html`<div class="notice warn">${error}</div>`}
    <p class="disclaimer">${config.disclaimer}</p>
  </main>`;
}

function Shell({ route, config, me, flash, setFlash, refreshMe, signOut }) {
  const [open, setOpen] = useState(false);
  const page = PAGES[route] ? route : "home";
  const [title, Component] = PAGES[page];
  const claims = auth.claims();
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
        ${claims ? html`<p>Signed in as ${claims.email}</p>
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

  const refreshMe = useCallback(() => api("/me").then(setMe, setError), []);

  useEffect(() => {
    auth.onLost(() => { setSignedIn(false); setMe(null); });
    api("/config").then((c) => {
      setConfig(c);
      setSignedIn(!c.google_client_id || !!auth.restore());
    }, setError);
  }, []);
  useEffect(() => { if (signedIn) refreshMe(); }, [signedIn]);

  const onToken = (t) => { auth.set(t); setSignedIn(true); };
  const signOut = () => {
    if (window.google) window.google.accounts.id.disableAutoSelect();
    auth.set(null); setMe(null); setSignedIn(false);
  };

  if (error) return html`<main class="centre"><${Failed} error=${error} retry=${() => location.reload()} /></main>`;
  if (!config) return html`<p class="booting">Loading…</p>`;
  if (!signedIn) return html`<${SignIn} config=${config} onToken=${onToken} />`;
  if (!me) return html`<p class="booting">Opening your plan…</p>`;

  const finished = (message) => { setFlash(message); refreshMe().then(() => go("home")); };
  if (!me.confirmed) {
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
