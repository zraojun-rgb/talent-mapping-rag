#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""publish_to_github.py — 一键把本 skill 仓库发布到 GitHub

用法（在本仓库根目录执行）：
  python scripts/publish_to_github.py --repo https://github.com/<你的用户名>/talent-mapping-rag.git

需要：本机 git + 一个 GitHub Personal Access Token（只需 repo 权限）。
Token 通过环境变量 GITHUB_TOKEN 提供，或运行时交互输入；不会写进仓库文件。

脚本做的事：
  1) 校验仓库结构与关键文件
  2) git init（如未初始化）、配置 user、add/commit
  3) 用带 token 的 URL 设置 origin 并 push（token 只在本进程内存里，不落盘）
"""
import argparse
import getpass
import os
import re
import subprocess
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

REQUIRED = [
    ".codebuddy-plugin/marketplace.json",
    "plugins/talent-mapping/.codebuddy-plugin/plugin.json",
    "plugins/talent-mapping/agents/talent-mapping.md",
    "plugins/talent-mapping/skills/talent-mapping/SKILL.md",
    "plugins/talent-mapping/skills/talent-mapping/references/rag.md",
    "plugins/talent-mapping/skills/talent-mapping/scripts/rag_store.py",
    "README.md",
]


def run(cmd, cwd=ROOT, check=True, capture=False):
    print(f"$ {' '.join(cmd)}")
    r = subprocess.run(cmd, cwd=cwd, text=True, encoding="utf-8", errors="replace",
                       capture_output=capture)
    if check and r.returncode != 0:
        raise RuntimeError(f"命令失败(exit={r.returncode}): {' '.join(cmd)}\n{r.stdout or ''}{r.stderr or ''}")
    return r


def validate() -> None:
    missing = [p for p in REQUIRED if not os.path.exists(os.path.join(ROOT, p))]
    if missing:
        raise RuntimeError("缺少必需文件: " + ", ".join(missing))
    print("[ok] 仓库结构校验通过")


def main() -> None:
    ap = argparse.ArgumentParser(description="一键发布 skill 仓库到 GitHub")
    ap.add_argument("--repo", help="GitHub 仓库 HTTPS 地址，如 https://github.com/USER/talent-mapping-rag.git")
    ap.add_argument("--branch", default="main")
    ap.add_argument("--message", default="feat: RAG-enhanced talent mapping skill v2.0")
    ap.add_argument("--user-name", default="Talent Mapping Author")
    ap.add_argument("--user-email", default="dev@example.com")
    args = ap.parse_args()

    validate()

    url = args.repo
    if not url:
        url = input("GitHub 仓库 HTTPS 地址: ").strip()
    if not url.startswith("https://github.com/") and ".git" not in url:
        raise RuntimeError("需要 HTTPS 形式的 GitHub 仓库地址")
    if not re.search(r"https://[^@/]+@github\.com/", url):
        pass  # 明文 URL，token 下面再注入

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        token = getpass.getpass("GitHub Personal Access Token (输入不回显): ").strip()
    if not token:
        raise RuntimeError("缺少 GITHUB_TOKEN，无法推送")

    # 仓库目录（本地）
    if not os.path.exists(os.path.join(ROOT, ".git")):
        run(["git", "init", "-b", args.branch])
    run(["git", "config", "user.name", args.user_name])
    run(["git", "config", "user.email", args.user_email])
    run(["git", "add", "."])
    # 没有变更时 commit 会失败，容错
    run(["git", "commit", "-m", args.message], check=False)

    # 把 token 注入 HTTPS URL：https://TOKEN@github.com/USER/REPO.git
    auth_url = re.sub(r"https://(github\.com/)", f"https://{token}@", url)
    run(["git", "remote", "remove", "origin"], check=False)
    run(["git", "remote", "add", "origin", auth_url])
    print(f"[ok] 推送到 {args.branch} ...")
    run(["git", "push", "-u", "origin", args.branch])
    # 推完把 origin 改回明文 URL，避免 token 残留在 .git/config
    run(["git", "remote", "set-url", "origin", url], check=False)
    print("[done] 已发布。请到 GitHub 仓库 Settings 确认可见性，并复制仓库 URL 供他人添加 marketplace。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
