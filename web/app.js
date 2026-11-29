// Button layout: [action, label, wide?]. Every action must exist in that
// target's server.py ACTIONS, and every ACTIONS entry should have a button
// (tests/test_consistency.py checks both).
const LAYOUT = [
  {
    target: "mac",
    title: "Mac mini",
    buttons: [
      ["prev", "⏮"], ["play_pause", "⏯"], ["next", "⏭"],
      ["vol_down", "🔉"], ["mute", "🔇"], ["vol_up", "🔊"],
      ["safari", "Safari"], ["finder", "Finder"], ["terminal", "Terminal"],
      ["lock", "Lock", true],
    ],
  },
  {
    target: "win",
    title: "Windows",
    buttons: [
      ["prev", "⏮"], ["play_pause", "⏯"], ["next", "⏭"],
      ["vol_down", "🔉"], ["mute", "🔇"], ["vol_up", "🔊"],
      ["explorer", "Explorer"], ["taskmgr", "Task Mgr"], ["screen_off", "Screen Off"],
      ["lock", "Lock", true],
    ],
  },
];

const CFG = window.MC_CONFIG;

function call(target, path, method = "GET") {
  return fetch(CFG.targets[target] + path, {
    method,
    headers: { "X-Token": CFG.token },
    signal: AbortSignal.timeout(4000),
  });
}

function flash(el, cls) {
  el.classList.remove("ok", "fail");
  void el.offsetWidth; // restart the animation
  el.classList.add(cls);
}

async function press(target, action, el) {
  try {
    const res = await call(target, `/action/${action}`, "POST");
    flash(el, res.ok ? "ok" : "fail");
  } catch {
    flash(el, "fail");
  }
}

async function ping(target, dot) {
  try {
    const res = await call(target, "/ping");
    dot.className = "dot " + (res.ok ? "up" : "down");
  } catch {
    dot.className = "dot down";
  }
}

function render() {
  const app = document.getElementById("app");
  for (const panel of LAYOUT) {
    const section = document.createElement("section");
    section.innerHTML = `<h2><span class="dot"></span>${panel.title}</h2><div class="grid"></div>`;
    const grid = section.querySelector(".grid");
    for (const [action, label, wide] of panel.buttons) {
      const btn = document.createElement("button");
      btn.textContent = label;
      btn.dataset.action = action;
      if (wide) btn.classList.add("wide");
      btn.addEventListener("click", () => press(panel.target, action, btn));
      grid.appendChild(btn);
    }
    app.appendChild(section);
    const dot = section.querySelector(".dot");
    ping(panel.target, dot);
    setInterval(() => ping(panel.target, dot), 10000);
  }
}

// Keep the screen on while the dashboard is visible (iOS 16.4+; best effort).
async function keepAwake() {
  try { await navigator.wakeLock?.request("screen"); } catch {}
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") keepAwake();
});

if (!CFG || !CFG.token || CFG.token === "PASTE_TOKEN_HERE") {
  const err = document.getElementById("error");
  err.textContent = "Missing web/config.local.js — copy config.example.js and set the token.";
  err.hidden = false;
} else {
  render();
  keepAwake();
}
