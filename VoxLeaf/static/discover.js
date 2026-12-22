"use strict";
const Discover = (() => {
  const { get, put, panel, box, btn, hint, section, native } = Studio;
  const root = $("#view-discover"),
    nav = $('[data-nav="discover"]');
  const base = "/api/discover",
    el = (tag, parent, text = "", cls = "") => {
      const node = document.createElement(tag);
      node.className = cls;
      node.textContent = text;
      parent.append(node);
      return node;
    };
  const action = (p, label, fn, cls = "") => btn(label, fn, p, cls);
  const featured = [
    [
      1342,
      "Pride and Prejudice",
      "Jane Austen",
      "Romance",
      1813,
      122000,
      "Elizabeth Bennet navigates family expectations and her changing opinion of Mr Darcy.",
    ],
    [
      84,
      "Frankenstein",
      "Mary Shelley",
      "Science fiction",
      1818,
      75000,
      "A young scientist discovers the consequences of creating life.",
    ],
    [
      1661,
      "The Adventures of Sherlock Holmes",
      "Arthur Conan Doyle",
      "Mystery",
      1892,
      107000,
      "Twelve cases told by Dr Watson.",
    ],
    [
      11,
      "Alice’s Adventures in Wonderland",
      "Lewis Carroll",
      "Fantasy",
      1865,
      27000,
      "A curious girl follows a rabbit into a world with its own logic.",
    ],
    [
      345,
      "Dracula",
      "Bram Stoker",
      "Horror",
      1897,
      161000,
      "Letters and journals trace an unsettling journey from Transylvania to England.",
    ],
    [
      1184,
      "The Count of Monte Cristo",
      "Alexandre Dumas",
      "Adventure",
      1844,
      464000,
      "A sailor plans his return after years of wrongful imprisonment.",
    ],
    [2701, "Moby Dick", "Herman Melville", "Adventure", 1851, 206000],
    [64317, "The Great Gatsby", "F. Scott Fitzgerald", "Fiction", 1925, 47000],
    [174, "The Picture of Dorian Gray", "Oscar Wilde", "Fiction", 1890, 78000],
    [514, "Little Women", "Louisa May Alcott", "Fiction", 1868, 187000],
    [
      36,
      "The War of the Worlds",
      "H. G. Wells",
      "Science fiction",
      1898,
      60000,
    ],
    [55, "The Wonderful Wizard of Oz", "L. Frank Baum", "Fantasy", 1900, 39000],
    [1260, "Jane Eyre", "Charlotte Brontë", "Romance", 1847, 183000],
    [16, "Peter Pan", "J. M. Barrie", "Fantasy", 1911, 47000],
    [
      76,
      "Adventures of Huckleberry Finn",
      "Mark Twain",
      "Adventure",
      1884,
      109000,
    ],
    [3207, "Leviathan", "Thomas Hobbes", "Philosophy", 1651, 210000],
  ].map(([n, title, author, genre, year, words, summary]) => ({
    key: "g" + n,
    title,
    author,
    genre,
    year,
    words,
    summary,
    lang: "en",
  }));
  const norm = (x) =>
    (x || "")
      .normalize("NFKD")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .trim();
  const same = (a, b) =>
    norm(a.title) === norm(b.title) &&
    (!a.author ||
      !b.author ||
      norm(a.author).split(" ").at(-1) === norm(b.author).split(" ").at(-1));
  const owned = (b) =>
    state.books.find((x) => same(x, b) || Studio.meta(x.id).catalog === b.key);
  const wishlist = () => get("wishlist", []),
    seen = () => get("recentDiscovery", []);
  const free = (b) => /^g\d+$/.test(b.key);
  const pageLink = (b) =>
    free(b)
      ? "https://www.gutenberg.org/ebooks/" + b.key.slice(1)
      : "https://openlibrary.org/works/" + b.key;
  const external = (url) => native("source?url=" + encodeURIComponent(url));
  const link = (p, t, url) => action(p, t + " ↗", () => external(url));
  let uid = null,
    seq = 0,
    watchTimer,
    scanning = false,
    queue = [],
    mode = "home",
    results = [],
    page = 1,
    observer,
    lastBatch = [],
    running = false,
    loading = false,
    status = "",
    menuRefresh = null;
  const refs = {};
  function reset() {
    seq++;
    uid = null;
    clearInterval(watchTimer);
    observer?.disconnect();
    queue.forEach((j) => j.ctrl?.abort());
    queue = [];
    $("#downloads-nav").lastChild.textContent = " Downloads";
    results = [];
    lastBatch = [];
    page = 1;
    mode = "home";
    status = "";
    loading = false;
    root.replaceChildren();
    menuRefresh = null;
  }
  function start() {
    reset();
    uid = state.user.id;
    for (let n of [nav, $("#wish-nav"), $("#downloads-nav")])
      n.hidden = !state.config.discover;
    if (state.config.discover && get("inboxEnabled", false)) watch();
  }
  function watch() {
    clearInterval(watchTimer);
    if (get("inboxEnabled", false)) {
      scan();
      watchTimer = setInterval(scan, 15000);
    }
  }
  async function scan() {
    if (scanning || !uid) return;
    scanning = true;
    const user = uid;
    try {
      const r = await api(base + "/folder");
      if (uid !== user || !get("inboxEnabled", false)) return;
      const done = new Set(get("inboxDone", []));
      for (const x of r.items)
        if (
          !done.has(x.token) &&
          !queue.some((j) => j.token === x.token) &&
          queue.filter((j) => j.state === "Queued").length < 15
        )
          enqueue({ token: x.token, title: x.name });
    } catch (e) {
      if (uid === user) {
        put("inboxEnabled", false);
        clearInterval(watchTimer);
        toast("Folder monitoring stopped. " + e.message, "error");
      }
    } finally {
      scanning = false;
    }
  }
  function enqueue(info) {
    if (
      queue.some(
        (j) =>
          ["Queued", "Downloading", "Importing"].includes(j.state) &&
          (info.token ? j.token === info.token : j.url === info.url),
      )
    )
      return toast("Already queued");
    queue.push({ ...info, owner: uid, state: "Queued" });
    toast("Queued · " + info.title);
    pump();
    refreshJobs();
  }
  function refreshJobs() {
    const active = queue.filter((j) =>
      ["Queued", "Downloading", "Importing"].includes(j.state),
    ).length;
    const n = $("#downloads-nav");
    n.lastChild.textContent =
      " Downloads" + (active ? " (" + active + ")" : "");
    if (box.open && box.querySelector(".discover-jobs")) menuRefresh?.();
  }
  async function pump() {
    if (running) return;
    const j = queue.find((j) => j.state === "Queued");
    if (!j) return;
    running = true;
    j.ctrl = new AbortController();
    j.state = j.token ? "Importing" : "Downloading";
    refreshJobs();
    try {
      const r = await fetch(base + "/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ owner: j.owner, url: j.url, token: j.token }),
        signal: j.ctrl.signal,
      });
      const data = await r.json();
      if (uid !== j.owner) return;
      if (!r.ok && r.status !== 409)
        throw Error(
          typeof data.detail === "string" ? data.detail : "Import failed",
        );
      if (r.status === 409 && !String(data.detail).includes("already"))
        throw Error(data.detail);
      if (j.token)
        put("inboxDone", [...get("inboxDone", []), j.token].slice(-5000));
      j.state = r.ok ? "In library" : "Duplicate skipped";
      if (r.ok) {
        j.bid = data.book_id;
        if (j.book)
          put("book." + j.bid, { ...Studio.meta(j.bid), catalog: j.book.key });
        await loadLibrary();
        if (uid !== j.owner) return;
        toast(data.title + " is ready to read");
        const opt = get("autoPrepare", "off");
        if (opt !== "off") {
          const voices = state.voices.filter(
            (v) =>
              v.engine === "local" &&
              v.languages.some(
                (l) => l.split("-")[0] === data.language.split("-")[0],
              ),
          );
          const v =
            voices.find((v) => v.name === state.voice) ||
            voices.find((v) => v.name === "local:af_heart") ||
            voices[0];
          if (!v) j.state += " · No matching local voice";
          else
            try {
              await api("/api/books/" + j.bid + "/preload", {
                method: "POST",
                json: {
                  voice: v.name,
                  language: v.languages.find(
                    (l) => l.split("-")[0] === data.language.split("-")[0],
                  ),
                  speed: 1,
                  chapter: opt === "first" ? 0 : null,
                },
              });
              j.state += " · Narration queued";
            } catch (e) {
              j.state += " · " + e.message;
            }
        }
      } else toast(j.state + " · " + j.title);
    } catch (e) {
      j.state = e.name === "AbortError" ? "Cancelled" : "Failed";
      j.error = e.name === "AbortError" ? "" : e.message;
      if (uid === j.owner) {
        if (j.error) toast(j.error, "error");
        if (!j.error) loadLibrary().catch(() => {});
      }
    } finally {
      running = false;
      if (uid === j.owner) {
        refreshJobs();
        if (!root.hidden && refs.list) render();
      }
      pump();
    }
  }
  function jobs() {
    panel("Downloads");
    action(box, "Audio preparation", Ease.manager);
    action(box, "Import settings", options);
    const list = el("div", box, "", "discover-jobs");
    menuRefresh = () => {
      list.replaceChildren();
      if (!queue.length) el("p", list, "No book downloads this session.");
      for (const j of [...queue].reverse()) {
        const item = el("section", list);
        el("strong", item, j.title);
        el("p", item, j.state + (j.error ? " · " + j.error : ""));
        if (["Queued", "Downloading", "Importing"].includes(j.state))
          action(item, "Cancel", () => {
            j.state = "Cancelled";
            j.ctrl?.abort();
            if (j.token)
              put("inboxDone", [...get("inboxDone", []), j.token].slice(-5000));
            refreshJobs();
          });
        if (["Cancelled", "Failed"].includes(j.state))
          action(item, "Retry", () => {
            j.error = "";
            j.state = "Queued";
            pump();
            refreshJobs();
          });
        if (j.bid)
          action(item, "Read", () => {
            box.close();
            openBook(j.bid);
          });
        if (j.url) link(item, "Source", j.url);
      }
    };
    menuRefresh();
  }
  function options() {
    panel("Import settings");
    hint(
      "Only import books you have permission to use. A supported EPUB goes through the same checks as a manual upload.",
    );
    const url = Studio.field(
      "Gutenberg book page or Standard Ebooks EPUB URL",
      "",
      "url",
    );
    action(box, "Download to library", () => {
      let u = url.value.trim();
      if (
        !/^https:\/\/(?:(?:www\.)?gutenberg\.org|standardebooks\.org)\//.test(u)
      )
        return Studio.report("Use a supported HTTPS link.");
      enqueue({ url: u, title: u.split("/").pop() || "Book" });
      jobs();
    });
    section("Watched folder");
    hint(
      "Save EPUB, PDF, DOCX, TXT, Markdown or CBZ files here. VoxLeaf checks every 15 seconds while you are signed in and leaves the originals in place.",
    );
    const watchBox = Studio.check(
      "Automatically import from my folder",
      get("inboxEnabled", false),
    );
    watchBox.onchange = () => {
      put("inboxEnabled", watchBox.checked);
      if (!watchBox.checked)
        for (const j of queue)
          if (j.token && j.state === "Queued") j.state = "Cancelled";
      watch();
      refreshJobs();
    };
    const line = hint("");
    line.style.overflowWrap = "anywhere";
    action(box, "Open import folder", async () => {
      const u = uid,
        r = await api(base + "/folder");
      if (uid === u) {
        line.textContent = r.path;
        native("inbox?uid=" + uid);
      }
    });
    section("Local audiobook preparation");
    const prep = Studio.select("After import", get("autoPrepare", "off"), [
      ["off", "Off"],
      ["first", "First chapter"],
      ["whole", "Entire book"],
    ]);
    prep.onchange = () => put("autoPrepare", prep.value);
    hint(
      "Uses a matching installed Kokoro voice. Whole books can take considerable disk space and CPU time.",
    );
    section("Privacy");
    const mature = Studio.check(
      "Hide titles tagged adult or erotica",
      get("maturity", false),
    );
    mature.onchange = () => {
      put("maturity", mature.checked);
      render();
    };
    hint("Uses available subject labels. Some books have incomplete metadata.");
    action(box, "Clear recently viewed and search cache", () => {
      put("recentDiscovery", []);
      put("catalogCache", []);
      results = [];
      box.close();
      home();
    });
  }
  function download(b) {
    box.close();
    enqueue({ book: b, title: b.title, url: pageLink(b) });
    jobs();
  }
  const zSites = ["z-lib.sk", "z-library.im", "z-library.sk", "z-lib.fm"];
  function zLibrary(parent, searchText = "") {
    const row = el("div", parent, "", "dc-z-row");
    const picker = el("select", row);
    picker.ariaLabel = "Z-Library domain";
    for (const host of zSites) picker.add(new Option(host, host));
    const saved = get("zDomain", zSites[0]);
    picker.value = zSites.includes(saved) ? saved : zSites[0];
    picker.onchange = () => put("zDomain", picker.value);
    const launch = action(row, searchText ? "Search Z-Library ↗" : "Open Z-Library ↗", () => {
      const host = picker.value;
      if (zSites.includes(host)) {
        external("https://" + host + (searchText ? "/s/" + encodeURIComponent(searchText) : "/"));
      }
    }, "dc-z-search");
    if (searchText) launch.title = "Search Z-Library for " + searchText;
  }
  function details(b) {
    const u = uid;
    put(
      "recentDiscovery",
      [b, ...seen().filter((x) => x.key !== b.key)].slice(0, 40),
    );
    panel(b.title);
    const body = el("div", box, "", "discovery-detail");
    el("strong", body, [b.author, b.year, b.lang].filter(Boolean).join(" · "));
    el(
      "p",
      body,
      [b.genre, b.series, b.isbn && "ISBN " + b.isbn]
        .filter(Boolean)
        .join(" · "),
    );
    const text = el("p", body, b.summary || "");
    if (b.issued) el("small", body, "Gutenberg edition · " + b.issued);
    if (!free(b) && !b.summary && refs.source.value !== "local")
      api(base + "/info/" + b.key)
        .then((r) => {
          if (uid === u && text.isConnected && r.summary) {
            text.textContent = b.summary = r.summary;
            put(
              "recentDiscovery",
              seen().map((x) => (x.key === b.key ? b : x)),
            );
          }
        })
        .catch(() => {});
    const minutes = Math.round((b.words || b.pages * 250) / 155);
    if (minutes)
      el(
        "p",
        body,
        "Estimated listening · " +
          Math.floor(minutes / 60) +
          "h " +
          (minutes % 60) +
          "m at 1×",
      );
    const found = owned(b);
    if (found)
      action(
        body,
        "Read in library",
        () => {
          box.close();
          openBook(found.id);
        },
        "primary",
      );
    else if (free(b))
      action(body, "Download EPUB to library", () => download(b), "primary");
    const wished = wishlist().some((x) => x.key === b.key);
    action(
      body,
      wished ? "♥ Remove from wishlist" : "♡ Add to wishlist",
      () => {
        put(
          "wishlist",
          wished
            ? wishlist().filter((x) => x.key !== b.key)
            : [b, ...wishlist()],
        );
        box.close();
        render();
      },
    );
    const marked = get("marked", []);
    if (!found)
      action(
        body,
        marked.includes(b.key) ? "Unmark owned" : "Mark owned",
        () => {
          put(
            "marked",
            marked.includes(b.key)
              ? marked.filter((k) => k !== b.key)
              : [...marked, b.key],
          );
          box.close();
          render();
        },
      );
    el("h3", body, "Find sources");
    link(
      body,
      free(b) ? "Project Gutenberg" : "Open Library · check borrowing",
      pageLink(b),
    );
    const searchText = [b.title, b.author].filter(Boolean).join(" ").replace(/\s+/g, " ").trim();
    const q = encodeURIComponent(searchText);
    zLibrary(body, searchText);
    if (!free(b))
      action(body, "Find free EPUBs", () => {
        box.close();
        refs.search.value = b.title.split(":")[0].slice(0, 115);
        refs.source.value = "local";
        refs.genre.value = "";
        refs.language.value = "";
        refs.year.value = "";
        search();
      });
    if (free(b))
      link(body, "Open Library", "https://openlibrary.org/search?q=" + q);
    link(body, "Google Books", "https://books.google.com/books?q=" + q);
    link(body, "Internet Archive", "https://archive.org/search?query=" + q);
    link(
      body,
      "Standard Ebooks",
      "https://standardebooks.org/ebooks?query=" + encodeURIComponent(b.title),
    );
    link(
      body,
      "Series order",
      "https://www.google.com/search?q=" + q + "+series+reading+order",
    );
    el(
      "small",
      body,
      "External searches open in your browser. Availability varies by edition. Only download books you have permission to use.",
    );
    action(body, "Import settings", options);
  }
  function card(b, parent) {
    const item = el("article", parent, "", "dc-card");
    const face = action(item, "", () => details(b), "dc-face");
    face.ariaLabel = "Details for " + b.title;
    face.style.setProperty(
      "--tone",
      String([...b.key].reduce((n, v) => n * 7 + v.charCodeAt(0), 0) % 360),
    );
    const name = el("span", face, b.title, "dc-name");
    if (b.title.split(/\s+/).some((x) => x.length >= 11))
      name.style.fontSize = "16px";
    el("span", face, b.author, "dc-author");
    if ((free(b) || b.cover) && refs.covers.checked) {
      const img = el("img", face);
      img.alt = "";
      img.decoding = "async";
      img.onload = () => {
        if (img.naturalWidth < 12) img.remove();
        else face.classList.add("dc-covered");
      };
      img.onerror = () => img.remove();
      img.dataset.src = base + "/cover/" + (free(b) ? b.key : b.cover);
      observer.observe(face);
    }
    const wish = wishlist().some((x) => x.key === b.key);
    const heart = action(
      item,
      wish ? "♥︎" : "♡",
      () => {
        put(
          "wishlist",
          wish ? wishlist().filter((x) => x.key !== b.key) : [b, ...wishlist()],
        );
        render();
      },
      "dc-heart",
    );
    heart.ariaLabel =
      (wish ? "Remove from wishlist · " : "Wishlist · ") + b.title;
    heart.setAttribute("aria-pressed", wish);
    action(item, b.title, () => details(b), "dc-title").title = b.title;
    el("small", item, b.author || "Unknown author");
    const found = owned(b);
    action(
      item,
      found
        ? "Read now"
        : get("marked", []).includes(b.key)
          ? "Owned · Details"
          : free(b)
            ? "↓  Get EPUB"
            : "Find sources ↗",
      () => (found ? openBook(found.id) : details(b)),
      "dc-get",
    );
  }
  function group(title, books) {
    if (!books.length) return;
    const part = el("section", refs.list);
    el("h2", part, title);
    const cards = el("div", part, "", "dc-grid");
    for (const b of books) card(b, cards);
  }
  function recommend() {
    const seed = [
      ...wishlist(),
      ...seen(),
      ...state.books
        .filter((b) => b.progress_percent > 0 || Studio.meta(b.id).star)
        .map((b) => ({ ...b, genre: featured.find((x) => same(x, b))?.genre })),
    ];
    const all = [
      ...featured,
      ...get("catalogCache", []).flatMap((x) => x.books),
    ];
    const weight = (b) =>
      seed.reduce(
        (s, a) =>
          s +
          (a.author && a.author === b.author ? 6 : 0) +
          (a.genre &&
          b.genre &&
          a.genre.split(", ").some((g) => b.genre.includes(g))
            ? 2
            : 0),
        0,
      );
    return [...new Map(all.map((b) => [b.key, b])).values()]
      .filter((b) => !owned(b) && !seed.some((x) => same(x, b)) && weight(b))
      .sort((a, b) => weight(b) - weight(a))
      .slice(0, 5);
  }
  function render() {
    if (!refs.list || !uid || !refs.list.isConnected) return;
    observer?.disconnect();
    observer = new IntersectionObserver((entries, activeObserver) => {
      for (const e of entries)
        if (e.isIntersecting) {
          const img = e.target.querySelector("img[data-src]");
          if (img && e.target.isConnected) img.src = img.dataset.src;
          activeObserver.unobserve(e.target);
        }
    });
    refs.list.replaceChildren();
    for (const t of refs.tabs.children)
      t.classList.toggle("chosen", t.dataset.kind === mode);
    const marked = get("marked", []);
    const visible = (b) =>
      (!refs.hide.checked || (!owned(b) && !marked.includes(b.key))) &&
      (!get("maturity", false) ||
        !/(?:erotica|adult only|explicit sex)/i.test(
          b.genre + " " + b.title,
        )) &&
      (!refs.only.checked || free(b));
    refs.status.textContent = status;
    if (mode === "home") {
      const picks = recommend().filter(visible);
      const extras = featured
        .filter((b) => visible(b) && !picks.some((x) => x.key === b.key))
        .sort((a, b) => Number(!!owned(a)) - Number(!!owned(b)));
      if (picks.length)
        group(
          "Picked for you",
          picks.concat(extras.splice(0, 5 - picks.length)),
        );
      group("Free classics", extras.slice(0, 10));
      group("Recently viewed", seen().filter(visible).slice(0, 5));
    } else if (mode === "wish")
      group("Your wishlist", wishlist().filter(visible));
    else if (mode === "recent")
      group("Recently viewed", seen().filter(visible));
    else {
      group(
        {
          new: "Recent publications",
          readinglog: "Popular on Open Library",
          trend: "Trending by downloads",
        }[mode] || "Search results",
        results.filter(visible),
      );
      if (!loading && lastBatch.some(Boolean))
        action(
          refs.list,
          "Load more",
          () => search(mode, page + 1),
          "dc-button",
        );
    }
    if (!refs.list.querySelector("article") && !loading)
      el(
        "p",
        refs.list,
        mode === "wish"
          ? "Use the heart on a book to save it here."
          : mode === "recent"
            ? "Open a book to see it here."
            : "No matches shown. Try fewer filters or another source.",
      );
  }
  function home(next = "home") {
    mode = next;
    seq++;
    status = "";
    loading = false;
    if (next === "home") {
      refs.search.value = "";
      refs.genre.value = "";
      refs.year.value = "";
      refs.language.value = "";
    }
    render();
  }
  async function search(next = "search", number = 1) {
    if (!refs.year.checkValidity()) return refs.year.reportValidity();
    mode = next;
    const ticket = ++seq;
    page = number;
    const term = refs.search.value.trim(),
      source = refs.source.value,
      year = refs.year.value;
    const params = {
      q: term,
      topic: refs.genre.value,
      lang: refs.language.value,
      page: number,
      order: next === "trend" ? "" : next,
    };
    if (year) params.q = (term + " first_publish_year:" + year).trim();
    if (next === "new")
      params.q = (
        term +
        " first_publish_year:[" +
        (new Date().getFullYear() - 1) +
        " TO " +
        new Date().getFullYear() +
        "]"
      ).trim();
    if (/^([0-9Xx-]{10,17})$/.test(term) && !year)
      params.q = "isbn:" + term.replace(/-/g, "");
    const which =
      next === "trend"
        ? ["gut"]
        : ["new", "readinglog"].includes(next) || year
          ? ["open"]
          : refs.only.checked
            ? ["local"]
            : source === "all"
              ? ["local", "open"]
              : [source];
    if (number === 1) results = [];
    lastBatch = [];
    loading = true;
    status = "Searching…";
    render();
    let errors = [];
    await Promise.all(
      which.map(async (src) => {
        const key = new URLSearchParams({ ...params, source: src }).toString();
        let books = [];
        try {
          books = await api(base + "?" + key);
          if (ticket !== seq) return;
          if (src !== "local")
            put(
              "catalogCache",
              [
                { key, books },
                ...get("catalogCache", []).filter((x) => x.key !== key),
              ].slice(0, 6),
            );
        } catch (e) {
          if (ticket !== seq) return;
          const saved = get("catalogCache", []).find((x) => x.key === key);
          if (saved) books = saved.books;
          errors.push(
            (src === "open"
              ? "Open Library"
              : src === "gut"
                ? "Gutendex"
                : "Local index") +
              (saved ? " · cached results" : " unavailable"),
          );
          if (src === "gut")
            try {
              books = await api(
                base +
                  "?" +
                  new URLSearchParams({ ...params, source: "local" }),
              );
              errors.push("Showing offline matches instead");
            } catch {}
        }
        if (ticket !== seq) return;
        lastBatch.push(
          books.length >= (src === "open" ? 18 : src === "local" ? 20 : 32) &&
            number < 40,
        );
        for (const b of books) {
          const prior = results.find((x) => x.key === b.key || same(x, b));
          if (!prior)
            results.push({ ...b, ...featured.find((x) => x.key === b.key) });
          else if (free(b) && !free(prior)) Object.assign(prior, b);
        }
        results.sort((a, b) => Number(free(b)) - Number(free(a)));
        render();
      }),
    );
    if (ticket !== seq) return;
    status = errors.join(" · ");
    loading = false;
    render();
  }
  function open(view) {
    if (!uid || !state.config.discover) {
      go("library");
      return;
    }
    if (!root.childElementCount) {
      const top = el("div", root, "", "dc-top"),
        intro = el("div", top);
      el("span", intro, "EXPLORE", "section-label");
      el("h1", intro, "Discover books");
      action(top, "Import settings", options, "dc-button");
      const form = el("form", root, "", "dc-form");
      const find = el("div", form, "", "dc-find");
      refs.search = el("input", find);
      Object.assign(refs.search, {
        type: "search",
        maxLength: 115,
        placeholder: "Title, author, series or ISBN",
        ariaLabel: "Search books",
      });
      refs.search.autocomplete = "off";
      const submit = el("button", find, "Search", "dc-button");
      submit.type = "submit";
      form.onsubmit = (e) => {
        e.preventDefault();
        search();
      };
      const filters = el("div", form, "", "dc-filters");
      function choose(label, items) {
        const input = el("select", filters);
        input.ariaLabel = label;
        for (const [v, t] of items) input.add(new Option(t, v));
        return input;
      }
      refs.source = choose("Catalogue", [
        ["all", "All catalogues"],
        ["local", "Gutenberg · offline"],
        ["open", "Open Library"],
        ["gut", "Gutendex · live"],
      ]);
      refs.genre = choose("Genre", [
        ["", "All genres"],
        ...[
          "Fantasy",
          "Fiction",
          "Romance",
          "Horror",
          "Science fiction",
          "Adventure",
          "Mystery",
          "History",
          "Poetry",
          "Philosophy",
        ].map((x) => [x, x]),
      ]);
      refs.language = choose("Language", [
        ["", "All languages"],
        ["en", "English"],
        ["es", "Spanish"],
        ["fr", "French"],
        ["de", "German"],
        ["it", "Italian"],
        ["pt", "Portuguese"],
      ]);
      refs.year = el("input", filters);
      Object.assign(refs.year, {
        type: "number",
        min: 1,
        max: new Date().getFullYear(),
        placeholder: "Year",
        ariaLabel: "First publication year on Open Library",
      });
      function toggle(name, k, d = false) {
        const l = el("label", filters),
          t = el("input", l);
        t.type = "checkbox";
        t.checked = get(k, d);
        l.append(" " + name);
        t.onchange = () => {
          put(k, t.checked);
          render();
        };
        return t;
      }
      refs.only = toggle("Free EPUBs", "freeOnly");
      refs.hide = toggle("Hide owned", "hideOwned");
      refs.covers = toggle("Online covers", "onlineCovers", true);
      refs.only.onchange = () => {
        put("freeOnly", refs.only.checked);
        if (refs.only.checked) {
          refs.year.value = "";
          refs.source.value = "local";
        } else refs.source.value = "all";
        if (!["home", "wish", "recent"].includes(mode)) search();
        else render();
      };
      refs.year.oninput = () => {
        if (refs.year.value) {
          refs.source.value = "open";
          refs.only.checked = false;
          put("freeOnly", false);
        }
      };
      refs.source.onchange = () => {
        if (refs.source.value !== "open") refs.year.value = "";
        if (refs.source.value === "local") {
          refs.covers.checked = false;
          render();
        }
        if (refs.source.value !== "local") {
          refs.only.checked = false;
          put("freeOnly", false);
        }
      };

      refs.genre.onchange = () => search();
      refs.language.onchange = () => search();
      el(
        "small",
        form,
        "Choose Gutenberg for offline search. Year and ISBN use Open Library. Online covers contact the source.",
      );
      refs.tabs = el("div", root, "", "dc-tabs");
      for (const [k, t] of [
        ["home", "Explore"],
        ["readinglog", "Popular"],
        ["new", "New releases"],
        ["trend", "Trending"],
        ["wish", "Wishlist"],
        ["recent", "Recently viewed"],
      ]) {
        action(refs.tabs, t, () => {
          if (["home", "wish", "recent"].includes(k)) home(k);
          else {
            refs.search.value = "";
            refs.year.value = "";
            if (k !== "trend" && refs.only.checked) {
              refs.only.checked = false;
              put("freeOnly", false);
            }
            search(k);
          }
        }).dataset.kind = k;
      }
      action(refs.tabs, "Other sources ↗", () => {
        panel("Other sources");
        hint(
          "Opens the site in your default browser. No VoxLeaf login details are shared. Save permitted downloads to your watched folder.",
        );
        link(box, "LibGen", "https://libgen.li/index.php");
        zLibrary(box);
        link(box, "Standard Ebooks", "https://standardebooks.org/ebooks");
        action(box, "Import settings", options);
      });
      refs.status = el("div", root, "", "dc-status");
      refs.status.role = "status";
      refs.list = el("div", root);
    }
    if (view) home(view);
    else render();
  }
  $("#wish-nav").onclick = () => {
    go("discover");
    open("wish");
  };
  $("#downloads-nav").onclick = () => {
    $("#sidebar").classList.remove("open");
    jobs();
  };
  return { open, start, reset, jobs, scan };
})();
