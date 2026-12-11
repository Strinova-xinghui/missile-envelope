global.window=global;
function E(t){return {tagName:String(t).toUpperCase(),children:[],attrs:{},style:{},textContent:'',
  appendChild(c){this.children.push(c);return c},removeChild(c){return c},
  setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]||null},
  addEventListener(){},querySelector(){return null},querySelectorAll(){return []},
  getBoundingClientRect(){return{width:760,height:420,left:0,top:0}},
  get firstChild(){return this.children[0]||null}};}
global.document={createElementNS:(n,t)=>E(t),createElement:t=>E(t),createTextNode:t=>({nodeValue:t})};
const F=require(process.argv[2]);
const svg=E('svg');
const pts=[{key:'A',label:'A',dv:850,bc:1200},{key:'B',label:'B',dv:900,bc:1500},{key:'C',label:'C',dv:1100,bc:1800}];
F.renderPlane(svg, pts, F.styleOf(null), F.VIEW, null);
const out={circles:[],rootTitles:0};
function walk(n,depth){ (n.children||[]).forEach(c=>{
  if(c.tagName==='TITLE'&&depth===0){out.rootTitles++;}
  if(c.tagName==='CIRCLE'){
    const titles=(c.children||[]).filter(x=>x.tagName==='TITLE');
    out.circles.push({key:(c.children||[]).length, titles:titles.length, text:titles[0]?titles[0].textContent:null});
  }
  walk(c,depth+1);});}
walk(svg,0);
process.stdout.write(JSON.stringify(out));