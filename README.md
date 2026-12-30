# 同一新闻标题跨平台归属分类器（公众号 / 微博 / 小红书）

对标新媒体编辑：输入一条标题，判断它更像发在哪个平台，指出「哪儿不像」，并给出改投其他平台的方向。

## 对标岗位与招聘依据

选题审批对应的真实岗位：新媒体编辑运营（成都杂志铺信息技术有限公司，成都，智联招聘）
https://www.zhaopin.com/jobdetail/CC679000020J40976412108.htm

该职位 JD 要求负责微信公众号、小红书、微博等平台的内容策划与发布，「优化标题、封面、发布时间和运营策略」，并「能根据不同平台调性完成内容创作」，接受优秀应届毕业生。本分类器针对的就是这一步：发稿前输入一条标题，判断更像哪个平台、指出「哪儿不像」，给出改投其他平台的方向；把握不足就转人工，不替编辑拍板。

## 一键复现

```bash
pip install -r requirements.txt
python run_eval.py
```

一条命令复算出：三档阶梯对照 + 仅文本消融、5 折开发集 Macro-F1 均值±标准差、锁死测试集混淆矩阵与各类 Precision/Recall/F1（含分子分母）、阈值与人工分流、分组误差审计、错例清单、20 条盲测匿名样本与打分模板，并保存模型供小工具调用。固定随机种子 `42`。

只验证代码能否跑通（合成数据，指标**不可**写进报告）：

```bash
python run_eval.py --demo
```

小工具（需已有 `outputs/model_bundle.joblib`，即先跑过 `run_eval.py`）：

```bash
python cli_predict.py "谁懂啊！这部剧大结局我哭了一整晚😭"
streamlit run app.py     # 交互演示：判平台 + 哪儿不像 + 想改发到别的平台怎么改
```

## 当前结果（真实 900 条，`data/titles.csv`）

- 有效样本 900 条 / 900 条新闻（三平台各 300）；开发集 720 条、锁死测试集 180 条（公众号 60 / 微博 67 / 小红书 53）
- 锁死测试集 Macro-F1：最笨基线 0.1516 → 仅格式上下文 0.8077 → 格式上下文+文本 0.8869 → **仅标题文本（最终方案）0.9115**
- 最终方案（仅标题文本）混淆矩阵与各类 P/R/F1 见 `outputs/指标汇总.md`；阈值 τ=0.43（开发集选定），测试集自动判 176 条（准确率 0.915）、转人工 4 条
- 20 条人工盲测：纯人工 9/20（45%）→ 看建议后 9/20（45%），B04 盲信、B06 纠偏；详见 `outputs/盲测人工对照_结果说明.md`
- 局限：三平台各自独立采样、不配对同一新闻（900 个 `news_id` 互不重复）；小红书日期由原显示时间按采集日折算；题材/年份分布三平台不一致

## 数据怎么放

三平台数据已合并为 `data/titles.csv`（UTF-8，列名见 `data/titles_template.csv`）：

`sample_id, news_id, platform, title, publish_date, topic, source_note, collector`

| 平台 | 条数 | 文件 | 收集人 |
| --- | :---: | --- | --- |
| 公众号 | 300 | `data/公众号.csv` | 王茗馨 |
| 微博 | 300 | `data/微博.csv` | 丽莎 |
| 小红书 | 300 | `data/小红书.csv`（8 列脱敏版） | 步文萱 |

- `news_id`：每条标题的唯一编号；各平台独立采集、不做同一新闻配对，平台前缀区分：公众号 `N0001–N0300`、微博 `WB0001–WB0300`、小红书 `XHS0001–XHS0300`
- `platform`：`公众号` / `微博` / `小红书`（这就是标签 y）
- `title`：标题原文，脱敏后
- `topic`：题材，用于分组误差审计（三平台口径不完全统一）
- 严禁出现点赞、阅读、评论、转发、收藏、完播等列；脚本扫描到会直接报错中断

采集日志：公众号 `data/raw_fetch/采集日志_公众号.md`、微博 `data/raw_fetch/采集日志_微博.md`（小红书日志待补）。

## 为什么按 `news_id` 分组切分

初版设计是「同一新闻在三个平台各有一条标题、共用同一个 `news_id`」，按 `news_id` 分组切分可防止同一事件同时进训练和测试。**实际口径**是三平台各自独立采集 300 条、不配对同一新闻，900 条对应 900 个不同的 `news_id`，因此按 `news_id` 分组切分实质等于按条目分组随机切 20%：

- `GroupShuffleSplit`（seed=42，test_size=0.2）切出 180 条作为**锁死测试集**，清单写入 `outputs/split_manifest.json`，后续运行只读复用；
- 剩下 720 条为开发集，内部 5 折 `GroupKFold` 仍按 `news_id` 分组，用于选模型和阈值；
- 阈值只在开发集 OOF 概率上按「错判代价 = 3 × 人工复核代价」挑选，锁死测试集定稿后只评一次。

## 目录

| 路径 | 用途 |
| --- | --- |
| `DATA_CARD.md` / `MODEL_CARD.md` / `REFORMS精简自查清单.md` | 研究包简表与提交前自查 |
| `data/titles.csv` | 三平台合并后的 900 条脱敏标题 |
| `outputs/指标汇总.md` | 一键复现结果汇总（人读） |
| `outputs/eval_summary.json` | 完整评测结果（机读） |
| `outputs/分组误差审计.csv` / `outputs/错例清单_待人工复核.csv` | 分组审计与错例清单 |
| `outputs/blind_test_20_匿名样本.csv` 等 | 20 条盲测匿名样本、打分模板、已填写记录与对比 |
| `outputs/evidence/` | 盲测原始记录与带时间戳截图 |
| `run_eval.py` | 一键复现主脚本 |
| `src/features.py` | 24 项发布前结构特征（纯标题，零泄漏） |
| `src/model.py` | 校验、分组切分、三档+消融、阈值、指标、分组审计、错例导出 |
| `src/diagnostics.py` | 「哪儿不像」风格偏离诊断、改投方向与改稿清单 |
| `src/blind_test.py` | 20 条匿名抽样、打分模板与结果对比 |
| `cli_predict.py` / `app.py` | 命令行与 Streamlit 小工具 |

## 20 条盲测怎么做（必须现场留凭证）

1. 跑完 `run_eval.py` 后，把 `outputs/blind_test_20_匿名样本.csv` 发给测试者，答案在 `blind_test_20_答案对照.csv`，**不要提前打开答案**；
2. 测试者先纯人工判断每条平台并计时，填进 `blind_test_打分记录模板.csv` 的「纯人工判断 / 纯人工耗时_秒 / 记录时间戳」；
3. 再用 `python cli_predict.py --batch outputs/blind_test_20_匿名样本.csv --out outputs/blind_test_模型建议.csv` 得到模型建议，填入模板余下列，记录是否纠偏或被带偏；
4. 现场截取带时间戳的 Excel/表单照片存到 `outputs/evidence/`；
5. 另存记录为 `outputs/blind_test_20_已填写记录.csv`，运行 `python run_eval.py --blind-compare` 得到准确率与耗时对比。空表不会出结论，禁止补编。

本次已完成：结果见 `outputs/盲测人工对照_结果说明.md`、`outputs/blind_test_compare.json`。

## 错例复核

`outputs/错例清单_待人工复核.csv` 列出锁死测试集全部误判及结构线索。已完成 20 条错例复核（16 条锁死测试集误判 + 4 条开发集 OOF 错例），见 `outputs/错例复核_20条.csv`（含错因分类与结论）；锁死测试集 16 条同步填入 `outputs/错例清单_待人工复核.csv`。

## 依赖

见 `requirements.txt`。模型为字符 n-gram TF-IDF + 逻辑回归，不需要下载预训练权重，离线可跑。
