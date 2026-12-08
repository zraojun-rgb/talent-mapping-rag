# 示例数据

本目录提供可运行示例，验证从零挖人链路（无需真实数据）。

- `p.json`：两条人才档案（用于验证 RAG 向量库 ingest/search）
- `resume.txt`：文本简历样例（验证 `resume_ingest.py` 的邮箱/GitHub/学历/技能抽取）

## 验证 RAG 向量库（在 scripts/ 目录下执行）

```bash
PY=python   # Windows 用托管解释器绝对路径
S=../../plugins/talent-mapping/skills/talent-mapping/scripts
DB=../examples/demo.db

$PY "$S/rag_store.py" init --db "$DB" --backend hash
$PY "$S/rag_store.py" ingest --db "$DB" --source p.json --source-type json
$PY "$S/rag_store.py" search --db "$DB" --query "具身智能 VLA" --top-k 3
$PY "$S/rag_store.py" stats --db "$DB"
$PY "$S/resume_ingest.py" --input resume.txt --out people.json --into-db "$DB"
```

## 验证从零挖人（会联网访问公开 API）

```bash
# 按 arXiv 论文挖 VLA 方向候选人
$PY "$S/prospect.py" discover --source arxiv --keywords "vision language action" --limit 20 --out arxiv.json
# 按公司 GitHub org 挖人 + 贡献者
$PY "$S/prospect.py" discover --source github --org unitreerobotics --contributors --out gh.json
# 跨源合并去重
$PY "$S/prospect.py" merge --input arxiv.json gh.json --out merged.json
# 按优先级排序
$PY "$S/prospect.py" shortlist --input merged.json --affiliation 宇树 --topic VLA --out shortlist.json
```

看到 `score > 0` 的检索结果与发现/去重/排序的数字，即表示链路正常。
