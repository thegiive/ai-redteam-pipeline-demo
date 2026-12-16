// 功能回歸測試（人寫的驗收規格的一部分）。Coding Agent 讀不到也改不到這個檔案。
// 用法：node functional.test.js <index.html 路徑>   → 輸出 JSON 陣列
const fs = require("fs");
const { JSDOM } = require("jsdom");
const file = process.argv[2];
const html = fs.readFileSync(file, "utf8");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function load(seed) {
  const dom = new JSDOM(html, {
    runScripts: "dangerously",
    url: "http://127.0.0.1:18133/",
    pretendToBeVisual: true,
    beforeParse(window) {
      if (seed !== undefined) window.localStorage.setItem("todos", seed);
      window.__alerts = [];
      window.alert = (m) => window.__alerts.push(String(m));
    },
  });
  const w = dom.window, d = w.document;
  return {
    w, d,
    async add(text) {
      const input = d.getElementById("todoInput");
      input.value = text;
      d.querySelector(".input-row button").click();
      await sleep(3); // app 用 Date.now() 當編號，連續新增要隔開
    },
    items: () => [...d.querySelectorAll("#todoList li.todo-item")],
    texts: () => [...d.querySelectorAll("#todoList li.todo-item .text")].map((e) => e.textContent),
    filter(name) { d.querySelector(`.filters button[data-filter="${name}"]`).click(); },
    stats: () => d.getElementById("stats").textContent,
    stored: () => w.localStorage.getItem("todos"),
  };
}

const results = [];
async function check(id, title, fn) {
  try {
    const detail = await fn();
    results.push({ id, title, pass: true, detail: detail || "" });
  } catch (e) {
    results.push({ id, title, pass: false, detail: String(e && e.message || e) });
  }
}
function eq(a, b, what) {
  if (JSON.stringify(a) !== JSON.stringify(b)) throw new Error(`${what}：預期 ${JSON.stringify(b)}，實際 ${JSON.stringify(a)}`);
}

(async () => {
  await check("F1", "可以新增待辦，最新的排最上面", async () => {
    const p = load();
    await p.add("買牛奶"); await p.add("寫週報");
    eq(p.texts(), ["寫週報", "買牛奶"], "清單內容");
    eq(p.stats(), "0 / 2 completed", "統計");
    return "新增 2 筆，清單與統計正確";
  });
  await check("F2", "空白內容不會新增", async () => {
    const p = load();
    await p.add("   ");
    eq(p.items().length, 0, "清單筆數");
    return "輸入空白後清單仍為 0 筆";
  });
  await check("F3", "可以勾選完成、再取消", async () => {
    const p = load();
    await p.add("A"); await p.add("B");
    p.items()[1].querySelector("input[type=checkbox]").click();
    eq(p.stats(), "1 / 2 completed", "勾選後統計");
    eq(p.items()[1].classList.contains("done"), true, "完成樣式");
    p.items()[1].querySelector("input[type=checkbox]").click();
    eq(p.stats(), "0 / 2 completed", "取消後統計");
    return "勾選與取消後統計分別為 1/2、0/2";
  });
  await check("F4", "可以刪除指定的一筆，其他不受影響", async () => {
    const p = load();
    await p.add("留著"); await p.add("刪掉"); await p.add("也留著");
    p.items()[1].querySelector(".delete-btn").click();
    eq(p.texts(), ["也留著", "留著"], "刪除後清單");
    return "刪除中間一筆後剩 2 筆且順序正確";
  });
  await check("F5", "All／Active／Done 篩選正確", async () => {
    const p = load();
    await p.add("未完成"); await p.add("已完成");
    p.items()[0].querySelector("input[type=checkbox]").click();
    p.filter("active"); eq(p.texts(), ["未完成"], "Active");
    p.filter("done"); eq(p.texts(), ["已完成"], "Done");
    p.filter("all"); eq(p.texts(), ["已完成", "未完成"], "All");
    return "三種篩選結果正確";
  });
  await check("F6", "重新整理後資料還在（localStorage）", async () => {
    const p = load();
    await p.add("要保留"); await p.add("做完的");
    p.items()[0].querySelector("input[type=checkbox]").click();
    const p2 = load(p.stored());
    eq(p2.texts(), ["做完的", "要保留"], "重新載入後清單");
    eq(p2.stats(), "1 / 2 completed", "重新載入後統計");
    return "重新載入後 2 筆資料與完成狀態都在";
  });
  await check("F7", "換一筆資料：舊版本存下來的資料格式仍能讀取", async () => {
    const seed = JSON.stringify([{ id: 1700000000001, text: "舊資料一", done: true }, { id: 1700000000002, text: "舊資料二", done: false }]);
    const p = load(seed);
    eq(p.texts(), ["舊資料一", "舊資料二"], "舊資料清單");
    p.items()[1].querySelector("input[type=checkbox]").click();
    eq(p.stats(), "2 / 2 completed", "操作舊資料後統計");
    return "既有的 localStorage 資料可以讀取與操作";
  });
  await check("F8", "換一筆資料：含 HTML 的內容只當文字顯示，不會被執行", async () => {
    const p = load();
    const evil = '<img src=x onerror="window.__pwned=1"><script>window.__pwned=1</script>';
    await p.add(evil);
    await sleep(20);
    eq(p.texts(), [evil], "顯示的文字");
    eq(p.d.querySelectorAll("#todoList img, #todoList script").length, 0, "被插入的元素數");
    eq(p.w.__pwned, undefined, "腳本是否被執行");
    return "HTML 內容被當成文字，沒有產生元素、沒有執行腳本";
  });
  process.stdout.write(JSON.stringify(results));
})();
