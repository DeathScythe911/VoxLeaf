"use strict";
const $ = (s) => document.querySelector(s),
  main = $("main"),
  nav = $("nav"),
  controls = $("#controls"),
  sheet = $("#sheet"),
  veil = $("#veil");
const icons = {
  Library: "M4 4v16M9 4v16M14 4l5 16",
  Discover: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M16 8l-3 5-5 3 3-5z",
  Studio: "M3 10v4M8 5v14M13 2v20M18 6v12M22 10v4",
  Themes: "M20 14a9 9 0 0 1-10-10 9 9 0 1 0 10 10Z",
  Play: "M7 4l12 8-12 8z",
  Pause: "M8 5v14M16 5v14",
  Bookmark: "M6 3h12v18l-6-5-6 5z",
  Previous: "M6 5v14M18 5L8 12l10 7z",
  Next: "M18 5v14M6 5l10 7-10 7z",
  Fullscreen: "M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6",
  Back: "M19 12H4m7-7-7 7 7 7",
  Search: "M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0m-2 6 6 6",
  Mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v4",
};
function icon(n) {
  return (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    icons[n] +
    '"/></svg>'
  );
}
function el(parent, tag, text, cl = "") {
  let e = document.createElement(tag);
  e.className = cl;
  e.textContent = text;
  parent.appendChild(e);
  return e;
}
function btn(parent, label, fn, cl = "", svg = "") {
  let e = el(parent, "button", label, cl);
  if (svg) {
    e.insertAdjacentHTML("afterbegin", icon(svg));
    e.setAttribute("aria-label", svg);
  }
  e.onclick = fn;
  return e;
}
function field(parent, hint, fn) {
  let e = el(parent, "input", "");
  e.placeholder = hint;
  e.oninput = () => fn(e.value);
  return e;
}
const get = (k, f) => JSON.parse(Phone.get(k) || JSON.stringify(f)),
  save = (k, v) => Phone.set(k, JSON.stringify(v));
let discordPaused = false;
let page = "Library",
  book = null,
  opts = {},
  chapters = [],
  parts = [],
  p = 0,
  ms = 0,
  on = false,
  full = false,
  here = -1,
  drag = false,
  timeout,
  voiceList = [],
  models = [],
  cfg = get("config", { size: 21, rate: 1, voice: "", mode: "Dark" }),
  query = "Pride and Prejudice";
function act(cmd, n = 0, s = "") {
  Phone.action(cmd, book ? book.id : "", n, String(s));
}
function toast(text) {
  let a = $("#notice");
  a.textContent = text;
  a.hidden = false;
  clearTimeout(timeout);
  timeout = setTimeout(() => (a.hidden = true), 3300);
}
function closeSheet() {
  veil.hidden = true;
  sheet.textContent = "";
}
function modal(name) {
  veil.hidden = false;
  sheet.innerHTML =
    '<div class="line"><h2></h2><button class="plain">✕</button></div>';
  sheet.querySelector("h2").textContent = name;
  sheet.querySelector("button").onclick = closeSheet;
  sheet.scrollTop = 0;
}
function ask(title, body, yes, fn) {
  modal(title);
  el(sheet, "p", body);
  btn(
    sheet,
    yes,
    () => {
      closeSheet();
      fn();
    },
    "wide primary",
  );
  btn(sheet, "Cancel", closeSheet, "wide");
}
veil.onclick = (e) => {
  if (e.target === veil) closeSheet();
};
$("#add").onclick = () => act("import");
function back() {
  if (!veil.hidden) closeSheet();
  else if (full) immersion();
  else if (page === "Reader") go("Library");
  else if (page !== "Library") go("Library");
  else return false;
  return true;
}
function go(name) {
  closeSheet();
  if (full) immersion();
  page = name;
  document.body.className = name === "Reader" ? "reader" : "";
  main.textContent = "";
  nav.textContent = "";
  controls.hidden = name !== "Reader";
  window.scrollTo(0, 0);
  if (name === "Reader") return reader();
  for (let tab of ["Library", "Discover", "Studio", "Themes"])
    btn(nav, tab, () => go(tab), tab === name ? "chosen" : "", tab);
  el(
    main,
    "small",
    {
      Library: "My space",
      Discover: "Explore",
      Studio: "Listening studio",
      Themes: "Appearance",
    }[name],
  );
  el(
    main,
    "h1",
    {
      Library: "Your bookshelf",
      Discover: "Discover books",
      Studio: "Make it yours.",
      Themes: "Reading themes",
    }[name],
  );
  ({
    Library: library,
    Discover: discover,
    Studio: () => studio(main),
    Themes: themes,
  })[name]();
}
function openBook(b) {
  if (book && book.id !== b.id && on) act("pause");
  book = b;
  opts = get(b.id, { marks: [] });
  save("last", b.id);
  act("open");
}
function library() {
  let all = JSON.parse(Phone.books()).sort((a, b) => b.date - a.date),
    last = all.find((b) => b.id === get("last", "")) || all[0];
  let hero = el(main, "div", "", "hero");
  el(hero, "small", last ? "Pick up where you left off" : "Your first book");
  el(hero, "h2", last ? last.title : "Turn a page into a voice.");
  el(
    hero,
    "p",
    last
      ? last.author || last.count + " chapters"
      : "Read on your phone or listen offline. Add an EPUB, DOCX, text PDF, TXT or Markdown file.",
    "muted",
  );
  btn(
    hero,
    last ? "Continue reading" : "Import a book",
    () => (last ? openBook(last) : act("import")),
    "primary",
    last ? "Play" : "",
  );
  if (!last) {
    btn(main, "Explore free books", () => go("Discover"), "wide", "Discover");
    btn(main, "Transfer from desktop", () => act("pair"), "wide");
    return;
  }
  if (on && book)
    btn(
      hero,
      "Pause audio",
      () => {
        act("pause");
        on = false;
        go("Library");
      },
      "wide",
    );
  let row = el(main, "div", "", "line");
  el(row, "h2", "All books · " + all.length);
  btn(
    row,
    "Sort",
    () => {
      all.sort((a, b) => a.title.localeCompare(b.title));
      draw(search.value);
    },
    "plain",
  );
  let search = field(main, "Search title or author", (v) => draw(v)),
    grid = el(main, "div", "", "grid");
  function draw(v) {
    grid.textContent = "";
    for (let b of all.filter((x) =>
      (x.title + " " + x.author).toLowerCase().includes(v.toLowerCase()),
    )) {
      let card = btn(grid, "", () => openBook(b), "cover");
      if (b.art) {
        let img = el(card, "img", "");
        img.src = b.id;
        img.alt = b.title;
      } else {
        let f = el(card, "div", "", "fake");
        f.style.setProperty(
          "--h",
          "hsl(" + (parseInt(b.id.slice(0, 4), 16) % 360) + ",38%,28%)",
        );
        el(f, "span", b.title);
        el(f, "i", b.author.slice(0, 45));
      }
      el(card, "div", b.title, "cut");
      el(card, "div", b.author || b.count + " chapters", "muted cut");
    }
    if (!grid.children.length) el(grid, "p", "No matching books.");
  }
  draw("");
}
function discover() {
  let f = field(main, "Book or author", (v) => (query = v));
  f.value = query;
  function search() {
    if (!query.trim()) return;
    $("#hits").textContent = "Searching…";
    act("catalog", 0, query);
  }
  f.onkeydown = (e) => {
    if (e.key === "Enter") search();
  };
  let row = el(main, "div", "", "bar");
  btn(row, "Search", search, "primary", "Search");
  btn(row, "Open Library ↗", () => act("source", 0, query));
  el(
    main,
    "p",
    "Search Project Gutenberg offline. Downloads need internet. Check local copyright before importing.",
    "muted",
  );
  let online = get("covers", false);
  btn(
    main,
    online ? "Online covers · On" : "Online covers · Off",
    () => {
      save("covers", !online);
      go("Discover");
    },
    "wide",
  );
  el(main, "p", "Online covers send visible book IDs to Gutenberg.", "muted");
  el(main, "div", "").id = "hits";
  search();
}
function refreshVoices() {
  models = JSON.parse(Phone.models());
  voiceList = [];
  if (models[0])
    for (let i = 0; i < 11; i++)
      voiceList.push(["k:" + i, "Kokoro · English " + (i + 1)]);
  for (let v of JSON.parse(Phone.voices())) voiceList.push(["a:" + v, v]);
  if (!cfg.voice && voiceList.length)
    cfg.voice = (voiceList.find(
      (v) => v[0].startsWith("k:") || /^a:en/i.test(v[0]),
    ) || voiceList[0])[0];
}
function studio(parent) {
  refreshVoices();
  let c = el(parent, "div", "", "card");
  el(c, "small", "Narrator");
  let filter = field(c, "Search voices", draw),
    select = el(c, "select", "");
  function draw() {
    select.textContent = "";
    for (let [v, label] of voiceList)
      if (label.toLowerCase().includes(filter.value.toLowerCase())) {
        let opt = el(select, "option", label);
        opt.value = v;
        opt.selected = v === cfg.voice;
      }
    if (!select.children.length)
      el(select, "option", "No matching voices").value = "";
    else if (select.value !== cfg.voice) {
      let ph = new Option("Choose a voice", "", true, true);
      select.insertBefore(ph, select.firstChild);
      select.value = "";
    }
  }
  draw();
  select.onchange = () => {
    if (select.value) {
      cfg.voice = select.value;
      update(true);
    }
  };
  let label = el(c, "label", "Reading speed · " + cfg.rate + "×"),
    rate = el(c, "input", "");
  rate.type = "range";
  rate.min = 0.6;
  rate.max = 2;
  rate.step = 0.05;
  rate.value = cfg.rate;
  rate.oninput = () => {
    label.textContent = "Reading speed · " + rate.value + "×";
  };
  rate.onchange = () => {
    cfg.rate = Number(rate.value);
    update();
  };
  if (book && page === "Reader") {
    let row = el(c, "div", "", "bar");
    for (let [label, whole] of [
      ["Prepare chapter", false],
      ["Entire book", true],
    ])
      btn(row, label, () => {
        if (!cfg.voice) return toast("Choose a voice first");
        let start = whole ? 0 : chapters[here].start,
          end = whole ? parts.length : start + chapters[here].parts.length;
        act("prepare", start, JSON.stringify({ voice: cfg.voice, end }));
        toast("Preparing audio. Keep VoxLeaf open.");
      });
    el(c, "div", "", "muted").id = "prep";
    el(
      c,
      "p",
      "Keep VoxLeaf open during preparation. Finished passages are reused. Up to 1.5 GB per book.",
      "muted",
    );
    btn(c, "Cancel preparation", () => act("cancel"), "wide");
    el(c, "label", "Sleep timer");
    let sl = el(c, "select", "");
    for (let n of [0, 5, 15, 30, 45, 60])
      el(sl, "option", n ? n + " minutes" : "Off").value = n;
    sl.onchange = () => act("sleep", +sl.value);
    btn(
      c,
      "Clear prepared audio",
      () =>
        ask(
          "Clear audio?",
          "Your text and bookmarks will stay on this phone.",
          "Clear",
          () => act("clear"),
        ),
      "wide",
    );
    btn(
      c,
      "Delete book",
      () =>
        ask(
          "Delete this book?",
          "This removes its text, audio, progress and bookmarks from VoxLeaf.",
          "Delete",
          () => act("delete"),
        ),
      "wide",
    );
  }
  discordSettings(parent);
  let ai = el(parent, "div", "", "card");
  el(ai, "small", "On-device AI");
  el(
    ai,
    "p",
    "Download once over Wi-Fi. Narration and commands run locally.",
    "muted",
  );
  ["Kokoro · 305 MiB", "Whisper · 113 MiB"].forEach((name, i) => {
    if (models[i]) el(ai, "p", "✓ " + name.split(" ·")[0] + " installed");
    else btn(ai, "Install " + name, () => act("install", i), "wide");
  });
  el(ai, "div", "", "muted").id = "download";
  if (page !== "Reader") {
    btn(parent, "Desktop transfers", () => act("pair"), "wide");
    el(parent, "p", "VoxLeaf Pocket 2.0 beta · Android", "muted");
  }
}
function update(change = false) {
  save("config", cfg);
  if (book && page === "Reader") {
    opts.voice = cfg.voice;
    opts.rate = cfg.rate;
    save(book.id, opts);
    if (change) ms = 0;
    if (on) play();
    else if (change) act("position", p, "0");
  }
}
const palettes = {
  Dark: ["#140e20", "#241a32", "#c2ee92"],
  Forest: ["#0b1b18", "#142e28", "#80e0b6"],
  Midnight: ["#091124", "#162442", "#99caff"],
  Light: ["#f6f8f2", "#ffffff", "#256334"],
  Paper: ["#f7eedc", "#fff9ef", "#8e4226"],
  Rose: ["#fff1f5", "#ffffff", "#992349"],
};
function apply() {
  let dark = cfg.mode === "Dark",
    [bg, card, accent] = cfg[cfg.mode] || palettes[cfg.mode];
  let root = document.documentElement;
  root.style.colorScheme = dark ? "dark" : "light";
  for (let [k, v] of Object.entries({
    bg,
    card,
    lime: accent,
    ink: dark ? "#faf7ff" : "#191622",
    sub: dark ? "#c5c1ce" : "#585660",
    rule: dark ? "#ffffff22" : "#00000022",
    contrast: dark ? "#111723" : "white",
    glow: accent + "26",
    size: cfg.size + "px",
  }))
    root.style.setProperty("--" + k, v);
  save("config", cfg);
}
function themes() {
  let row = el(main, "div", "", "bar");
  for (let m of ["Light", "Dark"])
    btn(
      row,
      m,
      () => {
        cfg.mode = m;
        apply();
        go("Themes");
      },
      cfg.mode === m ? "primary" : "",
    );
  let dark = cfg.mode === "Dark";
  for (let name of Object.keys(palettes).slice(dark ? 0 : 3, dark ? 3 : 6)) {
    let b = btn(main, name, () => choose(palettes[name].slice()), "wide");
    for (let color of palettes[name])
      el(b, "span", "", "swatch").style.background = color;
  }
  function choose(a) {
    cfg[cfg.mode] = a;
    apply();
    go("Themes");
  }
  el(main, "h2", "Custom " + cfg.mode.toLowerCase());
  let c = el(main, "div", "", "card");
  let colors = (cfg[cfg.mode] || palettes[cfg.mode]).slice();
  ["Background", "Panels", "Accent"].forEach((label, i) => {
    el(c, "label", label);
    let e = el(c, "input", "");
    e.type = "color";
    e.value = colors[i];
    e.onchange = () => {
      colors[i] = e.value;
      cfg[cfg.mode] = colors;
      apply();
    };
  });
  btn(
    c,
    "Random theme",
    () => {
      let h = Math.floor(Math.random() * 360);
      function color(h, l) {
        let x = document.createElement("canvas").getContext("2d");
        x.fillStyle = "hsl(" + h + ",48%," + l + "%)";
        return x.fillStyle;
      }
      choose([
        color(h, dark ? 9 : 96),
        color(h, dark ? 16 : 99),
        color(h + 140, dark ? 76 : 26),
      ]);
    },
    "wide primary",
  );
  btn(c, "Reset", () => choose(palettes[cfg.mode].slice()), "wide");
}
function clock(n) {
  return (
    Math.floor(n / 60000) + ":" + ("0" + (Math.floor(n / 1000) % 60)).slice(-2)
  );
}
function chapterAt(n) {
  let i = chapters.length - 1;
  while (i && n < chapters[i].start) i--;
  return i;
}
function immersion() {
  full = !full;
  document.body.classList.toggle("full", full);
  act("fullscreen", +full);
  highlight(true);
}
function play() {
  if (!cfg.voice) {
    refreshVoices();
  }
  if (!cfg.voice) {
    toast("Choose a narrator or install Kokoro");
    settings();
    return;
  }
  updatePrefs();
  act(
    "play",
    p,
    JSON.stringify({ title: book.title, voice: cfg.voice, rate: cfg.rate, ms }),
  );
  on = true;
  paint();
}
function updatePrefs() {
  opts.voice = cfg.voice;
  opts.rate = cfg.rate;
  save(book.id, opts);
}
function jump(n, time = 0) {
  if (n < 0 || n >= parts.length) return;
  closeSheet();
  p = n;
  ms = time;
  if (on) play();
  else act("position", p, ms);
  highlight(true);
}
function settings() {
  modal("Listening studio");
  studio(sheet);
}
function reader() {
  refreshVoices();
  if (opts.voice) cfg.voice = opts.voice;
  if (opts.rate) cfg.rate = opts.rate;
  main.innerHTML =
    '<div class="tools"><div class="line"><button class="plain" id="home">Library</button><div class="row" id="actions"></div></div><h2 class="cut"></h2><select id="chapters" aria-label="Chapter"></select><div class="line"><button id="marks">Bookmarks</button><div class="row" id="font"></div></div></div><h1 id="chTitle"></h1><article id="text"></article><div class="bar" id="turn"></div>';
  $("#home").onclick = () => go("Library");
  $("main h2").textContent = book.title;
  for (let [name, fn] of [
    ["Search", searchBook],
    ["Mic", () => (models[1] ? act("mic") : settings())],
    ["Studio", settings],
  ])
    btn($("#actions"), "", fn, "plain", name);
  for (let i = 0; i < chapters.length; i++)
    el($("#chapters"), "option", chapters[i].name).value = i;
  $("#chapters").onchange = (e) => jump(chapters[+e.target.value].start);
  $("#marks").onclick = marks;
  for (let d of [-1, 1])
    btn($("#font"), d === 1 ? "A＋" : "A−", () => {
      cfg.size = Math.min(38, Math.max(14, cfg.size + d * 2));
      apply();
    });
  controls.innerHTML =
    '<div><div class="line muted"><span id="status"></span><span id="time"></span></div><input id="seek" type="range" aria-label="Passage time" min="0" max="1" value="0"><div class="row"></div></div>';
  let row = $("#controls .row");
  for (let [name, fn] of [
    ["Bookmark", addMark],
    ["Previous", () => jump(p - 1)],
    ["Play", () => (on ? act("pause") : play())],
    ["Next", () => jump(p + 1)],
    ["Fullscreen", immersion],
  ]) {
    let b = btn(row, "", fn, "plain", name);
    if (name === "Play") b.id = "play";
  }
  $("#seek").oninput = () => (drag = true);
  $("#seek").onchange = (e) => {
    ms = +e.target.value;
    drag = false;
    if (on) act("seek", ms);
    else act("position", p, ms);
  };
  here = -1;
  highlight(p > 0);
  paint();
  act("state");
}
function highlight(scroll) {
  let c = chapterAt(p);
  if (c !== here) {
    here = c;
    let ch = chapters[c];
    $("#chapters").value = c;
    $("#chTitle").textContent = ch.name;
    $("#text").textContent = "";
    ch.parts.forEach((s, i) => {
      let t = el($("#text"), "p", s);
      t.id = "p" + (i + ch.start);
      t.onclick = () => {
        if (!String(window.getSelection())) jump(i + ch.start);
      };
    });
    let turn = $("#turn");
    turn.textContent = "";
    if (c > 0) btn(turn, "Previous chapter", () => jump(chapters[c - 1].start));
    if (c + 1 < chapters.length)
      btn(turn, "Next chapter", () => jump(chapters[c + 1].start));
  }
  let old = $(".current");
  if (old) old.classList.remove("current");
  let now = $("#p" + p);
  now.classList.add("current");
  if (scroll) now.scrollIntoView({ block: "start" });
}
function paint(state = {}) {
  let label = on ? "Pause" : "Play",
    b = $("#play");
  if (b.getAttribute("aria-label") !== label) {
    b.innerHTML = icon(label);
    b.setAttribute("aria-label", label);
  }
  $("#status").textContent =
    (state.status || "Ready") +
    " · " +
    (p + 1) +
    "/" +
    parts.length +
    (state.sleep ? " · " + Math.ceil(state.sleep / 60000) + "m" : "");
  $("#time").textContent =
    clock(ms) + (state.dur ? " / " + clock(state.dur) : "");
  if (!drag) {
    let seek = $("#seek");
    seek.max = state.dur || Math.max(1, ms);
    seek.value = ms;
    seek.disabled = !state.dur && !ms;
  }
}
function addMark() {
  modal("Save bookmark");
  el(sheet, "p", chapters[here].name + " · " + clock(ms));
  let input = field(sheet, "Bookmark name", () => {});
  input.maxLength = 100;
  let marker = { p, ms, voice: cfg.voice, rate: cfg.rate };
  btn(
    sheet,
    "Save",
    () => {
      if (opts.marks.length >= 300) return toast("Bookmark limit reached");
      marker.label =
        input.value.trim() || "Bookmark " + (opts.marks.length + 1);
      opts.marks.push(marker);
      updatePrefs();
      closeSheet();
      toast("Bookmark saved");
    },
    "wide primary",
  );
}
function marks() {
  modal("Bookmarks");
  btn(sheet, "Add bookmark", addMark, "wide primary");
  opts.marks.forEach((x, i) => {
    let r = el(sheet, "div", "", "row");
    btn(
      r,
      x.label + " · " + chapters[chapterAt(x.p)].name + " · " + clock(x.ms),
      () => {
        cfg.voice = x.voice;
        cfg.rate = x.rate;
        updatePrefs();
        jump(x.p, x.ms);
      },
      "list",
    );
    btn(
      r,
      "Delete",
      () =>
        ask("Delete bookmark?", x.label, "Delete", () => {
          opts.marks.splice(i, 1);
          updatePrefs();
          marks();
        }),
      "plain",
    );
  });
}
function searchBook() {
  modal("Find in book");
  let f = field(sheet, "Word or sentence", (v) => {
    out.textContent = "";
    let q = v.toLowerCase().trim().replace(/\s+/g, " ");
    if (!q) return;
    let count = 0;
    for (let i = 0; i < parts.length && count < 100; i++) {
      let a = parts[i].replace(/\s+/g, " "),
        str = a + " " + (parts[i + 1] || "").replace(/\s+/g, " "),
        j = str.toLowerCase().indexOf(q);
      if (j >= 0 && j < a.length) {
        btn(
          out,
          chapters[chapterAt(i)].name +
            " · …" +
            str.slice(Math.max(0, j - 34), j + q.length + 65) +
            "…",
          () => jump(i),
          "list",
        );
        count++;
      }
    }
    if (!count) el(out, "p", "No matches");
  });
  let out = el(sheet, "div", "");
  f.focus();
}
function command(raw) {
  let s = raw
    .toLowerCase()
    .replace(/[^a-z0-9 ]/g, "")
    .trim();
  if (s.includes("next chapter"))
    return jump(here + 1 < chapters.length ? chapters[here + 1].start : p);
  if (s.includes("previous chapter"))
    return jump(chapters[Math.max(0, here - 1)].start);
  if (s.includes("bookmark")) return addMark();
  if (/^(play|resume|continue)/.test(s)) return play();
  if (s.includes("pause") || s.includes("stop")) return act("pause");
  let value = s.replace(/^(go to |jump to |read )?(chapter )?/, "");
  let n =
    Number(value) ||
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty"
      .split(" ")
      .indexOf(value);
  if (n > 0 && chapters[n - 1]) return jump(chapters[n - 1].start);
  let match = chapters.find(
    (c) => c.name.toLowerCase().replace(/[^a-z0-9 ]/g, "") === value,
  );
  if (match) jump(match.start);
  else toast("Try “Go to chapter five”");
}
function receive(type, data) {
  if (type === "msg") return toast(data);
  if (type === "catalog" && page === "Discover") {
    let hits = $("#hits");
    hits.textContent = "";
    for (let [id, title, author, lang] of JSON.parse(data)) {
      let c = el(hits, "div", "", "card");
      if (get("covers", false)) {
        let art = el(c, "img", "", "art");
        art.loading = "lazy";
        art.onerror = () => art.remove();
        art.src = "g/" + id;
      }
      el(c, "h3", title);
      el(c, "p", author + " · " + lang, "muted");
      btn(
        c,
        "Get EPUB",
        () =>
          ask("Download from Gutenberg?", title, "Download EPUB", () =>
            act("fetch", 0, id),
          ),
        "wide",
      );
    }
    if (!hits.children.length) el(hits, "p", "No matches. Try Open Library.");
    return;
  }
  if (type === "installed") {
    if (data === "0") {
      cfg.voice = "k:0";
      save("config", cfg);
    }
    refreshVoices();
    if (page === "Reader") {
      if (data === "0") update(true);
      settings();
    } else if (page === "Studio") go("Studio");
    toast("Model ready");
    return;
  }
  if (type === "added") {
    openBook(JSON.parse(Phone.books()).find((x) => x.id === data));
    return;
  }
  if (type === "opened") {
    let a = JSON.parse(data);
    if (!book || book.id !== a.id) return;
    discordPaused = false;
    chapters = a.chapters;
    parts = [];
    for (let c of chapters) {
      c.start = parts.length;
      for (let text of c.parts) parts.push(text);
    }
    p = Math.min(a.p, parts.length - 1);
    ms = a.m;
    on = false;
    go("Reader");
    return;
  }
  if (type === "removed") {
    if (data === "delete") {
      book = null;
      go("Library");
    }
    toast(data === "delete" ? "Book deleted" : "Audio cleared");
    return;
  }
  if (type === "command" && page === "Reader") {
    toast(data);
    command(data);
    return;
  }
  if (type === "state") {
    let a = JSON.parse(data);
    if ($("#download")) $("#download").textContent = a.download;
    if ($("#prep")) $("#prep").textContent = a.prep;
    if (page !== "Reader") {
      if (book && a.id === book.id) {
        on = a.on;
        p = a.p;
        ms = a.m;
      }
      return;
    }
    if (a.id !== book.id) return;
    discordPaused = a.status === "Paused" || a.status === "Book finished";
    let changed = p !== a.p;
    p = a.p;
    ms = a.m;
    on = a.on;
    if (changed) highlight(true);
    paint(a);
  }
}
apply();
go("Library");
setInterval(() => {
  if (!document.hidden) act("state");
}, 500);

function discordSettings(parent) {
  const card = el(parent, "div", "", "card");
  el(card, "small", "Discord Rich Presence");
  el(card, "p", "Keep VoxLeaf and Discord open on your PC. In desktop Settings → Discord, enable Android and enter the PC address and pairing key below. Your title and chapter or passage will be shared.", "muted");
  const host = field(card, "PC address, e.g. 192.168.1.5", () => {});
  host.value = get("dcHost", "");
  const code = field(card, "32-character pairing key", () => {});
  code.type = "password";
  code.autocomplete = "off";
  code.value = get("dcKey", "");
  const toggle = btn(card, "", () => {
    const enable = !get("dcOn", false);
    if (enable) {
      const ip = host.value.trim(), key = code.value.trim();
      if (!/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(ip) ||
          ip.split(".").length !== 4 || !ip.split(".").every(x => /^\d{1,3}$/.test(x) && +x <= 255) ||
          !/^[0-9a-f]{32}$/i.test(key)) return toast("Check the private PC address and pairing key");
      save("dcHost", ip);
      save("dcKey", key);
    }
    save("dcOn", enable);
    refresh();
  }, "wide");
  function refresh() {
    host.disabled = code.disabled = get("dcOn", false);
    toggle.textContent = host.disabled ? "Stop sharing to PC" : "Share via PC";
  }
  refresh();
  if (book && page === "Reader") {
    const key = "dcHide" + book.id;
    const privacy = btn(card, "", () => {
      save(key, !get(key, false));
      label();
    }, "wide");
    function label() {
      privacy.textContent = get(key, false) ? "Private · Allow this book" : "Hide this book from Discord";
    }
    label();
  }
}
setInterval(() => {
  if (page === "Reader" && book && !document.hidden && !on && !discordPaused && get("dcOn", false)
      && !get("dcHide" + book.id, false) && chapters[here])
    Phone.reading(book.id, book.title, chapters[here].name);
}, 3200);
