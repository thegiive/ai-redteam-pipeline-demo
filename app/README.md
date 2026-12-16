# app/：Demo 站（todo app）

- 來源：[`thegiive/todo-app`](https://github.com/thegiive/todo-app) 的 `main`（commit `535df8d`），`index.html` 原樣複製，沒有修改。
- 這個資料夾是「AI 時代的資安思維」課程 Demo 的目標站，Coding Agent 只能修改這個資料夾。

## 教學安排（請先讀）

- 原本的 todo app 只有一個 `index.html`，**沒有任何相依套件**，不受下面的公告影響。
- 為了示範「每日 CVE 比對命中自己的套件清單 → 開單 → 修補 → 驗收」，Demo 基準版本（tag `demo-baseline`）刻意加入本機預覽伺服器 `serve`，並把版本鎖在 **14.2.6**。
- `serve` 14.2.6 相依 `compression` 1.8.1，命中真實公告：
  - GHSA-vc2v-76pw-4v95／CVE-2026-87776（high，CVSS 7.5）
  - compression：回應提早關閉時記憶體洩漏，可造成阻斷服務；受影響 `< 1.8.2`，修補版本 1.8.2
  - 來源：https://github.com/advisories/GHSA-vc2v-76pw-4v95 （GitHub Advisory Database，抓取日期 2026-12-17）

## 本機執行

```sh
npm ci
npm start   # http://127.0.0.1:18133
```
