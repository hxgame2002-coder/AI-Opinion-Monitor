# keyword_filter.py
"""
敏感词库预过滤 + 分类加权评分

逻辑：
1. 加载 铭感词库.txt（按「# 分类」分块，每块一行行逗号分隔）
2. 每个分类有独立权重（高/中/低），命中后按权重累加得分
3. title 得分 >= 触发阈值 → 通过预过滤，进 AI（附带命中的分类和风险提示）
4. 低权重分类（网络传播、图片视频、舆论情绪等）不单独触发，避免通用词误报
5. 命中多个词 / 反复命中（通过 hot_count 累加）→ 风险等级上调
"""
import os
import re
from typing import Tuple, List, Set, Dict

WORD_FILE = os.path.join(os.path.dirname(__file__), "铭感词库.txt")

# 分类编号 → 类别名（用于给 AI 提示）
CATEGORY_MAP = {
    1: "突发事件", 2: "事故灾害", 3: "社会冲突", 4: "维权投诉",
    5: "企业经济", 6: "教育", 7: "医疗", 8: "食品安全",
    9: "公共治理", 10: "网络传播", 11: "舆论情绪", 12: "网络爆料",
    13: "官方舆情升级", 14: "图片视频", 15: "网络异常传播",
    16: "社会法制", 17: "自然灾害细化", 18: "人身伤害",
    19: "网络舆论", 20: "企业负面", 21: "教育医疗", 22: "交通安全",
    23: "群体事件", 24: "民族宗教", 25: "国际舆情",
    26: "数据安全与网络故障", 27: "反腐与公职人员作风",
    28: "环境与生态污染", 29: "消费与产品质量",
    30: "公共卫生与疫情", 31: "房地产与烂尾", 32: "金融投资风险",
    33: "娱乐艺人负面", 34: "黑恶势力与治安", 35: "民生服务保障",
    36: "未成年人保护", 37: "企业内部管理纠纷",
    38: "公序良俗与性别议题", 39: "危险品与生化安全",
}

# 分类权重：高权重(2) = 明确的事件实体词，命中 1 个即可触发
# 中权重(1.5) = 较明确的事件指向，命中 1 个即可触发
# 低权重(<1.0) = 通用/流程/情绪/媒体词，**永远不能单独触发**
#   仅在有核心词命中时作为得分加成，让 AI 判断更准
CATEGORY_WEIGHT = {
    1: 0.4,   # 突发事件触发词（"最新/进展/回应"等流程通用词）
    2: 2.0,   # 事故灾害
    3: 2.0,   # 社会冲突
    4: 2.0,   # 维权投诉
    5: 1.5,   # 企业经济
    6: 1.5,   # 教育
    7: 1.5,   # 医疗
    8: 2.0,   # 食品安全
    9: 0.4,   # 公共治理（"官方/部门/处理"等流程通用词）
    10: 0.4,  # 网络传播（"热搜/爆了"等传播词）
    11: 0.4,  # 舆论情绪（"愤怒/质疑"等情绪词）
    12: 0.4,  # 网络爆料（"爆料/投稿"等）
    13: 0.4,  # 官方舆情升级（"通报/约谈"等）
    14: 0.4,  # 图片视频（"视频/截图"等媒体词）
    15: 0.4,  # 网络异常传播（"删帖/封号"等）
    16: 2.0,  # 社会法制
    17: 2.0,  # 自然灾害细化
    18: 2.0,  # 人身伤害
    19: 0.4,  # 网络舆论（"热议/发酵"等舆论词）
    20: 2.0,  # 企业负面
    21: 2.0,  # 教育医疗
    22: 2.0,  # 交通安全
    23: 2.0,  # 群体事件
    24: 1.5,  # 民族宗教
    25: 1.5,  # 国际舆情
    26: 2.0,  # 数据安全与网络故障
    27: 2.0,  # 反腐与公职人员作风
    28: 2.0,  # 环境与生态污染
    29: 1.5,  # 消费与产品质量
    30: 2.0,  # 公共卫生与疫情
    31: 2.0,  # 房地产与烂尾
    32: 1.5,  # 金融投资风险
    33: 1.5,  # 娱乐艺人负面
    34: 2.0,  # 黑恶势力与治安
    35: 1.5,  # 民生服务保障
    36: 2.0,  # 未成年人保护
    37: 1.5,  # 企业内部管理纠纷
    38: 2.0,  # 公序良俗与性别议题
    39: 2.0,  # 危险品与生化安全
}

# 核心词阈值：权重 >= CORE_THRESHOLD 才算"核心词"，可独立触发
CORE_THRESHOLD = 1.5
# 总得分阈值：得分 >= 才进入 AI
TRIGGER_THRESHOLD = 2.0


class KeywordFilter:
    def __init__(self, filepath=WORD_FILE):
        self.words: List[str] = []
        self.word_set: Set[str] = set()
        # word -> (分类编号, 权重)
        self.word_info: Dict[str, tuple] = {}
        self._load(filepath)

    def _load(self, filepath: str):
        """词库格式：以 # 开头的行是分类注释，其余行是逗号分隔的词"""
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"敏感词库不存在：{filepath}")
        current_cat = None
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith("# "):
                    # 解析分类编号
                    m = re.match(r"#\s*(\d+)", line)
                    if m:
                        current_cat = int(m.group(1))
                    continue
                weight = CATEGORY_WEIGHT.get(current_cat, 1.0)
                for w in re.split(r"[，,、\s]+", line):
                    w = w.strip()
                    if w and w not in self.word_set:
                        self.words.append(w)
                        self.word_set.add(w)
                        self.word_info[w] = (current_cat, weight)
        # 长词优先匹配（避免短词覆盖长词）
        self.words.sort(key=len, reverse=True)

    def match(self, title: str):
        """返回 (是否通过预过滤, 命中的词列表, 命中词数, 总得分, 命中分类列表)

        触发条件（需同时满足）：
        1. 至少命中 1 个核心词（权重 >= CORE_THRESHOLD，即明确的事件实体词）
        2. 总得分 >= TRIGGER_THRESHOLD
        纯通用词（"最新/回应/视频/热搜"等）即使堆很多也不能单独触发
        """
        if not title:
            return False, [], 0, 0.0, []
        hits = []
        hit_cats = []
        seen_cats = set()
        total_score = 0.0
        has_core = False
        for w in self.words:
            if w in title:
                hits.append(w)
                cat, weight = self.word_info.get(w, (None, 0.0))
                if cat is not None and cat not in seen_cats:
                    seen_cats.add(cat)
                    hit_cats.append(CATEGORY_MAP.get(cat, f"分类{cat}"))
                total_score += weight
                if weight >= CORE_THRESHOLD:
                    has_core = True
        passed = has_core and total_score >= TRIGGER_THRESHOLD
        return passed, hits, len(hits), round(total_score, 2), hit_cats

    def suggest_risk(self, total_score: float, hit_count: int, hot_count: int = 1) -> int:
        """根据得分 + 命中词数 + 反复命中次数，给出建议风险等级 1-5

        total_score: 命中词加权总分（含通用词加成）
        hit_count: 命中词数
        hot_count: 该事件累计被采集命中的次数（反复出现 = 热度上涨）
        """
        base = 2  # 默认重要级
        if total_score >= 6:
            base = 5
        elif total_score >= 4.5:
            base = 4
        elif total_score >= 2:
            base = 3

        # 热度加成：反复命中 +1（最多 +2）
        if hot_count >= 5:
            base = min(5, base + 2)
        elif hot_count >= 3:
            base = min(5, base + 1)

        return base


kfilter = KeywordFilter()


if __name__ == "__main__":
    tests = [
        "四川甘孜发生6.8级地震，已致多人受伤",
        "某明星发布新歌，粉丝狂欢",
        "某高校食堂被曝食品安全问题，学生家长大量投诉维权",
        "今日最新进展：官方回应关切",            # 纯通用词，应被拦截
        "突发！某工厂发生爆炸，现场曝光",        # 高权重"爆炸"触发
        "某综艺播出",
        "视频：某地火灾现场画面",                # 视频(0.5)+火灾(2.0)=2.5 触发
        "某电影上映票房创新高",                  # 纯娱乐，应跳过
    ]
    for t in tests:
        ok, hits, n, score, cats = kfilter.match(t)
        risk = kfilter.suggest_risk(score, n, hot_count=1)
        print(f"[{'命中' if ok else '跳过'}] {t}")
        print(f"     命中={n} 得分={score} 分类={cats} 建议风险={risk}")
        print()
