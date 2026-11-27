// Reusable 1080x1920 readalong adapter, derived from the 20261117 layout; frozen originals unchanged.
const EP=window.EPISODE;
const html=s=>String(s).replace(/’/g,"'").replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
function copy(sc,txt,x,y,w,size,color='#fff',weight=560){return mk(sc.el,`<div style="width:${w}px;font-size:${size}px;line-height:1.24;font-weight:${weight};white-space:pre-wrap;overflow-wrap:normal;word-break:normal;color:${color}">${html(txt)}</div>`,x,y);}
function picture(sc,src){const m=EP.media.original;const e=mk(sc.el,`<img src="${src}" style="width:${m.width}px;height:${m.height}px;display:block">`,0,0);e.im=e.firstElementChild;return e;}
function reveal(e,u,at){if(u<at){place(e,{o:0});return;}const p=EZ.out(clamp((u-at)/.26));place(e,{o:p,y:e._y+9*(1-p)});e.style.clipPath=`inset(0 0 ${(1-p)*100}% 0)`;}
function card(sc,p){const k=p.cardScale;return mk(sc.el,`<img src="${p.card}" style="width:${(p.box[2]-p.box[0])*k}px;height:${(p.box[3]-p.box[1])*k}px;display:block">`,p.cardX,p.cardY);}
for(const seg of EP.segments){
 const sc=new Scene(seg.start,seg.end,'#000',{trans:null});sc.el.dataset.scene=seg.id;
 if(seg.kind==='original'){
  const pic=picture(sc,'frames/original/0000.jpg');
  const box=seg.captionBox,view=seg.viewport,k=Math.min(1080/view[2],1920/view[3]),px=(1080-view[2]*k)/2-view[0]*k,py=(1920-view[3]*k)/2-view[1]*k;
  const cn=copy(sc,'',box.x,box.y,box.width,box.size||36,'#fff',550);cn.firstElementChild.style.cssText+=';text-align:left;-webkit-text-stroke:1.1px #000;paint-order:stroke fill';
  sc.update=t=>{const u=t-sc.s,n=clamp(Math.floor(u*30+1e-5),0,seg.sourceFrames-1);setFrame(pic.im,`frames/original/${String(n).padStart(4,'0')}.jpg`);place(pic,{x:px,y:py,s:k});const cue=seg.originalCaptions.find(c=>u>=c.start&&u<c.end);cn.firstElementChild.textContent=cue?.zh||'';cn._y=box.y;place(cn,{o:cue?1:0});};
 }else if(seg.kind==='fun'){
  const items=seg.points.map(p=>({p,zh:p.translation?copy(sc,p.translation,60,0,960,54,'#fff',580):null,source:card(sc,p)}));
  sc.update=t=>{const u=t-sc.s,q=EZ.out(clamp(u/.2));for(const {p,zh,source} of items){place(source);if(zh){zh._y=p.cardY-zh.firstElementChild.offsetHeight-12;place(zh,{o:q,y:zh._y+9*(1-q)});} }};
 }else if(seg.kind==='readalong'){
  const p=seg.point, panel=document.createElement('div');panel.style.cssText='position:absolute;left:0;top:770px;width:1080px;height:940px;overflow:hidden';sc.el.appendChild(panel);
  const pic=picture(sc,`frames/${p.key}/0000.jpg`);panel.appendChild(pic);
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('width','1080');svg.setAttribute('height','940');svg.style.cssText='position:absolute;inset:0;pointer-events:none';panel.appendChild(svg);
  const mask=document.createElementNS('http://www.w3.org/2000/svg','path');mask.setAttribute('fill','#000');mask.setAttribute('fill-rule','evenodd');svg.appendChild(mask);
  const source=card(sc,p),en=copy(sc,p.quote,72,150,864,p.quote.length>80?49:54,'#ff7d79',650),zh=copy(sc,p.translation,72,0,864,48);
  const expression=copy(sc,p.expression,72,0,864,47,'#f4d17c',700),meaning=copy(sc,p.meaning,72,0,864,44,'#f4d17c'),usage=copy(sc,p.usage,72,0,864,42,'#f4d17c');
  const label=copy(sc,'换个场景说 · 教学例句',72,0,864,28,'#aaa'),example=copy(sc,p.example,72,0,864,43),exampleZh=copy(sc,p.exampleZh,72,0,864,43);
  const stages=Object.fromEntries(seg.stages.map(s=>[s.stage,s.atFrame/30]));
  const layout=()=>{let y=en._y+en.firstElementChild.offsetHeight+16;for(const[e,gap]of [[zh,30],[expression,8],[meaning,12],[usage,24],[label,10],[example,10],[exampleZh,0]]){e._y=y;y+=e.firstElementChild.offsetHeight+gap;}sc.el.dataset.textBottom=String(y);};
  sc.update=t=>{const u=t-sc.s,n=Math.floor(u*30+1e-5),pr=clamp(n/(seg.scrollFrames-1)),focus=EZ.inout(clamp((pr-.08)/.92)),k=lerp(1.35,p.cardScale,focus),x=lerp(10,p.cardX-p.cardScale*p.box[0],focus),y=lerp(-720*1.35,p.cardY-770-p.cardScale*p.box[1],focus);
   const by=p.nativeTrack[clamp(n,0,seg.scrollFrames-1)].y;
   if(n<seg.scrollFrames){setFrame(pic.im,`frames/${p.key}/${String(n).padStart(4,'0')}.jpg`);place(pic,{x,y,s:k});}else place(pic,{o:0});
   const bx=x+k*p.box[0]-7,hy=y+k*by-6,bw=k*(p.box[2]-p.box[0])+14,bh=k*(p.box[3]-p.box[1])+12;mask.setAttribute('d',`M0 0H1080V940H0Z M${bx} ${hy}h${bw}v${bh}h${-bw}Z`);mask.setAttribute('opacity',String(lerp(.1,.95,focus)));panel.style.opacity=n<seg.scrollFrames?'1':'0';place(source,{o:n>=seg.scrollFrames?1:0});
   layout();reveal(en,u,stages.english);reveal(zh,u,stages.translation);for(const e of [expression,meaning,usage])reveal(e,u,stages.explanation);for(const e of [label,example,exampleZh])reveal(e,u,stages.example);
  };
 }else if(seg.kind==='comment_insight'){
  const p=seg.point,source=card(sc,p);
  source.dataset.sourceCard=p.key;
  const hook=seg.hook?copy(sc,seg.hook,72,0,864,56,'#f4d17c',700):null;
  if(hook)hook.firstElementChild.style.textWrap='balance';
  const zh=copy(sc,p.translation,72,0,864,48,'#fff',580);
  const expression=copy(sc,p.expression+' · '+p.meaning,72,0,864,52,'#f4d17c',700);
  const insight=copy(sc,seg.insight,72,0,864,44,'#fff',560);
  const label=copy(sc,'教学例句',72,0,864,30,'#bbb');
  const example=copy(sc,p.example,72,0,864,48,'#fff',650),exampleZh=copy(sc,p.exampleZh,72,0,864,46);
  const stages=Object.fromEntries(seg.stages.map(s=>[s.stage,s.atFrame/30]));
  sc.update=t=>{
   const u=t-sc.s;
   if(hook){hook._y=p.cardY-hook.firstElementChild.offsetHeight-24;place(hook);}
   place(source);
   let y=p.cardY+(p.box[3]-p.box[1])*p.cardScale+20;
   for(const [e,gap] of [[zh,32],[expression,14],[insight,28],[label,10],[example,10],[exampleZh,0]]){
    e._y=y;y+=e.firstElementChild.offsetHeight+gap;
   }
   place(zh);
   reveal(expression,u,stages.expression??stages.explanation);
   reveal(insight,u,stages.explanation);
   for(const e of [label,example,exampleZh])reveal(e,u,stages.example);
   sc.el.dataset.textBottom=String(y);
  };
 }else if(seg.kind==='film' && EP.editProfile==='retention_v1'){
  const p=seg.point,m=EP.media[seg.media],source=card(sc,p);
  const badge=copy(sc,seg.badge,72,0,864,36,'#f4d17c',650);
  const en=copy(sc,'',72,0,864,50,'#fff',650),zh=copy(sc,'',72,0,864,46);
  const pic=mk(sc.el,`<img src="media/${seg.media}/talk/clip_000/f_00001.jpg" style="width:${m.width}px;height:${m.height}px;display:block">`,0,0);pic.im=pic.firstElementChild;
  sc.update=t=>{
   const u=t-sc.s,n=Math.min(Math.floor(u*30+1e-5),seg.sourceFrames-1);
   setFrame(pic.im,`media/${seg.media}/talk/clip_000/f_${String(n+1).padStart(5,'0')}.jpg`);
   const cue=[...seg.cues].reverse().find(c=>u>=c.start)||seg.cues[0];
   en.firstElementChild.textContent=cue.en;zh.firstElementChild.textContent=cue.zh;
   let y=p.cardY+(p.box[3]-p.box[1])*p.cardScale+24;
   for(const[e,gap]of [[badge,20],[en,12],[zh,28]]){e._y=y;y+=e.firstElementChild.offsetHeight+gap;}
   const k=Math.min(936/m.width,640/m.height,(1700-y)/m.height);
   place(pic,{x:(1080-m.width*k)/2,y,s:k});[source,badge,en,zh].forEach(e=>place(e));
   sc.el.dataset.textBottom=String(y+m.height*k);
  };
 }else if(seg.kind==='film'){
  const p=seg.point,m=EP.media[seg.media],pic=mk(sc.el,`<img src="media/${seg.media}/talk/clip_000/f_00001.jpg" style="width:${m.width}px;height:${m.height}px;display:block">`,0,0);pic.im=pic.firstElementChild;
  const k=Math.min(1080/m.width,590/m.height),px=(1080-m.width*k)/2,py=600+(590-m.height*k)/2;
  const badge=copy(sc,seg.badge,72,160,864,39,'#f4d17c',650),en=copy(sc,'',72,270,864,51,'#fff',650),zh=copy(sc,'',72,0,864,46),source=card(sc,p);
  sc.update=t=>{const u=t-sc.s,n=Math.min(Math.floor(u*30+1e-5),seg.sourceFrames-1);setFrame(pic.im,`media/${seg.media}/talk/clip_000/f_${String(n+1).padStart(5,'0')}.jpg`);place(pic,{x:px,y:py,s:k});const cue=[...seg.cues].reverse().find(c=>u>=c.start)||seg.cues[0];en.firstElementChild.textContent=cue.en;zh.firstElementChild.textContent=cue.zh;zh._y=en._y+en.firstElementChild.offsetHeight+14;[badge,en,zh,source].forEach(e=>place(e));};
 }else if(seg.kind==='recap'){
  const els=seg.blocks.map(([text,size,color])=>copy(sc,text,72,0,864,size,color==='gold'?'#f4d17c':'#fff'));
  sc.update=()=>{let y=170;for(const e of els){e._y=y;place(e);y+=e.firstElementChild.offsetHeight+24;}sc.el.dataset.textBottom=String(y);};
 }else{
  const a=copy(sc,'信号解析完毕',72,825,864,62,'#f4d17c',700),b=copy(sc,'END OF TRANSMISSION',72,925,864,32);sc.update=()=>{place(a);place(b);};
 }
}
