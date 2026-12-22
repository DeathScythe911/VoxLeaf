const Studio = (() => {
  const audio = $("#audio-element"),
    paper = $("#reading-paper"),
    content = $("#reading-chapter-content");
  const key = (k) => "vx3." + state.user?.id + "." + k;
  function get(k, d = {}) {
    try {
      return JSON.parse(localStorage.getItem(key(k))) ?? d;
    } catch {
      return d;
    }
  }
  function put(k, v) {
    try {
      localStorage.setItem(key(k), JSON.stringify(v));
    } catch {
      toast("Storage full. Remove a background or cover.", "error");
    }
  }
  const id = () => state.book?.id,
    endpoint = (s, b = id()) => "/api/books/" + encodeURIComponent(b) + "/" + s;
  const meta = (b) => get("book." + b),
    pref = () => get("reader"),
    day = (n = 0) => {
      const d = new Date();
      d.setDate(d.getDate() - n);
      return [
        d.getFullYear(),
        String(d.getMonth() + 1).padStart(2, "0"),
        String(d.getDate()).padStart(2, "0"),
      ].join("-");
    };
  const box = document.createElement("dialog");
  box.className = "vx";
  box.id = "tools";
  document.body.append(box);
  let holder = box,
    preview,
    ambient,
    ctx,
    filters,
    sleepAt = 0,
    boundary = "",
    wake = false,
    savedSelection,
    pausedAt = 0;
  const el = (tag, text = "", parent = holder) => {
    let e = document.createElement(tag);
    e.textContent = text;
    parent.append(e);
    return e;
  };
  function report(msg) {
    if (box.open) {
      let o = box.querySelector("output") || el("output");
      o.textContent = msg;
      box.append(o);
    } else toast(msg);
  }
  function btn(name, fn, parent = holder, cls = "") {
    const b = el("button", name, parent);
    b.type = "button";
    b.className = cls;
    b.onclick = async (e) => {
      try {
        await fn(e);
      } catch (err) {
        report(err.message);
      }
    };
    return b;
  }
  function panel(title) {
    holder = box;
    box.replaceChildren();
    btn("✕", () => box.close(), box, "close").ariaLabel = "Close";
    el("h2", title);
    if (!box.open) box.showModal();
    box.scrollTop = 0;
  }
  box.onclose = () => {
    preview?.pause();
  };
  const hint = (t) => el("small", t),
    section = (t) => el("h3", t);
  function field(label, value, type = "text", opts = null, parent = holder) {
    const l = el("label", label, parent),
      input = el(
        opts ? "select" : type === "textarea" ? "textarea" : "input",
        "",
        l,
      );
    if (opts)
      for (let a of opts)
        input.add(new Option(...(Array.isArray(a) ? [a[1], a[0]] : [a, a])));
    else if (type !== "textarea") input.type = type;
    if (type === "checkbox") input.checked = !!value;
    else input.value = value ?? "";
    return input;
  }
  const check = (n, v) => field(n, v, "checkbox"),
    select = (n, v, o, p) => field(n, v, "", o, p);
  function range(n, v, min, max, step, change) {
    let a = field(n, v, "range");
    Object.assign(a, { min, max, step, value: v });
    a.oninput = () => {
      a.parentNode.firstChild.textContent = n + " · " + a.value;
      change(+a.value);
    };
    return a;
  }
  function download(data, name) {
    let a = document.createElement("a");
    a.href = URL.createObjectURL(data);
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
  }
  function imageInput(name, max, done) {
    const i = field(name, "", "file");
    i.accept = "image/jpeg,image/png,image/webp";
    i.onchange = async () => {
      try {
        let f = i.files[0];
        if (!f || f.size > 12e6) throw Error("Use an image below 12 MB.");
        const im = await createImageBitmap(f),
          c = document.createElement("canvas"),
          k = Math.min(1, max / Math.max(im.width, im.height));
        c.width = im.width * k;
        c.height = im.height * k;
        c.getContext("2d").drawImage(im, 0, 0, c.width, c.height);
        im.close();
        done(c.toDataURL("image/jpeg", 0.78));
      } catch (e) {
        report(e.message);
      }
    };
  }
  function native(name) {
    location.href = "/desktop-" + name;
  }
  const tools = () => {
    panel("Listening tools");
    hint(
      state.book.title + "  ·  " + readerChapterTitle(state.chapter.chapter),
    );
    let grid = el("div");
    grid.className = "vx-options";
    for (const [name, glyph, description, fn] of [
      ["Reader preferences","settings","Controls, themes & shortcuts",()=>Ease.settings()],
      ["Download manager","upload","Jobs, storage & performance",()=>Ease.manager()],
      ["Story so far","book","Recap & character index",()=>Ease.story()],
      [
        "Narration & voices",
        "mic",
        "Mix voices, pronunciation, MP3 mode",
        sound,
      ],
      ["Reading & ambience", "book", "Pages, typography, sounds & EQ", reading],
      [
        "Prepare, export & storage",
        "upload",
        "Queue chapters or send to Android",
        storage,
      ],
      ["Sleep & playback", "moon", "Timers, rewind & voice commands", playback],
      ["Highlights & notes", "bookmark", "Revisit saved passages", notes],
      [
        "Edit book",
        "settings",
        "Cover, details, shelf & favorites",
        () => edit(state.book),
      ],
      [
        "Listening journal",
        "headphones",
        "Listening time, goals & history",
        journal,
      ],
      ["Theme collection", "sparkle", "Save and share your colors", themes],
    ]) {
      let b = btn("", fn, grid);
      b.innerHTML = icon(glyph);
      let t = el("div", "", b);
      el("strong", name, t);
      el("small", description, t);
    }
    let dock = el("section");
    dock.className = "vx-dock";
    btn(
      "Mini player",
      () => {
        box.close();
        native("mini");
      },
      dock,
    );
    btn(
      "Minimize to tray",
      () => {
        box.close();
        native("tray");
      },
      dock,
    );
  };
  function erase(b) {
    if (b) {
      for (let k of ["book.", "notes.", "personal."]) localStorage.removeItem(key(k + b));
      put(
        "history",
        get("history", []).filter((x) => x.id !== b),
      );
    } else
      for (let k of Object.keys(localStorage))
        if (k.startsWith(key(""))) localStorage.removeItem(k);
  }
  function status(b) {
    return (
      meta(b.id).status ||
      (+b.progress_percent >= 100
        ? "Completed"
        : b.progress_percent
          ? "Reading"
          : "Planned")
    );
  }
  const series = (b) =>
    meta(b.id).series ||
    b.title.split(/\s+(?:[-–—:]|book\s+\d|vol\.?\s+\d|#\d)/i)[0];
  let bar = document.createElement("div");
  bar.className = "vx";
  bar.id = "studio-library-tools";
  const edition = document.createElement("strong");
  edition.className = "studio-version";
  edition.textContent = "Studio 1.4.2";
  const top = $(".library-topline");
  top.after(bar);
  bar.append(top);
  top.querySelector("h2").append(edition);
  const strip = el("div", "", bar);
  strip.className = "book-toolbar";
  const controls = el("div", "", strip);
  controls.className = "book-browse";
  const more = el("details", "", strip);
  more.id = "book-more";
  const trigger = el("summary", "•••  More", more);
  const menu = el("div", "", more);
  menu.id = "book-menu";
  menu.addEventListener("click", e => {
    if (e.target.closest("button")) more.open = false;
  },true);
  document.addEventListener("pointerdown", e => {
    if (!more.contains(e.target)) more.open = false;
  });
  document.addEventListener("focusin", e => {
    if (!more.contains(e.target)) more.open = false;
  });
  document.addEventListener("keydown", e => {
    if (more.open && e.key === "Escape") {
      more.open = false;
      trigger.focus();
      e.stopPropagation();
    }
  },true);
  more.ontoggle = () => {
    if (more.open) {
      const r=trigger.getBoundingClientRect();
      menu.style.maxHeight = Math.max(160,innerHeight-r.bottom-24)+"px";
      if (innerHeight-r.bottom < 240) trigger.scrollIntoView({block:"center"});
    }
  };
  const filter = select("Show","All",[["All","All books"],"Favorites","Reading","Planned","Completed"],controls),
    sort = select("Sort","Recent",[["Recent","Recently read"],"Title","Author",["Added","Recently added"],["Series","Group series"]],controls);
  filter.onchange = sort.onchange = () => renderLibrary();
  const layout = btn("List view", () => {
    put("list", !get("list", false));
    renderLibrary();
  },controls);
  layout.id="book-layout";
  btn("+ Import books", () => bulk.click(), top, "book-import");
  btn("Journal", journal, menu);
  btn("Themes", themes, menu);
  const bulk = el("input", "", bar);
  bulk.type = "file";
  bulk.multiple = bulk.hidden = true;
  bulk.accept = $("#file-input").accept;
  async function importFiles(files) {
    const all = [...files],
      u = state.user;
    panel("Importing books");
    const out = hint("");
    for (const [i, file] of all.entries()) {
      if (u !== state.user || !box.open) break;
      out.textContent = i + 1 + " of " + all.length + " · " + file.name;
      try {
        let form = new FormData();
        form.append("file", file);
        let r = await api("/api/books", { method: "POST", form });
        hint("✓ " + r.title);
      } catch (e) {
        hint(file.name + " — " + e.message);
      }
    }
    out.textContent = "Import finished";
    bulk.value = "";
    await loadLibrary();
  }
  bulk.onchange = () => importFiles(bulk.files);
  const library = $("#library-grid").closest(".app-view");
  library.ondragover = (e) => e.preventDefault();
  library.ondrop = (e) => {
    e.preventDefault();
    if (e.dataTransfer.files.length) importFiles(e.dataTransfer.files);
  };
  function books(list) {
    let v = filter.value,
      shelves = [
        ...new Set(state.books.map((b) => meta(b.id).shelf).filter(Boolean)),
      ];
    layout.textContent=get("list",false)?"Grid view":"List view";
    filter.length = 5;
    shelves.forEach((s) => filter.add(new Option("Shelf · " + s, "@" + s)));
    filter.value = v;
    if (!filter.value) filter.selectedIndex = 0;
    v=filter.value;
    filter.title=filter.selectedOptions[0].textContent;
    $("#library-grid").classList.toggle("rows", get("list", false));
    return list
      .filter((b) => {
        let m = meta(b.id);
        return (
          !v ||
          v === "All" ||
          status(b) === v ||
          (v === "Favorites" && m.star) ||
          "@" + m.shelf === v
        );
      })
      .sort((a, b) => {
        let s = sort.value;
        if (s === "Series")
          return (
            series(a).localeCompare(series(b)) ||
            a.title.localeCompare(b.title, undefined, { numeric: true })
          );
        if (s === "Title" || s === "Author")
          return (a[s.toLowerCase()] || "").localeCompare(
            b[s.toLowerCase()] || "",
          );
        let k = s === "Recent" ? "last_opened" : "created_at";
        return (b[k] || "").localeCompare(a[k] || "");
      });
  }
  function decorate(card, b) {
    const m = meta(b.id);
    let line = el(
      "span",
      [
        m.star ? "★" : "",
        status(b),
        m.shelf,
        sort.value === "Series" ? series(b) : m.series,
      ]
        .filter(Boolean)
        .join(" · "),
      card.querySelector(".book-details"),
    );
    card.title = m.description || "Right-click to edit";
    card.oncontextmenu = (e) => {
      e.preventDefault();
      Ease.context(b);
    };
    if (m.cover?.startsWith("data:image/jpeg;base64,")) {
      let img = el("img", "", card.querySelector(".book-cover"));
      img.src = m.cover;
      img.style =
        "position:absolute;inset:0;width:100%;height:100%;object-fit:cover;z-index:4";
    }
  }
  function edit(b) {
    panel("Book details");
    let m = meta(b.id),
      title = field("Title", b.title),
      author = field("Author", b.author),
      description = field("Description", m.description??b.description, "textarea"),
      shelf = field("Shelf", m.shelf),
      collection = field("Series", m.series),
      star = check("Favorite", m.star),
      st = select("Reading status", m.status || "Automatic", [
        "Automatic",
        "Reading",
        "Planned",
        "Completed",
      ]);
    imageInput("Custom cover", 420, (v) => {
      m.cover = v;
      report("Cover ready to save");
    });
    btn("Restore original cover", () => {
      delete m.cover;
      report("Original cover selected");
    });
    btn(
      "Save book",
      async () => {
        await api(endpoint("metadata", b.id), {
          method: "PUT",
          json: { title: title.value.trim(), author: author.value },
        });
        put("book." + b.id, {
          ...m,
          description: description.value,
          shelf: shelf.value.trim(),
          series: collection.value,
          star: star.checked,
          status: st.value === "Automatic" ? "" : st.value,
        });
        if (id() === b.id) {
          state.book.title = $("#reader-book-title").textContent = title.value;
          state.book.author = $("#reader-book-author").textContent =
            author.value;
        }
        box.close();
        await loadLibrary();
      },
      box,
      "primary",
    );
  }
  function themes() {
    panel("Theme collection");
    hint("Set your colors in Settings, then save this light or dark design.");
    const all = get("themes", []);
    btn("Save current design", () => {
      let name = prompt("Theme name");
      if (name) {
        all.push({
          name,
          dark: $("#dark-mode").checked,
          ...JSON.parse(safeStorage.getItem(designKey()) || "{}"),
        });
        put("themes", all);
        themes();
      }
    });
    btn("Export collection", () =>
      download(
        new Blob([JSON.stringify(all)], { type: "application/json" }),
        "VoxLeaf-themes.json",
      ),
    );
    let input = field("Import JSON", "", "file");
    input.accept = ".json";
    input.onchange = async () => {
      try {
        if (input.files[0].size > 65536) throw Error();
        let a = JSON.parse(await input.files[0].text());
        if (
          !Array.isArray(a) ||
          !a.every(
            (v) =>
              typeof v.name === "string" &&
              [v.a, v.b, v.c].every((c) => /^#[\da-f]{6}$/i.test(c)) &&
              Number.isFinite(v.angle),
          )
        )
          throw Error();
        put("themes", all.concat(a));
        themes();
      } catch {
        report("Invalid theme file");
      }
    };
    all.forEach((v, i) => {
      let row = el("section");
      let sw = el("div", v.name + (v.dark ? " · Dark" : " · Light"), row);
      sw.style.borderLeft = "24px solid " + v.a;
      sw.style.paddingLeft = "10px";
      btn(
        "Apply",
        () => {
          setMode(!!v.dark, safeStorage.getItem("voxleaf_night"));
          safeStorage.setItem(
            designKey(),
            JSON.stringify({ ...v, active: true }),
          );
          readDesign(!!v.dark);
          box.close();
        },
        row,
      );
      btn(
        "Rename",
        () => {
          v.name = prompt("Theme name", v.name) || v.name;
          put("themes", all);
          themes();
        },
        row,
      );
      btn(
        "Remove",
        () => {
          all.splice(i, 1);
          put("themes", all);
          themes();
        },
        row,
      );
    });
  }
  async function sound() {
    const b = id(),
      lang = selectedVoiceLanguage(),
      data = await api(endpoint("studio")),
      r = data.recipe;
    if (b !== id()) return;
    panel("Narration & voices");
    hint(
      "Applies to this book. Choose a Kokoro narrator in the reader. Blends and actors use its language and accent.",
    );
    const choices = state.voices
      .filter((v) => v.engine === "local" && v.languages.includes(lang))
      .map((v) => [v.name, v.label]);
    const blend = select("Blend with", r.second || "", [
        ["", "None"],
        ...choices,
      ]),
      mix = range("Second voice %", r.mix || 0, 0, 100, 1, () => {});
    let presets = get("blends", []);
    btn("Save named blend", () => {
      let name = prompt("Name this mix");
      if (name) {
        presets.push({
          name,
          voice: state.voice,
          second: blend.value,
          mix: +mix.value,
        });
        put("blends", presets);
        report("Saved");
      }
    });
    presets
      .filter((p) => p.voice === state.voice)
      .forEach((p) =>
        btn(p.name, () => {
          blend.value = p.second;
          mix.value = p.mix;
          mix.oninput();
        }),
      );
    section("Dialogue");
    hint(
      "For paired quotation marks with a nearby speaker name. Unmatched dialogue uses the narrator.",
    );
    const cast = [];
    function actor(n = "", v = "") {
      let row = el("div");
      row.className = "vx";
      let a = field("Character", n, "text", null, row),
        s = select("Voice", v || choices[0]?.[0], choices, row);
      cast.push([a, s]);
      btn(
        "×",
        () => {
          a.value = "";
          row.remove();
        },
        row,
      );
    }
    Object.entries(r.cast || {}).forEach((a) => actor(...a));
    btn("+ Add character", () => actor());
    const lex = field(
      "Pronunciation",
      Object.entries(r.lexicon || {})
        .map((a) => a.join("="))
        .join("\n"),
      "textarea",
    );
    lex.placeholder = "One per line, e.g.\nUWI=you wee";
    const clean = check(
        "Skip URLs, page numbers and footnote references",
        r.clean,
      ),
      expressive = check("Dialogue pauses & expressive pacing", r.expressive),
      normalize = check("Balance passage volume", r.normalize),
      compress = check("Compress new audio to MP3", r.compress);
    hint(
      "Off by default. WAV preserves the original audio. Switching versions keeps earlier files until you clear them.",
    );
    const power = select("Performance", r.power || "Balanced", [
      "Eco",
      "Balanced",
      "Turbo",
      "GPU",
    ]);
    hint("Eco uses two threads. GPU needs a compatible ONNX runtime.");
    function payload() {
      return {
        voice: state.voice,
        language: lang,
        second: blend.value,
        mix: blend.value ? +mix.value : 0,
        clean: clean.checked,
        expressive: expressive.checked,
        normalize: normalize.checked,
        compress: compress.checked,
        power: power.value,
        cast: Object.fromEntries(
          cast
            .filter(([a]) => a.value.trim())
            .map(([a, s]) => [a.value.trim(), s.value]),
        ),
        lexicon: Object.fromEntries(
          lex.value
            .split("\n")
            .filter((s) => s.trim())
            .map((s) => {
              let a = s.split("=");
              if (a.length !== 2) throw Error("Enter word=pronunciation");
              return a.map((v) => v.trim());
            }),
        ),
      };
    }
    btn("Preview", async () => {
      preview?.pause();
      let blob = await api(endpoint("studio", b), {
        method: "POST",
        json: { ...payload(), preview: true },
        blob: true,
      });
      let u = URL.createObjectURL(blob);
      preview = new Audio(u);
      preview.onended = preview.onpause = () => URL.revokeObjectURL(u);
      if (box.open) await preview.play();
    });
    btn(
      "Apply to book",
      async () => {
        await api(endpoint("studio", b), { method: "POST", json: payload() });
        clearAudioAhead();
        refreshPreloadStatus();
        box.close();
        toast("Narration saved for the next passage.");
      },
      box,
      "primary",
    );
  }
  const base = () => ({
    voice: state.voice,
    language: selectedVoiceLanguage(),
    speed: Ease.sourceSpeed(),
  });
  async function queue(start, end) {
    if (!selectedLocalPreload()) throw Error("Select a local voice.");
    const json = {
      ...base(),
      chapter: start,
      end_chapter: Math.min(state.chapters.length - 1, end),
    };
    if (json.end_chapter < start) throw Error("Check your chapter range.");
    await api(endpoint("preload"), { method: "POST", json });
    refreshPreloadStatus();
    report("Queued chapters " + (start + 1) + "–" + (json.end_chapter + 1));
  }
  let rates = {},
    autoTimer;
  function original() {
    return [
      ".cbz",
      ".cbr",
      ".mp3",
      ".wav",
      ".ogg",
      ".flac",
      ".m4a",
      ".m4b",
    ].includes(state.book?.format);
  }
  function comic() {
    return [".cbz", ".cbr"].includes(state.book?.format);
  }
  async function playOriginal() {
    if (comic()) {
      if (state.chapterNumber + 1 < state.chapters.length) {
        await loadChapter(state.chapterNumber + 1);
        await saveProgress({ seconds: 0 });
      }
      return;
    }
    const generation = ++state.generation;
    audio.src = endpoint("original");
    state.playbackType = "audio";
    state.ticks = [];
    audio.playbackRate = state.speed;
    const resume = state.resumeSeconds || 0;
    state.resumeSeconds = 0;
    audio.addEventListener(
      "loadedmetadata",
      () => {
        if (state.generation === generation) audio.currentTime = resume;
      },
      { once: true },
    );
    try {
      await audio.play();
      if (state.generation !== generation) return;
      state.playing = true;
      state.paused = false;
      setPlayIcon(true);
      $("#player-seek").disabled = false;
      $("#player-status").textContent = "Original recording";
    } catch {
      toast("This audio codec is unavailable. Try MP3 or WAV.", "error");
    }
  }
  function chapterChanged() {
    refreshSkip();
    if (!wake) $("#reader-mic").removeAttribute("data-wake");
    if (comic()) {
      let img = el("img", "", content);
      img.src = endpoint("original?page=" + state.chapterNumber);
      img.style.width = "100%";
      img.alt = "Comic page";
    }

    applyReading();
    paintNotes();
    timeline();
    pausedAt = 0;
    clearTimeout(autoTimer);
    const b = id(),
      ch = state.chapterNumber;
    autoTimer = setTimeout(async () => {
      if (b !== id() || ch !== state.chapterNumber || !selectedLocalPreload())
        return;
      let m = meta(b);
      if (!m.cleanup && !m.ahead) return;
      try {
        let j = (await api(endpoint("preload"))).job;
        if (
          id() !== b ||
          ch !== state.chapterNumber ||
          ["queued", "running","paused"].includes(j?.status)
        )
          return;
        if (m.cleanup && ch > 1)
          await api(endpoint("cache?before=" + (ch - 1)), { method: "DELETE" });
        if (m.ahead > 0 && ch + 1 < state.chapters.length)
          await queue(ch + 1, ch + m.ahead);
      } catch (e) {
        toast(e.message);
      }
    }, 3500);
  }
  async function storage() {
    const b = id(),
      data = await api(endpoint("studio")),
      ch = state.chapterNumber,
      m = meta(b);
    if (id() !== b) return;
    panel("Prepare & export");
    hint(
      "Free space " +
        fmtBytes(data.free) +
        " · " +
        fmtBytes(data.sizes[b] || 0) +
        " cached for this book",
    );
    const from = field("First chapter", ch + 1, "number"),
      to = field(
        "Last chapter",
        Math.min(state.chapters.length, ch + 3),
        "number",
      );
    const forecast=hint('');
    function predict(){
      const chars=state.chapters.slice(+from.value-1,+to.value).reduce((n,c)=>n+c.char_count,0);
      forecast.textContent='Estimated '+fmtBytes(chars/14/Ease.sourceSpeed()*(data.recipe.compress?8000:48000))+' for range before cache reuse';
    }
    predict();from.oninput=to.oninput=predict;
    btn('Manage all downloads',Ease.manager);
    for (let x of [from, to]) {
      x.min = 1;
      x.max = state.chapters.length;
    }
    btn(
      "Queue range",
      () => queue(+from.value - 1, +to.value - 1),
      box,
      "primary",
    );
    let ahead = select("Automatically prepare next", String(m.ahead || 0), [
      "0",
      "1",
      "2",
      "3",
      "5",
      "10",
    ]);
    ahead.onchange = () => {
      put("book." + b, { ...meta(b), ahead: +ahead.value });
      chapterChanged();
    };
    const clean = check(
      "Clear older audio, keeping previous chapter",
      m.cleanup,
    );
    clean.onchange = () => {
      if (
        clean.checked &&
        !confirm("Delete older cached audio automatically as you navigate?")
      )
        clean.checked = false;
      put("book." + b, { ...meta(b), cleanup: clean.checked });
    };
    section("Queue");
    const jobs = el("div");
    function show(list) {
      jobs.replaceChildren();
      if (!list.length) el("small", "No jobs yet", jobs);
      list.forEach((j) => {
        const t = Date.now(),
          old = rates[j.book_id];
        let eta = "";
        if (!old || j.completed < old.n)
          rates[j.book_id] = { n: j.completed, t };
        else if (j.status === "running" && j.completed > old.n)
          eta =
            " · ~" +
            Math.ceil(
              ((t - old.t) * (j.total - j.completed)) /
                (j.completed - old.n) /
                60000,
            ) +
            " min left";
        let row = el("section", "", jobs);
        el(
          "strong",
          state.books.find((x) => x.id === j.book_id)?.title ||
            state.book.title,
          row,
        );
        el(
          "small",
          j.status +
            " · " +
            j.completed +
            " / " +
            j.total +
            eta +
            " " +
            (j.error || ""),
          row,
        );
        if (["running", "queued"].includes(j.status))
          btn(
            "Pause",
            async () => {
              await api(endpoint("preload/cancel", j.book_id), {
                method: "POST",
              });
              refreshPreloadStatus();
              storage();
            },
            row,
          );
        else if (j.status !== "complete")
          btn(
            "Resume",
            async () => {
              let { job } = await api(endpoint("preload", j.book_id));
              await api(endpoint("preload", j.book_id), {
                method: "POST",
                json: job,
              });
              refreshPreloadStatus();
              storage();
            },
            row,
          );
      });
    }
    show(data.jobs);
    let timer = setInterval(async () => {
      if (!jobs.isConnected || !box.open) return clearInterval(timer);
      try {
        show((await api(endpoint("studio", b))).jobs);
      } catch {
        clearInterval(timer);
      }
    }, 3500);
    section("Chapter " + (ch + 1));
    hint(
      "Prepare it first. Export makes a separate MP3 and leaves your cache unchanged.",
    );
    const json = { ...base(), chapter: ch, segment: 0 };
    btn("Save MP3", async () => {
      report("Building MP3…");
      let blob = await api(endpoint("export", b), {
        method: "POST",
        json,
        blob: true,
      });
      download(blob, "VoxLeaf-" + (ch + 1) + ".mp3");
      report("Choose a location to save.");
    });
    btn("Save whole book as M4B", async () => {
      report("Encoding prepared chapters…");
      let blob = await api(endpoint("export?whole=true", b), {
        method: "POST",
        json,
        blob: true,
      });
      download(blob, "VoxLeaf.m4b");
      report("Choose a location to save.");
    });
    if (data.desktop)
      btn("Send to Android", async () => {
        if (
          !confirm(
            "Share only this prepared chapter and its bookmarks on your private network for 10 minutes? Keep the pairing key private.",
          )
        )
          return;
        let { address, key } = await api(endpoint("export?phone=true", b), {
          method: "POST",
          json,
        });
        panel("Android transfer");
        hint(
          "Use the same home Wi-Fi. Enter the address and key in VoxLeaf Pocket. To sync later start a new transfer for this chapter.",
        );
        el("h3", address);
        el("code", key).style.userSelect = "all";
        btn("Receive phone progress", async () => {
          let r = await api(endpoint("phone", b), { method: "POST" });
          if (!r.ready)
            return report("Send your position from the phone first.");
          if (
            !confirm(
              "Replace desktop progress with the phone position and add new phone bookmarks?",
            )
          )
            return;
          let p = r.position;
          const prior = (await api(endpoint("bookmarks", b))).bookmarks;
          for (let a of (p.marks || []).slice(0, 100))
            if (
              !prior.some(
                (v) =>
                  v.chapter === ch &&
                  v.segment === a.segment &&
                  v.note === a.note &&
                  v.seconds === a.seconds,
              )
            )
              await api(endpoint("bookmarks", b), {
                method: "POST",
                json: {
                  chapter: ch,
                  segment: a.segment,
                  seconds: a.seconds,
                  note: a.note,
                },
              });
          stopPlayback();
          await loadChapter(ch);
          state.segmentNumber = Math.max(
            0,
            Math.min(p.segment | 0, state.chapter.segments.length - 1),
          );
          state.resumeSeconds = Math.max(0, Number(p.seconds) || 0);
          updateHighlight(true);
          await saveProgress({ seconds: state.resumeSeconds });
          renderBookmarks();
          box.close();
        });
        btn("End transfer", async () => {
          await api(endpoint("phone?stop=true", b), { method: "POST" });
          box.close();
        });
      });
    section("Cached audio");
    for (const [k, size] of Object.entries(data.sizes)) {
      const name =
        state.books.find((x) => x.id === k)?.title || state.book.title;
      hint(name + " · " + fmtBytes(size));
      btn("Clear audio only", async () => {
        if (
          confirm(
            "Clear cached audio for " +
              name +
              "? Your original book and bookmarks will remain.",
          )
        ) {
          await api(endpoint("cache", k), { method: "DELETE" });
          clearAudioAhead();
          refreshPreloadStatus();
          storage();
        }
      });
    }
  }
  function applyReading() {
    let p = pref();
    for (let k of ["pages", "rule", "dim"]) content.classList.toggle(k, !!p[k]);
    content.classList.remove("fade");
    if (p.fade) {
      void content.offsetWidth;
      content.classList.add("fade");
    }
    for (let [k, v] of Object.entries({
      face: p.face || "inherit",
      lead: p.lead || 1.8,
      track: (p.track || 0) + "px",
      margin: (p.margin || 0) + "%",
      gap: (p.gap ?? 1) + "em",
      art: p.art ? 'url("' + p.art + '")' : "none",
      alpha: p.alpha ?? 0.2,
      blur: (p.blur || 0) + "px",
      bright: p.bright ?? 1,
    }))
      paper.style.setProperty("--" + k, v);
  }
  function reading() {
    panel("Reading & ambience");
    const p = pref(),
      change = (k, v) => {
        p[k] = v;
        put("reader", p);
        applyReading();
      };
    let f = field("Font family", p.face);
    f.placeholder = "Georgia or installed font";
    f.onchange = () => change("face", f.value);
    for (let [k, n, v, min, max, step] of [
      ["lead", "Line height", 1.8, 1, 3, 0.1],
      ["track", "Letter spacing", 0, -1, 6, 0.2],
      ["gap", "Paragraph spacing", 1, 0, 3, 0.1],
      ["margin", "Margins %", 0, 0, 24, 1],
    ])
      range(n, p[k] ?? v, min, max, step, (x) => change(k, x));
    for (let [k, n] of Object.entries({
      pages: "Facing pages on wide screens",
      dim: "Dim surrounding paragraphs",
      rule: "Reading ruler",
      fade: "Chapter fade",
      words: "Follow spoken words",
    })) {
      let c = check(n, p[k]);
      c.onchange = () => {
        change(k, c.checked);
        if (k === "words") clearWord();
      };
    }
    section("Background");
    imageInput("Photo", 1400, (v) => change("art", v));
    btn("Remove image", () => change("art", ""));
    for (let [k, n, v, min, max, step] of [
      ["alpha", "Opacity", 0.2, 0, 1, 0.05],
      ["blur", "Blur", 0, 0, 20, 1],
      ["bright", "Brightness", 1, 0.1, 2, 0.05],
    ])
      range(n, p[k] ?? v, min, max, step, (x) => change(k, x));
    section("Ambience");
    let a = select("Sound", ambient?.kind || "Off", [
      "Off",
      "Rain",
      "Ocean",
      "Fireplace",
      "Forest",
    ]);
    a.onchange = () => ambience(a.value);
    range("Volume", p.noise ?? 0.12, 0, 0.6, 0.01, (v) => {
      change("noise", v);
      if (ambient) ambient.g.gain.value = v;
    });
    section("Equalizer");
    for (let k of ["Bass", "Mid", "Treble"])
      range(k, p[k] || 0, -10, 10, 1, (v) => {
        change(k, v);
        equalize();
      });
  }
  function context() {
    ctx ??= new AudioContext();
    ctx.resume();
    return ctx;
  }
  function equalize() {
    let c = context(),
      p = pref();
    if (!filters) {
      let src = c.createMediaElementSource(audio);
      filters = [120, 1200, 5400].map((hz, i) => {
        let f = c.createBiquadFilter();
        f.type = ["lowshelf", "peaking", "highshelf"][i];
        f.frequency.value = hz;
        src.connect(f);
        src = f;
        return f;
      });
      src.connect(c.destination);
    }
    filters.forEach(
      (f, i) => (f.gain.value = p[["Bass", "Mid", "Treble"][i]] || 0),
    );
  }
  function ambience(kind) {
    ambient?.src.stop();
    ambient = null;
    if (kind === "Off") return;
    let c = context(),
      src = c.createBufferSource(),
      g = c.createGain(),
      buf = c.createBuffer(1, 12 * c.sampleRate, c.sampleRate),
      d = buf.getChannelData(0),
      a = 0,
      crackle = 0;
    for (let i = 0; i < d.length; i++) {
      let n = Math.random() - 0.5,
        t = i / c.sampleRate;
      a = a * 0.97 + n * 0.16;
      crackle = Math.random() < 0.0004 ? 1 : crackle * 0.994;
      d[i] =
        kind === "Rain"
          ? n * 0.35 + a
          : kind === "Ocean"
            ? a * 2 * (0.6 - 0.4 * Math.cos((t * Math.PI) / 3))
            : kind === "Forest"
              ? a * 0.6 +
                0.09 *
                  Math.sin(12500 * t + 50 * Math.sin(t * 32)) *
                  Math.pow(Math.max(0, Math.sin((t * Math.PI) / 2)), 36)
              : a * 0.75 + n * crackle;
    }
    src.buffer = buf;
    src.loop = true;
    g.gain.value = pref().noise ?? 0.12;
    src.connect(g).connect(c.destination);
    src.start();
    ambient = { src, g, kind };
  }
  function clearWord() {
    CSS.highlights?.delete("spoken");
  }
  function highlight(p, start, end, c) {
    if (
      !p?.firstChild ||
      end > p.textContent.length ||
      start < 0 ||
      !CSS.highlights
    )
      return;
    let r = new Range();
    r.setStart(p.firstChild, start);
    r.setEnd(p.firstChild, end);
    if (!CSS.highlights.has(c)) CSS.highlights.set(c, new Highlight());
    CSS.highlights.get(c).add(r);
  }
  function paintNotes() {
    clearWord();
    for (let c of ["lemon", "mint", "rose"]) CSS.highlights?.delete(c);
    for (let a of get("notes." + id(), []))
      if (a.ch === state.chapterNumber)
        highlight(content.children[a.p], a.i, a.i + a.text.length, a.color);
  }
  function notes() {
    panel("Highlights & notes");
    const k = "notes." + id(),
      all = get(k, []);
    hint("Select text within one paragraph to highlight or look up a word.");
    all.forEach((a, i) => {
      let row = el("section");
      el("strong", "Chapter " + (a.ch + 1) + " · " + a.text, row);
      hint(a.note);
      btn(
        "Go to text",
        async () => {
          box.close();
          stopPlayback();
          await loadChapter(a.ch);
          state.segmentNumber =
            state.chapter.segments.find((x) => x.paragraph_index === a.p)
              ?.number || 0;
          updateHighlight(true);
          saveProgress({ seconds: 0 });
        },
        row,
      );
      btn(
        "Edit note",
        () => {
          a.note = prompt("Note", a.note) ?? a.note;
          put(k, all);
          notes();
        },
        row,
      );
      btn(
        "Remove",
        () => {
          all.splice(i, 1);
          put(k, all);
          paintNotes();
          notes();
        },
        row,
      );
    });
  }
  let noteBtn = btn(
    "Highlight / define",
    () => {
      const s = savedSelection;
      if (!s) return;
      panel("Selected text");
      hint(s.text);
      let color = select("Highlight", "lemon", ["lemon", "mint", "rose"]),
        n = field("Note", "", "textarea");
      btn("Save highlight", () => {
        let k = "notes." + id();
        put(k, [...get(k, []), { ...s, color: color.value, note: n.value }]);
        paintNotes();
        box.close();
      });
      if (/^[\p{L}'-]{1,45}$/u.test(s.text.trim()))
        btn("Look up on Wiktionary ↗", () => {
          if (confirm("Open this word on Wiktionary in your browser?"))
            native("define?word=" + encodeURIComponent(s.text.trim()));
        });
      noteBtn.hidden = true;
    },
    document.body,
    "vx-btn",
  );
  noteBtn.id = "vxNote";
  noteBtn.hidden = true;
  document.addEventListener("selectionchange", () => {
    let s = getSelection();
    noteBtn.hidden = true;
    if (s.isCollapsed || !s.rangeCount || box.open) return;
    let r = s.getRangeAt(0),
      p = r.startContainer.parentElement;
    if (
      !p ||
      p.parentElement !== content ||
      r.endContainer !== r.startContainer ||
      s.toString().length > 2500
    )
      return;
    savedSelection = {
      ch: state.chapterNumber,
      p: +p.dataset.paragraph,
      i: r.startOffset,
      text: s.toString(),
    };
    noteBtn.hidden = false;
  });
  for (let direction of [-1, 1]) {
    const b = btn(
      direction < 0 ? "−15s" : "+15s",
      () => skipTime(direction * (pref().skip || 15)),
      $(".player-controls"),
      "vx-skip",
    );
    b.dataset.vx = direction;
    if (direction < 0) b.parentElement.prepend(b);
  }
  function refreshSkip() {
    for (let b of $$(".vx-skip"))
      b.textContent =
        (+b.dataset.vx < 0 ? "−" : "+") + (pref().skip || 15) + "s";
  }
  const timeBox = el("div", "", $(".reader-side"));
  timeBox.className = "vxTimeline";
  $(".preload-panel").before(timeBox);
  let timeText = el("small", "", timeBox),
    seek = el("input", "", timeBox);
  seek.type = "range";
  seek.min = 0;
  seek.ariaLabel = "Chapter passage";
  seek.onchange = () => jumpSegment(+seek.value - state.segmentNumber);
  btn("Listening tools", tools, $(".reader-top-actions"), "vx-btn");
  btn("Tools", tools, $(".focus-actions"), "vx-btn");
  btn("Return", () => native("mini"), document.body, "vx-btn").id = "vxExit";
  function timeline() {
    if (!state.chapter) return;
    if (original()) {
      timeText.textContent = comic()
        ? "Page " + (state.chapterNumber + 1) + " of " + state.chapters.length
        : "Original recording";
      seek.hidden = true;
      return 0;
    }
    seek.hidden = false;
    let i = state.segmentNumber,
      list = state.chapter.segments,
      s = list[i];
    if (!s) return;
    seek.max = list.length - 1;
    seek.value = i;
    let fraction = audio.duration ? audio.currentTime / audio.duration : 0;
    const left =
        list.slice(i + 1).reduce((a, b) => a + b.text.length, 0) +
        s.text.length * (1 - fraction),
      total =
        left +
        state.chapters
          .slice(state.chapterNumber + 1)
          .reduce((a, b) => a + b.char_count, 0);
    let fmt = (n) => {
      const m = Math.ceil(n / 850 / state.speed);
      return (m >= 60 ? Math.floor(m / 60) + "h " : "") + (m % 60) + "m";
    };
    timeText.textContent =
      "About " + fmt(left) + " in chapter · " + fmt(total) + " in book";
    return total;
  }
  function boundaryHere() {
    let a = state.chapter?.segments,
      i = state.segmentNumber;
    return (
      a &&
      ((boundary === "chapter" && i + 1 === a.length) ||
        (boundary === "paragraph" &&
          a[i]?.paragraph_index !== a[i + 1]?.paragraph_index))
    );
  }
  audio.addEventListener("timeupdate", () => {
    if (!state.book || !state.chapter || !audio.duration || original()) return;
    const s = state.chapter.segments[state.segmentNumber];
    if (!s) return;
    clearWord();
    if (pref().words) {
      const p = content.children[s.paragraph_index];
      if (p) {
        let offset = 0;
        for (let v of state.chapter.segments) {
          if (v.number >= s.number) break;
          if (v.paragraph_index === s.paragraph_index) offset += v.text.length;
        }
        const start = p.textContent.indexOf(s.text, offset),
          pos = (audio.currentTime / audio.duration) * s.text.length;
        if (start >= 0) {
          let words = [...s.text.matchAll(/\S+/g)],
            ticks = state.ticks || [],
            w;
          if (ticks.length)
            w =
              words[
                Math.max(
                  0,
                  Math.floor(
                    (ticks.findLastIndex((t) => t <= audio.currentTime * 1000) *
                      words.length) /
                      ticks.length,
                  ),
                )
              ];
          else w = words.find((m) => m.index + m[0].length >= pos);
          if (w)
            highlight(
              p,
              start + w.index,
              start + w.index + w[0].length,
              "spoken",
            );
        }
      }
    }
    if (boundaryHere() || sleepAt) {
      let seconds = boundaryHere()
        ? audio.duration - audio.currentTime
        : (sleepAt - Date.now()) / 1000;
      audio.volume =
        +$("#reader-volume").value * Math.max(0, Math.min(1, seconds / 6));
    }
  });
  function nap(ms = 0, end = "") {
    sleepAt = ms ? Date.now() + ms : 0;
    boundary = end;
    audio.volume = +$("#reader-volume").value;
  }
  function shouldStop() {
    if (!boundaryHere()) return false;
    nap();
    toast("Sleep timer finished");
    return true;
  }
  function playback() {
    panel("Sleep & playback");
    const p = pref();
    const skip = select("Skip seconds", String(p.skip || 15), [
      "10",
      "15",
      "30",
      "60",
    ]);
    skip.onchange = () => {
      put("reader", { ...pref(), skip: +skip.value });
      refreshSkip();
    };
    const rewind = check("Rewind 8 seconds after a minute paused", p.rewind);
    rewind.onchange = () =>
      put("reader", { ...pref(), rewind: rewind.checked });
    section("Sleep timer");
    for (let m of [10, 20, 30, 60])
      btn(m + " min", () => {
        sleepTimer(m);
        box.close();
      });
    for (let end of ["paragraph", "chapter"])
      btn("End of " + end, () => {
        sleepTimer(0);
        nap(0, end);
        box.close();
        toast("Stopping after this " + end);
      });
    btn("Cancel timer", () => {
      sleepTimer(0);
      box.close();
    });
    section("Hands free");
    hint(
      "Optional local microphone listening in five-second windows while this book is open. Say “Hey VoxLeaf” and the command together. Requires Whisper.",
    );
    btn(wake ? "Stop listening" : "Enable Hey VoxLeaf", () => {
      if (!state.config.local_stt_ready)
        throw Error("Install local Whisper first.");
      wake = !wake;
      $("#reader-mic").toggleAttribute("data-wake", wake);
      box.close();
      if (wake) listen();
    });
    hint(
      "Try “Skip ahead thirty seconds”, “Prepare next five chapters”, “Go to last bookmark”, “Change narrator to Heart”, “Bookmark note …”, “Time left” or “Full screen”.",
    );
  }
  async function listen() {
    if (!wake || !id() || !state.config.local_stt_ready) return;
    if (!state.voiceRecording) {
      await voiceCommand(true);
      if (!state.voiceRecording) {
        wake = false;
        $("#reader-mic").removeAttribute("data-wake");
        return;
      }
    }
    setTimeout(listen, 6000);
  }
  function skipTime(sec) {
    if(Ease.local())return Ease.skip(sec);
    if (!audio.duration || state.playbackType !== "audio")
      return jumpSegment(Math.sign(sec));
    if (original()) {
      audio.currentTime = Math.min(
        audio.duration,
        Math.max(0, audio.currentTime + sec),
      );
      saveProgress({ seconds: audio.currentTime });
      return;
    }
    const t = audio.currentTime + sec;
    if (t >= audio.duration || t < 0) return jumpSegment(Math.sign(sec));
    audio.currentTime = t;
    saveProgress({ seconds: t });
  }
  function number(s, def) {
    let m = s.match(
      /\d+|\b(?:one|two|three|four|five|ten|fifteen|twenty|thirty|sixty)\b/,
    );
    return m ? chapterRequest("chapter " + m[0], []) + 1 : def;
  }
  async function command(t) {
    if (/prepare|preload|download/.test(t) && /chapter/.test(t)) {
      await queue(state.chapterNumber + 1, state.chapterNumber + number(t, 5));
      return true;
    }
    if (/skip ahead|forward|rewind|go back/.test(t) && /second/.test(t)) {
      skipTime(number(t, 15) * (/rewind|back/.test(t) ? -1 : 1));
      return true;
    }
    if (/last bookmark/.test(t)) {
      $(".bookmark-entry button")?.click();
      return true;
    }
    if (/bookmark (note|this)/.test(t)) {
      await addBookmark(t.replace(/^.*?bookmark (note|this)\s*/, ""));
      return true;
    }
    if (/(voice|narrator) to /.test(t)) {
      let n = t
          .split(" to ")
          .pop()
          .replace(/[^a-z]/g, ""),
        option = [...$("#reader-voice").options].find(
          (o) =>
            o.value.startsWith("local:") &&
            o.value.replace("local:", "").replace("_", "").endsWith(n),
        );
      if (!option) throw Error("No matching local voice.");
      $("#reader-voice").value = option.value;
      $("#reader-voice").dispatchEvent(new Event("change"));
      return true;
    }
    if (/speed|times|\dx\b/.test(t) && /\d|point/.test(t)) {
      let v = /one point five/.test(t)
        ? 1.5
        : Number(t.match(/\d+(?:\.\d+)?/)?.[0]);
      if (v >= 0.5 && v <= 2) {
        let e = $("#reader-speed");
        e.value = v;
        e.oninput({ target: e });
        e.onchange();
        return true;
      }
    }
    if (/sleep/.test(t)) {
      sleepTimer(number(t, 30));
      return true;
    }
    if (/time left|how (much|long).*left/.test(t)) {
      timeline();
      toast(timeText.textContent);
      return true;
    }
    if (/full ?screen|immersive/.test(t)) {
      if (document.fullscreenElement) document.exitFullscreen();
      else native("focus");
      return true;
    }
    return false;
  }
  function journal() {
    panel("Listening journal");
    let stats = get("days"),
      days = Object.keys(stats),
      total = days.reduce((n, k) => n + stats[k].seconds, 0),
      words = days.reduce((n, k) => n + stats[k].words, 0),
      streak = 0,
      done = state.books.filter((b) => status(b) === "Completed").length;
    while (stats[day(streak)]) streak++;
    section(
      (total / 3600).toFixed(1) +
        " h · " +
        done +
        " finished · " +
        streak +
        " day streak",
    );
    hint(
      "~" +
        Math.floor(words).toLocaleString() +
        " words heard · " +
        state.books.filter((b) => meta(b.id).star).length +
        " favorites",
    );
    let goal = field("Daily goal in minutes", get("goal", 30), "number");
    goal.min = 1;
    goal.onchange = () => put("goal", Math.max(1, +goal.value));
    let mins = (stats[day()]?.seconds || 0) / 60;
    hint(
      Math.floor(mins) +
        " minutes today" +
        (mins >= +goal.value ? " · Goal met ✓" : ""),
    );
    if (id() && state.chapter?.segments[state.segmentNumber])
      hint(
        "Estimated " +
          Math.ceil(timeline() / 850 / state.speed / +goal.value) +
          " days left at your goal",
      );
    const period = select("Listening minutes", "7", ["7", "30"]),
      chart = el("div");
    chart.style = "display:flex;align-items:end;height:110px;gap:4px";
    period.onchange = () => {
      chart.replaceChildren();
      let a = Array.from(
        { length: +period.value },
        (_, i) => (stats[day(+period.value - i - 1)]?.seconds || 0) / 60,
      );
      a.forEach((v, i) => {
        let x = el("div", "", chart);
        x.style =
          "flex:1;background:#85b365;border-radius:4px;height:" +
          Math.max(2, (v / Math.max(1, ...a)) * 100) +
          "%";
        x.title = day(a.length - 1 - i) + " · " + Math.round(v) + " min";
      });
    };
    period.onchange();
    const yr = day().slice(0, 4),
      year = days.filter((d) => d.startsWith(yr));
    section(yr + " · Your year in books");
    hint(
      year.length +
        " active days · " +
        (year.reduce((a, d) => a + stats[d].seconds, 0) / 3600).toFixed(1) +
        " hours",
    );
    hint(
      [
        total ? "First listen" : "",
        streak >= 7 ? "Seven-day streak" : "",
        total >= 3600 ? "Hour club" : "",
        done ? "First finish" : "",
      ]
        .filter(Boolean)
        .join(" · "),
    );
    section("Recently played");
    for (let h of get("history", []))
      if (state.books.some((b) => b.id === h.id))
        btn(h.title + " · " + h.name, async () => {
          box.close();
          await openBook(h.id);
          stopPlayback();
          await loadChapter(h.ch);
          state.segmentNumber = h.i;
          state.resumeSeconds = h.t;
          updateHighlight(true);
        });
  }
  setInterval(() => {
    if (!id() || !state.chapter) return;
    timeline();
    if (!state.playing) return;
    let d = get("days"),
      v = (d[day()] ??= { seconds: 0, words: 0 });
    v.seconds++;
    v.words += audio.duration
      ? (state.chapter.segments[state.segmentNumber]?.text.split(/\s+/)
          .length || 0) / audio.duration
      : 2.5 * state.speed;
    if (v.seconds % 5 === 1) {
      const h = {
        id: id(),
        title: state.book.title,
        name: state.chapter.chapter.title,
        ch: state.chapterNumber,
        i: state.segmentNumber,
        t: audio.currentTime,
      };
      put(
        "history",
        [
          h,
          ...get("history", []).filter((x) => x.id !== h.id || x.ch !== h.ch),
        ].slice(0, 30),
      );
    }
    put("days", d);
  }, 1000);
  audio.addEventListener("pause", () => (pausedAt = Date.now()));
  audio.addEventListener("loadedmetadata", () => (pausedAt = 0));
  audio.addEventListener("play", () => {
    if (pausedAt && Date.now() - pausedAt > 60000 && pref().rewind)
      audio.currentTime = Math.max(0, audio.currentTime - 8);
    pausedAt = 0;
    const p = pref();
    if (p.Bass || p.Mid || p.Treble) equalize();
  });
  for (let [k, f] of Object.entries({
    play: () => !state.playing && togglePlayback(),
    pause: pausePlayback,
    previoustrack: () => jumpSegment(-1),
    nexttrack: () => jumpSegment(1),
    seekforward: () => skipTime(pref().skip || 15),
    seekbackward: () => skipTime(-(pref().skip || 15)),
  }))
    try {
      navigator.mediaSession?.setActionHandler(k, f);
    } catch {}
  document.addEventListener("keydown", (e) => {
    if (!id() || box.open || e.target.matches("input,select,textarea")) return;
    if(e.defaultPrevented)return;
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      if (content.classList.contains("pages"))
        content.scrollBy({
          left: content.clientWidth * (e.key === "ArrowRight" ? 1 : -1),
        });
      else skipTime((pref().skip || 15) * (e.key === "ArrowRight" ? 1 : -1));
    }
  });
  return {
    box,btn,panel,hint,el,section,check,field,select,range,report,meta,get,put,edit,sort,series,filter,applyReading,native,
    erase,
    original,
    playOriginal,
    books,
    decorate,
    chapterChanged,
    command,
    nap,
    shouldStop,
    skipTime,
    tools,
    storage,
    sound,
    reading,
    journal,
    release() {
      wake = false;
      $("#reader-mic").removeAttribute("data-wake");
      ambience("Off");
      if (state.sleepTimeout) clearTimeout(state.sleepTimeout);
      noteBtn.hidden = true;
      savedSelection = null;
      box.close();
      box.replaceChildren();
      clearTimeout(autoTimer);
      clearWord();
      nap();
    },
    isAwake: () => wake,
  };
})();

document.documentElement.dataset.studioReady = "1.4.2";
