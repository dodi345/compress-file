import io
from urllib.parse import unquote

import pytest

from tests.helpers import open_bytes
from tools_work.web import create_app


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "MAX_CONTENT_LENGTH": 2 * 1024 * 1024})
    return app.test_client()


def post(client, tool, filename, data, **form):
    return client.post(f"/api/tools/{tool}", data={"file": (io.BytesIO(data), filename), **form},
                       content_type="multipart/form-data")


def test_index_page_uses_static_assets(client):
    r = client.get("/")
    html = r.get_data(as_text=True)
    assert r.status_code == 200
    assert "/static/css/style.css" in html and 'type="module"' in html
    assert client.get("/static/js/app.js").status_code == 200


def test_health_and_tools(client):
    assert client.get("/api/health").get_json()["status"] == "ok"
    tools = {t["name"]: t for t in client.get("/api/tools").get_json()["tools"]}
    assert set(tools) == {"compress", "resize", "gif", "excel"}
    assert tools["gif"]["accepts"] == [".gif"]


def test_compress(client, photo_jpeg):
    r = post(client, "compress", "photo.jpg", photo_jpeg, quality="70", format="webp")
    assert r.status_code == 200
    assert r.headers["X-Status"] == "ok" and unquote(r.headers["X-Filename"]) == "photo.webp"
    assert r.mimetype == "image/webp"
    assert "filename*=UTF-8''photo.webp" in r.headers["Content-Disposition"]


def test_compress_kept(client, tiny_png):
    r = post(client, "compress", "blank.png", tiny_png)
    assert r.headers["X-Status"] == "kept" and r.data == tiny_png


def test_resize_with_checkbox_semantics(client, photo_jpeg):
    r = post(client, "resize", "photo.jpg", photo_jpeg, width="300", height="300", fit="cover",
             no_upscale="on", suffix="_300")
    assert unquote(r.headers["X-Filename"]) == "photo_300.jpg"
    assert open_bytes(r.data).size == (300, 300)


def test_gif_scale_is_percent(client, animated_gif):
    r = post(client, "gif", "a.gif", animated_gif, scale="25")
    assert open_bytes(r.data).size == (50, 25)


def test_excel(client, ip_xlsx):
    r = post(client, "excel", "ips.xlsx", ip_xlsx, fix_ip="on")
    assert r.mimetype == "text/plain" and b"192.168.100.200,B" in r.data
    assert "1 IP repaired" in unquote(r.headers["X-Note"])


def test_filename_path_is_stripped(client, photo_jpeg):
    r = post(client, "compress", "../../etc/photo.jpg", photo_jpeg)
    assert unquote(r.headers["X-Filename"]) == "photo.jpg"


@pytest.mark.parametrize("tool, filename, data, form, status, code", [
    ("compress", "a.jpg", b"x", {"quality": "0"}, 400, "invalid_option"),
    ("compress", "a.jpg", b"x", {"quality": "abc"}, 400, "invalid_option"),
    ("resize", "a.jpg", b"x", {"width": "100"}, 400, "invalid_option"),
    ("resize", "a.jpg", b"x", {"width": "10", "height": "10", "suffix": "../x"}, 400, "invalid_option"),
    ("gif", "a.jpg", b"x", {}, 415, "unsupported_file"),
    ("compress", "a.jpg", b"not an image", {}, 422, "invalid_file"),
    ("nope", "a.jpg", b"x", {}, 404, "unknown_tool"),
])
def test_errors_are_json(client, tool, filename, data, form, status, code):
    r = post(client, tool, filename, data, **form)
    assert r.status_code == status
    assert r.get_json()["code"] == code and r.get_json()["error"]


def test_excel_missing_column(client, ip_xlsx):
    r = post(client, "excel", "ips.xlsx", ip_xlsx, ip_col="nope")
    assert r.status_code == 400 and r.get_json()["code"] == "column_not_found"


def test_too_large(client):
    r = post(client, "compress", "big.jpg", b"0" * (3 * 1024 * 1024))
    assert r.status_code == 413 and r.get_json()["error"] == "file is larger than 2 MB"


def test_no_file(client):
    r = client.post("/api/tools/compress", data={}, content_type="multipart/form-data")
    assert r.status_code == 400 and r.get_json()["error"] == "no file received"


def test_unexpected_errors_dont_leak_details(client, monkeypatch, photo_jpeg):
    from tools_work.services import tools

    def boom(*_args):
        raise RuntimeError("secret internal detail")
    monkeypatch.setattr(tools, "process", boom)
    r = post(client, "compress", "a.jpg", photo_jpeg)
    assert r.status_code == 500 and "secret" not in r.get_data(as_text=True)


def test_wsgi_entry_point_serves_the_app():
    from tools_work.web.wsgi import app

    assert app.test_client().get("/api/health").get_json()["status"] == "ok"


def test_max_jobs_limits_files_processed_at_once(monkeypatch, photo_jpeg):
    import threading
    import time

    from tools_work.services import tools

    real_process, running, peak, lock = tools.process, 0, 0, threading.Lock()

    def tracked(*args):
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return real_process(*args)

    monkeypatch.setattr(tools, "process", tracked)
    app = create_app({"TESTING": True, "MAX_JOBS": 1})
    statuses = []

    def send():
        statuses.append(post(app.test_client(), "compress", "photo.jpg", photo_jpeg).status_code)

    threads = [threading.Thread(target=send) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert statuses == [200, 200, 200]
    assert peak == 1
