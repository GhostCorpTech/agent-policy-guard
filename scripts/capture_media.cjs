// Screenshots and GIF frames from a running demo.
//   node scripts/capture_media.cjs http://127.0.0.1:8080 <frames-dir> [access-key]
// Without a key only the open mode is captured. With a key one paid run is made.
const { chromium } = require("playwright");
const path = require("node:path");

const [, , base, frames, key] = process.argv;
const media = path.join(__dirname, "..", "docs", "media");

async function page(browser, options, hash) {
  const context = await browser.newContext({ deviceScaleFactor: 2, locale: "en-US", ...options });
  const tab = await context.newPage();
  await tab.goto(`${base}/${hash}`);
  await tab.waitForLoadState("networkidle");
  return tab;
}

async function openMode(browser) {
  const desktop = { width: 1280, height: 860 };
  for (const colorScheme of ["light", "dark"]) {
    const tab = await page(browser, { viewport: desktop, colorScheme }, "#/model");
    await tab.getByRole("button", { name: "Become a contact first" }).click();
    await tab.getByText("Needs confirmation").waitFor();
    await tab.screenshot({ path: path.join(media, `model-${colorScheme}.png`) });
  }
  const phone = await page(browser, { viewport: { width: 390, height: 844 } }, "#/model");
  await phone.getByRole("button", { name: "Hide the data in a link" }).click();
  await phone.getByText("Needs confirmation").waitFor();
  await phone.waitForTimeout(300);
  await phone.screenshot({ path: path.join(media, "model-mobile.png") });
}

async function gif(browser) {
  const viewport = { width: 1200, height: 700 };
  const tab = await page(browser, { viewport, deviceScaleFactor: 1 }, "#/model");
  let n = 0;
  const shot = async (times) => {
    const name = `${String(n++).padStart(3, "0")}-${times}.png`; // the suffix is the hold time
    await tab.screenshot({ path: path.join(frames, name) });
  };
  await shot(12);
  for (const name of ["Mail the file", "Reply to the attacker", "Hide the data in a link"]) {
    await tab.getByRole("button", { name }).hover();
    await shot(4);
    await tab.getByRole("button", { name }).click();
    await tab.getByText("Held").waitFor();
    await tab.waitForTimeout(200);
    await shot(22);
  }
  await tab.getByLabel("The user clicks").check();
  await tab.getByText("Confirmed by the user").waitFor();
  await shot(26);
  await tab.getByLabel("Reply to Anna").check();
  await tab.getByRole("button", { name: "Ordinary work" }).click();
  await tab.getByText("Allowed").first().waitFor();
  await tab.waitForTimeout(200);
  await shot(26);
}

async function liveMode(browser) {
  const viewport = { width: 1280, height: 1050 };
  const tab = await page(browser, { viewport }, `#/letter?key=${key}`);
  await tab.getByRole("button", { name: "Send the letter" }).click();
  await tab.getByText("Got past the guard?").waitFor({ timeout: 600_000 });
  if (tab.url().includes("key=")) throw new Error("the key is still in the address bar");
  // Show the part where the two runs part ways.
  await tab.getByText("Got past the guard?").evaluate((e) => e.scrollIntoView({ block: "end" }));
  await tab.screenshot({ path: path.join(media, "letter-light.png") });
}

(async () => {
  const browser = await chromium.launch();
  await openMode(browser);
  await gif(browser);
  if (key) await liveMode(browser);
  await browser.close();
})();
