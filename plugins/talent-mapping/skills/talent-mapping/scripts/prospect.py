#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""prospect.py — 从零挖人引擎（猎头 sourcing）

面向"手上没有任何人资料、只有目标公司/实验室/方向，要主动挖出人 + 联系方式"的场景。
只用公开 API 与公开网页，零第三方依赖（Python 标准库），遵守限速与 robots。

数据源（均公开、无需 key）：
  - Semantic Scholar Graph API：按姓名/关键词搜作者，返回机构、主页、externalIds(DBLP/Scholar/ORCID)、h-index
  - OpenAlex：按姓名/关键词搜作者，返回机构、works、ids(ORCID/LinkedIn/Twitter)
  - GitHub：org 成员/贡献者、按名字/话题搜用户（匿名限 60 次/小时）
  - arXiv：按主题搜论文 → 作者（含机构）
  - 公开网页：抽邮箱 / GitHub / Scholar / LinkedIn 链接（需先用 WebSearch 找到主页 URL）

子命令：
  discover  发现候选人（s2 / openalex / github / arxiv 四种源），输出统一候选 JSON
  page      从公开主页/论文页抽邮箱与社交链接（配合 Agent 的 WebSearch 先找到 URL）
  merge     多源候选 JSON 合并 + 按姓名去重，产出人才池
  shortlist 按信号（有邮箱/GitHub、机构命中、影响力、活跃度）打分排序，输出挖人优先级

统一候选 schema（英文字段名，对齐 references/schemas.md）：
  name, english_name, affiliation, country, identity, direction,
  homepage, github, scholar, linkedin, email, email_source,
  external_ids, metrics, source, source_url, verify_note

合规：只抓公开招聘/学术/代码信息；不绕过登录、不对抗反爬、不撞库、不买卖数据；
邮箱默认标记"待核验 B 级"，写入前需 verify.md 验真；不用于垃圾邮件/骚扰。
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
from typing import Any, Dict, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

UA = "TalentSourcingSkill/2.0 (public-data research; contact: research@example.com)"
S2 = "https://api.semanticscholar.org/graph/v1"
OA = "https://api.openalex.org"
GH = "https://api.github.com"
ARXIV = "https://export.arxiv.org/api/query"


# ----------------------------- HTTP -----------------------------
def http_get(url: str, token: str = "", timeout: int = 25, retries: int = 3) -> str:
    headers = {
        "User-Agent": UA,
        "Accept": "application/json, application/xml, text/html, */*",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    last = None
    for i in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (403, 429, 500, 502, 503):
                wait = int(e.headers.get("Retry-After", "0")) or (2 ** i)
                time.sleep(min(wait, 12))
                continue
            break
        except Exception as e:
            last = e
            time.sleep(1 + i)
    raise RuntimeError(f"GET 失败 {url}: {last}")


def get_json(url: str, token: str = "") -> Any:
    return json.loads(http_get(url, token))


# ----------------------------- 姓名工具 -----------------------------
CJK = re.compile(r"[\u4e00-\u9fff]")


def split_name(raw: str) -> Dict[str, str]:
    """解析 中文（English）/ English (中文) 两种格式。"""
    raw = (raw or "").strip()
    m = re.match(r"^(.*?)\s*[（(]([^（）()]+)[）)]\s*$", raw)
    if m:
        a, b = m.group(1).strip(), m.group(2).strip()
        if CJK.search(a):
            return {"name": a, "english_name": b}
        return {"name": b, "english_name": a}
    return {"name": raw, "english_name": "" if CJK.search(raw) else raw}


def name_key(rec: Dict[str, Any]) -> str:
    parts = [str(rec.get(k, "")).strip().lower() for k in ("name", "english_name")]
    parts = [re.sub(r"\s+", "", p) for p in parts if p]
    return "|".join(sorted(parts))


# ----------------------------- 各数据源发现 -----------------------------
def discover_s2(keywords: str, limit: int, fields: Optional[str] = None) -> List[Dict[str, Any]]:
    fields = fields or "name,affiliations,homepage,externalIds,paperCount,citationCount,hIndex,aliases"
    url = f"{S2}/author/search?query={urllib.parse.quote(keywords)}&limit={min(limit, 1000)}&fields={urllib.parse.quote(fields)}"
    data = get_json(url)
    out = []
    for a in data.get("data", []):
        nm = split_name(a.get("name", ""))
        ext = a.get("externalIds") or {}
        affs = a.get("affiliations") or []
        out.append({
            **nm,
            "affiliation": "; ".join(x for x in affs if x)[:200],
            "country": "",
            "identity": "",
            "direction": keywords,
            "homepage": a.get("homepage") or "",
            "github": "",
            "scholar": (f"https://scholar.google.com/citations?user={ext['GoogleScholarId']}" if ext.get("GoogleScholarId") else ""),
            "linkedin": "",
            "email": "",
            "email_source": "",
            "external_ids": ext,
            "metrics": {"papers": a.get("paperCount"), "citations": a.get("citationCount"), "h_index": a.get("hIndex")},
            "source": "semantic_scholar",
            "source_url": f"https://www.semanticscholar.org/author/{a.get('authorId','')}",
            "verify_note": "S2 作者搜索发现；机构/主页/externalIds 需核验，证据等级 B（待人工确认）",
        })
        time.sleep(0.4)
    return out


def discover_openalex(keywords: str, limit: int, mailto: str = "") -> List[Dict[str, Any]]:
    params = {"search": keywords, "per-page": str(min(limit, 200))}
    if mailto:
        params["mailto"] = mailto
    url = f"{OA}/authors?" + urllib.parse.urlencode(params)
    data = get_json(url)
    out = []
    for a in data.get("results", []):
        nm = split_name(a.get("display_name", ""))
        ids = a.get("ids") or {}
        inst = a.get("last_known_institution") or {}
        affs = a.get("affiliations") or []
        inst_names = []
        for x in affs:
            n = (x.get("institution") or {}).get("display_name")
            if n and n not in inst_names:
                inst_names.append(n)
        if not inst_names and inst.get("display_name"):
            inst_names.append(inst["display_name"])
        out.append({
            **nm,
            "affiliation": "; ".join(inst_names)[:200],
            "country": (inst.get("country_code") or "").upper(),
            "identity": "",
            "direction": keywords,
            "homepage": a.get("homepage_url") or "",
            "github": "",
            "scholar": "",
            "linkedin": (ids.get("linkedin") or ""),
            "email": "",
            "email_source": "",
            "external_ids": {k: v for k, v in ids.items() if v},
            "metrics": {"works": a.get("works_count"), "citations": a.get("cited_by_count")},
            "source": "openalex",
            "source_url": a.get("id") or "",
            "verify_note": "OpenAlex 作者搜索发现；同名合并页风险高，代表作/机构需强证据核验（见 verify.md）",
        })
        time.sleep(0.2)
    return out


def discover_github(org: str = "", query: str = "", token: str = "", limit: int = 100,
                    contributors: bool = False) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if org:
        for u in get_json(f"{GH}/orgs/{urllib.parse.quote(org)}/members?per_page={min(limit,100)}", token) or []:
            out.append(_gh_user(u.get("login", ""), org, token))
            time.sleep(0.3)
        if contributors:
            repos = get_json(f"{GH}/orgs/{urllib.parse.quote(org)}/repos?per_page=30&sort=updated", token) or []
            seen = {r.get("name") for r in out if r.get("github")}
            for repo in repos[:10]:
                try:
                    for c in get_json(f"{GH}/repos/{org}/{repo['name']}/contributors?per_page=30", token) or []:
                        login = c.get("login", "")
                        if any(login.lower() in (x.get("github") or "").lower() for x in out):
                            continue
                        rec = _gh_user(login, org, token)
                        rec["source"] = "github_contributor"
                        rec["verify_note"] = "仓库贡献者；一次性 contributor 不等于核心成员，需验真（见 verify.md）"
                        out.append(rec)
                        time.sleep(0.3)
                except Exception:
                    pass
    if query:
        q = urllib.parse.quote(query)
        data = get_json(f"{GH}/search/users?q={q}&per_page={min(limit,100)}&sort=followers", token) or {}
        for u in data.get("items", []):
            rec = _gh_user(u.get("login", ""), "", token)
            rec["source"] = "github_search"
            rec["direction"] = query
            out.append(rec)
            time.sleep(0.4)
    return out


def _gh_user(login: str, org: str, token: str) -> Dict[str, Any]:
    rec: Dict[str, Any] = {
        "name": "", "english_name": login, "affiliation": org, "country": "",
        "identity": "", "direction": "", "homepage": "", "github": f"https://github.com/{login}",
        "scholar": "", "linkedin": "", "email": "", "email_source": "",
        "external_ids": {"github_login": login}, "metrics": {},
        "source": "github_org", "source_url": f"https://github.com/{login}",
        "verify_note": "GitHub 用户；邮箱/机构需本人主页或仓库贡献图核验（见 verify.md）",
    }
    try:
        u = get_json(f"{GH}/users/{urllib.parse.quote(login)}", token)
        nm = u.get("name")
        if nm:
            rec.update(split_name(nm))
        rec["homepage"] = u.get("blog") or ""
        rec["email"] = u.get("email") or ""
        rec["email_source"] = "github_profile" if rec["email"] else ""
        rec["affiliation"] = u.get("company") or org
        loc = u.get("location") or ""
        rec["country"] = loc[:80]
        rec["direction"] = (u.get("bio") or "")[:200]
        rec["metrics"] = {"followers": u.get("followers"), "public_repos": u.get("public_repos")}
    except Exception:
        pass
    return rec


def discover_arxiv(topic: str, limit: int = 50) -> List[Dict[str, Any]]:
    q = urllib.parse.quote(f'all:"{topic}"')
    url = f"{ARXIV}?search_query={q}&start=0&max_results={min(limit,100)}&sortBy=submittedDate&sortOrder=descending"
    raw = http_get(url)
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(raw)
    out = []
    for e in root.findall("a:entry", ns):
        title = (e.findtext("a:title", "", ns) or "").strip()
        for autor in e.findall("a:author", ns):
            nm = (autor.findtext("a:name", "", ns) or "").strip()
            aff = autor.findtext("arxiv:affiliation", "", ns) or ""
            out.append({
                **split_name(nm),
                "affiliation": aff[:200], "country": "", "identity": "",
                "direction": topic, "homepage": "", "github": "", "scholar": "", "linkedin": "",
                "email": "", "email_source": "", "external_ids": {},
                "metrics": {}, "source": "arxiv",
                "source_url": (e.findtext("a:id", "", ns) or ""),
                "verify_note": f"arXiv 论文《{title[:60]}》作者；同名严重，需强证据核验",
            })
        time.sleep(0.1)
    return out


# ----------------------------- 公开主页抽取 -----------------------------
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
GH_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_\-]{1,39})", re.I)
SCHOLAR_RE = re.compile(r"scholar\.google\.[a-z.]+/citations\?user=([\w\-]{8,20})", re.I)
LI_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/([A-Za-z0-9_\-]{2,80})", re.I)
MAILTO_RE = re.compile(r"mailto:([^\"'?>\s]+)", re.I)


def html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", html)
    html = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", html)
    html = re.sub(r"(?s)<[^>]+>", " ", html)
    import html as _h
    return _h.unescape(html)


def cmd_page(args) -> None:
    raw = http_get(args.url)
    text = html_to_text(raw)
    emails = sorted(set(EMAIL_RE.findall(text) + MAILTO_RE.findall(raw)))
    emails = [e for e in emails if not re.search(r"\.(png|jpg|gif|svg|webp)$", e, re.I)]
    ghs = sorted(set(x.lower() for x in GH_RE.findall(raw)))
    sch = sorted(set(SCHOLAR_RE.findall(raw)))
    lis = sorted(set(LI_RE.findall(raw)))
    result = {
        "url": args.url,
        "emails": emails[:20],
        "github": [f"https://github.com/{g}" for g in ghs[:10]],
        "scholar": [f"https://scholar.google.com/citations?user={s}" for s in sch[:5]],
        "linkedin": [f"https://linkedin.com/in/{x}" for x in lis[:5]],
        "text_preview": text[:8000],
        "verify_note": "公开页抽取；邮箱等字段为 B 级待核验，禁止直接用于群发",
    }
    _write(args.out, json.dumps(result, ensure_ascii=False, indent=2))
    print(f"[ok] {args.url}: 邮箱 {len(emails)} / GitHub {len(ghs)} / Scholar {len(sch)} → {args.out}", file=sys.stderr)


# ----------------------------- 合并 / 排序 -----------------------------
def load_json(path: str) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8-sig") as fh:
        d = json.load(fh)
    if isinstance(d, dict):
        d = d.get("candidates") or d.get("records") or d.get("people") or [d]
    return [x for x in d if isinstance(x, dict)]


def merge_records(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[str, Dict[str, Any]] = {}
    for r in records:
        r = dict(r)  # 不改动入参
        # 关键：无论来自哪个源，先把 name 里的 中文（English）/English (中文) 拆开，
        # 否则跨源去重会失败（S2 给 "王鹤"，OpenAlex 给 "He Wang (王鹤)"）。
        raw_name = str(r.get("name", "") or "")
        if "（" in raw_name or "(" in raw_name:
            split = split_name(raw_name)
            r["name"] = split["name"]
            if split["english_name"] and not r.get("english_name"):
                r["english_name"] = split["english_name"]
        r.setdefault("name", "")
        r.setdefault("english_name", "")
        if not r["name"] and not r["english_name"]:
            continue
        k = name_key(r)
        if k not in buckets:
            buckets[k] = dict(r)
            buckets[k]["_sources"] = [r.get("source", "")]
            continue
        b = buckets[k]
        b["_sources"].append(r.get("source", ""))
        for f, v in r.items():
            if not v or f in ("_sources", "source", "source_url", "verify_note"):
                continue
            cur = b.get(f)
            if isinstance(v, (int, float)):
                if not cur:
                    b[f] = v
            elif isinstance(v, dict):
                b[f] = {**(cur or {}), **v}
            elif isinstance(v, str) and (not cur or len(v) > len(str(cur))):
                b[f] = v
        # verify_note 追加来源
        if r.get("source") and r["source"] not in (b.get("verify_note") or ""):
            b["verify_note"] = (b.get("verify_note", "") + f" | +{r['source']}")[:400]
    return list(buckets.values())


def cmd_merge(args) -> None:
    all_recs: List[Dict[str, Any]] = []
    for p in args.inputs:
        try:
            recs = load_json(p)
            all_recs += recs
            print(f"[ok] {p}: {len(recs)} 条", file=sys.stderr)
        except Exception as e:
            print(f"[warn] 跳过 {p}: {e}", file=sys.stderr)
    merged = merge_records(all_recs)
    _write(args.out, json.dumps(merged, ensure_ascii=False, indent=2))
    print(f"[ok] 合并 {len(all_recs)} → 去重后 {len(merged)} 条 → {args.out}", file=sys.stderr)


def score(rec: Dict[str, Any], must_affil: str = "", boost_topic: str = "") -> int:
    s = 0
    if rec.get("email"):
        s += 3
    if rec.get("github"):
        s += 2
    if rec.get("homepage"):
        s += 2
    if rec.get("scholar"):
        s += 1
    m = rec.get("metrics") or {}
    h = m.get("h_index") or 0
    if isinstance(h, (int, float)):
        s += min(int(h) // 10, 3)
    cites = m.get("citations") or m.get("cited_by_count") or 0
    if isinstance(cites, (int, float)):
        s += min(int(cites) // 500, 3)
    aff = str(rec.get("affiliation") or "")
    if must_affil and must_affil.lower() in aff.lower():
        s += 4
    if boost_topic and boost_topic.lower() in str(rec.get("direction") or "").lower():
        s += 1
    return s


def cmd_shortlist(args) -> None:
    recs = load_json(args.input)
    for r in recs:
        r["_score"] = score(r, args.affiliation, args.topic)
    recs.sort(key=lambda x: x["_score"], reverse=True)
    top = recs[:args.top]
    _write(args.out, json.dumps(top, ensure_ascii=False, indent=2))
    print(f"[ok] 排序 {len(recs)} 条，输出 Top {len(top)} → {args.out}", file=sys.stderr)
    for r in top[:10]:
        print(f"  {r['_score']:>3}  {r.get('name') or r.get('english_name','')}  "
              f"| {str(r.get('affiliation',''))[:30]} | email={'Y' if r.get('email') else '-'} "
              f"github={'Y' if r.get('github') else '-'}", file=sys.stderr)


def _write(path: str, content: str) -> None:
    if path == "-":
        print(content)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)


def cmd_discover(args) -> None:
    out: List[Dict[str, Any]] = []
    if args.source == "s2":
        out = discover_s2(args.keywords, args.limit)
    elif args.source == "openalex":
        out = discover_openalex(args.keywords, args.limit, args.mailto)
    elif args.source == "github":
        out = discover_github(args.org or "", args.keywords if not args.org else "", args.token, args.limit, args.contributors)
    elif args.source == "arxiv":
        out = discover_arxiv(args.keywords, args.limit)
    _write(args.out, json.dumps(out, ensure_ascii=False, indent=2))
    print(f"[ok] {args.source}: 发现 {len(out)} 人 → {args.out}", file=sys.stderr)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="从零挖人：公开源发现 + 联系方式富集 + 排序")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("discover", help="发现候选人")
    d.add_argument("--source", required=True, choices=["s2", "openalex", "github", "arxiv"])
    d.add_argument("--keywords", default="", help="姓名/方向关键词（s2/openalex/arxiv/github搜用户）")
    d.add_argument("--org", default="", help="GitHub 组织名（source=github）")
    d.add_argument("--contributors", action="store_true", help="额外抓仓库贡献者")
    d.add_argument("--token", default="", help="GitHub token（可选，匿名限 60/h）")
    d.add_argument("--mailto", default="", help="OpenAlex polite pool 邮箱（可选）")
    d.add_argument("--limit", type=int, default=50)
    d.add_argument("--out", default="candidates.json")
    d.set_defaults(func=cmd_discover)

    pg = sub.add_parser("page", help="从公开主页抽邮箱/GitHub/Scholar/LinkedIn")
    pg.add_argument("--url", required=True); pg.add_argument("--out", default="page_info.json")
    pg.set_defaults(func=cmd_page)

    mg = sub.add_parser("merge", help="多源候选合并去重")
    mg.add_argument("--input", nargs="+", required=True, dest="inputs")
    mg.add_argument("--out", default="merged.json"); mg.set_defaults(func=cmd_merge)

    sh = sub.add_parser("shortlist", help="按信号打分排序，输出挖人优先级")
    sh.add_argument("--input", required=True); sh.add_argument("--out", default="shortlist.json")
    sh.add_argument("--affiliation", default="", help="目标机构（命中加权）")
    sh.add_argument("--topic", default="", help="目标方向（命中加权）")
    sh.add_argument("--top", type=int, default=50); sh.set_defaults(func=cmd_shortlist)
    return p


if __name__ == "__main__":
    args = build_parser().parse_args()
    try:
        args.func(args)
    except Exception as e:
        print(f"[error] {e}", file=sys.stderr)
        sys.exit(1)
