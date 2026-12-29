"""命令行小工具：输入标题 → 判断平台 + 指出哪儿不像。

示例：
  python cli_predict.py "谁懂啊！这部剧大结局我哭了一整晚😭"
  python cli_predict.py --batch outputs/blind_test_20_匿名样本.csv --out outputs/blind_test_模型建议.csv
"""

import argparse
import sys
from pathlib import Path

import joblib
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from diagnostics import diagnose, format_report

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("titles", nargs="*", help="一条或多条待判标题")
    ap.add_argument("--bundle", type=Path, default=ROOT / "outputs" / "model_bundle.joblib")
    ap.add_argument("--batch", type=Path, help="批量预测 CSV（需含 title 或 标题 列）")
    ap.add_argument("--out", type=Path, help="批量预测结果输出路径")
    args = ap.parse_args()

    if not args.bundle.exists():
        print("尚未训练模型。请先把真实数据保存为 data/titles.csv，然后运行 python run_eval.py")
        sys.exit(1)
    bundle = joblib.load(args.bundle)

    if args.batch:
        df = pd.read_csv(args.batch, encoding="utf-8-sig")
        col = "title" if "title" in df.columns else ("标题" if "标题" in df.columns else None)
        if col is None:
            raise ValueError("批量文件需要 title 或 标题 列")
        res = [diagnose(t, bundle) for t in df[col].astype(str)]
        out = df.copy()
        out["模型建议"] = [r["predicted"] for r in res]
        out["模型建议置信度"] = [r["confidence"] for r in res]
        out["是否建议人工复核"] = [int(r["needs_review"]) for r in res]
        out["哪儿不像"] = ["；".join(r["fit_notes"]) for r in res]
        dst = args.out or (args.batch.parent / "batch_predict.csv")
        out.to_csv(dst, index=False, encoding="utf-8-sig")
        print(f"已写入 {dst}（{len(out)} 条）")
        return

    titles = args.titles if args.titles else ["谁懂啊！这个瓜我饭都吃不下了😭"]
    for t in titles:
        print("-" * 64)
        print(format_report(diagnose(t, bundle)))


if __name__ == "__main__":
    main()
