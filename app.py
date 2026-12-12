# -*- coding: utf-8 -*-
"""威科夫研究平台 · Web 后端（Flask）。
运行：python app.py  →  浏览器打开 http://127.0.0.1:5000
"""
import os
import sys
import threading
import webbrowser

from flask import Flask, request, jsonify, render_template
import wyckoff
from wyckoff._runtime import resource_root

# 打包后 templates/static 在 PyInstaller 解包目录（sys._MEIPASS），需显式指定
_RES = resource_root()
app = Flask(__name__,
            template_folder=os.path.join(_RES, "templates"),
            static_folder=os.path.join(_RES, "static"))


@app.route("/")
def index():
    return render_template("index.html")


# 可调参数白名单（对应蒸馏 11.3 标注骨架与 events.DEFAULT_PARAMS）
_PARAM_KEYS = {
    "vr_hi": float, "vr_lo": float, "clv_strong": float, "clv_weak": float,
    "event_n": int, "confirm_window": int, "confirm_vr": float, "confirm_clv": float,
}


@app.route("/api/analyze")
def api_analyze():
    code = (request.args.get("code") or "").strip()
    days = int(request.args.get("days") or 120)
    if not code:
        return jsonify({"error": "缺少 code 参数"}), 400
    params = {}
    for k, cast in _PARAM_KEYS.items():
        raw = request.args.get(k)
        if raw not in (None, ""):
            try:
                params[k] = cast(raw)
            except (TypeError, ValueError):
                pass
    try:
        result = wyckoff.analyze(code, days=days, params=params or None)
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": f"分析失败：{e}"}), 500


@app.route("/api/params")
def api_params():
    """返回当前默认参数（供前端参数面板渲染默认值）。"""
    from wyckoff.events import DEFAULT_PARAMS
    return jsonify(DEFAULT_PARAMS)


@app.route("/api/health")
def health():
    return jsonify({"ok": True})


if __name__ == "__main__":
    # Render/Railway 等平台注入 $PORT；本地默认 5000
    port = int(os.environ.get("PORT", 5000))
    host = os.environ.get("HOST", "0.0.0.0")
    url = f"http://127.0.0.1:{port}"
    print("=" * 52)
    print("           威科夫研究平台")
    print(f"  访问地址：{url}")
    print("  浏览器将自动打开；关闭此窗口即停止服务。")
    print("=" * 52)
    # 延迟打开浏览器，等 Flask 服务起来
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    try:
        app.run(host=host, port=port, debug=False, threaded=True)
    except OSError as e:
        msg = str(e).lower()
        if "address already in use" in msg or "10048" in msg:
            print(f"\n[提示] 端口 {port} 已被占用——可能已有一个平台实例在运行。")
            print(f"正在为你打开浏览器：{url}")
            webbrowser.open(url)
            try:
                input("\n按回车键关闭此窗口...")
            except EOFError:
                pass
        else:
            raise
