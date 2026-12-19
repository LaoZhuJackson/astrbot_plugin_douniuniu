// 开发工具：仅读取本地商品目录，不启动 AstrBot，不访问网络。
const { execFileSync } = require("node:child_process");
const { writeFileSync } = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("playwright");

process.chdir(path.join(__dirname, ".."));
const catalog = JSON.parse(execFileSync(process.env.PYTHON || "python", ["-c", `
import json
from core.catalog import ITEMS, unit_price
print(json.dumps([[i, p["name"], p["description"], unit_price(i, False), unit_price(i, True)]
                  for i, p in ITEMS.items()]))
`], { encoding: "utf8" }));

async function render() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || undefined });
  try {
    const page = await browser.newPage({
      viewport: { width: 720, height: 960 }, deviceScaleFactor: 1.5,
    });
    await page.goto(pathToFileURL("asset/menu.html").href);
    const output = new Map();
    for (const name of ["menu", "store", "store_sale"]) {
      await page.evaluate(async ({ name, catalog }) => {
        const shop = document.querySelector("#store");
        document.querySelector("#menu").hidden = name !== "menu";
        shop.hidden = name === "menu";
        if (!shop.hidden) {
          const sale = name === "store_sale";
          shop.querySelector("header b").textContent = sale ? "全场八折（金币）" : "商品单价（金币）";
          shop.querySelector("th.old").hidden = !sale;
          shop.querySelector("th:last-child").textContent = sale ? "折后价" : "单价";
          const body = shop.querySelector("tbody");
          body.replaceChildren();
          for (const [id, title, description, price, discounted] of catalog) {
            const row = body.insertRow();
            row.insertCell().textContent = String(id).padStart(2, "0");
            const product = row.insertCell();
            product.textContent = title;
            const details = document.createElement("small");
            details.textContent = description;
            product.append(details);
            if (sale) {
              const old = row.insertCell();
              old.className = "price old";
              old.textContent = price;
            }
            const current = row.insertCell();
            current.className = "price";
            current.textContent = sale ? discounted : price;
          }
        }
        await document.fonts.ready;
        if (document.body.scrollWidth > 720) throw new Error("排版超宽：" + name);
      }, { name, catalog });
      output.set(name, await page.locator("article:visible").screenshot());
    }
    for (const [name, png] of output) writeFileSync("asset/" + name + ".png", png);
    const lines = catalog.map(([id, title, description, price, discounted]) =>
      ["", id, title, price, discounted, description, ""].join(" | ").trim());
    writeFileSync("store_items.md", [
      "# 牛牛商城", "", "发送 /购买 编号 [数量] 购买道具，默认 1 件。价格单位为金币。", "",
      "| 编号 | 道具 | 原价 | 八折价 | 用途 |", "| ---: | --- | ---: | ---: | --- |", ...lines, "",
    ].join("\n"));
  } finally {
    await browser.close();
  }
}

render().catch(error => { console.error(error); process.exitCode = 1; });
