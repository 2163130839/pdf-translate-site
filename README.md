# 英文论文 PDF 翻译网站

把 [PDFMathTranslate-next](https://github.com/PDFMathTranslate-next/PDFMathTranslate-next)
和 [BabelDOC](https://github.com/funstory-ai/BabelDOC) 部署成一个网站：
上传英文论文 PDF → 生成**中文版** + **中英对照版**，公式/图表/排版保留。

## 两个项目的关系（先说清）

不是两个独立工具拼凑：**PDFMathTranslate-next 本身就是 BabelDOC 的官方参考实现**，
BabelDOC 是它底层的 PDF 解析/排版引擎。所以本项目以 pdf2zh-next 为翻译引擎、
把 BabelDOC 作为依赖一并锁定版本安装（见 `requirements.txt`）：

- `pdf2zh-next==2.10.2`
- `babeldoc==0.7.1`（pdf2zh-next 2.10.2 要求 `>=0.7.1,<0.8.0`；
  BabelDOC 最新 0.8.x 与当前 pdf2zh-next 不兼容，不要单独升级）

本仓库只加了一层薄封装：FastAPI 后端（上传/进度/下载）+ 中文前端页面。

## 功能

- 拖拽上传英文 PDF，进度条 + 引擎日志尾部，完成后下载中文版/对照版
- 三种翻译引擎：
  - **SiliconFlow 免费服务**（免 Key，pdf2zh-next 官方免费通道，推荐先试）
  - **OpenAI 兼容接口**（填自己的 API Key / Base URL / 模型，
    如 DeepSeek、硅基流动、OpenAI 官方；Key 只存浏览器 localStorage，
    后端不落盘、不记日志）
  - **Bing / Google 翻译**（免 Key；Google 在国内网络可能不通）
- 扫描版（图片）PDF 效果较差；长论文耗时数分钟

## 本地运行

```bash
python3 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
# 打开 http://localhost:8000
```

首次翻译会自动下载 BabelDOC 的模型/字体资源（约几百 MB），耐心等一次。

## Docker 一键部署（推荐）

```bash
docker compose up -d --build
# 打开 http://localhost:8000
```

## 免费云部署（后端必须有服务器）

> **GitHub Pages 只能放静态前端**（本仓库 `docs/` 就是演示页），
> 翻译后端是 Python 服务，必须部署到能跑 Docker/Python 的服务器，
> 然后在演示页「后端地址」里填后端 URL。Pages 本身跑不了翻译。

可选免费/低成本方案（任选其一，都不用绑卡先试）：

1. **Hugging Face Spaces（Docker）**：新建 Space 选 Docker，把本仓库推上去，
   `Dockerfile` 已就绪；Space 免费档 CPU 较慢，长论文会等很久。
   注意 Spaces 监听端口需与 `PORT` 环境变量一致（Dockerfile 已处理）。
2. **Render**：仓库带 `render.yaml`，在 Render 选 Blueprint 导入本仓库即可；
   免费档会休眠、内存小，大 PDF 可能 OOM，只适合小论文试用。
3. **自己的云服务器 / 家里电脑**：`docker compose up -d` 后用内网穿透
   （如 Cloudflare Tunnel）暴露，是最稳的免费方案。

部署后把后端地址填进 GitHub Pages 演示页，即可在线使用；
也可以直接打开后端地址（自带同一套前端页面）。

## 接口

| 接口 | 说明 |
|---|---|
| `GET /api/health` | 健康检查 |
| `POST /api/translate` | multipart 上传：`file`、`engine`、`api_key`、`base_url`、`model`，返回 `job_id` |
| `GET /api/jobs/{job_id}` | 任务状态/进度/日志尾部 |
| `GET /api/jobs/{job_id}/download/mono` | 下载中文版 |
| `GET /api/jobs/{job_id}/download/dual` | 下载中英对照版 |

环境变量：`PORT`（默认 8000）、`MAX_UPLOAD_MB`（默认 100）、`DATA_DIR`。

## 测试

```bash
pip install pytest httpx
python -m pytest tests/ -q
```

## 许可

本封装代码可自由使用；翻译引擎 PDFMathTranslate-next / BabelDOC 为
AGPL-3.0，部署对外提供服务时请遵守其许可（公开源码等）。
