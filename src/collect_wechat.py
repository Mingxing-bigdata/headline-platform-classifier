"""解析元宝搜索微信公众号文章检索页（so.qq.com/isearch?...&tab=weixin_article）的抓取结果。

只用于把公开检索页返回的「标题 / 公众号名 / 相对发布时间」整理成项目 CSV，
不保存 Cookie、登录态或任何发布后互动指标。
"""

import datetime as dt
import re
from pathlib import Path

TODAY = dt.date(2026, 12, 29)
DATE_RE = re.compile(r"http://mp\.weixin\.qq\.com([^\]\n]+)\]\(")
LINK_RE = re.compile(r"\[([^\]\n]+)\]\(http://mp\.weixin\.qq\.com/s\?[^\)\n]+\)")

# 非娱乐/敏感内容过滤词
BLOCK_WORDS = [
    "习近平", "党中央", "二十大", "两会", "总书记", "国务院", "外交部",
    "军事", "台独", "涉密", "党纪", "腐败", "举报", "税务", "偷税", "立案",
]


def parse_date(raw: str) -> str:
    s = raw.strip()
    m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    if "今天" in s or "小时前" in s or "刚刚" in s:
        return TODAY.isoformat()
    m = re.search(r"(\d+)\s*天前", s)
    if m:
        return (TODAY - dt.timedelta(days=int(m.group(1)))).isoformat()
    return ""


def parse_fetch_file(path: Path) -> list[dict]:
    text = Path(path).read_text(encoding="utf-8", errors="ignore")
    blocks = re.split(r"(?m)^\d{2}\.\s+", text)[1:]
    out = []
    for blk in blocks:
        dm = DATE_RE.search(blk)
        if not dm:
            continue
        date_raw = dm.group(1).strip()
        # 公众号名：位于区块开头第一个反斜杠行与含 mp.weixin.qq.com 的日期行之间
        head = blk[:dm.start()]
        parts = [p.strip(" \\\n\t") for p in head.split("\\")]
        acct = parts[1] if len(parts) >= 2 else ""
        acct = re.sub(r"^!\[.*?\]\(.*?\)\s*", "", acct).strip()
        if not acct or acct.startswith("http"):
            acct = ""
        # 标题：第一条长度合理的文章链接文本（跳过含 http、图片标记与超长摘要）
        title = ""
        for m in LINK_RE.finditer(blk):
            cand = m.group(1).replace("*", "").strip()
            if not cand or cand.startswith("http") or cand.startswith("!["):
                continue
            if 4 <= len(cand) <= 90 and not any(w in cand for w in BLOCK_WORDS):
                title = cand
                break
        if not title or not acct:
            continue
        out.append({
            "account": acct,
            "publish_date": parse_date(date_raw),
            "date_raw": date_raw,
            "title": title,
        })
    return out


def main():
    import sys
    for p in sys.argv[1:]:
        rows = parse_fetch_file(Path(p))
        print(f"{Path(p).name}: {len(rows)} 条")
        for r in rows[:5]:
            print("  ", r["account"], "|", r["publish_date"], "|", r["title"])


if __name__ == "__main__":
    main()
