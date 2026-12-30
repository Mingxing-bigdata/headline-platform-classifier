"""把本地两个真实提交推到新建 GitHub 公开仓库，并建 Issue 与数据 PR。

用法（在自己终端运行，PAT 不回显、不落盘）：
    python src/github_setup.py
    python src/github_setup.py --collaborators 组员GitHub用户名1,组员GitHub用户名2

带 --collaborators 会同时向两位组员发出 Write 权限邀请，对方接受后即可建分支、提 PR。
PAT 需要 classic token 并勾选 repo 权限：https://github.com/settings/tokens/new
网络走 GitHub API（api.github.com），不要求 github.com 主站可达。
"""

import argparse
import base64
import getpass
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OWNER = "Mingxing-bigdata"
REPO = "headline-platform-classifier"
API = "https://api.github.com"

TOKEN = ""


def git(*args):
    r = subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
        encoding="utf-8", errors="replace", check=True,
    )
    return r.stdout.strip()


def api(method, path, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        API + path, data=data, method=method,
        headers={
            "Authorization": "Bearer " + TOKEN,
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "headline-platform-classifier-setup",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = r.read().decode("utf-8", "ignore")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "ignore")[:400]
        raise RuntimeError(f"{method} {path} -> HTTP {e.code}: {msg}") from None


def ensure_repo():
    try:
        info = api("GET", f"/repos/{OWNER}/{REPO}")
        print(f"复用已有仓库：{info['html_url']}")
        return info
    except RuntimeError as e:
        if "HTTP 404" not in str(e):
            raise
    info = api("POST", "/user/repos", {
        "name": REPO,
        "description": "同一新闻标题跨平台归属分类器（公众号/微博/小红书）课程实验仓库",
        "private": False,
        "auto_init": True,
        "has_issues": True,
    })
    print(f"已创建公开仓库：{info['html_url']}")
    return info


def ensure_nonempty_repo():
    """GitHub 不允许向空仓库写 git blob，先用一个占位提交把仓库激活。"""
    try:
        api("GET", f"/repos/{OWNER}/{REPO}/git/refs/heads/main")
        return
    except RuntimeError as e:
        empty = "HTTP 404" in str(e) or (
            "HTTP 409" in str(e) and "Git Repository is empty" in str(e)
        )
        if not empty:
            raise
    print("仓库当前为空，先建占位提交激活 Git 数据接口……")
    payload = {
        "message": "init: 激活空仓库",
        "content": base64.b64encode(b"\n").decode("ascii"),
    }
    try:
        api("PUT", f"/repos/{OWNER}/{REPO}/contents/.gitkeep", {**payload, "branch": "main"})
    except RuntimeError as e:
        if "HTTP 422" not in str(e):
            raise
        api("PUT", f"/repos/{OWNER}/{REPO}/contents/.gitkeep", payload)


def ensure_labels():
    for name, color in [
        ("data", "0e8a16"), ("model", "1d76db"),
        ("audit", "d93f0b"), ("revision", "6f42c1"),
    ]:
        try:
            api("POST", f"/repos/{OWNER}/{REPO}/labels", {"name": name, "color": color})
        except RuntimeError as e:
            if "HTTP 422" not in str(e):
                raise


def local_commits():
    """按时间正序返回本地 main 与数据分支上的两个提交。"""
    raw = git("log", "--reverse", "--format=%H%x1f%T%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%B%x1e", "--all")
    out = []
    for block in raw.split("\x1e"):
        block = block.strip("\n")
        if not block:
            continue
        parts = block.split("\x1f", 10)
        if len(parts) < 10:
            continue
        sha, tree, parents, an, ae, ai, cn, ce, ci, msg = parts[:10]
        out.append({
            "sha": sha, "tree": tree, "parents": parents.split(),
            "author": {"name": an, "email": ae, "date": ai},
            "committer": {"name": cn, "email": ce, "date": ci},
            "message": msg.rstrip("\n") + "\n",
        })
    return out


def push_commits(commits):
    blob_cache = {}

    def upload_blob(sha, mode, path):
        if sha in blob_cache:
            return blob_cache[sha]
        content = subprocess.run(
            ["git", "cat-file", "blob", sha], cwd=REPO_ROOT,
            capture_output=True, check=True,
        ).stdout
        payload = {"content": base64.b64encode(content).decode("ascii"), "encoding": "base64"}
        res = api("POST", f"/repos/{OWNER}/{REPO}/git/blobs", payload)
        blob_cache[sha] = res["sha"]
        return res["sha"]

    sha_map = {}
    for c in commits:
        entries = []
        for line in git("ls-tree", "-r", c["sha"]).splitlines():
            meta, path = line.split("\t", 1)
            mode, typ, sha = meta.split()
            if typ != "blob":
                continue
            entries.append({
                "path": path, "mode": mode, "type": "blob",
                "sha": upload_blob(sha, mode, path),
            })
        tree = api("POST", f"/repos/{OWNER}/{REPO}/git/trees", {"tree": entries})
        parents = [sha_map.get(p, p) for p in c["parents"]]
        new_commit = api("POST", f"/repos/{OWNER}/{REPO}/git/commits", {
            "message": c["message"],
            "tree": tree["sha"],
            "parents": parents,
            "author": c["author"],
            "committer": c["committer"],
        })
        sha_map[c["sha"]] = new_commit["sha"]
        print(f"已写入提交 {new_commit['sha'][:7]}：{c['message'].splitlines()[0]}")

    refs = {
        "main": sha_map[git("rev-parse", "main")],
        "data/wechat-300": sha_map[git("rev-parse", "data/wechat-300")],
    }
    for name, sha in refs.items():
        path = f"/repos/{OWNER}/{REPO}/git/refs/heads/{name}"
        try:
            api("GET", path)
            # force 仅用于把 main 从占位提交切回本地真实根提交，不留多余历史
            api("PATCH", path, {"sha": sha, "force": True})
        except RuntimeError as e:
            if "HTTP 404" not in str(e):
                raise
            api("POST", f"/repos/{OWNER}/{REPO}/git/refs", {"ref": "refs/heads/" + name, "sha": sha})
        print(f"分支 {name} -> {sha[:7]}")
    return refs


def create_issues():
    specs = [
        {
            "title": "[数据] 公众号300条娱乐标题采集与清洗",
            "labels": ["data"],
            "assignee": OWNER,
            "body": """负责人：王茗馨（GitHub：Mingxing-bigdata）
承担平台 / 条数：公众号 300 条

## 这次要做什么
用腾讯元宝微信公众号文章公开检索页，按 16 个娱乐向关键词逐批抓取真实公众号标题，按模板 8 列落表，记录采集与清洗日志，不收录发布后互动数据。

## 数据口径自查
- 分析单元：一行对应一条实际发布的标题
- 预测时刻能拿到的字段只有标题本身，不含点赞、阅读、评论、转发、收藏、完播
- 去重口径：`(news_id, platform)` 唯一；同一新闻不同平台标题相同则保留
- 脱敏：不含昵称、用户 ID、主页链接、联系方式、Cookie
- 采集与清洗记录：`data/raw_fetch/采集日志_公众号.md`，脚本 `src/collect_wechat.py`、`src/build_dataset.py`

## 完成情况
原始 374 条 → 清洗后 300 条。剔除：非娱乐/广告招聘交通攻略 20 条、标题长度越界 11 条、完全重复 24 条、同新闻多号转载近重复 15 条。
日期范围：2025-03-28 至 2026-12-29，随机抽查 18 条确认均为真实娱乐类公众号标题。

## 关联 PR
见本 Issue 关联的 `data/wechat-300` 分支 PR。""",
        },
        {
            "title": "[建模] 防泄漏分组切分与三档阶梯评测",
            "labels": ["model"],
            "body": """负责人：[待认领，由本组成员填写]

## 这次要做什么
把三平台各 300 条合并为 `data/titles.csv`，按 `news_id` 分组切出锁死测试集，跑 `python run_eval.py` 得到三档阶梯对照、混淆矩阵、Precision/Recall/Macro-F1 与阈值取舍。

## 防泄漏核对
- 切分按 `news_id` 分组，开发调试集与锁死测试集隔离
- `outputs/split_manifest.json` 生成后不对着测试集调参
- 预测输入 X 只含标题与从标题现算的发布前特征
- 阈值只在开发集 OOF 上按错判代价选取

## 完成情况
[三平台数据齐备后填写真实指标，不得虚构]""",
        },
        {
            "title": "[审计] 分组误差审计、错例复核与20条盲测",
            "labels": ["audit"],
            "body": """负责人：[待认领，由本组成员填写]

## 这次要做什么
按题材/表达风格等维度对比子群体误报率与漏报率；人工抽查至少 20 条误判补错因分类；组织 20 条纯人工 vs 模型辅助盲测并保留带时间戳原始凭证。

## 完成情况
[盲测现场完成后填写，不得以补编记录代替]""",
        },
        {
            "title": "[修订] 12月31日汇报后修订合入终版",
            "labels": ["revision"],
            "body": """记录人：[待填]

12 月 31 日课堂汇报收到的修改意见逐条记在下面，2027 年 1 月 1 日 18:00 前通过修订 PR 合入终版。

[汇报后补填]""",
        },
    ]
    existing = {}
    for it in api("GET", f"/repos/{OWNER}/{REPO}/issues?state=all&per_page=100"):
        if "title" in it:
            existing[it["title"]] = it
    numbers = []
    for s in specs:
        if s["title"] in existing:
            it = existing[s["title"]]
            numbers.append(it["number"])
            print(f"复用 Issue #{it['number']}：{it['title']}")
            continue
        issue = api("POST", f"/repos/{OWNER}/{REPO}/issues", s)
        numbers.append(issue["number"])
        print(f"Issue #{issue['number']}：{issue['title']} -> {issue['html_url']}")
    return numbers


def create_pr(data_issue_no):
    for p in api("GET", f"/repos/{OWNER}/{REPO}/pulls?state=all&per_page=100"):
        if p["head"]["ref"] == "data/wechat-300" and p["base"]["ref"] == "main":
            print(f"复用 PR #{p['number']}：{p['html_url']}")
            return p
    body = f"""Closes #{data_issue_no}

## 作者与分工
作者：王茗馨（GitHub：Mingxing-bigdata）
承担的工作：公众号 300 条娱乐向标题采集、去重清洗、脱敏落表与采集日志

## 改了什么，为什么这么改
把公开检索页逐批抓到的原始 374 条，剔除非娱乐/广告招聘 20 条、长度越界 11 条、完全重复 24 条、同新闻多号转载近重复 15 条后，按模板 8 列写入 `data/公众号.csv`，收集人统一写「王茗馨」。同时提交 `data/raw_fetch/` 下的原始批次记录与采集清洗日志，以及可复跑脚本 `src/collect_wechat.py`、`src/build_dataset.py`。

相比初版否决的方案：
1. 没有用点赞、阅读、转发等传播表现做标签或特征，本选题 y 是标题实际发布平台，属于发布时元数据，互动指标入模属于目标泄漏；
2. 没有直接把同一条新闻被多个公众号转载的近重复标题全部删掉，只按 `(news_id, platform)` 唯一键和同源近重复去重，保留不同写法，避免人为抹平风格差异；
3. 没有把公众号名以外的账号昵称、主页链接或 Cookie 存进表，防止隐私与违规凭证入库。

## 复算与防泄漏核对
- [x] `python run_eval.py --data data/公众号.csv` 已被防误用保护拦截（单平台不跑三分类），待三平台齐备后一键复算
- [x] 预测输入 X 不含发布后互动字段
- [x] 切分按 `news_id` 分组，`outputs/split_manifest.json` 尚未生成，不存在对着测试集调参
- [x] 无 API Key、Cookie、账号密码、个人隐私、模型权重或无关大文件

## 互审意见（3 人组）
请在 PR 页面留至少一条围绕数据质量、切分、指标或公平性的实质意见，例如核验 `news_id` 唯一性、日期跨度是否过于集中、娱乐题材采样是否单一。"""
    pr = api("POST", f"/repos/{OWNER}/{REPO}/pulls", {
        "title": "data: 补入公众号300条娱乐标题及采集清洗日志",
        "head": "data/wechat-300",
        "base": "main",
        "body": body,
    })
    print(f"PR #{pr['number']}：{pr['html_url']}")
    return pr


def invite_collaborators(names):
    """给组员发 Write 权限邀请，对方接受后可直接建分支和提 PR。"""
    for name in names:
        try:
            api("PUT", f"/repos/{OWNER}/{REPO}/collaborators/{name}", {"permission": "push"})
            print(f"已向 {name} 发送 Write 权限邀请，对方需在 GitHub 通知中接受")
        except RuntimeError as e:
            print(f"邀请 {name} 失败：{e}", file=sys.stderr)


def main():
    global TOKEN
    ap = argparse.ArgumentParser()
    ap.add_argument("--collaborators", default="", help="逗号分隔的组员 GitHub 用户名，可选")
    args = ap.parse_args()
    collabs = [x.strip() for x in args.collaborators.split(",") if x.strip()]

    print("GitHub 仓库一键搭建（公开仓库：" + OWNER + "/" + REPO + "）")
    print("需要 classic PAT（勾选 repo），只在当前终端输入，不回显、不写入任何文件。")
    TOKEN = getpass.getpass("PAT> ").strip()
    if not TOKEN.startswith("ghp_"):
        print("未检测到有效的 ghp_ 开头 classic PAT，已退出。", file=sys.stderr)
        return 1
    user = api("GET", "/user")
    print("认证账号：" + user["login"])
    ensure_repo()
    ensure_nonempty_repo()
    if collabs:
        invite_collaborators(collabs)
    ensure_labels()
    push_commits(local_commits())
    numbers = create_issues()
    create_pr(numbers[0])
    print("\n完成。仓库地址：https://github.com/" + OWNER + "/" + REPO)
    return 0


if __name__ == "__main__":
    sys.exit(main())
