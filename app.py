"""Streamlit 轻量演示：输入一条标题 → 像哪个平台 → 哪儿不像 → 想发到别的平台怎么改。

运行：streamlit run app.py
"""

import sys
from pathlib import Path

import joblib
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from diagnostics import diagnose, format_report, rewrite_guide
from model import PLATFORMS

ROOT = Path(__file__).resolve().parent
BUNDLE_PATH = ROOT / "outputs" / "model_bundle.joblib"

st.set_page_config(page_title="标题判平台 · 新媒体编辑辅助", page_icon="📰", layout="wide")
st.title("同一条新闻，标题像发在哪个平台？")
st.caption("输入一条标题 → ① 它最像发在哪个平台 ② 哪儿不太像 ③ 想改发到别的平台怎么改")
st.caption("公众号 / 微博 / 小红书 三分类 · 只看标题本身（发布前拿得到的信息）· 不读点赞评论等互动数据")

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
            st.subheader(f"哪儿不像（和「{res['predicted']}」的常见写法比）")
            for g in res["fit_notes"]:
                st.write("•", g)

        st.markdown("### 想改发到另外两个平台？照着下面的清单改")
        st.caption("「平台常见」来自我们训练集里该平台标题的统计，只是写法参考；不改事实、不保证流量，最后还要编辑拍板。")
        for p in [x for x in PLATFORMS if x != res["predicted"]]:
            with st.container(border=True):
                st.markdown(f"#### 改发到「{p}」")
                guide = rewrite_guide(title.strip(), p, bundle["stats"])
                st.table(pd.DataFrame(guide["steps"]))
                if guide["template"]:
                    st.caption(guide["template"])

        with st.expander("训练集里三个平台一般怎么写（模型就是靠这些差别来猜的）"):
            st.caption("这是模型学习用的那 720 条（开发集）里各平台的平均写法，不是你这句的分数。比如三平台字数中位数差很多——短句更像小红书，长句更像公众号。")
            stat_rows = []
            for p in PLATFORMS:
                s = bundle["stats"].get(p, {})
                if s:
                    stat_rows.append({
                        "平台": p, "条数": s["n"],
                        "字数中位数": s["char_len_median"],
                        "常见字数(25%–75%)": f"{s['char_len_q25']:.0f}–{s['char_len_q75']:.0f}",
                        "带#话题#比例": f"{s['hashtag_rate'] * 100:.0f}%",
                        "带emoji比例": f"{s['emoji_rate'] * 100:.0f}%",
                        "口语词平均": s["oral_mean"], "悬念词平均": s["suspense_mean"],
                    })
            st.table(pd.DataFrame(stat_rows))
        with st.expander("完整文字版结果（命令行里也是这个）"):
            st.code(format_report(res), language="text")
        st.caption(res["disclaimer"])

st.divider()
with st.expander("批量预测（一次判很多条标题用，演示时不用管）"):
    st.caption("如果你有一张 CSV 表格，里面一列叫 title 或 标题，可以一次把所有标题都判一遍并下载结果。平常演示只用上面那个输入框就行。")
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
