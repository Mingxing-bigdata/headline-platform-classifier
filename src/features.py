"""发布前可用的标题结构特征提取。

硬边界：本模块只接受标题字符串，不接收任何发布后互动指标
（点赞、评论、转发、收藏、阅读、完播等），因此不存在目标泄漏。
所有特征在编辑拟好标题、尚未发布时即可计算。
"""

import re
import unicodedata

import numpy as np
import pandas as pd

PLATFORMS = ["公众号", "微博", "小红书"]

# 中文标点与常见符号
PUNCT = set("，。！？；：、（）【】《》“”‘’…—～·|/\\#@!?,.:;()[]\"'~")

EMOJI_RANGES = [
    (0x1F300, 0x1FAFF),  # 表情、符号、旗帜等
    (0x2600, 0x27BF),    # 杂项符号与装饰
    (0xFE00, 0xFE0F),    # 变体选择符（不计入主计数）
]

# 口语/互动语气（小红书常见）
ORAL_WORDS = [
    "谁懂", "家人们", "姐妹", "救命", "绝了", "真的会", "我服了", "笑死",
    "太", "居然", "竟然", "好家伙", "吧", "呀", "啦", "哦", "嘛", "呢",
    "姐妹们", "宝子", "蹲", "冲", "踩雷", "安利", "实测", "亲测", "分享",
]
FIRST_PERSON = ["我", "咱", "我们", "你们", "你", "自己"]

# 悬念/信息密度（公众号常见）
SUSPENSE_WORDS = [
    "背后", "真相", "原来", "为什么", "这届", "刚刚", "突发", "重磅",
    "官宣", "注意", "提醒", "深度", "复盘", "解读", "始末", "内幕", "了解一下",
    "没想到", "定了", "正式", "首次", "如何", "到底",
]

# 微博话题标记
HASHTAG_RE = re.compile(r"#[^#\s]{1,40}#")


def _is_emoji(ch: str) -> bool:
    cp = ord(ch)
    for lo, hi in EMOJI_RANGES:
        if lo <= cp <= hi:
            return True
    return unicodedata.category(ch) == "So"


def structural_features(title: str) -> dict:
    """把一条标题转成发布前可用的结构/排版特征字典。"""
    t = "" if title is None else str(title).strip()
    n = len(t)
    punct_cnt = sum(1 for ch in t if ch in PUNCT)
    emoji_cnt = sum(1 for ch in t if _is_emoji(ch))
    hashtags = HASHTAG_RE.findall(t)
    digit_cnt = sum(1 for ch in t if ch.isdigit())
    cjk_cnt = sum(1 for ch in t if "\u4e00" <= ch <= "\u9fff")

    return {
        "char_len": n,
        "cjk_len": cjk_cnt,
        "hashtag_cnt": len(hashtags),
        "has_hashtag": int(len(hashtags) > 0),
        "hashtag_ratio": round(sum(len(h) for h in hashtags) / n, 4) if n else 0.0,
        "emoji_cnt": emoji_cnt,
        "has_emoji": int(emoji_cnt > 0),
        "excl_cnt": t.count("!") + t.count("！"),
        "ques_cnt": t.count("?") + t.count("？"),
        "ellipsis_cnt": t.count("…") + t.count("..."),
        "colon_cnt": t.count(":") + t.count("："),
        "bracket_cnt": t.count("【") + t.count("」") + t.count("「") + t.count("《") + t.count("》") + t.count("(") + t.count("（"),
        "quote_cnt": t.count("“") + t.count("”") + t.count("‘") + t.count("’"),
        "digit_cnt": digit_cnt,
        "has_digit": int(digit_cnt > 0),
        "has_at": int("@" in t),
        "has_pipe": int(("|" in t) or ("｜" in t) or ("/" in t)),
        "starts_with_tag_or_bracket": int(t.startswith("#") or t.startswith("【") or t.startswith("[")),
        "punct_cnt": punct_cnt,
        "punct_density": round(punct_cnt / n, 4) if n else 0.0,
        "oral_cnt": sum(t.count(w) for w in ORAL_WORDS),
        "first_person_cnt": sum(t.count(w) for w in FIRST_PERSON),
        "suspense_cnt": sum(t.count(w) for w in SUSPENSE_WORDS),
        "avg_clause_len": round(n / (punct_cnt + 1), 3),
    }


def build_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    feats = pd.DataFrame([structural_features(t) for t in df["title"]], index=df.index)
    return feats


STRUCT_COLS = list(structural_features("").keys())
