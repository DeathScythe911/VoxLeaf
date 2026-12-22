"""Per-book narration, portable audio and bounded cache management."""

import hashlib, json, re, io
from typing import Literal
from pydantic import BaseModel, Field


class Recipe(BaseModel):
    compress: bool = False
    clean: bool = False
    expressive: bool = False
    normalize: bool = False
    second: str = Field("", max_length=70)
    mix: int = Field(0, ge=0, le=100)
    cast: dict[str, str] = Field(default_factory=dict, max_length=16)
    lexicon: dict[str, str] = Field(default_factory=dict, max_length=100)
    power: Literal["Balanced", "Eco", "Turbo", "GPU"] = "Balanced"


def recipe(db, bid):
    row = db.execute("SELECT settings FROM recipes WHERE book_id=?", (bid,)).fetchone()
    return json.loads(row[0]) if row else {}


def variant(voice, r):
    changes = {k: v for k, v in r.items() if k != "power"}
    return voice + (
        "#" + hashlib.sha256(json.dumps(changes, sort_keys=True).encode()).hexdigest()
        if changes
        else ""
    )


def lines(text, r):
    if r.get("clean"):
        text = re.sub(
            r"https?://\S+|www\.\S+|\[\d{1,4}\]|(?im:^\s*(?:page\s*)?\d+\s*$)|(?im:^footnote \d+[^\n]*$)",
            " ",
            text,
        )
    lookup = {k.casefold(): v for k, v in r.get("lexicon", {}).items() if k}
    if lookup:
        text = re.sub(
            r"(?<!\w)(?:"
            + "|".join(map(re.escape, sorted(lookup, key=len, reverse=True)))
            + r")(?!\w)",
            lambda m: lookup.get(m[0].casefold(), m[0]),
            text,
            flags=re.I,
        )
    if len(text) > 2200:
        raise ValueError("Pronunciation expansion is too long.")
    cast = r.get("cast", {})
    pieces = (
        re.split(r'([“"][^”"\n]+[”"])', text) if cast or r.get("expressive") else [text]
    )
    for i, s in enumerate(pieces):
        if not s.strip():
            continue
        actor = None
        if i % 2:
            context = (pieces[i + 1][:55] + " " + pieces[i - 1][-50:]).casefold()
            actor = next(
                (
                    v
                    for k, v in cast.items()
                    if re.search(r"\b" + re.escape(k.casefold()) + r"\b", context)
                ),
                None,
            )
        yield s, actor, i % 2


def render(engine, text, prefix, speed, lang, r):
    import numpy as np

    style = prefix
    if r.get("mix") and r.get("second"):
        w = r["mix"] / 100
        style = (
            engine.get_voice_style(prefix) * (1 - w)
            + engine.get_voice_style(r["second"][6:]) * w
        )
    parts = []
    starts = []
    rate = 24000
    for phrase, actor, dialogue in lines(text, r):
        pace = speed
        if r.get("expressive"):
            pace = max(
                0.5,
                min(
                    2,
                    speed
                    * (
                        1.07
                        if "!" in phrase
                        else 0.93 if "?" in phrase or "…" in phrase else 1
                    ),
                ),
            )
            if parts:
                parts.append(np.zeros(int(0.18 * rate), np.float32))
            if re.fullmatch(r"[\s*#—-]+", phrase):
                parts.append(np.zeros(rate, np.float32))
                continue
        if not any(c.isalnum() for c in phrase):
            continue
        offset = round(sum(len(x) for x in parts) * 1000 / rate)
        samples, rate, ticks = timed(
            engine, phrase, actor[6:] if actor else style, pace, lang
        )
        starts.extend(t + offset for t in ticks)
        parts.append(samples)
    data = np.concatenate(parts) if parts else np.zeros(4800, np.float32)
    if r.get("normalize") and len(data):
        data *= min(
            3,
            0.13 / max(0.001, np.sqrt(np.mean(data**2))),
            0.96 / max(0.001, np.abs(data).max()),
        )
    return data, rate, starts


def encode(files, out):
    import av

    with av.open(out, mode="w", format="mp3") as dest:
        stream = dest.add_stream("libmp3lame", rate=24000)
        stream.layout = "mono"
        stream.bit_rate = 64000
        for source in files:
            with av.open(source) as src:
                for frame in src.decode(audio=0):
                    frame.pts = None
                    for packet in stream.encode(frame):
                        dest.mux(packet)
        for packet in stream.encode(None):
            dest.mux(packet)


def mp3(raw):
    out = io.BytesIO()
    encode([io.BytesIO(raw)], out)
    return out.getvalue()


class TimedWav(bytes):
    """Keep the existing bytes API while transferring model timings from the worker."""


def timed(engine, phrase, voice, speed, lang):
    if not hasattr(engine, "create_timed"):
        return (*engine.create(phrase, voice=voice, speed=speed, lang=lang), [])
    samples, rate, times = engine.create_timed(
        phrase, voice=voice, speed=speed, lang=lang
    )
    starts = []
    new = True
    for t in times:
        if t.phoneme.isspace():
            new = True
        elif new and not t.phoneme in '.,;:!?"…—':
            starts.append(round(t.start * 1000))
            new = False
    return samples, rate, starts


def audiobook(groups, path, title):
    from fractions import Fraction
    import av

    with av.open(path, "w", format="mp4") as dest:
        dest.metadata["title"] = title
        stream = dest.add_stream("aac", rate=24000)
        stream.layout = "mono"
        stream.bit_rate = 64000
        marks = []
        pts = 0
        for index, (name, files) in enumerate(groups):
            start = pts
            for f in files:
                with av.open(str(f)) as src:
                    for frame in src.decode(audio=0):
                        frame.pts = pts
                        frame.time_base = Fraction(1, 24000)
                        pts += frame.samples
                        for packet in stream.encode(frame):
                            dest.mux(packet)
            marks.append(
                dict(
                    id=index + 1,
                    start=start,
                    end=pts,
                    time_base=Fraction(1, 24000),
                    metadata={"title": name},
                )
            )
        for packet in stream.encode(None):
            dest.mux(packet)
        dest.set_chapters(marks)
