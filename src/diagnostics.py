"""「像哪个平台、哪儿不像」诊断与改稿方向提示。

诚实边界：
- 概率来自已训练的分类器；风格提示来自训练集中各平台发布前特征的分布统计
  （字数四分位、话题/emoji 比例、口语词与悬念词均值）及模型系数中的高权片段。
- 这些提示描述的是「与历史写法的偏离」，不是因果规律，也不保证改完涨点击；
  最终标题由编辑人工拍板。
"""

import numpy as np
import pandas as pd

from features import structural_features
from model import PLATFORMS

PLATFORM_LABEL = {"公众号": "公众号（偏完整叙述、留悬念）",
                  "微博": "微博（偏短、带 #话题#、信息直给）",
                  "小红书": "小红书（偏口语、emoji、第一人称）"}


def _fmt(x: float) -> str:
    return f"{x:.0f}" if abs(x - round(x)) < 0.05 else f"{x:.1f}"


def style_gaps(feats: dict, platform: str, stats: dict) -> list[str]:
    """列出这条标题与该平台训练分布的明显偏离（发布前特征，零泄漏）。"""
    st = stats.get(platform, {})
    if not st:
        return []
    gaps = []
    n = feats["char_len"]
    q25, q75 = st["char_len_q25"], st["char_len_q75"]
    if n > q75:
        gaps.append(f"太长了：{n} 字，{platform} 样本上四分位是 {_fmt(q75)} 字")
    elif n < q25:
        gaps.append(f"偏短：{n} 字，{platform} 样本下四分位是 {_fmt(q25)} 字")

    hr = st["hashtag_rate"]
    if hr >= 0.5 and not feats["has_hashtag"]:
        gaps.append(f"没带 #话题#（{platform} 训练集 {hr * 100:.0f}% 带话题）")
    elif hr <= 0.1 and feats["has_hashtag"]:
        gaps.append(f"带了 #话题#，{platform} 训练集仅 {hr * 100:.0f}% 这么写")

    er = st["emoji_rate"]
    if er >= 0.3 and not feats["has_emoji"]:
        gaps.append(f"没带 emoji（{platform} 训练集 {er * 100:.0f}% 带表情）")
    elif er <= 0.05 and feats["has_emoji"]:
        gaps.append(f"带 emoji，{platform} 训练集仅 {er * 100:.0f}% 这么写")

    if st["oral_mean"] >= 1.0 and feats["oral_cnt"] == 0:
        gaps.append(f"口气不像{platform}：没有口语/互动词（训练集平均 {st['oral_mean']} 个）")
    if st["suspense_mean"] >= 0.8 and feats["suspense_cnt"] == 0:
        gaps.append(f"缺悬念或信息落点词（{platform} 训练集平均 {st['suspense_mean']} 个）")
    if st["suspense_mean"] <= 0.15 and feats["suspense_cnt"] >= 2:
        gaps.append(f"悬念词偏多，{platform} 写法更直给")
    if st["first_person_mean"] <= 0.1 and feats["first_person_cnt"] >= 1:
        gaps.append(f"第一人称偏多，{platform} 训练集较少用「我/你」对话感")
    return gaps


def rewrite_hints(target: str, stats: dict) -> list[str]:
    """按目标平台训练分布给出可操作的改稿方向（不代替编辑写标题）。"""
    st = stats.get(target, {})
    if not st:
        return []
    hints = [f"长度往 {_fmt(st['char_len_q25'])}–{_fmt(st['char_len_q75'])} 字收"]
    if st["hashtag_rate"] >= 0.5:
        hints.append(f"加 1 个 #话题#（{st['hashtag_rate'] * 100:.0f}% 样本带）")
    elif st["hashtag_rate"] <= 0.1:
        hints.append("一般不加 #话题#")
    if st["emoji_rate"] >= 0.3:
        hints.append(f"加 1–2 个 emoji（{st['emoji_rate'] * 100:.0f}% 样本带）")
    elif st["emoji_rate"] <= 0.05:
        hints.append("不放 emoji")
    if st["oral_mean"] >= 0.8:
        hints.append("换口语与第一人称，保留聊天感")
    if st["suspense_mean"] >= 0.8:
        hints.append("补一个信息落点或悬念词（如「背后」「为什么」「终于」）")
    return hints


def diagnose(title: str, bundle: dict) -> dict:
    """模型推断 + 风格偏离诊断 + 另两个平台的改稿方向。"""
    model = bundle["model"]
    labels = bundle["labels"]
    stats = bundle["stats"]
    tau = bundle.get("threshold", {}).get("tau", 0.5)

    df = pd.DataFrame([{"title": str(title)}])
    feats = structural_features(str(title))
    proba = model.predict_proba(df)[0]
    cls = list(model.classes_)
    pmap = {c: float(proba[cls.index(c)]) if c in cls else 0.0 for c in labels}
    pred = max(pmap, key=pmap.get)
    conf = pmap[pred]

    gaps_pred = style_gaps(feats, pred, stats)
    other = [p for p in labels if p != pred]
    compare = {p: style_gaps(feats, p, stats) for p in labels}
    hints = {p: rewrite_hints(p, stats) for p in other}

    return {
        "title": str(title),
        "predicted": pred,
        "confidence": round(conf, 4),
        "needs_review": bool(conf < tau),
        "threshold": tau,
        "proba": {k: round(v, 4) for k, v in pmap.items()},
        "features": {k: feats[k] for k in ["char_len", "has_hashtag", "emoji_cnt",
                                          "excl_cnt", "oral_cnt", "suspense_cnt"]},
        "fit_notes": gaps_pred if gaps_pred else ["与该类训练样本的常见写法基本吻合"],
        "style_gaps_by_platform": compare,
        "rewrite_hints": hints,
        "top_fragments": stats.get("top_fragments", {}).get(pred, []),
        "disclaimer": "提示只描述与历史写法的偏离，不构成因果结论；最终标题请编辑人工拍板。",
    }


def format_report(res: dict) -> str:
    lines = [
        f"标题：{res['title']}",
        f"判断：{res['predicted']}（置信度 {res['confidence']:.3f}；最小置信度阈值 {res['threshold']}）",
        "各类概率：" + " / ".join(f"{k} {v:.3f}" for k, v in res["proba"].items()),
    ]
    if res["needs_review"]:
        lines.append("⚠ 置信度低于开发集选定阈值：建议转编辑人工复核，不要直接自动采用。")
    lines.append("哪儿不像（相对预测平台的常见写法）：")
    for g in res["fit_notes"]:
        lines.append(f"  - {g}")
    for p, hints in res["rewrite_hints"].items():
        lines.append(f"改投 {p} 的方向：" + "；".join(hints))
    if res["top_fragments"]:
        lines.append("推高该判断的高权标题片段（模型系数，非因果）：" + "、".join(res["top_fragments"][:8]))
    lines.append(res["disclaimer"])
    return "\n".join(lines)
