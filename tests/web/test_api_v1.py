import io
from urllib.parse import unquote

import pytest

from tests.helpers import open_bytes
from tools_work.web import create_app

KEY = "rahasia"


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "MAX_CONTENT_LENGTH": 2 * 1024 * 1024, "API_KEY": KEY})
    return app.test_client()


def post(client, filename, data, key=KEY, **form):
    headers = {} if key is None else {"X-API-Key": key}
    return client.post("/api/v1/webp", data={"file": (io.BytesIO(data), filename), **form},
                       headers=headers, content_type="multipart/form-data")


def test_converts_jpeg_to_webp(client, photo_jpeg):
    r = post(client, "photo.jpg", photo_jpeg, quality="70")
    assert r.status_code == 200 and r.mimetype == "image/webp"
    assert unquote(r.headers["X-Filename"]) == "photo.webp" and r.headers["X-Status"] == "ok"
    assert open_bytes(r.data).format == "WEBP"


def test_always_webp_even_when_bigger(client, tiny_png):
    r = post(client, "blank.png", tiny_png)
    assert r.status_code == 200 and open_bytes(r.data).format == "WEBP"


def test_uppercase_extension(client, photo_jpeg):
    assert unquote(post(client, "IMG.JPG", photo_jpeg).headers["X-Filename"]) == "IMG.webp"


def test_low_quality_and_max_size(client, photo_jpeg):
    r = post(client, "p.jpg", photo_jpeg, quality="30", max_size="500")
    assert r.status_code == 200 and max(open_bytes(r.data).size) == 500


@pytest.mark.parametrize("key", [None, "", "salah", "rahasia-tapi-lebih-panjang"])
def test_wrong_or_missing_key_is_401(client, photo_jpeg, key):
    r = post(client, "p.jpg", photo_jpeg, key=key)
    assert r.status_code == 401 and r.get_json()["code"] == "unauthorized"


def test_key_checked_before_body_size(client):
    r = post(client, "big.jpg", b"0" * (3 * 1024 * 1024), key=None)
    assert r.status_code == 401


def test_disabled_without_configured_key(photo_jpeg):
    app = create_app({"TESTING": True, "API_KEY": ""})
    r = post(app.test_client(), "p.jpg", photo_jpeg)
    assert r.status_code == 503 and r.get_json()["error"] == "API is not enabled on this server"


@pytest.mark.parametrize("filename, data, form, status, code", [
    ("a.txt", b"x", {}, 415, "unsupported_file"),
    ("a.jpg", b"not an image", {}, 422, "invalid_file"),
    ("a.jpg", b"x", {"quality": "0"}, 400, "invalid_option"),
])
def test_errors_are_json(client, filename, data, form, status, code):
    r = post(client, filename, data, **form)
    assert r.status_code == status and r.get_json()["code"] == code


def test_animated_gif_is_415(client, animated_gif):
    r = post(client, "a.gif", animated_gif)
    assert r.status_code == 415 and "animated" in r.get_json()["error"]


def test_no_file(client):
    r = client.post("/api/v1/webp", data={}, headers={"X-API-Key": KEY},
                    content_type="multipart/form-data")
    assert r.status_code == 400 and r.get_json()["error"] == "no file received"


def test_browser_api_needs_no_key(client, photo_jpeg):
    r = client.post("/api/tools/compress", data={"file": (io.BytesIO(photo_jpeg), "p.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 200
