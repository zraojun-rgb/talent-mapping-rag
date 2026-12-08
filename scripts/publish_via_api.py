#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""publish_via_api.py — 用 GitHub REST API 全自动创建仓库并上传整个技能包

无需 git、无需 gh CLI、无需你预先在网页建仓库。只凭一个经典 PAT（repo 权限）：
  1) GET  /user                       拿你的用户名
  2) GET  /repos/{owner}/{repo}       仓库已存在则复用，否则 POST 创建（auto_init 确保有默认分支）
  3) 遍历本地目录，逐个 PUT /repos/{owner}/{repo}/contents/{path} 上传文件

用法：
  python scripts/publish_via_api.py --token ghp_xxxx
  # 或
  GITHUB_TOKEN=ghp_xxxx python scripts/publish_via_api.py

可选参数：
  --repo-name talent-mapping-rag    仓库名（默认 talent-mapping-rag）
  --description "..."               仓库描述
  --private                         建私有仓库（默认公开）
  --dry-run                         只列要上传的文件，不联网、不写入
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

API = "https://api.github.com"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules"}
SKIP_FILES = {".DS_Store", "Thumbs.db"}
SKIP_EXT = {".pyc", ".db", ".db-wal", ".db-shm"}


class GitHubAPIError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"HTTP {code}: {message}")
        self.code = code
        self.message = message


def api(method: str, path: str, token: str, data: dict | None = None) -> dict:
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "TalentMappingSkill-Publisher/1.0",
    }
    body = None
    if data is not None:
        body = json.dumps(data).encode("utf-8")
        headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(5):  # 重试瞬时 SSL / 连接断连
        req = urllib.request.Request(API + path, data=body, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode("utf-8", "replace")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")
            try:
                detail = json.loads(detail).get("message", detail)
            except Exception:
                pass
            if e.code in (429, 500, 502, 503) and attempt < 4:
                time.sleep(2 ** attempt)
                last = GitHubAPIError(e.code, str(detail)[:400])
                continue
            raise GitHubAPIError(e.code, str(detail)[:400])
        except (urllib.error.URLError, OSError) as e:
            last = GitHubAPIError(0, f"网络错误: {e}")
            if attempt < 4:
                time.sleep(2 ** attempt)
                continue
    raise last


def collect_files() -> list[tuple[str, str]]:
    """返回 [(相对路径(正斜杠), 绝对路径), ...]"""
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for fn in filenames:
            if fn in SKIP_FILES or os.path.splitext(fn)[1].lower() in SKIP_EXT:
                continue
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace("\\", "/")
            out.append((rel, full))
    return sorted(out)


def main() -> None:
    ap = argparse.ArgumentParser(description="全自动创建 GitHub 仓库并上传技能包")
    ap.add_argument("--token", default=os.environ.get("GITHUB_TOKEN", ""))
    ap.add_argument("--repo-name", default="talent-mapping-rag")
    ap.add_argument("--description", default="RAG-enhanced headhunter-style talent sourcing & mapping skill (embodied AI / VLA specialized).")
    ap.add_argument("--private", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    files = collect_files()
    if args.dry_run:
        print(f"[dry-run] 将上传 {len(files)} 个文件：")
        for rel, _ in files:
            print("  ", rel)
        return

    if not args.token:
        print("[error] 缺少 token：用 --token 或环境变量 GITHUB_TOKEN 提供", file=sys.stderr)
        sys.exit(1)

    print("[1/3] 获取 GitHub 用户 ...")
    me = api("GET", "/user", args.token)
    owner = me.get("login", "")
    if not owner:
        raise GitHubAPIError(0, "未能获取用户名，token 可能无效")
    print(f"      用户: {owner}")

    print(f"[2/3] 确保仓库 {owner}/{args.repo_name} 存在 ...")
    try:
        repo = api("GET", f"/repos/{owner}/{args.repo_name}", args.token)
        print(f"      仓库已存在，复用: {repo['html_url']}")
    except GitHubAPIError as e:
        if e.code != 404:
            raise
        repo = api("POST", "/user/repos", args.token, {
            "name": args.repo_name,
            "description": args.description,
            "private": args.private,
            "auto_init": True,
        })
        print(f"      已创建新仓库: {repo['html_url']}")

    branch = repo.get("default_branch", "main")

    print(f"[3/3] 上传 {len(files)} 个文件（分支 {branch}）...")
    ok = 0
    failed = []
    for i, (rel, full) in enumerate(files, 1):
        with open(full, "rb") as fh:
            content = base64.b64encode(fh.read()).decode("ascii")
        payload = {
            "message": f"add {rel}",
            "content": content,
            "branch": branch,
        }
        encoded_path = urllib.parse.quote(rel, safe="/")
        # 文件若已存在（含嵌套目录），必须先取 sha 才能更新，否则 422
        try:
            existing = api("GET", f"/repos/{owner}/{args.repo_name}/contents/{encoded_path}?ref={branch}", args.token)
            if isinstance(existing, dict) and existing.get("sha"):
                payload["sha"] = existing["sha"]
        except GitHubAPIError:
            pass  # 404 = 新文件，不需要 sha
        try:
            api("PUT", f"/repos/{owner}/{args.repo_name}/contents/{encoded_path}", args.token, payload)
            ok += 1
            print(f"  [{i}/{len(files)}] OK  {rel}")
        except GitHubAPIError as e:
            failed.append((rel, e.message))
            print(f"  [{i}/{len(files)}] FAIL {rel}: {e.message}", file=sys.stderr)
        time.sleep(0.15)

    print("\n=== 完成 ===")
    print(f"成功 {ok}/{len(files)}，失败 {len(failed)}")
    print(f"仓库地址: {repo.get('html_url', '')}")
    if failed:
        print("失败文件:", file=sys.stderr)
        for rel, msg in failed:
            print(f"  - {rel}: {msg}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    try:
        main()
    except GitHubAPIError as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
