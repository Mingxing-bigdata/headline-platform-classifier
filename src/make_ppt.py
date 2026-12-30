# -*- coding: utf-8 -*-
"""生成 10 页答辩演示文稿（浅灰底 + 深蓝卡片的数据简报风格）。
所有数字来自 outputs/指标汇总.md、outputs/分组误差审计.csv、
outputs/错例复核_20条.csv 与 outputs/盲测人工对照_结果说明.md。
"""
import os
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "12月31日汇报演示文稿.pptx")

BG = RGBColor(0xF4, 0xF6, 0xF9)
NAVY = RGBColor(0x14, 0x32, 0x5C)
BLUE = RGBColor(0x2B, 0x6C, 0xB0)
LIGHTBLUE = RGBColor(0xEA, 0xF2, 0xFB)
RED = RGBColor(0xC0, 0x39, 0x2B)
LIGHTRED = RGBColor(0xFC, 0xEA, 0xEA)
TEXT = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x64, 0x74, 0x8B)
BORDER = RGBColor(0xDC, 0xE3, 0xEC)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREEN = RGBColor(0x1E, 0x7A, 0x5A)

FONT_CN = "Microsoft YaHei"
FONT_NUM = "Arial"


def set_font(run, name=FONT_CN):
    run.font.name = name
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {})
            rPr.append(el)
        el.set("typeface", name)


def rect(slide, x, y, w, h, fill=WHITE, line=BORDER, rounded=True, line_w=0.75):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    s = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    s.shadow.inherit = False
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    if rounded:
        try:
            s.adjustments[0] = 0.06
        except Exception:
            pass
    return s


def text(slide, x, y, w, h, content, size=12, bold=False, color=TEXT,
         font=FONT_CN, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP,
         spacing=1.18, spc=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.02)
    tf.margin_top = tf.margin_bottom = Inches(0.01)
    tf.vertical_anchor = valign
    for i, line in enumerate(content.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        set_font(r, font)
        if spc is not None:
            r._r.get_or_add_rPr().set("spc", str(spc))
    return tb


def pill(slide, x, y, w, h, label, bg, fg=WHITE, size=9.5):
    rect(slide, x, y, w, h, bg, None, rounded=True)
    text(slide, x, y, w, h, label, size=size, bold=True, color=fg,
         align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)


def base_slide(prs, title, subtitle, page, footer_cols):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = BG
    rect(slide, 0, 0, 0.14, 7.5, NAVY, None, rounded=False)
    text(slide, 0.50, 0.30, 11.8, 0.48, title, size=24, bold=True, color=NAVY)
    text(slide, 0.52, 0.80, 11.8, 0.30, subtitle, size=10.5, color=MUTED)
    rect(slide, 0.50, 1.16, 12.30, 0.015, BORDER, None, rounded=False)

    fy, fh = 6.44, 0.78
    rect(slide, 0.50, fy, 12.30, fh, NAVY, None, rounded=True)
    n = len(footer_cols)
    colw = 11.70 / n
    for i, (head, body) in enumerate(footer_cols):
        cx = 0.72 + i * colw
        if i > 0:
            rect(slide, cx - 0.14, fy + 0.14, 0.012, fh - 0.28,
                 RGBColor(0x4A, 0x6B, 0x99), None, rounded=False)
        text(slide, cx, fy + 0.09, colw - 0.26, 0.22, head, size=9.5,
             bold=True, color=RGBColor(0x9E, 0xC5, 0xF0))
        text(slide, cx, fy + 0.31, colw - 0.26, 0.40, body, size=9.5,
             color=RGBColor(0xE8, 0xEF, 0xF8), spacing=1.1)
    text(slide, 12.05, 7.25, 0.75, 0.22, str(page), size=10, bold=True,
         color=MUTED, font=FONT_NUM, align=PP_ALIGN.RIGHT)
    return slide


def card(slide, x, y, w, h, head, body, accent, number, num_size=54):
    rect(slide, x, y, w, h, WHITE, BORDER, rounded=True)
    rect(slide, x, y, 0.055, h, accent, None, rounded=False)
    text(slide, x + 0.24, y + 0.14, w - 0.40, 0.86, number, size=num_size,
         bold=True, color=accent, font=FONT_NUM)
    text(slide, x + 0.24, y + 1.06, w - 0.40, 0.30, head, size=14,
         bold=True, color=NAVY)
    text(slide, x + 0.24, y + 1.42, w - 0.40, h - 1.52, body, size=11,
         color=TEXT, spacing=1.25)


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # ---------- 1 封面 ----------
    s = prs.slides.add_slide(prs.slide_layouts[6])
    f = s.background.fill
    f.solid()
    f.fore_color.rgb = BG
    rect(s, 0, 0, 0.22, 7.5, NAVY, None, rounded=False)
    rect(s, 0.85, 1.10, 1.55, 0.34, NAVY, None, rounded=True)
    text(s, 0.85, 1.10, 1.55, 0.34, "课程实践汇报", size=11, bold=True,
         color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    text(s, 0.85, 1.72, 11.6, 1.05, "同一条新闻发到不同平台，标题怎么改？",
         size=36, bold=True, color=NAVY, spacing=1.15)
    text(s, 0.88, 2.90, 11.6, 0.48,
         "公众号 / 微博 / 小红书标题平台分类与改稿建议",
         size=17, color=BLUE, bold=True)
    rect(s, 0.88, 3.62, 11.55, 0.018, BORDER, None, rounded=False)
    text(s, 0.88, 3.90, 11.0, 0.34, "《大数据与人工智能》  ·  2026 年 12 月 31 日",
         size=13, color=MUTED)
    members = [
        ("王茗馨", "P251012408", "公众号 300 条 · 脚手架 · 审核合并", NAVY),
        ("丽莎", "P251012395", "微博 300 条 · 盲测 · 合表评测", BLUE),
        ("步文萱", "P251012379", "小红书 300 条 · 分组审计", RED),
    ]
    for i, (name, sid, role, col) in enumerate(members):
        mx = 0.88 + i * 3.88
        rect(s, mx, 4.55, 3.58, 1.42, WHITE, BORDER, rounded=True)
        rect(s, mx, 4.55, 0.055, 1.42, col, None, rounded=False)
        text(s, mx + 0.24, 4.72, 3.10, 0.40, name, size=18, bold=True, color=NAVY)
        text(s, mx + 0.24, 5.14, 3.10, 0.26, "学号：" + sid, size=10, color=MUTED)
        text(s, mx + 0.24, 5.44, 3.10, 0.24, role, size=9.5, color=MUTED)
    text(s, 0.88, 6.45, 11.5, 0.30,
         "仓库：github.com/Mingxing-bigdata/headline-platform-classifier  ·  一键复现：python run_eval.py",
         size=10, color=MUTED)
    text(s, 12.05, 7.25, 0.75, 0.22, "1", size=10, bold=True,
         color=MUTED, font=FONT_NUM, align=PP_ALIGN.RIGHT)

    # ---------- 2 我们做什么 ----------
    s = base_slide(prs, "我们做什么", "输入一条标题，猜平台、指差别、给改稿方向",
                   2, [
        ("面向的岗位场景", "新媒体编辑：同一条稿子发不同平台，标题不能照搬"),
        ("面试怎么答", "先讲事实内核不变，再讲长度、话题、语气怎么调"),
        ("边界", "置信度低就转人工复核，模型不替编辑拍板"),
    ])
    steps = [
        ("01", "输入标题", "任意一条新闻标题，\n只用发布前能看到的信息", BLUE),
        ("02", "猜像哪个平台", "输出公众号 / 微博 / 小红书\n三档概率与最像平台", NAVY),
        ("03", "指出哪儿不像", "太长、没带话题、\n口气不像小红书…", RED),
        ("04", "改稿方向", "换平台时怎么缩长度、\n加话题、调语气", GREEN),
    ]
    for i, (num, head, body, col) in enumerate(steps):
        x = 0.52 + i * 3.10
        rect(s, x, 1.55, 2.86, 3.35, WHITE, BORDER, rounded=True)
        rect(s, x, 1.55, 2.86, 0.06, col, None, rounded=False)
        text(s, x + 0.22, 1.82, 1.20, 0.62, num, size=34, bold=True,
             color=col, font=FONT_NUM)
        text(s, x + 0.22, 2.60, 2.42, 0.36, head, size=15, bold=True, color=NAVY)
        text(s, x + 0.22, 3.08, 2.42, 1.45, body, size=11.5, color=TEXT, spacing=1.35)
        if i < 3:
            text(s, x + 2.88, 2.90, 0.22, 0.40, "›", size=24, bold=True,
                 color=BLUE, align=PP_ALIGN.CENTER)
    rect(s, 0.52, 5.20, 12.28, 0.96, LIGHTBLUE, BORDER, rounded=True)
    text(s, 0.76, 5.34, 11.8, 0.70,
         "诊断只算这条标题实际命中的词片段贡献，不把全模型高频词当成「这条的理由」；\n"
         "界面同时给出人工拍板免责声明，低置信度样本建议转人工。",
         size=11.5, color=NAVY, spacing=1.3)

    # ---------- 3 数据 ----------
    s = base_slide(prs, "数据", "三平台各 300 条，共 900 条有效样本",
                   3, [
        ("标签定义", "y = 标题实际发布平台，属于发布时元数据"),
        ("防泄漏", "不含点赞、阅读、转发、收藏、完播等发布后互动字段"),
        ("脱敏口径", "8 列模板，不含 url、用户 UID、作者昵称与 Cookie"),
    ])
    rect(s, 0.52, 1.45, 3.30, 4.72, NAVY, None, rounded=True)
    text(s, 0.82, 1.85, 2.70, 1.15, "900", size=76, bold=True,
         color=WHITE, font=FONT_NUM)
    text(s, 0.84, 3.05, 2.70, 0.42, "条有效标题", size=18, bold=True, color=WHITE)
    rect(s, 0.84, 3.68, 2.60, 0.015, RGBColor(0x5B, 0x82, 0xB5), None, rounded=False)
    text(s, 0.84, 3.96, 2.70, 1.75,
         "公众号 300\n微博 300\n小红书 300\n\n900 个独立 news_id，\n三平台独立采样不配对",
         size=12, color=RGBColor(0xD8, 0xE5, 0xF5), spacing=1.32)
    d = [
        ("公众号 · 300 条", "王茗馨", "全娱乐题材；日期 2025-03 至 2026-12，291 条集中在 2026 年", BLUE),
        ("微博 · 300 条", "丽莎", "娱乐 270 + 非娱乐 30；日期跨 2020 至 2026，71 条带 # 话题", GREEN),
        ("小红书 · 300 条", "步文萱", "娱乐 31 + 影视/育儿/美食等多题材；仅能确认的日期补 82 条，其余留空", RED),
    ]
    for i, (head, who, body, col) in enumerate(d):
        y = 1.45 + i * 1.62
        rect(s, 4.05, y, 8.75, 1.46, WHITE, BORDER, rounded=True)
        rect(s, 4.05, y, 0.055, 1.46, col, None, rounded=False)
        text(s, 4.32, y + 0.16, 4.20, 0.34, head, size=15, bold=True, color=NAVY)
        pill(s, 11.50, y + 0.16, 1.05, 0.30, who, col, size=10)
        text(s, 4.32, y + 0.60, 8.15, 0.72, body, size=11.5, color=TEXT, spacing=1.25)

    # ---------- 4 切分 ----------
    s = base_slide(prs, "切分", "按 news_id 分组，防同一新闻跨组泄漏",
                   4, [
        ("切分凭证", "outputs/split_manifest.json 锁死，不对着测试集改"),
        ("开发集", "5 折 GroupKFold 选模型、选阈值、出 OOF 审计"),
        ("测试集", "只跑一次，报告与答辩数字均出自这一份"),
    ])
    card(s, 0.52, 1.50, 3.95, 2.25, "开发集", "5 折 GroupKFold\n模型比较、阈值挑选、错例补足", BLUE, "720")
    card(s, 4.69, 1.50, 3.95, 2.25, "锁死测试集", "只跑一次\n阶梯对照与混淆矩阵都在这上面", NAVY, "180")
    card(s, 8.86, 1.50, 3.95, 2.25, "独立新闻数", "news_id 不配对\n公众号 / 微博 / 小红书各自采样", GREEN, "900")
    rect(s, 0.52, 4.05, 12.28, 2.10, WHITE, BORDER, rounded=True)
    text(s, 0.80, 4.24, 5.20, 0.32, "锁死测试集 180 条的构成", size=13, bold=True, color=NAVY)
    for i, (name, cnt, col) in enumerate([("公众号", 60, BLUE), ("微博", 67, GREEN), ("小红书", 53, RED)]):
        x = 0.80 + i * 3.95
        text(s, x, 4.72, 3.60, 0.45, "%s  %d 条" % (name, cnt), size=17,
             bold=True, color=col)
        rect(s, x, 5.30, 3.55, 0.18, BG, None, rounded=True)
        rect(s, x, 5.30, 3.55 * cnt / 70.0, 0.18, col, None, rounded=True)
    text(s, 0.80, 5.65, 11.7, 0.35,
         "切分在合表 900 条上完成；分组口径保证同一 news_id 只落在开发或测试其中一侧。",
         size=10.5, color=MUTED)

    # ---------- 5 三档对照 ----------
    s = base_slide(prs, "三档阶梯对照", "同一锁死测试集上的 Macro-F1",
                   5, [
        ("最笨基线", "全猜多数类，用来兜底"),
        ("上下文档", "只看长度、标点、话题、emoji 等 24 项格式特征"),
        ("最终选择", "仅标题文本 char 2-4 gram TF-IDF + 逻辑回归"),
    ])
    tiers = [
        ("最笨基线", "全猜多数类", 0.1516, MUTED, False),
        ("仅格式上下文", "长度 / 标点 / 话题 / emoji", 0.8077, BLUE, False),
        ("格式 + 文本", "24 项格式 + char 2-4 gram", 0.8869, BLUE, False),
        ("仅标题文本（最终方案）", "char 2-4 gram TF-IDF + LR", 0.9115, NAVY, True),
    ]
    for i, (name, feat, val, col, is_final) in enumerate(tiers):
        y = 1.48 + i * 1.18
        rect(s, 0.52, y, 12.28, 1.02, LIGHTBLUE if is_final else WHITE,
             col if is_final else BORDER, rounded=True, line_w=1.2 if is_final else 0.75)
        rect(s, 0.52, y, 0.055, 1.02, col, None, rounded=False)
        text(s, 0.82, y + 0.12, 3.55, 0.34, name, size=14,
             bold=True, color=NAVY if is_final else TEXT)
        text(s, 0.82, y + 0.52, 4.10, 0.30, feat, size=10, color=MUTED)
        rect(s, 5.10, y + 0.32, 5.55, 0.36, BG, None, rounded=True)
        rect(s, 5.10, y + 0.32, 5.55 * val, 0.36, col, None, rounded=True)
        text(s, 10.90, y + 0.13, 1.65, 0.70, "%.4f" % val, size=25, bold=True,
             color=col, font=FONT_NUM, align=PP_ALIGN.RIGHT, valign=MSO_ANCHOR.MIDDLE)
    text(s, 0.55, 6.16, 12.20, 0.24,
         "开发集 5 折：仅文本 0.8886 ± 0.0250。格式特征单独用已经不差，但加进来反而把测试 Macro-F1 从 0.9115 拉到 0.8869。",
         size=9.5, color=MUTED)

    # ---------- 6 最终方案 ----------
    s = base_slide(prs, "最终方案", "混淆矩阵、各类 P / R / F1 与人工分流阈值",
                   6, [
        ("阈值 τ = 0.43", "错判代价 = 3 × 人工复核代价，只在开发集 OOF 上挑"),
        ("自动判定", "176 条，准确率 91.5%"),
        ("转人工复核", "4 条低置信度样本，不硬判"),
    ])
    text(s, 0.55, 1.42, 5.55, 0.32, "锁死测试集混淆矩阵（真实 \\ 预测）",
         size=13, bold=True, color=NAVY)
    labels = ["公众号", "微博", "小红书"]
    matrix = [[55, 4, 1], [4, 61, 2], [5, 0, 48]]
    cx, cy = 0.55, 1.85
    text(s, cx, cy, 1.25, 0.62, "真实 \\ 预测", size=10, bold=True,
         color=MUTED, valign=MSO_ANCHOR.MIDDLE)
    for j, lb in enumerate(labels):
        text(s, cx + 1.30 + j * 1.42, cy, 1.32, 0.62, lb, size=11, bold=True,
             color=NAVY, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    for i, lb in enumerate(labels):
        ry = cy + 0.62 + i * 0.78
        text(s, cx, ry, 1.25, 0.68, lb, size=11, bold=True, color=NAVY,
             valign=MSO_ANCHOR.MIDDLE)
        for j, val in enumerate(matrix[i]):
            is_diag = (i == j)
            rect(s, cx + 1.30 + j * 1.42, ry, 1.30, 0.68,
                 NAVY if is_diag else WHITE, None if is_diag else BORDER, rounded=True)
            text(s, cx + 1.30 + j * 1.42, ry, 1.30, 0.68, str(val),
                 size=20, bold=True, color=WHITE if is_diag else TEXT,
                 font=FONT_NUM, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE)
    rect(s, 0.55, 4.78, 5.65, 1.38, LIGHTBLUE, BORDER, rounded=True)
    text(s, 0.78, 4.92, 5.20, 0.28, "阈值与人工分流", size=12, bold=True, color=NAVY)
    text(s, 0.78, 5.26, 5.20, 0.80,
         "τ = 0.43：自动判 176 条，准确率 0.915\n"
         "低置信度 4 条转人工；开发集自动覆盖率 0.950",
         size=11, color=TEXT, spacing=1.3)

    text(s, 6.55, 1.42, 6.25, 0.32, "各类精确率 / 召回率 / F1（含分子分母）",
         size=13, bold=True, color=NAVY)
    metrics = [
        ("公众号", "0.8594", "0.9167", "0.8871", "55/64", "55/60", BLUE),
        ("微博", "0.9385", "0.9104", "0.9242", "61/65", "61/67", GREEN),
        ("小红书", "0.9412", "0.9057", "0.9231", "48/51", "48/53", RED),
    ]
    for i, (name, p, r, f1, pfrac, rfrac, col) in enumerate(metrics):
        y = 1.85 + i * 1.44
        rect(s, 6.55, y, 6.25, 1.28, WHITE, BORDER, rounded=True)
        rect(s, 6.55, y, 0.055, 1.28, col, None, rounded=False)
        text(s, 6.80, y + 0.14, 1.55, 0.32, name, size=14, bold=True, color=NAVY)
        text(s, 8.30, y + 0.12, 4.25, 0.34, "F1  %s" % f1, size=16, bold=True,
             color=col, font=FONT_NUM, align=PP_ALIGN.RIGHT)
        text(s, 6.80, y + 0.62, 5.75, 0.52,
             "P %s (%s)    R %s (%s)" % (p, pfrac, r, rfrac),
             size=10.5, color=MUTED, font=FONT_NUM)

    # ---------- 7 分组审计 ----------
    s = base_slide(prs, "分组审计", "看 outputs/分组误差审计.csv：哪一类最容易判错",
                   7, [
        ("数据来源", "开发集 5 折 OOF，按 news_id 分组统计"),
        ("最弱子群", "长标题 >25 字，54 条，Macro-F1 仅 0.6296"),
        ("使用方式", "样本 <15 的题材只作参考，不下结论"),
    ])
    rect(s, 0.52, 1.48, 3.45, 4.70, NAVY, None, rounded=True)
    text(s, 0.80, 1.80, 2.90, 0.30, "长标题 >25 字", size=13,
         bold=True, color=RGBColor(0x9E, 0xC5, 0xF0))
    text(s, 0.80, 2.22, 2.90, 1.10, "0.63", size=68, bold=True,
         color=WHITE, font=FONT_NUM)
    text(s, 0.80, 3.38, 2.90, 0.34, "Macro-F1，所有长度档最差", size=11.5,
         color=WHITE)
    rect(s, 0.80, 3.90, 2.85, 0.015, RGBColor(0x5B, 0x82, 0xB5), None, rounded=False)
    text(s, 0.80, 4.18, 2.90, 1.70,
         "短标题 ≤15 字：0.9235\n中标题 16–25 字：0.8625\n长标题 >25 字：0.6296\n\n"
         "标题越长，平台特征越容易被冲淡。",
         size=11, color=RGBColor(0xD8, 0xE5, 0xF5), spacing=1.32)
    findings = [
        ("娱乐类漏报偏高", "娱乐 128 条：漏报 0.2205，误报 0.0534，漏报是误报的 4 倍多；长娱乐句常被判成微博或小红书。", RED),
        ("长度档差距明显", "长标题 >25 字只有 0.6296，比短标题低近 0.30；长标题往往把多个信息点堆在一起，跨平台写法反而接近。", BLUE),
        ("话题标记影响大", "不带话题的 168 条 Macro-F1 0.9059；带话题仅 12 条，样本太小，只记现象不下结论。", GREEN),
        ("小类样本不足", "教育、体育、职场等题材样本都 <15 条，波动大，已在审计表里逐行标出「仅作参考」。", MUTED),
    ]
    for i, (head, body, col) in enumerate(findings):
        y = 1.48 + i * 1.20
        rect(s, 4.20, y, 8.60, 1.06, WHITE, BORDER, rounded=True)
        rect(s, 4.20, y, 0.055, 1.06, col, None, rounded=False)
        text(s, 4.46, y + 0.12, 8.10, 0.28, head, size=12.5, bold=True, color=NAVY)
        text(s, 4.46, y + 0.46, 8.10, 0.52, body, size=10.5, color=TEXT, spacing=1.2)

    # ---------- 8 人工盲测 ----------
    s = base_slide(prs, "人工盲测", "看完模型建议，准确率还是 45%",
                   8, [
        ("盲测设置", "B01–B20 匿名标题分 4 批，先独立判，再看建议重判"),
        ("凭证", "带时间戳原始记录 + 21:04 截屏，见 outputs/evidence/"),
        ("结论", "建议要当参考，不是标准答案；盲信会掉分，纠偏会提分"),
    ])
    rect(s, 0.52, 1.48, 6.35, 1.95, WHITE, BORDER, rounded=True)
    text(s, 0.82, 1.66, 5.80, 0.28, "同一批 20 条：纯人工 → 看建议后重判",
         size=12, bold=True, color=NAVY)
    text(s, 0.82, 2.05, 5.80, 0.88, "45% → 45%", size=46, bold=True,
         color=NAVY, font=FONT_NUM)
    text(s, 0.82, 3.02, 5.80, 0.26, "9 / 20  →  9 / 20，建议没有整体拉高人工准确率",
         size=10.5, color=MUTED)
    rect(s, 7.08, 1.48, 5.72, 1.95, LIGHTBLUE, BORDER, rounded=True)
    text(s, 7.36, 1.66, 5.20, 0.28, "对比：分类器在这 20 条上", size=12,
         bold=True, color=NAVY)
    text(s, 7.36, 2.05, 3.00, 0.88, "90%", size=46, bold=True,
         color=BLUE, font=FONT_NUM)
    text(s, 10.10, 2.20, 2.45, 0.62, "18 / 20\n平均 14.1 秒/条", size=11.5,
         color=NAVY, spacing=1.25)
    text(s, 7.36, 3.02, 5.20, 0.26, "整组 283 秒（4 分 43 秒），按批次均分计时",
         size=10, color=MUTED)
    rect(s, 0.52, 3.68, 6.35, 2.48, LIGHTRED, BORDER, rounded=True)
    pill(s, 0.78, 3.90, 1.55, 0.34, "B04 盲信改错", RED, size=10)
    text(s, 0.78, 4.38, 5.80, 1.60,
         "真实平台：公众号\n原答：公众号（对）\n看到模型建议「小红书 0.58」后改成小红书（错）\n"
         "→ 把低置信度建议当成标准答案，反而丢分。",
         size=11, color=TEXT, spacing=1.3)
    rect(s, 7.08, 3.68, 5.72, 2.48, LIGHTBLUE, BORDER, rounded=True)
    pill(s, 7.34, 3.90, 1.55, 0.34, "B06 纠偏改对", BLUE, size=10)
    text(s, 7.34, 4.38, 5.20, 1.60,
         "真实平台：公众号\n原答：微博（错）\n看到模型建议「公众号 0.63」后改成公众号（对）\n"
         "→ 模型建议用来复核自己拿不准的题才有用。",
         size=11, color=TEXT, spacing=1.3)

    # ---------- 9 错例和边界 ----------
    s = base_slide(prs, "错例和边界", "20 条错例归纳为 4 类原因，外加没采到的变量",
                   9, [
        ("错例构成", "锁死测试集误判 16 条 + 开发集 OOF 补足 4 条，来源已区分"),
        ("复核依据", "outputs/错例复核_20条.csv 逐条写明错因与结论"),
        ("模型边界", "只用发布前标题，采不到的信息不假装知道"),
    ])
    causes = [
        ("10 条", "长短与标点错位", "公众号标题短促像微博快讯；微博写成含时间地点的正式完整句", BLUE),
        ("7 条", "口语与 emoji 缺失", "小红书用书面句、盘点体、连载编排像公众号；公众号感悟短句像小红书", NAVY),
        ("2 条", "微博口语/短资讯像小红书", "「期待住了！」这类聊天口气，或短资讯句被归到小红书短句", GREEN),
        ("1 条", "非娱乐小类样本少", "教育、体育等题材在训练集里很少，模型证据不足、置信度偏低", RED),
    ]
    for i, (cnt, head, body, col) in enumerate(causes):
        y = 1.46 + i * 1.20
        rect(s, 0.52, y, 7.62, 1.06, WHITE, BORDER, rounded=True)
        rect(s, 0.52, y, 0.055, 1.06, col, None, rounded=False)
        text(s, 0.78, y + 0.18, 1.30, 0.62, cnt, size=24, bold=True,
             color=col, font=FONT_NUM, valign=MSO_ANCHOR.MIDDLE)
        text(s, 2.10, y + 0.12, 5.80, 0.28, head, size=12.5, bold=True, color=NAVY)
        text(s, 2.10, y + 0.46, 5.80, 0.52, body, size=10.5, color=TEXT, spacing=1.18)
    rect(s, 8.36, 1.46, 4.44, 4.66, NAVY, None, rounded=True)
    text(s, 8.64, 1.70, 3.90, 0.34, "没采到的变量", size=16, bold=True, color=WHITE)
    text(s, 8.64, 2.12, 3.90, 0.26, "这些会影响真实判断，但不进模型", size=10,
         color=RGBColor(0x9E, 0xC5, 0xF0))
    text(s, 8.64, 2.62, 3.90, 3.20,
         "· 封面图与配图风格\n"
         "· 账号体量与认证状态\n"
         "· 发布时段与排版样式\n"
         "· 正文结构、话题页位置\n"
         "· 评论区语气与互动表现\n"
         "· 是否带外链、定位、@\n\n"
         "所以同类标题出现分歧时，\n"
         "工具给方向，编辑来拍板。",
         size=11.5, color=RGBColor(0xE8, 0xEF, 0xF8), spacing=1.42)

    # ---------- 10 协作留痕 ----------
    s = base_slide(prs, "协作留痕", "5 个 PR、对应 Issue 与三人分工",
                   10, [
        ("仓库", "Mingxing-bigdata/headline-platform-classifier（公开）"),
        ("互审", "丽莎审 #5 / #11，王茗馨审 #7 / #11，均为实质意见"),
        ("复现", "python run_eval.py；盲测对比 --blind-compare"),
    ])
    people = [
        ("王茗馨", "Mingxing-bigdata", BLUE,
         "Issue #1 → PR #5：公众号 300 条 + 采集清洗日志\n"
         "项目脚手架、8 列模板、协作规范\n"
         "审核并合并 #5 / #7 / #9 / #12\n"
         "PPT 第 1–6、10 页"),
        ("丽莎", "wuli-01", GREEN,
         "Issue #6 → PR #7：微博 300 条 + 修订采集日志\n"
         "PR #9：20 条人工盲测、打分与时间戳凭证\n"
         "PR #12：900 条合表评测、卡片与改稿清单\n"
         "互审 PR #5 / #11"),
        ("步文萱", "Sissi547", RED,
         "Issue #10 → PR #11：小红书 300 条真实采集\n"
         "脱敏 8 列 CSV，news_id 改 XHS0001–XHS0300\n"
         "分组误差审计与 20 条错例复核\n"
         "PPT 第 7–9 页"),
    ]
    for i, (name, gh, col, body) in enumerate(people):
        x = 0.52 + i * 4.14
        rect(s, x, 1.48, 3.95, 3.72, WHITE, BORDER, rounded=True)
        rect(s, x, 1.48, 3.95, 0.06, col, None, rounded=False)
        text(s, x + 0.24, 1.72, 3.45, 0.36, name, size=17, bold=True, color=NAVY)
        text(s, x + 0.24, 2.12, 3.45, 0.24, gh, size=10, color=MUTED, font=FONT_NUM)
        rect(s, x + 0.24, 2.48, 3.45, 0.015, BORDER, None, rounded=False)
        text(s, x + 0.24, 2.66, 3.45, 2.34, body, size=10.5,
             color=TEXT, spacing=1.30)
    rect(s, 0.52, 5.42, 12.28, 0.80, LIGHTBLUE, BORDER, rounded=True)
    text(s, 0.78, 5.56, 11.80, 0.56,
         "Issue：#1 数据 · #2 建模 · #3 审计 · #4 修订 · #6 微博 · #10 小红书    |    "
         "PR：#5 · #7 · #9 · #11 · #12\n"
         "已合并 #5 / #7 / #9 / #12；#11 待删含 xsec_token 的原始 xlsx 后合入终版。",
         size=10.5, color=NAVY, spacing=1.3)

    prs.save(OUT)
    print("saved:", OUT, "slides:", len(prs.slides))


if __name__ == "__main__":
    build()
