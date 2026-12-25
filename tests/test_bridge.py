import httpx
from idm_downloader import bridge


def test_extension_bridge(monkeypatch):
    monkeypatch.setattr(bridge, "BRIDGE_PORT", 0)
    accepted = []
    server = bridge.ExtensionBridgeServer(lambda *args: accepted.append(args))
    assert server.start()
    try:
        port = server._server.server_port
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            assert client.get("/ping").json()["app"] == "XiphLoad"
            data = {"url": "https://example.org/file.zip", "filename": r"C:\Downloads\file.zip"}
            for path in ("/show", "/download"):
                assert client.post(path, json=data, headers={"Origin": "https://example.org"}).status_code == 403
            assert client.post("/download", content=b"{}").status_code == 415
            assert client.post("/download", json={"url": "http://"}).status_code == 400
            assert client.post("/download", json=[]).status_code == 400
            assert client.post("/download", json={"url": "x" * 65536}).status_code == 413
            response = client.post("/download", json=data, headers={"Origin": "chrome-extension://" + "a"*32})
            assert response.json() == {"status": "accepted", "url": data["url"]}
            assert accepted == [(data["url"], "file.zip")]
    finally:
        server.stop()
