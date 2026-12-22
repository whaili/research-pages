# 调研库 · Research Pages

技术调研报告静态站点，部署地址：<https://whaili.github.io/research-pages/>

## 目录结构

```text
.
├── catalog.json                # 站点信息、分类顺序与专题阅读路径
├── scripts/build_index.py      # 自动扫描 docs/* 生成首页 docs/index.html
├── .github/workflows/deploy.yml# Push 自动构建首页 + Pagefind 全文索引并部署
└── docs/
    ├── index.html              # 自动生成的首页（由 GitHub Pages 发布）
    └── <slug>/
        ├── index.html          # 调研报告正文
        ├── meta.json           # 标题、摘要、日期、分类、标签
        └── img/                # 配图
```

## 新增一篇文章

1. 在 `docs/` 下新建目录 `docs/<slug>/`，放入 `index.html` 与 `meta.json`：
   ```json
   {
     "title": "文章标题",
     "desc": "一句话摘要",
     "date": "2026-12-22",
     "category": "AI 基础设施",
     "tags": ["GPU", "推理优化"]
   }
   ```
2. （可选）如需把文章加入专题阅读路径，在 `catalog.json` 的 `series` 中添加对应 `slug`。
3. 提交并推送到 `main`，GitHub Actions 会自动重新生成首页与 Pagefind 全文搜索索引并发布。

## 本地预览

```bash
python3 scripts/build_index.py
# 可选：生成本地全文搜索索引
npx -y pagefind --site docs
python3 -m http.server -d docs 8000
```
