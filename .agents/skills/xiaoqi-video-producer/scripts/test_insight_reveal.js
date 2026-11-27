// Exercise the actual scene renderer at reveal boundaries without starting a browser or making media.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const renderer = fs.readFileSync(path.join(__dirname, '../assets/readalong-scenes.js'), 'utf8');
function render(stages) {
  const elements = [], scenes = [];
  const point = {key:'one', card:'real.png', cardScale:1, box:[0,0,600,120], cardX:72, cardY:200,
    translation:'TRANSLATION', expression:'EXPRESSION', meaning:'MEANING', example:'EXAMPLE', exampleZh:'EXAMPLE_ZH'};
  const context = {window:{EPISODE:{segments:[{kind:'comment_insight',start:0,end:10,point,insight:'CONTEXT',stages}]}},
    Scene:class {constructor(start){this.s=start;this.el={dataset:{}};scenes.push(this);}},
    mk:(parent,text,x,y)=>{const e={text,firstElementChild:{style:{},offsetHeight:20},style:{},dataset:{},_y:y};elements.push(e);return e;},
    place:(e,values={})=>Object.assign(e,values), EZ:{out:x=>x}, clamp:x=>Math.min(1,Math.max(0,x))};
  vm.runInNewContext(renderer,context);
  const find=tag=>elements.find(e=>e.text.includes('>'+tag+'<'));
  const expression=elements.find(e=>e.text.includes('EXPRESSION · MEANING'));
  return {update:t=>scenes[0].update(t), expression, context:find('CONTEXT'), example:find('EXAMPLE')};
}
const current=render([{stage:'expression',atFrame:48},{stage:'explanation',atFrame:96},{stage:'example',atFrame:144}]);
current.update(1.59); assert.equal(current.expression.o,0); assert.equal(current.context.o,0); assert.equal(current.example.o,0);
current.update(1.7); assert.ok(current.expression.o>0); assert.equal(current.context.o,0); assert.equal(current.example.o,0);
current.update(3.3); assert.equal(current.expression.o,1); assert.ok(current.context.o>0); assert.equal(current.example.o,0);
current.update(4.9); assert.ok(current.example.o>0);
current.update(0); assert.equal(current.expression.o,0); assert.equal(current.context.o,0); assert.equal(current.example.o,0);
const legacy=render([{stage:'expression',atFrame:54},{stage:'explanation',atFrame:108},{stage:'example',atFrame:162}]);
legacy.update(1.79); assert.equal(legacy.expression.o,0); assert.equal(legacy.context.o,0); assert.equal(legacy.example.o,0);
legacy.update(1.9); assert.ok(legacy.expression.o>0); assert.equal(legacy.context.o,0); assert.equal(legacy.example.o,0);
legacy.update(3.7); assert.equal(legacy.expression.o,1); assert.ok(legacy.context.o>0); assert.equal(legacy.example.o,0);
legacy.update(5.5); assert.ok(legacy.example.o>0);
const historical=render([{stage:'explanation',atFrame:84},{stage:'example',atFrame:168}]);
historical.update(2.9); assert.ok(historical.expression.o>0); assert.ok(historical.context.o>0); assert.equal(historical.example.o,0);
console.log('Three separate reveal boundaries, rewind, legacy 1.8s profile and historical two-stage compatibility passed');
