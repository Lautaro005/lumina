// Lumina website: Spanish or English, install tabs with OS detection, copy buttons, theme toggle,
// the wall of languages and the page of notes that fills itself in while you scroll.
(function () {
  var root = document.documentElement;
  var all = function (sel, in_) { return Array.prototype.slice.call((in_ || document).querySelectorAll(sel)); };
  function load(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }
  function save(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* storage blocked */ } }

  // ---- theme ----
  var theme = load("lumina-theme");
  if (theme) root.dataset.theme = theme;
  document.addEventListener("click", function (e) {
    if (!e.target.closest("[data-theme-toggle]")) return;
    var dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    root.dataset.theme = dark ? "light" : "dark";
    save("lumina-theme", root.dataset.theme);
  });

  // ---- a code box or a table wider than the screen can be scrolled with the keyboard ----
  function reach() {
    all(".cmd code, .prose pre, .prose table").forEach(function (el) {
      if (el.scrollWidth > el.clientWidth + 1) el.tabIndex = 0; else el.removeAttribute("tabindex");
    });
  }
  addEventListener("resize", reach);
  document.fonts.ready.then(reach);

  // ---- language (home page only: it is the one that loads es.js) ----
  var ES = window.LUMINA_ES;
  var EN = {};
  var lang = "en";
  var meta = document.querySelector('meta[name="description"]');
  if (ES) {
    all("[data-t]").forEach(function (el) { EN[el.dataset.t] = el.innerHTML; });
    all("[data-t-label]").forEach(function (el) { EN[el.dataset.tLabel] = el.getAttribute("aria-label"); });
    all("[data-t-alt]").forEach(function (el) { EN[el.dataset.tAlt] = el.alt; });
    all("[data-src-es]").forEach(function (el) { el.dataset.srcEn = el.getAttribute("src"); });
    EN["meta.title"] = document.title;
    EN["meta.desc"] = meta.content;
    lang = load("lumina-lang") || (/^es/i.test(navigator.language || "") ? "es" : "en");
  }
  function t(key, fallback) { return (lang === "es" && ES && ES[key]) || EN[key] || fallback || ""; }

  function setLang(next) {
    lang = next;
    root.lang = lang;
    all("[data-t]").forEach(function (el) { el.innerHTML = t(el.dataset.t); });
    all("[data-t-label]").forEach(function (el) { el.setAttribute("aria-label", t(el.dataset.tLabel)); });
    all("[data-t-alt]").forEach(function (el) { el.alt = t(el.dataset.tAlt); });
    all("[data-src-es]").forEach(function (el) { el.src = lang === "es" ? el.dataset.srcEs : el.dataset.srcEn; });
    document.title = t("meta.title");
    meta.content = t("meta.desc");
    all("[data-lang-toggle]").forEach(function (b) {
      b.textContent = lang === "es" ? "EN" : "ES";
      b.lang = lang === "es" ? "en" : "es";
      b.setAttribute("aria-label", lang === "es" ? "EN, view in English" : "ES, ver en español");
    });
    all(".chip").forEach(function (c) { c.textContent = c.textContent.replace(/^\S+/, lang === "es" ? "Versión" : "Version"); });
    all("[data-install]").forEach(function (g) { setTab(g, g.dataset.os || (isWin ? "win" : "unix")); });
    drawLanguages();
  }

  // ---- install ----
  var CMDS = {
    unix: "curl -fsSL https://lautaro005.github.io/lumina/install.sh | sh",
    win: "irm https://lautaro005.github.io/lumina/install.ps1 | iex",
  };
  var isWin = /Win/i.test(navigator.platform || "") || /Windows/i.test(navigator.userAgent);
  EN["after.unix"] = "Paste it in <b>Terminal</b>. Then type <code>lumina</code> to open it, or <code>lumina app</code> for the desktop app.";
  EN["after.win"] = "Paste it in <b>PowerShell</b>. Then type <code>lumina</code> to open it, or <code>lumina app</code> for the desktop app.";

  function setTab(group, os) {
    group.dataset.os = os;
    all("[role=tab]", group).forEach(function (b) {
      b.setAttribute("aria-selected", String(b.dataset.os === os));
      b.tabIndex = b.dataset.os === os ? 0 : -1;
    });
    group.querySelector("[data-cmd]").textContent = CMDS[os];
    var hint = group.querySelector("[data-after]");
    if (hint) hint.innerHTML = t("after." + os);
  }
  all("[data-install]").forEach(function (group) {
    setTab(group, isWin ? "win" : "unix");
    all("[role=tab]", group).forEach(function (b) {
      b.addEventListener("click", function () { setTab(group, b.dataset.os); });
      b.addEventListener("keydown", function (e) {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        setTab(group, group.dataset.os === "unix" ? "win" : "unix");
        group.querySelector('[role=tab][data-os="' + group.dataset.os + '"]').focus();
      });
    });
    var btn = group.querySelector(".copy");
    btn.addEventListener("click", function () { copy(btn, CMDS[group.dataset.os]); });
  });
  all("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () { copy(btn, document.getElementById(btn.dataset.copy).textContent); });
  });
  EN.copied = "Copied";
  EN.select = "Copy by hand";
  function copy(btn, text) {
    var label = btn.querySelector("span");
    (navigator.clipboard ? navigator.clipboard.writeText(text) : Promise.reject()).then(function () {
      label.textContent = t("copied");
    }, function () {
      label.textContent = t("select");
    }).then(function () {
      clearTimeout(btn.back);
      btn.back = setTimeout(function () { label.textContent = t("copy", "Copy"); }, 1600);
    });
  }

  // ---- the wall of languages: the same rule as Settings, Transcription, Automatic in the app ----
  var EU25 = "bg hr cs da nl en et fi fr de el hu it lv lt mt pl pt ro ru sk sl es sv uk".split(" ");
  var REST = ("af am ar as az ba be bn bo br bs ca cy eu fa fo gl gu ha haw he hi ht hy id is ja jw ka kk km kn ko la lb ln lo mg mi mk " +
    "ml mn mr ms my ne nn no oc pa ps sa sd si sn so sq sr su sw ta te tg th tk tl tr tt ur uz vi yi yo zh yue").split(" ");
  // names that browsers do not always know
  var GAPS = { ba: ["Bashkir", "Baskir"], bo: ["Tibetan", "Tibetano"], jw: ["Javanese", "Javanés"], haw: ["Hawaiian", "Hawaiano"], nn: ["Nynorsk", "Nynorsk"] };
  var FIRST = "es en pt fr de it".split(" ");
  var wall = document.querySelector("[data-langs]");
  var picked = "auto";
  var open = false;
  Object.assign(EN, {
    "lang.auto": "Automatic", "lang.more": "and {n} more",
    "lang.parakeet": "Listens for 25 European languages and works out which one it is.",
    "lang.canary": "{l}: Canary follows the language you chose instead of guessing it.",
    "lang.whisper": "{l}: Whisper takes care of the languages the other two do not speak.",
  });
  function drawLanguages() {
    if (!wall || !window.Intl || !Intl.DisplayNames) return;
    var names = new Intl.DisplayNames([lang], { type: "language" });
    var name = function (code) {
      if (code === "auto") return t("lang.auto");
      if (GAPS[code]) return GAPS[code][lang === "es" ? 1 : 0];
      var n = names.of(code);
      return n.charAt(0).toUpperCase() + n.slice(1);
    };
    var byName = function (a, b) { return name(a).localeCompare(name(b), lang); };
    var eu = EU25.filter(function (c) { return FIRST.indexOf(c) < 0; }).sort(byName);
    var codes = ["auto"].concat(FIRST, eu, REST.slice().sort(byName));
    var short = matchMedia("(max-width: 640px)").matches && !open;
    var shown = short ? codes.slice(0, 20) : codes;
    if (short && shown.indexOf(picked) < 0) shown.push(picked);
    wall.innerHTML = "";
    shown.forEach(function (code) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = name(code);
      b.dataset.code = code;
      b.setAttribute("aria-pressed", String(code === picked));
      wall.appendChild(b);
    });
    if (short) {
      var more = document.createElement("button");
      more.type = "button";
      more.className = "more";
      more.textContent = t("lang.more").replace("{n}", codes.length - shown.length);
      wall.appendChild(more);
    }
    say(name(picked));
  }
  function say(label) {
    var model = picked === "auto" ? "Parakeet" : EU25.indexOf(picked) >= 0 ? "Canary" : "Whisper";
    document.querySelector("[data-lang-model]").textContent = model;
    document.querySelector("[data-lang-why]").textContent = t("lang." + model.toLowerCase()).replace("{l}", label);
  }
  if (wall) wall.addEventListener("click", function (e) {
    var b = e.target.closest("button");
    if (!b) return;
    if (b.classList.contains("more")) {
      open = true;
      drawLanguages();
      wall.children[20].focus();
      return;
    }
    picked = b.dataset.code;
    all("button", wall).forEach(function (x) { if (x.dataset.code) x.setAttribute("aria-pressed", String(x === b)); });
    say(b.textContent);
  });

  document.addEventListener("click", function (e) {
    if (!e.target.closest("[data-lang-toggle]")) return;
    setLang(lang === "es" ? "en" : "es");
    save("lumina-lang", lang);
  });
  if (lang === "es") setLang("es"); else drawLanguages();

  // ---- the page of notes: each line goes from what was said to what Lumina wrote ----
  var story = document.querySelector("[data-story]");
  if (!story) return;
  var turns = all("[data-turn]", story);
  if (!window.IntersectionObserver || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    turns.forEach(function (x) { x.classList.add("on"); });
    return;
  }
  var sheet = story.querySelector(".sheet");
  var steps = all(".story-run i", story);
  var pinned = matchMedia("(min-width: 900px) and (min-height: 700px)");
  var io;
  function watch() {
    if (io) io.disconnect();
    if (pinned.matches) {
      sheet.style.setProperty("--sheet-h", sheet.offsetHeight + "px");
      // the page is pinned: three invisible marks below it say when each line is written (and unwritten on the way up)
      io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          turns[steps.indexOf(en.target) + 1].classList.toggle("on", en.isIntersecting);
        });
      }, { rootMargin: "100000px 0px 0px 0px" }); // a mark that already went past the top still counts
      steps.forEach(function (s) { io.observe(s); });
    } else {
      // small windows: each line is written when it reaches the middle of the screen, and stays written
      io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) { if (en.isIntersecting || en.boundingClientRect.top < 0) { en.target.classList.add("on"); io.unobserve(en.target); } });
      }, { rootMargin: "0px 0px -35% 0px" });
      turns.forEach(function (x) { io.observe(x); });
    }
  }
  pinned.addEventListener("change", watch);
  document.fonts.ready.then(watch);
})();
