from html.parser import HTMLParser
from pathlib import Path
from secrets import token_hex

from fastapi.testclient import TestClient

from wildburny.main import create_app


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.paths = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag in {"link", "script"}:
            self.paths.append(attributes["href" if tag == "link" else "src"])


def test_frontend_is_self_contained_and_does_not_expose_server_files(tmp_path: Path):
    secret = token_hex(32)
    with TestClient(
        create_app(database_path=tmp_path / "web.sqlite3", jwt_secret=secret)
    ) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert page.headers["content-type"].startswith("text/html")
        assert "WildBurny" in page.text
        assert "no-cache" in page.headers["cache-control"]
        assert "default-src 'self'" in page.headers["content-security-policy"]
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        parser = Assets()
        parser.feed(page.text)
        assert "/assets/app.js" in parser.paths
        for path in [
            *parser.paths,
            "/assets/parcels.svg",
            "/assets/client.js",
            "/assets/auth.js",
            "/assets/requests.js",
            "/assets/workflow.js",
            "/assets/ui.js",
        ]:
            assert path.startswith("/assets/")
            asset = client.get(path)
            assert asset.status_code == 200, path
            assert secret not in asset.text
            assert asset.headers["x-content-type-options"] == "nosniff"
        for path in ("/assets/main.py", "/assets/var/web.sqlite3", "/assets/pyproject.toml"):
            assert client.get(path).status_code == 404


def test_private_responses_are_not_cacheable(tmp_path: Path):
    with TestClient(create_app(database_path=tmp_path / "demo.sqlite3")) as client:
        for path in ("/api/me", "/api/requests"):
            denied = client.get(path)
            assert denied.status_code == 401
            assert denied.headers["cache-control"] == "no-store"
            assert denied.headers["referrer-policy"] == "no-referrer"
