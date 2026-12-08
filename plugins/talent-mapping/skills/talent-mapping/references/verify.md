# verify.md — 消歧 · 验真 · 证据分级 · URL 清洗 · 数据源

本文件是整套引擎的"可信度心脏"。**真实性第一、宁缺勿滥、只增不减**是最高原则：宁可少填、留空，也绝不写入未核实或误归类的记录。

---

## 1. 强证据规则（领域相关）

### 学术：导师共著 = 唯一强证据
- 候选论文作者列表中**必须含所列导师的 given+family 名**，才算该学生代表作。
- 仅凭"单位含目标机构 / 摘要含机构名"一律视为同名误归因，**必须拒绝**（曾误匹配到医学手术、UAV/SVM、采矿安全等完全不同学科论文）。
- 导师论文页会混入他人同名论文 → 用研究方向关键词预过滤再排序。

### 工程：仓库贡献图 / org 成员 / 同产品团队 = 强证据
- 判定"某人属于某团队/某技术圈"的强证据：GitHub org 成员列表、同一 repo 的 contributors、同一产品团队的公开成员页、本人主页自挂。
- 类比学术的"导师共著"：工程里**共现仓库 / 同 org / 同团队**是可靠的关系边，用来把"合作过的人"和"真正属于该团队的人"区分开（防止把一次开源协作的合作者误判为核心成员）。

---

## 2. Google Scholar / GitHub ID 逐人验真

**ID 极易错配，必须逐人验真，绝不盲信"上一轮已确认"。**

1. **检索「ID 串 + 姓名」**（如 `OBUwP_oAAAAJ 邓小铁`）：若聚合页（Bing Academic / AMiner / csauthors）明确把该 ID 与「正确姓名 + 机构」绑定 → 可信（A 级）。
2. **抓本人官方主页**找 `scholar.google.com/citations?user=` 反链：主页直链即本人（非实验室聚合页、非同名者）→ 可信（B 级）。
3. **裸 ID 检索返回无关内容**（液压油/固件/消防局/其他学科同名者）→ ID 不可信，留空。
4. **官方主页无任何 Scholar/GitHub 链接** → 该人无可靠 ID，**留空**（宁缺勿滥）。

> 真实翻车案例：某轮声称 4 个教授 Scholar ID「已验真」，复核时 3 个裸 ID 检索全是垃圾页、官方主页也无链接 → 只有 1 个（聚合页绑定机构）是真的，其余必须留空。

GitHub 同理：由本人 `*.github.io` 可反推 `github.com/用户名`（A 级）；实验室子域（zero-lab-pku、pku-epic）属组织账号，**不可用于个人**。

---

## 3. 证据分级（只写 A/B）

| 等级 | 含义 | 处理 |
|---|---|---|
| A | 本人主页 / 官网自挂 / 本人 GitHub 主页 | **可写** |
| B | 实验室 / 官方页 / org 成员页 | **可写** |
| C | 推导（如"同姓同单位推断"） | 丢弃 |
| D | 第三方聚合（未交叉验证） | 丢弃 |
| E | 重名疑似 | 丢弃 |

---

## 4. URL 清洗三步走（必做，飞书读出/网络来源都可能有脏字符）

```python
import re
def clean_url(url):
    if not url: return ""
    # 1) 强清洗：只保留 ASCII 可打印 + %xx 编码
    ascii_parts = re.findall(r'%[0-9A-Fa-f]{2}|[!-~]', url)
    url = ''.join(ascii_parts)
    # 2) CJK 字符（被错误存储的代理对/中文字）当成 & 修复
    url = re.sub(r'[\u4E00-\u9FFF]+', '&', url)
    # 3) 末尾标点清理
    return url.rstrip('.,;)。，；:：')
```
常见笔误：`&` 被填成 `和`/`与` 等中文字符，导致 `?user=XXX&hl=en` 变成 `?user=XXX和hl=en`。Scholar URL 特化：`?user=([A-Za-z0-9]+)` 即可，国内打不开 Google 时不强求 `&hl=en` 后缀。

---

## 5. 同名消歧（通用铁律）

- **同名合并页**：DBLP/OpenAlex 会把同名不同人合并进一个作者实体。从整个作者页挑代表作 → 必然挑到别人。唯一可靠解法：代表作只从「强证据关系」子集里选（学术=导师共著；工程=同 repo/org/团队），查不到就留空。
- **用 PID/账号，不用姓名**：DBLP 里 `Hao Dong` 与 `Hao Dong 0003` 是两人；`re.sub(r'\d','',name)` 式归一化会串号。确认 PID 归属：抓 `dblp.org/pid/<PID>.xml` 看 `<note type="affiliation">` 是否含目标机构。
- **高频名用双实体检索**：查 "He Wang" 前 30 条全是 Hengyou Wang、Andre Wang He → 改用双作者/双账号检索。
- **姓氏罗马化变体**：Lyu/Lv/Lu、Xie/Hsieh、Zhang/Chang、Xu/Hsu、Zhou/Chou、Guo/Kuo、Lou/Lo/Lau。单一拼写查不到时换变体重试（吕江燃=Jiangran **Lyu**，按 Lv 查全落空）。
- **研究方向关键词过滤**：建「研究方向 → 主题关键词」映射，比对代表论文标题+会议名；不命中标为可疑，人工过一遍（能抓真错配：具身智能的人挂了"齿轮箱故障诊断"）。

---

## 6. 数据源与配额（学术 & 工程）

### 学术
| 源 | 端点 | 配额/坑 |
|---|---|---|
| DBLP 作者页 | `dblp.org/pid/<PID>.xml` | 会 429（返回空结果），加 Retry-After 退避 + 磁盘缓存，间隔 ≥1.5s |
| DBLP 双作者 | `dblp.org/search/publ/api?q=author:A:author:B:&format=json` | 直接查师生/合作关系共著 |
| OpenAlex | `api.openalex.org/works?filter=author.id:X,institutions.ror:Y` | **每日预算制**，超了返回 429 + `dailyRemainingUsd` |
| arXiv | `export.arxiv.org/api/query?search_query=au:"A" AND au:"B"` | 无限制，需 ≥3s 间隔 |
| Semantic Scholar | `api.semanticscholar.org/graph/v1/author/search?query=<姓名>` → `author/{id}/papers` | `externalIds.DBLP` 比名字可靠；`externalIds.GoogleScholarId` 常空 |

### 工程
| 源 | 端点 | 说明 |
|---|---|---|
| GitHub 用户搜索 | `api.github.com/search/users?q=topic:react+location:china&sort=followers` | 按技术 topic / 地区 / follower 排序 |
| GitHub org 成员 | `api.github.com/orgs/<org>/members` | Vercel/Meta/Google/Vue 团队核心成员 |
| GitHub 用户仓库 | `api.github.com/users/<u>/repos?sort=stars` | 取代表项目与 stars 活跃度 |
| Stack Overflow | `api.stackexchange.com/2.3/users?order=desc&sort=reputation&tag=reactjs` | 按技术 tag 取高赞答主 |
| 技术会议 speaker | React Conf / Vue Conf / NodeConf / JSConf 官网 speaker 页 | WebFetch 抓 speaker 名单 |
| npm / Pypi | `registry.npmjs.org/-/user/<user>/packages` / `pypi.org/user/<user>/` | 包作者/维护者 |
| 个人 portfolio / 博客 | Dev.to（tag）、Medium、个人站 | WebSearch "姓名 github/portfolio" |
| X / LinkedIn | WebSearch 反查 | 反爬强，仅作补充证据 |

> GitHub 匿名 60 次/小时、search 10 次/分；沙箱网络可能仅放行飞书域，GitHub 直连不可达时退化到 Bash + 托管 python `urllib` 直连（放行 github.com / dblp.org / semanticscholar.org / 各校域名）。

---

## 7. 占位符清理（写回前判定"是否算已填"）

占位符关键词（务必全收录，否则会把"未确认…/待核验/无唯一"误判为已填）：
`未公开|未核验|未找到|未确认|待核验|无公开|无唯一|无确|不适用|留空|占位|待补|暂无|不详|未知` 或 `^\s*(N/?A|-|—|\.)\s*$`。
- 学术列映射（A–Q 示例）：H=个人主页, I=Scholar, J=GitHub, K=邮箱, L=导师, M=方向, N=关键词, O=代表论文, P=主要贡献, Q=核验说明。
- **核验说明（verify_note）一律保留**作为证据链，永不清除。

---

## 8. 质检清单（写库前）

- 方向 vs 论文/项目主题：代表产出标题+技术栈命中研究方向关键词，不命中标可疑。
- 同名合并页：确认代表作来自强证据子集。
- ID 验真：Scholar/GitHub ID 已逐人交叉验证（A/B 级）。
- URL 已清洗：无代理对/CJK/`&`→"和"笔误。
- 占位符未污染真实数据。
