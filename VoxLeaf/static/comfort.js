"use strict";
const Ease = (() => {
  const {
    btn,
    el,
    box,
    panel,
    hint,
    section,
    check,
    field,
    select,
    range,
    report,
    meta,
    get,
    put,
    edit,
    sort,
    series,
    filter,
    native,
  } = Studio;
  const audio = $("#audio-element"),
    slider = $("#player-seek"),
    paper = $("#reading-paper"),
    content = $(".reading-content"),
    root = document.documentElement,
    bar = $("#player-bar");
  const id = () => state.book?.id,
    path = (suffix, b = id()) =>
      "/api/books/" + encodeURIComponent(b) + "/" + suffix,
    post = (url, json = {}) => api(url, { method: "POST", json }),
    prefs = () => get("comfort"),
    bookPref = () => get("personal." + id()),
    savePref = (values) => put("comfort", { ...prefs(), ...values }),
    personal = (values) =>
      put("personal." + id(), { ...bookPref(), ...values });
  let measured = {},
    offsets = [],
    lengths = [],
    target = null,
    revision = 0,
    dragging = false,
    source = 1,
    manual = false,
    loadingVoice = 0,
    scrollTimer,
    bookReturn,
    previousTime = 0;
  const local = () =>
    !!state.book && state.voice?.startsWith("local:") && !Studio.original();
  const sourceSpeed = () => (local() ? source : state.speed),
    rate = () => state.speed / sourceSpeed();
  let bubble = el("div", "", $(".player-timeline"));
  bubble.id = "seek-preview";
  bubble.hidden = true;
  slider.step = ".05";
  function rebuild() {
    let total = 0;
    offsets = [];
    lengths = [];
    for (let s of state.chapter?.segments || []) {
      offsets.push(total);
      const seconds =
        measured[s.number] || Math.max(1.2, s.text.length / 14 / source);
      lengths.push(seconds);
      total += seconds;
    }
    offsets.push(total);
  }
  function position(t) {
    let i = offsets.findIndex((v, n) => n > 0 && v > t) - 1;
    if (i < 0) i = lengths.length - 1;
    return [i, Math.min(0.9999, Math.max(0, (t - offsets[i]) / lengths[i]))];
  }
  function now() {
    return (
      (offsets[state.segmentNumber] || 0) +
      (state.resumeSeconds || audio.currentTime || 0)
    );
  }
  function tick() {
    if (!local() || !lengths.length || dragging) return;
    const i = state.segmentNumber;
    if (
      audio.duration &&
      Number.isFinite(audio.duration) &&
      audio.readyState &&
      i < lengths.length &&
      Math.abs((measured[i] || 0) - audio.duration) > 0.001
    ) {
      measured[i] = audio.duration;
      rebuild();
    }
    const total = offsets.at(-1),
      elapsed = Math.min(total, now());
    slider.disabled = false;
    slider.max = total;
    slider.value = elapsed;
    const approximate = Object.keys(measured).length < lengths.length;
    $("#player-elapsed").textContent = fmtTime(elapsed / rate());
    $("#player-duration").textContent =
      (approximate ? "~" : "") + fmtTime(total / rate());
    slider.ariaLabel = "Chapter position";
    slider.setAttribute(
      "aria-valuetext",
      fmtTime(elapsed / rate()) + " of " + fmtTime(total / rate()),
    );
    root.style.setProperty("--chapter-done", (100 * elapsed) / total + "%");
    if (
      state.playing &&
      !manual &&
      prefs().follow !== false &&
      state.ticks?.length &&
      Math.abs(audio.currentTime - previousTime) > 0.6
    ) {
      previousTime = audio.currentTime;
      followLine();
    }
  }
  function preview(t) {
    if (!local() || !lengths.length) return;
    const [i, f] = position(t),
      s = state.chapter.segments[i],
      pieces = s.text.split(/(?<=[.!?])\s+/);
    let left = s.text.length * f;
    const part =
      pieces.find((v) => (left -= v.length + 1) < 0) || pieces.at(-1);
    bubble.textContent = fmtTime(t / rate()) + " · " + part.slice(0, 185);
    bubble.hidden = false;
  }
  slider.addEventListener("pointermove", (e) => {
    const r = slider.getBoundingClientRect();
    preview(Math.max(0, (e.clientX - r.left) / r.width) * +slider.max);
  });
  slider.addEventListener("pointerdown", () => (dragging = true));
  for (const ev of ["pointerup", "pointercancel", "blur", "pointerleave"])
    slider.addEventListener(ev, () => {
      bubble.hidden = true;
      if (ev !== "pointerleave") dragging = false;
    });
  window.addEventListener("pointerup", () => (dragging = false));
  async function move(i, f, play = true, wordIndex = null) {
    const b = id();
    manual = false;
    stopPlayback();
    state.segmentNumber = i;
    target = { b, ch: state.chapterNumber, i, f, wordIndex };
    state.resumeSeconds = f * (lengths[i] || 0);
    updateHighlight(true);
    tick();
    if (play) await playCurrent();
    else await saveProgress({ seconds: state.resumeSeconds });
  }
  async function seek(t) {
    dragging = false;
    bubble.hidden = true;
    if (!lengths.length) return;
    const [i, f] = position(t);
    if (i === state.segmentNumber && audio.duration) {
      audio.currentTime = f * audio.duration;
      state.resumeSeconds = 0;
      tick();
      return saveProgress({ seconds: audio.currentTime });
    }
    return move(i, f, state.playing || state.busy);
  }
  function skip(sec) {
    return seek(
      Math.max(0, Math.min(offsets.at(-1) - 0.05, now() + sec * rate())),
    );
  }
  function applyTarget(a, s, ticket) {
    const t = target;
    target = null;
    if (
      !t ||
      t.b !== id() ||
      t.ch !== state.chapterNumber ||
      t.i !== state.segmentNumber
    )
      return;
    const count = s.text.match(/\S+/g)?.length || 1,
      ts = state.ticks || [];
    let exact =
      t.wordIndex != null && ts.length
        ? ts[Math.floor((t.wordIndex * ts.length) / count)] / 1000
        : null;
    state.resumeSeconds = 0;
    const jump = () => {
      if (ticket !== state.generation || !Number.isFinite(a.duration)) return;
      a.currentTime = Math.min(
        Math.max(0, a.duration - 0.05),
        exact ?? a.duration * t.f,
      );
      saveProgress({ seconds: a.currentTime });
      tick();
    };
    if (a.readyState) jump();
    else a.addEventListener("loadedmetadata", jump, { once: true });
  }
  function caret(e, p) {
    const r = document.caretRangeFromPoint?.(e.clientX, e.clientY);
    if (!r || !p.contains(r.startContainer) || !r.startContainer.textContent)
      return;
    let off = r.startOffset;
    const txt = p.textContent;
    if (!/\S/.test(txt[off] || "") && off) off--;
    if (!/\S/.test(txt[off] || "")) return;
    let start = 0;
    for (const s of state.chapter.segments.filter(
      (s) => s.paragraph_index === +p.dataset.paragraph,
    )) {
      const end = start + s.text.length;
      if (off < end) {
        const words = [...s.text.matchAll(/\S+/g)],
          i = words.findIndex((w) => w.index + w[0].length > off - start);
        if (i < 0) return;
        let w = words[i],
          range = new Range();
        range.setStart(p.firstChild, start + w.index);
        range.setEnd(p.firstChild, start + w.index + w[0].length);
        if (
          ![...range.getClientRects()].some(
            (rect) =>
              e.clientX >= rect.left - 2 &&
              e.clientX <= rect.right + 2 &&
              e.clientY >= rect.top - 4 &&
              e.clientY <= rect.bottom + 4,
          )
        )
          return;
        return { s, w, i };
      }
      start = end + 1;
    }
  }
  function word(e, p) {
    if (!local() || !getSelection().isCollapsed) return false;
    const hit = caret(e, p);
    if (!hit) return true;
    move(hit.s.number, hit.w.index / hit.s.text.length, true, hit.i);
    return true;
  }
  function speed() {
    audio.preservesPitch = true;
    audio.playbackRate = Studio.original() ? state.speed : rate();
    tick();
  }
  async function changeVoice(value) {
    const n = ++loadingVoice,
      old = state.voice,
      b = id(),
      ch = state.chapterNumber,
      i = state.segmentNumber;
    const was = state.playing;
    if (was && value.startsWith("local:") && local()) {
      const language = $("#reader-voice").selectedOptions[0]?.dataset.language;
      $("#reader-voice").value = old;
      try {
        toast("Preparing the new voice…");
        await api(path("audio"), {
          method: "POST",
          blob: true,
          json: {
            chapter: ch,
            segment: i,
            voice: value,
            language,
            speed: source,
            pitch: 0,
          },
        });
      } catch (error) {
        toast(error.message, "error");
        return;
      }
      if (n !== loadingVoice || id() !== b || old !== state.voice) return;
    }
    const play = state.playing,
      f = audio.duration
        ? audio.currentTime / audio.duration
        : (state.resumeSeconds || 0) / (lengths[state.segmentNumber] || 1);
    stopPlayback();
    $("#reader-voice").value = value;
    state.voice = value;
    updateVoiceInfo();
    refresh();
    saveBookSettings();
    refreshPreloadStatus();
    if (play && local()) await move(state.segmentNumber, f);
    else if (play) playCurrent();
    else if (local() && f > 0) await move(state.segmentNumber, f, false);
  }
  async function refresh() {
    const rev = ++revision;
    measured = {};
    rebuild();
    const opts = [...$("#reader-chapter-select").options];
    for (const o of opts) {
      o.dataset.title ??= o.text;
      o.text = o.dataset.title;
    }
    if (!local() || !state.chapter) return;
    tick();
    try {
      let [r, { job }] = await Promise.all([
        post(path("timeline"), {
          chapter: state.chapterNumber,
          segment: 0,
          voice: state.voice,
          language: selectedVoiceLanguage(),
          speed: source,
        }),
        api(path("preload")),
      ]);
      if (rev !== revision || !local()) return;
      measured = { ...r.times, ...measured };
      rebuild();
      tick();
      const done = new Set(r.ready),
        partial = new Set(r.partial);
      for (const [i, o] of opts.entries()) {
        let pending =
          job &&
          ["running", "queued"].includes(job.status) &&
          job.voice === state.voice &&
          (job.chapter == null ||
            (i >= job.chapter && i <= (job.end_chapter ?? job.chapter)));
        o.text =
          (done.has(i)
            ? "🟢 "
            : pending
              ? "🟡 "
              : partial.has(i)
                ? "◐ "
                : "⚪ ") + o.dataset.title;
      }
    } catch (e) {
      console.warn(e.message);
    }
  }
  let bufferTicket = 0;
  async function buffer() {
    const token = ++bufferTicket,
      version = state.audioAheadVersion;
    let i = state.segmentNumber,
      ch = state.chapterNumber,
      list = state.chapter,
      seconds = 0;
    const keep = new Set();
    for (let k = 0; k < 32 && seconds < 150 * rate(); k++) {
      if (++i >= list.segments.length) {
        if (++ch >= state.chapters.length) break;
        i = 0;
        try {
          list = await chapterData(ch);
        } catch {
          break;
        }
      }
      if (
        token !== bufferTicket ||
        version !== state.audioAheadVersion ||
        !state.playing
      )
        return;
      const key = audioPositionKey(ch, i);
      keep.add(key);
      for (let [old, v] of state.audioAhead)
        if (
          !keep.has(old) &&
          !old.startsWith(id() + "|" + ch + "|") &&
          !old.startsWith(id() + "|" + (ch + 1) + "|")
        ) {
          if (v.url) URL.revokeObjectURL(v.url);
          state.audioAhead.delete(old);
        }
      warmAudio(ch, i);
      let entry = state.audioAhead.get(key);
      if (!entry || !(await entry.promise)) break;
      if (token !== bufferTicket || version !== state.audioAheadVersion) return;
      seconds += Math.max(1, list.segments[i].text.length / 14 / source);
    }
    if (token === bufferTicket)
      for (let [key, v] of state.audioAhead)
        if (!keep.has(key)) {
          if (v.url) URL.revokeObjectURL(v.url);
          state.audioAhead.delete(key);
        }
  }
  const back = btn(
    "↳ Return to narration",
    () => {
      manual = false;
      $(".reading-content p.active-paragraph")?.scrollIntoView({
        block: "center",
        behavior: "smooth",
      });
      back.hidden = true;
    },
    document.body,
    "vx-btn",
  );
  back.id = "return-audio";
  back.hidden = true;
  function center(p) {
    if (p && !manual && prefs().follow !== false)
      p.scrollIntoView({
        block: "center",
        inline: "nearest",
        behavior: "smooth",
      });
  }
  function followLine() {
    let r = CSS.highlights?.get("spoken")?.values().next().value;
    if (!r) return;
    let b = r.getBoundingClientRect(),
      y = b.y + b.height / 2,
      ideal = (innerHeight - bar.offsetHeight) / 2;
    if (Math.abs(y - ideal) > Math.max(60, innerHeight * 0.15)) {
      const delta = y - ideal;
      if (content.classList.contains("pages")) center($(".active-paragraph"));
      else if (root.classList.contains("immersed"))
        paper.scrollBy({ top: delta, behavior: "smooth" });
      else window.scrollBy({ top: delta, behavior: "smooth" });
    }
  }
  for (let name of ["wheel", "touchmove", "pointerdown"])
    document.addEventListener(
      name,
      (e) => {
        if (
          !id() ||
          !state.playing ||
          e.target.closest("#listening-studio,#player-bar,dialog,button,input")
        )
          return;
        if (
          name === "pointerdown" &&
          e.clientX < document.documentElement.clientWidth - 16
        )
          return;
        manual = true;
        back.hidden = false;
      },
      { passive: true },
    );
  function remember() {
    if (!id() || !state.chapter || state.lastView !== "reader") return;
    let lo = 0,
      hi = content.children.length;
    while (lo < hi) {
      let mid = (lo + hi) >> 1;
      if (content.children[mid].getBoundingClientRect().bottom > 100) hi = mid;
      else lo = mid + 1;
    }
    const item = content.children[lo];
    if (item)
      put("scroll." + id(), {
        ch: state.chapterNumber,
        p: item.dataset.paragraph,
        y: item.getBoundingClientRect().top,
      });
  }
  function onScroll() {
    if (!id() || state.lastView !== "reader") return;
    clearTimeout(scrollTimer);
    scrollTimer = setTimeout(remember, 260);
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  paper.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("pagehide", remember);
  function opened() {
    source = bookPref().recording || Math.min(2, state.speed);
    personal({ recording: source });
    put("restoreBook", id());
    manual = false;
    const last = get("lastEntry." + id(), 0);
    bookReturn = last && Date.now() - last > 3 * 86400000;
    put("lastEntry." + id(), Date.now());
  }
  function restore() {
    picks.clear();
    selecting = false;
    applyPrefs();
    const b = get("restoreBook", "");
    if (
      location.pathname === "/" &&
      prefs().restore !== false &&
      state.books.some((x) => x.id === b) &&
      !state.book
    )
      openBook(b);
  }
  function afterOpen() {
    const b = id(),
      m = get("scroll." + b);
    applyPrefs();
    if (m.ch === state.chapterNumber && m.p != null)
      setTimeout(() => {
        if (id() !== b || state.playing) return;
        const p = content.children[+m.p];
        if (p)
          window.scrollBy({
            top: p.getBoundingClientRect().top - m.y,
            behavior: "instant",
          });
      }, 320);
    if (bookReturn && prefs().recap)
      setTimeout(() => {
        if (id() === b && !state.playing) story();
      }, 600);
  }
  function release() {
    root.classList.remove("cover-theme");
    remember();
    clearTimeout(scrollTimer);
    revision++;
    bufferTicket++;
    loadingVoice++;
    target = null;
    back.hidden = true;
    bubble.hidden = true;
    put("restoreBook", "");
    root.classList.remove("studio-folded");
    root.style.removeProperty("--book-tint");
  }
  window.addEventListener("voxleaf-output-removed", () => {
    if (prefs().disconnect !== false && state.playing) {
      pausePlayback();
      toast("Audio output disconnected. Playback paused.");
    }
  });
  function chapter() {
    root.style.setProperty("--chapter-done", "0%");
    target = null;
    manual = false;
    back.hidden = true;
    refresh();
    applyPrefs();
    for (const nav of $$(".chapter-nav")) {
      nav.firstChild.disabled = !state.chapterNumber;
      nav.lastChild.disabled = state.chapterNumber + 1 >= state.chapters.length;
    }
    if (local() && prefs().prioritize !== false)
      post("/api/desk", { action: "first", book: id() }).catch(() => {});
  }
  async function turn(n) {
    if (!id() || n < 0 || n >= state.chapters.length) return;
    const play = state.playing;
    stopPlayback();
    await loadChapter(n, true);
    await saveProgress({ seconds: 0 });
    paper.scrollTop = 0;
    $("#reading-chapter-title").scrollIntoView({ block: "center" });
    if (play) playCurrent();
  }
  for (let at of ["before", "after"]) {
    const nav = document.createElement("nav");
    nav.className = "chapter-nav";
    content[at](nav);
    btn("← Previous chapter", () => turn(state.chapterNumber - 1), nav);
    btn("Next chapter →", () => turn(state.chapterNumber + 1), nav);
  }
  paper.addEventListener("dblclick", (e) => {
    if (
      e.target.closest("p,button,input,select,a,label,form") ||
      !getSelection().isCollapsed
    )
      return;
    $(
      root.classList.contains("immersed") ? "#leave-focus" : "#immerse",
    ).click();
  });
  const shelfBar = el("div", "", $("#view-library"));
  shelfBar.className = "vx shelf-controls";
  $("#studio-library-tools").after(shelfBar);
  const picks = new Set();
  let selecting = false;
  const strip = $(".book-toolbar"), menu = $("#book-menu");
  const continueRow = el("div", "", strip);
  strip.prepend(continueRow);
  continueRow.className = "continue-row";
  const actions = menu;
  const countButton = btn(
    "Select",
    () => {
      selecting = !selecting;
      picks.clear();
      renderLibrary();
    },
    actions,
  );
  $("#book-more").before(btn("Downloads", manager, strip, "book-downloads"));
  btn("Recently deleted", bin, actions);
  btn("Preferences", settings, actions);
  const shelvesRow = el("div", "", shelfBar);
  shelvesRow.className = "shelf-row";
  function assign(ids, name) {
    for (let b of ids) put("book." + b, { ...meta(b), shelf: name });
    picks.clear();
    selecting = false;
    renderLibrary();
  }
  function pick(e, b) {
    if (selecting || e.ctrlKey || e.metaKey) {
      selecting = true;
      if (picks.has(b.id)) picks.delete(b.id);
      else picks.add(b.id);
      renderLibrary();
    } else openBook(b.id);
  }
  function decorate(card, b) {
    card.draggable = true;
    card.ondragstart = (e) =>
      e.dataTransfer.setData("application/x-voxleaf", b.id);
    card.classList.toggle("selected-book", picks.has(b.id));
    const tag = el(
      "span",
      picks.has(b.id) ? "✓" : b.progress_percent + "%",
      card.querySelector(".book-cover"),
    );
    tag.className = "cover-progress";
    card.title =
      meta(b.id).description ?? b.description ?? "Right-click for options";
  }
  function shelves(list, grid, query) {
    countButton.textContent = selecting
      ? "Cancel selection (" + picks.size + ")"
      : "Select";
    $("#book-more").firstElementChild.textContent=selecting?"Selected ("+picks.size+")":"•••  More";
    shelvesRow.replaceChildren();
    continueRow.replaceChildren();
    continueRow.hidden = !!query || !state.books.length;
    if (!continueRow.hidden) {
      let recent = state.books
        .filter(
          (b) =>
            b.progress_percent < 100 &&
            (b.progress_segment || b.progress_chapter || b.progress_seconds),
        )
        .sort((a, b) => b.last_opened.localeCompare(a.last_opened))[0];
      if (recent)
        btn(
          "Continue reading · " + recent.title,
          () => openBook(recent.id),
          continueRow,
          "primary",
        );
      if (recent) continueRow.firstChild.title = "Continue reading · " + recent.title;
    }
    if (selecting) btn("Cancel selection",countButton.onclick,shelvesRow);
    if (selecting && picks.size) {
      btn(
        "Move to shelf",
        () => {
          let n = prompt("Shelf name");
          if (n !== null) assign(picks, n.trim());
        },
        shelvesRow,
      );
      btn(
        "Favorite",
        () => {
          for (let b of picks) put("book." + b, { ...meta(b), star: true });
          renderLibrary();
        },
        shelvesRow,
      );
      btn("Move to bin", () => trash([...picks]), shelvesRow);
    }
    const custom = get("shelfNames", []);
    for (let n of new Set([
      ...custom,
      ...state.books.map((b) => meta(b.id).shelf).filter(Boolean),
    ])) {
      let b = btn(
        n,
        () => {
          if (![...filter.options].some((x) => x.value === "@" + n))
            return toast("Drag a book here first");
          filter.value = "@" + n;
          renderLibrary();
        },
        shelvesRow,
      );
      b.ondragover = (e) => {
        e.preventDefault();
        b.classList.add("drop-here");
      };
      b.ondragleave = () => b.classList.remove("drop-here");
      b.ondrop = (e) => {
        e.preventDefault();
        e.stopPropagation();
        let v = e.dataTransfer.getData("application/x-voxleaf");
        if (state.books.some((x) => x.id === v))
          assign(picks.has(v) ? picks : [v], n);
      };
    }
    $("#create-shelf")?.remove();
    btn(
      "+ New shelf",
      () => {
        let name = prompt(
          "Create a shelf, then drag books onto its name.",
        )?.trim();
        if (name) {
          put("shelfNames", [...new Set([...custom, name])]);
          renderLibrary();
        }
      },
      menu,
    ).id="create-shelf";
    if (sort.value === "Series") {
      const cards = [...grid.children],
        groups = new Map();
      list.forEach((b, i) => {
        let name = series(b).trim();
        if (!groups.has(name)) groups.set(name, []);
        groups.get(name).push(cards[i]);
      });
      for (let [name, items] of groups) {
        if (items.length === 1) {
          grid.append(items[0]);
          continue;
        }
        const group = el("details", "", grid);
        group.className = "series-block";
        el("summary", name + " · " + items.length + " books", group);
        const inside = el("div", "", group);
        inside.className = "book-grid";
        inside.append(...items);
      }
    }
  }
  function context(b) {
    panel(b.title);
    hint(
      meta(b.id).description || b.description || b.author || "Personal library",
    );
    btn("Continue", () => {
      box.close();
      openBook(b.id);
    });
    btn("Edit details", () => edit(b));
    btn(meta(b.id).star ? "Remove favorite" : "Favorite", () => {
      put("book." + b.id, { ...meta(b.id), star: !meta(b.id).star });
      box.close();
      renderLibrary();
    });
    btn("Prepare chapters", async () => {
      box.close();
      await openBook(b.id);
      if (id() === b.id) Studio.storage();
    });
    btn("Move to bin", () => trash([b.id]));
  }
  async function trash(ids) {
    if (
      !confirm(
        "Move " +
          ids.length +
          " book(s) to Recently deleted? You can restore them for 30 days.",
      )
    )
      return;
    box.close();
    if (ids.includes(id())) {
      await saveProgress();
      go("library");
    }
    for (let b of ids) await post(path("bin", b));
    selecting = false;
    picks.clear();
    await loadLibrary();
    toast("Moved to Recently deleted");
  }
  async function bin() {
    const data = await api("/api/desk");
    panel("Recently deleted");
    hint("Books here still use storage. They expire after 30 days.");
    if (!data.trash.length) hint("No deleted books.");
    for (let b of data.trash) {
      section(b.title);
      hint("Expires " + b.expiry + " UTC");
      btn("Restore", async () => {
        await post(path("bin?restore=true", b.id));
        await loadLibrary();
        bin();
      });
      btn("Delete forever", async () => {
        if (!confirm("Permanently erase " + b.title + " and its recordings?"))
          return;
        await api("/api/books/" + b.id, { method: "DELETE" });
        Studio.erase(b.id);
        bin();
      });
    }
  }
  const samples = {};
  let monitor;
  async function manager() {
    panel("Download manager");
    hint(
      "The desktop generates audio locally. Priority changes take effect between passages.",
    );
    const change = async (action, book = "") => {
      await post("/api/desk", { action, book });
      await draw();
    };
    btn("Pause all", () => change("pause-all"));
    btn("Resume all", () => change("resume-all"));
    if (id()) btn("Prepare a range", Studio.storage);
    let power = check("Pause background jobs on battery", false);
    power.onchange = () => change(power.checked ? "battery-on" : "battery-off");
    let out = el("div");
    let busy = false;
    async function draw() {
      if (busy || !out.isConnected) return;
      busy = true;
      try {
        let d = await api("/api/desk"),
          r = d.resources;
        if (!out.isConnected) return;
        power.checked = d.battery;
        out.replaceChildren();
        if (r.available)
          el(
            "small",
            "CPU " +
              r.cpu +
              "% · System RAM " +
              r.ram +
              "% · VoxLeaf " +
              fmtBytes(r.rss) +
              " · " +
              (r.gpu ? "GPU provider" : "CPU engine") +
              " · Suggested " +
              r.profile +
              (r.low ? " · Low memory" : "") +
              (r.battery && d.battery ? " · Waiting for power" : ""),
            out,
          );
        if (!d.jobs.length)
          el("small", "Queue a chapter or book from the reader.", out);
        for (let j of d.jobs) {
          let row = el("section", "", out);
          el("strong", j.title, row);
          let p = el("progress", "", row);
          p.max = j.total || 1;
          p.value = j.completed;
          let eta = "",
            last = samples[j.book_id];
          if (!last || last.n > j.completed || j.status !== "running")
            samples[j.book_id] = { t: Date.now(), n: j.completed };
          else if (j.completed > last.n)
            eta =
              " · ~" +
              Math.ceil(
                ((Date.now() - last.t) * (j.total - j.completed)) /
                  (j.completed - last.n) /
                  60000,
              ) +
              " min";
          el(
            "small",
            j.status +
              " · " +
              j.completed +
              "/" +
              j.total +
              " passages · " +
              fmtBytes(j.bytes_generated) +
              eta +
              " " +
              j.error,
            row,
          );
          if (["queued", "running", "paused"].includes(j.status)) {
            for (let [l, a] of [
              ["↑", "up"],
              ["↓", "down"],
              j.status === "paused" ? ["Resume", "resume"] : ["Pause", "pause"],
            ])
              btn(l, () => change(a, j.book_id), row);
          } else if (j.status !== "complete")
            btn(
              "Retry",
              async () => {
                await post(path("preload", j.book_id), j);
                await draw();
              },
              row,
            );
        }
      } finally {
        busy = false;
      }
    }
    clearInterval(monitor);
    await draw();
    monitor = setInterval(() => {
      if (!box.open || !out.isConnected) return clearInterval(monitor);
      draw().catch((e) => report(e.message));
    }, 2500);
  }
  async function estimate(first, last) {
    const r = await api(path("studio")),
      chars = state.chapters
        .slice(first, last + 1)
        .reduce((s, v) => s + v.char_count, 0),
      bytes = Math.round(
        (chars / 14 / source) * (r.recipe.compress ? 8000 : 48000),
      );
    return (
      "Estimated " +
      fmtBytes(bytes) +
      " if fully generated · " +
      fmtBytes(r.free) +
      " free"
    );
  }
  async function story() {
    const b = id();
    if (!b) return;
    const d = await api(
      path(
        "recap?chapter=" +
          state.chapterNumber +
          "&segment=" +
          state.segmentNumber,
      ),
    );
    if (id() !== b) return;
    panel("Previously in " + state.book.title);
    hint(
      "Offline excerpts from the last 4,000 passages before this point. Skipped passages can be included. Names are inferred.",
    );
    if (!d.recap.length) hint("No excerpts yet.");
    for (const [ch, s] of d.recap) {
      section("Chapter " + (ch + 1));
      el("p", s);
    }
    section("Names encountered");
    for (let n of d.names) {
      let details = el("details");
      el("summary", n.name + " · " + n.count + " mentions", details);
      el("p", n.example, details);
    }
    if (local() && d.names.length)
      btn("Suggest character voices", async () => {
        const r = await api(path("studio")),
          lang = selectedVoiceLanguage(),
          options = state.voices.filter(
            (v) =>
              v.engine === "local" &&
              v.languages.includes(lang) &&
              v.name !== state.voice,
          );
        if (!options.length)
          return report("No alternate voices for this accent.");
        const cast = { ...r.recipe.cast };
        for (let n of d.names.slice(0, 6))
          if (!(n.name in cast) && Object.keys(cast).length < 16)
            cast[n.name] =
              options[Object.keys(cast).length % options.length].name;
        if (
          !confirm(
            "Apply these dialogue voices? Edit them in Narration & voices.\n" +
              Object.entries(cast)
                .map(([n, v]) => n + " → " + v.slice(6))
                .join("\n"),
          )
        )
          return;
        await saveRecipe({ ...r.recipe, cast, expressive: true });
      });
  }
  async function saveRecipe(r) {
    await post(path("studio"), {
      ...r,
      voice: state.voice,
      language: selectedVoiceLanguage(),
    });
    clearAudioAhead();
    refresh();
    refreshPreloadStatus();
    box.close();
    toast("Updated for future narration.");
  }
  content.addEventListener("contextmenu", async (e) => {
    if (!local()) return;
    const p = e.target.closest("p");
    if (!p) return;
    const hit = caret(e, p);
    if (!hit) return;
    const name = hit.w[0].replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "");
    if (!name) return;
    e.preventDefault();
    const b = id();
    try {
      const r = (await api(path("studio"))).recipe;
      if (id() !== b) return;
      let replacement = prompt(
        "Pronounce “" + name + "” as… (blank removes the rule)",
        r.lexicon?.[name] || name,
      );
      if (replacement === null) return;
      const lexicon = { ...r.lexicon };
      if (replacement.trim()) lexicon[name] = replacement.trim();
      else delete lexicon[name];
      await saveRecipe({ ...r, lexicon });
    } catch (err) {
      toast(err.message, "error");
    }
  });
  function setFlag(k, v) {
    savePref({ [k]: v });
    applyPrefs();
  }
  function switcher(label, k, defaultValue = false) {
    const c = check(label, prefs()[k] ?? defaultValue);
    c.onchange = () => setFlag(k, c.checked);
    return c;
  }
  function themeMode() {
    if (!state.user) return;
    const p = prefs();
    if (!p.schedule) return;
    const h = new Date().getHours(),
      night = p.darkAt ?? 19,
      day = p.lightAt ?? 7;
    const on = night >= day ? h >= night || h < day : h >= night && h < day;
    if ($("#dark-mode").checked !== on)
      setMode(on, safeStorage.getItem("voxleaf_night"));
  }
  function applyPrefs() {
    const s = prefs(),
      m = id() ? bookPref() : {};
    root.classList.toggle("nav-folded", !!s.side);
    root.classList.toggle("studio-folded", !!s.fold && !!id());
    root.classList.toggle("compact-player", !!s.compact);
    root.classList.toggle("float-player", !!s.float);
    root.classList.toggle("cover-theme", !!m.color);
    root.style.setProperty("--book-tint", m.color || "transparent");
    root.style.setProperty("--photo-x", (m.x ?? 50) + "%");
    root.style.setProperty("--photo-y", (m.y ?? 50) + "%");
    root.style.setProperty("--photo-size", m.zoom ? m.zoom + "%" : "cover");
    $("#app-shell").style.zoom = (s.scale || 100) / 100;
    if (
      id() &&
      m.theme &&
      [...$("#theme-select").options].some((o) => o.value === m.theme)
    ) {
      state.theme = m.theme;
      applyReadingTheme();
    }
    const at = s.at || [24, 18];
    bar.style.setProperty("--floating-x", at[0] + "px");
    bar.style.setProperty("--floating-y", at[1] + "px");
    fold.textContent = s.fold ? "Show studio" : "Hide studio";
    side.title = s.side ? "Show sidebar" : "Hide sidebar";
    themeMode();
  }
  async function coverTheme() {
    const b = id(),
      img = new Image();
    img.src = meta(b).cover || path("cover");
    try {
      await img.decode();
      if (id() !== b) return;
      const c = document.createElement("canvas");
      c.width = c.height = 24;
      let g = c.getContext("2d");
      g.drawImage(img, 0, 0, 24, 24);
      const data = g.getImageData(0, 0, 24, 24).data;
      let rgb = [0, 0, 0],
        total = 0;
      for (let i = 0; i < data.length; i += 4) {
        let v = [...data.slice(i, i + 3)],
          w = Math.max(...v) - Math.min(...v) + 1;
        v.forEach((x, n) => (rgb[n] += x * w));
        total += w;
      }
      let col = "rgb(" + rgb.map((x) => Math.round(x / total)).join(",") + ")";
      personal({ color: col });
      applyPrefs();
      report("Applied colors from the cover.");
    } catch {
      report("Add an image cover to use this option.");
    }
  }
  function settings() {
    panel("Reader preferences");
    const p = prefs();
    switcher("Reopen last book on launch", "restore", true);
    switcher("Follow narration automatically", "follow", true);
    switcher("Prioritize current book", "prioritize", true);
    switcher("Pause when an audio output disconnects", "disconnect", true);
    switcher("Show recap after three days away", "recap");
    switcher("Compact player", "compact");
    switcher("Floating player in fullscreen", "float");
    hint("Drag the dotted grip to move the floating player.");
    btn("Reset player position", () => setFlag("at", [24, 18]));
    range("Interface scale %", p.scale || 100, 85, 120, 5, (v) =>
      setFlag("scale", v),
    );
    btn("Keyboard shortcuts", shortcuts);
    btn("Launch minimized at login", () => native("startup"));
    section("Appearance");
    switcher("Automatic light and dark mode", "schedule");
    for (let [name, k, v] of [
      ["Dark from", "darkAt", 19],
      ["Light from", "lightAt", 7],
    ]) {
      let input = select(
        name,
        String(p[k] ?? v),
        Array.from({ length: 24 }, (_, i) => [
          String(i),
          String(i).padStart(2, "0") + ":00",
        ]),
      );
      input.onchange = () => setFlag(k, +input.value);
    }
    btn("OLED black", () => {
      setMode(true, "black");
      box.close();
    });
    if (id()) {
      section("This book");
      let m = bookPref();
      let theme = select("Reading theme", m.theme || "", [
        ["", "App default"],
        ...[...$("#theme-select").options].map((o) => [o.value, o.text]),
      ]);
      theme.onchange = () => {
        personal({ theme: theme.value });
        if (!theme.value) {
          state.theme = safeStorage.getItem(readerKey()) || "light";
          applyReadingTheme();
        }
        applyPrefs();
      };
      btn("Use colors from cover", coverTheme);
      btn("Clear cover colors", () => {
        personal({ color: "" });
        applyPrefs();
      });
      for (const [label, k, v, low, high] of [
        ["Background X", "x", 50, 0, 100],
        ["Background Y", "y", 50, 0, 100],
        ["Crop / zoom %", "zoom", 100, 100, 250],
      ])
        range(label, m[k] ?? v, low, high, 5, (n) => {
          personal({ [k]: n });
          applyPrefs();
        });
      btn("Reset crop", () => {
        personal({ zoom: 0, x: 50, y: 50 });
        applyPrefs();
      });
    }
  }
  const fold = btn(
    "Hide studio",
    () => setFlag("fold", !prefs().fold),
    $(".reader-top-actions"),
    "vx-btn",
  );
  fold.id = "fold-studio";
  const side = btn(
    "☰",
    () => setFlag("side", !prefs().side),
    $(".app-header-left"),
    "icon-button",
  );
  side.id = "fold-nav";
  side.ariaLabel = "Toggle sidebar";
  side.parentElement.prepend(side);
  const grip = el("button", "⠿", bar);
  grip.id = "player-grip";
  grip.ariaLabel = "Drag player";
  let origin;
  grip.onpointerdown = (e) => {
    grip.setPointerCapture(e.pointerId);
    const r = bar.getBoundingClientRect();
    origin = [e.clientX - r.left, r.bottom - e.clientY];
  };
  grip.onpointermove = (e) => {
    if (!origin) return;
    const x = Math.max(
        0,
        Math.min(innerWidth - bar.offsetWidth, e.clientX - origin[0]),
      ),
      y = Math.max(
        0,
        Math.min(
          innerHeight - bar.offsetHeight,
          innerHeight - e.clientY - origin[1],
        ),
      );
    bar.style.setProperty("--floating-x", x + "px");
    bar.style.setProperty("--floating-y", y + "px");
  };
  grip.onlostpointercapture = () => {
    origin = null;
    const r = bar.getBoundingClientRect();
    savePref({ at: [r.left, innerHeight - r.bottom] });
  };
  const bindings = {
    "Play or pause": ["Space", togglePlayback],
    Fullscreen: [
      "F11",
      () =>
        $(
          root.classList.contains("immersed") ? "#leave-focus" : "#immerse",
        ).click(),
    ],
    Rewind: ["ArrowLeft", () => Studio.skipTime(-(get("reader").skip || 15))],
    Forward: ["ArrowRight", () => Studio.skipTime(get("reader").skip || 15)],
    "Previous chapter": ["Ctrl+ArrowLeft", () => turn(state.chapterNumber - 1)],
    "Next chapter": ["Ctrl+ArrowRight", () => turn(state.chapterNumber + 1)],
    "Search book": [
      "Ctrl+F",
      async () => {
        if (document.fullscreenElement) await document.exitFullscreen();
        $("#book-search-panel input")?.focus();
      },
    ],
    Bookmark: ["Ctrl+B", () => addBookmark()],
    Library: ["Ctrl+L", () => $("#back-to-library").click()],
    "Mini player": ["Ctrl+M", () => native("mini")],
    Mute: [
      "M",
      () => {
        audio.muted = !audio.muted;
        toast(audio.muted ? "Muted" : "Sound on");
      },
    ],
    "Dark mode": ["T", () => $("#quick-mode").click()],
  };
  function chord(e) {
    return (
      (e.ctrlKey || e.metaKey ? "Ctrl+" : "") +
      (e.altKey ? "Alt+" : "") +
      (e.shiftKey ? "Shift+" : "") +
      (e.key === " "
        ? "Space"
        : e.key.length === 1
          ? e.key.toUpperCase()
          : e.key)
    );
  }
  function shortcuts() {
    panel("Keyboard shortcuts");
    hint(
      "Select a key, then press its replacement. Escape exits fullscreen. Ctrl + scroll adjusts text size.",
    );
    const keys = get("keys");
    for (let [label, [def]] of Object.entries(bindings)) {
      let row = el("label", label),
        b = btn(keys[label] || def, () => (b.textContent = "Press keys…"), row);
      b.onkeydown = (e) => {
        if (
          ["Control", "Shift", "Meta", "Alt", "Tab", "Escape"].includes(e.key)
        )
          return;
        e.preventDefault();
        e.stopPropagation();
        let value = chord(e);
        if (
          Object.entries(bindings).some(
            ([k, [d]]) => k !== label && (keys[k] || d) === value,
          )
        )
          return report("Shortcut already in use.");
        keys[label] = value;
        put("keys", keys);
        b.textContent = value;
      };
    }
    btn("Restore defaults", () => {
      put("keys", {});
      shortcuts();
    });
  }
  document.addEventListener(
    "keydown",
    (e) => {
      if (
        !id() ||
        box.open ||
        e.target.closest(
          "input,select,textarea,[contenteditable=true],dialog",
        ) ||
        e.key === "Escape"
      )
        return;
      const keys = get("keys");
      let cmd = Object.entries(bindings).find(
        ([l, [k]]) => (keys[l] || k) === chord(e),
      );
      if (!cmd) return;
      if (
        e.key === " " &&
        e.target.closest("button") &&
        e.target.matches(":focus-visible")
      )
        return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (!e.repeat) cmd[1][1]();
    },
    true,
  );
  document.addEventListener(
    "wheel",
    (e) => {
      if (!id() || !e.ctrlKey || box.open) return;
      e.preventDefault();
      $(e.deltaY > 0 ? "#reader-font-down" : "#reader-font-up").click();
    },
    { passive: false },
  );
  setInterval(themeMode, 60000);
  setInterval(() => {
    if (local() && state.playing && !dragging) refresh();
  }, 30000);
  return {
    sourceSpeed,
    rate,
    local,
    tick,
    preview,
    seek,
    skip,
    word,
    applyTarget,
    speed,
    changeVoice,
    refresh,
    buffer,
    chapter,
    opened,
    afterOpen,
    release,
    restore,
    center,
    context,
    decorate,
    shelves,
    pick,
    trash,
    manager,
    estimate,
    settings,
    story,
    turn,
  };
})();
