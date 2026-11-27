import fs from'node:fs';import path from'node:path';import{fileURLToPath,pathToFileURL}from'node:url';import{createRequire}from'node:module';
const G=path.dirname(path.dirname(fileURLToPath(import.meta.url))),R=process.env.XIAOQI_WORKSPACE_ROOT||path.resolve(G,'../..'),req=createRequire(path.join(R,'tools/adu-source/adu-motion-video-main/package.json')),{chromium}=req('playwright-core');
const p=JSON.parse(fs.readFileSync(path.join(G,'output/edit_plan.json'),'utf8')),browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true,args:['--allow-file-access-from-files','--force-color-profile=srgb','--disable-gpu']});
try{
 const page=await browser.newPage({viewport:{width:1080,height:2400},deviceScaleFactor:1}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.goto(pathToFileURL(path.join(G,'adu-project/index.html')).href);await page.evaluate(()=>window.READY);const rows=[];
 // Every output frame, including gaps and turn boundaries, is tested against the source projection.
 for(let n=0;n<p.totalFrames;n++){
  const t=n/30,s=p.segments.find(s=>n>=s.startFrame&&n<s.endFrame),cue=(s.originalCaptions||[]).find(c=>t-s.start>=c.start-1e-6&&t-s.start<c.end-1e-6);
  await page.evaluate(async t=>{await renderAt(t);await imgWait();},t);
  const actual=await page.evaluate(()=>{const sc=[...document.querySelectorAll('.sc')].find(e=>e.style.display!=='none'),layer=sc.querySelector('.original-dialogue-layer'),e=layer?.firstElementChild;if(!e)return{visible:false,hasLayer:false};const b=e.getBoundingClientRect(),st=getComputedStyle(e);return{hasLayer:true,text:e.textContent,visible:getComputedStyle(layer).visibility!=='hidden'&&parseFloat(layer.style.opacity||1)>0,cue:layer.dataset.cueId,turn:layer.dataset.turnId,x:b.x,y:b.y,right:b.right,bottom:b.bottom,fontSize:parseFloat(st.fontSize),stroke:st.webkitTextStrokeWidth,color:st.color,shadow:st.textShadow,letterSpacing:st.letterSpacing};});
  const issues=[];if(Boolean(cue)!==actual.visible)issues.push('cue visibility/clock mismatch');if(cue&&(actual.text!==cue.zh||actual.cue!==cue.id||actual.turn!==cue.turn_id))issues.push('cue text/turn mismatch');
  if(cue&&(actual.x<89||actual.right>881||actual.y<1450||actual.bottom>1771||actual.fontSize<36||actual.fontSize>40||actual.stroke!=='1.6px'||actual.shadow!=='none'||actual.color!=='rgb(255, 255, 255)'))issues.push('safe/style bounds');
  if(!['original','replay'].includes(s.kind)&&actual.hasLayer)issues.push('scope leak');rows.push({frame:n,time:t,scene:s.id,expectedCue:cue?.id||null,...actual,issues});
 }
 const fontReady=await page.evaluate(()=>document.fonts.check('40px "Adu Sans"','奶奶住院了'));const result={passed:!errors.length&&fontReady&&rows.every(r=>!r.issues.length),errors,fontReady,framesChecked:rows.length,cueInstances:p.segments.reduce((n,s)=>n+(s.originalCaptions?.length||0),0),rows,rules:await page.evaluate(()=>LAYOUT_RECORDS),scope:['original','replay']};
 fs.writeFileSync(path.join(G,'logs/caption_frame_audit.json'),JSON.stringify(result,null,2));console.log(JSON.stringify({passed:result.passed,frames:rows.length,errors,issues:rows.filter(r=>r.issues.length)},null,2));if(!result.passed)process.exitCode=1;
}finally{await browser.close();}
