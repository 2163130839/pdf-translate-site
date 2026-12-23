"""接口冒烟测试（mock 引擎，不真翻译）：python -m pytest tests/ -q"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["ok"]

def test_openai_without_key_rejected():
    r = client.post("/api/translate",
                    files={"file": ("a.pdf", b"%PDF-1.4 x", "application/pdf")},
                    data={"engine": "openai"})
    assert r.status_code == 400

def test_non_pdf_rejected():
    r = client.post("/api/translate",
                    files={"file": ("a.txt", b"hello", "text/plain")},
                    data={"engine": "siliconflowfree"})
    assert r.status_code == 400

def test_unknown_job_404():
    assert client.get("/api/jobs/nope").status_code == 404
