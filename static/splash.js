// Theme first, so the page never flashes the wrong colors. Dark unless this person picked something else.
(function () {
  var mq = window.matchMedia ? matchMedia("(prefers-color-scheme: dark)") : null;
  window.PVTheme = function (t) {
    if (t) { try { localStorage.setItem("pv-theme", t); } catch (e) {} }
    else { try { t = localStorage.getItem("pv-theme"); } catch (e) {} }
    if (t !== "day" && t !== "auto") t = "dark";
    document.documentElement.dataset.theme = t === "auto" ? (mq && !mq.matches ? "day" : "dark") : t;
    return t;
  };
  window.PVTheme();
  if (mq && mq.addEventListener) mq.addEventListener("change", function () { window.PVTheme(); window.dispatchEvent(new Event("pv-theme")); });
})();
// Plays the logo intro each time The Keep is opened, but not on a reload. The sign-in page doesn't use it up. Loaded before the page draws, so a repeat visit never flashes it.
(function () {
  var seen = false;
  if (/^\/login/.test(location.pathname)) return;
  try { seen = sessionStorage.getItem("pv-splash") === "1"; } catch (e) {}   // app.js marks it as played once someone is signed in
  if (seen) document.documentElement.classList.add("nosplash");
  window.__pvSplashStart = Date.now();
})();
