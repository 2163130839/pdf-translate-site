"""英文论文 PDF 翻译网站后端。

引擎：PDFMathTranslate-next (pdf2zh-next) —— 它本身就是 BabelDOC 的官方
参考实现，BabelDOC 作为底层依赖被锁定版本一并安装（见 requirements.txt）。
本服务只做一层薄封装：上传 -> 后台调用 pdf2zh_next CLI -> 下载 mono/dual。

API Key 处理：前端把 Key 存在浏览器 localStorage，翻译时随请求发来；
后端只把它传给子进程参数，不写日志、不落盘、不回显。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DATA_DIR", BASE / "data"))
DATA.mkdir(parents=True, exist_ok=True)
MAX_MB = int(os.environ.get("MAX_UPLOAD_MB", "100"))

app = FastAPI(title="英文论文 PDF 翻译")
# GitHub Pages 前端跨域调用后端（无 cookie/凭证，Key 随请求体传）
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"]
)
jobs: dict[str, dict] = {}
lock = threading.Lock()

ENGINES = {"siliconflowfree", "openai", "google", "bing"}


def _pdf2zh_cmd() -> list[str]:
    exe = shutil.which("pdf2zh_next")
    if exe:
        return [exe]
    sibling = Path(sys.executable).parent / "pdf2zh_next"
    return [str(sibling)] if sibling.exists() else [sys.executable, "-m", "pdf2zh_next"]


def _run_job(job_id: str, pdf_path: Path, out_dir: Path, engine: str,
             api_key: str, base_url: str, model: str,
             lang_in: str, lang_out: str) -> None:
    cmd = _pdf2zh_cmd() + [
        str(pdf_path), "--output", str(out_dir),
        "--lang-in", lang_in, "--lang-out", lang_out,
        "--watermark-output-mode", "no_watermark",
    ]
    if engine == "siliconflowfree":
        cmd.append("--siliconflowfree")
    elif engine == "openai":
        cmd += ["--openai", "--openai-api-key", api_key]
        if base_url:
            cmd += ["--openai-base-url", base_url]
        if model:
            cmd += ["--openai-model", model]
    elif engine in ("google", "bing"):
        cmd.append(f"--{engine}")
    log_lines: list[str] = []
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True,
                                cwd=str(out_dir))
        assert proc.stdout is not None
        for line in proc.stdout:
            clean = line.rstrip()
            if api_key and api_key in clean:  # 双保险：Key 永不进日志
                clean = clean.replace(api_key, "***")
            log_lines.append(clean)
            m = re.search(r"(\d{1,3})%", clean)
            with lock:
                if m:
                    jobs[job_id]["progress"] = min(99, int(m.group(1)))
                jobs[job_id]["log_tail"] = log_lines[-15:]
        rc = proc.wait()
        stem = pdf_path.stem
        mono = out_dir / f"{stem}-mono.pdf"
        dual = out_dir / f"{stem}-dual.pdf"
        with lock:
            if rc == 0 and (mono.exists() or dual.exists()):
                jobs[job_id].update(status="done", progress=100,
                                    mono=mono.exists(), dual=dual.exists(),
                                    stem=stem)
            else:
                jobs[job_id].update(
                    status="error",
                    error="翻译引擎退出码 %s，详见日志尾部" % rc)
    except Exception as e:  # noqa: BLE001
        with lock:
            jobs[job_id].update(status="error", error=str(e))


@app.get("/api/health")
def health():
    return {"ok": True, "engine": "pdf2zh-next + BabelDOC",
            "pdf2zh_next_found": shutil.which("pdf2zh_next") is not None}


@app.post("/api/translate")
async def translate(file: UploadFile = File(...),
                    engine: str = Form("siliconflowfree"),
                    api_key: str = Form(""),
                    base_url: str = Form(""),
                    model: str = Form(""),
                    lang_in: str = Form("en"),
                    lang_out: str = Form("zh-CN")):
    if engine not in ENGINES:
        raise HTTPException(400, f"不支持的引擎: {engine}")
    if engine == "openai" and not api_key.strip():
        raise HTTPException(400, "使用 OpenAI 兼容引擎时必须填写 API Key"
                                 "（或改用免费的 SiliconFlow 免费服务）")
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "只接受 PDF 文件")
    data = await file.read()
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"文件超过 {MAX_MB}MB 上限")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "文件不是有效的 PDF")
    job_id = uuid.uuid4().hex[:12]
    job_dir = DATA / job_id
    job_dir.mkdir(parents=True)
    safe = re.sub(r"[^\w.\- ]", "_", Path(file.filename).name) or "paper.pdf"
    pdf_path = job_dir / safe
    pdf_path.write_bytes(data)
    with lock:
        jobs[job_id] = {"status": "running", "progress": 0,
                        "log_tail": [], "mono": False, "dual": False}
    threading.Thread(target=_run_job, daemon=True,
                     args=(job_id, pdf_path, job_dir, engine,
                           api_key.strip(), base_url.strip(),
                           model.strip(), lang_in, lang_out)).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    with lock:
        job = jobs.get(job_id)
        if not job:
            raise HTTPException(404, "任务不存在（服务重启后任务会丢失）")
        return JSONResponse(dict(job))


@app.get("/api/jobs/{job_id}/download/{kind}")
def download(job_id: str, kind: str):
    if kind not in ("mono", "dual"):
        raise HTTPException(400, "kind 只能是 mono 或 dual")
    with lock:
        job = jobs.get(job_id)
    if not job or job["status"] != "done":
        raise HTTPException(404, "任务未完成")
    path = DATA / job_id / f"{job['stem']}-{kind}.pdf"
    if not path.exists():
        raise HTTPException(404, f"{kind} 文件不存在")
    label = "中文版" if kind == "mono" else "中英对照版"
    return FileResponse(path, media_type="application/pdf",
                        filename=f"{job['stem']}-{label}.pdf")


app.mount("/", StaticFiles(directory=BASE / "static", html=True), name="static")
