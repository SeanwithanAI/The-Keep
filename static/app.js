(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var me = null, chosen = null, replaceTarget = null, importTarget = null;
  var apps = {}, adminApps = {}, people = [], userRows = {}, allApps = [];
  var VIS = {
    selected: "Selected people",
    users: "Everyone signed in",
    "public": "Anyone with the link",
    "private": "Hidden (admins only)"
  };

  // ---------- helpers
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function size(n) {
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
    if (n < 1073741824) return (n / 1048576).toFixed(1) + " MB";
    return (n / 1073741824).toFixed(2) + " GB";
  }
  function when(ts) {
    var d = new Date(ts * 1000), s = (Date.now() - d) / 1000;
    if (s < 60) return "just now";
    if (s < 3600) return Math.floor(s / 60) + " min ago";
    if (s < 86400) return Math.floor(s / 3600) + " h ago";
    return d.toLocaleDateString();
  }
  // mirrors the server: "A-Better-PTO-Tracker-2026-11-11-mk2.html" -> "A Better PTO Tracker"
  function prettyName(f) {
    var s = f.replace(/\.(html?|zip)$/i, "")
      .replace(/[-_ .]+by[-_ .]+[^-_ .].*$/i, "")
      .replace(/[-_ .]*\d{4}-\d{2}-\d{2}([-_ .]*mk\d+)?$/i, "")
      .replace(/[-_ .]*(v|ver|version)?[-_ ]?\d+(\.\d+)+$/i, "")
      .replace(/[-_ .]*(mk|rev)\d+$/i, "")
      .replace(/[-_]+/g, " ").replace(/\s+/g, " ").trim();
    if (s && s === s.toLowerCase()) s = s.replace(/\b\w/g, function (c) { return c.toUpperCase(); });
    return s || "Untitled app";
  }
  function appIcon(a, cls) {
    if (a.icon) return '<img class="' + cls + ' icon" src="' + esc(a.icon) + '" alt="">';
    var letter = (a.title.replace(/^a better\s+/i, "").trim()[0] || "?").toUpperCase();
    return '<div class="' + cls + '" style="background:hsl(' + hue(a.title) + ',62%,48%)">' + esc(letter) + "</div>";
  }
  var IMG_RE = /^image\/(png|jpeg|gif|webp|svg\+xml)$/;
  function previewInto(file, img, hint) {
    var url = URL.createObjectURL(file);
    img.src = url; img.classList.remove("hidden");
    if (hint) hint.classList.add("hidden");
  }
  // Phone photos are several MB; app images show at most ~100 px, so shrink them to 512 px before uploading.
  // GIFs (may be animated) and SVGs are sent as they are; anything the browser can't read is sent as it is too.
  function shrinkImage(file) {
    var MAX = 512;
    if (!/^image\/(png|jpe?g|webp)$/i.test(file.type)) return Promise.resolve(file);
    return new Promise(function (resolve) {
      var url = URL.createObjectURL(file), img = new Image();
      img.onload = function () {
        URL.revokeObjectURL(url);
        var w = img.naturalWidth, h = img.naturalHeight, k = Math.min(1, MAX / Math.max(w, h));
        if (k === 1 && file.size < 1048576) return resolve(file);
        var cv = document.createElement("canvas");
        cv.width = Math.max(1, Math.round(w * k)); cv.height = Math.max(1, Math.round(h * k));
        var cx = cv.getContext("2d");
        cx.imageSmoothingQuality = "high";
        cx.drawImage(img, 0, 0, cv.width, cv.height);
        var keepAlpha = !/jpe?g/i.test(file.type);
        cv.toBlob(function (b) {
          if (b && b.type === "image/webp") return resolve(b);
          cv.toBlob(function (b2) { resolve(b2 || file); }, keepAlpha ? "image/png" : "image/jpeg", 0.9);
        }, "image/webp", 0.9);
      };
      img.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
      img.src = url;
    });
  }
  function uploadIcon(appId, file) {
    return shrinkImage(file).then(function (blob) {
      return api("/api/admin/apps/" + appId + "/icon", {
        method: "POST", headers: { "Content-Type": blob.type || "application/octet-stream" }, body: blob
      });
    });
  }
  function hue(s) { var h = 0; for (var i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) % 360; return h; }
  var toastTimer;
  function toast(msg, err) {
    var t = document.querySelector(".toast") || document.body.appendChild(document.createElement("div"));
    t.className = "toast" + (err ? " err" : "");
    t.textContent = msg;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.remove(); }, 3200);
  }
  function api(path, opts) {
    opts = opts || {};
    opts.headers = Object.assign({ "X-PV": "1" }, opts.headers || {});
    if (opts.json !== undefined) {
      opts.body = JSON.stringify(opts.json);
      opts.headers["Content-Type"] = "application/json";
      delete opts.json;
    }
    return fetch(path, opts).then(function (r) {
      if (r.status === 401) { location.href = "/login"; throw new Error("Signed out"); }
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) throw new Error(d.error || r.statusText);
        return d;
      });
    });
  }
  function fail(e) { toast(e.message || String(e), true); }
  function visOptions(sel) {
    return Object.keys(VIS).map(function (v) {
      return '<option value="' + v + '"' + (v === sel ? " selected" : "") + ">" + VIS[v] + "</option>";
    }).join("");
  }
  function checklist(items, selected, labelKey) {
    if (!items.length) return '<span class="none">Nothing here yet.</span>';
    return items.map(function (it) {
      return '<label><input type="checkbox" value="' + it.id + '"' + (selected.indexOf(it.id) >= 0 ? " checked" : "") +
        "> " + esc(it[labelKey]) + "</label>";
    }).join("");
  }
  function checked(container) {
    return Array.prototype.map.call(container.querySelectorAll("input:checked"), function (i) { return +i.value; });
  }
  function members() { return people.filter(function (u) { return !u.is_admin; }); }

  // ---------- dialog
  var dlg = $("dlg"), dlgForm = $("dlgForm"), dlgOk = null;
  function openDialog(title, bodyHtml, okLabel, onOk) {
    dlgForm.innerHTML = "<h2>" + esc(title) + "</h2>" + bodyHtml +
      '<div class="actions">' + (okLabel ? '<button class="btn primary" value="ok">' + esc(okLabel) + "</button>" : "") +
      '<button class="btn" value="cancel">' + (okLabel ? "Cancel" : "Close") + "</button></div>";
    dlgOk = onOk;
    dlg.showModal();
  }
  var dlgBtn = null, dlgBusy = false;   // older iPhones don't say which button submitted the form, so remember the tap
  dlgForm.addEventListener("click", function (e) { var b = e.target.closest("button[value]"); if (b) dlgBtn = b; });
  dlgForm.addEventListener("submit", function (e) {
    var b = e.submitter || dlgBtn;
    dlgBtn = null;
    var ok = b ? b.value === "ok" : true;   // Enter in a field with no button info = Save
    if (dlgBusy) { e.preventDefault(); return; }
    if (!ok || !dlgOk) return;
    e.preventDefault();
    var okBtn = dlgForm.querySelector('button[value="ok"]'), label = okBtn ? okBtn.textContent : "";
    dlgBusy = true;
    dlgForm.querySelectorAll("button").forEach(function (x) { x.disabled = true; });
    if (okBtn) okBtn.textContent = "Saving…";
    var done = function () {
      dlgBusy = false;
      dlgForm.querySelectorAll("button").forEach(function (x) { x.disabled = false; });
      if (okBtn) okBtn.textContent = label;
    };
    Promise.resolve(dlgOk(dlgForm)).then(function (close) { done(); if (close !== false) dlg.close(); }, function (err) { done(); fail(err); });
  });
  dlg.addEventListener("cancel", function (e) { if (dlgBusy) e.preventDefault(); });   // Esc / back can't close it mid-save

  // ---------- tabs
  var PAGES = {
    planner: ["Planner", "Your calendar, to-dos and scheduled tasks for the next five weeks."],
    usage: ["AI usage", "What Hermes uses, and how to make your plan last longer."],
    ask: ["Ask AI", "One question across everything in The Keep."],
    apps: ["Sections", "Arrange, back up or hide the parts of The Keep."],
    manage: ["Manage apps", "Upload apps, set who can use them, and give each one a name and image."],
    people: ["People", "Accounts on this server and the apps each person can open."],
    updates: ["Updates", "Add sections and keep your apps current."],
    options: ["Section settings", "Every section's own choices, imports and backups, in one place."],
    account: ["Account", "Your password and how your data is stored."]
  };
  var SETTINGS = ["account", "options", "apps", "manage", "people", "updates"], TABS = ["home", "planner", "usage", "ask", "sec"].concat(SETTINGS), here = "";
  // every page has its own address (#todo, #s/ledger), so reload and the Back button work
  function showTab(name, arg, back) {
    if (/^(calendar|todo|scheduled)$/.test(name)) name = "planner";   // older links
    if (TABS.indexOf(name) < 0) name = "home";
    if (name === "sec" && !(arg && home.section(arg))) { name = "home"; arg = null; }
    var pg = PAGES[name], set = SETTINGS.indexOf(name) >= 0, hash = name === "home" ? "" : name === "sec" ? "#s/" + arg : "#" + name;
    if (!back && here !== hash) history[here === null ? "replaceState" : "pushState"](null, "", location.pathname + hash);
    var left = here; here = hash;
    document.body.classList.toggle("insec", name === "sec");
    if (name !== "sec") home.closeSection();
    if (document.querySelector("dialog[open]")) document.querySelectorAll("dialog[open]").forEach(function (d) { d.close(); });
    document.querySelectorAll("#tabs button[data-tab]").forEach(function (x) { var on = x.dataset.tab === name || (set && x.id === "setBtn"); x.classList.toggle("on", on); if (on) x.setAttribute("aria-current", "page"); else x.removeAttribute("aria-current"); });
    document.querySelectorAll("#setNav button").forEach(function (x) { x.setAttribute("aria-pressed", String(x.dataset.tab === name)); });
    $("setNav").classList.toggle("hidden", !set);
    $("pageHead").classList.toggle("hidden", !pg);
    if (pg) { $("pageTitle").textContent = pg[0]; $("pageSub").textContent = pg[1]; }
    var nm = name === "sec" ? home.sectionName() : pg ? pg[0] : ""; document.title = nm ? nm + " · PageVault" : "PageVault";
    window.scrollTo(0, 0);
    TABS.forEach(function (t) { $("tab-" + t).classList.toggle("hidden", t !== name); });
    if (name === "home" || name === "apps") { loadApps(); loadDashUpdates(); }
    else home.load();
    if (/^#s\//.test(left || "")) setTimeout(function () { home.load(); }, 1700);   // the section you just left may still be sending its latest numbers
    if (name === "ask") home.ask();
    if (name === "usage") home.usage();
    if (name === "manage") loadManage();
    if (name === "people") loadPeople();
    if (name === "updates") loadUpdates();
    if (name === "account") home.settings();
  }
  document.querySelectorAll("#tabs button[data-tab], #setNav button").forEach(function (b) { b.onclick = function () { showTab(b.dataset.tab); }; });
  function route(back) { var m = /^#s\/([^\/]+(?:\/(?:app|settings|lights))?)$/.exec(location.hash); if (m) showTab("sec", m[1], back); else showTab(location.hash.slice(1) || "home", null, back); }
  window.addEventListener("popstate", function () { if (me && !me.must_change) route(true); });
  // links to an app open its section here instead of leaving The Keep
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href^='/a/']"); if (!a || a.target || e.defaultPrevented || e.button || e.ctrlKey || e.metaKey || e.shiftKey || arranging) return;
    e.preventDefault(); showTab("sec", decodeURIComponent(a.getAttribute("href").split("/")[2]));
  });
  function markTheme() { document.querySelectorAll("[data-theme-set]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.themeSet === (prefs.theme || "dark"))); }); }
  $("themeSeg").onclick = function (e) {
    var b = e.target.closest("[data-theme-set]"); if (!b) return;
    prefs.theme = window.PVTheme(b.dataset.themeSet); markTheme(); savePrefs(true);
  };
  $("logout").onclick = function () {
    var b = $("logout");
    if (b.disabled) return;
    b.disabled = true;
    toast("Signing out…");
    api("/api/logout", { method: "POST" })
      .then(function () { location.replace("/login"); })
      .catch(function (e) { b.disabled = false; fail(e); });
  };
  // Back after signing out (or switching people) can show a saved copy of this page: check who's signed in again
  window.addEventListener("pageshow", function (e) { if (e.persisted) location.reload(); });

  // ================= MY APPS (everyone)
  // sort, arrange, favorite and hide are saved per person on the server (prefs), so they follow you to every device
  var prefs = { sort: "category", order: [], fav: [], hidden: [], units: "f", clock: "auto", weather: true };
  var appList = [], arranging = false, showHidden = false, search = "", prefTimer = null;
  var SORT_LBL = { category: "Category", custom: "My order", name: "Name (A–Z)", recent: "Recently opened", most: "Most opened" };
  function savePrefs(now) {
    clearTimeout(prefTimer);
    var go = function () { api("/api/prefs", { method: "POST", json: prefs }).catch(fail); };
    if (now) go(); else prefTimer = setTimeout(go, 400);
  }
  function has(list, id) { return list.indexOf(id) >= 0; }
  function toggleIn(list, id) { var i = list.indexOf(id); if (i >= 0) list.splice(i, 1); else list.push(id); }
  // apps in display order: favorites first, then by the chosen sort
  function sortedApps() {
    var pos = {}; prefs.order.forEach(function (id, i) { pos[id] = i; });
    var cmp = {
      custom: function (a, b) { var pa = a.id in pos ? pos[a.id] : 1e6, pb = b.id in pos ? pos[b.id] : 1e6; return pa - pb || a.title.localeCompare(b.title); },
      name: function (a, b) { return a.title.localeCompare(b.title, undefined, { numeric: true, sensitivity: "base" }); },
      recent: function (a, b) { return (b.last_open || 0) - (a.last_open || 0) || a.title.localeCompare(b.title); },
      most: function (a, b) { return (b.opens || 0) - (a.opens || 0) || (b.last_open || 0) - (a.last_open || 0) || a.title.localeCompare(b.title); }
    }[arranging ? "custom" : prefs.sort === "category" ? "name" : prefs.sort];
    return appList.slice().sort(function (a, b) {
      var fa = has(prefs.fav, a.id) ? 0 : 1, fb = has(prefs.fav, b.id) ? 0 : 1;
      return fa - fb || cmp(a, b);
    });
  }
  function usageLine(a) {
    if (prefs.sort === "recent" && a.last_open) return "Opened " + when(a.last_open);
    if (prefs.sort === "most" && a.opens) return "Opened " + a.opens + " time" + (a.opens === 1 ? "" : "s");
    return "";
  }
  function drawApps() {
    var list = sortedApps(), q = search.trim().toLowerCase();
    var hiddenCount = list.filter(function (a) { return has(prefs.hidden, a.id); }).length;
    var shown = list.filter(function (a) {
      if (has(prefs.hidden, a.id) && !showHidden && !arranging) return false;
      return !q || (a.title + " " + (a.description || "") + " " + home.catOf(a)).toLowerCase().indexOf(q) >= 0;
    });
    $("appBar").classList.toggle("hidden", !appList.length);
    $("appSort").value = arranging ? "custom" : prefs.sort; $("appSort").disabled = arranging;
    $("appArrange").textContent = arranging ? "Done" : "Arrange";
    $("appArrange").classList.toggle("done", arranging);
    $("tiles").classList.toggle("arranging", arranging);
    $("arrangeHint").classList.toggle("hidden", !arranging);
    $("hiddenToggle").classList.toggle("hidden", !hiddenCount || arranging);
    $("hiddenToggle").textContent = showHidden ? "Hide hidden apps" : "Show hidden apps (" + hiddenCount + ")";
    if (!appList.length) {
      $("tiles").innerHTML = '<div class="card empty" style="grid-column:1/-1">' +
        (me.is_admin ? "No apps yet. Go to <b>Settings → Manage apps</b> to upload your first one."
                     : "You don't have any apps yet. Ask your administrator to give you access.") + "</div>";
      return;
    }
    var tile = function (a, i) {
      var fav = has(prefs.fav, a.id), hid = has(prefs.hidden, a.id), u = usageLine(a);
      return '<a class="tile' + (hid ? " is-hidden" : "") + '" href="' + esc(a.url) + '" data-id="' + a.id + '"' + (arranging ? ' draggable="false"' : "") + ">" +
        (fav ? '<span class="favmark" title="Favorite" aria-label="Favorite">★</span>' : "") + appIcon(a, "icon") +
        '<div class="name">' + esc(home.short(a.title)) + "</div>" +
        (a.description ? '<div class="desc">' + esc(a.description) + "</div>" : "") +
        (arranging ? "" : '<div class="tfoot"><span class="used">' + esc(u || (a.last_open ? "Opened " + when(a.last_open) : "Not opened yet")) + "</span>" +
          '<span class="go" aria-hidden="true">Open <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12h14M13 6l6 6-6 6"/></svg></span></div>') +
        (arranging
          ? '<div class="arr" role="group" aria-label="Arrange ' + esc(a.title) + '">' +
            '<button type="button" data-mv="-1" data-id="' + a.id + '" aria-label="Move ' + esc(a.title) + ' earlier"' + (i === 0 ? " disabled" : "") + '>‹</button>' +
            '<span class="grip" data-grip="' + a.id + '" title="Drag to move" aria-hidden="true">⠿</span>' +
            '<button type="button" data-mv="1" data-id="' + a.id + '" aria-label="Move ' + esc(a.title) + ' later"' + (i === shown.length - 1 ? " disabled" : "") + '>›</button>' +
            '<button type="button" data-fav="' + a.id + '" class="' + (fav ? "on" : "") + '" aria-pressed="' + fav + '" title="' + (fav ? "Unpin from top" : "Pin to top") + '">★</button>' +
            '<button type="button" data-hide="' + a.id + '" class="' + (hid ? "on" : "") + '" aria-pressed="' + hid + '" title="' + (hid ? "Show on my launcher" : "Hide from my launcher") + '">' + (hid ? "Show" : "Hide") + "</button></div>"
          : '<button class="more" data-more="' + a.id + '" title="Options" aria-label="Options">⋯</button>') + "</a>";
    };
    $("tiles").innerHTML = shown.length ? (prefs.sort === "category" && !arranging ? home.grouped(shown).map(function (g) {
      return '<h2 class="cath">' + esc(g[0]) + "</h2>" + g[1].map(tile).join("");
    }).join("") : shown.map(tile).join("")) : '<div class="card empty" style="grid-column:1/-1">No apps match “' + esc(search) + "”.</div>";
    drawDash();
  }

  // ---------- Home (home.js) gets its data from here
  var dash = { used: 0, updates: null, upErr: false }, wxData = null;
  var home = window.PVHome({ api: api, esc: esc, size: size, when: when, toast: toast, fail: fail, appIcon: appIcon, savePrefs: savePrefs, showTab: function (t, arg) { showTab(t, arg); },
    weatherSettings: function () { weatherSettings(); }, wxName: function (w) { return (WX[w.code] || [""])[0]; }, hour12: function () { return hour12(); },
    get me() { return me; }, get prefs() { return prefs; }, get apps() { return sortedApps().filter(function (a) { return !has(prefs.hidden, a.id); }); }, get allApps() { return sortedApps(); }, get dash() { return dash; }, get wx() { return wxData; } });
  function drawDash() { if (me) home.draw(); }
  function loadDashUpdates() {
    if (!me || !me.is_admin) return;
    api("/api/admin/updates").then(function (d) {
      var n = (d.report || []).filter(function (r) { return r.status === "update" || r.status === "new"; }).length;
      dash.updates = { n: n, last: d.last_check, alert: !!d.token_alert, connected: !!(d.config && d.config.repo) };
      dash.upErr = false; drawDash();
    }).catch(function () { dash.upErr = true; drawDash(); });
  }
  function greet() {
    var hr = new Date().getHours();
    var part = hr < 5 ? "Good evening" : hr < 12 ? "Good morning" : hr < 17 ? "Good afternoon" : "Good evening";
    var name = me ? me.username.charAt(0).toUpperCase() + me.username.slice(1) : "";
    $("greet").textContent = part + (name ? ", " + name : "");
  }
  // custom order = what's on screen now (so switching from A–Z to My order and arranging keeps your place)
  function freezeOrder() { prefs.order = sortedApps().map(function (a) { return a.id; }); }
  function moveApp(id, delta) {
    freezeOrder();
    var o = prefs.order, i = o.indexOf(id), j = i + delta;
    if (i < 0 || j < 0 || j >= o.length) return;
    // keep favorites and the rest in their own groups
    if (has(prefs.fav, o[i]) !== has(prefs.fav, o[j])) return;
    o.splice(j, 0, o.splice(i, 1)[0]);
    drawApps(); savePrefs();
    var b = document.querySelector('[data-mv="' + delta + '"][data-id="' + id + '"]'); if (b && !b.disabled) b.focus();
  }
  function loadApps() {
    return api("/api/apps").then(function (d) {
      apps = {};
      d.apps.forEach(function (a) { apps[a.id] = a; });
      appList = d.apps;
      if (d.prefs) { prefs = d.prefs; window.PVTheme(prefs.theme); markTheme(); }
      drawApps();
      dash.used = d.storage.used || 0;
      $("storage").textContent = d.storage.quota ? "Your saved data: " + size(d.storage.used) + " of " + size(d.storage.quota) : "";
      home.load();
      drawDash();
      if (d.standalone) { $("standaloneLink").href = d.standalone; $("standaloneLink").textContent = d.standalone.replace(/^https?:\/\//, "").replace(/\?.*$/, ""); }
      $("standalone").classList.toggle("hidden", !d.standalone);
      startClock();
    }).catch(fail);
  }
  $("appSort").onchange = function () {
    if ($("appSort").value === "custom" && !prefs.order.length) { prefs.sort = "custom"; }
    prefs.sort = $("appSort").value; drawApps(); savePrefs(true);
  };
  $("appArrange").onclick = function () {
    arranging = !arranging;
    if (arranging) { freezeOrder(); search = ""; $("appSearch").value = ""; }
    else { prefs.sort = "custom"; savePrefs(true); toast("Saved. Sorting by My order"); }
    drawApps();
  };
  $("appSearch").oninput = function () { search = $("appSearch").value; drawApps(); };
  $("hiddenToggle").onclick = function () { showHidden = !showHidden; drawApps(); };

  // arrange mode: buttons, and drag (mouse and touch) by the grip
  $("tiles").addEventListener("click", function (e) {
    if (!arranging) return;
    var b = e.target.closest("button");
    if (e.target.closest(".tile")) e.preventDefault();
    if (!b) return;
    e.stopPropagation();
    var id;
    if (b.dataset.mv) moveApp(+b.dataset.id, +b.dataset.mv);
    else if ((id = b.dataset.fav)) { freezeOrder(); toggleIn(prefs.fav, +id); drawApps(); savePrefs(); }
    else if ((id = b.dataset.hide)) { toggleIn(prefs.hidden, +id); drawApps(); savePrefs(); }
  }, true);
  var drag = null;
  $("tiles").addEventListener("pointerdown", function (e) {
    var g = e.target.closest("[data-grip]");
    if (!arranging || !g) return;
    e.preventDefault();
    freezeOrder();
    var tile = g.closest(".tile");
    drag = { id: +g.dataset.grip, tile: tile, pid: e.pointerId };
    tile.classList.add("dragging");
    try { g.setPointerCapture(e.pointerId); } catch (x) {}
  });
  $("tiles").addEventListener("pointermove", function (e) {
    if (!drag || e.pointerId !== drag.pid) return;
    e.preventDefault();
    var over = document.elementFromPoint(e.clientX, e.clientY), t = over && over.closest(".tile");
    if (!t || t === drag.tile) return;
    var to = +t.dataset.id, o = prefs.order, i = o.indexOf(drag.id), j = o.indexOf(to);
    if (i < 0 || j < 0 || has(prefs.fav, drag.id) !== has(prefs.fav, to)) return;
    o.splice(j, 0, o.splice(i, 1)[0]);
    var before = j < i;
    t.parentNode.insertBefore(drag.tile, before ? t : t.nextSibling);
  });
  function endDrag() {
    if (!drag) return;
    drag.tile.classList.remove("dragging");
    drag = null; drawApps(); savePrefs();
  }
  $("tiles").addEventListener("pointerup", endDrag);
  $("tiles").addEventListener("pointercancel", endDrag);

  // ---------- date, time and today's weather (bottom of My apps)
  var clockTimer = null, wxTimer = null, wxBusy = "";
  var WX = { 0: ["Clear", "☀️", "🌙"], 1: ["Mostly clear", "🌤️", "🌙"], 2: ["Partly cloudy", "⛅", "☁️"], 3: ["Cloudy", "☁️", "☁️"],
    45: ["Fog", "🌫️"], 48: ["Freezing fog", "🌫️"], 51: ["Light drizzle", "🌦️"], 53: ["Drizzle", "🌦️"], 55: ["Heavy drizzle", "🌧️"],
    56: ["Freezing drizzle", "🌧️"], 57: ["Freezing drizzle", "🌧️"], 61: ["Light rain", "🌦️"], 63: ["Rain", "🌧️"], 65: ["Heavy rain", "🌧️"],
    66: ["Freezing rain", "🌧️"], 67: ["Freezing rain", "🌧️"], 71: ["Light snow", "🌨️"], 73: ["Snow", "🌨️"], 75: ["Heavy snow", "❄️"],
    77: ["Snow grains", "🌨️"], 80: ["Rain showers", "🌦️"], 81: ["Rain showers", "🌧️"], 82: ["Heavy showers", "⛈️"],
    85: ["Snow showers", "🌨️"], 86: ["Heavy snow showers", "❄️"], 95: ["Thunderstorms", "⛈️"], 96: ["Thunderstorms, hail", "⛈️"], 99: ["Thunderstorms, hail", "⛈️"] };
  function hour12() { return prefs.clock === "auto" ? undefined : prefs.clock === "12"; }
  function drawClock() {
    var d = new Date();
    $("today").textContent = d.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" }) + ", " + d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", hour12: hour12() });
    greet();
  }
  function startClock() {
    drawClock();
    if (!clockTimer) clockTimer = setInterval(drawClock, 15000);
    loadWeather();
  }
  function round(n) { return n == null ? "–" : Math.round(n); }
  function loadWeather(force) {
    var box = $("wx");
    if (prefs.weather === false) { box.innerHTML = '<button type="button" class="linkish" data-wxset>Show weather</button>'; wxData = null; drawDash(); return; }
    if (!prefs.loc) { box.innerHTML = '<button type="button" class="linkish" data-wxset>Add weather</button>'; return; }
    if (wxData && !force && wxData.key === prefs.loc.lat + "," + prefs.loc.lon + prefs.units && Date.now() / 1000 - wxData.at < 600) return drawWeather();
    var wxKey = prefs.loc.lat + "," + prefs.loc.lon + prefs.units;
    clearTimeout(wxTimer); wxTimer = setTimeout(function () { loadWeather(true); }, 10 * 60 * 1000);   // keeps going even if one check fails
    if (wxBusy === wxKey) return; wxBusy = wxKey;
    if (!wxData || wxData.key !== wxKey) box.innerHTML = '';
    api("/api/weather?lat=" + prefs.loc.lat + "&lon=" + prefs.loc.lon + "&units=" + prefs.units).then(function (w) {
      if (wxBusy !== wxKey) return; wxBusy = ""; w.key = wxKey; wxData = w; drawWeather();
    }).catch(function () {
      if (wxBusy !== wxKey) return; wxBusy = "";
      if (wxData && wxData.key === wxKey && Date.now() / 1000 - wxData.at < 3600) return;   // under an hour old is better than nothing
      wxData = null; drawDash(); box.innerHTML = '<button type="button" class="linkish" data-wxset>Weather isn’t available right now</button>';
    });
  }
  // phones pause timers in the background, so look again when you come back
  document.addEventListener("visibilitychange", function () { if (!document.hidden && me && !me.must_change && prefs.loc) loadWeather(); });
  function drawWeather() {
    var w = wxData, c = (WX[w.code] || [""])[0];
    $("wx").innerHTML = '<button type="button" class="linkish" data-wxset title="Weather settings">' + round(w.temp) + "°" + (c ? " and " + esc(c.toLowerCase()) : "") + "</button>";
    drawDash();
  }
  $("wx").addEventListener("click", function (e) { if (e.target.closest("[data-wxset]")) weatherSettings(); });
  function weatherSettings() {
    var secure = window.isSecureContext && navigator.geolocation;
    openDialog("Weather and clock",
      '<div><label for="wxQ">City or ZIP code</label><div class="row" style="flex-wrap:nowrap;gap:8px"><input id="wxQ" placeholder="e.g. Denver, CO or 80202" autocomplete="off" value="' + esc(prefs.loc ? prefs.loc.name : "") + '">' +
      '<button type="button" class="btn" id="wxFind">Search</button></div><div class="wxres" id="wxRes"></div>' +
      (secure ? '<button type="button" class="btn small" id="wxGeo" style="margin-top:8px">📍 Use my current location</button>' : '<p class="muted" style="font-size:13px;margin:6px 0 0">Your browser only shares your location over a secure (https) connection, so search for your city instead.</p>') + "</div>" +
      '<div class="grid" style="grid-template-columns:1fr 1fr"><div><label for="wxU">Temperature</label><select id="wxU"><option value="f">°F</option><option value="c">°C</option></select></div>' +
      '<div><label for="wxC">Clock</label><select id="wxC"><option value="auto">Automatic</option><option value="12">12-hour</option><option value="24">24-hour</option></select></div></div>' +
      '<label class="chk"><input type="checkbox" id="wxOn"' + (prefs.weather !== false ? " checked" : "") + "> Show the weather</label>" +
      (wxData && prefs.loc ? '<p style="margin:10px 0 0">' + (wxData.station ? round(wxData.temp) + "° measured at " + esc(wxData.station) + ", " + esc(new Date(wxData.seen * 1000).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit", hour12: hour12() })) : "There’s no recent reading near you, so " + round(wxData.temp) + "° is an estimate") + ".</p>" : "") +
      '<p class="muted" style="font-size:12.5px;margin:8px 0 0">In the US, the temperature now comes from the nearest National Weather Service station. The forecast is from Open-Meteo. Your server looks both up using only your rounded location.</p>',
      "Save", function () {
        prefs.units = $("wxU").value; prefs.clock = $("wxC").value; prefs.weather = $("wxOn").checked;
        if (pick) prefs.loc = pick;
        wxData = null; savePrefs(true); drawClock(); loadWeather(true);
      });
    $("wxU").value = prefs.units; $("wxC").value = prefs.clock;
    var pick = null;
    var choose = function (r) { pick = r; $("wxQ").value = r.name; $("wxRes").innerHTML = '<span class="ok">✓ ' + esc(r.name) + "</span>"; };
    var find = function () {
      var q = $("wxQ").value.trim(); if (!q) return;
      $("wxRes").innerHTML = '<span class="muted">Searching…</span>';
      api("/api/geocode?q=" + encodeURIComponent(q)).then(function (d) {
        if (!d.results.length) { $("wxRes").innerHTML = '<span class="muted">No places found. Try the city name and state.</span>'; return; }
        $("wxRes").innerHTML = d.results.map(function (r, i) { return '<button type="button" class="btn small" data-r="' + i + '">' + esc(r.name) + "</button>"; }).join("");
        $("wxRes").querySelectorAll("[data-r]").forEach(function (b) { b.onclick = function () { choose(d.results[+b.dataset.r]); }; });
        if (d.results.length === 1) choose(d.results[0]);
      }).catch(function (e) { $("wxRes").innerHTML = '<span class="err">' + esc(e.message) + "</span>"; });
    };
    $("wxFind").onclick = find;
    $("wxQ").onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); find(); } };
    if ($("wxGeo")) $("wxGeo").onclick = function () {
      $("wxRes").innerHTML = '<span class="muted">Finding you…</span>';
      navigator.geolocation.getCurrentPosition(function (p) {
        choose({ name: "My location", lat: +p.coords.latitude.toFixed(4), lon: +p.coords.longitude.toFixed(4) });
      }, function () { $("wxRes").innerHTML = '<span class="muted">Location wasn’t shared. Search for your city instead.</span>'; }, { timeout: 10000 });
    };
  }

  $("tiles").addEventListener("click", function (e) {
    if (arranging) return;
    var b = e.target.closest("[data-more]");
    if (!b) return;
    e.preventDefault();
    var a = apps[b.dataset.more];
    openDialog(home.short(a.title),
      '<p class="muted" style="margin-top:-6px">' + (a.data_keys ? "You have " + size(a.data_bytes) + " saved in this app." : "Nothing saved in this app yet.") + "</p>" +
      '<div><label for="catSel">Category</label><select id="catSel">' + home.catNames().map(function (c) { return "<option" + (c === home.catOf(a) ? " selected" : "") + ">" + esc(c) + "</option>"; }).join("") +
      '<option value="+new">New category…</option></select><div class="row hidden" id="catNew" style="margin-top:8px"><input id="catName" maxlength="30" placeholder="Category name" aria-label="Category name" style="flex:1;width:auto;min-width:0"><button type="button" class="btn primary" id="catAdd">Add</button></div></div>' +
      '<div class="sheet">' +
      '<button class="btn" type="button" data-sheet="export">Export my data (backup)</button>' +
      '<button class="btn" type="button" data-sheet="import">Import my data from a backup</button>' +
      '<button class="btn danger" type="button" data-sheet="clear">Erase my data in this app</button></div>', null, null);
    var setCat = function (name) {
      name = name.trim().replace(/\s+/g, " "); if (!name) return $("catName").focus();
      name = home.catNames().filter(function (c) { return c.toLowerCase() === name.toLowerCase(); })[0] || name;
      prefs.cats = prefs.cats || {}; prefs.cats[a.id] = name;
      dlg.close(); savePrefs(true); drawApps(); toast(home.short(a.title) + " is now in " + name);
    };
    $("catSel").onchange = function () { var n = $("catSel").value === "+new"; $("catNew").classList.toggle("hidden", !n); if (n) $("catName").focus(); else setCat($("catSel").value); };
    $("catAdd").onclick = function () { setCat($("catName").value); };
    $("catName").onkeydown = function (e) { if (e.key === "Enter") { e.preventDefault(); setCat($("catName").value); } };
    dlgForm.querySelectorAll("[data-sheet]").forEach(function (btn) {
      btn.onclick = function () {
        dlg.close();
        var act = btn.dataset.sheet;
        if (act !== "export") home.dropFrame(a.id);   // an open copy must not save its old data over the change
        if (act === "export") location.href = "/api/apps/" + a.id + "/data";
        if (act === "import") { importTarget = a; $("importFile").value = ""; $("importFile").click(); }
        if (act === "clear" && confirm("Erase everything you've saved in “" + a.title + "”? This can't be undone.")) {
          api("/api/apps/" + a.id + "/data", { method: "DELETE" }).then(function () { toast("Erased"); loadApps(); }).catch(fail);
        }
      };
    });
  });

  $("importFile").onchange = function () {
    var f = $("importFile").files[0];
    if (!f || !importTarget) return;
    if (!confirm("Replace your saved data in “" + importTarget.title + "” with this backup?")) return;
    f.text().then(function (txt) {
      var obj;
      try { obj = JSON.parse(txt); } catch (e) { throw new Error("That file isn't a valid backup"); }
      return api("/api/apps/" + importTarget.id + "/data", { method: "POST", json: obj });
    }).then(function (r) { toast("Restored " + r.keys + " item(s)"); loadApps(); }).catch(fail);
  };

  // ================= MANAGE APPS (admin)
  $("upVis").innerHTML = visOptions("selected");
  $("upVis").onchange = function () { $("upPeopleWrap").classList.toggle("hidden", $("upVis").value !== "selected"); };

  var drop = $("drop"), fileInput = $("file");
  drop.onclick = function () { fileInput.click(); };
  ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("over"); }); });
  ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("over"); }); });
  drop.addEventListener("drop", function (e) { if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0]); });
  fileInput.onchange = function () { if (fileInput.files[0]) choose(fileInput.files[0]); };

  function choose(f) {
    if (!/\.(html?|zip)$/i.test(f.name)) { toast("Choose an .html or .zip file", true); return; }
    chosen = f;
    $("upName").textContent = f.name + " · " + size(f.size);
    $("upBtn").disabled = false;
    if (!$("upTitle").value) $("upTitle").value = prettyName(f.name);
  }
  var chosenImg = null;
  $("upImgPick").onclick = function (e) { if (e.target !== $("upImg")) $("upImg").click(); };
  $("upImg").onchange = function () {
    var f = $("upImg").files[0];
    if (!f) return;
    if (!IMG_RE.test(f.type)) { toast("Use a PNG, JPG, GIF, WebP or SVG image", true); return; }
    chosenImg = f; previewInto(f, $("upImgPrev"), $("upImgHint"));
  };
  function resetUpImg() {
    chosenImg = null; $("upImg").value = "";
    $("upImgPrev").classList.add("hidden"); $("upImgPrev").removeAttribute("src"); $("upImgHint").classList.remove("hidden");
  }
  function upload(file, params) {
    return api("/api/admin/apps?" + new URLSearchParams(params), {
      method: "POST",
      headers: { "X-Filename": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" },
      body: file
    });
  }
  $("upBtn").onclick = function () {
    if (!chosen) return;
    $("upBtn").disabled = true; $("upBtn").textContent = "Uploading…";
    upload(chosen, {
      title: $("upTitle").value, slug: $("upSlug").value, description: $("upDesc").value,
      visibility: $("upVis").value, access: checked($("upPeople")).join(",")
    }).then(function (p) {
      return chosenImg ? uploadIcon(p.id, chosenImg).then(function () { return p; }) : p;
    }).then(function (p) {
      toast("Uploaded “" + p.title + "”");
      resetUpImg();
      chosen = null; fileInput.value = "";
      ["upTitle", "upSlug", "upDesc"].forEach(function (id) { $(id).value = ""; });
      $("upName").textContent = "";
      loadManage();
    }).catch(fail).then(function () { $("upBtn").textContent = "Upload"; $("upBtn").disabled = !chosen; });
  };

  function whoCan(a) {
    if (a.visibility !== "selected") return VIS[a.visibility];
    var names = people.filter(function (u) { return a.access.indexOf(u.id) >= 0 && !u.is_admin; })
      .map(function (u) { return u.username; });
    return names.length ? names.join(", ") : "Nobody yet (admins only)";
  }

  function loadManage() {
    return api("/api/admin/apps").then(function (d) {
      people = d.users; adminApps = {};
      d.apps.forEach(function (a) { adminApps[a.id] = a; });
      $("upPeople").innerHTML = checklist(members(), [], "username");
      $("appList").innerHTML = d.apps.length ? d.apps.map(function (a) {
        var url = location.origin + a.url;
        return '<div class="page" data-id="' + a.id + '">' +
          '<div class="head">' + appIcon(a, "thumb") + '<div class="title">' + esc(a.title) +
          '<span class="chip ' + a.visibility + '">' + VIS[a.visibility] + "</span></div></div>" +
          '<div class="meta">' + (a.description ? esc(a.description) + "<br>" : "") +
          "Who can use it: <b>" + esc(whoCan(a)) + "</b><br>" + (a.version ? "Version " + esc(a.version) + " · " : "") + "Updated " + when(a.updated) + " · " + a.files +
          (a.files === 1 ? " file" : " files") + " · " + size(a.bytes) + "</div>" +
          '<div class="link"><code>' + esc(url) + '</code><button class="btn small" data-act="copy">Copy</button>' +
          '<a class="btn small" target="_blank" rel="noopener" href="' + esc(a.url) + '">Open</a></div>' +
          '<div class="menu"><button class="btn small" data-act="edit">Edit name, image & access</button>' +
          '<button class="btn small" data-act="replace">Upload new version</button>' +
          '<button class="btn small danger" data-act="delete">Delete</button></div></div>';
      }).join("") : '<div class="empty">No apps yet. Upload one above.</div>';
    }).catch(fail);
  }

  $("appList").addEventListener("click", function (e) {
    var b = e.target.closest("[data-act]");
    if (!b) return;
    var a = adminApps[b.closest(".page").dataset.id];
    var act = b.dataset.act;
    if (act === "copy") {
      var url = location.origin + a.url;
      (navigator.clipboard ? navigator.clipboard.writeText(url) : Promise.reject())
        .then(function () { toast("Link copied"); }, function () { prompt("Copy this link:", url); });
    } else if (act === "replace") {
      replaceTarget = a; $("replaceFile").value = ""; $("replaceFile").click();
    } else if (act === "delete") {
      if (!confirm("Delete “" + a.title + "” and everyone's saved data in it? This can't be undone.")) return;
      api("/api/admin/apps/" + a.id, { method: "DELETE" }).then(function () { toast("Deleted"); loadManage(); }).catch(fail);
    } else if (act === "edit") {
      var newImg = null, dropImg = false;
      openDialog("Edit app",
        '<div><label>Image</label><div class="imgrow"><div class="imgpick" data-pick>' +
          (a.icon ? '<img src="' + esc(a.icon) + '" alt="">' : '<img class="hidden" alt=""><span>+ Image</span>') +
          '</div><div class="row"><button type="button" class="btn small" data-pick>Choose image…</button>' +
          '<button type="button" class="btn small danger' + (a.icon ? "" : " hidden") + '" data-drop>Remove</button></div>' +
          '<input type="file" class="hidden" data-file accept="image/png,image/jpeg,image/gif,image/webp,image/svg+xml"></div>' +
          '<div class="muted" style="margin-top:4px">Square images look best (at least 256×256).</div></div>' +
        '<div><label>Name</label><input name="title" value="' + esc(a.title) + '"></div>' +
        '<div><label>Short description</label><input name="description" maxlength="300" value="' + esc(a.description) + '"></div>' +
        '<div><label>Link name</label><input name="slug" autocapitalize="none" value="' + esc(a.slug) + '"></div>' +
        '<div><label>Who can use it</label><select name="visibility">' + visOptions(a.visibility) + "</select></div>" +
        '<div class="peopleBox"><label>People</label><div class="checks">' + checklist(members(), a.access, "username") + "</div></div>",
        "Save", function (f) {
          var vals = { title: f.title.value, description: f.description.value, slug: f.slug.value,
                       visibility: f.visibility.value, access: checked(f.querySelector(".checks")) };
          // the image goes first: if it fails, nothing else has changed yet and the dialog stays open to try again
          var img = newImg ? uploadIcon(a.id, newImg)
            : dropImg ? api("/api/admin/apps/" + a.id + "/icon", { method: "DELETE" }) : Promise.resolve();
          return img.then(function () {
            newImg = null; dropImg = false;
            return api("/api/admin/apps/" + a.id, { method: "PATCH", json: vals });
          }).then(function () { toast("Saved"); loadManage(); });
        });
      var fileEl = dlgForm.querySelector("[data-file]"), prevImg = dlgForm.querySelector(".imgpick img"),
          hintEl = dlgForm.querySelector(".imgpick span"), dropBtn = dlgForm.querySelector("[data-drop]");
      dlgForm.querySelectorAll("[data-pick]").forEach(function (el) { el.onclick = function () { fileEl.click(); }; });
      fileEl.onchange = function () {
        var f = fileEl.files[0];
        if (!f) return;
        if (!IMG_RE.test(f.type)) { toast("Use a PNG, JPG, GIF, WebP or SVG image", true); return; }
        newImg = f; dropImg = false; previewInto(f, prevImg, hintEl); dropBtn.classList.remove("hidden");
      };
      dropBtn.onclick = function () {
        newImg = null; dropImg = true; fileEl.value = "";
        prevImg.classList.add("hidden"); prevImg.removeAttribute("src");
        if (hintEl) hintEl.classList.remove("hidden");
        else { hintEl = document.createElement("span"); hintEl.textContent = "+ Image"; prevImg.after(hintEl); }
        dropBtn.classList.add("hidden");
      };
      var sel = dlgForm.visibility, box = dlgForm.querySelector(".peopleBox");
      var sync = function () { box.classList.toggle("hidden", sel.value !== "selected"); };
      sel.onchange = sync; sync();
    }
  });

  $("replaceFile").onchange = function () {
    var f = $("replaceFile").files[0];
    if (!f || !replaceTarget) return;
    toast("Uploading new version…");
    upload(f, { replace: replaceTarget.id })
      .then(function () { toast("Updated. Same link, everyone's data kept."); loadManage(); }).catch(fail);
  };

  // ================= PEOPLE (admin)
  function loadPeople() {
    return api("/api/admin/users").then(function (d) {
      allApps = d.apps; userRows = {};
      $("regOpen").checked = d.registration_open;
      var assignable = allApps.filter(function (a) { return a.visibility === "selected"; });
      $("nuApps").innerHTML = checklist(assignable, [], "title");
      $("users").innerHTML = "<tr><th>Person</th><th>Role</th><th>Apps</th><th>Saved data</th><th></th></tr>" +
        d.users.map(function (u) {
          userRows[u.id] = u;
          var n = u.is_admin ? "All" : allApps.filter(function (a) {
            return a.visibility === "users" || a.visibility === "public" || (a.visibility === "selected" && u.apps.indexOf(a.id) >= 0);
          }).length;
          return '<tr data-uid="' + u.id + '"><td><b>' + esc(u.username) + "</b>" + (u.id === me.id ? ' <span class="muted">(you)</span>' : "") +
            "</td><td>" + (u.is_admin ? "Admin" : "Member") + (u.must_change ? '<br><span class="muted">temp password</span>' : "") + "</td><td>" + n + "</td><td>" + size(u.data_bytes) +
            '</td><td><div class="row" style="justify-content:flex-end;flex-wrap:nowrap">' +
            (u.is_admin ? "" : '<button class="btn small" data-uact="apps">Apps</button>') +
            '<button class="btn small" data-uact="role">' + (u.is_admin ? "Make member" : "Make admin") + "</button>" +
            '<button class="btn small" data-uact="pw">Reset password</button>' +
            (u.id === me.id ? "" : '<button class="btn small danger" data-uact="del">Delete</button>') + "</div></td></tr>";
        }).join("");
    }).catch(fail);
  }
  $("regOpen").onchange = function () {
    api("/api/admin/settings", { method: "POST", json: { registration_open: $("regOpen").checked } })
      .then(function () { toast($("regOpen").checked ? "Self sign-up is on" : "Self sign-up is off"); }).catch(fail);
  };
  $("nuAdmin").onchange = function () { $("nuApps").closest("div").classList.toggle("hidden", $("nuAdmin").value === "1"); };
  $("addUser").onsubmit = function (e) {
    e.preventDefault();
    var name = $("nuName").value;
    api("/api/admin/users", { method: "POST", json: {
      username: name, password: $("nuPw").value, is_admin: $("nuAdmin").value === "1", apps: checked($("nuApps"))
    } }).then(function () { toast("Added " + name); $("addUser").reset(); $("nuAdmin").onchange(); loadPeople(); }).catch(fail);
  };
  $("users").addEventListener("click", function (e) {
    var b = e.target.closest("[data-uact]");
    if (!b) return;
    var u = userRows[b.closest("tr").dataset.uid], act = b.dataset.uact;
    if (act === "apps") {
      var assignable = allApps.filter(function (a) { return a.visibility === "selected"; });
      var open = allApps.filter(function (a) { return a.visibility === "users" || a.visibility === "public"; });
      var adminOnly = allApps.filter(function (a) { return a.visibility === "private"; });
      var fixed = function (list, on, why) {
        return list.map(function (a) {
          return '<label class="fixed" title="' + esc(why) + '"><input type="checkbox" disabled' + (on ? " checked" : "") + "> " + esc(a.title) + "</label>";
        }).join("");
      };
      openDialog("Apps for " + u.username,
        '<p class="muted" style="margin-top:0">Tick the apps ' + esc(u.username) + " can open.</p>" +
        '<div class="checks">' + (assignable.length ? checklist(assignable, u.apps, "title") : '<span class="none">No apps are set to “Selected people” yet.</span>') + "</div>" +
        (open.length ? '<label style="margin-top:12px">Open to everyone signed in</label><div class="checks">' + fixed(open, true, "Open to everyone") + "</div>" : "") +
        (adminOnly.length ? '<label style="margin-top:12px">Only admins</label><div class="checks">' + fixed(adminOnly, false, "Only admins") + "</div>" : "") +
        ((open.length || adminOnly.length) ? '<p class="muted">To choose who gets one of the greyed-out apps, go to <b>Settings → Manage apps → Edit name, image &amp; access</b> and set <b>Who can use it</b> to <b>Selected people</b>.</p>' : ""),
        "Save", function (f) {
          return api("/api/admin/users/" + u.id, { method: "PATCH", json: { apps: checked(f.querySelector(".checks")) } })
            .then(function () { toast("Saved"); loadPeople(); });
        });
    } else if (act === "role") {
      api("/api/admin/users/" + u.id, { method: "PATCH", json: { is_admin: !u.is_admin } })
        .then(function () { toast(u.username + " is now " + (u.is_admin ? "a member" : "an admin")); loadPeople(); }).catch(fail);
    } else if (act === "pw") {
      var pw = prompt("New password for " + u.username + " (8+ characters):");
      if (!pw) return;
      api("/api/admin/users/" + u.id + "/password", { method: "POST", json: { password: pw } })
        .then(function () { toast("Password reset. " + (u.id === me.id ? "" : u.username + " will choose a new one at next sign-in.")); }).catch(fail);
    } else if (act === "del" && confirm("Delete " + u.username + " and all of their saved data?")) {
      api("/api/admin/users/" + u.id, { method: "DELETE" }).then(function () { toast("Deleted " + u.username); loadPeople(); }).catch(fail);
    }
  });

  // ================= UPDATES (admin)
  var ghReport = [];
  var STATUS = { current: "Up to date", update: "Update available", "new": "Not installed" };
  function renderReport(report) {
    ghReport = report;
    $("ghList").innerHTML = report.length ? report.map(function (r, i) {
      var vers = r.versions.map(function (v, k) {
        return '<option value="' + v.sha + '">' + esc(v.version) + (k === 0 ? " (latest)" : "") + "</option>";
      }).join("");
      var main = r.status === "update" ? '<button class="btn small primary" data-gh="update">Update now</button>'
               : r.status === "new" ? '<button class="btn small primary" data-gh="add">Add as new app</button>' : "";
      return '<div class="page" data-i="' + i + '"><div class="title">' + esc(r.app ? r.app.title : r.name) +
        '<span class="chip ' + r.status + '">' + STATUS[r.status] + "</span></div>" +
        '<div class="meta">' + (r.app ? "Installed: <b>" + esc(r.app.version) + "</b> · " : "") +
        "Latest in repo: <b>" + esc(r.latest.version) + "</b><br><code>" + esc(r.latest.repo + "/" + r.latest.path) + "</code></div>" +
        '<div class="menu">' + main + (r.app && r.versions.length > 1 ?
          '<select data-gh="ver" style="width:auto;padding:4px 8px;font-size:13px">' + vers + "</select>" +
          '<button class="btn small" data-gh="pick">Install this version</button>' : "") + "</div></div>";
    }).join("") : '<div class="empty">No other apps. Everything you have comes with The Keep.</div>';
  }
  // Sections that come with The Keep update with it, so only the ones that need a press get a row
  function renderSections(list) {
    var have = list.filter(function (s) { return s.app && !s.behind; }), todo = list.filter(function (s) { return !s.app || s.behind; });
    $("secHave").innerHTML = have.length ? "<b>Up to date:</b> " + have.map(function (s) { return '<span title="' + esc(s.app.version) + '">' + esc(s.app.title) + "</span>"; }).join(", ") + "." : "";
    $("secList").innerHTML = todo.map(function (s) {
      var word = s.app ? "Update" : "Add";
      return '<div class="page"><div class="title">' + esc(s.app ? s.app.title : s.name) + '<span class="chip ' + (s.app ? "update" : "new") + '">' + (s.app ? "Update available" : "Not added") +
        '</span></div><div class="menu"><button class="btn small primary" data-sec-add="' + esc(s.key) + '" aria-label="' + word + " " + esc(s.name) + '">' + word + "</button></div></div>";
    }).join("");
  }
  $("secList").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-sec-add]");
    if (!b) return;
    var adding = b.textContent === "Add";
    b.disabled = true; b.textContent = adding ? "Adding…" : "Updating…";
    api("/api/admin/updates/section", { method: "POST", json: { key: b.dataset.secAdd } })
      .then(function () { toast(adding ? "Added. It's in the menu for admins. To share it with others, open Manage apps." : "Updated"); return loadApps(); })
      .catch(fail).then(loadUpdates);
  });
  function ghStatus(d) {
    var parts = [];
    if (d.last_check) parts.push("Last checked " + when(d.last_check));
    if (d.config && d.config.auto) parts.push("automatic updates on");
    $("ghStatus").innerHTML = (d.last_error ? '<div class="err-box">' + esc(d.last_error) + "</div>" : "") + esc(parts.join(" · "));
  }
  function loadUpdates() {
    return api("/api/admin/updates").then(function (d) {
      var c = d.config;
      $("ghRepo").value = c.repo; $("ghBranch").value = c.branch; $("ghFolder").value = c.folder;
      $("ghToken").value = ""; $("ghToken").placeholder = c.has_token ? "Saved ✓ (leave blank to keep)" : "github_pat_…";
      $("ghForget").classList.toggle("hidden", !c.has_token);
      $("ghAuto").checked = c.auto; $("ghInterval").value = String(c.interval);
      if (!$("ghInterval").value) $("ghInterval").value = "60";
      renderSections(d.sections || []); ghStatus(d); renderReport(d.report);
      markUpdatesTab(!!d.token_alert);
      if (d.token_alert || d.last_error || d.report.some(function (r) { return r.status === "update"; })) $("ghMore").open = true;
      var tokInfo = $("ghTokInfo");
      if (!tokInfo) { tokInfo = document.createElement("div"); tokInfo.id = "ghTokInfo"; $("ghToken").parentNode.appendChild(tokInfo); }
      if (d.token_alert) {
        tokInfo.innerHTML = '<div class="err-box" style="margin-top:8px"><b>' + esc(tokenTitle(d.token_alert)) + '.</b> <a href="#" data-tokhelp>How to renew it</a></div>';
        tokInfo.querySelector("[data-tokhelp]").onclick = function (e) { e.preventDefault(); var a = Object.assign({}, d.token_alert, { snoozable: false }); showTokenAlert(a); };
      } else {
        tokInfo.innerHTML = d.token_expires ? '<div class="muted" style="margin-top:4px">Token expires ' +
          new Date(d.token_expires * 1000).toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" }) +
          ". You'll get a reminder a week before.</div>" : "";
      }
      $("ghLog").innerHTML = d.log.length ? "<table><tr><th>When</th><th>App</th><th>Version</th><th>How</th></tr>" +
        d.log.map(function (l) {
          return "<tr><td>" + when(l.ts) + "</td><td>" + esc(l.title) + "</td><td>" + esc(l.version) + "</td><td>" +
            ({ auto: "Automatic", manual: "By you", "new": "Added" }[l.how] || esc(l.how)) + "</td></tr>";
        }).join("") + "</table>" : '<div class="muted">No updates installed yet.</div>';
    }).catch(fail);
  }
  $("ghForm").onsubmit = function (e) {
    e.preventDefault();
    api("/api/admin/updates/config", { method: "POST", json: {
      repo: $("ghRepo").value, branch: $("ghBranch").value, folder: $("ghFolder").value,
      token: $("ghToken").value, auto: $("ghAuto").checked, interval: $("ghInterval").value
    } }).then(function () { toast("Saved. Checking your repo…"); return checkNow(); }).catch(fail);
  };
  $("ghForget").onclick = function () {
    if (!confirm("Remove the saved GitHub token? Update checks will stop until you add a new one.")) return;
    api("/api/admin/updates/config", { method: "POST", json: {
      repo: $("ghRepo").value, branch: $("ghBranch").value, folder: $("ghFolder").value,
      auto: $("ghAuto").checked, interval: $("ghInterval").value, clear_token: true
    } }).then(function () { toast("Token removed"); loadUpdates(); }).catch(fail);
  };
  function checkNow() {
    $("ghCheck").disabled = true; $("ghCheck").textContent = "Checking…";
    return api("/api/admin/updates/check", { method: "POST" })
      .then(function () { toast("Checked"); }).catch(fail)
      .then(function () { $("ghCheck").disabled = false; $("ghCheck").textContent = "Check now"; return loadUpdates(); });
  }
  $("ghCheck").onclick = checkNow;
  $("ghList").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-gh]");
    if (!b) return;
    var r = ghReport[b.closest(".page").dataset.i], sha = r.latest.sha, msg;
    if (b.dataset.gh === "pick") {
      sha = b.closest(".menu").querySelector("select").value;
      var v = r.versions.filter(function (x) { return x.sha === sha; })[0];
      if (!confirm("Install version " + v.version + " of " + (r.app ? r.app.title : r.name) + "? Everyone's saved data is kept.")) return;
      msg = "Installed " + v.version;
    } else if (b.dataset.gh === "add") {
      msg = "Added “" + r.name + "”. It's hidden until you choose who can use it in Manage apps.";
    } else {
      msg = "Updated to " + r.latest.version;
    }
    b.disabled = true; b.textContent = "Installing…";
    api("/api/admin/updates/install", { method: "POST", json: { key: r.key, sha: sha, app_id: r.app ? r.app.id : null } })
      .then(function () { toast(msg); loadUpdates(); }).catch(function (err) { fail(err); loadUpdates(); });
  });

  // ================= GitHub token reminder (admins)
  function tokenTitle(a) {
    if (a.state === "expiring") return a.days_left > 0 ? "Your GitHub token expires in " + a.days_left + " day" + (a.days_left === 1 ? "" : "s") : "Your GitHub token expires today";
    if (a.state === "expired") return "Your GitHub token has expired";
    return "GitHub stopped accepting your token";
  }
  function tokenStepsHtml(a) {
    var date = a.expires ? new Date(a.expires * 1000).toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" }) : "";
    var lead = a.state === "expiring"
      ? "On " + esc(date) + " PageVault will stop finding app updates until you give it a new token. Your apps and everyone's data aren't affected."
      : a.state === "expired"
        ? "It expired on " + esc(date) + ", so PageVault can't check GitHub for app updates. Your apps and everyone's data are fine."
        : "GitHub turned the saved token down. It may have been deleted or regenerated. Until you add a new one, PageVault can't check for app updates. Your apps and data are fine.";
    return '<p style="margin-top:-4px">' + lead + "</p>" +
      '<ol style="padding-left:20px;margin:10px 0;line-height:1.55">' +
      "<li>Open GitHub's token page (button below). If you get lost: your profile picture → <b>Settings</b> → <b>Developer settings</b> → <b>Personal access tokens</b> → <b>Fine-grained tokens</b>.</li>" +
      "<li>Click the token you made for this app, then <b>Regenerate token</b>. Pick a new expiration and confirm. It keeps the same repos and permissions.</li>" +
      "<li><b>Copy the new token</b>. GitHub only shows it once.</li>" +
      "<li>Back here, go to <b>Settings → Updates</b>, paste it into <b>Access token</b> and click <b>Save</b>.</li></ol>" +
      '<div class="row" style="margin-top:6px">' +
      '<a class="btn primary" style="text-decoration:none" target="_blank" rel="noopener" href="' + esc(a.github_url) + '">Open GitHub token page ↗</a>' +
      '<button type="button" class="btn" data-tok="paste">Paste new token</button>' +
      (a.snoozable === false ? "" : '<button type="button" class="btn" data-tok="later">Remind me tomorrow</button>') + "</div>";
  }
  function showTokenAlert(a) {
    openDialog(tokenTitle(a), tokenStepsHtml(a), null, null);
    dlgForm.querySelectorAll("[data-tok]").forEach(function (b) {
      b.onclick = function () {
        dlg.close();
        if (b.dataset.tok === "later") api("/api/admin/updates/snooze", { method: "POST" }).then(function () { toast("I'll remind you tomorrow"); }).catch(fail);
        else { showTab("updates"); setTimeout(function () { $("ghMore").open = true; $("ghToken").focus(); $("ghToken").scrollIntoView({ block: "center" }); }, 300); }
      };
    });
  }
  function markUpdatesTab(on) {
    var b = document.querySelector('#setNav button[data-tab="updates"]');
    $("setBtn").classList.toggle("alert", !!on);
    if (b) { b.classList.toggle("alert", !!on); b.title = on ? "Your GitHub token needs attention" : ""; }
  }

  // ================= ACCOUNT
  $("exportAll").onclick = function () {
    var b = this;
    b.disabled = true; b.textContent = "Preparing…";
    location.href = "/api/export";
    setTimeout(function () { b.disabled = false; b.textContent = "Download everything"; }, 8000);
  };
  $("pwForm").onsubmit = function (e) {
    e.preventDefault();
    api("/api/account/password", { method: "POST", json: { current: $("pwCur").value, new: $("pwNew").value } })
      .then(function () { toast("Password updated"); $("pwForm").reset(); }).catch(fail);
  };

  // ================= boot
  // logo intro: let it play at least 1.8 s, then fade into the dashboard once it's ready
  var splashDone = false;
  function hideSplash() {
    var sp = $("splash");
    if (splashDone || !sp) return;
    splashDone = true;
    var left = Math.max(0, 1800 - (Date.now() - (window.__pvSplashStart || 0)));
    if (document.documentElement.classList.contains("nosplash")) left = 0;
    setTimeout(function () {
      sp.classList.add("out");
      setTimeout(function () { sp.remove(); }, 720);
    }, left);
  }
  setTimeout(hideSplash, 4000);
  api("/api/me").then(function (d) {
    if (!d.user) { location.href = "/login"; return; }
    try { sessionStorage.setItem("pv-splash", "1"); } catch (e) {}
    me = d.user;
    $("who").textContent = me.username;
    $("role").textContent = me.is_admin ? "Administrator" : "Member";
    $("avatar").textContent = (me.username[0] || "?").toUpperCase();
    $("avatar").style.background = "linear-gradient(135deg,hsl(" + hue(me.username) + ",70%,55%),hsl(" + ((hue(me.username) + 40) % 360) + ",70%,45%))";
    if (d.version) { $("ver").textContent = "Version " + d.version; $("footBrand").textContent = "PageVault " + d.version + " · self-hosted · your data stays on your server";  }
    greet();
    if (me.must_change) {
      document.body.classList.add("forcepw");
      $("tab-home").classList.add("hidden");
      $("forcePw").classList.remove("hidden");
      hideSplash();
      $("forceForm").onsubmit = function (e) {
        e.preventDefault();
        $("fpErr").textContent = "";
        if ($("fpNew").value !== $("fpConfirm").value) { $("fpErr").textContent = "Passwords don't match."; return; }
        api("/api/account/password", { method: "POST", json: { new: $("fpNew").value } })
          .then(function () { location.reload(); })
          .catch(function (err) { $("fpErr").textContent = err.message; });
      };
      return;
    }
    document.querySelectorAll(".admin-only").forEach(function (el) { el.classList.toggle("hidden", !me.is_admin); });
    if (me.is_admin) { api("/api/admin/apps").then(function (r) { people = r.users; drawDash(); }).catch(function () {}); loadDashUpdates(); }
    if (me.is_admin && d.token_alert) { markUpdatesTab(true); setTimeout(function () { showTokenAlert(d.token_alert); }, 400); }
    loadApps().then(function () { here = null; if (location.hash.length > 1) route(); here = here || ""; hideSplash(); }, hideSplash);
  }).catch(function (e) { hideSplash(); fail(e); });
})();
