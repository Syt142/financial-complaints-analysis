"""Loopback-only review workbench. No input files or session data are persisted."""
import argparse
import csv
import io
import json
import logging
import re
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .phase2 import ROOT
from .phase4 import MAX_BYTES, analyze_csv
from .phase5 import analyze_with_impact, impact_csv

WEB = Path(__file__).with_name("phase4_web")
ASSETS = {
    "/": (WEB / "index.html", "text/html"),
    "/style.css": (WEB / "style.css", "text/css"),
    "/app.js": (WEB / "app.js", "text/javascript"),
    "/samples/double.csv": (ROOT / "data/phase5/double.csv", "text/csv"),
    "/samples/panel.csv": (ROOT / "evidence_phase2/panel.csv", "text/csv"),
}
for sample in ("normal", "missing", "duplicate", "renamed", "incomplete", "mixed", "omitted"):
    ASSETS[f"/samples/{sample}.csv"] = (ROOT / f"data/phase4/{sample}.csv", "text/csv")

CONTEXT_FIELDS = ("input_sha256", "review_start", "review_end", "budget", "scored",
                  "selected", "skipped", "model_version", "completeness", "completeness_note",
                  "coverage_status", "coverage_note", "missing_products", "unexpected_products",
                  "scope_sha256")
EXPORT_FIELDS = ("rank", "product", "month", "count", "baseline", "mad", "scale",
                 "score", "group_id", "zero_mad", "history_start", "history_end") + CONTEXT_FIELDS
PENDING_FIELDS = ("product", "month", "code", "reason") + CONTEXT_FIELDS


def _download(result, fields, rows):
    """Both lists carry the same scope, so a recipient can detect an incomplete handoff."""
    summary = result["summary"]
    coverage = result["coverage"]
    states = {"unchecked": "产品覆盖未核对", "matched": "产品清单一致", "mismatch": "产品清单不一致"}
    declared = result["completeness"] == "declared"
    context = dict(input_sha256=result["input_sha256"], model_version=result["model_version"],
                   completeness=result["completeness"], scope_sha256=result["scope_sha256"],
                   completeness_note="已提供完整性标记" if declared else "完整性未声明",
                   coverage_status=coverage["status"], coverage_note=states[coverage["status"]],
                   missing_products=json.dumps(coverage["missing"], ensure_ascii=False),
                   unexpected_products=json.dumps(coverage["unexpected"], ensure_ascii=False),
                   review_start=result["start"], review_end=result["end"], budget=result["budget"],
                   scored=summary["scored"], selected=summary["selected"], skipped=summary["skipped"])
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({**row, **context})
    return buffer.getvalue().encode("utf-8-sig")


def export_csv(result):
    return _download(result, EXPORT_FIELDS, (row for row in result["rows"] if row["selected"]))


def pending_csv(result):
    return _download(result, PENDING_FIELDS, result["skipped"])


def parse_options(query):
    return request_options(query)[0]


def request_options(query):
    options = parse_qs(query, keep_blank_values=True, max_num_fields=10, errors="strict")
    flag = options.pop("explain", ["0"])
    if flag not in (["0"], ["1"]):
        raise ValueError("explain 须为 0 或 1，且只能出现一次。")
    raw = options.pop("expected", None)
    expected = None
    if raw is not None:
        if len(raw) != 1:
            raise ValueError("预期产品清单只能提交一次。")
        try:
            expected = json.loads(raw[0])
        except (ValueError, RecursionError):
            raise ValueError("预期产品清单应为产品原名组成的 JSON 数组。") from None
        if not isinstance(expected, list):
            raise ValueError("预期产品清单须为非空数组。")
    if set(options) != {"start", "end", "budget"} or any(len(v) != 1 for v in options.values()):
        raise ValueError("请分别提供一次起始月、结束月与复核名额。")
    value = options["budget"][0]
    if not re.fullmatch(r"[0-9]{1,3}", value):
        raise ValueError("复核名额须为 1 至 100 的整数。")
    return (options["start"][0], options["end"][0], int(value), expected), flag == ["1"]


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def log_message(self, *args):
        # Suppress the default raw request line. Log only action, status and duration.
        pass

    def send_bytes(self, status, body, content_type, download=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_bytes(status, body, "application/json")

    def local_request(self):
        host = self.headers.get("Host")
        port = self.server.server_port
        origin = self.headers.get("Origin")
        if host in {f"127.0.0.1:{port}", f"localhost:{port}"} and origin in (None, f"http://{host}"):
            return True
        self.send_json(403, {"error": "请从本机复核台打开。"})
        return False

    def do_GET(self):
        if not self.local_request():
            return
        asset = ASSETS.get(self.path.partition("?")[0])
        if not asset:
            self.send_json(404, {"error": "找不到该资源。"})
            return
        path, content_type = asset
        try:
            data = path.read_bytes()
        except OSError:
            self.send_json(500, {"error": "本地资源不完整，请检查项目文件。"})
            return
        self.send_bytes(200, data, content_type)

    def do_POST(self):
        if not self.local_request():
            return
        target = urlsplit(self.path)
        if target.path not in ("/api/analyze", "/api/export", "/api/pending", "/api/impact"):
            self.send_json(404, {"error": "找不到该接口。"})
            return
        started = time.perf_counter()
        status = 400
        try:
            if self.headers.get_content_type() != "text/csv":
                raise ValueError("请提交 text/csv 格式的产品月计数。")
            if self.headers.get("Transfer-Encoding") or len(self.headers.get_all("Content-Length", [])) != 1:
                raise ValueError("请使用已知长度的 CSV 文件。")
            size = self.headers["Content-Length"]
            if not re.fullmatch(r"[0-9]{1,10}", size):
                raise ValueError("CSV 文件长度不正确。")
            length = int(size)
            if not 0 < length <= MAX_BYTES:
                raise ValueError("文件应非空且大小不超过 2 MiB。")
            options, explain = request_options(target.query)
            data = self.rfile.read(length)
            if len(data) != length:
                raise ValueError("上传中断，请重新导入完整文件。")
            extended = target.path == "/api/impact" or (target.path == "/api/analyze" and explain)
            result = (analyze_with_impact if extended else analyze_csv)(data, *options)
            status = 200
            if target.path == "/api/export":
                self.send_bytes(200, export_csv(result), "text/csv", download="review.csv")
            elif target.path == "/api/impact":
                self.send_bytes(200, impact_csv(result), "text/csv", download="impact.csv")
            elif target.path == "/api/pending":
                self.send_bytes(200, pending_csv(result), "text/csv", download="pending.csv")
            else:
                self.send_json(200, result)
        except ValueError as exc:
            self.send_json(400, {"error": str(exc)})
        except (TimeoutError, ConnectionError):
            status = 408
        finally:
            elapsed = (time.perf_counter() - started) * 1000
            logging.info("%s %d %.2f ms", target.path, status, elapsed)


def make_server(host="127.0.0.1", port=0):
    if host != "127.0.0.1":
        raise ValueError("复核台仅允许本机访问。")
    return ThreadingHTTPServer((host, port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with make_server(port=args.port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"投诉复核台  {url}  |  Ctrl+C 停止", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
