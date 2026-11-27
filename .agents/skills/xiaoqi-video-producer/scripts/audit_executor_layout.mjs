import fs from 'node:fs/promises';
import path from 'node:path';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
const [root, version] = process.argv.slice(2);
const require = createRequire(path.join(root, 'tools/adu-source/adu-motion-video-main/package.json'));
const {chromium} = require('playwright-core');
const plan = JSON.parse(await fs.readFile(path.join(version, 'output/edit_plan.json'), 'utf8'));
const times = plan.segments.flatMap(s => [s.start, s.start + Math.min(.4, s.duration/2), s.end - 1/30,
  ...(['readalong','comment_insight'].includes(s.kind) ? s.stages.flatMap(x =>
    [-1,0,8].map(offset => Math.min(s.end - 1/30, s.start + (x.atFrame + offset)/30))) : [])]);
const browser = await chromium.launch({executablePath:process.env.CHROME || chromium.executablePath(), headless:true,
  args:['--allow-file-access-from-files','--disable-gpu']});
try {
  const page = await browser.newPage({viewport:{width:1080,height:1920}}), errors=[], overflow=[], overlaps=[];
  page.on('pageerror', e => errors.push(e.message));
  await page.goto(pathToFileURL(path.join(version,'adu-project/index.html')).href);
  await page.evaluate(() => window.READY);
  for (const t of times) {
    await page.evaluate(async t => { await renderAt(t); await imgWait(); await new Promise(r => requestAnimationFrame(r)); }, t);
    const boxes = await page.locator('.sc').evaluateAll(scenes => scenes.filter(s => s.style.display !== 'none').flatMap(s =>
      [...s.querySelectorAll('.e')].filter(e => (e.textContent || (window.EPISODE.editProfile==='retention_v1' && e.querySelector('img'))) && e.checkVisibility({checkOpacity:true})).map(e => {
        const r=(e.firstElementChild || e).getBoundingClientRect(); return {scene:s.dataset.scene,text:e.textContent || '[source image]',rect:[r.left,r.top,r.right,r.bottom]};
      })));
    overflow.push(...boxes.filter(b => b.rect[0] < 30 || b.rect[1] < 50 || b.rect[2] > 1020 || b.rect[3] > 1720).map(b => ({t,...b})));
    const scene=plan.segments.find(s=>t>=s.start && t<s.end);
    if(scene?.kind==='original'){
      // The measured original picture is allowed to fill the canvas; only its text is audited.
      for(let i=overflow.length-1;i>=0;i--)if(overflow[i].t===t && overflow[i].text==='[source image]')overflow.splice(i,1);
    }
    if(scene?.kind==='comment_insight')for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++){
      const a=boxes[i].rect,b=boxes[j].rect;
      if(Math.min(a[2],b[2])-Math.max(a[0],b[0])>2 && Math.min(a[3],b[3])-Math.max(a[1],b[1])>2)
        overlaps.push({t,a:boxes[i].text,b:boxes[j].text});
    }
  }
  if(overlaps.length)errors.push('Overlapping insight elements; inspect overlaps');
  await fs.writeFile(path.join(version,'layout_check.json'),JSON.stringify({errors,overflow,overlaps,times},null,2));
  if(errors.length || overflow.length) throw Error('Layout check failed; see layout_check.json');
} finally { await browser.close(); }
