import os, time, pytest
from test_app import get_client, register
from voxleaf import config, discover
from fastapi import HTTPException


@pytest.fixture
def desktop(monkeypatch, request):
    monkeypatch.setattr(config, "ENV", "desktop")
    c = get_client()
    u = register(c, request.node.name + "@example.org")
    return c, u["id"]


def test_local_catalog_and_auth(desktop):
    c, uid = desktop
    assert get_client().get("/api/discover?source=local").status_code == 401
    r = c.get(
        "/api/discover",
        params=dict(
            source="local", q="pride and prejudice", lang="en", topic="romance"
        ),
    )
    assert r.is_success and r.json()[0]["key"] == "g1342"
    assert c.get("/api/discover?source=local&page=-1").status_code == 422
    assert c.get("/api/discover?source=unknown").status_code == 422


def test_non_desktop_disabled(monkeypatch):
    monkeypatch.setattr(config, "ENV", "development")
    assert get_client().get("/api/discover/folder").status_code == 404


def test_safe_urls():
    for url in [
        "http://127.0.0.1/x.epub",
        "https://www.gutenberg.org.other.org/ebooks/1",
        "https://standardebooks.org/ebooks/a/b/downloads/../x.epub",
        "file:///tmp/private",
        "https://example.org/unknown",
    ]:
        with pytest.raises(HTTPException):
            discover.book_url(url)
    assert discover.book_url("https://www.gutenberg.org/ebooks/1342").endswith(
        "/pg1342-images.epub"
    )
    assert discover.book_url(
        "https://www.gutenberg.org/cache/epub/1342/pg1342-images.epub"
    )
    assert discover.allowed_link("https://openlibrary.org/works/OL12W")
    assert not discover.allowed_link("https://openlibrary.org@untrusted.test")


def test_folder_import_and_owner(desktop):
    c, uid = desktop
    path = discover.inbox(uid)
    f = path / "sample.txt"
    f.write_text(
        "The river was quiet as the last train crossed the bridge. The night sky was bright."
    )
    assert c.get("/api/discover/folder").json()["items"] == []
    os.utime(f, (1, 1))
    (path / "pending.part").write_bytes(b"incomplete")
    try:
        (path / "link.txt").symlink_to(f)
    except OSError:
        pass
    items = c.get("/api/discover/folder").json()["items"]
    assert len(items) == 1
    body = {"owner": uid, "token": items[0]["token"]}
    other = get_client()
    u = register(other, "another14@example.org")
    assert not other.get("/api/discover/folder").json()["items"]
    assert other.post("/api/discover/import", json=body).status_code == 403
    assert (
        other.post("/api/discover/import", json={**body, "owner": u["id"]}).status_code
        == 409
    )
    assert c.post("/api/discover/import", json=body).is_success
    assert c.post("/api/discover/import", json=body).status_code == 409
    assert f.is_file()
    f.write_text("Changed file")
    assert c.post("/api/discover/import", json=body).status_code == 409


def test_invalid_download(desktop, monkeypatch):
    c, uid = desktop

    async def fake(*args, **kwargs):
        return b"<html>blocked</html>"

    monkeypatch.setattr(discover, "fetch", fake)
    assert (
        c.post(
            "/api/discover/import",
            json=dict(url="https://www.gutenberg.org/ebooks/11", owner=uid),
        ).status_code
        == 422
    )
    assert not c.get("/api/books").json()["books"]


def test_provider_parsing():
    row = {"title": "Example", "key": "/works/OL1W", "author_name": ["Alice"]}
    assert discover.records("open", {"docs": [{}, row]})[0]["author"] == "Alice"
    row = dict(
        id=1,
        title="Example",
        copyright=True,
        authors=[],
        formats={"application/epub+zip": "https://untrusted.example"},
    )
    assert not discover.records("gut", {"results": [row]})
    row["copyright"] = False
    assert discover.records("gut", {"results": [row]})[0]["key"] == "g1"


def test_source_domains():
    for host in ("z-lib.sk","z-library.im","z-library.sk","z-lib.fm"):
        assert discover.allowed_link(f"https://{host}/s/Pride%20and%20Prejudice")
        assert not discover.allowed_link(f"https://{host}.invalid/s/book")
        assert not discover.allowed_link(f"http://{host}/s/book")
        with pytest.raises(HTTPException):
            discover.book_url(f"https://{host}/s/book")


def test_cover_redirects_are_limited_to_public_cover_files():
    origin = "covers.openlibrary.org"
    archive = "https://archive.org/download/m_covers_0014/m_covers_0014_82.zip/0014826089-M.jpg"
    image = "https://ia801601.us.archive.org/view_archive.php?archive=/25/items/m_covers_0014/m_covers_0014_82.zip&file=0014826089-M.jpg"
    for target in (archive, image):
        assert discover.permitted_redirect(origin, target)
        assert not discover.permitted_redirect("openlibrary.org", target)
        assert not discover.permitted_redirect("www.gutenberg.org", target)
        assert not discover.permitted_redirect(origin, target.replace("https:", "http:"))
        assert not discover.permitted_redirect(origin, target.replace("archive.org","archive.org.invalid"))
    assert not discover.permitted_redirect(origin, "https://archive.org/download/arbitrary.zip")
