# schemas.md — 字段模板与建表规范

`target.role` 决定用哪套 schema。两套模板都给出「中文列名 → 英文字段名 → 类型/选项」，agent 内部用英文名构建 JSON，写库/写回时映射回中文列名。

---

## A. 学术人才（role = academic）

照抄 17 列即可，覆盖教授/学生/导师/师门，且含学生（博士生/硕士生）而不只是老师。

| 中文列名 | 英文字段名 | 类型 / 选项 |
|---|---|---|
| 姓名 | name | 文本（统一 `中文（English）` 格式） |
| 学校/单位 | school_unit | 文本 |
| 国家/地区 | country_region | 单选：中国/美国/新加坡/其他 |
| 当前身份 | identity | 单选：教授/副教授/助理教授/研究员/副研究员/博士后/博士生/硕士生/工程师/其他 |
| 最高学历 | highest_degree | 单选：博士/硕士/本科/在读博士/在读硕士/其他 |
| 入学/毕业时间 | time | 文本 |
| 个人主页 | homepage | 文本 / url |
| Google Scholar | scholar | 文本 / url |
| GitHub | github | 文本 / url |
| 邮箱/联系方式 | contact | 文本 |
| 简历 | resume | 文本 / url |
| 导师/合作导师 | advisor | 文本 |
| 研究方向 | direction | 文本 |
| 关键词标签 | keywords | **多选**（易扩展） |
| 代表论文/项目 | representative | 文本 |
| 主要贡献 | contribution | 文本 |
| 实验室/师门 | lab | 文本（聚类维度） |

**建表 field-json 规范**：`+base-create --name <名> --table-name 人才库 --fields @fields.json`。
`fields.json` 每行一个字段，select 字段带 `options`（建表时一次给足，避免后续频繁 update）：

```json
[
  {"name":"姓名","type":"text"},
  {"name":"国家/地区","type":"single_select","options":[{"name":"中国"},{"name":"美国"},{"name":"新加坡"},{"name":"其他"}]},
  {"name":"当前身份","type":"single_select","options":[{"name":"教授"},{"name":"副教授"},{"name":"助理教授"},{"name":"研究员"},{"name":"副研究员"},{"name":"博士后"},{"name":"博士生"},{"name":"硕士生"},{"name":"工程师"},{"name":"其他"}]},
  {"name":"最高学历","type":"single_select","options":[{"name":"博士"},{"name":"硕士"},{"name":"本科"},{"name":"在读博士"},{"name":"在读硕士"},{"name":"其他"}]},
  {"name":"关键词标签","type":"multi_select","options":[]},
  {"name":"个人主页","type":"text"},
  {"name":"Google Scholar","type":"text"},
  {"name":"GitHub","type":"text"},
  {"name":"邮箱/联系方式","type":"text"},
  {"name":"导师/合作导师","type":"text"},
  {"name":"研究方向","type":"text"},
  {"name":"代表论文/项目","type":"text"},
  {"name":"主要贡献","type":"text"},
  {"name":"实验室/师门","type":"text"}
]
```

> 列可增减，但**select 选项必须建表时预置或写前 `+field-list` 确认存在**；新标签到来时见 `writeback.md`「关键词选项预置」。

---

## B. 工程人才（role = fullstack / frontend / backend）

相对学术版改造：去掉导师/学历/师门，换成技术栈、代表项目、开源贡献、活跃度、业务域、关系。

| 中文列名 | 英文字段名 | 类型 / 选项 |
|---|---|---|
| 姓名 | name | 文本（`中文（English）` 或 `English`） |
| 当前身份/职级 | role_title | 单选：首席/资深/中级/初级/独立开发者/学生/其他 |
| 所在地 | location | 文本 |
| 公司/团队 | company_team | 文本（聚类维度） |
| 技术栈 | tech_stack | **多选**：React/Vue/Angular/Node/Svelte/TypeScript/Python/Go/Rust/Java/Kotlin/Swift… |
| 代表项目/仓库 | projects | 文本（repo URL 或项目名） |
| 开源贡献 | oss_contribution | 文本（核心维护/贡献者/作者） |
| 个人站/博客 | homepage | 文本 / url |
| GitHub | github | 文本 / url |
| 社交(X/LinkedIn) | social | 文本 / url |
| 活跃度 | activity | 文本（GitHub stars / 贡献数 / follower） |
| 关键词标签 | keywords | **多选** |
| 关系 | relation | 单选：同事/mentor/同团队成员/独立 |
| 业务域 | domain | **多选**：Web/移动/基础设施/数据/AI/DevTools/DesignSystem |
| 代表产出 | outputs | 文本（文章/演讲/开源库） |
| 核验说明 | verify_note | 文本（证据等级与来源，必留） |

**建表差异**：`tech_stack`、`keywords`、`domain` 为 **multi_select**；`role_title`、`relation` 为 single_select。工程 schema 不需要"导师共著"强证据，改用"仓库贡献图/org 成员/同产品团队"（见 `verify.md`）。

---

## C. role 切换要点

- `academic` → 用 A 模板 + `verify.md` 学术数据源（DBLP/Scholar/OpenAlex/arXiv/S2）。
- `fullstack/frontend/backend` → 用 B 模板 + `verify.md` 工程数据源（GitHub/Stack Overflow/会议/npm·Pypi/portfolio/X）。
- 两者共用：姓名归一化规则、URL 清洗、证据分级、去重规则、安全写回、回读对账。
- 用户自定义列时，只需保证：文本列直接写；任何"下拉"列先确认选项存在；`verify_note` 永远保留作为证据链。
