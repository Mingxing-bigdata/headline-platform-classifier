"""防泄漏切分、三档阶梯对照、阈值取舍、分组审计与错例导出。

核心设计：
1. 按 news_id 分组切分——同一条新闻的三个平台标题绝不跨训练/测试两边；
2. 锁死测试集清单落盘（outputs/split_manifest.json），重复运行不会换题；
3. 所有预处理（StandardScaler / TF-IDF / 特征构建）都封在 Pipeline 内，只在训练集拟合；
4. 阈值仅在开发集交叉验证的 OOF 概率上挑选，最终测试集只评一次。
"""

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin, clone
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import GroupKFold, GroupShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import StandardScaler

from features import STRUCT_COLS, build_feature_frame, structural_features

PLATFORMS = ["公众号", "微博", "小红书"]
REQUIRED_COLS = ["sample_id", "news_id", "platform", "title"]
FORBIDDEN_PAT = re.compile(
    r"点赞|评论数|评论量|转发|收藏|阅读量|阅读数|播放|完播|曝光|涨粉|"
    r"\b(like|likes|share|shares|comment_count|view|views|play|plays|"
    r"retweet|favorite|impression|engagement)\b",
    re.IGNORECASE,
)
TIERS = ["dumb", "context", "context_text", "text_only"]
SEED = 42


class AddStructFeatures(BaseEstimator, TransformerMixin):
    """从标题现算发布前结构特征；无状态，不接触任何标签或发布后数据。"""

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        X = X.copy()
        f = build_feature_frame(X)
        for c in STRUCT_COLS:
            X[c] = f[c].values
        return X


def make_tier(tier: str) -> Pipeline:
    if tier == "dumb":
        return Pipeline([
            ("feat", AddStructFeatures()),
            ("clf", DummyClassifier(strategy="most_frequent")),
        ])

    clf = LogisticRegression(max_iter=3000, C=2.0, random_state=SEED)

    if tier == "context":
        pre = ColumnTransformer([
            ("struct", StandardScaler(), STRUCT_COLS),
        ])
    elif tier == "text_only":
        pre = ColumnTransformer([
            ("text", TfidfVectorizer(analyzer="char", ngram_range=(2, 4),
                                     min_df=2, sublinear_tf=True), "title"),
        ])
    elif tier == "context_text":
        pre = ColumnTransformer([
            ("struct", StandardScaler(), STRUCT_COLS),
            ("text", TfidfVectorizer(analyzer="char", ngram_range=(2, 4),
                                     min_df=2, sublinear_tf=True), "title"),
        ])
    else:
        raise ValueError(f"未知档位: {tier}")

    return Pipeline([("feat", AddStructFeatures()), ("pre", pre), ("clf", clf)])


def load_and_validate(path: Path) -> tuple[pd.DataFrame, dict]:
    """读入并做泄漏/质量校验，返回清洗后数据表与校验日志。"""
    df = pd.read_csv(path, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    log = {"raw_rows": len(df), "removed": {}, "warnings": []}

    bad_cols = [c for c in df.columns if FORBIDDEN_PAT.search(c)]
    if bad_cols:
        raise ValueError(
            f"检测到疑似发布后互动指标列 {bad_cols}。本任务严禁这类字段入模，"
            "请从数据表中彻底删除后再运行。"
        )

    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"缺少必需列: {missing}；请参照 data/titles_template.csv")

    for c in ["topic", "publish_date", "source_note", "collector"]:
        if c not in df.columns:
            df[c] = "未标注"

    df["title"] = df["title"].fillna("").astype(str).str.strip()
    df["platform"] = df["platform"].fillna("").astype(str).str.strip()
    df["news_id"] = df["news_id"].fillna("").astype(str).str.strip()
    df["sample_id"] = df["sample_id"].fillna("").astype(str).str.strip()
    df["topic"] = df["topic"].fillna("未标注").astype(str).str.strip()

    n0 = len(df)
    df = df[(df["title"] != "") & (df["platform"] != "") & (df["news_id"] != "")]
    log["removed"]["空标题或空标签"] = n0 - len(df)

    n0 = len(df)
    df = df[df["platform"].isin(PLATFORMS)]
    log["removed"]["平台取值不在三类之内"] = n0 - len(df)

    n0 = len(df)
    df = df.drop_duplicates(subset=["news_id", "platform"], keep="first")
    log["removed"]["同新闻同平台重复"] = n0 - len(df)

    df = df.reset_index(drop=True)
    # 跨平台同文案是真实难例，不剔除，只记录
    dup_titles = df["title"].duplicated(keep=False).sum()
    if dup_titles:
        log["warnings"].append(
            f"有 {dup_titles} 条标题在不同行完全相同（可能跨平台同文案），保留为真实难例并在错例表标记。"
        )

    counts = df["platform"].value_counts().to_dict()
    present = [p for p in PLATFORMS if counts.get(p, 0) > 0]
    if len(present) < 3:
        raise ValueError(
            f"当前数据仅含 {present} 共 {len(present)} 个平台，三分类评测需要补齐 "
            f"公众号/微博/小红书三类后再运行（如先补采其余两平台并合并为 data/titles.csv）。"
        )
    log["class_counts"] = {p: int(counts.get(p, 0)) for p in PLATFORMS}
    log["news_count"] = int(df["news_id"].nunique())
    log["clean_rows"] = len(df)
    log["topic_counts"] = df["topic"].value_counts().to_dict()
    return df, log


def locked_split(df: pd.DataFrame, out_dir: Path, test_size: float = 0.2,
                 seed: int = SEED, reset: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """按新闻事件分组切出锁死测试集；清单固定后重复运行直接复用。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "split_manifest.json"
    all_news = sorted(df["news_id"].unique().tolist())

    if manifest_path.exists() and not reset:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        test_news = set(manifest["test_news_ids"])
        # 兼容新增样本：新 news_id 一律留在开发集，不污染锁死测试集
        dev_news = [n for n in all_news if n not in test_news]
        manifest["note"] = "复用已锁死测试集清单；新增新闻只进开发集"
    else:
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
        dev_idx, test_idx = next(splitter.split(df, groups=df["news_id"]))
        dev_news = sorted(df.iloc[dev_idx]["news_id"].unique().tolist())
        test_news_list = sorted(df.iloc[test_idx]["news_id"].unique().tolist())
        test_news = set(test_news_list)
        manifest = {
            "split_by": "news_id（按新闻事件分组，同一新闻的多个平台标题不跨两边）",
            "seed": seed,
            "test_size_news_fraction": test_size,
            "dev_news_ids": dev_news,
            "test_news_ids": test_news_list,
            "dev_rows": len(df[df["news_id"].isin(dev_news)]),
            "test_rows": len(df[df["news_id"].isin(test_news)]),
            "note": "首次生成并锁死；后续运行只读不重写（除非 --reset-split）",
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    dev = df[df["news_id"].isin(dev_news)].reset_index(drop=True)
    test = df[df["news_id"].isin(test_news)].reset_index(drop=True)
    return dev, test, manifest


def oof_predictions(pipe: Pipeline, df: pd.DataFrame, labels: list[str],
                    n_splits: int = 5) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """开发集 5 折 GroupKFold（按 news_id），返回 OOF 概率、真值、折号。"""
    groups = df["news_id"].values
    y = df["platform"].values
    proba = np.zeros((len(df), len(labels)))
    folds = np.full(len(df), -1)
    gkf = GroupKFold(n_splits=n_splits)
    for k, (tr, va) in enumerate(gkf.split(df, y, groups)):
        m = clone(pipe)
        m.fit(df.iloc[tr], y[tr])
        p = m.predict_proba(df.iloc[va])
        cls = list(m.classes_)
        for j, c in enumerate(labels):
            proba[va, j] = p[:, cls.index(c)] if c in cls else 0.0
        folds[va] = k
    return proba, y, folds


def classification_metrics(y_true: np.ndarray, proba: np.ndarray,
                           labels: list[str] = PLATFORMS) -> dict:
    y_pred = np.array(labels)[proba.argmax(axis=1)]
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    p, r, f1, sup = precision_recall_fscore_support(
        y_true, y_pred, labels=labels, average=None, zero_division=0
    )
    per_class = {}
    for i, c in enumerate(labels):
        tp = int(cm[i, i])
        fp = int(cm[:, i].sum() - tp)
        fn = int(cm[i, :].sum() - tp)
        per_class[c] = {
            "precision": round(float(p[i]), 4),
            "recall": round(float(r[i]), 4),
            "f1": round(float(f1[i]), 4),
            "tp": tp, "fp": fp, "fn": fn, "support": int(sup[i]),
            "precision_fraction": f"{tp}/{tp + fp}" if tp + fp else "0/0",
            "recall_fraction": f"{tp}/{tp + fn}" if tp + fn else "0/0",
        }
    return {
        "confusion_matrix": cm.tolist(),
        "labels": labels,
        "accuracy": round(float((y_pred == y_true).mean()), 4),
        "macro_f1": round(float(np.mean(f1)), 4),
        "macro_precision": round(float(np.mean(p)), 4),
        "macro_recall": round(float(np.mean(r)), 4),
        "per_class": per_class,
        "n": int(len(y_true)),
    }


def choose_confidence_threshold(oof_proba: np.ndarray, y_true: np.ndarray,
                                labels: list[str] = PLATFORMS,
                                wrong_cost: float = 3.0,
                                review_cost: float = 1.0) -> dict:
    """在开发集 OOF 上选最小置信度阈值：低于阈值转人工复核。

    代价假设（新媒体编辑岗位）：错判一个平台导致改稿+错失发布窗口，代价约为
    人工快速看一眼的 3 倍。review_cost 固定为 1，wrong_cost 可调。
    """
    best = None
    curve = []
    for tau in np.round(np.arange(0.34, 0.91, 0.01), 2):
        pmax = oof_proba.max(axis=1)
        pred = np.array(labels)[oof_proba.argmax(axis=1)]
        auto = pmax >= tau
        wrong_auto = int(((pred != y_true) & auto).sum())
        n_review = int((~auto).sum())
        cost = wrong_cost * wrong_auto + review_cost * n_review
        curve.append({"tau": float(tau), "auto_rate": round(float(auto.mean()), 4),
                      "wrong_auto": wrong_auto, "n_review": n_review, "cost": round(cost, 3)})
        # 同代价下偏向更保守（更高阈值）
        key = (cost, -float(tau))
        if best is None or key < best[0]:
            best = (key, float(tau), wrong_auto, n_review, float(auto.mean()), cost)
    _, tau, wrong_auto, n_review, auto_rate, cost = best
    return {
        "tau": tau,
        "cost_model": f"错判={wrong_cost}×人工复核成本({review_cost})；只在开发集 OOF 上挑选",
        "dev_auto_rate": round(auto_rate, 4),
        "dev_wrong_auto": wrong_auto,
        "dev_n_review": n_review,
        "dev_cost": round(cost, 3),
        "curve": curve,
    }


def apply_threshold(proba: np.ndarray, tau: float, labels: list[str] = PLATFORMS) -> np.ndarray:
    pmax = proba.max(axis=1)
    pred = np.array(labels)[proba.argmax(axis=1)].astype(object)
    pred[pmax < tau] = "人工复核"
    return pred


def group_audit(df: pd.DataFrame, proba: np.ndarray, labels: list[str] = PLATFORMS) -> list[dict]:
    """按题材、长度档、是否带话题做分组误差对比（one-vs-rest 宏平均）。"""
    pred = np.array(labels)[proba.argmax(axis=1)]
    y = df["platform"].values
    feats = build_feature_frame(df)

    def len_bin(n):
        return "短(≤15字)" if n <= 15 else ("中(16-25字)" if n <= 25 else "长(>25字)")

    dims = {
        "题材": df["topic"].astype(str).values,
        "标题长度档": feats["char_len"].apply(len_bin).values,
        "是否带#话题#": np.where(feats["has_hashtag"].values == 1, "带话题", "不带话题"),
    }
    rows = []
    for dim, vals in dims.items():
        for sub in sorted(set(vals)):
            mask = vals == sub
            if mask.sum() == 0:
                continue
            ys, ps = y[mask], pred[mask]
            fp_rates, fn_rates, f1s = [], [], []
            for c in labels:
                tp = int(((ys == c) & (ps == c)).sum())
                fp = int(((ys != c) & (ps == c)).sum())
                fn = int(((ys == c) & (ps != c)).sum())
                neg = int((ys != c).sum())
                pos = int((ys == c).sum())
                fp_rates.append(fp / neg if neg else 0.0)
                fn_rates.append(fn / pos if pos else 0.0)
                prec = tp / (tp + fp) if (tp + fp) else 0.0
                rec = tp / (tp + fn) if (tp + fn) else 0.0
                f1s.append(2 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
            rows.append({
                "审计维度": dim,
                "子群体": sub,
                "样本数": int(mask.sum()),
                "误报率_FP": round(float(np.mean(fp_rates)), 4),
                "漏报率_FN": round(float(np.mean(fn_rates)), 4),
                "Macro_F1": round(float(np.mean(f1s)), 4),
                "小样本提示": "样本<15，波动大，仅作参考" if mask.sum() < 15 else "",
            })
    return rows


def export_errors(df: pd.DataFrame, proba: np.ndarray, labels: list[str] = PLATFORMS) -> pd.DataFrame:
    """导出全部误判样本与可核查线索；错因分类须由人工复核后填写，不自动编造。"""
    pred = np.array(labels)[proba.argmax(axis=1)]
    pmax = proba.max(axis=1)
    feats = build_feature_frame(df)
    out = pd.DataFrame({
        "sample_id": df["sample_id"],
        "news_id": df["news_id"],
        "题材": df["topic"],
        "真实平台": df["platform"],
        "预测平台": pred,
        "预测置信度": np.round(pmax, 3),
        "标题": df["title"],
        "字数": feats["char_len"],
        "带话题": feats["has_hashtag"],
        "emoji数": feats["emoji_cnt"],
        "感叹号数": feats["excl_cnt"],
        "口语词数": feats["oral_cnt"],
        "悬念词数": feats["suspense_cnt"],
    })
    err = out[out["真实平台"] != out["预测平台"]].copy()
    err["人工复核错因分类"] = ""  # 留给人工填写
    err["人工复核结论"] = ""
    return err.sort_values("预测置信度", ascending=False).reset_index(drop=True)
