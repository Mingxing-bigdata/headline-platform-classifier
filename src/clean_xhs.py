"""把小红书原始 Excel 清洗成与另两个平台一致的 8 列脱敏 CSV。

用法:
    python src/clean_xhs.py data/小红书_300条_真实采集版.xlsx

处理规则:
    1. 删除 url 列（原始含笔记 ID 与 xsec_token 签名参数，属凭证/链接，不得入仓）
    2. source_note 去掉「作者：xxx」昵称，只保留来源说明与采集批次
    3. news_id 改为 XHS0001–XHS0300，避免与公众号 N0001–N0300 撞号
    4. publish_date 只填可确证日期：完整年月日直接填，相对时间按采集日推算；
       仅「MM-DD」无年份的一律留空，不猜年份
    5. 输出 8 列 UTF-8-sig CSV，列名对齐 data/titles_template.csv
"""

import argparse
import csv
import re
from datetime import date, timedelta
from pathlib import Path

import openpyxl

COLUMNS = [
    "sample_id", "news_id", "platform", "title",
    "publish_date", "topic", "source_note", "collector",
]
COLLECT_DATE = date(2026, 12, 29)
TIME_RE = re.compile(r"原显示时间：([^｜]+)")


def parse_date(raw_note: str):
    m = TIME_RE.search(raw_note or "")
    if not m:
        return "", "missing"
    s = m.group(1).strip()
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", s):
        y, mo, d = [int(x) for x in s.split("-")]
        return date(y, mo, d).isoformat(), "full"
    m = re.fullmatch(r"(\d+)分钟前", s)
    if m:
        return COLLECT_DATE.isoformat(), "relative"
    m = re.fullmatch(r"(\d+)小时前", s)
    if m:
        return COLLECT_DATE.isoformat(), "relative"
    m = re.fullmatch(r"(\d+)天前", s)
    if m:
        return (COLLECT_DATE - timedelta(days=int(m.group(1)))).isoformat(), "relative"
    return "", "no_year"


def clean_note(raw_note: str) -> str:
    s = re.sub(r"｜作者：[^｜]+", "", raw_note or "")
    s = re.sub(r"原显示时间：[^｜]+｜?", "", s)
    s = s.replace("真实采集（", "真实采集｜").replace("）", "")
    s = re.sub(r"｜+", "｜", s).strip("｜ ")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx", type=Path)
    ap.add_argument("--out", type=Path, default=Path("data/小红书.csv"))
    args = ap.parse_args()

    wb = openpyxl.load_workbook(args.xlsx, read_only=True, data_only=True)
    rows = list(wb.active.values)
    header = list(rows[0])
    recs = [dict(zip(header, r)) for r in rows[1:]]

    stats = {"full": 0, "relative": 0, "no_year": 0, "missing": 0}
    out_rows = []
    for idx, r in enumerate(recs, 1):
        d, kind = parse_date(r.get("source_note", ""))
        stats[kind] += 1
        out_rows.append({
            "sample_id": f"XHS{idx:04d}",
            "news_id": f"XHS{idx:04d}",
            "platform": "小红书",
            "title": str(r.get("title") or "").strip(),
            "publish_date": d,
            "topic": str(r.get("topic") or "").strip(),
            "source_note": clean_note(r.get("source_note", "")),
            "collector": str(r.get("collector") or "").strip(),
        })

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(out_rows)

    print(f"rows={len(out_rows)} -> {args.out}")
    print("publish_date:", stats)
    print("columns:", COLUMNS)
    print("sample:", out_rows[0])


if __name__ == "__main__":
    main()
