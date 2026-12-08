# discover.md — 车轮式 · 地毯式发现

把一张飞书表（Base/Sheet）当作"人才/实体池"，在已有记录基础上**车轮式、地毯式**地搜集更多相关聚类（师门、课题组、实验室、机构、技术团队），写回表格，没查到的字段留空。

适用：用户丢一个 sink + "多搜集相关 X，补充到表，没搜集到的留空" / "车轮式/地毯式搜集"。本文聚焦**流程与踩坑**，原子命令见 `writeback.md` 与 `SKILL.md`。

---

## 核心流程（8 步）

### 1. 解析 sink 与真实数据表
- Base：URL 里的 `?table=<id>` **可能指向仪表盘 block**，先 `+base-block-list --base-token <tok> --as user`，从输出找真正 `type=table` 的 `table_id`。拿到 base_tok、table_id 后全程 `--as user`。
- Sheet：用 `csv-get` 导出确认范围。

### 2. 导出已有记录，解析 schema
- Base：`+record-list --base-token <tok> --table-id <tbl> --page-size 200 --format json --as user > existing.json`
  - JSON 结构坑：`d['data']['data']` 是**二维数组**（每行按 `field_id_list` 顺序的位置值）；`d['data']['field_id_list']` 是字段 id；`d['data']['fields']` 是**字段名**（与 field_id_list 一一对应）。取某字段：先 `idx = fields.index('字段名')`，再 `row[idx]`。
  - ⚠️ 注意：`+record-list` 无 `--format json` 时返回 **Markdown 表格**，需自行解析取现有姓名。
- 写出 `existing_names.txt`（按聚类字段分组）用于后续去重。

### 3. 识别"聚类维度"与已有聚类
- 通常有一列如 `实验室/师门`（学术）或 `公司/团队`（工程）（或 机构/方向）。把已有记录按该列分组，看清已有哪些聚类、每个聚类多少人——这就是"地毯式"要扩展的骨架。

### 4. 车轮式发现更多相关聚类
- 先判定聚类本质：
  - 学术"师门/导师组" → 沿导师关系外扩（同院其他导师、合作导师、毕业去向师门）。
  - 工程"技术团队/org" → 沿仓库贡献图、子团队、上下游合作团队、同技术会议 speaker 圈外扩。
  - 机构 → 沿子机构/分支外扩。
- 用 **并行 Agent（general-purpose，`run_in_background:true`）** 做网络调研，每个 Agent 负责一类聚类（如：React 生态 / Vue 生态 / Node 生态 / 更广的云原生列表）。给 Agent 明确指令：**只产出结构化 JSON、宁缺勿滥、标注来源**。
- 每个 Agent 输出统一 schema 的 JSON 数组（字段名与表格一致，键用英文名）。

### 5. 合并 + 去重
- 脚本合并多个 `research_*.json`，字段 union。
- 去重：用 `existing_names.txt` 做中文名精准匹配 + 英文名小写匹配；注意姓名格式两种（`中文（English）` 与 `English (中文)`）都要覆盖。
- **去重只看"已存在"，不删新数据内部的重复。**

### 6. 数据质量把关（关键！）
- 调研 Agent 极易把**合作者/共同一作/一次开源协作的合作者误判为本聚类成员**（典型：爬到某导师的论文，把合作单位作者当成该导师学生；或爬到某 repo，把一次性 contributor 当成核心成员）。
  - 做法：对可疑人名用 WebSearch/WebFetch 核对官方教师页/主页/团队归属/仓库 contributors。
  - 学术：只保留"确属该聚类（本校本组/确为该导师学生）"的人；剔除时按 `英文名集合 ∪ 中文名集合` 双向匹配，避免姓名顺序不同漏删。
  - 工程：只保留"确属该团队/org 成员 / 同产品团队核心"的人，剔除偶然 contributor。
- 真实可查才填，绝不编造。缺失字段**留空**（用户要求"留空处理"）。

### 7. 归一化 + 生成写回 payload
- 姓名统一为 `中文（English）` 格式（兼容两种来源顺序）。
- 只写**非空**字段；给少数必填默认项（如 `国家/地区=["中国"]`、`公司/团队=<聚类名>`）。
- 生成 `{"create_records":[ {字段:值}, ... ]}`，单批 ≤200 条。

### 8. 写回 + 校验
- 写回：`+record-batch-create --base-token <tok> --table-id <tbl> --json @batch-create.json --as user`
  - `@file` 语法是 **`@batch-create.json`**（直接 @+路径，不是 `file=...`）。
  - 返回 `record_id_list`，长度即写入条数。
- 校验（分页坑）：`--page-size 500` 返回**空**，必须用 `--limit ≤200 --offset N`。先 `offset 0 limit 200`，再 `offset 200 limit 200`…直到 `has_more=false`。用中文名子串在两次结果里都 grep，确认新名字都在。
- 总数对账：原始条数 + 写入条数 == 最终总条数，必须相等。

---

## 姓名解析正则
```
^(.*?)\s*[（(]([^（）()]+)[）)]\s*$
```
取英文/中文时两种顺序（`中文（English）` 与 `English (中文)`）都要处理。

---

## 环境坑（必看）
- **没有 `python3`**，用托管解释器（示例 `C:/Users/34287/.workbuddy/binaries/python/versions/3.13.12/python.exe`，替换为你的实际路径）。
- Windows 终端中文乱码：脚本内 `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')` 且运行加 `-X utf8`。JSON 文件本身始终是合法 UTF-8，乱码只是终端显示，不影响写回。

---

## 原则
- **真实性 > 完整性（宁缺勿滥）**：宁可少填、留空，也不写入未核实或误归类的记录。
- **车轮式**：从已有聚类沿关系边外扩一圈再外扩一圈，而不是一次性广撒网。
- **地毯式**：覆盖同类聚类的尽可能多分支，不遗漏明显的同院/同技术圈/同团队分支。
