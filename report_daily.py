# report_daily.py
import os
from datetime import datetime, timedelta
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm, cm
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

from report_utils import load_events, filter_by_risk, filter_by_date_range, filter_domestic_only, truncate_text, get_weekday

# 注册中文字体
try:
    pdfmetrics.registerFont(TTFont('SimSun', 'C:/Windows/Fonts/simsun.ttc'))
    FONT_NAME = 'SimSun'
except:
    FONT_NAME = 'Helvetica'

# 蓝色主题颜色
PRIMARY_COLOR = colors.HexColor('#1a5fb4')   # 深蓝
SECONDARY_COLOR = colors.HexColor('#4a8bc2') # 浅蓝


def generate_daily_report(events=None, output_name=None, output_dir=None):
    """生成日报 PDF（过去24小时，4-5星事件）
    events: 可选，传入事件列表；不传则从 CSV 读取
    output_name: 可选，输出 PDF 文件名（不含路径）
    output_dir: 可选，输出目录（绝对路径）；不传则用当前工作目录
    """
    if events is None:
        events = load_events()
    if not events:
        print("⚠️ 无数据，请先运行 collector.py")
        return None

    # 计算过去 24 小时的时间范围
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=1)

    # 筛选：时间范围 + 4-5 星
    filtered = filter_by_date_range(events, start_date, end_date)
    filtered = filter_by_risk(filtered, min_risk=4)
    filtered = filter_domestic_only(filtered)

    # 最多 20 条
    filtered = filtered[:20]

    if not filtered:
        print("📭 过去24小时无4-5星事件，日报不生成")
        return None

    # 生成 PDF
    filename = output_name or f"舆情日报_{datetime.now().strftime('%Y%m%d')}.pdf"
    target_dir = output_dir or os.getcwd()
    os.makedirs(target_dir, exist_ok=True)
    filepath = os.path.join(target_dir, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=A4,
        rightMargin=15*mm,
        leftMargin=15*mm,
        topMargin=18*mm,
        bottomMargin=15*mm
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='RTitle', fontName=FONT_NAME, fontSize=20,
        alignment=1, textColor=PRIMARY_COLOR, spaceAfter=4
    ))
    styles.add(ParagraphStyle(
        name='RSubtitle', fontName=FONT_NAME, fontSize=10,
        alignment=1, textColor=SECONDARY_COLOR, spaceAfter=2
    ))
    styles.add(ParagraphStyle(
        name='RDate', fontName=FONT_NAME, fontSize=9,
        alignment=1, textColor=colors.grey, spaceAfter=10
    ))
    styles.add(ParagraphStyle(
        name='RTableHeader', fontName=FONT_NAME, fontSize=8,
        alignment=1, textColor=colors.white, bold=1
    ))
    styles.add(ParagraphStyle(
        name='RTableCell', fontName=FONT_NAME, fontSize=7,
        alignment=1, leading=10
    ))

    story = []

    # 标题
    story.append(Paragraph("舆情监测日报", styles['RTitle']))
    story.append(Spacer(1, 2*mm))
    story.append(Paragraph("AI舆情监测助手 · 昨日高风险事件概览", styles['RSubtitle']))
    story.append(Spacer(1, 2*mm))
    now = datetime.now()
    story.append(Paragraph(
        f"{now.strftime('%Y年%m月%d日 %H:%M')}  {get_weekday(now)}",
        styles['RDate']
    ))
    story.append(Spacer(1, 8*mm))

    # 表格数据
    table_data = [
        ['序号', '事件名称', '风险等级', '最新进展', '首次发现', '最新更新时间']
    ]

    for idx, e in enumerate(filtered, 1):
        risk_level = e.get('风险等级', '')
        risk_stars = '★' * int(risk_level) if risk_level.isdigit() else risk_level
        progress = truncate_text(e.get('摘要', ''), 20)
        first_time = e.get('首次发现时间', '')[:10]
        update_time = e.get('最后更新时间', '')[:16]

        table_data.append([
            str(idx),
            e.get('事件名称', ''),
            risk_stars,
            progress,
            first_time,
            update_time
        ])

    # 计算列宽（首次发现/最新更新时间列收窄，给摘要列更多空间）
    col_widths = [10*mm, 48*mm, 15*mm, 60*mm, 22*mm, 24*mm]

    # 创建表格
    table = Table(table_data, colWidths=col_widths, repeatRows=1)

    # 表格样式
    style = TableStyle([
        # 表头背景色（深蓝）
        ('BACKGROUND', (0, 0), (-1, 0), PRIMARY_COLOR),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), FONT_NAME),
        ('FONTSIZE', (0, 0), (-1, 0), 8),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('VALIGN', (0, 0), (-1, 0), 'MIDDLE'),

        # 数据行样式
        ('FONTNAME', (0, 1), (-1, -1), FONT_NAME),
        ('FONTSIZE', (0, 1), (-1, -1), 7),
        ('ALIGN', (0, 1), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 1), (-1, -1), 'MIDDLE'),

        # 边框
        ('GRID', (0, 0), (-1, -1), 0.5, colors.lightgrey),

        # 行间距
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
    ])

    # 交替行背景色
    for i in range(1, len(table_data)):
        if i % 2 == 0:
            style.add('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8f9fa'))

    table.setStyle(style)
    story.append(table)

    # 底部
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph(
        "数据来源：全网公开信息 · AI分析生成",
        styles['RDate']
    ))
    story.append(Paragraph(
        "本报告由 AI 舆情监测助手自动生成，仅供参考",
        styles['RDate']
    ))

    doc.build(story)
    print(f"✅ 日报已生成：{filepath}")
    return filepath


if __name__ == "__main__":
    generate_daily_report()
