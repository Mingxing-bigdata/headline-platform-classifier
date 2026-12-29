"""20 条纯人工 vs 模型辅助盲测的表单生成与结果统计。

真实性原则：
- 只生成匿名样本表与空白打分模板；不代填人工判断、耗时或时间戳；
- 打分须现场完成并保留 Excel/表单时间戳截图（outputs/evidence/）；
- 只有填好的打分表存在时，compare_blind 才会产出对比结果。
"""

from pathlib import Path

import numpy as np
import pandas as pd

from features import build_feature_frame


def make_blind_sheet(df_test: pd.DataFrame, n: int = 20, seed: int = 42,
                     out_dir: Path = Path("outputs")) -> tuple[Path, Path]:
    """从锁死测试集按平台分层、按新闻去重抽 20 条匿名样本。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    picked = []
    used_news = set()
    per_platform = max(1, n // 3)
    for plat in ["公众号", "微博", "小红书"]:
        pool = df_test[(df_test["platform"] == plat) & (~df_test["news_id"].isin(used_news))]
        idx = rng.permutation(pool.index.tolist())
        take = []
        for i in idx:
            nid = pool.loc[i, "news_id"]
            if nid in used_news:
                continue
            take.append(i)
            used_news.add(nid)
            if len(take) >= per_platform:
                break
        picked.extend(take)
    # 补足差额
    if len(picked) < n:
        rest = [i for i in df_test.index if i not in picked]
        for i in rng.permutation(rest):
            if len(picked) >= n:
                break
            picked.append(int(i))

    sub = df_test.loc[picked].reset_index(drop=True)
    feats = build_feature_frame(sub)
    blind = pd.DataFrame({
        "blind_id": [f"B{i + 1:02d}" for i in range(len(sub))],
        "标题": sub["title"],
        "题材": sub["topic"],
        "字数": feats["char_len"],
        "是否带话题": feats["has_hashtag"],
    })
    # 答案单独存放，盲测时只发 blind 表
    answer = pd.DataFrame({
        "blind_id": blind["blind_id"],
        "sample_id": sub["sample_id"],
        "news_id": sub["news_id"],
        "真实平台": sub["platform"],
    })
    blind.to_csv(out_dir / "blind_test_20_匿名样本.csv", index=False, encoding="utf-8-sig")
    answer.to_csv(out_dir / "blind_test_20_答案对照.csv", index=False, encoding="utf-8-sig")

    template = pd.DataFrame({
        "blind_id": blind["blind_id"],
        "纯人工判断": "",
        "纯人工耗时_秒": "",
        "模型建议": "",
        "模型建议置信度": "",
        "看建议后重判": "",
        "是否纠偏_是或否": "",
        "纠偏或盲信原因": "",
        "记录时间戳": "",
    })
    tpl_path = out_dir / "blind_test_打分记录模板.csv"
    if not tpl_path.exists():
        template.to_csv(tpl_path, index=False, encoding="utf-8-sig")
    return blind_path(out_dir), tpl_path


def blind_path(out_dir: Path) -> Path:
    return out_dir / "blind_test_20_匿名样本.csv"


def compare_blind(out_dir: Path) -> dict:
    """读取已填写的打分表，对比纯人工与模型辅助的准确率和耗时。"""
    tpl = out_dir / "blind_test_打分记录模板.csv"
    ans = out_dir / "blind_test_20_答案对照.csv"
    if not tpl.exists() or not ans.exists():
        raise FileNotFoundError("先运行 run_eval.py 生成匿名样本与打分模板")
    rec = pd.read_csv(tpl, encoding="utf-8-sig")
    key = out_dir / "blind_test_20_已填写记录.csv"
    if key.exists():
        rec = pd.read_csv(key, encoding="utf-8-sig")
    if rec["纯人工判断"].fillna("").astype(str).str.strip().eq("").all():
        raise ValueError("打分记录表尚未填写，不能生成盲测结论（禁止虚构记录）")
    merged = rec.merge(pd.read_csv(ans, encoding="utf-8-sig"), on="blind_id", how="left")
    valid = merged[merged["真实平台"].notna()].copy()
    man_ok = (valid["纯人工判断"] == valid["真实平台"]).mean()
    after = valid["看建议后重判"].fillna(valid["纯人工判断"])
    aux_ok = (after == valid["真实平台"]).mean()
    t1 = pd.to_numeric(valid["纯人工耗时_秒"], errors="coerce").mean()
    flags = valid[valid["是否纠偏_是或否"].astype(str).str.contains("是|盲信", na=False)]
    result = {
        "n": int(len(valid)),
        "纯人工准确率": round(float(man_ok), 4),
        "模型辅助后准确率": round(float(aux_ok), 4),
        "纯人工平均耗时_秒": None if pd.isna(t1) else round(float(t1), 1),
        "纠偏或盲信条数": int(len(flags)),
        "典型案例": flags[["blind_id", "真实平台", "纯人工判断", "看建议后重判", "纠偏或盲信原因"]]
                   .to_dict("records"),
    }
    (out_dir / "blind_test_compare.json").write_text(
        json_dumps(result), encoding="utf-8"
    )
    return result


def json_dumps(obj) -> str:
    import json
    return json.dumps(obj, ensure_ascii=False, indent=2)
