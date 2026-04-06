"""Flask web application for Phase 0 docx data refresh."""

import os
import uuid
import datetime
import shutil
import logging
from pathlib import Path

from flask import (
    Flask, render_template, request, send_file,
    redirect, url_for, flash, jsonify,
)

from src.config import PROJECT_ROOT

# ── 配置 ────────────────────────────────────────────────────────

UPLOAD_DIR = PROJECT_ROOT / "data" / "uploads"
OUTPUT_DIR = PROJECT_ROOT / "data" / "outputs"
ALLOWED_EXTENSIONS = {".docx"}
MAX_CONTENT_LENGTH = 20 * 1024 * 1024  # 20 MB

logger = logging.getLogger(__name__)


def create_app() -> Flask:
    """Create and configure the Flask application."""
    app = Flask(
        __name__,
        template_folder=str(Path(__file__).parent / "templates"),
    )
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", "crisisinvest-dev-key")
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

    # 确保目录存在
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── 路由 ────────────────────────────────────────────────────

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/upload", methods=["POST"])
    def upload():
        file = request.files.get("file")
        if not file or file.filename == "":
            flash("请选择一个 .docx 文件", "error")
            return redirect(url_for("index"))

        ext = Path(file.filename).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            flash("仅支持 .docx 格式文件", "error")
            return redirect(url_for("index"))

        # 保存上传文件
        job_id = uuid.uuid4().hex[:12]
        original_name = Path(file.filename).stem
        upload_path = UPLOAD_DIR / f"{job_id}_{file.filename}"
        file.save(str(upload_path))

        return redirect(url_for("process", job_id=job_id, filename=file.filename))

    @app.route("/process/<job_id>/<filename>")
    def process(job_id, filename):
        return render_template(
            "process.html",
            job_id=job_id,
            filename=filename,
        )

    @app.route("/api/refresh/<job_id>/<filename>", methods=["POST"])
    def api_refresh(job_id, filename):
        """Execute the Phase 0 refresh pipeline. Called via AJAX."""
        upload_path = UPLOAD_DIR / f"{job_id}_{filename}"
        if not upload_path.exists():
            return jsonify({"status": "error", "message": "上传文件不存在，请重新上传"}), 404

        try:
            result = _run_refresh(str(upload_path), job_id, filename)
            return jsonify(result)
        except Exception as e:
            logger.exception("Refresh failed")
            return jsonify({"status": "error", "message": f"处理失败: {e}"}), 500

    @app.route("/download/<job_id>/<filename>")
    def download(job_id, filename):
        output_path = OUTPUT_DIR / f"{job_id}_{filename}"
        if not output_path.exists():
            flash("输出文件不存在，可能处理未完成", "error")
            return redirect(url_for("index"))

        download_name = Path(filename).stem + "_updated.docx"
        return send_file(
            str(output_path),
            as_attachment=True,
            download_name=download_name,
        )

    return app


def _run_refresh(input_path: str, job_id: str, filename: str) -> dict:
    """Run the Phase 0 refresh pipeline and return result summary."""
    from src.phase0.docx_parser import parse_docx
    from src.phase0.identifier import identify_data_points
    from src.phase0.fetcher import DataFetcher
    from src.phase0.updater import process_data_points, update_date_references
    from src.phase0.docx_writer import apply_changes
    from src.phase0.changelog import append_changelog
    from src.phase0.models import Confidence, SkippedRecord
    from src.report.generator import load_project_mappings

    steps = []

    # Step 1: 文档解析
    parsed = parse_docx(input_path)
    steps.append({
        "step": 1,
        "name": "文档解析",
        "detail": f"{parsed.paragraph_count} 段落, {parsed.table_count} 表格",
    })

    # Step 2: 数据点识别
    project_mappings = load_project_mappings()
    data_points = identify_data_points(parsed, project_mappings)

    high = [dp for dp in data_points if dp.confidence == Confidence.HIGH]
    medium = [dp for dp in data_points if dp.confidence == Confidence.MEDIUM]
    low = [dp for dp in data_points if dp.confidence == Confidence.LOW]

    identified_list = []
    for dp in data_points:
        identified_list.append({
            "original_text": dp.original_text,
            "data_type": dp.data_type.value,
            "project_name": dp.project_name,
            "api_source": dp.api_source.value,
            "confidence": dp.confidence.value,
        })

    steps.append({
        "step": 2,
        "name": "数据点识别",
        "detail": f"发现 {len(data_points)} 个数据点（high: {len(high)}, medium: {len(medium)}, low: {len(low)}）",
        "data_points": identified_list,
    })

    # Step 3: 拉取实时数据 + Step 4: 比对更新
    fetcher = DataFetcher()
    fetcher.dune.reset_budget()

    points_to_process = [dp for dp in data_points if dp.confidence != Confidence.LOW]
    changes, skipped = process_data_points(points_to_process, fetcher)

    for dp in low:
        skipped.append(SkippedRecord(
            original_text=dp.original_text,
            reason="置信度 low，无法匹配到已接入 API",
            data_type=dp.data_type,
        ))

    changes_list = []
    for c in changes:
        changes_list.append({
            "data_type": c.data_type_label,
            "old_value": c.old_value,
            "new_value": c.new_value,
            "change_pct": c.change_pct,
            "is_significant": c.is_significant,
            "api_source": c.api_source.value,
        })

    steps.append({
        "step": 3,
        "name": "数据拉取与比对",
        "detail": f"成功获取 {len(changes)} 项，跳过 {len(skipped)} 项",
        "changes": changes_list,
    })

    # Step 5: 回写文档
    output_path = OUTPUT_DIR / f"{job_id}_{Path(input_path).name}"

    for change in changes:
        change.formatted_new_text = update_date_references(change.formatted_new_text)

    applied = apply_changes(input_path, str(output_path), changes)
    append_changelog(str(output_path), changes, skipped)

    significant = [c for c in changes if c.is_significant]

    steps.append({
        "step": 4,
        "name": "文档更新",
        "detail": f"已更新 {applied} 个数据点，{len(significant)} 个显著变化",
    })

    return {
        "status": "success",
        "job_id": job_id,
        "filename": Path(input_path).name,
        "total_identified": len(data_points),
        "total_updated": applied,
        "total_skipped": len(skipped),
        "significant_count": len(significant),
        "steps": steps,
        "download_url": f"/download/{job_id}/{Path(input_path).name}",
    }
