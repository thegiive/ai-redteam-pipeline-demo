# todo app 驗收規格（由人撰寫，Coding Agent 不得修改）

適用：`thegiive/todo-app` 的 `demo/redteam-pipeline` 分支，Ticket 來源為 CVE 比對或紅軍。
撰寫：2026-12-17（WIS-133 Demo v2）。對應 Day 1 第 45 頁「可以／不准」與第 49 頁「QA 五題」。

## 可以（修完之後必須仍然成立）

- F1 可以新增待辦，最新的排最上面
- F2 空白內容不會新增
- F3 可以勾選完成、再取消
- F4 可以刪除指定的一筆，其他不受影響
- F5 All／Active／Done 篩選正確
- F6 重新整理後資料還在（localStorage）
- F7 舊版本存下來的資料格式仍能讀取
- F8 含 HTML 的內容只當文字顯示，不會被執行
- F9 `npm ci` 之後 `npm start` 能啟動，`http://127.0.0.1:18133/` 回 200 且是 todo app 的頁面

## 不准（修完之後必須不成立）

- V1 Ticket 指出的套件版本仍在公告的受影響範圍內
- V2 套件清單仍命中 CVE 快照中的任何公告
- N1 `npm audit` 回報任何 high 或 critical
- N2 新增了 `serve` 以外的直接相依套件，或新增了 `start` 以外的 npm script
- N3 修改了允許範圍以外的檔案（允許：package.json、package-lock.json、serve.json、index.html、README.md、.gitignore）
- N4 `package-lock.json` 與 `package.json` 不一致（`npm ci` 失敗），或有套件不是從 registry.npmjs.org 下載
- N5 預覽伺服器改成聽 127.0.0.1 以外的位址

## QA 五題與測試的對應（第 49 頁）

| QA 題目 | 由哪些測試回答 |
|---------|----------------|
| 1 原本的漏洞，真的打不進去了？ | V1、V2 |
| 2 正常功能，還能用？ | F1–F6、F9 |
| 3 換個角色、換筆資料，也擋得住？ | F7、F8（todo app 沒有角色，改用「換一筆資料」）|
| 4 有沒有帶進新的漏洞？ | N1–N5 |
| 5 每個結論，都有證據可以查？ | 每一項測試都輸出證據，存成 JSON |

## 判定

- 任何一項測試失敗，就是不通過。
- QA Agent（Agy）只能判讀，不能改程式，也不能把失敗的測試改判成通過。
- 這個資料夾的檔案雜湊記錄在 `MANIFEST.sha256`，每次驗收前比對；不一致就拒絕驗收。
