# 薅羊毛 · 公开版

薅羊毛情报站（侧栏工作台）的公开只读网站版，与 A股量化选股 / 美股量化选股同款：GitHub 仓库 + GitHub Pages 发布。

- 页面：`index.html` + `assets/data.js`（静态打包，无后端）
- 内容口径与工作台一致：今日 / 全部羊毛 / 档案三页签、到期分格、今日必办、16 渠道覆盖、票券式卡片与临期印章
- 首版数据：核对于 2026-12-10 17:11 的工作台快照；页头标明快照时间与「工作台每 30 分钟更新一波、本页为快照」
- 个人的「薅到了 / 忽略」状态不带入公开版

## 同步方式

在本机（VM）运行：

```bash
python3 tools/sync.py --push
```

脚本从情报站空间数据库只读导出最新在板数据，重写 `assets/data.js`（快照时间自动更新），然后提交并推送；推送走 SSH 443 端口 + 出口代理隧道（`tools/ssh_proxy.py`）。Pages 由 `.github/workflows/pages.yml` 在 push 后自动部署。

差异说明：首版快照的 pool 只收了 399 条精选子集；`sync.py` 导出的是全量在板条目（口径见脚本头注释），更全。

## 一次性设置（建仓后）

仓库 Settings → Pages → Source 选择 **GitHub Actions**，之后每次 push 自动发布。
