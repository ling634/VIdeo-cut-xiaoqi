// Optional original/replay-only caption layer. Movies and teaching keep their old renderer.
window.OriginalDialogue={
 build(sc,s,g){
  const settings=EP.originalDialogue,rows=s.originalCaptions||[];
  const layer=mk(sc.el,'<div class="original-dialogue-text"></div>',settings.safeRect[0],0);
  layer.classList.add('original-dialogue-layer');const el=layer.firstElementChild;
  el.style.width=(settings.safeRect[2]-settings.safeRect[0])+'px';el.style.fontSize=settings.fontSize+'px';el.style.webkitTextStroke=settings.outline+'px #000';
  LAYOUT_JOBS.push(()=>{for(const c of rows){el.textContent=c.zh;const h=fitTextBox(el,settings.maxHeight,settings.minFontSize);if(h>settings.maxHeight+.5)throw Error('Original caption is too tall '+c.id);}LAYOUT_RECORDS.push({scene:s.id,rule:'original-dialogue-caption',safeRect:settings.safeRect,fontSize:settings.fontSize,outline:settings.outline,shadow:false,cues:rows.map(c=>({id:c.id,turn_id:c.turn_id,start:c.start,end:c.end}))});});
  return{update(t){const c=rows.find(c=>t-s.start>=c.start-1e-6&&t-s.start<c.end-1e-6);el.textContent=c?.zh||'';const h=el.getBoundingClientRect().height;place(layer,{y:settings.safeRect[3]-h,o:c?1:0});layer.dataset.cueId=c?.id||'';layer.dataset.turnId=c?.turn_id||'';}}
 }
};
