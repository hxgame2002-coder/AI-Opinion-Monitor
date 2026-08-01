# storage.py
import csv
import os
import shutil
from datetime import datetime, timedelta

import openpyxl
from openpyxl.styles import Alignment, PatternFill, Font, Border, Side
from openpyxl.utils import get_column_letter

# 主存储文件（xlsx，支持底色样式）
XLSX_FILE = "data/event_pool.xlsx"
# 兼容旧报告生成器的 CSV 镜像
CSV_FILE = "data/event_pool.csv"

# 表头顺序
HEADERS = [
    "ID", "事件名称", "分类", "风险等级", "摘要",
    "来源", "链接", "状态", "首次发现时间", "最后更新时间"
]

# 风险等级 -> 行底色（淡色，不刺眼，HEX 不带 #）
RISK_BG_COLORS = {
    "5": "FFD6D6",  # 淡红
    "4": "FFE8CC",  # 淡橙
    "3": "D6F5D6",  # 淡绿
    "2": "E8E8E8",  # 淡灰
    "1": None,      # 无底色
}

# 国际事件 -> 蓝色底
INTERNATIONAL_BG = "D6E8FF"


def _risk_bg(risk_level, category=""):
    """返回风险等级对应的 ARGB 背景色（或 None）"""
    if category == "国际":
        return INTERNATIONAL_BG
    return RISK_BG_COLORS.get(str(risk_level))


def ensure_files():
    """如果文件不存在，创建并写入中文表头"""
    os.makedirs("data", exist_ok=True)

    # 创建 xlsx
    if not os.path.exists(XLSX_FILE):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "事件池"
        ws.append(HEADERS)
        _apply_header_style(ws)
        _apply_column_widths(ws)
        wb.save(XLSX_FILE)

    # 创建 csv 镜像
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, mode='w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerow(HEADERS)


def _apply_header_style(ws):
    """表头样式：居中、加粗、深色背景白字"""
    fill = PatternFill(start_color="2D7D46", end_color="2D7D46", fill_type="solid")
    font = Font(name="宋体", bold=True, color="FFFFFF", size=11)
    align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(border_style="thin", color="BBBBBB")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx in range(1, len(HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = fill
        cell.font = font
        cell.alignment = align
        cell.border = border


def _apply_column_widths(ws):
    """设置列宽"""
    widths = {
        1: 6,    # ID
        2: 30,   # 事件名称
        3: 12,   # 分类
        4: 10,   # 风险等级
        5: 40,   # 摘要
        6: 14,   # 来源
        7: 30,   # 链接
        8: 10,   # 状态
        9: 20,   # 首次发现时间
        10: 20,  # 最后更新时间
    }
    for col_idx, w in widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w


def _apply_row_style(ws, row_idx, risk_level, category):
    """数据行样式：居中、按风险底色、边框"""
    bg = _risk_bg(risk_level, category)
    fill = None
    if bg:
        fill = PatternFill(start_color=bg, end_color=bg, fill_type="solid")

    font = Font(name="宋体", size=10)
    align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    thin = Side(border_style="thin", color="CCCCCC")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx in range(1, len(HEADERS) + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.font = font
        cell.alignment = align
        cell.border = border
        if fill:
            cell.fill = fill


def _read_all_rows():
    """读取所有数据行（跳过表头），返回 list[list]"""
    if not os.path.exists(XLSX_FILE):
        return []
    wb = openpyxl.load_workbook(XLSX_FILE, read_only=True)
    ws = wb.active
    rows = []
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i == 0:
            continue
        rows.append(list(row))
    wb.close()
    return rows


def _sort_by_risk_desc(rows):
    """按风险等级降序排序（5 在前，1 在后）"""
    def risk_key(row):
        try:
            return int(row[3]) if row[3] else 0
        except (ValueError, IndexError):
            return 0
    return sorted(rows, key=risk_key, reverse=True)


def _write_xlsx(rows):
    """重写 xlsx（已排序，应用样式）"""
    ensure_files()
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "事件池"

    # 表头
    ws.append(HEADERS)
    _apply_header_style(ws)
    _apply_column_widths(ws)

    # 数据行
    for row in rows:
        ws.append(row)

    # 应用行样式
    for i, row in enumerate(rows, start=2):
        risk = row[3] if len(row) > 3 else ""
        category = row[2] if len(row) > 2 else ""
        _apply_row_style(ws, i, risk, category)

    wb.save(XLSX_FILE)


def _write_csv_mirror(rows):
    """同步写入 CSV 镜像（供 report_utils.load_events 读取）"""
    with open(CSV_FILE, mode='w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(HEADERS)
        writer.writerows(rows)


def archive_if_needed():
    """检查 xlsx 是否需要归档（按 24 小时周期或跨日）"""
    if not os.path.exists(XLSX_FILE):
        return None

    rows = _read_all_rows()
    if not rows:
        return None

    earliest_date = None
    for row in rows:
        try:
            t = row[8] if len(row) > 8 else ""
            if t:
                d = datetime.strptime(str(t)[:10], "%Y-%m-%d").date()
                if earliest_date is None or d < earliest_date:
                    earliest_date = d
        except (ValueError, IndexError):
            continue

    if earliest_date is None:
        return None

    today = datetime.now().date()

    if (today - earliest_date).days >= 1 and _should_archive_today():
        return _do_archive(earliest_date)

    return None


def archive_yesterday():
    """显式归档昨日数据（供调度器调用）
    将所有首次发现时间为昨日的数据，归档到 archive/event_pool_YYYY年MM月DD日.xlsx
    返回 (archive_xlsx_path, archive_csv_path)，如无数据返回 (None, None)
    """
    if not os.path.exists(XLSX_FILE):
        return None, None

    rows = _read_all_rows()
    if not rows:
        return None, None

    yesterday = (datetime.now() - timedelta(days=1)).date()

    yesterday_rows = []
    today_rows = []
    for row in rows:
        try:
            t = row[8] if len(row) > 8 else ""
            if t:
                d = datetime.strptime(str(t)[:10], "%Y-%m-%d").date()
                if d == yesterday:
                    yesterday_rows.append(row)
                else:
                    today_rows.append(row)
            else:
                today_rows.append(row)
        except (ValueError, IndexError):
            today_rows.append(row)

    if not yesterday_rows:
        print(f"📭 昨日 ({yesterday}) 无数据需要归档")
        return None, None

    # 归档文件名
    archive_name_xlsx = f"event_pool_{yesterday.strftime('%Y年%m月%d日')}.xlsx"
    archive_name_csv = f"event_pool_{yesterday.strftime('%Y年%m月%d日')}.csv"
    archive_dir = "data/archive"
    os.makedirs(archive_dir, exist_ok=True)
    archive_xlsx_path = os.path.join(archive_dir, archive_name_xlsx)
    archive_csv_path = os.path.join(archive_dir, archive_name_csv)

    # 写入归档 xlsx
    str_yesterday_rows = [[str(c) if c is not None else "" for c in row] for row in yesterday_rows]
    _write_archive_file(archive_xlsx_path, str_yesterday_rows)

    # 写入归档 csv
    with open(archive_csv_path, mode='w', newline='', encoding='utf-8-sig') as f:
        writer = csv.writer(f)
        writer.writerow(HEADERS)
        writer.writerows(str_yesterday_rows)

    print(f"📦 已归档昨日数据：{archive_xlsx_path}（{len(yesterday_rows)} 条）")

    # 活跃文件：只保留今日数据，重新编号
    str_today_rows = [[str(c) if c is not None else "" for c in row] for row in today_rows]
    for i, row in enumerate(str_today_rows, 1):
        row[0] = i
    _write_xlsx(str_today_rows)
    _write_csv_mirror(str_today_rows)

    # 标记今日已归档
    _should_archive_today()

    return archive_xlsx_path, archive_csv_path


def _do_archive(earliest_date):
    """实际执行归档（按指定日期）"""
    archive_name = f"event_pool_{earliest_date.strftime('%Y年%m月%d日')}.xlsx"
    archive_dir = "data/archive"
    os.makedirs(archive_dir, exist_ok=True)
    archive_path = os.path.join(archive_dir, archive_name)

    if not os.path.exists(archive_path):
        shutil.copy2(XLSX_FILE, archive_path)
        print(f"📦 已归档旧事件池：{archive_path}")

        ensure_files()
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "事件池"
        ws.append(HEADERS)
        _apply_header_style(ws)
        _apply_column_widths(ws)
        wb.save(XLSX_FILE)
        _write_csv_mirror([])
        return archive_path

    return None


def _write_archive_file(path, rows):
    """写归档 xlsx 文件"""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "事件池"
    ws.append(HEADERS)
    _apply_header_style(ws)
    _apply_column_widths(ws)

    for row in rows:
        ws.append(row)

    for i, row in enumerate(rows, start=2):
        risk = row[3] if len(row) > 3 else ""
        category = row[2] if len(row) > 2 else ""
        _apply_row_style(ws, i, risk, category)

    wb.save(path)


def _should_archive_today():
    """今天是否已归档过（避免重复归档）"""
    marker = "data/.last_archive"
    today = datetime.now().strftime("%Y-%m-%d")
    if os.path.exists(marker):
        with open(marker, 'r', encoding='utf-8') as f:
            last = f.read().strip()
        if last == today:
            return False
    with open(marker, 'w', encoding='utf-8') as f:
        f.write(today)
    return True


def save_event(event_data, source="手动输入", url=""):
    """
    保存事件到 xlsx（并同步 CSV 镜像）
    event_data: analyzer.py 返回的 JSON
    返回值：'new' 新建 | 'updated' 已存在并升级 | False 不保存
    """
    ensure_files()
    archive_if_needed()

    existing = _read_all_rows()
    existing_names = [row[1] for row in existing if len(row) > 1]

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if event_data["event"] in existing_names:
        # 已存在 → 累加热度 + 风险升级 + 更新时间
        return _increment_event(existing, event_data, url, now)

    new_id = len(existing) + 1

    new_row = [
        new_id,
        event_data["event"],
        event_data["category"],
        event_data["risk_level"],
        event_data["summary"],
        source,
        url,
        "持续",
        now,
        now
    ]

    existing.append(new_row)

    existing = _sort_by_risk_desc(existing)

    for i, row in enumerate(existing, 1):
        row[0] = i

    str_rows = [[str(c) if c is not None else "" for c in row] for row in existing]

    _write_xlsx(str_rows)
    _write_csv_mirror(str_rows)

    print(f"✅ 事件已保存：{event_data['event']}")
    return "new"


def _increment_event(existing, event_data, url, now):
    """已存在事件：累加 hot_count、按规则升级风险、更新时间

    使用 ID 列旁的「状态」列记录 hot_count，格式：持续×N
    风险升级规则：hot_count 达 3/5 时，risk_level 上调（最多到 5）
    """
    name = event_data["event"]
    new_risk = int(event_data.get("risk_level", 2) or 2)

    for row in existing:
        if len(row) > 1 and row[1] == name:
            # 读取原风险
            try:
                old_risk = int(row[3]) if row[3] else 2
            except ValueError:
                old_risk = 2

            # 从状态列解析 hot_count（格式 "持续" 或 "持续×N"）
            status = str(row[7]) if len(row) > 7 and row[7] else "持续"
            hot = 1
            if "×" in status:
                try:
                    hot = int(status.split("×")[-1]) + 1
                except ValueError:
                    hot = 1
            else:
                hot = 2  # 第一次重复出现

            # 风险升级：取 max(AI 新评级, 原级+热度加成)
            if hot >= 5:
                boosted = min(5, old_risk + 2)
            elif hot >= 3:
                boosted = min(5, old_risk + 1)
            else:
                boosted = old_risk
            final_risk = max(new_risk, boosted, old_risk)

            row[3] = final_risk
            row[7] = f"持续×{hot}"
            row[9] = now  # 最后更新时间
            if url and not row[6]:
                row[6] = url
            # 摘要：如果 AI 给了新摘要且更长，覆盖
            new_summary = event_data.get("summary", "")
            old_summary = str(row[4]) if len(row) > 4 and row[4] else ""
            if new_summary and len(new_summary) > len(old_summary):
                row[4] = new_summary

            print(f"🔥 事件热度+1：{name}（hot={hot}, risk {old_risk}→{final_risk}）")
            break

    existing = _sort_by_risk_desc(existing)
    for i, row in enumerate(existing, 1):
        row[0] = i

    str_rows = [[str(c) if c is not None else "" for c in row] for row in existing]
    _write_xlsx(str_rows)
    _write_csv_mirror(str_rows)

    return "updated"


def get_risk_bg_color(risk_level, category=""):
    """返回风险等级对应的背景色（用于 PDF 渲染，兼容旧调用）"""
    bg = _risk_bg(risk_level, category)
    return f"#{bg}" if bg else ""


if __name__ == "__main__":
    from analyzer import analyze_news

    test_news_list = [
        "某地发生食品安全事件，多人送医",
        "四川甘孜发生6.8级地震，已致多人受伤",
        "某地突发山洪，冲毁道路，多人被困",
        "某明星发布新歌，粉丝狂欢"
    ]

    for news in test_news_list:
        print(f"\n📌 处理：{news}")
        print("-" * 40)
        result = analyze_news(news)
        if result.get("keep"):
            save_event(result, source="测试来源")
        else:
            print(f"⏭️ 不进入事件池：{news}")
