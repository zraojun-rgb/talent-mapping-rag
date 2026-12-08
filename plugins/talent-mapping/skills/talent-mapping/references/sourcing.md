# sourcing.md — 从零挖人（猎头 SOP）★ 主线流程

**适用前提（最重要）**：用户手上**没有任何人的资料**——只有一个目标（某具身智能公司 / 某实验室 / 某研究方向 / 几所目标院校），要像猎头一样从零把人挖出来，并拿到邮箱、GitHub、主页等联系方式。

这与"我已经有简历 PDF，帮我整理入库"是**两条不同的信息流**：
- 本文件（sourcing）：从零发现 → 联系方式富集 → 排序 → 验真 → 建库（**主线**）
- `rag.md` / `resume_ingest.py`：把**已经拿到的**简历/网页文本解析入库（**补充**）

---

## 0. 核心原则

1. **先发现再富集**：不知道人是谁时，先靠公开学术源/代码源把人"捞"出来，再逐人补联系方式。不要在不知道姓名的情况下凭空找邮箱。
2. **公开源优先、绝不编造**：只用公开招聘/学术/代码信息。查不到的字段**留空**，绝不拼凑或猜测邮箱（猜测邮箱 = C 级，禁止写入）。
3. **联系方式是 B 级待核验**：脚本从 GitHub profile / 主页 / 论文页抽出的邮箱一律标 B 级，写入人才库前需 `verify.md` 确认（本人主页自挂 = A/B 可写）。
4. **合规红线**：不绕过登录、不对抗反爬、不撞库、不买卖数据、不用于垃圾邮件/骚扰；遵守 robots.txt 与 API 限速。
5. **组织归属要强证据**：GitHub org 成员、官网 team 页自挂、论文署名+强关系才算；一次性 contributor / 合作者不算核心成员。

---

## 1. 完整挖掘流程（6 步）

### 步骤 1 · 明确目标与种子
与用户确认配置块（`target.domain` / `target.role` / `target.seeds` / `sink.type` / `rag.enabled`）。
具身智能场景 seeds 示例：目标公司名（宇树/银河通用/智元/Physical Intelligence…）、GitHub org、目标实验室、会议（CoRL/RSS/ICRA）。

### 步骤 2 · 多源发现候选人（用 `prospect.py discover`）

在 `scripts/` 目录下执行（Windows 用托管 Python 绝对路径，见 SKILL.md「环境」）：

```bash
# A) 按研究方向挖（arXiv 论文作者 —— 最新、量大，具身智能首选）
python prospect.py discover --source arxiv --keywords "vision language action" --limit 100 --out arxiv_cands.json

# B) 按公司/团队挖（GitHub org 成员 + 可选贡献者）
python prospect.py discover --source github --org UnitreeRobotics --contributors --limit 100 --out gh_cands.json

# C) 按关键词挖 GitHub 用户（可按地区）
python prospect.py discover --source github --keywords "robotics location:china" --limit 50 --out gh_search.json

# D) 按机构/姓名挖学术作者（Semantic Scholar / OpenAlex）
python prospect.py discover --source s2 --keywords "具身智能 清华" --limit 50 --out s2_cands.json
python prospect.py discover --source openalex --keywords "robotics" --limit 50 --out oa_cands.json
```

> 注意：S2 的 `author/search` 对长句关键词可能返回 0，改用短姓名/机构词；
> OpenAlex 的 `authors.search` 匹配的是**作者名/机构**，不是论文主题——按主题挖用 arXiv，按机构挖用 OpenAlex。
> GitHub 匿名限 60 次/小时，有 token 用 `--token`。

### 步骤 3 · 合并去重（跨源同一人）

```bash
python prospect.py merge --input arxiv_cands.json gh_cands.json s2_cands.json oa_cands.json --out merged.json
```

脚本按「完整中文名 + 完整英文名」去重（已处理 `王鹤（He Wang）` 与 `He Wang (王鹤)` 两种写法的跨源合并），字段取各源最完整值。**保守去重**：同名不同人的记录不强行合并，留给验真阶段判断。

### 步骤 4 · 联系方式富集（关键环节）

对候选人的联系方式，按以下顺序补（能查到就填，查不到留空）：

1. **GitHub profile 自带**：`discover --source github` 已尝试抓公开 email/blog/company（GitHub 用户公开字段）。
2. **个人主页 / 论文页抽邮箱**：Agent 先用 WebSearch/WebFetch 找到某人主页 URL，再用脚本抽：
   ```bash
   python prospect.py page --url "https://某人主页.edu" --out page.json
   ```
   输出该页的邮箱 / GitHub / Scholar / LinkedIn 链接，合并回候选人记录。
3. **论文 PDF 页眉邮箱**：若能拿到论文 PDF，用 `resume_ingest.py`（支持 PDF）抽文本里的邮箱——论文首页常附通讯邮箱。
4. **Scholar / GitHub ID**：`s2` 源的 `external_ids` 常含 GoogleScholarId/DBLP/ORCID，可按 `verify.md` 验真后填入。

> **禁止**：按 `firstname.lastname@company.com` 猜测邮箱并当真值写入。猜测值最多作为"待验证线索"提示给用户，不作为字段值。

### 步骤 5 · 优先级排序（决定先挖谁）

```bash
python prospect.py shortlist --input merged.json --affiliation "宇树" --topic "VLA" --top 50 --out shortlist.json
```

打分信号：有邮箱(+3)、有 GitHub(+2)、有主页(+2)、有 Scholar(+1)、h-index/引用量加成、目标机构命中(+4)、方向命中(+1)。输出按挖取优先级排序，先攻坚高分候选人。

### 步骤 6 · 验真 → 建库 → 沉淀向量库

1. 按 `verify.md` 逐人核验：同名消歧、证据分级（A/B 写、C/D/E 弃）、URL 清洗、Scholar/GitHub ID 验真。联系方式是 B 级，尤其要核。
2. 落到 sink：飞书 Base/Sheet（建表+看板+仪表盘）或本地 CSV/HTML（见 `sink_local.md`）。
3. 把 enriched 候选人 JSON 灌入 RAG 向量库，方便后续"找相似的人 / 复用线索"：
   ```bash
   python rag_store.py ingest --db talent_index.db --source shortlist.json --source-type json
   python rag_store.py search --db talent_index.db --query "具身智能 VLA 清华 博士" --json
   ```

---

## 2. 数据源能力对照（选源速查）

| 想挖什么 | 首选源 | 命令 |
|---|---|---|
| 某方向最新论文作者（具身智能首选） | arXiv | `discover --source arxiv --keywords "VLA"` |
| 某公司/团队在职人员 | GitHub org + 官网 team 页 | `discover --source github --org X --contributors` + `page --url 官网team页` |
| 按机构找学术作者 | OpenAlex / S2 | `discover --source openalex --keywords "Tsinghua robotics"` |
| 按姓名反查某人主页/ID | S2 / OpenAlex | `discover --source s2 --keywords "姓名"` |
| 抽某人主页的邮箱/GitHub | page | `page --url 主页URL` |
| 已有简历 PDF 抽联系方式 | resume_ingest | `resume_ingest.py --input x.pdf` |

---

## 3. 具身智能挖人实战提示

- **种子要具体**：`--org` 用公司真实 GitHub org 名（如 `unitreerobotics`、`agilexrobotics`）；不确定时先用 `--keywords "公司名 location:china"` 搜用户。
- **arXiv 是高产的起点**：VLA/diffusion policy/humanoid 方向论文作者就是最活跃的研究者，关键词见 `embodied.md` 第1节。
- **合作者污染**： arXiv 合作者、一次性 contributor 极多，务必按 `verify.md` 剔除，只留确属目标团队/机构的核心成员。
- **联系方式查不到是常态**：大部分作者主页没有公开邮箱，属正常——留空，不要编造。宁可交付 10 个核实过的人，不要 100 个猜出来的。

---

## 4. 与 verify.md 的接口

sourcing 产出的每个人都必须带 `source` / `source_url` / `verify_note` 三个字段（脚本已自动填）。验真时：
- `email_source=github_profile` → B 级，需交叉验证；
- `source=arxiv` 且同名 → 高风险，用 `verify.md` 第5节同名消歧；
- `source=github_contributor` → 弱归属证据，确认是否核心成员后再写 `company_team`。
