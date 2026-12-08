#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""rag_store.py — 零依赖本地向量库（RAG 底座）

设计目标：
  1) 任何装有 Python 3.9+ 的机器都能跑，不强制 pip 安装任何包；
  2) 默认用 SQLite + 特征哈希（hashing trick）生成稠密向量，余弦相似度检索；
  3) 可选升级：若环境里有 sentence-transformers / chromadb，自动用真语义向量；
  4) 同时服务两类语料：人才档案（结构化 JSON）与 PDF/网页解析出的文本块。

命令：
  python rag_store.py init   --db INDEX.db
  python rag_store.py ingest --db INDEX.db --source FILE [--source-type json|text|md]
                             [--doc-id ID] [--chunk-size 500] [--overlap 80]
  python rag_store.py search --db INDEX.db --query "具身智能 VLA 清华" [--top-k 8]
  python rag_store.py stats  --db INDEX.db
  python rag_store.py export --db INDEX.db --out CHUNKS.jsonl

向量后端（--backend）：
  auto（默认）: 有 sentence-transformers 就用它，否则用内置 hash 向量
  hash        : 强制内置特征哈希（中英文字符 n-gram + 词 token），零依赖
  sbert       : 强制 sentence-transformers（首次会下载模型，需联网）
"""
import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import unicodedata
from typing import Iterable, List, Tuple, Dict, Any

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# ----------------------------- 维度与分词 -----------------------------
DIM = 512  # 内置 hash 向量维度


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    return " ".join(text.split())


def _tokens(text: str) -> List[str]:
    """中英文混合分词：英文/数字词 + 中文单字 + 中文 bigram。"""
    text = _normalize(text).lower()
    words = re.findall(r"[a-z0-9][a-z0-9+#.\-]{1,}", text)
    cjk = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = ["".join(cjk[i:i + 2]) for i in range(len(cjk) - 1)]
    return words + cjk + bigrams


def _hash_embedding(text: str, dim: int = DIM) -> List[float]:
    """特征哈希 + sublinear tf + L2 归一。零依赖，跨机器确定性强。"""
    vec = [0.0] * dim
    for tok in _tokens(text):
        h = int.from_bytes(hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest(), "big")
        idx = h % dim
        sign = 1.0 if (h >> 63) & 1 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class Embedder:
    def __init__(self, backend: str = "auto", model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        self.backend = backend
        self.model = None
        self.dim = DIM
        if backend in ("auto", "sbert"):
            try:
                from sentence_transformers import SentenceTransformer  # type: ignore
                self.model = SentenceTransformer(model_name)
                self.backend = "sbert"
                self.dim = int(self.model.get_sentence_embedding_dimension() or DIM)
            except Exception as exc:
                if backend == "sbert":
                    print(f"[warn] sentence-transformers 不可用({exc})，回退 hash 后端", file=sys.stderr)
                self.backend = "hash"

    def encode(self, text: str) -> List[float]:
        if self.backend == "sbert" and self.model is not None:
            v = self.model.encode(text, normalize_embeddings=True, show_progress_bar=False)
            return [float(x) for x in v]
        return _hash_embedding(text, self.dim)

    def encode_batch(self, texts: List[str]) -> List[List[float]]:
        if self.backend == "sbert" and self.model is not None:
            vs = self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False, batch_size=32)
            return [[float(x) for x in v] for v in vs]
        return [_hash_embedding(t, self.dim) for t in texts]


# ----------------------------- 文本切块 -----------------------------
def chunk_text(text: str, chunk_size: int = 500, overlap: int = 80) -> List[str]:
    text = _normalize(text)
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    chunks, start, n = [], 0, len(text)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            cut = max(text.rfind("。", start, end), text.rfind("\n", start, end),
                      text.rfind(". ", start, end), text.rfind("；", start, end))
            if cut > start + chunk_size // 2:
                end = cut + 1
        chunks.append(text[start:end].strip())
        if end >= n:
            break
        start = max(start + 1, end - overlap)
    return [c for c in chunks if c]


def load_records(source: str, source_type: str) -> List[Dict[str, Any]]:
    """返回 [{'text':..., 'meta':{...}}]。JSON 支持三种形态：
    - list of dict（每条人才档案）
    - {'records':[...]} / {'people':[...]}
    - 单个 dict
    """
    if source_type == "json":
        with open(source, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        if isinstance(data, dict):
            data = data.get("records") or data.get("people") or data.get("data") or [data]
        out = []
        for i, rec in enumerate(data):
            if not isinstance(rec, dict):
                continue
            text = rec.get("content") or rec.get("text") or " ".join(
                f"{k}:{v}" for k, v in rec.items() if isinstance(v, (str, int, float)) and v != ""
            )
            out.append({"text": str(text), "meta": {**rec, "_row": i}})
        return out
    ext = os.path.splitext(source)[1].lower()
    with open(source, "r", encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    if source_type == "md" or ext in (".md", ".markdown"):
        raw = re.sub(r"^#{1,6}\s*", "", raw, flags=re.M)
    return [{"text": c, "meta": {"_chunk": i}} for i, c in enumerate(chunk_text(raw))]


# ----------------------------- SQLite 向量库 -----------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  doc_id TEXT NOT NULL,
  source TEXT,
  chunk_index INTEGER DEFAULT 0,
  text TEXT NOT NULL,
  dim INTEGER NOT NULL,
  vec BLOB NOT NULL,
  meta TEXT
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(doc_id);
CREATE TABLE IF NOT EXISTS meta (
  key TEXT PRIMARY KEY, value TEXT
);
"""


def connect(db_path: str) -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def _pack(vec: List[float]) -> bytes:
    # 用 struct 存 float32，体积仅为 JSON 的 1/4
    import struct
    return struct.pack(f"<{len(vec)}f", *vec)


def _unpack(blob: bytes, dim: int) -> List[float]:
    import struct
    return list(struct.unpack(f"<{dim}f", blob))


def cmd_init(args) -> None:
    con = connect(args.db)
    con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("backend", args.backend))
    con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("dim", str(DIM)))
    con.commit()
    con.close()
    print(f"[ok] 已初始化向量库: {args.db}")


def cmd_ingest(args) -> None:
    emb = Embedder(args.backend)
    con = connect(args.db)
    con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("backend", emb.backend))
    con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)", ("dim", str(emb.dim)))
    doc_id = args.doc_id or os.path.basename(args.source)
    records = load_records(args.source, args.source_type)
    texts: List[str] = []
    metas: List[Dict[str, Any]] = []
    for rec in records:
        for ci, chunk in enumerate(chunk_text(rec["text"], args.chunk_size, args.overlap)):
            texts.append(chunk)
            metas.append({**rec.get("meta", {}), "_chunk_index": ci})
    if not texts:
        print("[warn] 没有可索引的文本")
        return
    vectors = emb.encode_batch(texts)
    con.execute("DELETE FROM chunks WHERE doc_id=?", (doc_id,))  # 重入幂等
    for text, vec, meta in zip(texts, vectors, metas):
        con.execute(
            "INSERT INTO chunks(doc_id,source,chunk_index,text,dim,vec,meta) VALUES(?,?,?,?,?,?,?)",
            (doc_id, args.source, meta.get("_chunk_index", 0), text, emb.dim,
             _pack(vec), json.dumps(meta, ensure_ascii=False)),
        )
    con.commit()
    n = con.execute("SELECT COUNT(*) FROM chunks WHERE doc_id=?", (doc_id,)).fetchone()[0]
    con.close()
    print(f"[ok] 已入库 {n} 个文本块  doc_id={doc_id}  backend={emb.backend}  dim={emb.dim}")


def cmd_search(args) -> None:
    con = connect(args.db)
    row = con.execute("SELECT value FROM meta WHERE key='dim'").fetchone()
    dim = int(row[0]) if row else DIM
    backend_row = con.execute("SELECT value FROM meta WHERE key='backend'").fetchone()
    backend = backend_row[0] if backend_row else "hash"
    if args.backend == "auto" and backend == "sbert":
        args.backend = "sbert"
    emb = Embedder(args.backend)
    if emb.dim != dim:
        print(f"[warn] 查询后端维度({emb.dim})与库维度({dim})不一致，结果可能失真；建议用同后端重建索引", file=sys.stderr)
        dim = min(dim, emb.dim)
    qv = emb.encode(args.query)
    best: List[Tuple[float, sqlite3.Row]] = []
    for r in con.execute("SELECT id,doc_id,source,text,dim,vec,meta FROM chunks"):
        try:
            v = _unpack(r["vec"], r["dim"])
            score = sum(a * b for a, b in zip(qv[:len(v)], v[:len(qv)]))
        except Exception:
            continue
        best.append((score, r))
    best.sort(key=lambda x: x[0], reverse=True)
    results = []
    for score, r in best[:args.top_k]:
        results.append({
            "score": round(float(score), 4),
            "doc_id": r["doc_id"],
            "source": r["source"],
            "text": r["text"],
            "meta": json.loads(r["meta"] or "{}"),
        })
    con.close()
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for i, hit in enumerate(results, 1):
            print(f"\n--- [{i}] score={hit['score']}  doc={hit['doc_id']}  source={hit['source']} ---")
            print(hit["text"][:600])


def cmd_stats(args) -> None:
    con = connect(args.db)
    total = con.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    docs = con.execute("SELECT COUNT(DISTINCT doc_id) FROM chunks").fetchone()[0]
    dim = con.execute("SELECT value FROM meta WHERE key='dim'").fetchone()
    backend = con.execute("SELECT value FROM meta WHERE key='backend'").fetchone()
    print(json.dumps({
        "chunks": total, "documents": docs,
        "dim": int(dim[0]) if dim else None,
        "backend": backend[0] if backend else None,
        "db": os.path.abspath(args.db),
    }, ensure_ascii=False, indent=2))
    con.close()


def cmd_export(args) -> None:
    con = connect(args.db)
    with open(args.out, "w", encoding="utf-8") as fh:
        for r in con.execute("SELECT doc_id,source,text,meta FROM chunks"):
            fh.write(json.dumps({
                "doc_id": r["doc_id"], "source": r["source"],
                "text": r["text"], "meta": json.loads(r["meta"] or "{}"),
            }, ensure_ascii=False) + "\n")
    con.close()
    print(f"[ok] 已导出 {args.out}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="零依赖本地向量库（RAG 底座）")
    sub = p.add_subparsers(dest="cmd", required=True)
    pi = sub.add_parser("init"); pi.add_argument("--db", default="talent_index.db")
    pi.add_argument("--backend", default="auto", choices=["auto", "hash", "sbert"]); pi.set_defaults(func=cmd_init)
    pg = sub.add_parser("ingest"); pg.add_argument("--db", default="talent_index.db")
    pg.add_argument("--source", required=True); pg.add_argument("--source-type", default="auto",
                    choices=["auto", "json", "text", "md"])
    pg.add_argument("--doc-id"); pg.add_argument("--chunk-size", type=int, default=500)
    pg.add_argument("--overlap", type=int, default=80); pg.add_argument("--backend", default="auto",
                    choices=["auto", "hash", "sbert"]); pg.set_defaults(func=cmd_ingest)
    ps = sub.add_parser("search"); ps.add_argument("--db", default="talent_index.db")
    ps.add_argument("--query", required=True); ps.add_argument("--top-k", type=int, default=8)
    ps.add_argument("--backend", default="auto", choices=["auto", "hash", "sbert"])
    ps.add_argument("--json", action="store_true"); ps.set_defaults(func=cmd_search)
    pt = sub.add_parser("stats"); pt.add_argument("--db", default="talent_index.db"); pt.set_defaults(func=cmd_stats)
    pe = sub.add_parser("export"); pe.add_argument("--db", default="talent_index.db")
    pe.add_argument("--out", default="chunks.jsonl"); pe.set_defaults(func=cmd_export)
    return p


def main() -> None:
    args = build_parser().parse_args()
    if getattr(args, "source", None) and getattr(args, "source_type", "auto") == "auto":
        ext = os.path.splitext(args.source)[1].lower()
        args.source_type = "json" if ext in (".json", ".jsonl") else ("md" if ext in (".md", ".markdown") else "text")
    args.func(args)


if __name__ == "__main__":
    main()
