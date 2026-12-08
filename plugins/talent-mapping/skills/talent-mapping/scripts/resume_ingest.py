#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""resume_ingest.py — 简历 PDF/文本 → 结构化人才档案 + 可选入向量库

能力：
  - 从 PDF 抽取文本（后端优先级：pdfplumber > pypdf > 内置极简抽取，零依赖兜底）
  - 正则抽取：邮箱、GitHub、主页、电话、学历关键词、常见技能关键词
  - 输出统一 schema 的 JSON（字段对齐 schemas.md 的工程/学术模板）
  - 可 --into-db 直接把解析结果喂给 rag_store.py 的向量库

命令：
  python resume_ingest.py --input RESUME.pdf --out people.json
  python resume_ingest.py --input ./resumes/ --out people.json --into-db talent_index.db
  python resume_ingest.py --input RESUME.pdf --out -      # 输出到 stdout
"""
import argparse
import glob
import json
import os
import re
import sys
from typing import Any, Dict

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ----------------------------- PDF 文本抽取 -----------------------------
def extract_pdf(path: str) -> str:
    errors = []
    try:
        import pdfplumber  # type: ignore
        with pdfplumber.open(path) as pdf:
            return "\n".join((p.extract_text() or "") for p in pdf.pages)
    except Exception as e:
        errors.append(f"pdfplumber: {e}")
    try:
        from pypdf import PdfReader  # type: ignore
        return "\n".join((pg.extract_text() or "") for pg in PdfReader(path).pages)
    except Exception as e:
        errors.append(f"pypdf: {e}")
    # 零依赖兜底：直接对 PDF 原始字节做字符串抽取（对文本型 PDF 有效，扫描件需 OCR）
    try:
        raw = open(path, "rb").read()
        texts = re.findall(rb"\((?:\\.|[^()\\])*\)", raw)
        decoded = []
        for t in texts:
            s = t[1:-1].decode("latin-1", "replace")
            s = re.sub(r"\\(\d{1,3})", lambda m: chr(int(m.group(1), 8)), s)
            if len(s.strip()) >= 2:
                decoded.append(s)
        result = " ".join(decoded)
        if len(result) > 30:
            return result
    except Exception as e:
        errors.append(f"raw: {e}")
    raise RuntimeError("PDF 文本抽取失败，可 pip install pdfplumber。详情: " + " | ".join(errors))


def extract_text(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return extract_pdf(path)
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


# ----------------------------- 字段抽取 -----------------------------
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([A-Za-z0-9_\-]{1,39})", re.I)
SCHOLAR_RE = re.compile(r"scholar\.google\.[a-z.]+/citations\?user=([\w\-]{8,20})", re.I)
HOMEPAGE_RE = re.compile(r"https?://[^\s\)>\]\"'，。；]+", re.I)
PHONE_RE = re.compile(r"(?:\+?86[-\s]?)?1[3-9]\d{9}")

SKILL_WORDS = [
    "PyTorch", "TensorFlow", "ROS", "ROS2", "SLAM", "VLA", "VLM", "LLM", " diffusion",
    "Transformer", "OpenCV", "C++", "Python", "CUDA", "Isaac", "MuJoCo", "Gazebo",
    "强化学习", "模仿学习", "计算机视觉", "自然语言处理", "多模态", "具身智能", "机器人",
    "运动控制", "轨迹规划", "机械臂", "人形机器人", "自动驾驶", "3D 视觉", "点云",
]
DEGREE_WORDS = ["博士", "硕士", "本科", "PhD", "Master", "Bachelor", "博士后"]

CJK_NAME_RE = re.compile(r"[\u4e00-\u9fff]{2,4}")


def guess_name(text: str, filename: str) -> str:
    head = "\n".join(text.splitlines()[:6])
    m = CJK_NAME_RE.search(head)
    if m:
        return m.group(0)
    # 英文姓名回退：首行 2-4 个首字母大开的词，排除 Email/Phone/Address 等标签
    stop = {"email", "phone", "address", "resume", "curriculum", "vitae", "profile", "objective", "contact"}
    for line in text.splitlines()[:8]:
        toks = re.findall(r"[A-Z][a-z]{1,20}", line)
        if 2 <= len(toks) <= 4 and not any(t.lower() in stop for t in toks):
            return " ".join(toks)
    stem = os.path.splitext(os.path.basename(filename))[0]
    stem = re.sub(r"(简历|resume|CV|_|\-)", " ", stem, flags=re.I).strip()
    return stem[:20]


def parse_one(path: str) -> Dict[str, Any]:
    text = extract_text(path)
    emails = sorted(set(EMAIL_RE.findall(text)))
    gh = sorted(set(m.lower() for m in GITHUB_RE.findall(text)))
    scholar = sorted(set(SCHOLAR_RE.findall(text)))
    pages = sorted(set(HOMEPAGE_RE.findall(text)))
    pages = [p for p in pages if "github.com" not in p.lower() and "scholar.google" not in p.lower()][:5]
    phones = sorted(set(PHONE_RE.findall(text)))
    low = text.lower()
    skills = [w.strip() for w in SKILL_WORDS if w.strip().lower() in low]
    degrees = [d for d in DEGREE_WORDS if d.lower() in low]
    return {
        "name": guess_name(text, path),
        "email": "; ".join(emails),
        "github": ("https://github.com/" + gh[0]) if gh else "",
        "scholar": ("https://scholar.google.com/citations?user=" + scholar[0]) if scholar else "",
        "homepage": pages[0] if pages else "",
        "phone": "; ".join(phones),
        "highest_degree": degrees[0] if degrees else "",
        "keywords": skills[:20],
        "direction": "",
        "company_team": "",
        "verify_note": f"简历自动解析；证据等级 B（待人工核验）；源文件={os.path.basename(path)}",
        "resume_text": text[:20000],
        "_source_file": path,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="简历 PDF → 结构化人才档案")
    ap.add_argument("--input", required=True, help="PDF 文件或包含 PDF 的目录")
    ap.add_argument("--out", required=True, help="输出 JSON 路径，'-' 表示 stdout")
    ap.add_argument("--into-db", help="可选：把结果写入 rag_store 向量库")
    ap.add_argument("--db-backend", default="auto", choices=["auto", "hash", "sbert"])
    args = ap.parse_args()

    paths = []
    if os.path.isdir(args.input):
        for ext in ("*.pdf", "*.PDF", "*.txt", "*.md"):
            paths += glob.glob(os.path.join(args.input, "**", ext), recursive=True)
    else:
        paths = [args.input]
    paths = sorted(set(paths))
    records = []
    for p in paths:
        try:
            records.append(parse_one(p))
            print(f"[ok] parsed {p}", file=sys.stderr)
        except Exception as e:
            print(f"[warn] skip {p}: {e}", file=sys.stderr)

    if args.into_db and records:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import rag_store  # type: ignore
        emb = rag_store.Embedder(args.db_backend)
        con = rag_store.connect(args.into_db)
        con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("backend", emb.backend))
        con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("dim", str(emb.dim)))
        for rec in records:
            doc_id = "resume:" + os.path.basename(rec["_source_file"])
            con.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))
            text = "\n".join(f"{k}:{v}" for k, v in rec.items() if v and k != "resume_text")
            text += "\n" + rec["resume_text"]
            for ci, chunk in enumerate(rag_store.chunk_text(text)):
                vec = emb.encode(chunk)
                con.execute(
                    "INSERT INTO chunks(doc_id,source,chunk_index,text,dim,vec,meta) VALUES(?,?,?,?,?,?,?)",
                    (doc_id, rec["_source_file"], ci, chunk, emb.dim,
                     rag_store._pack(vec), json.dumps({"name": rec["name"], "email": rec["email"]}, ensure_ascii=False)),
                )
        con.commit()
        con.close()
        print(f"[ok] 已写入向量库 {args.into_db}", file=sys.stderr)

    payload = json.dumps(records, ensure_ascii=False, indent=2)
    if args.out == "-":
        print(payload)
    else:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(payload)
        print(f"[ok] 已输出 {len(records)} 条 → {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
