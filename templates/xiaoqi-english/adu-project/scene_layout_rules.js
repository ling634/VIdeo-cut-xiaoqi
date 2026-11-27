// Episode-independent rules: native source contain, full landscape films, safe raised text.
window.LAYOUT_RECORDS=[];const LAYOUT_JOBS=[];
function containGeometry(w,h,box){let k=Math.min(box.w/w,box.h/h);return{x:box.x+(box.w-w*k)/2,y:box.y+(box.h-h*k)/2,w:w*k,h:h*k};}
function fitTextBox(el,maxHeight,minSize=38){const clone=el.cloneNode(true);clone.style.position='fixed';clone.style.left='-10000px';clone.style.top='0';clone.style.visibility='hidden';document.body.appendChild(clone);let size=parseFloat(el.style.fontSize);while(clone.getBoundingClientRect().height>maxHeight&&size>minSize){size-=1;clone.style.fontSize=size+'px';}const h=clone.getBoundingClientRect().height;clone.remove();el.style.fontSize=size+'px';if(h>maxHeight+1)throw Error('Text exceeds safe layout: '+el.textContent);return h;}
window.applySceneLayouts=()=>{LAYOUT_JOBS.forEach(f=>f());};
// All heights are measured after fonts are ready, before the official Adu clock starts.
function measuredHeight(e){return fitTextBox(e.firstElementChild,2000,parseFloat(e.firstElementChild.style.fontSize));}
function compactStack(scene,elements,bottom,gaps,rule){
 const heights=elements.map(measuredHeight),height=heights.reduce((a,b)=>a+b,0)+gaps.reduce((a,b)=>a+b,0);let y=bottom-height;
 if(y<400)throw Error('Compact stack exceeds safe top: '+scene);
 const boxes=[];elements.forEach((e,i)=>{e._y=y;boxes.push({y,height:heights[i],text:e.textContent,fontSize:parseFloat(e.firstElementChild.style.fontSize)});y+=heights[i]+(gaps[i]||0);});
 LAYOUT_RECORDS.push({scene,rule,top:bottom-height,bottom,gaps,boxes});return boxes;
}
