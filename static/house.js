/* The 3D house on Home, drawn with WebGL2 and no libraries. The house is an example until a real floor plan is connected.
   window.PVHouse(canvas, state) returns {request()}; state = {mode:'outside'|'inside'|'walls', lev:[1,1,1]}. */
window.PVHouse = function (canvas, U) {
'use strict';
const isDark = () => document.documentElement.dataset.theme === 'dark';
U.lights = U.lights || {}; U.show = U.show || {}; U.room = null;   // lights: room -> 0 to 1. show: {solar, ev, battery}
const ROOMS = [
  {id:'living', name:'Living room', r:[0,12,18,28]}, {id:'spare', name:'Spare room', r:[0,0,18,12]},
  {id:'kitchen', name:'Kitchen', r:[18,0,32,14]}, {id:'entry', name:'Entry', r:[18,14,32,28]},
  {id:'office', name:'Office', r:[32,14,46,28]}, {id:'utility', name:'Utility room', r:[32,0,46,14]},
  {id:'garage', name:'Garage', r:[46,4,68,30]}
];
const V = {sub:(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]], cross:(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]], norm:a=>{const l=Math.hypot(...a)||1;return a.map(v=>v/l)}, dot:(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]};
function mul(a,b){const o=new Float32Array(16);for(let c=0;c<4;c++)for(let r=0;r<4;r++){let s=0;for(let k=0;k<4;k++)s+=a[k*4+r]*b[c*4+k];o[c*4+r]=s}return o}
function look(e,t){const z=V.norm(V.sub(e,t)),x=V.norm(V.cross([0,1,0],z)),y=V.cross(z,x);return new Float32Array([x[0],y[0],z[0],0,x[1],y[1],z[1],0,x[2],y[2],z[2],0,-V.dot(x,e),-V.dot(y,e),-V.dot(z,e),1])}
function persp(f,a,n,fr){const t=1/Math.tan(f/2);return new Float32Array([t/a,0,0,0,0,t,0,0,0,0,(fr+n)/(n-fr),-1,0,0,2*fr*n/(n-fr),0])}
function ortho(s,n,f){return new Float32Array([1/s,0,0,0,0,1/s,0,0,0,0,-2/(f-n),0,0,0,-(f+n)/(f-n),1])}
const hex = h => [1,3,5].map(i => Math.pow(parseInt(h.slice(i,i+2),16)/255, 2.2));

/* a mesh is a flat list: position 3, normal 3, color 3, extra a, extra b */
class Mesh{
  constructor(){ this.d = []; }
  tri(p,q,r,c,a=-1,b=0,n){ n = n || V.norm(V.cross(V.sub(q,p),V.sub(r,p))); for(const v of [p,q,r]) this.d.push(...v,...n,...c,a,b); }
  quad(p,q,r,s,c,a,b){ this.tri(p,q,r,c,a,b); this.tri(p,r,s,c,a,b); }
  box(x0,y0,z0,x1,y1,z1,col,a=-1,b=0){
    const c = typeof col === 'string' ? hex(col) : col, P = (x,y,z) => [x?x1:x0,y?y1:y0,z?z1:z0];
    this.quad(P(0,0,1),P(1,0,1),P(1,1,1),P(0,1,1),c,a,b); this.quad(P(1,0,0),P(0,0,0),P(0,1,0),P(1,1,0),c,a,b);
    this.quad(P(1,0,1),P(1,0,0),P(1,1,0),P(1,1,1),c,a,b); this.quad(P(0,0,0),P(0,0,1),P(0,1,1),P(0,1,0),c,a,b);
    this.quad(P(0,1,1),P(1,1,1),P(1,1,0),P(0,1,0),c,a,b);
  }
  cyl(x,z,y0,y1,r0,r1,col,n=14){ const c = hex(col); for(let i=0;i<n;i++){ const t=i/n*6.2832,u=(i+1)/n*6.2832,A=[x+Math.cos(t)*r0,y0,z+Math.sin(t)*r0],B=[x+Math.cos(u)*r0,y0,z+Math.sin(u)*r0],C=[x+Math.cos(u)*r1,y1,z+Math.sin(u)*r1],D=[x+Math.cos(t)*r1,y1,z+Math.sin(t)*r1]; this.quad(B,A,D,C,c); this.tri([x,y1,z],C,D,c); } }
  blob(x,y,z,rx,ry,col,seed){ const c=hex(col),N=9,M=6,pt=(i,j)=>{const t=(i%N)/N*6.2832,p=j/M*Math.PI,w=(j===0||j===M)?1:1+.13*Math.sin(i%N*12.9+j*78.2+seed*5.1);return [x+Math.sin(p)*Math.cos(t)*rx*w,y+Math.cos(p)*ry*w,z+Math.sin(p)*Math.sin(t)*rx*w]}; for(let i=0;i<N;i++)for(let j=0;j<M;j++){ const a=pt(i,j),b=pt(i+1,j),d=pt(i+1,j+1),e=pt(i,j+1); if(j>0)this.tri(a,b,d,c); if(j<M-1)this.tri(a,d,e,c); } }
}
const G = {solid:new Mesh(), wall:new Mesh(), roof:new Mesh(), glass:new Mesh(), run:new Mesh(), solar:new Mesh(), ev:new Mesh(), battery:new Mesh()};
const SPOT = {solar:[31,14.5,20], ev:[66.800,5,31], battery:[47.300,6.500,31], home:[9,5,28.500]};
const WALL = '#e4e2da', TRIM = '#fbfaf6', H = 9;
const ri = id => ROOMS.findIndex(r => r.id === id);

(function build(){
  const S = G.solid, W = G.wall, GL = G.glass;
  /* ground */
  const lawn = hex('#7f9a72'); for(let i=0;i<64;i++){ const t=i/64*6.2832,u=(i+1)/64*6.2832,R=130; S.tri([34,-.62,14],[34+Math.cos(u)*R,-.62,14+Math.sin(u)*R],[34+Math.cos(t)*R,-.62,14+Math.sin(t)*R],lawn,-1,2,[0,1,0]); }
  S.box(47.5,-.6,30,66.500,-.42,62,'#b9b8b2',-1,2);
  S.box(22.500,-.6,33,27.500,-.4,45,'#c9c4b8'); S.box(22.500,-.6,41,47.500,-.41,45,'#c9c4b8');
  S.box(17,-.6,28,33,-.08,33.500,'#b98f63'); S.box(14,-.6,-13,36,-.1,0,'#b98f63');
  for(let i=0;i<8;i++) S.box(14,-.09,-13+i*1.63,36,-.02,-13+i*1.63+1.5,'#c39a6e');
  S.box(-.5,-.6,-.5,46.500,0,28.500,'#8d8c86'); S.box(46,-.6,3.500,68.500,0,30.500,'#8d8c86');
  /* floors */
  const FL = {living:'#b98a5a',spare:'#a9a59b',kitchen:'#cfcabd',entry:'#b98a5a',office:'#9c7650',utility:'#a4a9a8',garage:'#a6a5a0'};
  for(const r of ROOMS){ const [a,b,c,d] = r.r; S.box(a,0,b,c,.12,d,FL[r.id]); }
  for(let z=14;z<28;z+=1.6) S.box(.3,.12,z,31.700,.135,z+.07,'#8d6640');

  /* walls: along x or z, with openings [from,to,sill,head,type,room] */
  function wall(ax, at, from, to, ops=[], t=.5, col=WALL){
    const put = (a,b,y0,y1,c=col,g=W,rm=-1,th=t) => { if(b-a<.01||y1-y0<.01) return; const o=th/2; ax==='x' ? g.box(a,y0,at-o,b,y1,at+o,c,rm,1) : g.box(at-o,y0,a,at+o,y1,b,c,rm,1); };
    let p = from;
    for(const [a,b,s,h,ty,rm] of [...ops].sort((m,n)=>m[0]-n[0])){
      put(p,a,0,H); put(a,b,0,s); put(a,b,h,H); p = b;
      if(ty === 'door') { put(a,b,s,h,rm || '#26444b',W,-1,.22); }
      if(ty === 'win' || ty === 'gdoor'){
        const T=.72; put(a-.25,a+.12,s-.2,h+.25,TRIM,W,-1,T); put(b-.12,b+.25,s-.2,h+.25,TRIM,W,-1,T); put(a,b,h-.05,h+.25,TRIM,W,-1,T); put(a,b,s-.25,s+.08,TRIM,W,-1,T+.15);
      }
      if(ty === 'win'){ put(a+.1,b-.1,s+.08,h,'#9fc0cc',GL,ri(rm),.12); const m=(a+b)/2; put(m-.07,m+.07,s,h,TRIM,W,-1,.3); if(b-a>7){ for(const q of [.25,.75]){const k=a+(b-a)*q; put(k-.07,k+.07,s,h,TRIM,W,-1,.3);} } }
      if(ty === 'gdoor') for(let i=0;i<4;i++) put(a,b,s+i*(h-s)/4+.05,s+(i+1)*(h-s)/4-.05,'#d6d1c5',W,-1,.25);
    }
    put(p,to,0,H);
  }
  wall('x',28,0,46,[[3,15,1.8,7.600,'win','living'],[19.500,21,1.500,7.200,'win','entry'],[23,27,0,7.200,'door'],[29,30.500,1.500,7.200,'win','entry'],[35,43,2.500,7.600,'win','office']]);
  wall('x',0,0,46,[[5,12,2.800,7.400,'win','spare'],[20,30,.2,7.400,'win','kitchen'],[36,39,4,7.200,'win','utility']]);
  wall('z',0,0,28,[[3.500,9,2.800,7.400,'win','spare'],[16.500,24,2.200,7.600,'win','living']]);
  wall('z',46,0,30,[[8,11,0,7,'open']]);
  wall('z',68,4,30,[[12,17,4,7.200,'win','garage'],[21,26,4,7.200,'win','garage']]);
  wall('x',4,46,68); wall('x',30,46,68,[[48.500,65.500,0,7.800,'gdoor']]);
  wall('x',12,0,18,[[13.500,16.500,0,7,'open']],.36); wall('z',18,0,28,[[17,24,0,7.800,'open'],[13,13.01,0,7,'open']],.36);
  wall('z',32,0,28,[[9,12,0,7,'open'],[17,20,0,7,'open']],.36); wall('x',14,18,46,[[20,30,0,7.800,'open']],.36);

  /* furniture */
  const soft='#50717a', wood='#8a5f3b', dark='#2a3338';
  S.box(3,.12,19,14.500,.17,26,'#c9bca6'); S.box(4,.3,23,13,1.600,26,soft); S.box(4,1.600,25,13,3,26,soft); S.box(3.200,.3,23,4.200,2.300,26,soft); S.box(12.800,.3,23,13.800,2.300,26,soft);
  S.box(6.500,.2,19.500,11,1.400,21.500,wood); S.box(5,.2,12.400,13,1.700,13.900,wood); S.box(5.700,2.200,12.800,12.300,5.900,13,dark);
  S.box(.4,.1,12.500,1.600,7,16.300,wood); for(let i=0;i<4;i++) for(let j=0;j<8;j++) S.box(1.300,.5+i*1.6,12.700+j*.44,1.850,1.500+i*1.6-(j*7%3)*.12,13.050+j*.44,['#b4533c','#d9a54a','#3c6e78','#e5ddcc','#5b4a80'][(i*3+j)%5]);
  S.box(1,.3,2,7.500,1.900,7.500,'#ddd9cf'); S.box(.5,.3,2,1,3.700,7.500,wood); S.box(1.200,1.900,2.300,2.700,2.350,7.200,'#fff');
  S.box(10.500,2.300,.6,16.500,2.500,3,wood); S.box(10.600,.1,.7,10.800,2.300,2.900,wood); S.box(16.200,.1,.7,16.400,2.300,2.900,wood); S.box(12.500,2.500,.8,14.700,4,.95,dark); S.box(12.700,.3,3.500,14.500,1.700,5.200,'#a83d63');
  S.box(18.400,.1,.4,29,3,2.500,'#eae7de'); S.box(18.300,3,.3,29.100,3.180,2.600,'#5e6362'); S.box(29.200,.1,.4,31.700,6,3,'#a3adb0'); S.box(18.400,.1,2.500,20.500,3,8,'#eae7de'); S.box(18.300,3,2.500,20.600,3.180,8.100,'#5e6362');
  S.box(23,.1,6.500,29.500,3,9.500,'#2f5a62'); S.box(22.700,3,6.200,29.800,3.220,10.300,'#eeeae0'); for(const x of [24,26,28]) S.cyl(x,11.200,.1,2.200,.55,.65,wood);
  S.box(18.500,.1,15,19.800,3,19.500,wood); S.box(18.350,3.800,15.500,18.500,6.500,19,'#f2efe6'); S.box(28,.1,23.800,30.300,2.500,25.200,'#c08a2c'); S.box(28.700,2.500,24.400,29.600,3,24.600,dark);
  S.box(22.500,.12,22,27.500,.17,27,'#7d3f35');
  S.box(36,2.350,15,45,2.550,18,wood); S.box(36.100,.1,15.100,36.400,2.350,17.900,wood); S.box(44.600,.1,15.100,44.900,2.350,17.900,wood); S.box(39,2.550,15.300,42,4.500,15.450,dark); S.box(39.500,.3,18.800,41.700,1.700,20.700,soft); S.box(39.500,1.700,20.400,41.700,3.700,20.700,soft);
  S.box(32.500,.1,20.500,34,4,25,'#8d9495'); S.box(43,2.550,15.800,44.300,3.200,17,'#f5f2e9');
  S.cyl(43.500,3,.1,5.200,1.100,1.100,'#d5d9d8'); S.cyl(43.500,3,5.200,8.500,.22,.22,'#8c9496',8); S.box(38.500,.1,1,41,5.800,3.800,'#75878c'); S.box(39.200,5.800,1.500,40.300,8.800,3,'#a8b2b4');
  S.box(45.200,3.200,5.300,45.650,6.300,7,'#59676b'); S.box(33,.1,1,35.300,3.200,3.500,'#f1f1ee'); S.box(35.600,.1,1,37.900,3.200,3.500,'#f1f1ee'); S.box(45.100,6.600,1.200,45.600,7.300,2.800,dark);
  /* car */
  S.box(53.800,1,9,60.200,2.700,25,'#a14a2b'); S.box(54.300,2.700,12.500,59.700,4.500,21.500,'#26343a'); S.box(54.400,4.500,13.500,59.600,4.700,20.500,'#a14a2b'); for(const x of [53.700,59.500]) for(const z of [11,20.500]) S.box(x,.15,z,x+.8,2,z+2.200,'#1c2124');
  S.box(47,.1,4.600,54,3,6.500,wood);

  /* porch */
  for(const x of [17.600,32.100]) S.box(x,-.1,32.500,x+.45,8.600,32.950,TRIM);
  G.roof.box(16.600,8.600,28,33.500,9,33.900,'#46555b');
  /* roofs */
  const RC = hex('#4a5b62'), RC2 = hex('#3d4c53');
  function gable(ax,a0,a1,b0,b1,y,h,ga0,ga1){
    const m=(b0+b1)/2, P=(a,b,q)=>ax==='x'?[a,q,b]:[b,q,a], fl=ax!=='x', R=G.roof, q4=(p,q,r,s,c)=>fl?R.quad(s,r,q,p,c):R.quad(p,q,r,s,c), th=.45;
    q4(P(a0,b1,y),P(a1,b1,y),P(a1,m,y+h),P(a0,m,y+h),RC); q4(P(a1,b0,y),P(a0,b0,y),P(a0,m,y+h),P(a1,m,y+h),RC);
    const tr=hex(TRIM); q4(P(a0,b1,y-th),P(a1,b1,y-th),P(a1,b1,y),P(a0,b1,y),tr); q4(P(a1,b0,y-th),P(a0,b0,y-th),P(a0,b0,y),P(a1,b0,y),tr);
    for(const [a,s] of [[a0,1],[a1,0]]) for(const [b,k] of [[b0,1],[b1,0]]){ const A=P(a,b,y-th),B=P(a,b,y),C=P(a,m,y+h),D=P(a,m,y+h-th); (s^k)?q4(B,A,D,C,tr):q4(A,B,C,D,tr); }
    const inset=1.5, sl=h/(m-b0), wc=hex(WALL); for(const [a,s] of [[ga0,1],[ga1,0]]){ if(a==null) continue; const A=P(a,b0+inset,H),B=P(a,b1-inset,H),C=P(a,m,y+h-.3); (s^(fl?1:0))?R.tri(A,B,C,wc):R.tri(B,A,C,wc); }
    for(let a=a0+2;a<a1-.5;a+=2){ for(const [b,d] of [[b1,1],[b0,-1]]){ const w=.07,u=.16; const A=P(a-w,b,y+u),B=P(a+w,b,y+u),C=P(a+w,m,y+h+u),D=P(a-w,m,y+h+u); d>0?q4(A,B,C,D,RC2):q4(B,A,D,C,RC2); const E=P(a+w,b,y),F=P(a+w,m,y+h),E2=P(a-w,b,y),F2=P(a-w,m,y+h); d>0?q4(B,E,F,C,RC2):q4(E,B,C,F,RC2); d>0?q4(E2,A,D,F2,RC2):q4(A,E2,F2,D,RC2);} }
  }
  gable('x',-1.500,47.500,-1.500,29.500,H-.1,7.200,-.25,46.250);
  gable('z',2.500,31.500,44.500,69.500,H-.05,5.600,3.750,30.250);
  G.roof.box(12,11,8,15,19,11,'#8f6a58'); G.roof.box(11.700,19,7.700,15.300,19.500,11.300,'#6b6f6e');

  /* energy equipment, drawn only when this home has it */
  { const P=(x,k,u)=>[x,8.9+7.2*k+u,29.5-15.5*k], dk=hex('#16283c'), ln=hex('#54708a');
    for(let i=0;i<7;i++) for(let j=0;j<2;j++){ const x0=17+i*4,x1=x0+3.75,k0=.2+j*.36,k1=k0+.34; G.solar.quad(P(x0,k0,.42),P(x1,k0,.42),P(x1,k1,.42),P(x0,k1,.42),ln); G.solar.quad(P(x0+.14,k0+.01,.47),P(x1-.14,k0+.01,.47),P(x1-.14,k1-.01,.47),P(x0+.14,k1-.01,.47),dk); } }
  G.ev.box(66.300,3.300,30.250,67.300,5.500,30.750,'#eef1f0'); G.ev.box(66.550,4.500,30.750,67.050,5.100,30.800,'#35b27c'); G.ev.box(66.700,.2,30.400,66.900,3.300,30.600,'#22292c');
  G.battery.box(46.500,.4,30.250,48.100,5,30.950,'#f2f4f3'); G.battery.box(46.800,4.100,30.950,47.800,4.300,31,'#35b27c');

  /* planting */
  const tree=(x,z,s,c,k)=>{ S.cyl(x,z,-.6,7*s,.7*s,.4*s,'#6b5442',8); S.blob(x,11*s,z,6*s,6*s,c,k); S.blob(x+2.800*s,8.600*s,z+1.500*s,3.900*s,3.600*s,c,k+3); };
  tree(-17,-6,1.15,'#577a54',1); tree(-9,-25,1.35,'#4c6f50',2); tree(48,-24,1.4,'#577a54',3); tree(80,-9,1.2,'#4c6f50',4); tree(22,-33,1.1,'#66875a',5); tree(-24,29,.85,'#66875a',6); tree(85,24,.8,'#577a54',7);
  [[1.500,30.500],[5,30.800],[8.500,30.500],[12,30.800],[15,30.400],[35.500,30.400],[39,30.700],[42.500,30.500]].forEach(([x,z],i)=>S.blob(x,.5,z,1.700,1.500+(i%3)*.2,['#4c6f50','#66875a','#5b7a4a'][i%3],i));
  [[17,46,1.600],[14.500,47.500,1],[70.500,38,1.500],[-5,22,1.300]].forEach(([x,z,r],i)=>S.blob(x,-.2,z,r,r*.7,'#9aa09d',i+20));

  /* runs behind the walls: kind, how sure (0 confirmed, 1 likely, 2 guess), path */
  const K={p:'#eda12f',w:'#3f97e8',n:'#35b27c'}, C=8.700;
  const RUNS=[
    ['p',0,[[45.400,6,6],[45.400,C,6],[31,C,6],[31,C,.3],[31,3.800,.3]]], ['p',0,[[45.400,6,5.600],[45.400,C,5.600],[45.400,C,14],[45.400,1.500,14]]],
    ['p',1,[[31,C,6],[18,C,6],[18,C,12],[9,C,12],[9,1.400,12]]], ['p',1,[[45.400,C,14],[45.900,C,14],[45.900,C,22],[45.900,1.400,22]]],
    ['p',2,[[9,C,12],[.2,C,12],[.2,C,26],[.2,1.400,26]]], ['p',2,[[46,C,5],[67.800,C,5],[67.800,C,24],[67.800,4,24]]],
    ['w',0,[[43.500,.6,3],[43.500,.6,.5],[25,.6,.5],[25,3,.5]]], ['w',1,[[25,.9,.5],[18.300,.9,.5],[18.300,.9,7]]], ['w',2,[[18.300,.9,7],[18.300,.9,11.800],[.3,.9,11.800],[.3,2,11.800]]],
    ['n',0,[[45.300,7,2],[45.300,8.200,2],[32,8.200,2],[32,8.200,16],[32,1.500,16]]], ['n',1,[[32,8.200,14],[18,8.200,14],[18,8.200,12.200],[12,8.200,12.200],[12,2,12.200]]], ['n',2,[[32,8.200,16],[32,8.200,27.800],[25,8.200,27.800]]]
  ];
  for(const [k,lv,p] of RUNS){ const c=hex(K[k]), w=[.13,.13,.55][lv]; let len=0;
    for(let i=1;i<p.length;i++){ const a=p[i-1],b=p[i],L=Math.hypot(...V.sub(b,a)),n=Math.max(1,Math.ceil(L/.5)); for(let j=0;j<n;j++){ const A=a.map((v,q)=>v+(b[q]-v)*j/n),B=a.map((v,q)=>v+(b[q]-v)*(j+1)/n); const on=lv!==1||((len+j*L/n)%2)<1.2; if(on) G.run.box(Math.min(A[0],B[0])-w,Math.min(A[1],B[1])-w,Math.min(A[2],B[2])-w,Math.max(A[0],B[0])+w,Math.max(A[1],B[1])+w,Math.max(A[2],B[2])+w,c,lv,0); } len+=L; }
    if(lv<2) for(const e of [p[0],p[p.length-1]]) G.run.box(e[0]-.4,e[1]-.4,e[2]-.4,e[0]+.4,e[1]+.4,e[2]+.4,c,lv,0);
  }
})();

const GLV = (function(){
  const cv = canvas, gl = cv.getContext('webgl2', {antialias:true, alpha:false});
  if(!gl) throw new Error('no WebGL2');
  const VS = `#version 300 es
  layout(location=0) in vec3 p; layout(location=1) in vec3 n; layout(location=2) in vec3 c; layout(location=3) in vec2 e;
  uniform mat4 uVP,uLP; uniform float uCut,uLift; out vec3 wp,nn,cc; out vec4 lp; flat out vec2 ee;
  void main(){ vec3 q=p; if(e.y>.5&&e.y<1.5) q.y=min(q.y,uCut); q.y+=uLift; wp=q; nn=n; cc=c; ee=e; lp=uLP*vec4(q+n*.18,1.); gl_Position=uVP*vec4(q,1.); }`;
  const FS = `#version 300 es
  precision highp float; precision highp sampler2DShadow;
  in vec3 wp,nn,cc; in vec4 lp; flat in vec2 ee; out vec4 o;
  uniform sampler2DShadow uSh; uniform vec3 uSun,uSunC,uSky,uGnd,uBg,uSelC; uniform float uAlpha,uNight,uKind; uniform vec4 uR[7]; uniform float uOn[7]; uniform int uSel; uniform vec3 uLev;
  void main(){
    vec3 n=normalize(nn); if(!gl_FrontFacing) n=-n;
    if(uKind>2.5){ int l=int(ee.x+.5); float v=l==0?uLev.x:l==1?uLev.y:uLev.z; if(v<.5) discard; float a=l==2?.24:1.; o=vec4(pow(cc,vec3(1./2.2))*(.86+.14*n.y),a*uAlpha); return; }
    vec3 s=lp.xyz/lp.w*.5+.5; float sh=0.; for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++) sh+=texture(uSh,vec3(s.xy+vec2(i,j)/1700.,s.z-.0012)); sh/=9.;
    vec3 L=mix(uGnd,uSky,n.y*.5+.5)+uSunC*max(dot(n,uSun),0.)*sh;
    vec3 q=wp+n*.35, warm=vec3(1.,.66,.34); float sel=0.;
    for(int i=0;i<7;i++){ vec4 r=uR[i]; if(q.x>r.x&&q.x<r.z&&q.z>r.y&&q.z<r.w&&q.y<9.){ vec3 d=vec3((r.x+r.z)*.5,8.,(r.y+r.w)*.5)-wp; float f=(.4+.9*max(dot(n,normalize(d)),0.))/(1.+dot(d,d)/150.); L+=warm*f*uOn[i]*mix(.3,1.7,uNight); if(i==uSel) sel=1.; } }
    vec3 dp=vec3(25.,8.,31.)-wp; if(wp.z>28.) L+=warm*max(dot(n,normalize(dp)),0.)*uNight*uOn[3]*1.6/(1.+dot(dp,dp)/40.);
    for(int k=0;k<2;k++){ vec3 g=(k==0?vec3(9.,4.,28.5):vec3(39.,4.,28.5))-wp; if(wp.z>28.3) L+=warm*(max(dot(n,normalize(g)),0.)*.8+.1)*uNight*(k==0?uOn[0]:uOn[4])/(1.+dot(g,g)/26.); }
    vec3 c=cc*L; float a=uAlpha;
    if(uKind>1.5&&uKind<2.5){ int r=int(ee.x+.5); float on=ee.x<0.?0.:uOn[r]; vec3 gc=mix(vec3(.30,.44,.50),vec3(.035,.06,.085),uNight); c=mix(gc,vec3(1.,.6,.25)*1.25,on*uNight*.9); a=mix(.62,.94,uNight)*uAlpha; }
    c=mix(c,c*.75+uSelC*.35,sel*.5);
    c=c*(1.+c*.12)/(1.+c*.42); c=pow(c,vec3(1./2.2));
    float d=length(wp.xz-vec2(34.,14.)); if(ee.y>1.5) c=mix(c,uBg,smoothstep(34.,78.,d));
    o=vec4(c,a);
  }`;
  const DF = `#version 300 es
  precision mediump float; void main(){}`;
  function prog(v,f){ const p=gl.createProgram(); for(const [t,s] of [[gl.VERTEX_SHADER,v],[gl.FRAGMENT_SHADER,f]]){ const h=gl.createShader(t); gl.shaderSource(h,s); gl.compileShader(h); if(!gl.getShaderParameter(h,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(h)); gl.attachShader(p,h); } gl.linkProgram(p); if(!gl.getProgramParameter(p,gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); const u={}; for(let i=0;i<gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i++){ const n=gl.getActiveUniform(p,i).name; u[n.replace('[0]','')]=gl.getUniformLocation(p,n); } return {p,u}; }
  const M=prog(VS,FS), D=prog(VS,DF), buf={};
  for(const k in G){ const va=gl.createVertexArray(), b=gl.createBuffer(); gl.bindVertexArray(va); gl.bindBuffer(gl.ARRAY_BUFFER,b); gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(G[k].d),gl.STATIC_DRAW); [[3,0],[3,12],[3,24],[2,36]].forEach(([n,o],i)=>{gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,n,gl.FLOAT,false,44,o)}); buf[k]={va,n:G[k].d.length/11}; }
  const SZ=2048, tex=gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D,tex); gl.texImage2D(gl.TEXTURE_2D,0,gl.DEPTH_COMPONENT24,SZ,SZ,0,gl.DEPTH_COMPONENT,gl.UNSIGNED_INT,null);
  for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE],[gl.TEXTURE_COMPARE_MODE,gl.COMPARE_REF_TO_TEXTURE],[gl.TEXTURE_COMPARE_FUNC,gl.LEQUAL]]) gl.texParameteri(gl.TEXTURE_2D,k,v);
  const fb=gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER,fb); gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.TEXTURE_2D,tex,0); gl.drawBuffers([gl.NONE]); gl.bindFramebuffer(gl.FRAMEBUFFER,null);
  const cam={az:-.5,el:.46,zoom:1}, A={roof:1,cut:9,wall:1,run:0,night:isDark()?1:0,el:.46,side:0,on:ROOMS.map(()=>0)};
  let raf=0, vp=null, last=0; const calm=matchMedia('(prefers-reduced-motion: reduce)');
  const request=()=>{ if(!raf) raf=requestAnimationFrame(frame); };
  function frame(t){
    raf=0; if(!cv.offsetParent) { last=0; return; }
    const w=cv.clientWidth,h=cv.clientHeight,dpr=Math.min(devicePixelRatio||1,2); if(!w||!h) return;
    if(cv.width!==Math.round(w*dpr)||cv.height!==Math.round(h*dpr)){ cv.width=Math.round(w*dpr); cv.height=Math.round(h*dpr); }
    const dt=last?Math.min(600,t-last):16; last=t; const k=calm.matches?1:1-Math.exp(-dt/130); let moving=false;
    const go=(o,key,to)=>{ const d=to-o[key]; if(Math.abs(d)<.002) o[key]=to; else { o[key]+=d*k; if(k<1) moving=true; } };
    go(A,'roof',U.mode==='outside'?1:0); go(A,'cut',U.mode==='inside'?4.200:9); go(A,'wall',U.mode==='walls'?.16:1); go(A,'run',U.mode==='walls'?1:0); go(A,'night',isDark()?1:0); go(A,'el',U.mode==='outside'?cam.el:Math.max(cam.el,.86));
    ROOMS.forEach((r,i)=>go(A.on,i,+U.lights[r.id]||0));
    const asp=w/h, f=.46, full=U.mode==='outside'&&w>900, side=U.mode!=='outside'&&w>900, need=Math.max(full?70:side?66:60,(side?92:84)/((side?w-300:w)/h)), dist=need/(2*Math.tan(f/2))*cam.zoom*1.1, T=[34,full?1.5:4,15];
    const eye=[T[0]+Math.sin(cam.az)*Math.cos(A.el)*dist,T[1]+Math.sin(A.el)*dist,T[2]+Math.cos(cam.az)*Math.cos(A.el)*dist];
    go(A,'side',side?-300/w:0); const pj=persp(f,asp,20,800); pj[8]=A.side; vp=mul(pj,look(eye,T));   // slides the house clear of the legend
    const N=A.night, mix=(a,b)=>a.map((v,i)=>v+(b[i]-v)*N), sun=V.norm(mix([-.55,.8,.62],[-.85,.42,.5])), LP=mul(ortho(64,10,260),look([34+sun[0]*130,sun[1]*130,14+sun[2]*130],[34,0,14]));
    const lift=(1-A.roof)*12;
    gl.enable(gl.DEPTH_TEST); gl.disable(gl.BLEND); gl.depthMask(true);
    gl.bindFramebuffer(gl.FRAMEBUFFER,fb); gl.viewport(0,0,SZ,SZ); gl.clear(gl.DEPTH_BUFFER_BIT); gl.useProgram(D.p); gl.uniformMatrix4fv(D.u.uVP,false,LP); if(D.u.uLP) gl.uniformMatrix4fv(D.u.uLP,false,LP); gl.uniform1f(D.u.uCut,A.cut);
    const dr=(q,g)=>{ gl.bindVertexArray(buf[g].va); gl.drawArrays(gl.TRIANGLES,0,buf[g].n); };
    gl.uniform1f(D.u.uLift,0); dr(D,'solid'); if(U.show.ev) dr(D,'ev'); if(U.show.battery) dr(D,'battery'); if(A.wall>.6) dr(D,'wall'); if(A.roof>.5){ gl.uniform1f(D.u.uLift,lift); dr(D,'roof'); }
    gl.bindFramebuffer(gl.FRAMEBUFFER,null); gl.viewport(0,0,cv.width,cv.height);
    const bg=mix([230/255,236/255,236/255],[13/255,18/255,20/255]); gl.clearColor(...bg,1); gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    const u=M.u; gl.useProgram(M.p); gl.uniformMatrix4fv(u.uVP,false,vp); gl.uniformMatrix4fv(u.uLP,false,LP); gl.uniform1i(u.uSh,0); gl.uniform1f(u.uCut,A.cut); gl.uniform1f(u.uNight,N);
    gl.uniform3fv(u.uSun,sun); gl.uniform3fv(u.uSunC,mix([1.75,1.6,1.35],[1.12,.74,.47])); gl.uniform3fv(u.uSky,mix([.62,.72,.8],[.27,.35,.43])); gl.uniform3fv(u.uGnd,mix([.34,.33,.3],[.10,.11,.11])); gl.uniform3fv(u.uBg,bg);
    gl.uniform4fv(u.uR,ROOMS.flatMap(r=>r.r)); gl.uniform1fv(u.uOn,A.on); const si=U.room&&U.mode==='inside'?ri(U.room):-1; gl.uniform1i(u.uSel,si); gl.uniform3fv(u.uSelC,[.35,.75,.85]); gl.uniform3fv(u.uLev,U.lev);
    const set=(kind,al,li=0)=>{ gl.uniform1f(u.uKind,kind); gl.uniform1f(u.uAlpha,al); gl.uniform1f(u.uLift,li); };
    set(0,1); dr(M,'solid'); if(U.show.ev) dr(M,'ev'); if(U.show.battery) dr(M,'battery');
    gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
    if(A.wall>.98){ set(1,1); dr(M,'wall'); }
    if(A.roof>.98){ set(1,1,lift); dr(M,'roof'); if(U.show.solar) dr(M,'solar'); }
    gl.enable(gl.BLEND); gl.depthMask(false);
    if(A.wall<=.98){ set(1,A.wall); dr(M,'wall'); }
    set(2,A.wall); dr(M,'glass');
    if(A.run>.02){ gl.disable(gl.DEPTH_TEST); set(3,A.run); dr(M,'run'); gl.enable(gl.DEPTH_TEST); }
    if(A.roof<=.98&&A.roof>.02){ gl.depthMask(true); set(1,A.roof,lift); dr(M,'roof'); if(U.show.solar) dr(M,'solar'); }
    gl.depthMask(true); labels(w,h); if(moving) request(); else last=0;
  }
  function project(p,w,h){ const m=vp,x=m[0]*p[0]+m[4]*p[1]+m[8]*p[2]+m[12],y=m[1]*p[0]+m[5]*p[1]+m[9]*p[2]+m[13],q=m[3]*p[0]+m[7]*p[1]+m[11]*p[2]+m[15]; return [(x/q*.5+.5)*w,(.5-y/q*.5)*h]; }
  function labels(w,h){
    const c=cv.parentNode.querySelector('.call'); if(c){ const s=project([40,14,8],w,h); c.style.transform=`translate(${s[0]}px,${s[1]}px)`; }
    /* tags sit on the model; if two would cover each other, the lower one moves down */
    const L=[...cv.parentNode.querySelectorAll('[data-spot]')].map(el=>{ const r=ROOMS.find(x=>x.id===el.dataset.spot), p=r?[(r.r[0]+r.r[2])/2,2.5,(r.r[1]+r.r[3])/2]:SPOT[el.dataset.spot], s=project(p,w,h), W=el.offsetWidth, Q=el.offsetHeight; return {el,W,Q,x:Math.max(4,Math.min(w-W-4,s[0]-W/2)),y:Math.max(4,Math.min(h-Q-4,s[1]-Q/2))}; }).sort((a,b)=>a.y-b.y);
    L.forEach((a,i)=>{ for(let n=0;n<8;n++){ const hit=L.slice(0,i).find(b=>a.x<b.x+b.W+4&&b.x<a.x+a.W+4&&a.y<b.y+b.Q+4&&b.y<a.y+a.Q+4); if(!hit) break; a.y=hit.y+hit.Q+5; } a.el.style.transform=`translate(${a.x}px,${a.y}px)`; });
  }
  let dn=null;
  cv.addEventListener('pointerdown',e=>{ dn={x:e.clientX,y:e.clientY,az:cam.az,el:cam.el,mv:false}; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove',e=>{ if(!dn) return; const dx=e.clientX-dn.x,dy=e.clientY-dn.y; if(Math.hypot(dx,dy)>5) dn.mv=true; if(dn.mv){ cam.az=dn.az-dx*.007; if(e.pointerType!=='touch') cam.el=Math.max(.2,Math.min(1.25,dn.el+dy*.005)); request(); } });
  cv.addEventListener('pointerup',()=>dn=null);
  cv.addEventListener('pointercancel',()=>dn=null);
  cv.addEventListener('keydown',e=>{ const d={ArrowLeft:[-.12,0],ArrowRight:[.12,0],ArrowUp:[0,.08],ArrowDown:[0,-.08]}[e.key]; if(!d) return; e.preventDefault(); cam.az+=d[0]; cam.el=Math.max(.2,Math.min(1.25,cam.el+d[1])); request(); });
  new ResizeObserver(request).observe(cv);
  return {request,cam,bounds(){ const P=[]; for(const x of [-1,69]) for(const z of [-1,31]) for(const y of [0,9]) P.push(project([x,y,z],cv.clientWidth,cv.clientHeight)); const X=P.map(p=>p[0]),Y=P.map(p=>p[1]); return [Math.min(...X),Math.min(...Y),Math.max(...X),Math.max(...Y)].map(Math.round); }};   // bounds: where the house sits on screen, for tests
})();
return GLV;
};
