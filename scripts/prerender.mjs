// Bake the rendered page into _site/index.html and _site/ko.html, so search engines and
// AI crawlers that do not run JavaScript still see the full text and links.
// The page script still runs in the browser and re-renders the same content (language/theme toggles keep working).
const { chromium } = (await import(process.env.PW_PATH || 'playwright')).default ?? (await import(process.env.PW_PATH || 'playwright'));
import { resolve } from 'node:path';
import { writeFileSync } from 'node:fs';

const browser = await chromium.launch();
for (const name of ['index.html', 'ko.html']) {
  const ctx = await browser.newContext();   // fresh storage: no saved language or theme
  const page = await ctx.newPage();
  await page.route(/^https?:/, r => r.abort());   // fonts are not needed to render the text
  await page.goto('file://' + resolve(`_site/${name}`), { waitUntil: 'load' });
  const html = await page.evaluate(() => {
    if (!document.querySelector('h1')?.textContent.trim()) throw new Error('page did not render');
    return '<!doctype html>\n' + document.documentElement.outerHTML;
  });
  writeFileSync(`_site/${name}`, html);
  console.log(`prerendered _site/${name} (${html.length} bytes)`);
  await ctx.close();
}
await browser.close();
