"""OAK HTTP API — 浏览器剪藏 + 移动端投递 Webhook

P3: 生态扩展 — 全端覆盖的知识摄入端点。

启动方式:
    oak daemon --api-port 8765
    或
    python -m oak.core.api --port 8765
"""

import json
from datetime import datetime
from pathlib import Path as FilePath
from typing import Optional

from aiohttp import web

from oak.config import OAKConfig
from oak.core.ingestion import IngestionEngine
from oak.core.vault import VaultManager
from oak.utils.file_utils import ensure_directory
from oak.utils.logging import logger

routes = web.RouteTableDef()


def create_app(config: OAKConfig, ingestion: IngestionEngine, vault: VaultManager) -> web.Application:
    """创建带依赖注入的 aiohttp Application"""
    app = web.Application()
    app["config"] = config
    app["ingestion"] = ingestion
    app["vault"] = vault
    app.add_routes(routes)
    return app


# ── 浏览器剪藏 API ──────────────────────────────────────────


@routes.post("/api/clip")
async def browser_clip(request: web.Request) -> web.Response:
    """浏览器剪藏端点

    接收浏览器扩展发送的网页内容，自动摄入到 Inbox。

    Request:
        POST /api/clip
        Content-Type: application/json
        {
            "url": "https://example.com/article",
            "title": "文章标题",
            "content": "剪藏的正文内容...",
            "source": "browser_extension",
            "tags": ["tech", "article"],
            "metadata": {
                "author": "作者名",
                "date_published": "2026-01-01"
            }
        }

    Response:
        {
            "status": "ok",
            "doc_id": "doc-a1b2c3d4e5f6",
            "inbox_path": "/path/to/inbox/file.md"
        }
    """
    ingestion = request.app["ingestion"]
    vault = request.app["vault"]
    config = request.app["config"]

    try:
        data = await request.json()
    except json.JSONDecodeError:
        return web.json_response(
            {"status": "error", "message": "Invalid JSON"},
            status=400,
        )

    # 验证必填字段
    url = data.get("url", "")
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()

    if not title:
        title = "未命名剪藏"
    if not content:
        return web.json_response(
            {"status": "error", "message": "content is required"},
            status=400,
        )

    # 构建 Markdown 内容
    now = datetime.utcnow()
    markdown_lines = []
    markdown_lines.append(f"# {title}")
    markdown_lines.append("")
    if url:
        markdown_lines.append(f"> 来源: [{url}]({url})")
        markdown_lines.append("")
    if data.get("metadata", {}).get("author"):
        markdown_lines.append(f"> 作者: {data['metadata']['author']}")
        markdown_lines.append("")
    markdown_lines.append(content)

    markdown_content = "\n".join(markdown_lines)

    # 写入临时文件供 IngestionEngine 处理
    clipped_dir = config.vault_path / "Inbox" / "_clips"
    ensure_directory(clipped_dir)
    safe_title = "".join(c for c in title[:40] if c.isalnum() or c in " _-").strip()
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    temp_path = clipped_dir / f"{timestamp}_{safe_title}.md"
    temp_path.write_text(markdown_content, encoding="utf-8")

    # 摄入
    try:
        doc = ingestion.ingest_file(temp_path)
        logger.info("browser_clip_ingested",
                     doc_id=doc.id,
                     title=title,
                     url=url[:100])

        return web.json_response({
            "status": "ok",
            "doc_id": doc.id,
            "title": doc.title,
            "inbox_path": str(doc.id),  # 不暴露绝对路径
            "message": f"已成功摄入: {doc.title}",
        })
    except Exception as e:
        logger.error("browser_clip_ingestion_failed", title=title, error=str(e))
        return web.json_response({
            "status": "error",
            "message": f"摄入失败: {str(e)}",
        }, status=500)


# ── 移动端投递 Webhook ───────────────────────────────────────


@routes.post("/api/webhook")
async def mobile_webhook(request: web.Request) -> web.Response:
    """移动端投递 Webhook

    接收移动端（快捷指令、Drafts、Obsidian Mobile）投递的内容。

    Request:
        POST /api/webhook
        Content-Type: application/json
        {
            "text": "投递的文本内容...",
            "title": "可选标题",
            "source_app": "drafts",
            "tags": ["idea", "personal"]
        }

    也支持 multipart/form-data（含文件上传）:
        - file: 上传的文件
        - title: 可选标题
        - source_app: 来源应用名
    """
    ingestion = request.app["ingestion"]
    vault = request.app["vault"]
    config = request.app["config"]

    content_type = request.content_type or ""

    # JSON 模式
    if "application/json" in content_type:
        try:
            data = await request.json()
        except json.JSONDecodeError:
            return web.json_response(
                {"status": "error", "message": "Invalid JSON"},
                status=400,
            )

        text = data.get("text", "").strip()
        title = data.get("title", "").strip()
        source_app = data.get("source_app", "mobile")
        tags = data.get("tags", [])

        if not title:
            title = text[:60].replace("\n", " ") if text else f"移动端投递 {datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        if not text:
            return web.json_response(
                {"status": "error", "message": "text is required"},
                status=400,
            )

        # 构建投递内容
        markdown_lines = []
        markdown_lines.append(f"# {title}")
        markdown_lines.append("")
        markdown_lines.append(f"> 投递自: {source_app}")
        markdown_lines.append(f"> 投递时间: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}")
        if tags:
            markdown_lines.append(f"> 标签: {', '.join('#' + t for t in tags)}")
        markdown_lines.append("")
        markdown_lines.append(text)

        markdown_content = "\n".join(markdown_lines)

        # 写入临时文件
        delivered_dir = config.vault_path / "Inbox" / "_delivered"
        ensure_directory(delivered_dir)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_title = "".join(c for c in title[:40] if c.isalnum() or c in " _-").strip()
        temp_path = delivered_dir / f"{timestamp}_{safe_title}_{source_app}.md"
        temp_path.write_text(markdown_content, encoding="utf-8")

        try:
            doc = ingestion.ingest_file(temp_path)
            logger.info("mobile_webhook_ingested",
                         doc_id=doc.id,
                         title=title,
                         source=source_app)

            return web.json_response({
                "status": "ok",
                "doc_id": doc.id,
                "title": doc.title,
                "message": f"投递成功: {doc.title}",
            })
        except Exception as e:
            logger.error("mobile_webhook_ingestion_failed", title=title, error=str(e))
            return web.json_response({
                "status": "error",
                "message": f"投递失败: {str(e)}",
            }, status=500)

    # 文件上传模式
    if "multipart/form-data" in content_type:
        reader = await request.multipart()

        file_field = None
        title = ""
        source_app = "mobile"

        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "file" and part.filename:
                file_data = await part.read()
                file_field = (part.filename, file_data)
            elif part.name == "title":
                title = (await part.read()).decode("utf-8", errors="ignore")
            elif part.name == "source_app":
                source_app = (await part.read()).decode("utf-8", errors="ignore")

        if not file_field:
            return web.json_response(
                {"status": "error", "message": "No file uploaded"},
                status=400,
            )

        filename, file_content = file_field
        if not title:
            title = FilePath(filename).stem

        # 保存上传文件
        delivered_dir = config.vault_path / "Inbox" / "_delivered"
        ensure_directory(delivered_dir)
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        safe_name = "".join(c for c in filename if c.isalnum() or c in " ._-").strip()
        temp_path = delivered_dir / f"{timestamp}_{source_app}_{safe_name}"
        temp_path.write_bytes(file_content)

        try:
            doc = ingestion.ingest_file(temp_path)
            logger.info("mobile_webhook_file_ingested",
                         doc_id=doc.id,
                         filename=filename)

            return web.json_response({
                "status": "ok",
                "doc_id": doc.id,
                "title": doc.title,
                "message": f"文件投递成功: {filename}",
            })
        except Exception as e:
            logger.error("mobile_webhook_file_ingestion_failed",
                         filename=filename, error=str(e))
            return web.json_response({
                "status": "error",
                "message": f"文件投递失败: {str(e)}",
            }, status=500)

    return web.json_response(
        {"status": "error", "message": f"Unsupported content type: {content_type}"},
        status=415,
    )


# ── 健康检查 + 状态接口 ──────────────────────────────────────


@routes.get("/api/health")
async def health_check(request: web.Request) -> web.Response:
    """健康检查"""
    return web.json_response({
        "status": "ok",
        "service": "OAK Agent",
        "version": "0.1.0",
        "timestamp": datetime.utcnow().isoformat(),
    })


@routes.get("/api/status")
async def api_status(request: web.Request) -> web.Response:
    """API 状态（含 Vault 统计）"""
    vault = request.app["vault"]
    stats = vault.get_vault_stats()
    return web.json_response({
        "status": "ok",
        "vault_path": str(vault.vault_path),
        "stats": {k: v for k, v in stats.items() if k != "vault_path"},
        "timestamp": datetime.utcnow().isoformat(),
    })


@routes.get("/api/ping")
async def ping(request: web.Request) -> web.Response:
    """Ping 测试"""
    return web.Response(text="pong")


# ── 启动入口 ──────────────────────────────────────────────────


def run_api_server(
    config: OAKConfig,
    host: str = "0.0.0.0",
    port: int = 8765,
) -> None:
    """独立启动 API 服务器"""
    ingestion = IngestionEngine(config)
    vault = VaultManager(config)
    vault.initialize_vault()

    app = create_app(config, ingestion, vault)

    logger.info("api_server_starting", host=host, port=port)
    print(f"OAK API Server 启动: http://{host}:{port}")
    print(f"  剪藏端点: POST /api/clip")
    print(f"  投递端点: POST /api/webhook")
    print(f"  健康检查: GET /api/health")
    print(f"  状态查询: GET /api/status")
    print(f"  按 Ctrl+C 停止")

    web.run_app(app, host=host, port=port)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="OAK API Server")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--vault", default="D:/AKO_knowledge")
    args = parser.parse_args()

    cfg = OAKConfig(vault_path=FilePath(args.vault))
    run_api_server(cfg, host=args.host, port=args.port)