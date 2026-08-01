# scheduler.py
"""
EventMonitor 定时调度器

调度逻辑：
- 每 10 分钟（config.COLLECT_INTERVAL_MINUTES）：
    1) 运行 collector.py 采集数据
    2) 同步今日事件 xlsx 到 SYNC_DIR/事件池/
- 每天 09:00（上海时区）：
    1) 归档昨日数据
    2) 生成日报 PDF（输出到 SYNC_DIR/日报/）
    3) 若周一，生成周报 PDF（输出到 SYNC_DIR/周报/）
    4) 同步今日事件 xlsx
"""
import os
import csv
import time
import shutil
import logging
from datetime import datetime, timedelta
from threading import Thread

try:
    from zoneinfo import ZoneInfo
    TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")
except ImportError:
    TZ_SHANGHAI = None  # Python < 3.9 兜底（本项目 3.14 不需要）

import config
from collector import run_collector
from storage import archive_yesterday, XLSX_FILE
from report_daily import generate_daily_report
from report_weekly import generate_weekly_report
from report_utils import load_events

# 同步根目录：报告 + 今日 xlsx 输出到这里
SYNC_DIR = "E:/舆情报告"
# 子目录
DIR_DAILY = "日报"
DIR_WEEKLY = "周报"
DIR_POOL = "事件池"
# 待同步暂存目录：目标文件被占用时，最新数据先暂存这里，解锁后自动补发
PENDING_DIR = "data/pending_sync"


def _now():
    """获取上海时区的当前时间（上云后容器默认 UTC 时也能正确触发）"""
    if TZ_SHANGHAI:
        return datetime.now(TZ_SHANGHAI)
    return datetime.now()


def _ensure_dirs():
    """确保所有同步子目录存在"""
    for d in [SYNC_DIR, DIR_DAILY, DIR_WEEKLY, DIR_POOL]:
        full = os.path.join(SYNC_DIR, d) if d != SYNC_DIR else d
        os.makedirs(full, exist_ok=True)


def _cleanup_tmp(tmp):
    """清理同步失败留下的临时文件（尽力而为）"""
    try:
        if os.path.exists(tmp):
            os.remove(tmp)
    except OSError:
        pass


def _sync_pending():
    """补发待同步暂存文件：直接尝试覆盖，目标解锁则成功，仍被占用则留待下轮"""
    os.makedirs(PENDING_DIR, exist_ok=True)
    for fname in os.listdir(PENDING_DIR):
        if not fname.endswith(".xlsx"):
            continue
        src = os.path.join(PENDING_DIR, fname)
        target = os.path.join(SYNC_DIR, DIR_POOL, fname)
        tmp = target + ".tmp"
        try:
            with open(src, "rb") as sf, open(tmp, "wb") as df:
                shutil.copyfileobj(sf, df)
            if os.path.exists(target):
                os.remove(target)
            os.replace(tmp, target)
            os.remove(src)  # 补发成功，清理暂存
            log.info(f"📤 已补发暂存文件：{fname}")
        except (PermissionError, OSError) as e:
            log.warning(f"⚠️ 补发 {fname} 失败（可能仍被占用）：{e}，留待下轮")
            _cleanup_tmp(tmp)


def _sync_today_xlsx():
    """把当前活跃 xlsx 复制到 SYNC_DIR/事件池/事件池_YYYY-MM-DD.xlsx
    每天一个文件，当天覆盖更新
    文件锁冲突（Excel/坚果云占用）时：递增重试 → 暂存待补发 → 下轮自动补发
    """
    _ensure_dirs()
    # 先尝试补发上次因占用而暂存的文件（用户可能已关闭 Excel）
    _sync_pending()

    today_str = _now().strftime("%Y-%m-%d")
    target = os.path.join(SYNC_DIR, DIR_POOL, f"事件池_{today_str}.xlsx")
    if not os.path.exists(XLSX_FILE):
        log.warning(f"⚠️ 源 xlsx 不存在：{XLSX_FILE}")
        return None

    # 先写临时文件，成功后原子替换，避免半截文件
    tmp = target + ".tmp"
    max_retries = 3  # 递增间隔重试，给短暂锁释放机会
    for attempt in range(1, max_retries + 1):
        try:
            with open(XLSX_FILE, "rb") as src, open(tmp, "wb") as dst:
                shutil.copyfileobj(src, dst)
            # 原子替换（Windows 上 os.replace 支持跨文件系统）
            if os.path.exists(target):
                os.remove(target)
            os.replace(tmp, target)
            log.info(f"📄 今日 xlsx 已同步：{target}")
            return target
        except PermissionError as e:
            # 目标被占用（Excel/坚果云打开）→ 递增等待后重试
            if attempt < max_retries:
                log.warning(f"⚠️ 同步第 {attempt} 次遇占用（{e}），{attempt*2}s 后重试")
                time.sleep(attempt * 2)
            else:
                # 重试仍失败：暂存最新数据，解锁后由 _sync_pending 自动补发
                _stash_pending(today_str)
                _cleanup_tmp(tmp)
                return None
        except OSError as e:
            log.warning(f"⚠️ 同步第 {attempt}/{max_retries} 次失败：{e}")
            if attempt < max_retries:
                time.sleep(2)
            else:
                log.error(f"❌ 同步今日 xlsx 失败（已重试 {max_retries} 次）：{e}")
                _cleanup_tmp(tmp)
                return None


def _stash_pending(today_str):
    """把最新 xlsx 暂存到 pending 目录，供解锁后自动补发"""
    os.makedirs(PENDING_DIR, exist_ok=True)
    pending = os.path.join(PENDING_DIR, f"事件池_{today_str}.xlsx")
    try:
        with open(XLSX_FILE, "rb") as src, open(pending, "wb") as dst:
            shutil.copyfileobj(src, dst)
        log.warning(f"🔒 目标文件被占用，最新数据已暂存：{pending}，解锁后自动补发")
    except OSError as e:
        log.warning(f"⚠️ 暂存最新数据失败：{e}")


def _load_archived_events(archive_csv_path):
    """从归档 CSV 加载事件"""
    events = []
    if not archive_csv_path or not os.path.exists(archive_csv_path):
        return events
    with open(archive_csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            events.append(row)
    return events


def job_collect():
    """采集任务 + 同步今日 xlsx"""
    log.info("🚀 开始定时采集")
    try:
        run_collector()
        log.info("✅ 定时采集完成")
    except Exception as e:
        log.error(f"❌ 采集异常：{e}")
    _sync_today_xlsx()


def job_daily_report():
    """每日 09:00 任务：归档 + 生成日报/周报（输出到 SYNC_DIR 子目录）"""
    log.info("📅 开始每日任务")
    _ensure_dirs()

    now = _now()
    yesterday = (now - timedelta(days=1)).date()
    yesterday_str = yesterday.strftime("%Y%m%d")

    # 1) 归档昨日数据
    archive_xlsx, archive_csv = archive_yesterday()

    # 2) 生成日报（输出到 SYNC_DIR/日报/）
    daily_dir = os.path.join(SYNC_DIR, DIR_DAILY)
    if archive_csv:
        archived_events = _load_archived_events(archive_csv)
        daily_pdf = generate_daily_report(
            events=archived_events,
            output_name=f"舆情日报_{yesterday_str}.pdf",
            output_dir=daily_dir,
        )
    else:
        daily_pdf = generate_daily_report(
            output_name=f"舆情日报_{yesterday_str}.pdf",
            output_dir=daily_dir,
        )

    if daily_pdf:
        log.info(f"✅ 日报已生成：{daily_pdf}")
    else:
        log.warning("⚠️ 日报未生成（可能无 4-5 星事件）")

    # 3) 周一额外生成周报
    if now.weekday() == 0:  # 周一
        log.info("📅 今天是周一，生成周报")
        weekly_dir = os.path.join(SYNC_DIR, DIR_WEEKLY)
        week_events = _load_week_events(yesterday)
        weekly_pdf = generate_weekly_report(
            events=week_events,
            output_name=f"舆情周报_{yesterday_str}.pdf",
            output_dir=weekly_dir,
        )
        if weekly_pdf:
            log.info(f"✅ 周报已生成：{weekly_pdf}")
        else:
            log.warning("⚠️ 周报未生成（可能无 4-5 星事件）")

    # 4) 同步今日 xlsx
    _sync_today_xlsx()

    log.info("✅ 每日任务完成")


def _load_week_events(end_date):
    """加载过去7天（含 end_date）的所有事件"""
    start = end_date - timedelta(days=6)
    events = []
    archive_dir = "data/archive"
    current = start
    while current <= end_date:
        csv_name = f"event_pool_{current.strftime('%Y年%m月%d日')}.csv"
        csv_path = os.path.join(archive_dir, csv_name)
        if os.path.exists(csv_path):
            events.extend(_load_archived_events(csv_path))
        current += timedelta(days=1)
    events.extend(load_events())
    return events


class Scheduler:
    """简单调度器：基于循环 sleep 实现"""

    def __init__(self):
        self._running = False
        self._jobs = []

    def add_interval_job(self, name, func, interval_seconds):
        self._jobs.append({
            "name": name,
            "func": func,
            "interval": interval_seconds,
        })

    def add_daily_job(self, name, func, hour):
        self._jobs.append({
            "name": name,
            "func": func,
            "daily_hour": hour,
            "last_run_date": None,
        })

    def _run_interval(self, job):
        while self._running:
            try:
                job["func"]()
            except Exception as e:
                log.error(f"任务 {job['name']} 异常：{e}")
            time.sleep(job["interval"])

    def _run_daily(self, job):
        while self._running:
            now = _now()
            target_time = now.replace(hour=job["daily_hour"], minute=0, second=0, microsecond=0)
            today_str = now.strftime("%Y-%m-%d")

            if job["last_run_date"] != today_str and now >= target_time:
                try:
                    job["func"]()
                except Exception as e:
                    log.error(f"任务 {job['name']} 异常：{e}")
                job["last_run_date"] = today_str

            time.sleep(30)

    def start(self):
        self._running = True
        threads = []
        for job in self._jobs:
            if "interval" in job:
                t = Thread(target=self._run_interval, args=(job,), daemon=True, name=job["name"])
            else:
                t = Thread(target=self._run_daily, args=(job,), daemon=True, name=job["name"])
            t.start()
            threads.append(t)
            log.info(f"✅ 任务已启动：{job['name']}")
        return threads

    def stop(self):
        self._running = False
        log.info("🛑 调度器已停止")


def run_immediate_daily():
    log.info("⚡ 立即执行每日任务")
    job_daily_report()


def run_immediate_collect():
    log.info("⚡ 立即执行采集")
    job_collect()


# 日志配置（放在 _now 之后，让日志可用时区）
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(f"logs/scheduler_{_now().strftime('%Y%m%d')}.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)
log = logging.getLogger("scheduler")


if __name__ == "__main__":
    import sys

    scheduler = Scheduler()

    scheduler.add_interval_job(
        name="collector",
        func=job_collect,
        interval_seconds=config.COLLECT_INTERVAL_MINUTES * 60
    )

    scheduler.add_daily_job(
        name="daily_report",
        func=job_daily_report,
        hour=config.DAILY_REPORT_HOUR
    )

    if "--test-collect" in sys.argv:
        run_immediate_collect()
    elif "--test-daily" in sys.argv:
        run_immediate_daily()
    else:
        log.info("=" * 50)
        log.info("EventMonitor 调度器启动")
        log.info(f"采集间隔：{config.COLLECT_INTERVAL_MINUTES} 分钟")
        log.info(f"日报时间：每天 {config.DAILY_REPORT_HOUR:02d}:00（上海时区）")
        log.info(f"同步目录：{SYNC_DIR}")
        log.info(f"  ├─ {DIR_DAILY}/   日报 PDF")
        log.info(f"  ├─ {DIR_WEEKLY}/  周报 PDF（周一生成）")
        log.info(f"  └─ {DIR_POOL}/    事件池 xlsx（按日期命名）")
        log.info("=" * 50)
        threads = scheduler.start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            scheduler.stop()
            log.info("已退出")
