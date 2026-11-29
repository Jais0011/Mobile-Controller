// Copy to config.local.js (git-ignored) and fill in the token.
// The token must match server-mac/token.txt and server-win/token.txt.
window.MC_CONFIG = {
  token: "PASTE_TOKEN_HERE",
  targets: {
    mac: "", // empty = same origin (the Mac serves this page)
    win: "http://DESKTOP-M1OAC0G.local:8765",
  },
};
