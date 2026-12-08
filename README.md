# Talent Mapping Skill（RAG 增强版）· 人才情报与 Mapping 专家（挖人版）

一个可分发给任何人、开箱即用的 WorkBuddy/Claude 技能包。**核心场景：手上没有任何人资料，只有目标公司/实验室/方向，像猎头一样从零把人挖出来，并拿到邮箱、GitHub、主页。** 特别针对具身智能 / VLA / 人形机器人行业。

## 特性

- **★ 从零挖人（主线）**：`prospect.py` 从公开源捞人——arXiv 论文作者、GitHub org 成员/贡献者、Semantic Scholar、OpenAlex。不知道姓名也能挖。
- **★ 联系方式富集**：GitHub profile 公开字段 → 个人主页/论文页抽邮箱/GitHub/Scholar → 论文 PDF 通讯邮箱。**查不到留空，绝不猜邮箱。**
- **★ 优先级排序**：按有邮箱/GitHub、机构命中、影响力（h-index/引用）打分，决定先攻坚谁。
- **★ 跨源去重**：按完整中文名+英文名合并同一人多源记录，处理 `王鹤（He Wang）` / `He Wang (王鹤)` 两种写法。
- **零依赖 RAG**：`rag_store.py`——SQLite 向量库 + 特征哈希向量，无需 pip/联网/API Key 即可语义检索，找相似人才、复用线索。可选升级 sentence-transformers。
- **组织架构梳理**：`org_map.py` 从公开 GitHub org 与官网 team 页梳理按公司/团队的组织视图。
- **简历解析（补充）**：已有简历 PDF 时用 `resume_ingest.py` 抽取邮箱/GitHub/Scholar/电话/技能（非主线）。
- **真实性铁律**：证据分级 A/B 可写、C/D/E 丢弃；联系方式 B 级待核验；RAG 只召回不确认；只增不减、按完整姓名去重、回读对账。
- **多落库方式**：飞书多维表格（建表+看板+仪表盘）、电子表格、本地 CSV、本地自包含 HTML 看板。
- **开箱即用**：所有脚本仅用 Python 标准库，Python 3.9+ 即可。

## 仓库结构

```
talent-mapping-rag/
├── .codebuddy-plugin/marketplace.json        # 市场清单
├── plugins/talent-mapping/
│   ├── .codebuddy-plugin/plugin.json         # 专家元数据 v3.0
│   ├── agents/talent-mapping.md              # 专家人设与工作流
│   ├── avatars/expert.png                    # 头像
│   └── skills/talent-mapping/                # ★ 核心 skill
│       ├── SKILL.md                          # 编排层（6 阶段，从零挖人主线）
│       ├── references/
│       │   ├── sourcing.md                   # ★ 从零挖人主线 SOP
│       │   ├── embodied.md                   # 具身智能专用
│       │   ├── schemas.md  verify.md  writeback.md  discover.md  sink_local.md
│       │   └── rag.md                        # RAG / 简历补充 / 隐私
│       └── scripts/                          # 零依赖脚本
│           ├── prospect.py                   # ★ 从零挖人：discover/page/merge/shortlist
│           ├── rag_store.py                  # 向量库 init/ingest/search/stats/export
│           ├── resume_ingest.py              # 简历 PDF → 档案 + 入向量库（补充）
│           └── org_map.py                    # 组织架构：github/page/aggregate
├── scripts/publish_to_github.py              # 一键发布脚本
├── examples/                                 # 可运行示例
├── requirements.txt                          # 可选增强依赖
└── README.md
```

---

## 一、作者：把仓库发布到 GitHub（含自动上传）

### 方式 A：一键脚本自动上传（推荐）

1. 在 GitHub 网页新建空仓库 `talent-mapping-rag`（不勾选初始化 README）。
2. 生成 Personal Access Token（Settings → Developer settings → Personal access tokens，勾选 `repo`）。
3. 仓库根目录执行：
```bash
export GITHUB_TOKEN="ghp_你的token"
python scripts/publish_to_github.py --repo https://github.com/<你的用户名>/talent-mapping-rag.git
```
脚本自动：校验结构 → git init → commit → 带 token 推送 → 推完把 token 从 origin 移除（不落盘）。也支持交互式输入 token（不回显）。

### 方式 B：手动 git
```bash
git init -b main
git config user.name "你的名字" && git config user.email "你的邮箱"
git add . && git commit -m "feat: headhunter-style sourcing skill v3.0"
git remote add origin https://github.com/<你的用户名>/talent-mapping-rag.git
git push -u origin main
```

---

## 二、使用者：安装后在 prompt 提及 skill 名称即可

```bash
# 1) 添加 marketplace（URL 换成作者发布后的仓库地址）
/plugin marketplace add https://github.com/<作者用户名>/talent-mapping-rag
# 2) 安装插件
/plugin install talent-mapping@talent-mapping-marketplace
# 3) 之后对话直接提及即可触发
```

手动安装：把 `plugins/talent-mapping/skills/talent-mapping` 复制到 `~/.workbuddy/skills/talent-mapping`。装好后「专家中心-我的专家」可见「人才情报与 Mapping 专家（挖人版）」。

---

## 三、从零挖人：核心命令（脚本在 skills/talent-mapping/scripts/ 下）

```bash
PY=python   # Windows 建议用托管解释器绝对路径

# 1) 多源发现候选人（不知道姓名也能挖）
$PY prospect.py discover --source arxiv --keywords "vision language action" --limit 100 --out arxiv.json
$PY prospect.py discover --source github --org unitreerobotics --contributors --out gh.json
$PY prospect.py discover --source github --keywords "robotics location:china" --out ghs.json
$PY prospect.py discover --source openalex --keywords "Tsinghua robotics" --out oa.json
$PY prospect.py discover --source s2 --keywords "Fei Gao" --out s2.json

# 2) 跨源合并去重
$PY prospect.py merge --input arxiv.json gh.json oa.json --out merged.json

# 3) 抽某人主页的邮箱/GitHub/Scholar（先用 WebSearch 找到主页 URL）
$PY prospect.py page --url "https://某人主页.edu" --out page.json

# 4) 排序：决定先挖谁
$PY prospect.py shortlist --input merged.json --affiliation 宇树 --topic VLA --top 50 --out shortlist.json

# 5) 沉淀到 RAG 向量库（找相似人才 / 复用线索）
$PY rag_store.py init --db talent_index.db --backend hash
$PY rag_store.py ingest --db talent_index.db --source shortlist.json --source-type json
$PY rag_store.py search --db talent_index.db --query "具身智能 VLA 清华" --json
```

典型 prompt：
- 「我手上没有任何资料，帮我把国内具身智能 VLA 人才挖出来做个表，要邮箱和 GitHub」
- 「从公开源挖宇树科技的人，补全 GitHub 和主页，梳理团队组织架构」
- 「从 arXiv 最近的 VLA 论文挖候选人，按机构和影响力排优先级，再逐人验真」

---

## 四、重要边界（务必了解）

- **从零挖人 ≠ 有简历整理**：主线是先发现人再补联系方式；只有确实已有简历 PDF 才走 `resume_ingest.py`。
- **不猜邮箱**：查不到留空；猜测的 `firstname.lastname@company.com` 禁止当真值写入。脚本抽的邮箱是 B 级待核验。
- **RAG 只做召回**：默认哈希向量是词面级；要真语义需联网装 `sentence-transformers` 并用 `--backend sbert`（入库/检索后端须一致）。任何检索结果都必须经 `verify.md` 验真才能写入。
- **API 限额**：GitHub 匿名 60 次/小时（用 `--token` 提升）；OpenAlex 免费额度共享（可传 `--mailto`）。S2 长句关键词可能返回 0，用短词。
- **合规与隐私**：只用公开源，遵守 robots/限速，不绕登录、不对抗反爬、不撞库、不买卖数据、不用于垃圾邮件/骚扰。联系方式属个人信息，仅授权范围使用，分享前脱敏。扫描版 PDF 需先 OCR。

## 许可与出处

由「人才情报与 Mapping 专家」迭代而来，核心 mapping 方法论（发现/验真/写回铁律）保持不变，新增从零挖人引擎、联系方式富集、RAG 向量库、组织架构能力。自由使用与二次开发，请保留出处与署名。
