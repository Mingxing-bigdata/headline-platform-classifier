---
name: 建模与阶梯评测
about: 对应防泄漏切分、三档阶梯对照、指标与阈值取舍
title: "[建模] "
labels: model
assignees: ''
---

负责人：

## 这次要做什么
（改特征、改模型、改切分或改阈值，写明改哪一处）

## 防泄漏核对
- 切分方式：按 `news_id` 分组，开发调试集与锁死测试集隔离
- `outputs/split_manifest.json` 是否保持不变（若改动须写明理由，不得对着测试集调参）
- 预测输入 X 只含标题与从标题现算的发布前特征
- 阈值只在开发集 OOF 上选，测试集只评一次

## 评测记录
三档对照、混淆矩阵、Precision / Recall / Macro-F1 由 `python run_eval.py` 复算，结果写进 `outputs/eval_summary.json` 与报告：
开发集 5 折 Macro-F1 均值±标准差：
锁死测试集 Macro-F1（分子分母 / 条数）：
阈值与错判代价说明：

## 相比初版否决了什么
（现场抽问会问这条，写清试过但没采用的方案和原因）

## 关联提交或 PR
