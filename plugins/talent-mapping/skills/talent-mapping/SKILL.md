---
name: talent-mapping
description: 人才情报与 Mapping 引擎（RAG 增强版，猎头式从零挖人主线）。当用户手上没有任何人资料、只有目标公司/实验室/方向，要像猎头一样从公开源挖出候选人并拿到邮箱/GitHub/主页/组织架构时使用；也支持把已有简历PDF解析入库。内置 prospect.py（公开API发现+联系方式富集+优先级排序）与零依赖 RAG 向量库（语义检索找相似人才）。覆盖具身智能/VLA/人形机器人、学术与工程人才。真实性第一、宁缺勿滥、查不到留空、绝不编造邮箱。触发词：挖人/猎头/人才情报/mapping/建人才库/地毯式搜集某方向人才/具身智能人才/找邮箱GitHub/梳理公司组织架构/相似人才检索。
agent_created: true
---

# 人才情报与 Mapping 引擎（RAG 增强版 · 从零挖人主线）

**核心场景**：用户手上**没有任何人的资料**，只有一个目标（公司 / 实验室 / 方向 / 院校），要像猎头一样从零把人挖出来，并拿到邮箱、GitHub、主页，最后落成可检索人才池或组织架构。

把"从零发现候选人 → 联系方式富集 → 优先级排序 → 核验消歧 → 落库 → RAG 沉淀复用"固化为可复用流程。
如果用户**已经有简历 PDF**，才走补充流程 `resume_ingest.py` 解析入库——这不是主线。

> 模型基座：本 skill 以 hy3 编写，指令模型无关。
> 本 skill 可由专家包 `talent-mapping`（人才情报与 Mapping 专家）自动加载，也可单独安装。

---

## 0. 配置块（第一条规则：所有参数来自这里，禁止硬编码机构名/人名）

每次启动先和用户确认下列项，缺省用方括号默认值：

```
target.domain   : [目标机构/会议/方向，例如 "具身智能" / "宇树科技" / "某大学 AI 实验室"]
target.role     : academic | fullstack | frontend | backend | embodied  ← 决定 schema
target.seeds    : [起始：公司名 / GitHub org / 实验室 / 方向关键词 / 已知人名]
target.scope    : [深度：仅核心成员 / 含学生 / 含上下游]
mode            : sourcing | resume_ingest   ← 默认 sourcing（从零挖人）；仅"已有简历"时选后者
sink.type       : feishu_base | feishu_sheet | local_csv | local_html
sink.ref        : [飞书链接或 base_token/table_id]
lark.identity   : user | bot        ← 默认 user
rag.enabled     : true | false      ← 默认 true（沉淀人才、找相似的人）
rag.db          : [默认工作目录 talent_index.db]
rag.backend     : auto | hash | sbert
output.extra    : [是否要 HTML 完成报告]
```

**role 切换**：`academic`/`embodied` → 学术/具身智能字段 + 学术源；`fullstack/frontend/backend` → 工程字段 + 代码源。`target.role=embodied` 时先读 `references/embodied.md`。
**mode=sourcing 时必读 `references/sourcing.md`（主线 SOP）**；mode=resume_ingest 读 `references/rag.md`。

---

## 1. 标准流程（6 阶段，从零挖人主线）

### 阶段 1 · 定义目标与 schema
- 解析用户意图 → 填配置块；确认 `mode`（默认 sourcing）。
- 按 `target.role` 从 `schemas.md` 取字段模板（具身智能见 `embodied.md`）。
- 确定 sink（飞书 Base/Sheet 或本地 CSV/HTML）。

### 阶段 2 · 解析并连接 sink
- **feishu_base**：`lark-cli base +url-resolve --url <链接>`；`?table=<id>` 可能是仪表盘 block，用 `+base-block-list` 找真正 `type=table` 的 table_id。
- **feishu_sheet**：`lark-cli sheets +csv-get ... --format csv` 导出；写回 `+cells-set`。
- **local_csv / local_html**：见 `references/sink_local.md`，无需飞书。

### 阶段 3 · 从零发现候选人（sourcing 核心，见 `sourcing.md`）
- 用 `scripts/prospect.py discover` 从公开源挖人，**不知道姓名也能挖**：
  ```bash
  python prospect.py discover --source arxiv --keywords "vision language action" --limit 100 --out arxiv.json
  python prospect.py discover --source github --org <公司org> --contributors --out gh.json
  python prospect.py discover --source openalex --keywords "<机构> robotics" --out oa.json
  python prospect.py discover --source s2 --keywords "<姓名/机构>" --out s2.json
  ```
- 学术/具身智能靠 arXiv/S2/OpenAlex 论文作者；工程/公司靠 GitHub org 成员+贡献者+官网 team 页。
- 多源结果用 `prospect.py merge --input *.json --out merged.json` 按完整姓名跨源去重。

### 阶段 4 · 联系方式富集 + 优先级排序（sourcing 核心）
- 联系方式获取顺序（`sourcing.md` 第4节）：GitHub profile 公开字段 → 个人主页/论文页用 `prospect.py page --url <URL>` 抽邮箱/GitHub/Scholar → 论文 PDF 用 `resume_ingest.py` 抽通讯邮箱。
- **禁止猜测邮箱**：`firstname.lastname@company.com` 类推测最多作为线索提示，不作为字段值。
- `prospect.py shortlist --affiliation <目标机构> --topic <方向>` 打分排优先级，先攻坚高分候选人。
- **mode=resume_ingest 补充**：用户确实有简历 PDF 时，`resume_ingest.py --into-db` 解析入库（见 `rag.md`）。

### 阶段 5 · 消歧与验真（最硬核，见 `references/verify.md`）
- **真实性第一、宁缺勿滥、只增不减、查不到留空**。
- 强证据：学术=导师共著；工程=仓库贡献图/org 成员/同产品团队/本人主页自挂。
- 证据分级 A/B 可写、C/D/E 丢弃；联系方式一律 B 级待核验；Scholar/GitHub ID 逐人验真。
- URL 清洗三步走；同名合并页、罗马化变体、研究方向关键词过滤（具身智能见 `embodied.md` 第6节）。

### 阶段 6 · 去重 → 归一 → 安全写回 → 回读 → RAG 沉淀
- 飞书 sink 见 `writeback.md`，本地 sink 见 `sink_local.md`；按完整姓名去重，select 值=选项名数组，只增不减，单批 ≤200，回读对账。
- RAG 沉淀（rag.enabled=true）：`rag_store.py ingest --source shortlist.json` 入库；`rag_store.py search --query "..."` 找相似人才/复用线索。

---

## 2. 铁律速查

1. **从零挖人先发现再富集**：不知道姓名时不要凭空找邮箱，先用 `prospect.py discover` 捞人。
2. **不编造联系方式**：查不到留空；猜测邮箱禁止当真值写入；脚本抽的邮箱是 B 级待核验。
3. **RAG 召回 ≠ 证据**：向量检索只做召回辅助，身份确认仍走 verify.md。
4. **select 单元格值 = 已有选项名数组**；**create_records 必须平铺**，绝不包 `{"fields":{...}}`。
5. **去重按完整姓名**（含 `中文（English）`/`English (中文)` 跨源写法），绝不用短音节。
6. **URL 清洗三步走**：代理对剔除 + CJK→`&` 修复 + 末尾标点清理。
7. **429 退避 + 磁盘缓存**（≥1.5s）；公开 API 遵守限速，GitHub 匿名 60/h。
8. **证据分级**：A/B 可写，C/D/E 丢弃；同名合并页代表作只从强证据子集选。
9. **写回只增不减**：先拉实时种子，仅空/占位格写入；写前 diff 计数 == 改动数；写后回读核验。
10. **跨表行号 ≠ 姓名**：写前按姓名列确认目标行；annotated_csv 用 `csv` 模块解析。

---

## 3. 环境

- **Python**：无 `python3` 时用托管解释器绝对路径（示例 `C:/Users/34287/.workbuddy/binaries/python/versions/3.13.12/python.exe`，按实际替换）。所有脚本仅用标准库，零依赖。
- **脚本在 `scripts/`**：`prospect.py`（从零挖人）、`rag_store.py`（向量库）、`resume_ingest.py`（简历补充）、`org_map.py`（组织架构）。可选 `pip install sentence-transformers` 升级真语义向量。
- **飞书 sink** 需本机 `lark-cli` 已登录；sourcing 发现阶段与本地 sink / RAG **不需要飞书**。
- lark-cli 在 Bash 里直接调（不要用 python subprocess）；沙箱外需 `dangerouslyDisableSandbox: true`。

---

## 4. references / scripts 索引

| 文件 | 内容 |
|---|---|
| `references/sourcing.md` | ★ 从零挖人主线 SOP：6 步流程 / 数据源对照 / 联系方式富集 / 合规 |
| `references/embodied.md` | 具身智能关键词 / 公司种子 / 组织架构 / 质检 |
| `references/verify.md` | 消歧 / 验真 / 证据分级 / URL 清洗 / 数据源 / 占位符 |
| `references/schemas.md` | 学术 17 字段 / 工程字段 / 建表 field-json |
| `references/writeback.md` | Feishu Base/Sheet 写回 / 去重 / 回读对账 |
| `references/discover.md` | 车轮式·地毯式外扩 / 并行 agent（已有种子时扩展聚类用） |
| `references/sink_local.md` | CSV(UTF-8-BOM) / 自包含 HTML 看板 |
| `references/rag.md` | 向量库用法 / 后端 / 简历解析 / 隐私（补充流程） |
| `scripts/prospect.py` | ★ 从零挖人：discover(s2/openalex/github/arxiv) / page / merge / shortlist |
| `scripts/rag_store.py` | 零依赖向量库：init/ingest/search/stats/export |
| `scripts/resume_ingest.py` | 简历 PDF → 结构化档案 + 入向量库（补充） |
| `scripts/org_map.py` | 组织架构：github / page / aggregate |

---

## 5. 最小上手示例

用户："帮我把国内具身智能 VLA 方向的人才挖出来做个表，我手上没有任何人资料。"

→ 配置块：`mode=sourcing, target.domain=具身智能VLA, target.role=embodied, target.seeds=[宇树/银河通用/智元], sink.type=local_html, rag.enabled=true`
→ 阶段1：读 `embodied.md` + `sourcing.md`，取工程字段模板。
→ 阶段3：`prospect.py discover --source arxiv --keywords "vision language action" --limit 100` + `--source github --org unitreerobotics --contributors`；merge 去重。
→ 阶段4：`prospect.py page` 对高分候选的主页抽邮箱/GitHub；`shortlist` 排优先级（查不到邮箱留空，不猜）。
→ 阶段5：`verify.md` 逐人验真，剔除合作者污染，联系方式标 B 级。
→ 阶段6：本地 HTML 看板 + `rag_store.py ingest` 沉淀；交付时说明哪些人查到联系方式、哪些留空。
