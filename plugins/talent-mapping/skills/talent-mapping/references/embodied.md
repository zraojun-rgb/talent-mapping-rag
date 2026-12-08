# embodied.md — 具身智能行业人才与组织 Mapping 专用参考

当 `target.domain` 是具身智能 / 机器人 / VLA / 人形机器人时，优先读本文件，再回到 `discover.md` / `verify.md` / `rag.md` 走通用流程。

## 1. 领域关键词词典（用于发现与方向过滤）

- 核心技术：VLA（Vision-Language-Action）、VLM、具身智能（Embodied AI）、diffusion policy、模仿学习、强化学习、world model、Sim2Real、teleoperation
- 机器人本体：人形机器人 / humanoid、四足、机械臂 / manipulation、移动机器人、灵巧手
- 感知定位：SLAM、3D 视觉、点云、NeRF / 3D Gaussian、多模态融合
- 工具链：ROS/ROS2、Isaac Sim、MuJoCo、Gazebo、PyTorch、CUDA、C++
- 代表模型/项目：RT-1/RT-2、OpenVLA、π0 (Physical Intelligence)、ACT、Diffusion Policy、Octo

## 2. 发现源（按优先级，均需验真）

| 类型 | 源 | 端点/方法 |
|---|---|---|
| 学术 | arXiv cs.RO | `export.arxiv.org/api/query?search_query=all:"embodied AI" OR all:VLA`，≥3s 间隔 |
| 学术 | Semantic Scholar | `api.semanticscholar.org/graph/v1/paper/search?query=vision language action` → authors |
| 学术 | OpenAlex | `api.openalex.org/works?filter=title.search:embodied` |
| 学术 | DBLP | `dblp.org/search/publ/api?q=VLA` |
| 工程 | GitHub 用户搜索 | `api.github.com/search/users?q=robotics+topic:vla+location:china` |
| 工程 | GitHub org | `api.github.com/orgs/<org>/members`（配合 `scripts/org_map.py github --org <org>`） |
| 公司 | 官网 team / research 页 | `scripts/org_map.py page --url <官网团队页>` 抓正文 → Agent 抽姓名/职位 |
| 会议 | CoRL / RSS / ICRA / IROS / CVPR workshop speaker 页 | WebFetch 抓 speaker 名单 |

> 用 `scripts/org_map.py github --org <org> --contributors` 一次拿到成员 + 仓库 + 贡献者，作为"谁在这个团队"的强证据来源之一（见 verify.md 工程强证据规则）。

## 3. 具身智能公司种子列表（起点，非结论；需逐一验真）

> 以下仅为常见的具身智能/机器人公司名，作为 `target.seeds` 起始值。**任何"某人属于某公司"都必须用官网/GitHub org/论文署名验真，不得凭列表断言。**

- 国内：宇树科技 Unitree、智元机器人 AgiBot、银河通用 Galbot、逐际动力 LimX Dynamics、星海图 RobotEra、加速进化 Booster、傅利叶 Fourier、优必选 UBTECH、达闼 CloudMinds、云深处 DeepRobotics、它石智航、星尘智能、灵初智能、自变量机器人、松灵机器人
- 海外：Physical Intelligence (π)、Figure AI、1X、Agility Robotics、Boston Dynamics、Sanctuary AI、Apptronik、Skild AI、Covariant、Tesla Optimus 团队

## 4. 组织架构 Mapping 流程

1. 对每个目标公司：`org_map.py github --org <GitHub org>` 拿 members/repos/contributors（强证据）。
2. `org_map.py page --url <官网 team/research 页>` 抓正文，Agent 从正文抽「姓名-职位-归属」三元组，标注来源 URL 与证据等级。
3. 把多源结果落成统一 schema 的 JSON（字段见 `schemas.md`，工程模板加 `company_team`、`role_title`）。
4. `org_map.py aggregate --input people.json --group-by company_team` 生成按公司/团队聚合的组织视图。
5. 入库前按 `verify.md` 逐人验真；无法确定归属的人放"待核验"分组，不硬塞进组织架构。

## 5. 简历 PDF → 人才档案 + 向量库（一条龙）

```bash
# 解析目录里所有简历，抽取邮箱/GitHub/学历/技能，同时写入向量库
python resume_ingest.py --input ./resumes/ --out embodied_people.json --into-db talent_index.db

# 语义检索：找"做过 VLA、清华背景"的人
python rag_store.py search --db talent_index.db --query "VLA 具身智能 清华 博士" --top-k 10 --json
```

解析结果字段对齐 `schemas.md`；`verify_note` 一律保留证据链。扫描PDF需先 OCR（如 tesseract），否则零依赖兜底抽取可能为空。

## 6. 质检清单（具身智能特化）

- 方向 vs 代表作：标题/项目必须命中第1节关键词；具身智能的人挂"齿轮箱故障诊断"类标题 → 判可疑（见 verify.md 第5节真实案例）。
- 公司归属：GitHub org 成员或官网 team 页自挂才算 B 级以上；只用论文 affiliation 不足以确认"核心团队成员"。
- 简历解析出的邮箱/GitHub 标 B 级待核验；同名合并页按 verify.md 处理。
- 组织视图里"待核验"分组不能为空——宁可留白也不编造汇报关系。
