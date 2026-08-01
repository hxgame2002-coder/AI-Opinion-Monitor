# report_utils.py
import csv
import os
from datetime import datetime, timedelta


def load_events():
    """从 CSV 加载所有事件"""
    events = []
    csv_path = "data/event_pool.csv"
    if not os.path.exists(csv_path):
        return events
    with open(csv_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            events.append(row)
    return events


def filter_by_risk(events, min_risk=4):
    """只保留风险等级 >= min_risk 的事件，按 5→4 降序排序"""
    filtered = []
    for e in events:
        risk = e.get('风险等级', '0')
        try:
            risk_int = int(risk)
        except ValueError:
            continue
        if risk_int >= min_risk:
            filtered.append(e)
    # 按风险等级降序（5 在前，4 在后）
    filtered.sort(key=lambda x: int(x.get('风险等级', 0)), reverse=True)
    return filtered


def filter_domestic_only(events):
    """只保留国内或涉外事件（过滤掉纯国际）"""
    result = []
    for e in events:
        category = e.get('分类', '')
        # 如果分类是 "国际"，过滤掉；其他所有分类保留（包括"涉外"）
        if category == '国际':
            continue
        result.append(e)
    return result


def filter_by_date_range(events, start_date, end_date):
    """按首次发现时间筛选事件"""
    result = []
    for e in events:
        first_time = e.get('首次发现时间', '')
        if not first_time:
            continue
        try:
            # 取日期部分（YYYY-MM-DD）
            date_str = first_time[:10]
            event_date = datetime.strptime(date_str, '%Y-%m-%d').date()
            if start_date <= event_date <= end_date:
                result.append(e)
        except ValueError:
            continue
    return result


def truncate_text(text, max_len=20):
    """截断文本到指定字数，超过加'...'"""
    if not text:
        return ''
    if len(text) <= max_len:
        return text
    return text[:max_len] + '...'


def get_weekday(date_obj):
    """获取星期几（中文）"""
    weekdays = ['星期一', '星期二', '星期三', '星期四', '星期五', '星期六', '星期日']
    return weekdays[date_obj.weekday()]
