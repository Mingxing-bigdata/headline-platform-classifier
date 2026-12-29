"""一键复现：python run_eval.py

读入 data/titles.csv（真实 900 条脱敏标题），按 news_id 锁死测试集，
跑通三档阶梯、5 折开发集交叉验证、阈值选择、锁死测试集一次性评测、
分组审计、错例导出与 20 条盲测匿名抽样，并把模型和风格统计落盘供小工具使用。

代码自检（不产生可提交指标）：python run_eval.py --demo
"""

import argparse
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message="'C' was deprecated", category=FutureWarning)

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from blind_test import compare_blind, make_blind_sheet
from features import build_feature_frame, structural_features
from model import (
    PLATFORMS, SEED, TIERS, apply_threshold, choose_confidence_threshold,
    classification_metrics, export_errors, group_audit, load_and_validate,
    locked_split, make_tier, oof_predictions,
)

ROOT = Path(__file__).resolve().parent

TIER_NAMES = {
    "dumb": "最笨基线（全猜多数类）",
    "context": "仅格式上下文基线（不看词，只看长度/标点/话题/emoji 等）",
    "context_text": "格式上下文 + 标题文本（char 2-4 gram TF-IDF + LR）",
    "text_only": "消融：仅标题文本（不含格式特征）",
}


def demo_frame() -> pd.DataFrame:
    """仅用于代码自检的虚构样本，绝不写入报告或正式 outputs/。"""
    rng = np.random.default_rng(SEED)
    topics = ["娱乐", "社会", "文化", "生活"]
    rows = []
    for i in range(100):
        nid = f"DEMO-N{i + 1:03d}"
        topic = topics[i % len(topics)]
        who = f"明星{chr(65 + i % 26)}"
        for p in PLATFORMS:
            if p == "公众号":
                title = f"【深度】{who}这件事背后，还有三个没说出口的细节（{topic}）"
            elif p == "微博":
                title = f"#{who}新动态# 刚刚官宣了，网友：终于等到"
            else:
                title = f"谁懂啊！{who}这也太绝了吧😭 我饭都吃不下了"
            rows.append({
                "sample_id": f"DEMO-S{len(rows) + 1:04d}",
                "news_id": nid,
                "platform": p,
                "title": title,
                "publish_date": "2026-12-20",
                "topic": topic,
                "source_note": "合成自检数据（虚构）",
                "collector": "SELFCHECK",
            })
    return pd.DataFrame(rows)


def platform_stats(df: pd.DataFrame) -> dict:
    f = build_feature_frame(df)
    out = {}
    for p in PLATFORMS:
        sub = f[df["platform"].values == p]
        if len(sub) == 0:
            out[p] = {}
            continue
        out[p] = {
            "n": int(len(sub)),
            "char_len_median": float(sub["char_len"].median()),
            "char_len_q25": float(sub["char_len"].quantile(0.25)),
            "char_len_q75": float(sub["char_len"].quantile(0.75)),
            "hashtag_rate": round(float(sub["has_hashtag"].mean()), 4),
            "emoji_rate": round(float(sub["has_emoji"].mean()), 4),
            "oral_mean": round(float(sub["oral_cnt"].mean()), 3),
            "suspense_mean": round(float(sub["suspense_cnt"].mean()), 3),
            "excl_mean": round(float(sub["excl_cnt"].mean()), 3),
            "ques_mean": round(float(sub["ques_cnt"].mean()), 3),
            "bracket_rate": round(float((sub["bracket_cnt"] > 0).mean()), 4),
            "first_person_mean": round(float(sub["first_person_cnt"].mean()), 3),
        }
    return out


def top_fragments(pipe, label: str, top_k: int = 12) -> list[str]:
    """找出最能推高某一类得分的标题片段（模型系数解释，不等于因果）。"""
    try:
        vec = pipe.named_steps["pre"].named_transformers_["text"]
        clf = pipe.named_steps["clf"]
        cls = list(clf.classes_)
        coef = clf.coef_[cls.index(label)]
        names = vec.get_feature_names_out()
        order = np.argsort(coef)[::-1][:top_k]
        return [str(names[i]) for i in order if coef[i] > 0]
    except Exception:
        return []


def fmt_cm(cm: list[list[int]], labels: list[str]) -> str:
    head = "真实\\预测 | " + " | ".join(labels)
    sep = "---|" + "---|" * len(labels)
    lines = [head, sep]
    for c, row in zip(labels, cm):
        lines.append(f"{c} | " + " | ".join(str(v) for v in row))
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=ROOT / "data" / "titles.csv")
    ap.add_argument("--out", type=Path, default=ROOT / "outputs")
    ap.add_argument("--demo", action="store_true", help="仅代码自检（合成数据，指标不可用于报告）")
    ap.add_argument("--reset-split", action="store_true", help="重新切分锁死测试集（谨慎使用）")
    ap.add_argument("--blind-compare", action="store_true", help="读取已填写盲测记录并输出对比")
    args = ap.parse_args()

    out = ROOT / "outputs" / "_demo_selfcheck" if args.demo else args.out
    out.mkdir(parents=True, exist_ok=True)

    if args.blind_compare and not args.demo:
        print(json.dumps(compare_blind(out), ensure_ascii=False, indent=2))
        return

    if args.demo:
        print("=" * 72)
        print("【代码自检模式】以下使用合成虚构样本，仅验证脚本可运行。")
        print("所有数字严禁写入报告、DATA_CARD、MODEL_CARD 或答辩 PPT。")
        print("=" * 72)
        df, log = demo_frame(), {"raw_rows": 900, "clean_rows": 900,
                                 "class_counts": {p: 300 for p in PLATFORMS},
                                 "news_count": 100, "removed": {}, "warnings": []}
    else:
        if not args.data.exists():
            print(f"找不到真实数据 {args.data}")
            print("请把 900 条脱敏标题另存为 data/titles.csv（参照 data/titles_template.csv 列名）。")
            print("若只是想验证代码能否跑通，请运行：python run_eval.py --demo")
            sys.exit(1)
        df, log = load_and_validate(args.data)

    dev, test, manifest = locked_split(df, out, reset=args.reset_split)

    print(f"有效样本 {log['clean_rows']} 条 / {log['news_count']} 条新闻；"
          f"开发集 {len(dev)} 条、锁死测试集 {len(test)} 条（按 news_id 分组切分）")
    print("类别分布:", log["class_counts"])

    results = {}
    oof_store = {}
    for tier in TIERS:
        pipe = make_tier(tier)
        proba_oof, y_oof, folds = oof_predictions(pipe, dev, PLATFORMS, n_splits=5)
        cv = classification_metrics(y_oof, proba_oof)
        fold_f1 = []
        gkf = GroupKFold(n_splits=5)
        for _, va in gkf.split(dev, y_oof, groups=dev["news_id"].values):
            fold_f1.append(classification_metrics(y_oof[va], proba_oof[va])["macro_f1"])
        pipe.fit(dev, dev["platform"].values)
        proba_test = pipe.predict_proba(test)
        cls = list(pipe.classes_)
        ptest = np.column_stack([
            proba_test[:, cls.index(c)] if c in cls else np.zeros(len(test))
            for c in PLATFORMS
        ])
        test_m = classification_metrics(test["platform"].values, ptest)
        results[tier] = {
            "name": TIER_NAMES[tier],
            "dev_cv_macro_f1_mean": round(float(np.mean(fold_f1)), 4),
            "dev_cv_macro_f1_std": round(float(np.std(fold_f1)), 4),
            "dev_cv_oof": cv,
            "locked_test": test_m,
        }
        oof_store[tier] = (proba_oof, y_oof, ptest)
        print(f"[{tier:12s}] 开发集5折 Macro-F1={np.mean(fold_f1):.4f}±{np.std(fold_f1):.4f} "
              f"| 锁死测试集 Macro-F1={test_m['macro_f1']:.4f}")

    final_tier = "context_text"
    oof_p, oof_y, test_p = oof_store[final_tier]
    thr = choose_confidence_threshold(oof_p, oof_y)
    routed = apply_threshold(test_p, thr["tau"])
    below = int((routed == "人工复核").sum())
    auto_mask = routed != "人工复核"
    auto_acc = float((routed[auto_mask] == test["platform"].values[auto_mask]).mean()) if auto_mask.any() else 0.0

    final_model = make_tier(final_tier)
    final_model.fit(dev, dev["platform"].values)
    stats = platform_stats(dev)
    stats["top_fragments"] = {p: top_fragments(final_model, p) for p in PLATFORMS}
    joblib.dump({"model": final_model, "labels": PLATFORMS, "stats": stats,
                 "threshold": thr, "seed": SEED},
                out / "model_bundle.joblib")

    audit = group_audit(test, test_p)
    errors = export_errors(test, test_p)
    errors.to_csv(out / "错例清单_待人工复核.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(audit).to_csv(out / "分组误差审计.csv", index=False, encoding="utf-8-sig")
    make_blind_sheet(test, n=20, seed=SEED, out_dir=out)

    summary = {
        "demo_only": bool(args.demo),
        "data_log": log,
        "split": {k: v for k, v in manifest.items() if k not in ("dev_news_ids", "test_news_ids")},
        "tiers": results,
        "threshold": thr,
        "locked_test_routing": {
            "tau": thr["tau"],
            "n_auto": int(auto_mask.sum()),
            "n_review": below,
            "auto_accuracy": round(auto_acc, 4),
            "note": "阈值只在开发集 OOF 上挑选；此处为锁死测试集上唯一一次评估",
        },
        "group_audit": audit,
        "n_errors": int(len(errors)),
    }
    (out / "eval_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = [
        "# 评测结果汇总（由 run_eval.py 自动生成）",
        "",
        "> 本文件由脚本按固定种子 42 生成；若上面打印了【代码自检模式】，本目录数字为虚构合成数据，严禁引用。",
        "",
        f"有效样本 {log['clean_rows']} 条 / {log['news_count']} 条新闻；"
        f"开发集 {len(dev)} 条，锁死测试集 {len(test)} 条；切分方式：按 news_id 分组。",
        "",
        "## 阶梯对照（同一锁死测试集）",
        "",
        "| 档位 | 特征 | 5折开发集 Macro-F1（均值±标准差） | 锁死测试集 Macro-F1 | Accuracy |",
        "| --- | --- | :---: | :---: | :---: |",
    ]
    for tier in TIERS:
        r = results[tier]
        lines.append(
            f"| {TIER_NAMES[tier]} | {tier} | "
            f"{r['dev_cv_macro_f1_mean']:.4f} ± {r['dev_cv_macro_f1_std']:.4f} | "
            f"{r['locked_test']['macro_f1']:.4f} | "
            f"{r['locked_test']['accuracy']:.4f} |"
        )
    lines += ["", "## 最终方案各类 Precision / Recall / F1（含分子分母）", ""]
    pc = results[final_tier]["locked_test"]["per_class"]
    lines.append("| 平台 | Precision | Recall | F1 | TP/(TP+FP) | TP/(TP+FN) |")
    lines.append("| --- | :---: | :---: | :---: | :---: | :---: |")
    for c in PLATFORMS:
        lines.append(f"| {c} | {pc[c]['precision']:.4f} | {pc[c]['recall']:.4f} | "
                     f"{pc[c]['f1']:.4f} | {pc[c]['precision_fraction']} | {pc[c]['recall_fraction']} |")
    lines += [
        "", "## 最终方案锁死测试集混淆矩阵（具体条数）", "",
        fmt_cm(results[final_tier]["locked_test"]["confusion_matrix"], PLATFORMS), "",
        "## 阈值与人工分流", "",
        f"- 选定最小置信度阈值 τ = {thr['tau']}（{thr['cost_model']}）",
        f"- 开发集自动覆盖率 {thr['dev_auto_rate']:.3f}，错判 {thr['dev_wrong_auto']} 条，转人工 {thr['dev_n_review']} 条，代价 {thr['dev_cost']}",
        f"- 锁死测试集自动判定 {int(auto_mask.sum())} 条（准确率 {auto_acc:.3f}），转人工复核 {below} 条",
        "", "## 分组误差审计", "",
        "| 审计维度 | 子群体 | 样本数 | 误报率 | 漏报率 | Macro-F1 | 提示 |",
        "| --- | --- | :---: | :---: | :---: | :---: | --- |",
    ]
    for a in audit:
        lines.append(f"| {a['审计维度']} | {a['子群体']} | {a['样本数']} | "
                     f"{a['误报率_FP']:.4f} | {a['漏报率_FN']:.4f} | {a['Macro_F1']:.4f} | {a['小样本提示']} |")
    lines += [
        "", f"误判共 {len(errors)} 条，详见 `错例清单_待人工复核.csv`（错因分类须人工抽查 ≥20 条后填写）。",
        "", "## 20 条盲测", "",
        "已按分层抽样生成 `blind_test_20_匿名样本.csv` 与空白打分模板。",
        "请现场完成纯人工判断与计时、再看模型建议重判，并保存带时间戳的凭证截图；",
        "填写后另存为 `blind_test_20_已填写记录.csv`，运行 `python run_eval.py --blind-compare` 出对比结果。",
    ]
    (out / "指标汇总.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"结果已写入 {out}")


if __name__ == "__main__":
    main()
