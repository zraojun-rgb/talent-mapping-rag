#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""org_map.py — 公司/团队组织架构发现（公开数据源，合规抓取）

设计原则：只用公开 API 与公开网页，遵守 robots/限速，不做登录绕过或反爬对抗。
数据源：
  1) GitHub 公开 API：org 成员、top repositories、贡献者 → 推断技术团队构成
  2) 公开网页：官网 team/about 页，只做文本回传，由 Agent 用 LLM 抽取关系
  3) 本地已有 JSON 人才档案：按 company_team / lab 字段聚合出组织架构视图

命令：
  python org_map.py github --org UnitreeRobotics --out org.json
  python org_map.py page --url https://example.com/team --out team_raw.txt
  python org_map.py aggregate --input people.json --group-by company_team --out org_view.json
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from typing import Any, Dict, List

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

UA = "TalentMappingSkill/1.0 (public-data research; contact: research@example.com)"


def http_get(url: str, token: str = "", timeout: int = 20) -> str:
    headers = {"User-Agent": UA, "Accept": "application/vnd.github+json, text/html, */*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (403, 429):
                wait = int(e.headers.get("Retry-After", "2")) + attempt
                time.sleep(min(wait, 10))
                continue
            break
        except Exception as e:
            last = e
            time.sleep(1 + attempt)
    raise RuntimeError(f"GET 失败 {url}: {last}")


def get_json(url: str, token: str = "") -> Any:
    return json.loads(http_get(url, token))


def cmd_github(args) -> None:
    token = args.token or os.environ.get("GITHUB_TOKEN", "")
    base = "https://api.github.com"
    result: Dict[str, Any] = {"org": args.org, "members": [], "repos": [], "contributors": [], "note": ""}
    try:
        members = get_json(f"{base}/orgs/{urllib.parse.quote(args.org)}/members?per_page=100", token)
        result["members"] = [{"login": m["login"], "html_url": m["html_url"]} for m in members]
    except Exception as e:
        result["note"] += f"members 获取失败(可能是私有或不存在): {e}; "
    time.sleep(1)
    try:
        repos = get_json(f"{base}/orgs/{urllib.parse.quote(args.org)}/repos?per_page=100&sort=updated", token)
        result["repos"] = [
            {"name": r["name"], "html_url": r["html_url"], "stars": r.get("stargazers_count", 0),
             "language": r.get("language"), "description": r.get("description")}
            for r in repos
        ]
    except Exception as e:
        result["note"] += f"repos 获取失败: {e}; "
    if args.contributors and result["repos"]:
        top = result["repos"][:5]
        for r in top:
            try:
                c = get_json(f"{base}/repos/{args.org}/{r['name']}/contributors?per_page=20", token)
                for x in c:
                    result["contributors"].append({
                        "login": x["login"], "repo": r["name"],
                        "contributions": x.get("contributions", 0), "html_url": x.get("html_url"),
                    })
            except Exception:
                pass
            time.sleep(1)
    _write(args.out, json.dumps(result, ensure_ascii=False, indent=2))
    print(f"[ok] org={args.org} members={len(result['members'])} repos={len(result['repos'])} → {args.out}", file=sys.stderr)


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    import html as htmlmod
    html = htmlmod.unescape(html)
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in html.splitlines()]
    return "\n".join(ln for ln in lines if ln)


def cmd_page(args) -> None:
    raw = http_get(args.url)
    text = html_to_text(raw)
    emails = sorted(set(re.findall(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}", text)))
    output = {"url": args.url, "text": text[:50000], "emails": emails}
    _write(args.out, json.dumps(output, ensure_ascii=False, indent=2) if args.json else text[:50000])
    print(f"[ok] 抓取 {args.url} → {args.out} (文本 {len(text)} 字符, 邮箱 {len(emails)})", file=sys.stderr)


def cmd_aggregate(args) -> None:
    with open(args.input, "r", encoding="utf-8-sig") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("records") or data.get("people") or [data]
    groups: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for rec in data:
        key = rec.get(args.group_by) or "未分组"
        if isinstance(key, list):
            key = ", ".join(str(k) for k in key)
        groups[str(key)].append({
            "name": rec.get("name", ""),
            "identity": rec.get("identity") or rec.get("role_title", ""),
            "direction": rec.get("direction", ""),
            "email": rec.get("email") or rec.get("contact", ""),
            "github": rec.get("github", ""),
        })
    view = [{"group": k, "count": len(v), "members": v} for k, v in sorted(groups.items(), key=lambda x: -len(x[1]))]
    _write(args.out, json.dumps(view, ensure_ascii=False, indent=2))
    print(f"[ok] 聚合 {len(groups)} 个分组 → {args.out}", file=sys.stderr)


def _write(path: str, content: str) -> None:
    if path == "-":
        print(content)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="公开数据源组织架构发现")
    sub = p.add_subparsers(dest="cmd", required=True)

    g = sub.add_parser("github", help="GitHub org 成员/仓库/贡献者")
    g.add_argument("--org", required=True); g.add_argument("--out", default="org.json")
    g.add_argument("--token", default=""); g.add_argument("--contributors", action="store_true")
    g.set_defaults(func=cmd_github)

    pg = sub.add_parser("page", help="公开网页正文抽取 + 邮箱发现")
    pg.add_argument("--url", required=True); pg.add_argument("--out", default="team_raw.json")
    pg.add_argument("--json", action="store_true"); pg.set_defaults(func=cmd_page)

    ag = sub.add_parser("aggregate", help="本地人才 JSON 按字段聚合组织视图")
    ag.add_argument("--input", required=True); ag.add_argument("--group-by", default="company_team")
    ag.add_argument("--out", default="org_view.json"); ag.set_defaults(func=cmd_aggregate)
    return p


if __name__ == "__main__":
    args = build_parser().parse_args()
    args.func(args)
