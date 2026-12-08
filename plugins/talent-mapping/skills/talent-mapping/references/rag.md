# rag.md — RAG 向量库：把简历 / 论文 / 网页变成可检索记忆

本 skill 内置一个**零依赖本地向量库**（`scripts/rag_store.py`）：SQLite 存向量 + 特征哈希（hashing trick）生成稠密向量 + 余弦相似度检索。任何装了 Python 3.9+ 的机器开箱即用，不需要 pip install，也不调用任何外部 API。这样 RAG 不是概念，而是实际跑起来的检索能力。

## 何时用 RAG（与映射流程的结合点）

| 场景 | 用法 |
|---|---|
| 简历 PDF 批量入库 | `resume_ingest.py --into-db` 边解析边入向量库 |
| 论文 / 主页 / 抓取网页沉淀 | 用 `rag_store.py ingest` 把文本/JSON 切块入库 |
| "找和某人相似的人" | `search --query "<某人的研究方向+关键词>"` 返回相近档案 |
| 大规模人才池里做语义召回 | 先 `search` 粗召回候选，再用 `verify.md` 逐人验真，避免全量遍历 |
| 组织知识沉淀 | 把历史 mapping 报告、公司 team 页入库，下次直接检索复用 |

## 三步上手（命令在 scripts/ 目录下执行）

```bash
PY="python"   # Windows 用托管解释器绝对路径，示例见 SKILL.md「环境」

# 1) 初始化（backend=hash 零依赖；auto 会优先用 sentence-transformers）
$PY rag_store.py init --db talent_index.db --backend hash

# 2) 入库：结构化 JSON 或纯文本/Markdown
$PY rag_store.py ingest --db talent_index.db --source people.json --source-type json
$PY rag_store.py ingest --db talent_index.db --source team_page.md --source-type md

# 3) 检索（--json 供 Agent 程序化消费）
$PY rag_store.py search --db talent_index.db --query "具身智能 VLA 清华" --top-k 8 --json
$PY rag_store.py stats  --db talent_index.db
$PY rag_store.py export --db talent_index.db --out chunks.jsonl
```

JSON 支持三种形态：list of dict、`{"records":[...]}` / `{"people":[...]}`、单个 dict。
每条记录若有 `content`/`text` 字段则以其为索引文本，否则自动把全部标量字段拼成文本。

## 向量后端选择（重要，务必对齐）

- `hash`（默认推荐）：内置特征哈希，中英文字符 n-gram + 词 token，512 维。确定性、零依赖、跨机器一致。语义是"词面+共现"级，够用于召回与去重辅助。
- `sbert`：真实语义向量（多语言 MiniLM），首次会下载模型、需联网；语义更强但重。
- `auto`：有 sentence-transformers 就用它，否则回退 hash。

⚠️ **入库和检索必须用同一个后端**。`stats` 会显示库所用的 backend/dim；检索时若发现不一致会告警。要换后端就删库重建。

## 与 verify.md 的关系（真实性铁律不放松）

RAG 只负责"召回候选"，**绝不负责"确认身份"**。搜索结果里的姓名/链接/代表作：
- 必须经过 `verify.md` 的证据分级（A/B 可写，C/D/E 丢弃）才能写入人才库；
- 同名、罗马化变体、 Scholar/GitHub ID 逐人验真的规则完全适用；
- 证据不足宁缺勿滥、留空。RAG 召回 ≠ 证据。

## 隐私与合规

- 简历 PDF 含个人邮箱/电话，属于个人信息。仅在合法授权范围内解析与入库；对外分享向量库文件前先脱敏或获得授权。
- `org_map.py page` 只抓公开网页正文；遵守目标站点的 robots.txt 与限速，不做登录绕过、不对抗反爬。
- 邮箱抽取结果标记为"证据等级 B（待人工核验）"，不自动外发任何邮件。

## 可选升级（非必需）

需要更强语义检索时，可联网安装：
```bash
pip install sentence-transformers chromadb
```
然后用 `--backend sbert` 重建索引。核心流程不依赖这两项。
