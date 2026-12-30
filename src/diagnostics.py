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


REWRITE_TEMPLATE = {
    "公众号": "套用句式：【完整事实】+ 一个信息落点（为什么 / 背后 / 如何 / 有何不同？）",
    "微博": "套用句式：#事件名# + 一句话说清事实（直给、不绕弯，21–27 字）",
    "小红书": "套用句式：口语开头（谁懂啊 / 救命 / 姐妹们）+ 第一人称感受 + 1 个 emoji（11–19 字）",
}


def rewrite_guide(title: str, target: str, stats: dict) -> dict:
    """「想改发到 target，要改哪儿」的白话清单：现在 / 平台常见 / 怎么改。"""
    f = structural_features(str(title))
    st = stats.get(target, {})
    steps = []
    if not st:
        return {"steps": steps, "template": REWRITE_TEMPLATE.get(target, "")}

    n = f["char_len"]
    q25, q75 = st["char_len_q25"], st["char_len_q75"]
    med = st["char_len_median"]
    common = f"{_fmt(q25)}–{_fmt(q75)} 字（中位 {_fmt(med)}）"
    if n > q75:
        act = f"删掉修饰词，缩到 {_fmt(q75)} 字以内"
    elif n < q25:
        act = f"补一句事实（谁、做了什么、结果如何），拉到 {_fmt(q25)} 字以上"
    else:
        act = "合适，不用改"
    steps.append({"项目": "字数", "现在": f"{n} 字", "平台常见": common, "怎么改": act})

    hr = st.get("hashtag_rate", 0.0)
    has = bool(f["has_hashtag"])
    if hr <= 0.05 and has:
        act = "删掉 #话题#"
    elif hr >= 0.15 and not has:
        act = f"可以加一个 #事件名# 话题（约 {hr * 100:.0f}% 的{target}标题带）"
    elif hr >= 0.15 and has:
        act = "已经带了，不用改"
    else:
        act = "不用加"
    steps.append({"项目": "#话题#", "现在": "带了" if has else "没带",
                  "平台常见": f"{hr * 100:.0f}% 带", "怎么改": act})

    er = st.get("emoji_rate", 0.0)
    has_e = bool(f["has_emoji"])
    if er <= 0.05 and has_e:
        act = "删掉 emoji"
    elif er >= 0.15 and not has_e:
        act = f"可以加 1 个贴题的 emoji（约 {er * 100:.0f}% 的{target}标题带）"
    elif has_e:
        act = "已经带了，不用改"
    else:
        act = "可加可不加"
    steps.append({"项目": "emoji", "现在": f"{f['emoji_cnt']} 个" if has_e else "没带",
                  "平台常见": f"{er * 100:.0f}% 带", "怎么改": act})

    om = st.get("oral_mean", 0.0)
    if om >= 0.08 and f["oral_cnt"] == 0:
        act = "偏正式：可以加个口语词（谁懂啊 / 真的 / 绝了）"
    elif om < 0.08 and f["oral_cnt"] > 0:
        act = "少用口语词，改成书面说法"
    else:
        act = "差不多，不用改"
    steps.append({"项目": "口气（口语词）", "现在": f"{f['oral_cnt']} 个口语词",
                  "平台常见": f"平均 {_fmt(om)} 个", "怎么改": act})
    return {"steps": steps, "template": REWRITE_TEMPLATE.get(target, "")}


def _hit_fragments(df: pd.DataFrame, model, pred: str, top_k: int = 6) -> list[str]:
    """只看本条标题实际命中、且推高 pred 得分的词片段（TF-IDF × 模型系数）。

    不返回全局高权词：答辩抽问「这条为什么判错」时，必须能对应到这条标题本身。
    """
    try:
        pre = model.named_steps["pre"]
        vec = pre.named_transformers_["text"]
        clf = model.named_steps["clf"]
        cls = list(clf.classes_)
        if pred not in cls:
            return []
        names = vec.get_feature_names_out()
        x_all = pre.transform(model.named_steps["feat"].transform(df))
        try:
            text_idx = pre.output_indices_["text"]
        except Exception:
            text_idx = slice(-len(names), None)
        coef = clf.coef_[cls.index(pred)][text_idx]
        contrib = np.asarray(x_all[:, text_idx].multiply(coef).todense()).ravel()
        idx = np.argsort(contrib)[::-1]
        return [str(names[i]) for i in idx[:top_k] if contrib[i] > 0]
    except Exception:
        return []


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
    hits = _hit_fragments(df, model, pred)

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
        "top_fragments": hits,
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
        lines.append("本条标题里推高该判断的片段（TF-IDF×系数，非因果）：" + "、".join(res["top_fragments"][:6]))
    else:
        lines.append("本条标题没有明显推高该判断的词片段，主要靠字数、标点等格式特征。")
    lines.append(res["disclaimer"])
    return "\n".join(lines)
