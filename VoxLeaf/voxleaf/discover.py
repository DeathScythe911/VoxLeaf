"""Desktop book discovery. No general-purpose URL proxy or arbitrary local paths."""

import asyncio, json, re, time, os, stat, hashlib
from pathlib import Path
from urllib.parse import urlsplit, urljoin
import httpx, ssl
from fastapi import HTTPException
from . import config

SITES = {
    "openlibrary.org",
    "books.google.com",
    "www.google.com",
    "archive.org",
    "standardebooks.org",
    "www.gutenberg.org",
    "libgen.li",
    "z-lib.sk",
    "z-library.im",
    "z-library.sk",
    "z-lib.fm",
}
from functools import lru_cache


@lru_cache(maxsize=1)
def tls():
    return ssl.create_default_context()


def allowed_link(url):
    try:
        p = urlsplit(url)
        return (
            len(url) < 1800
            and p.scheme == "https"
            and p.netloc in SITES
            and not any(c in url for c in "\\\r\n\t")
        )
    except ValueError:
        return False


def book_url(url):
    if not isinstance(url, str) or len(url) > 700:
        raise HTTPException(422, "Enter a supported book link.")
    match = re.fullmatch(
        r"https://(?:www\.)?gutenberg\.org/(?:ebooks/(\d{1,7})(?:\.epub3?(?:\.images|\.noimages)?)?/?|cache/epub/(\d{1,7})/pg\2(?:-images|-noimages)?\.epub)",
        url,
    )
    if match:
        n = int(match[1] or match[2])
        return f"https://www.gutenberg.org/cache/epub/{n}/pg{n}-images.epub"
    if (
        re.fullmatch(
            r"https://standardebooks\.org/ebooks/(?:[a-z0-9_-]+/){2,8}downloads/[a-z0-9_.-]+\.epub",
            url,
        )
        and ".." not in url
    ):
        return url
    raise HTTPException(
        422,
        "Use a Gutenberg book page or Standard Ebooks EPUB link. For other sites, save the book to your import folder.",
    )


def permitted_redirect(origin, target):
    parts = urlsplit(target)
    if parts.scheme != "https":
        return False
    if parts.netloc == origin:
        return True
    if origin != "covers.openlibrary.org":
        return False
    if parts.netloc == "archive.org":
        return bool(re.fullmatch(
            r"/download/[sml]_covers_\d+/[sml]_covers_\d+_\d+\.zip/\d+-[SML]\.jpg", parts.path
        ))
    return bool(
        re.fullmatch(r"ia\d+\.[a-z]{2}\.archive\.org", parts.netloc)
        and parts.path == "/view_archive.php"
        and re.search(r"(?:^|&)file=\d+-[SML]\.jpg(?:&|$)",parts.query)
    )


async def fetch(url, cap, params=None, request=None):
    host = urlsplit(url).hostname
    try:
        async with asyncio.timeout(65 if cap > 5000000 else (32 if host == "covers.openlibrary.org" else 17)):
            async with httpx.AsyncClient(
                timeout=15,
                verify=await asyncio.to_thread(tls),
                headers={"User-Agent": "VoxLeafDesktop/1.4 (personal ebook reader)"},
            ) as client:
                for _ in range(4):
                    async with client.stream("GET", url, params=params) as r:
                        if r.is_redirect:
                            url = urljoin(str(r.url), r.headers.get("location", ""))
                            if not permitted_redirect(host, url):
                                break
                            params = None
                            continue
                        r.raise_for_status()
                        data = bytearray()
                        async for chunk in r.aiter_bytes(65536):
                            if request and await request.is_disconnected():
                                raise HTTPException(499, "Cancelled.")
                            if len(data) + len(chunk) > cap:
                                raise HTTPException(413, "This download is too large.")
                            data.extend(chunk)
                        return bytes(data)
    except (httpx.HTTPError, TimeoutError, ValueError):
        pass
    raise HTTPException(
        502, "Source unavailable. Retry or open the book on the source website."
    )


def clean(s, n=180):
    return " ".join(str(s or "").split())[:n]


def records(source, data):
    result = []
    for b in data.get("results" if source == "gut" else "docs", [])[:32]:
        try:
            if source == "gut":
                if b.get(
                    "copyright"
                ) is not False or "application/epub+zip" not in b.get("formats", {}):
                    continue
                ident = "g" + str(int(b["id"]))
                title = clean(b["title"])
                authors = [
                    ", ".join(reversed(a["name"].split(", ", 1)))
                    for a in b["authors"][:2]
                ]
                row = dict(
                    key=ident,
                    title=title,
                    author=clean(", ".join(authors)),
                    lang=clean((b.get("languages") or [""])[0], 8),
                    summary=clean((b.get("summaries") or [""])[0], 1500),
                    genre=clean(", ".join(b.get("subjects", [])[:4])),
                )
            else:
                ident = b["key"].split("/")[-1]
                if not re.fullmatch("OL[0-9]+W", ident):
                    continue
                row = dict(
                    key=ident,
                    title=clean(b["title"]),
                    author=clean(", ".join(b.get("author_name", [])[:2])),
                    year=clean(b.get("first_publish_year"), 4),
                    pages=int(b.get("number_of_pages_median") or 0),
                    cover=int(b.get("cover_i") or 0),
                    lang=clean(", ".join(b.get("language", [])[:4])),
                    genre=clean(", ".join(b.get("subject", [])[:4])),
                    isbn=clean((b.get("isbn") or [""])[0], 20),
                    series=clean((b.get("series") or [""])[0]),
                )
            if row["title"]:
                result.append(row)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            continue
    return result


async def search(source, q, topic, lang, order, page):
    if source == "local":
        return await asyncio.to_thread(local_catalog, q, topic, lang, page)
    if source == "gut":
        url = "https://gutendex.com/books/"
        params = dict(
            search=q,
            topic=topic,
            languages=lang,
            sort="popular",
            page=page,
            copyright="false",
            mime_type="application/epub+zip",
        )
    else:
        url = "https://openlibrary.org/search.json"
        params = dict(
            q=q or "*",
            subject=topic,
            language={
                "en": "eng",
                "es": "spa",
                "fr": "fre",
                "de": "ger",
                "it": "ita",
                "pt": "por",
            }.get(lang),
            limit=18,
            page=page,
            fields="key,title,author_name,first_publish_year,number_of_pages_median,cover_i,language,subject,isbn,series",
        )
        if order in ("new", "rating", "readinglog"):
            params["sort"] = order
    try:
        data = json.loads(
            await fetch(url, 4500000, {k: v for k, v in params.items() if v})
        )
        return records(source, data)
    except (ValueError, AttributeError, TypeError):
        raise HTTPException(502, "Invalid catalogue response.")


def inbox(uid):
    root = config.DATA_DIR / "Imports"
    path = root / uid
    if (
        not re.fullmatch("[a-f0-9]{32}", uid)
        or root.is_symlink()
        or path.is_symlink()
        or path.resolve().parent.parent != config.DATA_DIR.resolve()
    ):
        raise HTTPException(400, "Invalid import directory.")
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def files(uid):
    result = []
    for f in inbox(uid).iterdir():
        try:
            s = f.lstat()
            if f.name.startswith((".", "~")) or f.suffix.lower() not in {
                ".epub",
                ".pdf",
                ".docx",
                ".txt",
                ".md",
                ".cbz",
            } & set(config.SUPPORTED_EXTENSIONS):
                continue
            if (
                not stat.S_ISREG(s.st_mode)
                or s.st_nlink != 1
                or not 0 < s.st_size <= config.MAX_UPLOAD
                or time.time() - s.st_mtime < 6
            ):
                continue
            token = hashlib.sha256(
                f"{f.name}|{s.st_size}|{s.st_mtime_ns}|{s.st_ino}".encode()
            ).hexdigest()
            result.append((token, f, s))
        except OSError:
            continue
    return result


def read_inbox(uid, token):
    for key, f, before in files(uid):
        if key != token:
            continue
        with f.open("rb") as stream:
            if (
                os.path.samestat(before, os.fstat(stream.fileno()))
                and f.resolve().parent == inbox(uid).resolve()
            ):
                raw = stream.read(config.MAX_UPLOAD + 1)
                if (
                    len(raw) == before.st_size
                    and f.stat().st_mtime_ns == before.st_mtime_ns
                ):
                    return f.name, raw
    raise HTTPException(409, "The file changed or is no longer in the import folder.")


def local_catalog(q, topic, lang, page):
    import gzip, unicodedata

    def fold(s):
        return (
            s.lower()
            if s.isascii()
            else "".join(
                c
                for c in unicodedata.normalize("NFKD", s.casefold())
                if not unicodedata.combining(c)
            )
        )

    words = re.findall(r"\w+", fold(q))
    subject = topic.casefold()
    items = []
    with gzip.open(
        config.BASE_DIR / "static" / "gutenberg.tsv.gz", "rt", encoding="utf8"
    ) as f:
        for line in f:
            n, title, author, languages, genre, issued = line.rstrip("\n").split("\t")
            if lang and lang not in languages.split(","):
                continue
            if subject and subject not in genre.casefold():
                continue
            if words:
                text = title + " " + author
                text = text.lower() if text.isascii() else fold(text)
                if not all(w in text for w in words):
                    continue
            items.append(
                dict(
                    key="g" + n,
                    title=title,
                    author=author,
                    lang=languages,
                    genre=genre,
                    issued=issued,
                )
            )
            if len(items) >= page * 20:
                break
    return items[(page - 1) * 20 :]
