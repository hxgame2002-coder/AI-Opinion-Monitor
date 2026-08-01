# collector.py
import requests
from datetime import datetime
from analyzer import analyze_news
from storage import save_event, _read_all_rows
from keyword_filter import kfilter

# DailyHotApi 服务地址
DAILYHOT_API = "http://localhost:6688"

# 平台清单
SOURCES = [
    ("zhihu", "知乎热榜"),
    ("weibo", "微博热搜"),
    ("bilibili", "B站热门"),
    ("baidu", "百度热搜"),
    ("tieba", "百度贴吧"),
    ("toutiao", "今日头条"),
    ("qq-news", "腾讯新闻"),
    ("kuaishou", "快手"),
    ("douyin", "抖音"),
    ("thepaper", "澎湃新闻"),
    ("sina-news", "新浪新闻"),
    ("huxiu", "虎嗅"),
    ("ithome", "IT之家"),
    ("36kr", "36氪"),
    ("netease-news", "网易新闻"),
    ("hupu", "虎扑"),
    ("sspai", "少数派"),
]


def fetch_platform(platform_key, platform_name, limit=10):
    """从 DailyHotApi 拉取一个平台的热点数据"""
    try:
        url = f"{DAILYHOT_API}/{platform_key}"
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("code") == 200:
                items = data.get("data", [])
                results = []
                for item in items[:limit]:
                    results.append({
                        "title": item.get("title", ""),
                        "url": item.get("url", ""),
                        "hot": str(item.get("hot", "")),
                        "source": platform_name,
                        "time": datetime.now().isoformat(),
                    })
                return results
        return []
    except Exception as e:
        print(f"❌ {platform_name} 采集失败: {e}")
        return []


def _get_existing_hot_counts():
    """从事件池读取已存在事件的 hot_count（状态列：持续×N）"""
    counts = {}
    for row in _read_all_rows():
        if len(row) < 8 or not row[1]:
            continue
        name = row[1]
        status = str(row[7]) if row[7] else "持续"
        hot = 1
        if "×" in status:
            try:
                hot = int(status.split("×")[-1])
            except ValueError:
                hot = 1
        counts[name] = hot
    return counts


def run_collector():
    print("📡 开始采集舆情数据...")
    print("-" * 50)

    all_news = []
    total = 0

    for key, name in SOURCES:
        print(f"📌 正在采集 {name}...")
        items = fetch_platform(key, name, limit=10)
        total += len(items)
        all_news.extend(items)
        print(f"✅ {name} 采集完成，共 {len(items)} 条")

    print(f"\n📊 本次共采集 {total} 条新闻")
    print("-" * 50)

    # 预过滤统计
    skipped_by_filter = 0
    ai_called = 0
    saved_new = 0
    updated = 0
    ai_rejected = 0

    # 读取已存在事件的 hot_count（用于风险升级）
    existing_hot = _get_existing_hot_counts()

    for news in all_news:
        title = news["title"]
        if not title:
            continue

        # === 第一关：敏感词预过滤 ===
        passed, hits, hit_count, score, cats = kfilter.match(title)
        if not passed:
            skipped_by_filter += 1
            continue

        # === 第二关：调用 AI 分析（带命中信息） ===
        hot_count = existing_hot.get(title, 1)
        # 如果是已存在事件，hot_count + 1 表示"本次又出现了"
        if title in existing_hot:
            hot_count = existing_hot[title] + 1

        suggested_risk = kfilter.suggest_risk(score, hit_count, hot_count)
        print(f"\n📌 分析：{title[:30]}... 命中{hit_count}词 得分{score} 建议风险{suggested_risk}")

        result = analyze_news(
            title,
            hit_words=hits,
            hit_categories=cats,
            suggested_risk=suggested_risk,
            hot_count=hot_count,
        )
        ai_called += 1

        if result.get("keep"):
            ret = save_event(result, source=news["source"], url=news["url"])
            if ret == "new":
                saved_new += 1
            elif ret == "updated":
                updated += 1
                # 更新本地 hot_count（同一次采集中可能再次出现）
                existing_hot[title] = hot_count
        else:
            ai_rejected += 1
            print(f"⏭️ AI 判定不收录：{title[:30]}...")

    # === 采集总结 ===
    print("\n" + "=" * 50)
    print(f"📊 采集总结")
    print(f"  采集总数：     {total}")
    print(f"  预过滤拦截：   {skipped_by_filter}（省 {skipped_by_filter} 次 AI 调用）")
    print(f"  AI 调用次数：   {ai_called}")
    print(f"  AI 拒绝：       {ai_rejected}")
    print(f"  新建事件：      {saved_new}")
    print(f"  热度更新：      {updated}")
    print("=" * 50)


if __name__ == "__main__":
    run_collector()
