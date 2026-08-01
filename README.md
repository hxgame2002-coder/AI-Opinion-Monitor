# AI-Opinion-Monitor

多平台热点聚合 → 敏感词预筛 → DeepSeek 智能分析 → 事件池沉淀，自动产出日报/周报 PDF，支持坚果云同步，实现舆情早发现早处理。AI-powered public opinion monitoring system: multi-platform hot-topic collection, sensitive-word filtering, DeepSeek risk analysis, event tracking, and auto-generated daily/weekly PDF reports.

[![Python](https://img.shields.io/badge/Python-3.9+-blue.svg)](https://www.python.org/)
[![DeepSeek](https://img.shields.io/badge/DeepSeek-API-green.svg)](https://deepseek.com/)
[![DailyHotApi](https://img.shields.io/badge/DailyHotApi-多平台-purple.svg)](https://github.com/imsyy/DailyHotApi)
[![ReportLab](https://img.shields.io/badge/ReportLab-PDF-orange.svg)](https://www.reportlab.com/)

> 基于 DeepSeek 大模型的全网热点舆情监测系统。多平台聚合采集 → 敏感词预过滤 → AI 精确分析 → 事件池沉淀，自动生成日报/周报 PDF 并同步坚果云。

这是 **V2 版本**，前作 [AI-Opinion-Audit](https://github.com/hxgame2002-coder/Al-opinion-audit) 的全面升级。

---

## 🎯 项目背景

V1 实现了「舆情审核 + 三级预警 + 飞书推送」，解决的是「是否要管、怎么管」。
V2 转向 **「早发现、早处理」的持续监测**：不仅判断事件风险，更将风险事件沉淀为**事件池**，持续追踪热度变化、自动升级风险等级，并通过日报/周报输出决策参考。

核心思路：**两级过滤** —— 先用本地敏感词库预筛（节省 80%+ AI 调用成本），再让 DeepSeek 精确判定，兼顾成本与准确率。

---

## ✨ 核心功能

| 模块 | 说明 |
|------|------|
| 📡 **多平台采集** | 17 个平台热点聚合（微博/知乎/B站/百度/头条/抖音/澎湃等），基于 DailyHotApi |
| 🔍 **敏感词预过滤** | 39 类舆情敏感词库（2400+ 词），分类加权评分，命中即触发 |
| 🤖 **AI 精确分析** | DeepSeek 判定是否收录 + 分类 + 风险等级（1-5 级）+ 摘要 |
| 🗃️ **事件池沉淀** | xlsx 存储，风险等级底色区分（红/橙/绿/灰），国际事件蓝底 |
| 🔥 **热度追踪** | 同一事件反复出现自动累计热度，风险等级随热度上调 |
| 📄 **日报/周报** | 自动生成 4-5 星高风险事件 PDF，输出到指定目录 |
| ☁️ **坚果云同步** | 事件池 xlsx 原子写入 + 占用暂存补发，防止文件锁损坏 |
| 📦 **每日归档** | 昨日事件自动归档到 `data/archive/`，按日期留存 |

---

## 🆚 V2 相比 V1 的设计变化

### ❌ 取消的设计

| V1 设计 | 取消原因 |
|---------|---------|
| 🔴🟡🟢 **三级预警**（红/黄/绿） | 升级为更细粒度的 **1-5 级风险等级**，支持热度动态上调 |
| 💬 **飞书 Webhook 推送** | 改为 **日报/周报 PDF** + 本地事件池，信息更完整、可追溯 |
| 👤 **公众人物黄色预警** | 人物名单维护成本高、易误报，移除 |
| 📅 **重要日期倒计时提醒** | 与舆情监测目标偏离，移除 |
| 🌍 **境外事件不审核** | 改为**分类过滤**（国内/涉外/国际），涉外事件仍纳入监测 |
| ⏳ **3 天去重机制** | 改为**事件池去重 + 热度累计**，不再机械跳过 |
| 🐧 **systemd 云部署** | 改为 **Windows 本地调度器**（threading + ZoneInfo），同样支持上云 |

### ➕ 新增的设计

| V2 设计 | 说明 |
|---------|------|
| 🗃️ **事件池**（xlsx + CSV 镜像） | 所有风险事件集中沉淀，风险底色可视化，国际事件蓝底 |
| 🔍 **敏感词两级过滤** | 39 类词库 + 分类加权评分 → 预筛 → AI 精确判定，节省调用成本 |
| 🔥 **热度累计与风险升级** | `持续×N` 记录出现次数，hot≥3/5 自动上调风险等级 |
| 📊 **日报/周报 PDF** | ReportLab 生成，4-5 星事件 Top20，中文宋体排版 |
| ☁️ **坚果云同步容错** | 原子写入 + 文件占用暂存补发，解决 Excel/坚果云锁文件问题 |
| 📦 **每日自动归档** | 昨日数据归档到 `data/archive/`，事件池保持当日纯净 |
| 🎛️ **配置环境变量化** | API Key 从环境变量/本地私有文件读取，安全上云 |

---

## 📊 工作流程

```
┌─────────┐   ┌──────────────┐   ┌──────────────┐   ┌─────────┐
│ 多平台    │ → │ 敏感词预过滤    │ → │ AI 精确分析    │ → │ 事件池   │
│ 热点采集   │   │ (39类加权评分)  │   │ (DeepSeek)    │   │ (xlsx)   │
└─────────┘   └──────────────┘   └──────────────┘   └────┬────┘
                                                         │
                                    ┌────────────────────┼──────────────────┐
                                    ▼                    ▼                  ▼
                               📄 日报/周报 PDF     ☁️ 坚果云同步      📦 每日归档
```

---

## 📁 项目结构

```
EventMonitor/
├── config.py            # 配置（环境变量优先，本地私有 key 兜底）
├── config_local.py      # 本机私有密钥（不提交 Git）
├── collector.py         # 多平台热点采集 + 两级过滤调度
├── analyzer.py          # DeepSeek 舆情分析（JSON 输出）
├── keyword_filter.py    # 敏感词库预过滤 + 分类加权评分
├── storage.py           # 事件池 xlsx/csv 存储 + 热度累计 + 归档
├── scheduler.py         # 定时调度器（采集 + 日报 + 周报 + 同步）
├── report_daily.py      # 日报 PDF 生成
├── report_weekly.py     # 周报 PDF 生成
├── report_utils.py      # 报表公共工具（筛选/过滤/截断）
├── 铭感词库.txt         # 39 类舆情敏感词库（2400+ 词）
├── start.bat            # Windows 一键启动
├── requirements.txt     # Python 依赖
├── .gitignore           # Git 忽略规则
└── README.md            # 项目说明
```

---

## 🚀 快速开始

### 1. 克隆仓库

```bash
git clone https://github.com/hxgame2002-coder/AI-Opinion-Monitor.git
cd AI-Opinion-Monitor
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 部署 DailyHotApi（多平台数据源）

```bash
docker run --restart always -p 6688:6688 -d imsyy/dailyhot-api:latest
```

验证：`curl http://localhost:6688/zhihu`

### 4. 配置 API Key

推荐方式（环境变量，适合上云）：

```bash
# Windows (PowerShell)
$env:DEEPSEEK_API_KEY="sk-你的DeepSeek密钥"

# Linux
export DEEPSEEK_API_KEY="sk-你的DeepSeek密钥"
```

本机兜底方式：复制 `config_local.py` 填入密钥

```bash
echo 'DEEPSEEK_API_KEY = "sk-你的DeepSeek密钥"' > config_local.py
```

### 5. 运行程序

```bash
# 一键启动（Windows）
start.bat

# 或直接运行调度器
python scheduler.py

# 立即测试一次采集
python scheduler.py --test-collect
```

### 6. 配置同步目录（可选）

编辑 `scheduler.py` 顶部的 `SYNC_DIR`，默认 `E:/舆情报告`：

```
日报/      → 日报 PDF
周报/      → 周报 PDF（周一生成）
事件池/    → 事件池 xlsx（按日期命名，当日覆盖）
```

---

## ⚙️ 配置说明

| 配置项 | 环境变量 | 默认值 | 说明 |
|--------|---------|--------|------|
| DeepSeek API Key | `DEEPSEEK_API_KEY` | 本地私有文件 | 必填 |
| 模型名 | `DEEPSEEK_MODEL` | `deepseek-chat` | DeepSeek 模型 |
| 采集间隔 | `COLLECT_INTERVAL_MINUTES` | `10` | 每 10 分钟采集一次 |
| 日报时间 | `DAILY_REPORT_HOUR` | `9` | 每天 09:00 生成日报 |

---

## 📝 维护指南

### 修改敏感词

直接编辑 `铭感词库.txt`，按分类分块，每行逗号分隔。保存后**下次采集自动生效**（热加载）。

### 查看事件池

`data/event_pool.xlsx` 为活跃事件（今日数据），风险等级底色区分：

- 🔴 5 级（淡红）· 🟠 4 级（淡橙）· 🟢 3 级（淡绿）· ⚪ 2 级（淡灰）
- 国际事件统一蓝色底

### 查看日志

```bash
logs/scheduler_YYYYMMDD.log   # 每日调度日志
```

---

## 👤 作者

**hxgame2002-coder**

- GitHub: [hxgame2002-coder](https://github.com/hxgame2002-coder)
- 前作: [Al-opinion-audit](https://github.com/hxgame2002-coder/Al-opinion-audit)

---

## 📄 许可证

本项目仅供学习交流使用，未经授权不得用于商业用途。

---

## 🙏 致谢

- [DeepSeek](https://deepseek.com/) 提供大模型 API
- [DailyHotApi](https://github.com/imsyy/DailyHotApi) 提供多平台热点数据聚合
- [ReportLab](https://www.reportlab.com/) 提供 PDF 生成能力
- [NewAPI](https://github.com/QuantumNous/new-api) 提供中转网关（部署参考）
