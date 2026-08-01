# analyzer.py
import json
from openai import OpenAI
import config

client = OpenAI(
    api_key=config.DEEPSEEK_API_KEY,
    base_url="https://api.deepseek.com"
)

def analyze_news(title, content="", hit_words=None, hit_categories=None, suggested_risk=None, hot_count=1):
    """调用 DeepSeek 分析舆情

    title: 热搜标题
    hit_words: 预过滤命中的敏感词列表（来自 keyword_filter）
    hit_categories: 命中的舆情分类列表（来自 keyword_filter，如 ["事故灾害", "食品安全"]）
    suggested_risk: 预过滤给出的建议风险等级 1-5
    hot_count: 该事件累计被采集命中的次数（反复出现 = 热度上涨）
    """
    hit_info = ""
    if hit_words:
        hit_info = f"\n敏感词命中：{', '.join(hit_words[:8])}（共 {len(hit_words)} 个）"
    cat_info = ""
    if hit_categories:
        cat_info = f"\n命中舆情分类：{', '.join(hit_categories)}"
    risk_hint = ""
    if suggested_risk:
        risk_hint = f"\n系统建议风险等级：{suggested_risk}（基于命中词数 {len(hit_words) if hit_words else 0} + 反复命中次数 {hot_count}）"

    prompt = f"""
你是一名互联网舆情分析员。

你的任务：
根据输入信息判断该事件是否值得进入舆情事件池。

收录标准（满足任意一条即可）：
1. 自然灾害：地震、洪水、台风等
2. 公共安全事故：爆炸、火灾、坍塌等
3. 社会民生事件：食品安全、医疗纠纷、欠薪等
4. 社会议题：男女对立、教育公平、房价、网络暴力等
5. 违法犯罪：任何违法行为
6. 网络生态：AI诈骗、数据泄露、网络谣言等
7. 未成年人相关事件
8. 动物相关事件
9. 涉外事件（涉及中国利益）
10. 互联网平台重大故障

过滤规则（不进入）：
- 纯娱乐消费新闻：明星恋情、新电影、新歌、普通综艺等
- 纯正面宣传

输入信息：
标题：{title}
描述：{content}{hit_info}{cat_info}{risk_hint}

必须严格输出 JSON，格式如下：
{{
    "keep": true/false,
    "event": "事件名称",
    "category": "社会民生/企业风险/违法犯罪/公共安全/教育/医疗/娱乐/国际/其他",
    "risk_level": 1-5,
    "summary": "100字以内摘要",
    "reason": "判断理由"
}}

风险等级说明：
1-关注级 | 2-重要级 | 3-警示级 | 4-严重级 | 5-紧急级

注意：若系统建议风险等级较高（反复命中+多次命中），请在合理范围内上调 risk_level。
"""

    try:
        response = client.chat.completions.create(
            model=config.DEEPSEEK_MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        content = response.choices[0].message.content
        # 兼容可能被包裹在 ```json ... ``` 里的返回
        content = content.strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        return json.loads(content)
    except json.JSONDecodeError as e:
        print(f"❌ AI 返回无法解析的 JSON：{e}\n原始内容：{content[:200]}")
        return {"error": f"JSON解析失败: {e}", "keep": False}
    except Exception as e:
        return {"error": str(e), "keep": False}


if __name__ == "__main__":
    from keyword_filter import kfilter
    # 测试多条新闻
    test_news = [
        "某高校食堂被曝食品安全问题，学生家长大量投诉",
        "四川甘孜发生6.8级地震，已致多人受伤",
        "某明星发布新歌，粉丝狂欢",
        "某工厂发生爆炸，现场浓烟滚滚"
    ]

    for news in test_news:
        print(f"\n📌 测试新闻：{news}")
        print("-" * 50)
        ok, hits, n, score, cats = kfilter.match(news)
        if not ok:
            print("⏭️ 预过滤未命中敏感词，跳过 AI")
            continue
        risk = kfilter.suggest_risk(score, n, hot_count=1)
        print(f"✅ 预过滤命中 {n} 词（得分 {score}），分类 {cats}，建议风险 {risk}")
        result = analyze_news(news, hit_words=hits, hit_categories=cats, suggested_risk=risk, hot_count=1)
        print(json.dumps(result, ensure_ascii=False, indent=2))