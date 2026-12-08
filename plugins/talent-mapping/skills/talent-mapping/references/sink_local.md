# sink_local.md — 本地落库（不依赖飞书）

当 `sink.type = local_csv` 或 `local_html` 时，**不需要飞书连接 / lark-cli**，任何人拿到 skill 即可离线使用。适用于"只想拿到一份可检索、可分享的人才池文件"的场景（这也是实现"谁都能用"的关键——对方不必有飞书）。

---

## 通用：先去重再落库
- 去重 key：完整中文名 + 完整英文名（与 `writeback.md` 一致，绝不用短音节）。
- 多源合并：文本取非空更长，列表取并集。
- 列名用 `schemas.md` 对应 role 模板的中文列名；多选项用 `、` 连接。

---

## A. local_csv

- 输出文件：`output/<domain>_人才库.csv`（路径可由用户指定）。
- 表头 = 中文列名；多选项 `、` 连接。
- **编码必须用 UTF-8 with BOM（`utf-8-sig`）**，否则 Windows Excel 打开中文乱码。
- 用 Write 工具直接生成，或用托管 python：

```python
import csv
rows = [...]          # list[dict]，key = 中文列名（与 schemas.md 一致）
cols = [...]          # 列顺序（中文）
path = "output/<domain>_人才库.csv"
with open(path, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow({c: r.get(c, "") for c in cols})
```

- 写后回读前几行核对列数与去重结果。

---

## B. local_html（自包含看板，离线可用，可发给任何人）

生成一个**单文件、无外部依赖**的 HTML 看板，双击即用，不引任何 CDN（保证断网也能开）。

### 生成步骤
1. 把人才列表（list[dict]，key = 中文列名）序列化为 JSON。
2. 复制下方模板，把 `__TALENT_DATA__` 替换为该 JSON 字符串，把 `__GROUP_FIELD__` 替换为一个中文分组列名（academic → `实验室/师门` 或 `当前身份`；engineering → `公司/团队` 或 `技术栈`）。
3. 用 Write 工具写出完整 HTML 文件（如 `output/<domain>_人才看板.html`）。

### 模板（vanilla JS，可直接用）

```html
<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>人才 Mapping 看板</title>
<style>
  :root{--bg:#f5f6f8;--card:#fff;--line:#e5e7eb;--txt:#1f2937;--mut:#6b7280;--acc:#2563eb;}
  *{box-sizing:border-box}
  body{margin:0;font-family:-apple-system,"Segoe UI",Roboto,"PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--txt)}
  header{padding:16px 20px;background:var(--card);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:5}
  h1{font-size:18px;margin:0 0 10px}
  #q{width:100%;padding:10px 12px;border:1px solid var(--line);border-radius:8px;font-size:14px}
  .group{margin:18px 20px}
  .group h2{font-size:15px;border-left:4px solid var(--acc);padding-left:8px;margin:0 0 10px}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
  .card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
  .card .nm{font-weight:600;font-size:15px;margin-bottom:4px}
  .card .meta{color:var(--mut);font-size:12px;line-height:1.5}
  .card a{color:var(--acc);text-decoration:none;font-size:12px;margin-right:10px}
  .tag{display:inline-block;background:#eef2ff;color:#4338ca;border-radius:6px;padding:1px 7px;font-size:11px;margin:2px 3px 0 0}
  .empty{color:var(--mut);padding:40px;text-align:center}
</style>
</head>
<body>
<header><h1>人才 Mapping 看板</h1><input id="q" placeholder="搜索 姓名 / 关键词 / 技术栈 / 公司…"></header>
<div id="root"></div>
<script>
const DATA = __TALENT_DATA__;
const GROUP = "__GROUP_FIELD__";
const root = document.getElementById('root');
const q = document.getElementById('q');
function norm(s){return (s==null?'':s).toString().toLowerCase();}
function groups(){
  const m={};
  for(const r of DATA){ const k=(r[GROUP]||'未分组'); (m[k]=m[k]||[]).push(r); }
  return m;
}
function render(filter){
  const f=norm(filter); root.innerHTML='';
  const m=groups(); const keys=Object.keys(m).sort(); let total=0;
  for(const k of keys){
    const items=m[k].filter(r=>!f || Object.values(r).some(v=>norm(v).includes(f)));
    if(!items.length) continue; total+=items.length;
    const sec=document.createElement('div'); sec.className='group';
    sec.innerHTML='<h2>'+k+' ('+items.length+')</h2>';
    const grid=document.createElement('div'); grid.className='grid';
    for(const r of items){
      const c=document.createElement('div'); c.className='card';
      let html='<div class="nm">'+(r['姓名']||'')+'</div>';
      const meta=[];
      ['当前身份/职级','当前身份','公司/团队','学校/单位','所在地','role_title','company_team'].forEach(f2=>{if(r[f2])meta.push(r[f2]);});
      html+='<div class="meta">'+meta.join(' · ')+'</div>';
      (r['技术栈']||'').split(/[、,]/).forEach(t=>{t=t.trim(); if(t)html+='<span class="tag">'+t+'</span>';});
      (r['关键词标签']||'').split(/[、,]/).forEach(t=>{t=t.trim(); if(t)html+='<span class="tag">'+t+'</span>';});
      const links=[];
      if(r['GitHub']) links.push('<a href="'+r['GitHub']+'" target="_blank">GitHub</a>');
      if(r['个人站/博客']||r['homepage']) links.push('<a href="'+(r['个人站/博客']||r['homepage'])+'" target="_blank">主页</a>');
      if(r['社交(X/LinkedIn)']||r['social']) links.push('<a href="'+(r['社交(X/LinkedIn)']||r['social'])+'" target="_blank">社交</a>');
      if(links.length) html+='<div style="margin-top:6px">'+links.join('')+'</div>';
      c.innerHTML=html; grid.appendChild(c);
    }
    sec.appendChild(grid); root.appendChild(sec);
  }
  if(!total) root.innerHTML='<div class="empty">无匹配结果</div>';
}
q.addEventListener('input',()=>render(q.value));
render('');
</script>
</body></html>
```

### 质检
- 浏览器打开：搜索框能过滤；分组数之和 == 记录数；GitHub/主页链接可点。
- 中文正常显示（`<meta charset="utf-8">` + 文件本身 UTF-8）。

---

## 环境
- 本地 sink **不需要 lark-cli / 飞书连接**，仅需一个可写目录（`output/`）。
- 仍可用托管 python 生成 CSV（用 `utf-8-sig` 防 Excel 乱码）；HTML 直接用 Write 工具生成即可。
