# config.py
"""
配置模块

API Key 优先级：
1. 环境变量 DEEPSEEK_API_KEY（上云/生产环境推荐）
2. 本地 config.local.py（本机运行兜底，不提交 Git）

其他配置项也支持环境变量覆盖，未设置时使用默认值。
"""
import os

def _load_api_key():
    """读取 API Key：优先环境变量，其次本地 config.local.py"""
    key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    try:
        from config_local import DEEPSEEK_API_KEY as local_key
        return (local_key or "").strip()
    except ImportError:
        return ""

DEEPSEEK_API_KEY = _load_api_key()
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

# ========== 调度配置 ==========
COLLECT_INTERVAL_MINUTES = int(os.getenv("COLLECT_INTERVAL_MINUTES", 10))  # 采集间隔：每 10 分钟
DAILY_REPORT_HOUR = int(os.getenv("DAILY_REPORT_HOUR", 9))                  # 日报生成时间：每天 09:00

if not DEEPSEEK_API_KEY:
    print("[WARN] 未检测到 DEEPSEEK_API_KEY（环境变量或 config.local.py 均未设置）")
