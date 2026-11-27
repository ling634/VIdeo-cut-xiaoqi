// Reference-style episode adaptation; existing Adu Scene/render clock is unchanged.
window.END=CONFIG.end;const EP=window.EPISODE;
const esc=s=>String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
window.displayText=function(value){let s=String(value),protectedTokens=[];s=s.replace(/\b(?:[A-Za-z]\.){2,}|\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc)\./g,x=>{protectedTokens.push(x);return `\uE000${protectedTokens.length-1}\uE001`;});s=s.replace(/\.{3}/g,'…').replace(/。/g,'\n').replace(/(?<!\.)\.(?!\.)(?=[”’"']*(?:\s|$))/g,'');s=s.replace(/\uE000(\d+)\uE001/g,(_,i)=>protectedTokens[+i]);return s.trim();};
const marked=(s,p)=>{s=esc(displayText(s));p=p?esc(displayText(p)):'';return p?s.replace(p,`<span class="ep-focus">${p}</span>`):s;};
function text(parent,value,y,size=52,opt={}){
 const raw=opt.raw??value;const html=opt.html?value:esc(displayText(value));
 const e=mk(parent,`<div class="ep-text ${opt.phrase?'phrase':''}" style="width:772px;font-size:${size}px;color:${opt.color||'#fff'};${opt.center?'text-align:center;':''}">${html}</div>`,90,y);e.classList.add('safe-copy');e.dataset.rawText=raw;
 LAYOUT_JOBS.push(()=>{const el=e.firstElementChild;const h=fitTextBox(el,opt.maxHeight||300,opt.minSize||38);LAYOUT_RECORDS.push({text:el.textContent,x:e._x,y:e._y,width:790,height:h,fontSize:parseFloat(el.style.fontSize)});});return e;
}
function imageEl(sc,src,x,y,w,h){const e=mk(sc.el,`<img class="ep-frame" src="${src}" style="width:${w}px;height:${h}px">`,x,y);e._img=e.querySelector('img');return e;}
function framedPicture(sc,s,box){
 const m=EP.media[s.media],v=m.viewport||[0,0,m.width,m.height],g=containGeometry(v[2],v[3],box),k=g.w/v[2];
 const e=mk(sc.el,`<div style="width:${g.w}px;height:${g.h}px;overflow:hidden;position:relative"><img class="ep-frame" src="${EP.mediaBase}/${s.media}/talk/clip_000/f_00001.jpg" style="position:absolute;left:${-v[0]*k}px;top:${-v[1]*k}px;width:${m.width*k}px;height:${m.height*k}px"></div>`,g.x,g.y);e._img=e.querySelector('img');return{pic:e,g,viewport:v};
}
function clipFrame(el,s,t){const m=EP.media[s.media];const n=clamp(Math.floor((t-s.start)*30+1e-5)+(s.sourceStartFrame||0),0,s.freezeFrame??m.frames-1)+1;setFrame(el._img,`${EP.mediaBase}/${s.media}/talk/clip_000/f_${String(n).padStart(5,'0')}.jpg`);}
function anchor(sc,name){
 const a=EP.anchors[name];if(!a)throw Error('Unknown source anchor '+name);
 const card=imageEl(sc,a.path,a.x,a.y,a.width,a.height);card.classList.add('comment-anchor');return{top:a.y,el:card,show(){place(card);}};
}
function assemble(e,t,at,d=.22){if(t<at){place(e,{o:0});return;}const p=EZ.out(clamp((t-at)/d));place(e,{x:e._x+(1-p)*18,y:e._y+(1-p)*7,o:.14+.86*p});e.firstElementChild.style.letterSpacing=((1-p)*1.3).toFixed(3)+'px';e.firstElementChild.style.filter=`blur(${((1-p)*2.5).toFixed(2)}px)`;}
function trackedBox(s,n){let a=s.commentTrack[0],b=a;for(const row of s.commentTrack){if(row.frame<=n)a=row;if(row.frame>=n){b=row;break;}b=row;}const q=a.frame===b.frame?0:clamp((n-a.frame)/(b.frame-a.frame));return a.box.map((v,i)=>lerp(v,b.box[i],q));}
for(const s of EP.segments){
 const sc=new Scene(s.start,s.end,'#000',{trans:null});sc.el.dataset.scene=s.id;
 if(s.kind==='original'||s.kind==='replay'){
  const {pic,g,viewport}=framedPicture(sc,s,{x:0,y:0,w:1080,h:2400});
  if(EP.originalDialogue?.enabled){
   const captions=OriginalDialogue.build(sc,s,g);
   sc.update=t=>{clipFrame(pic,s,t);place(pic);captions.update(t);};
   LAYOUT_JOBS.push(()=>LAYOUT_RECORDS.push({scene:s.id,rule:'native-video-viewport-contain',geometry:g,viewport}));
  }else{
  const zh=text(sc.el,'',660,48,{color:'#fff',maxHeight:120,minSize:46});zh.firstElementChild.style.fontWeight='650';
  sc.update=t=>{clipFrame(pic,s,t);place(pic);let cue=s.cues.find(c=>t-s.start>=c.start&&t-s.start<c.end);zh.firstElementChild.textContent=cue?displayText(cue.zh):'';place(zh,{y:cue?.y??660,o:cue?1:0});};
  LAYOUT_JOBS.push(()=>{for(const c of s.cues){zh.firstElementChild.textContent=displayText(c.zh);fitTextBox(zh.firstElementChild,120,46);}LAYOUT_RECORDS.push({scene:s.id,rule:'native-video-viewport-contain',geometry:g,viewport});});
  }
 }else if(s.kind==='transition'){
  const title=text(sc.el,s.text,1010,s.role==='entry'?72:68,{center:true,maxHeight:120});
  title.firstElementChild.style.fontWeight='650';if(s.role==='outro')title.firstElementChild.style.fontStyle='italic';
  const secondary=s.secondary?text(sc.el,s.secondary,1135,40,{center:true,phrase:true,maxHeight:70}):null;
  const icon=imageEl(sc,`assets/${s.role==='entry'?'entry':'outro'}_icon.png`,s.role==='entry'?123:183,1010,65,78);
  LAYOUT_JOBS.push(()=>{const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d');ctx.font=getComputedStyle(title.firstElementChild).font;icon._x=90+(772-ctx.measureText(s.text).width)/2-80;});
  sc.update=t=>{const u=t-s.start,p=EZ.out(clamp(u/.24));place(title,{o:.18+.82*p,y:title._y+(1-p)*8});title.firstElementChild.style.letterSpacing=((1-p)*6).toFixed(2)+'px';title.firstElementChild.style.filter=`blur(${((1-p)*5).toFixed(2)}px)`;place(icon,{o:.3+.7*p,s:.85+.15*p});if(secondary)assemble(secondary,t,s.start+.12,.24);};
 }else if(s.kind==='comment_scroll'){
  const first=s.sourceStartFrame+1,a=EP.anchors[s.anchor],pic=imageEl(sc,`${EP.mediaBase}/original/talk/clip_000/f_${String(first).padStart(5,'0')}.jpg`,0,0,1080,2400);pic.classList.add('real-scroll');
  sc.update=t=>{const last=s.endFrame-s.startFrame-1,local=clamp(Math.floor((t-s.start)*30+1e-5),0,last),n=Math.min(s.sourceStartFrame+local,s.freezeFrame),b=trackedBox(s,n),p=EZ.inout(pr(local,s.focusStartFrame,last)),scale=lerp(790/1080,a.scale,p);clipFrame(pic,s,t);
   const x=lerp(145,a.x-a.scale*b[0],p),y=lerp(420,a.y-a.scale*b[1],p);place(pic,{x,y,s:scale});pic._img.style.clipPath=`inset(${b[1]*p}px ${(1080-b[2])*p}px ${(2400-b[3])*p}px ${b[0]*p}px)`;pic.dataset.sourceFrame=n;pic.dataset.focus=p;
  };
 }else if(s.kind==='knowledge'){
  const title=text(sc.el,s.expression,470,56,{phrase:true,color:'#f5d575',maxHeight:150,minSize:50}),items=[];
  if(s.phase==='meaning_usage'){
   items.push([text(sc.el,s.meaning,730,44,{maxHeight:160,minSize:42}),.12]);items.push([text(sc.el,s.teaching.usage_zh,990,42,{maxHeight:360,minSize:40}),.48]);
  }else{
   items.push([text(sc.el,marked(s.teaching.example_en,s.observed_form),790,48,{html:true,raw:s.teaching.example_en,maxHeight:290,minSize:44}),0]);items.push([text(sc.el,s.teaching.example_zh,1130,44,{maxHeight:230,minSize:42}),.32]);
  }
  const card=anchor(sc,s.anchor);LAYOUT_JOBS.push(()=>compactStack(s.id,[title,...items.map(x=>x[0])],card.top-24,s.phase==='meaning_usage'?[8,18]:[18,8],'compact-knowledge-stack'));
  sc.update=t=>{if(s.phase==='meaning_usage')assemble(title,t,s.start,.2);else place(title);for(const[e,at]of items)assemble(e,t,s.start+at,.2);card.show();};
 }else if(s.kind==='comment'){
  const card=anchor(sc,s.anchor),zh=text(sc.el,s.translation,850,44,{maxHeight:230,minSize:42});LAYOUT_JOBS.push(()=>compactStack(s.id,[zh],card.top-24,[],'compact-comment-translation'));sc.update=t=>{card.show();assemble(zh,t,s.start,.2);};
 }else if(s.kind==='film'){
  const {pic,g,viewport}=framedPicture(sc,s,{x:0,y:820,w:1080,h:620});
  const en=text(sc.el,marked(s.cues[0].en,s.cues[0].highlight),430,56,{html:true,raw:s.cues[0].en,maxHeight:175,minSize:48}),zh=text(sc.el,s.cues[0].zh,650,52,{maxHeight:145,minSize:46}),card=anchor(sc,s.anchor);zh.firstElementChild.style.fontStyle='italic';
  const badge=s.badge?text(sc.el,s.badge,400,38,{color:'#f5d575',maxHeight:125,minSize:36}):null;
  LAYOUT_JOBS.push(()=>{g.y=card.top-24-g.h;pic._y=g.y;compactStack(s.id,badge?[badge,en,zh]:[en,zh],g.y-12,badge?[18,8]:[8],'compact-bilingual-captions');LAYOUT_RECORDS.push({scene:s.id,rule:'compact-film-stack',geometry:g,viewport,subtitleToMovieGap:12,movieToSourceGap:24,sourceTop:card.top});});
  sc.update=t=>{clipFrame(pic,s,t);place(pic);place(en);place(zh);if(badge)place(badge);card.show();};
 }
}
