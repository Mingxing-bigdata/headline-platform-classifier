"""Streamlit 轻量演示：输入一条标题，看平台判断、风格偏离与改稿方向。

运行：streamlit run app.py
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from diagnostics import diagnose, format_report
from model import PLATFORMS

ROOT = Path(__file__).resolve().parent
BUNDLE_PATH = ROOT / "outputs" / "model_bundle.joblib"

st.set_page_config(page_title="标题判平台 · 新媒体编辑辅助", page_icon="📰", layout="wide")
st.title("同一条新闻，标题像发在哪个平台？")
st.caption("公众号 / 微博 / 小红书 三分类 · 仅用发布前可拿到的标题信息 · 不读互动数据")

if not BUNDLE_PATH.exists():
    st.warning("尚未训练模型。请先把 900 条脱敏标题保存为 data/titles.csv，再运行 python run_eval.py。")
    st.stop()

bundle = joblib.load(BUNDLE_PATH)

title = st.text_area("输入一条标题", "谁懂啊！这部剧大结局我哭了一整晚😭", height=90)
if st.button("判断并诊断", type="primary"):
    if not title.strip():
        st.error("请输入标题")
    else:
        res = diagnose(title.strip(), bundle)
        col1, col2 = st.columns([1, 1])
        with col1:
            st.subheader("判断结果")
            st.metric("最像的平台", res["predicted"], f"置信度 {res['confidence']:.3f}")
            st.bar_chart(pd.Series(res["proba"]))
            if res["needs_review"]:
                st.warning(f"置信度低于开发集选定阈值 {res['threshold']}，建议转人工复核。")
        with col2:
            st.subheader("哪儿不像")
            for g in res["fit_notes"]:
                st.write("•", g)
            st.subheader("改投其他平台的方向")
            for p, hints in res["rewrite_hints"].items():
                st.markdown(f"**{p}**：" + "；".join(hints))
        with st.expander("训练集中各平台写法统计（发布前特征）"):
            stat_rows = []
            for p in PLATFORMS:
                s = bundle["stats"].get(p, {})
                if s:
                    stat_rows.append({
                        "平台": p, "样本数": s["n"],
                        "字数中位数": s["char_len_median"],
                        "字数区间(25%-75%)": f"{s['char_len_q25']:.0f}–{s['char_len_q75']:.0f}",
                        "带话题比例": f"{s['hashtag_rate'] * 100:.0f}%",
                        "带emoji比例": f"{s['emoji_rate'] * 100:.0f}%",
                        "口语词均值": s["oral_mean"], "悬念词均值": s["suspense_mean"],
                    })
            st.table(pd.DataFrame(stat_rows))
        with st.expander("完整文本输出"):
            st.code(format_report(res), language="text")
        st.caption(res["disclaimer"])

st.divider()
st.subheader("批量预测（盲测/批量改稿用）")
up = st.file_uploader("上传含 title 或 标题 列的 CSV", type=["csv"])
if up is not None:
    df = pd.read_csv(up, encoding="utf-8-sig")
    col = "title" if "title" in df.columns else ("标题" if "标题" in df.columns else None)
    if col is None:
        st.error("需要 title 或 标题 列")
    else:
        res = [diagnose(t, bundle) for t in df[col].astype(str)]
        out = df.copy()
        out["模型建议"] = [r["predicted"] for r in res]
        out["模型建议置信度"] = [r["confidence"] for r in res]
        out["哪儿不像"] = ["；".join(r["fit_notes"]) for r in res]
        st.dataframe(out)
        st.download_button("下载预测结果 CSV", out.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig"),
                           "batch_predict.csv", "text/csv")
