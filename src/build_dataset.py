"""把采集到的公众号检索页结果清洗、过滤、去重，生成项目数据表。

输入：
  - data/raw_fetch/*.tsv（手工/结构化转存的检索结果，制表符分隔：账号\t相对日期\t标题）
  - 元宝搜索抓取结果文件（可通过 --fetch-files 显式传入）

输出：
  - data/titles_公众号.csv（300 条，字段与作业要求一致，collector=王茗馨）
  - data/raw_fetch/采集日志_公众号.md（可核查的采集与清洗记录）
"""

import argparse
import datetime as dt
import difflib
import re
from pathlib import Path

import pandas as pd

from collect_wechat import parse_fetch_file, parse_date

ROOT = Path(__file__).resolve().parent.parent
TOOL_RESULTS = Path(
    r"C:\Users\wmx\.workbuddy\projects\c-Users-wmx-WorkBuddy-2026-12-29-10-37-49"
    r"\3aaa8982-225e-4087-9931-9121633c28e9\tool-results"
)

POS = re.compile(
    r"明星|演员|艺人|综艺|电视剧|剧集|新剧|追剧|电影|影片|票房|上映|定档|官宣|"
    r"演唱会|巡演|开唱|音乐|歌手|新歌|专辑|娱乐|影视|热搜|八卦|阵容|跨年|"
    r"红毯|颁奖|影后|影帝|视后|视帝|开播|主创|导演|舞台|乐队|喜剧|脱口秀|"
    r"短剧|代言|爱豆|片单|剧荒|大赏|盛典|爆剧|热播|收视|番位|选角|杀青|开机"
)
NEG = re.compile(
    r"兼职|招聘|日结|100GB|流量卡|交通接驳|出行指南|停车|限行|安检|装修|"
    r"刷墙|党建|党务|医保|交警|普法|文案|书单|小说|推荐阅读|了凡四训|"
    r"校园演唱会|合唱团|红色|长征|军队|空军|海军|核潜艇|李在明|韩国总统|"
    r"税务|偷税|举报|免责声明|广告内容|购票享特惠|影城|影院|大戏院|票务|"
    r"接送专线|观影路径|有线|儿童剧|校园| symposium|讲座|招标|公示|"
    r"开盘|楼盘|装修|美食节|招聘|物业|地产|保险|银行|手机|新机|芯片"
)
SENSITIVE = re.compile(
    r"习近平|党中央|二十大|两会|总书记|国务院|外交部|军事|台独|涉密|党纪|腐败|"
    r"被捕|修例|保安局|政治|国安|军演|导弹"
)
MEDIA_GOOD = re.compile(r"报|新闻|娱乐|影视|传媒|卫视|频道|周刊|映画|电影|音乐|乐评|读娱|资本论|澎湃|观察")


def norm(s: str) -> str:
    return re.sub(r"[\s\W_]+", "", s).lower()


def load_records(fetch_files: list[Path]) -> list[dict]:
    rows = []
    for p in sorted(ROOT.joinpath("data/raw_fetch").glob("*.tsv")):
        for line in p.read_text(encoding="utf-8").splitlines():
            parts = line.split("\t")
            if len(parts) < 3:
                continue
            rows.append({"account": parts[0].strip(), "date_raw": parts[1].strip(),
                         "title": parts[2].strip(), "src": p.name})
    for p in fetch_files:
        for r in parse_fetch_file(p):
            rows.append({"account": r["account"], "date_raw": r["date_raw"],
                         "title": r["title"], "src": p.name})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch-files", nargs="*", type=Path, default=[])
    ap.add_argument("--limit", type=int, default=300)
    args = ap.parse_args()

    fetch_files = list(args.fetch_files)
    if TOOL_RESULTS.exists():
        for p in sorted(TOOL_RESULTS.glob("chatcmpl-tool-*.txt")):
            head = p.read_text(encoding="utf-8", errors="ignore")[:600]
            if "mp.weixin.qq.com" in head and "01. [![" in head:
                fetch_files.append(p)
    raw = load_records(fetch_files)
    # 优先高质量媒体账号，减少转载近重复里留下营销号
    raw.sort(key=lambda r: (0 if MEDIA_GOOD.search(r["account"]) else 1, r["src"], r["title"]))

    stats = {"原始抓取": len(raw)}
    kept = []
    seen_exact = set()
    reasons = {"非娱乐或广告/攻略类": 0, "敏感内容": 0, "标题长度越界": 0, "完全重复": 0, "近重复转载": 0}

    for r in raw:
        t = r["title"].strip()
        n = norm(t)
        if len(t) < 8 or len(t) > 58:
            reasons["标题长度越界"] += 1
            continue
        if SENSITIVE.search(t):
            reasons["敏感内容"] += 1
            continue
        if NEG.search(t) or not POS.search(t):
            reasons["非娱乐或广告/攻略类"] += 1
            continue
        if n in seen_exact:
            reasons["完全重复"] += 1
            continue
        # 近重复：同一新闻被多号转载，用字符序列相似度拦截
        near = any(difflib.SequenceMatcher(None, n, prev).ratio() >= 0.72 for prev in seen_exact)
        if near:
            reasons["近重复转载"] += 1
            continue
        seen_exact.add(n)
        kept.append(r)

    kept = kept[:args.limit]
    out = pd.DataFrame([{
        "sample_id": f"W{i + 1:04d}",
        "news_id": f"N{i + 1:04d}",
        "platform": "公众号",
        "title": r["title"].replace("*", "").strip(),
        "publish_date": parse_date(r["date_raw"]),
        "topic": "娱乐",
        "source_note": f"公众号：{r['account']}｜元宝搜索 isearch tab=weixin_article｜抓取批次 {r['src']}",
        "collector": "王茗馨",
    } for i, r in enumerate(kept)])

    dst = ROOT / "data" / "titles_公众号.csv"
    out.to_csv(dst, index=False, encoding="utf-8-sig")

    lines = [
        "# 公众号标题采集日志", "",
        f"- 采集人：王茗馨",
        f"- 采集日期：2026-12-29",
        f"- 公开来源：腾讯元宝微信公众号文章检索页 `so.qq.com/isearch?...&tab=weixin_article`（仅公开文章标题、公众号名与相对发布时间）",
        f"- 检索关键词：综艺、电影、明星、官宣、娱乐圈、定档、演唱会、电视剧等娱乐向词条",
        f"- 原始抓取：{stats['原始抓取']} 条",
        f"- 清洗过滤：",
    ]
    for k, v in reasons.items():
        lines.append(f"  - {k}：{v} 条")
    lines += [
        f"- 最终入表：{len(out)} 条（目标 {args.limit} 条）",
        f"- 日期换算：检索页「今天/N天前」按采集日 2026-12-29 折算为具体日期；精确日期直接采用",
        f"- 去重口径：归一化标题完全去重 + 字符序列相似度≥0.72 的转载近重复剔除",
        f"- 脱敏说明：仅收录公开标题与公开公众号名，不含用户昵称、个人 ID、主页链接、Cookie 或发布后互动数据",
        f"- 配对说明：`news_id` 当前一行对应一条新闻的公众号标题；后续补采同一新闻的微博、小红书标题时，复用相同 `news_id` 与 `sample_id` 后缀",
    ]
    (ROOT / "data/raw_fetch/采集日志_公众号.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"原始 {stats['原始抓取']} → 入表 {len(out)}；剔除明细 {reasons}")
    print(f"已写入 {dst}")


if __name__ == "__main__":
    main()
