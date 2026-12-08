# writeback.md — 飞书写库 · 写回 · 去重 · 回读对账

落库是翻车高发区。本章覆盖 Feishu Base（多维表格）与 Feishu Sheet（电子表格）两套写回路径，以及通用的去重与对账。

---

## A. Feishu Base（多维表格）写库

### 解析与建表
- 解析链接：`lark-cli base +url-resolve --url <链接>` → base_token/table_id。
- ⚠️ `?table=<id>` 可能指向**仪表盘 block**：用 `lark-cli base +base-block-list --base-token <tok> --as user` 找真正 `type=table` 的 table_id。
- 建表：`+base-create --name <名> --table-name 人才库 --fields @fields.json`（fields.json 见 `schemas.md`）。
- 看结构：`+field-list` 看列与 select 选项。

### ⚠️ 必踩的坑（已验证）
1. **create_records 必须平铺**：元素是 `{"姓名":"x","国家/地区":["中国"]}`，**绝不能包** `{"fields":{...}}`，否则整批报 `Cell value does not match any supported shape`。
2. **select 单元格值 = 选项名数组**：单选 `["中国"]`、多选 `["a","b"]`；值必须是**已有选项名**，否则整条校验失败（`800010701 Request validation failed with N issues`，N=记录数）。写前用 `+field-list` 确认选项存在。
3. **重复写库**：二次写入产生重名重复行。写后用「唯一 rec_id 数」核对真实记录数；无 batch-delete 子命令，需 `+record-delete --record-id` 逐条删（保留信息最完整的一条）。

### 关键词选项预置（新标签到来时）
- `+field-list` 取 `关键词标签` 现有 options（**带 name 即可，不需 id**）→ 合并新标签 → `+field-update --field-id <id> --json @fu.json`。
- JSON 只含 `type/name/multiple/options`，按 name 匹配保留，提交「现有全部 + 新增」避免删旧选项。

### 批量写库
- `+record-batch-create --json @records.json`；单批 ≤200 条。
- 生成 payload：`{"create_records":[ {英文字段名:值}, ... ]}`，只写非空字段；必填默认项（如 `国家/地区=["中国"]`）可给。

### 看板 + 仪表盘
- `+view-create --json '{"name":"人才看板","type":"kanban"}'` → `+view-set-group --json '{"group_config":[{"field":"当前身份"}]}'`。
- `+dashboard-create` 后串行建 statistics/pie/bar/wordCloud 块，`+dashboard-arrange` 重排。

### 回读校验（分页坑）
- `--page-size 500` 会返回**空**，必须用 `--limit ≤200 --offset N` 翻页：`offset 0 limit 200` → `offset 200 limit 200`…直到 `has_more=false`。
- 用姓名子串在两次结果里都 grep，确认新名字都在。
- 总数对账：原始条数 + 写入条数 == 最终总条数，必须相等。

---

## B. Feishu Sheet（电子表格）写回

适用：用户给的是 spreadsheet 链接（飞书表格），要补全某几列。

### 核心命令
读（导出为 JSON，内含 `annotated_csv`）：
```
lark-cli sheets +csv-get --token <TOKEN> --sheet-id <SHEET_ID> --range "H2:J144" --format csv
```
写（单个/整块单元格，`--allow-overwrite` 默认 true）：
```
lark-cli sheets +cells-set --spreadsheet-token <TOKEN> --sheet-id <SHEET_ID> --range J40 --cells '[[{"value":"https://github.com/foo"}]]' --format json
```
清空单元格：`--cells '[[{"value":""}]]'`。

> ⚠️ 旗标是 `--format csv`（已废弃的 `--csv` 会报 unknown flag）；必须显式传 `--sheet-id`（否则报 specify at least one of --sheet-id or --sheet-name）。

### annotated_csv 解析（Python，务必用 csv 模块）
```python
import re, csv, io
def load_annotated(path):
    txt = open(path, encoding='utf-8').read()
    m = re.search(r'"annotated_csv":\s*"(.*)"', txt, re.S)
    raw = m.group(1).replace('\\n','\n').replace('\\u0026','&').replace('\\"','"')
    rows = {}
    for line in raw.split('\n'):
        if not line.startswith('[row='): continue
        rm = re.match(r'\[row=(\d+)\]\s*(.*)', line)
        # 用 csv.reader 解析（单元格含逗号/引号时朴素 split 会错位→写坏在线表）
        cells = next(csv.reader(io.StringIO(rm.group(2))))
        rows[int(rm.group(1))] = [c.strip() for c in cells]
    return rows
```
按 `[row=N]` 定位实际行号（不要数序号列，会错位）；任何"含子串"判定必须基于**完整单元格**。写后回读**逐行对原始行文本 search** 核验（csv.reader 遇未转义 `"` 会截断 parts[0] 产生假阴性，故优先用原始行文本）。

### 安全模式（只增不减）
1. 先 `csv-get` 拉实时值做**种子网格**。
2. 仅在「当前为空 / 占位符」的格写入目标值，其余原样回写。
3. 写前 **diff 计数 == 改动数**（校验"只增不减"要先规范化：先 `re.sub(r'\s+','',re.sub(r'[<>|^&]',' ',s))` 再比对，否则清洗后字符串比对会误报丢失）。

### 批量读缓存坑
- 大范围 `+csv-get`（如 H3:J40）可能返回**旧快照**（修正后导出仍显示旧值）。权威核验用单格范围 `lark-cli sheets +csv-get ... --range "J40:J40" --format csv` 抽行确认。sentinel 覆盖测试可验证 overwrite 是否生效。

### 整行写入减少调用
按行聚合变更 → 组装整行（未变列沿用现值）→ 连续行合并成块（每块 ≤8 行）→ `--range A{r0}:Q{r1}`。376 格变更可压缩成 15 次调用。

---

## C. 通用去重与对账

- **去重 key**：完整中文名 + 完整英文名（括号内去符号 ≥4 字符）。**绝不用英文名里的短音节**（li/wen）当 token，否则李磊误匹配文力(WEN Li) 把学生错删。两种姓名顺序（`中文（English）` 与 `English (中文)`）解析时都要覆盖。
- 多份 agent JSON 合并：field 级合并——文本取非空更长，列表取并集，保留最完整记录。
- 跨表行号 ≠ 姓名：写前按姓名列确认目标行，勿假设 row 6 = 某人。
- 写后验证清单：唯一 rec_id 数 == 唯一姓名数（无重复）；身份/职级分布合理；带 GitHub/Scholar/主页 条数符合预期；关键词标签覆盖条数 == 总条数。

---

## D. 环境坑（与 SKILL.md 一致，写回场景特化）
- Python 子进程调 lark-cli 会找不到命令（WinError 193）→ 在 **Bash 里直接调** lark-cli，或用 Bash 循环。
- 沙箱可能拦截 `.lark-cli/cache/.probe` 写入（非致命，写已成功）；`+field-list`/`+record-list` 仍返回数据。
- Windows 控制台 GBK 乱码：设 `PYTHONIOENCODING=utf-8` 或脚本内重绑 stdout；JSON 文件本身始终合法 UTF-8。
