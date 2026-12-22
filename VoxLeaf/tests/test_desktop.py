from fastapi import FastAPI
from fastapi.testclient import TestClient

from voxleaf.desktop import guarded_app


def test_desktop_api_requires_private_window_header():
    app = FastAPI()

    @app.get('/')
    def open_reader():
        return {'ok': True}

    client = TestClient(guarded_app(app, 'test-window-secret'))
    assert client.get('/').status_code == 403
    assert client.get('/', headers={'x-voxleaf-desktop': 'wrong'}).status_code == 403
    assert client.get('/', headers={'x-voxleaf-desktop': 'test-window-secret'}).json() == {'ok': True}
