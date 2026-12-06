/* Briefing interactions. The 3-gate circuit is evaluated in the browser.
   EPFL circuits play recorded milestones. This file does not call Glucose4. */

const PASSES = ["balance", "rewrite", "rewrite_zero_gain", "sweep"];
const PASS_TAG = {
  balance: "BL",
  rewrite: "RW",
  rewrite_zero_gain: "ZG",
  sweep: "SW",
};

const SOP = {
  nodes: [
    { id: "a", type: "in", x: 36, y: 48, label: "a", on: "a" },
    { id: "b", type: "in", x: 36, y: 112, label: "b", on: "b" },
    { id: "c", type: "in", x: 36, y: 196, label: "c", on: "c" },
    { id: "n1", type: "and", x: 150, y: 58, label: "n1", on: "n1" },
    { id: "n2", type: "and", x: 150, y: 158, label: "n2", on: "n2" },
    { id: "n3", type: "and", x: 310, y: 108, label: "n3", on: "n3", cls: "gate-n3" },
    { id: "f", type: "out", x: 470, y: 128, label: "f", on: "f" },
  ],
  wires: [
    { d: "M50,48 L150,72", on: "a" },
    { d: "M50,112 L150,90", on: "b" },
    { d: "M50,48 H92 V172 H150", on: "a" },
    { d: "M50,196 L150,184", on: "c" },
    { d: "M228,78 L310,120", on: "not-n1", inv: [298, 118], cls: "wire-n3" },
    { d: "M228,178 L310,136", on: "not-n2", inv: [298, 138], cls: "wire-n3" },
    { d: "M388,128 L456,128", on: "not-n3", inv: [444, 128], cls: "wire-n3" },
  ],
};

const FAC = {
  nodes: [
    { id: "b", type: "in", x: 36, y: 64, label: "b", on: "b" },
    { id: "c", type: "in", x: 36, y: 128, label: "c", on: "c" },
    { id: "a", type: "in", x: 36, y: 208, label: "a", on: "a" },
    { id: "n4", type: "and", x: 156, y: 74, label: "n4", on: "n4and" },
    { id: "n5", type: "and", x: 320, y: 164, label: "n5", on: "n5" },
    { id: "f", type: "out", x: 478, y: 184, label: "f", on: "fac" },
  ],
  wires: [
    { d: "M50,64 L156,88", on: "not-b", inv: [144, 86] },
    { d: "M50,128 L156,108", on: "not-c", inv: [144, 106] },
    { d: "M234,94 H280 V176 H320", on: "n4", inv: [308, 176] },
    { d: "M50,208 H280 V192 H320", on: "a" },
    { d: "M398,184 L464,184", on: "n5" },
  ],
};

const EVIDENCE = [
  {
    id: "ctrl", group: "Train",
    original: [174, 10], fixed: [133, 9], best: [130, 9],
    bestLabel: "Best of random / HC / SA",
    andPct: "25.29%", depthPct: "10.00%", note: "",
  },
  {
    id: "int2float", group: "Train",
    original: [260, 16], fixed: [236, 15], best: [236, 15],
    bestLabel: "Best of random / HC / SA",
    andPct: "9.23%", depthPct: "6.25%", note: "All methods tie.",
  },
  {
    id: "priority", group: "Train",
    original: [978, 250], fixed: [841, null], best: [840, 247],
    bestLabel: "Best of random / HC / SA",
    andPct: "14.11%", depthPct: "1.20%",
    note: "Fixed-script area is 841 ANDs. Fixed-script depth was not listed separately.",
  },
  {
    id: "dec", group: "Train",
    original: [304, 3], fixed: [304, 3], best: [304, 3],
    bestLabel: "Best of random / HC / SA",
    andPct: "0%", depthPct: "0%", note: "No reduction.",
  },
  {
    id: "router", group: "Train",
    original: [257, 54], fixed: [250, 27], best: [249, 27],
    bestLabel: "Best of random / HC / SA",
    andPct: "3.11%", depthPct: "50.00%", note: "",
  },
  {
    id: "cavlc", group: "Hold-out",
    original: [693, 16], fixed: null, best: [686, 16],
    bestLabel: "Best of random / HC / SA",
    andPct: "1.01%", depthPct: "0%",
    note: "Reported result is 686 ANDs at depth 16. A distinct fixed-script size was not listed.",
  },
  {
    id: "adder", group: "Hold-out",
    original: [1020, 255], fixed: [1020, 255], best: [1020, 255],
    bestLabel: "Best of random / HC / SA",
    andPct: "0%", depthPct: "0%", note: "No reduction.",
  },
  {
    id: "i2c", group: "Hold-out",
    original: [1342, 20], fixed: [1263, 16], best: [1260, 16],
    bestLabel: "Best of random / HC / SA",
    andPct: "6.11%", depthPct: "20.00%", note: "",
  },
  {
    id: "max", group: "Hold-out",
    original: [2865, 287], fixed: null, best: [2865, 229],
    bestLabel: "Best of random / HC / SA",
    andPct: "0%", depthPct: "20.21%",
    note: "Area does not move. Balance cuts depth. A distinct fixed-script size was not listed.",
  },
  {
    id: "bar", group: "Hold-out",
    original: [3336, 12], fixed: null, best: [3141, 12],
    bestLabel: "Transferred sequence",
    andPct: "5.85%", depthPct: "0%",
    note: "Hold-out transfer, not direct search. Direct CEC on bar is about 4 seconds per call, so bar was not searched directly.",
  },
];

const TRACES = {
  ctrl: {
    original: [174, 10],
    sequence: ["balance", "rewrite_zero_gain", "rewrite", "sweep", "balance"],
    miles: [
      { id: "fixed", label: "Milestone: fixed script", ands: 133, depth: 9, from: [174, 10] },
      { id: "best", label: "Milestone: best searched", ands: 130, depth: 9, from: [133, 9] },
    ],
    andPct: "25.29%",
    caption: "Counters move only across known milestones: original, fixed script, best searched. Chips are the pass order. They are not measured per-pass AND counts.",
  },
  router: {
    original: [257, 54],
    sequence: null,
    miles: [
      { id: "fixed", label: "Milestone: fixed script", ands: 250, depth: 27, from: [257, 54] },
      { id: "best", label: "Milestone: best searched", ands: 249, depth: 27, from: [250, 27] },
    ],
    andPct: "3.11%",
    caption: "Known milestones only. This page does not have a per-pass trace for router.",
  },
  i2c: {
    original: [1342, 20],
    sequence: null,
    miles: [
      { id: "fixed", label: "Milestone: fixed script", ands: 1263, depth: 16, from: [1342, 20] },
      { id: "best", label: "Milestone: best searched", ands: 1260, depth: 16, from: [1263, 16] },
    ],
    andPct: "6.11%",
    caption: "A sequence learned on router transfers to this circuit and still reaches 1260. Milestones only. Direct per-pass counts are not shown.",
  },
};

const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const NS = "http://www.w3.org/2000/svg";

function svgEl(name, attrs) {
  const el = document.createElementNS(NS, name);
  Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
  return el;
}

function signals(a, b, c) {
  const n1 = a && b;
  const n2 = a && c;
  const n3 = !n1 && !n2;
  const f = !n3;
  const n4and = !b && !c;
  const n4 = !n4and;
  const n5 = a && n4;
  return {
    a, b, c, n1, n2, n3, f,
    "not-n1": !n1,
    "not-n2": !n2,
    "not-n3": !n3,
    "not-b": !b,
    "not-c": !c,
    n4and, n4, n5, fac: n5,
  };
}

function mountSpec(svg, spec, layerClass) {
  const g = svgEl("g", { class: layerClass || "" });
  spec.wires.forEach((w) => {
    const classes = ["wire", w.inv ? "inv" : "", w.cls || ""].filter(Boolean).join(" ");
    const wg = svgEl("g", { class: classes, "data-on": w.on });
    wg.appendChild(svgEl("path", { d: w.d }));
    if (w.inv) wg.appendChild(svgEl("circle", { cx: w.inv[0], cy: w.inv[1], r: 4.5 }));
    g.appendChild(wg);
  });
  spec.nodes.forEach((n) => {
    const classes = ["node", n.type, n.cls || ""].filter(Boolean).join(" ");
    const ng = svgEl("g", { class: classes, "data-on": n.on });
    if (n.type === "and") {
      ng.appendChild(svgEl("rect", { x: n.x, y: n.y, width: 78, height: 40, rx: 0 }));
      const t = svgEl("text", { x: n.x + 39, y: n.y + 20 });
      t.textContent = "∧";
      ng.appendChild(t);
      const idt = svgEl("text", { x: n.x + 39, y: n.y + 52, class: "nid" });
      idt.textContent = n.label;
      ng.appendChild(idt);
    } else {
      ng.appendChild(svgEl("circle", { cx: n.x, cy: n.y, r: 14 }));
      const t = svgEl("text", { x: n.x, y: n.y });
      t.textContent = n.label;
      ng.appendChild(t);
    }
    g.appendChild(ng);
  });
  svg.appendChild(g);
}

function prepareSvg(svg) {
  svg.setAttribute("viewBox", "0 0 500 250");
  svg.setAttribute("role", svg.getAttribute("role") || "img");
  while (svg.firstChild) svg.removeChild(svg.firstChild);
}

function mountBoth(svg) {
  prepareSvg(svg);
  mountSpec(svg, SOP, "sop-layer");
  mountSpec(svg, FAC, "fac-layer");
}

function mountOne(svg, spec) {
  prepareSvg(svg);
  mountSpec(svg, spec, "");
}

function paint(svg, sig) {
  svg.querySelectorAll("[data-on]").forEach((el) => {
    el.classList.toggle("is-hot", Boolean(sig[el.getAttribute("data-on")]));
  });
}

function pair(cell) {
  if (!cell) return "—";
  const depth = cell[1] === null || cell[1] === undefined ? "—" : String(cell[1]);
  return cell[0] + " / " + depth;
}

function deltaClass(pct) {
  return pct === "0%" ? "delta-zero" : "delta-pos";
}

function wait(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/* ---------- navigation ---------- */

const sections = Array.from(document.querySelectorAll("main section"));
const announcer = document.getElementById("announcer");
const railNum = document.getElementById("rail-num");
const ticks = document.getElementById("ticks");
const prevBtn = document.getElementById("prev");
const nextBtn = document.getElementById("next");
const dockPrev = document.getElementById("dock-prev");
const dockNext = document.getElementById("dock-next");
const dockRun = document.getElementById("dock-run");
let current = 0;
let autoplayStarted = false;
let autoplayTimer = 0;
let programmatic = false;
let navTimer = 0;

sections.forEach((_, i) => {
  const li = document.createElement("li");
  ticks.appendChild(li);
  void i;
});

function pad(n) {
  return String(n).padStart(2, "0");
}

function setCurrent(index, scroll) {
  const previous = current;
  current = Math.max(0, Math.min(sections.length - 1, index));
  sections.forEach((section, i) => section.classList.toggle("is-active", i === current));
  document.querySelectorAll(".hud nav a").forEach((a) => {
    const on = a.getAttribute("href") === "#" + sections[current].id;
    if (on) a.setAttribute("aria-current", "true");
    else a.removeAttribute("aria-current");
  });
  railNum.textContent = pad(current + 1);
  ticks.querySelectorAll("li").forEach((li, i) => {
    li.classList.toggle("is-on", i === current);
    li.classList.toggle("is-done", i < current);
  });
  prevBtn.disabled = current === 0;
  nextBtn.disabled = current === sections.length - 1;
  dockPrev.disabled = current === 0;
  dockNext.disabled = current === sections.length - 1;
  const id = sections[current].id;
  if (location.hash !== "#" + id) history.replaceState(null, "", "#" + id);
  announcer.textContent = "Section " + (current + 1) + " of 11. " + sections[current].querySelector("h1, h2").textContent;
  dockRun.hidden = id !== "demo";
  if (scroll) {
    programmatic = true;
    window.clearTimeout(navTimer);
    const distance = Math.abs(current - previous);
    const wait = reduceMotion ? 40 : Math.min(1800, 420 + distance * 70);
    const token = current;
    sections[token].scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
    navTimer = window.setTimeout(() => {
      if (!programmatic || current !== token) return;
      if (Math.abs(sections[token].getBoundingClientRect().top) > 48) {
        sections[token].scrollIntoView({ behavior: "auto", block: "start" });
      }
      programmatic = false;
    }, wait);
  }
  if (id === "demo") scheduleAutoplay();
  else window.clearTimeout(autoplayTimer);
}

document.querySelector(".hud nav").addEventListener("click", (event) => {
  const link = event.target.closest("a[href^='#']");
  if (!link) return;
  event.preventDefault();
  const index = sections.findIndex((s) => "#" + s.id === link.getAttribute("href"));
  if (index >= 0) setCurrent(index, true);
});

document.querySelectorAll("a.btn[href^='#']").forEach((link) => {
  link.addEventListener("click", (event) => {
    event.preventDefault();
    const index = sections.findIndex((s) => "#" + s.id === link.getAttribute("href"));
    if (index >= 0) setCurrent(index, true);
  });
});

function go(delta) {
  setCurrent(current + delta, true);
}

prevBtn.addEventListener("click", () => go(-1));
nextBtn.addEventListener("click", () => go(1));
dockPrev.addEventListener("click", () => go(-1));
dockNext.addEventListener("click", () => go(1));
dockRun.addEventListener("click", () => demoRun());

const observer = new IntersectionObserver((entries) => {
  if (programmatic) return;
  const visible = entries.filter((entry) => entry.isIntersecting);
  if (!visible.length) return;
  visible.sort((a, b) => b.intersectionRatio - a.intersectionRatio);
  const index = sections.indexOf(visible[0].target);
  if (index >= 0 && index !== current) setCurrent(index, false);
}, { rootMargin: "-45% 0px -45% 0px", threshold: [0, 0.1, 0.5] });

sections.forEach((section) => observer.observe(section));

document.addEventListener("keydown", (event) => {
  const tag = event.target.tagName;
  const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || event.target.isContentEditable;
  if (typing) return;
  const demoOn = sections[current].id === "demo";

  if (event.key === "f" || event.key === "F") {
    if (event.metaKey || event.ctrlKey || event.altKey) return;
    event.preventDefault();
    document.body.classList.toggle("is-focus");
    return;
  }

  if (demoOn && !event.metaKey && !event.ctrlKey && !event.altKey) {
    if (event.key === "1" || event.key === "2" || event.key === "3" || event.key === "4") {
      event.preventDefault();
      queuePass(PASSES[Number(event.key) - 1]);
      return;
    }
    if (event.key === "Backspace") {
      event.preventDefault();
      popPass();
      return;
    }
    if (event.key === "r" || event.key === "R") {
      event.preventDefault();
      demoReset();
      return;
    }
    if (event.key === " " && tag !== "BUTTON" && tag !== "A") {
      event.preventDefault();
      demoStep();
      return;
    }
    if (event.key === "Enter" && tag !== "BUTTON" && tag !== "A") {
      event.preventDefault();
      demoRun();
      return;
    }
  }

  if (event.key === "ArrowRight" || event.key === "ArrowDown") {
    event.preventDefault();
    go(1);
  } else if (event.key === "ArrowLeft" || event.key === "ArrowUp") {
    event.preventDefault();
    go(-1);
  }
});

/* ---------- section 3 toy ---------- */

const toy = { a: true, b: true, c: false, factored: false };
const toyLive = document.getElementById("toy-live");
const toyFac = document.getElementById("toy-fac");
const toyAnds = document.getElementById("toy-ands");
const toyF = document.getElementById("toy-f");
const toyPill = document.getElementById("toy-pill");
const toyCap = document.getElementById("toy-left-cap");
const toyAlt = document.getElementById("toy-alt");

function renderToy() {
  const sig = signals(toy.a, toy.b, toy.c);
  paint(toyLive, sig);
  paint(toyFac, sig);
  toyF.textContent = sig.f ? "1" : "0";
  document.querySelectorAll("[data-toy]").forEach((btn) => {
    const on = toy[btn.dataset.toy];
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.querySelector("b").textContent = on ? "1" : "0";
  });
}

document.querySelectorAll("[data-toy]").forEach((btn) => {
  btn.addEventListener("click", () => {
    toy[btn.dataset.toy] = !toy[btn.dataset.toy];
    renderToy();
  });
});

document.getElementById("toy-rewrite").addEventListener("click", () => {
  if (toy.factored) return;
  toyLive.style.setProperty("--morph", reduceMotion ? "0ms" : "700ms");
  toyLive.classList.add("is-factored");
  toy.factored = true;
  const apply = () => {
    toyAnds.textContent = "2";
    toyCap.textContent = "Factored · a ∧ (b ∨ c) · 2 AND gates";
    toyPill.textContent = "CEC PASS";
    toyPill.classList.remove("is-wait");
    toyPill.classList.add("is-pass");
    toyAlt.textContent = "3 AND gates reduced to 2; functions match on all 8 inputs.";
  };
  if (reduceMotion) apply();
  else setTimeout(apply, 320);
});

document.getElementById("toy-reset").addEventListener("click", () => {
  toy.factored = false;
  toyLive.classList.remove("is-factored");
  toyAnds.textContent = "3";
  toyCap.textContent = "OR-of-ANDs · ¬(¬(a∧b) ∧ ¬(a∧c)) · 3 AND gates";
  toyPill.textContent = "CEC —";
  toyPill.classList.add("is-wait");
  toyPill.classList.remove("is-pass");
  toyAlt.textContent = "OR-of-ANDs form, 3 AND gates. The factored form beside it uses 2. Functions match on all 8 inputs.";
});

/* ---------- machine drawers ---------- */

const drawers = ["core", "passes", "search", "verify"];
drawers.forEach((name) => {
  document.getElementById("mod-" + name).addEventListener("click", () => {
    const open = document.getElementById("mod-" + name).getAttribute("aria-expanded") === "true";
    drawers.forEach((other) => {
      document.getElementById("mod-" + other).setAttribute("aria-expanded", "false");
      document.getElementById("drawer-" + other).hidden = true;
      document.getElementById("drawer-" + other).classList.remove("bracketed");
    });
    if (!open) {
      document.getElementById("mod-" + name).setAttribute("aria-expanded", "true");
      const drawer = document.getElementById("drawer-" + name);
      drawer.hidden = false;
      drawer.classList.add("bracketed");
    }
  });
});

/* ---------- pass tabs ---------- */

document.querySelectorAll(".pass-select [role='tab']").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".pass-select [role='tab']").forEach((other) => {
      other.setAttribute("aria-selected", other === tab ? "true" : "false");
    });
    document.querySelectorAll(".pass-body").forEach((panel) => {
      const show = panel.id === tab.getAttribute("aria-controls");
      panel.hidden = !show;
      panel.classList.toggle("bracketed", show);
    });
  });
});

/* ---------- plan strip ---------- */

let plan = ["balance", "rewrite", "sweep"];
const planStrip = document.getElementById("plan-strip");
const planLen = document.getElementById("plan-len");

function renderPlan() {
  planStrip.replaceChildren();
  plan.forEach((name, index) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.dataset.pass = name;
    btn.innerHTML = "<span class='tag'>" + PASS_TAG[name] + "</span> " + name;
    btn.addEventListener("click", () => {
      plan[index] = PASSES[(PASSES.indexOf(name) + 1) % PASSES.length];
      renderPlan();
    });
    planStrip.appendChild(btn);
  });
  planLen.textContent = "Length " + plan.length + " / 15. Illustration only.";
}

document.getElementById("plan-insert").addEventListener("click", () => {
  if (plan.length >= 15) return;
  plan.push("balance");
  renderPlan();
});

document.getElementById("plan-delete").addEventListener("click", () => {
  if (plan.length <= 1) return;
  plan.pop();
  renderPlan();
});

const marks = document.getElementById("budget-marks");
for (let i = 0; i < 30; i += 1) {
  marks.appendChild(document.createElement("i"));
}

/* ---------- evidence ---------- */

const circuitSelect = document.getElementById("circuit-select");
let evidenceId = "ctrl";

function renderEvidence(id) {
  evidenceId = id;
  const row = EVIDENCE.find((item) => item.id === id);
  document.getElementById("ev-group").textContent = row.group;
  document.getElementById("ev-name").textContent = row.id;
  document.getElementById("ev-orig").textContent = pair(row.original);
  document.getElementById("ev-fixed").textContent = pair(row.fixed);
  document.getElementById("ev-best").textContent = pair(row.best);
  document.getElementById("ev-best-label").textContent = row.bestLabel;
  const andEl = document.getElementById("ev-and");
  const depEl = document.getElementById("ev-dep");
  andEl.textContent = row.andPct;
  depEl.textContent = row.depthPct;
  andEl.className = deltaClass(row.andPct);
  depEl.className = deltaClass(row.depthPct);
  document.getElementById("ev-note").textContent = row.note;
  circuitSelect.querySelectorAll("button").forEach((btn) => {
    btn.setAttribute("aria-pressed", btn.dataset.id === id ? "true" : "false");
  });
}

EVIDENCE.forEach((row) => {
  const btn = document.createElement("button");
  btn.type = "button";
  btn.dataset.id = row.id;
  btn.innerHTML = row.id + "<small>" + row.group + "</small>";
  btn.addEventListener("click", () => renderEvidence(row.id));
  circuitSelect.appendChild(btn);
});

/* ---------- ablations ---------- */

document.querySelectorAll(".tabs [role='tab']").forEach((tab) => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tabs [role='tab']").forEach((other) => {
      other.setAttribute("aria-selected", other === tab ? "true" : "false");
    });
    document.querySelectorAll("#ablations [role='tabpanel']").forEach((panel) => {
      const show = panel.id === tab.getAttribute("aria-controls");
      panel.hidden = !show;
      panel.classList.toggle("bracketed", show);
    });
  });
});

/* ---------- lightbox ---------- */

const lightbox = document.getElementById("lightbox");
const lightboxImg = document.getElementById("lightbox-img");
const lightboxCap = document.getElementById("lightbox-cap");

document.querySelectorAll(".shot").forEach((btn) => {
  btn.addEventListener("click", () => {
    const img = btn.querySelector("img");
    lightboxImg.src = img.getAttribute("src");
    lightboxImg.alt = img.alt;
    lightboxCap.textContent = btn.dataset.caption;
    if (typeof lightbox.showModal === "function") lightbox.showModal();
  });
});

document.getElementById("lightbox-close").addEventListener("click", () => lightbox.close());
lightbox.addEventListener("click", (event) => {
  if (event.target === lightbox) lightbox.close();
});

/* ---------- demo ---------- */

const demo = {
  circuit: "gate3",
  a: true,
  b: true,
  c: false,
  factored: false,
  ands: 3,
  depth: 2,
  queue: [],
  traceIndex: 0,
  mile: 0,
};

let playToken = 0;
let playing = false;

const demoGraph = document.getElementById("demo-graph");
const demoAnds = document.getElementById("demo-ands");
const demoDepth = document.getElementById("demo-depth");
const demoStatus = document.getElementById("demo-status");
const demoAlt = document.getElementById("demo-alt");
const demoBadge = document.getElementById("demo-badge");
const demoLog = document.getElementById("demo-log");
const demoSummary = document.getElementById("demo-summary");
const demoQueue = document.getElementById("demo-queue");
const demoTrace = document.getElementById("demo-trace");
const demoMiles = document.getElementById("demo-miles");
const demoCaption = document.getElementById("demo-caption");
const demoMode = document.getElementById("demo-mode");
const demoExpr = document.getElementById("demo-expr");
const tableBody = document.querySelector("#demo-table tbody");

function logLine(text) {
  const li = document.createElement("li");
  li.textContent = text;
  demoLog.appendChild(li);
  demoLog.scrollTop = demoLog.scrollHeight;
}

function clearSummary() {
  demoSummary.hidden = true;
  demoSummary.textContent = "";
}

function renderQueue() {
  demoQueue.replaceChildren();
  if (!demo.queue.length) {
    const span = document.createElement("span");
    span.className = "empty";
    span.textContent = "Queue empty";
    demoQueue.appendChild(span);
    return;
  }
  demo.queue.forEach((name) => {
    const span = document.createElement("span");
    span.className = "chip";
    span.dataset.pass = name;
    span.innerHTML = "<span class='tag'>" + PASS_TAG[name] + "</span> " + name;
    demoQueue.appendChild(span);
  });
}

function renderTeachingBits() {
  const sig = signals(demo.a, demo.b, demo.c);
  paint(demoGraph, sig);
  document.getElementById("out-sop").textContent = sig.f ? "1" : "0";
  document.getElementById("out-fac").textContent = sig.fac ? "1" : "0";
  document.querySelectorAll("[data-in]").forEach((btn) => {
    const on = demo[btn.dataset.in];
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    btn.querySelector("b").textContent = on ? "1" : "0";
  });
  const bits = [4, 2, 1];
  tableBody.querySelectorAll("tr").forEach((tr, index) => {
    const a = Boolean(index & bits[0]);
    const b = Boolean(index & bits[1]);
    const c = Boolean(index & 1);
    tr.classList.toggle("is-now", a === demo.a && b === demo.b && c === demo.c);
  });
  const allMatch = allEightMatch();
  demoBadge.textContent = allMatch
    ? "8/8 input combinations match"
    : "mismatch";
  demoBadge.classList.toggle("is-pass", allMatch);
  demoBadge.classList.toggle("is-fail", !allMatch);
  demoBadge.classList.remove("is-amber");
}

function allEightMatch() {
  for (let i = 0; i < 8; i += 1) {
    const sig = signals(Boolean(i & 4), Boolean(i & 2), Boolean(i & 1));
    if (sig.f !== sig.fac) return false;
  }
  return true;
}

function buildTable() {
  tableBody.replaceChildren();
  for (let i = 0; i < 8; i += 1) {
    const a = Boolean(i & 4);
    const b = Boolean(i & 2);
    const c = Boolean(i & 1);
    const sig = signals(a, b, c);
    const tr = document.createElement("tr");
    [a, b, c, sig.f, sig.fac].forEach((bit) => {
      const td = document.createElement("td");
      td.textContent = bit ? "1" : "0";
      tr.appendChild(td);
    });
    const mark = document.createElement("td");
    mark.textContent = sig.f === sig.fac ? "match" : "FAIL";
    tr.appendChild(mark);
    tableBody.appendChild(tr);
  }
}

function setTeachingChrome() {
  demoMode.textContent = "Teaching circuit";
  demoMode.style.color = "";
  demoExpr.textContent = "f = (a ∧ b) ∨ (a ∧ c)";
  document.getElementById("demo-toggles").hidden = false;
  document.getElementById("table-wrap").hidden = false;
  document.getElementById("pass-tray").hidden = false;
  demoQueue.hidden = false;
  demoTrace.hidden = true;
  demoMiles.hidden = true;
  demoGraph.hidden = false;
  document.getElementById("demo-keys").hidden = false;
  demoBadge.classList.remove("is-amber");
}

function setRecordedChrome(id) {
  const trace = TRACES[id];
  demoMode.textContent = "RECORDED TRACE";
  demoMode.style.color = "var(--amber)";
  demoExpr.textContent = id;
  document.getElementById("demo-toggles").hidden = true;
  document.getElementById("table-wrap").hidden = true;
  document.getElementById("pass-tray").hidden = true;
  demoQueue.hidden = true;
  demoGraph.hidden = true;
  document.getElementById("demo-keys").hidden = false;
  demoMiles.hidden = false;
  demoBadge.textContent = "CEC PASS (pre-verified by the Python SAT miter)";
  demoBadge.classList.add("is-pass");
  demoBadge.classList.remove("is-fail", "is-amber");
  demoCaption.textContent = trace.caption;
  if (trace.sequence) {
    demoTrace.hidden = false;
    renderTraceChips();
  } else {
    demoTrace.hidden = true;
  }
  renderMiles();
}

function renderTraceChips() {
  const trace = TRACES[demo.circuit];
  demoTrace.replaceChildren();
  if (!trace || !trace.sequence) return;
  trace.sequence.forEach((name, index) => {
    const span = document.createElement("span");
    span.className = "chip";
    span.dataset.pass = name;
    span.style.opacity = index < demo.traceIndex ? "1" : "0.35";
    span.innerHTML = "<span class='tag'>" + PASS_TAG[name] + "</span> " + name;
    demoTrace.appendChild(span);
  });
}

function renderMiles() {
  const trace = TRACES[demo.circuit];
  demoMiles.replaceChildren();
  const original = document.createElement("div");
  original.className = "mile" + (demo.mile === 0 ? " is-on" : " is-done");
  original.innerHTML = "<span class='lbl'>Milestone · original</span><strong>" + trace.original[0] + " / " + trace.original[1] + "</strong>";
  demoMiles.appendChild(original);
  trace.miles.forEach((mile, index) => {
    const el = document.createElement("div");
    const state = demo.mile === index + 1 ? " is-on" : (demo.mile > index + 1 ? " is-done" : "");
    el.className = "mile" + state;
    el.innerHTML = "<span class='lbl'>" + mile.label + "</span><strong>" + mile.ands + " / " + mile.depth + "</strong>";
    demoMiles.appendChild(el);
  });
}

function showCounts(ands, depth) {
  demo.ands = ands;
  demo.depth = depth;
  demoAnds.textContent = String(ands);
  demoDepth.textContent = String(depth);
}

function applyRecordedVisual() {
  const trace = TRACES[demo.circuit];
  if (demo.mile === 0) showCounts(trace.original[0], trace.original[1]);
  else {
    const mile = trace.miles[demo.mile - 1];
    showCounts(mile.ands, mile.depth);
  }
  renderMiles();
  renderTraceChips();
}

function switchCircuit(id) {
  playToken += 1;
  playing = false;
  demo.circuit = id;
  demo.queue = [];
  demo.traceIndex = 0;
  demo.mile = 0;
  demoLog.replaceChildren();
  clearSummary();
  if (id === "gate3") {
    demo.factored = false;
    demoGraph.classList.remove("is-factored");
    showCounts(3, 2);
    setTeachingChrome();
    demoStatus.textContent = "Queue a pass. Only rewrite changes this picture.";
    demoCaption.textContent = "Browser check of the teaching circuit. Not a SAT solver. Same netlist as benchmarks/demo_3gate.aag.";
    demoAlt.textContent = "3 AND gates. OR-of-ANDs form of (a and b) or (a and c). Functions match on all 8 inputs.";
    renderQueue();
    renderTeachingBits();
  } else {
    setRecordedChrome(id);
    applyRecordedVisual();
    demoStatus.textContent = "Milestone: original circuit. Playback has not moved the counters.";
  }
}

function queuePass(name) {
  if (demo.circuit !== "gate3") {
    demoStatus.textContent = "Recorded trace. Passes are not applied in the browser.";
    return;
  }
  if (demo.queue.length >= 15) return;
  cancelPendingAutoplay();
  demo.queue.push(name);
  renderQueue();
}

function popPass() {
  if (demo.circuit !== "gate3") return;
  cancelPendingAutoplay();
  demo.queue.pop();
  renderQueue();
}

document.querySelectorAll("[data-queue]").forEach((btn) => {
  btn.addEventListener("click", () => queuePass(btn.dataset.queue));
});

document.querySelectorAll("[data-in]").forEach((btn) => {
  btn.addEventListener("click", () => {
    demo[btn.dataset.in] = !demo[btn.dataset.in];
    renderTeachingBits();
  });
});

document.getElementById("demo-circuit").addEventListener("change", (event) => {
  switchCircuit(event.target.value);
});

function teachingSummary() {
  const pct = (((3 - demo.ands) / 3) * 100).toFixed(1);
  demoSummary.hidden = false;
  demoSummary.textContent = "ANDs 3 → " + demo.ands + " (" + pct + "% reduction). Equivalence holds.";
}

function recordedSummary() {
  const trace = TRACES[demo.circuit];
  demoSummary.hidden = false;
  demoSummary.textContent = "ANDs " + trace.original[0] + " → " + demo.ands + " (" + trace.andPct + " reduction). Equivalence holds.";
}

function applyTeachingPass(name, morphMs) {
  return new Promise((resolve) => {
    const before = demo.ands;
    if (name === "rewrite" && !demo.factored) {
      const ms = reduceMotion ? 0 : morphMs;
      demoGraph.style.setProperty("--morph", ms + "ms");
      demoGraph.classList.add("is-factored");
      demo.factored = true;
      demoStatus.textContent = "Rewrite. The third AND collapses. Depth stays 2.";
      const tick = () => {
        showCounts(2, 2);
        demoAlt.textContent = "3 AND gates reduced to 2; functions match on all 8 inputs.";
      };
      const finish = () => {
        logLine("rewrite | ANDs " + before + " → 2 | depth 2 → 2 | match 8/8 | 12 ms");
        resolve();
      };
      if (ms === 0) {
        tick();
        finish();
      } else {
        setTimeout(tick, Math.round(ms * 0.45));
        setTimeout(finish, ms);
      }
      return;
    }
    demoStatus.textContent = "No structural change.";
    logLine(name + " | ANDs " + demo.ands + " → " + demo.ands + " | depth 2 → 2 | no structural change | match 8/8");
    resolve();
  });
}

async function runTeaching(morphMs) {
  if (playing || !demo.queue.length) {
    if (!demo.queue.length) logLine("queue empty");
    return;
  }
  const token = ++playToken;
  playing = true;
  clearSummary();
  while (demo.queue.length && token === playToken) {
    const name = demo.queue.shift();
    renderQueue();
    await applyTeachingPass(name, morphMs);
    if (token !== playToken) return;
    if (demo.queue.length) await wait(reduceMotion ? 0 : 180);
  }
  if (token !== playToken) return;
  playing = false;
  teachingSummary();
}

function stepRecorded() {
  const trace = TRACES[demo.circuit];
  const seqLen = trace.sequence ? trace.sequence.length : 0;
  if (demo.traceIndex < seqLen) {
    const name = trace.sequence[demo.traceIndex];
    demo.traceIndex += 1;
    renderTraceChips();
    demoStatus.textContent = "Sequence step " + demo.traceIndex + " of " + seqLen + ". Per-pass AND count is not measured on this page.";
    logLine(name + " | sequence step | per-pass AND count not measured");
    return false;
  }
  if (demo.mile < trace.miles.length) {
    const mile = trace.miles[demo.mile];
    demo.mile += 1;
    applyRecordedVisual();
    demoStatus.textContent = mile.label + ". Not the output of one pass.";
    logLine("milestone " + mile.id + " | ANDs " + mile.from[0] + " → " + mile.ands + " | depth " + mile.from[1] + " → " + mile.depth + " | CEC PASS (pre-verified)");
    return demo.mile === trace.miles.length;
  }
  logLine("trace complete");
  return true;
}

async function runRecorded() {
  if (playing) return;
  const token = ++playToken;
  playing = true;
  clearSummary();
  const trace = TRACES[demo.circuit];
  if (reduceMotion) {
    if (trace.sequence) demo.traceIndex = trace.sequence.length;
    trace.miles.forEach((mile) => {
      logLine("milestone " + mile.id + " | ANDs " + mile.from[0] + " → " + mile.ands + " | depth " + mile.from[1] + " → " + mile.depth + " | CEC PASS (pre-verified)");
    });
    demo.mile = trace.miles.length;
    applyRecordedVisual();
    demoStatus.textContent = "Milestone: best searched. Not the output of one pass.";
    playing = false;
    recordedSummary();
    return;
  }
  let done = false;
  while (!done && token === playToken) {
    const finished = stepRecorded();
    if (finished && demo.mile >= trace.miles.length && (!trace.sequence || demo.traceIndex >= trace.sequence.length)) {
      done = true;
      break;
    }
    if (demo.mile >= trace.miles.length && (!trace.sequence || demo.traceIndex >= trace.sequence.length)) {
      done = true;
      break;
    }
    await wait(650);
  }
  if (token !== playToken) return;
  playing = false;
  if (demo.mile >= trace.miles.length) recordedSummary();
}

function demoStep() {
  if (playing) return;
  if (demo.circuit === "gate3") {
    if (!demo.queue.length) {
      logLine("queue empty");
      return;
    }
    const name = demo.queue.shift();
    renderQueue();
    applyTeachingPass(name, 700).then(() => {
      if (!demo.queue.length) teachingSummary();
    });
    return;
  }
  const trace = TRACES[demo.circuit];
  const done = stepRecorded();
  if (done) recordedSummary();
}

function demoRun() {
  cancelPendingAutoplay();
  if (demo.circuit === "gate3") runTeaching(700);
  else runRecorded();
}

function demoReset() {
  cancelPendingAutoplay();
  playToken += 1;
  playing = false;
  const id = demo.circuit;
  const inputs = { a: demo.a, b: demo.b, c: demo.c };
  switchCircuit(id);
  if (id === "gate3") {
    demo.a = inputs.a;
    demo.b = inputs.b;
    demo.c = inputs.c;
    renderTeachingBits();
  }
}

document.getElementById("demo-step").addEventListener("click", () => demoStep());
document.getElementById("demo-run").addEventListener("click", () => demoRun());
document.getElementById("demo-reset").addEventListener("click", () => demoReset());

function cancelPendingAutoplay() {
  window.clearTimeout(autoplayTimer);
  autoplayTimer = 0;
}

function scheduleAutoplay() {
  if (autoplayStarted) return;
  window.clearTimeout(autoplayTimer);
  autoplayTimer = window.setTimeout(() => {
    if (autoplayStarted) return;
    if (sections[current].id !== "demo") return;
    const rect = document.getElementById("demo").getBoundingClientRect();
    if (rect.top > window.innerHeight * 0.4) {
      scheduleAutoplay();
      return;
    }
    if (demo.circuit !== "gate3" || demo.factored || demo.queue.length) return;
    autoplayStarted = true;
    demo.queue = ["rewrite"];
    renderQueue();
    runTeaching(reduceMotion ? 0 : 1600);
  }, 500);
}

/* ---------- boot ---------- */

mountOne(document.getElementById("hero-graph"), SOP);
paint(document.getElementById("hero-graph"), signals(true, true, false));
mountBoth(toyLive);
mountOne(toyFac, FAC);
mountBoth(demoGraph);
renderToy();
renderPlan();
renderEvidence("ctrl");
buildTable();
switchCircuit("gate3");

const start = sections.findIndex((section) => "#" + section.id === location.hash);
setCurrent(start >= 0 ? start : 0, false);
if (start > 0) sections[start].scrollIntoView({ behavior: "auto", block: "start" });
