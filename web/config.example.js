// Copy to config.local.js (git-ignored). No secrets in here: the Mac serves
// this file to anyone on the network. The token goes on the phone (see README).
window.MC_CONFIG = {
  targets: {
    mac: "", // empty = same origin (the Mac serves this page)
    win: "http://DESKTOP-M1OAC0G.local:8765",
  },
};
