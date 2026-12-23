import { TAU, deg, complement, cleanSequence, dnaMetrics, qubitProbabilities, blochVector } from './simulations.js';

const clamp=(n,a,b)=>Math.max(a,Math.min(b,n));

export function fitCanvas(canvas) {
  if(!canvas) return null;
  const bounds=canvas.getBoundingClientRect();
  if(bounds.width<=0 || bounds.height<=0) return null;
  const dpr=Math.min(window.devicePixelRatio || 1, 2);
  const width=Math.round(bounds.width*dpr), height=Math.round(bounds.height*dpr);
  if(canvas.width !== width || canvas.height !== height) { canvas.width=width; canvas.height=height; }
  const ctx=canvas.getContext('2d');
  ctx.setTransform(dpr,0,0,dpr,0,0);
  return { ctx, w:bounds.width, h:bounds.height };
}

function rounded(ctx,x,y,w,h,r=8) {
  ctx.beginPath(); ctx.roundRect(x,y,w,h,r);
}
function line(ctx,points,color,width=1,close=false) {
  if(points.length<2) return;
  ctx.beginPath();ctx.moveTo(points[0][0],points[0][1]);
  for(let i=1;i<points.length;i++) ctx.lineTo(points[i][0],points[i][1]);
  if(close)ctx.closePath();ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke();
}
function dot(ctx,x,y,r,color,glow=0) {
  ctx.save(); ctx.beginPath();ctx.arc(x,y,r,0,TAU);
  if(glow){ ctx.shadowColor=color; ctx.shadowBlur=glow; }
  ctx.fillStyle=color;ctx.fill();ctx.restore();
}
function text(ctx,s,x,y,color='#8b94ac',size=11,align='left',weight=500) {
  ctx.save();ctx.fillStyle=color;ctx.font=`${weight} ${size}px system-ui, -apple-system, sans-serif`;
  ctx.textAlign=align;ctx.fillText(s,x,y);ctx.restore();
}
function grid(ctx,w,h,spacing=40) {
  ctx.save();ctx.strokeStyle='rgba(129,148,187,.07)';ctx.lineWidth=1;
  for(let x=(w/2)%spacing;x<w;x+=spacing){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,h);ctx.stroke();}
  for(let y=(h/2)%spacing;y<h;y+=spacing){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(w,y);ctx.stroke();}
  ctx.restore();
}
function background(ctx,w,h,lab) {
  ctx.fillStyle='#0c121e';ctx.fillRect(0,0,w,h);
  const center=ctx.createRadialGradient(w*.50,h*.46,12,w*.50,h*.46,w*.75);
  const color=lab==='physics'?'82,70,169':lab==='dna'?'23,132,124':lab==='astronomy'?'130,83,65':'58,97,154';
  center.addColorStop(0,`rgba(${color},.115)`);center.addColorStop(1,`rgba(${color},0)`);
  ctx.fillStyle=center;ctx.fillRect(0,0,w,h);
  if(lab==='astronomy') {
    for(let i=0;i<120;i++) {
      const x=((i*83.23+17)%107)/107*w,y=((i*43.13+5)%101)/101*h;
      dot(ctx,x,y,i%13===0?1.15:.55,i%17===0?'#bcc7dd':'rgba(164,183,216,.32)');
    }
  }else grid(ctx,w,h,46);
  const glow=ctx.createLinearGradient(0,0,w,h);
  glow.addColorStop(0,'rgba(164,175,205,.075)');glow.addColorStop(.5,'rgba(164,175,205,0)');
  glow.addColorStop(1,'rgba(164,175,205,.035)');ctx.fillStyle=glow;ctx.fillRect(0,0,w,h);
}

export function drawPhysics(view,params,state) {
  if(!view)return;
  const {ctx,w,h}=view;background(ctx,w,h,'physics');
  if(!state)return;
  const [a,b]=state.y;
  const origin=[w*.5,h*.49];
  const scale=Math.min(w*.40,h*.40)/(params.length1+params.length2);
  const first=[origin[0]+Math.sin(a)*params.length1*scale,origin[1]+Math.cos(a)*params.length1*scale];
  const second=[first[0]+Math.sin(b)*params.length2*scale,first[1]+Math.cos(b)*params.length2*scale];
  ctx.save();ctx.strokeStyle='rgba(165,177,210,.14)';ctx.lineWidth=1;ctx.setLineDash([4,6]);
  ctx.beginPath();ctx.moveTo(origin[0],14);ctx.lineTo(origin[0],h-14);ctx.stroke();ctx.setLineDash([]);ctx.restore();
  // Data trail in physical world coordinates, mapped into view.
  if(state.trail.length>2) {
    ctx.save();ctx.lineJoin='round';ctx.lineCap='round';
    for(let k=1;k<state.trail.length;k++) {
      const p0=state.trail[k-1],p1=state.trail[k];
      const alpha=(k/state.trail.length)**2*.62;
      line(ctx,[[origin[0]+p0[0]*scale,origin[1]+p0[1]*scale],
        [origin[0]+p1[0]*scale,origin[1]+p1[1]*scale]],`rgba(176,149,255,${alpha})`,1.5);
    }
    ctx.restore();
  }
  const arm=ctx.createLinearGradient(...origin,...second);
  arm.addColorStop(0,'#d5cee7');arm.addColorStop(1,'#877de9');
  line(ctx,[origin,first,second],'rgba(171,155,243,.20)',11);
  line(ctx,[origin,first,second],arm,3.2);
  dot(ctx,origin[0],origin[1],5,'#e8e7fc',10);
  dot(ctx,first[0],first[1],10,'#9898e8',16);
  const blob=ctx.createRadialGradient(second[0]-4,second[1]-5,1,second[0],second[1],17);
  blob.addColorStop(0,'#e3d9ff');blob.addColorStop(.47,'#ab98ff');blob.addColorStop(1,'#806bf1');
  dot(ctx,second[0],second[1],14,blob,23);
  ctx.save();ctx.strokeStyle='rgba(183,165,255,.35)';ctx.lineWidth=1;
  ctx.beginPath();ctx.arc(origin[0],origin[1],40,Math.PI/2-a,Math.PI/2);ctx.stroke();ctx.restore();
  text(ctx,'PIVOT',origin[0]+12,origin[1]-12,'#8895ad',9);
  text(ctx,'M₁',first[0]+17,first[1]-8,'#b9b0ec',11);
  text(ctx,'M₂',second[0]+21,second[1]-13,'#d3c8ff',11);
  drawAxis(ctx,w,h,'x (m)','y (m)');
}

function drawAxis(ctx,w,h,xLabel='X',yLabel='Y'){
  const x=24,y=h-22;
  line(ctx,[[x,y],[x+34,y]],'rgba(158,181,210,.65)',1.5);
  line(ctx,[[x,y],[x,y-34]],'rgba(158,181,210,.65)',1.5);
  text(ctx,xLabel,x+42,y+3,'#7f8da8',10);
  text(ctx,yLabel,x-5,y-41,'#7f8da8',10);
}

function project3(v, camera, cx,cy,scale) {
  const yaw=camera.yaw,pitch=camera.pitch;
  const xx=v[0]*Math.cos(yaw)-v[1]*Math.sin(yaw);
  const yy=v[0]*Math.sin(yaw)+v[1]*Math.cos(yaw);
  const depth=yy*Math.cos(pitch)-v[2]*Math.sin(pitch);
  const vertical= v[2]*Math.cos(pitch)+yy*Math.sin(pitch);
  const persp=clamp(8/(8+depth*.13),.68,1.5);
  return { x:cx+xx*scale*persp, y:cy-vertical*scale*persp, depth, scale:persp };
}
function segment(ctx,a,b,color,width=2,glow=0) {
  ctx.save();if(glow){ctx.shadowBlur=glow;ctx.shadowColor=color;}
  line(ctx,[[a.x,a.y],[b.x,b.y]],color,width);
  ctx.restore();
}

export function drawDNA(view,params,time,camera) {
  if(!view)return;
  const {ctx,w,h}=view;background(ctx,w,h,'dna');
  const seq=cleanSequence(params.sequence);
  if(seq.length<2) {text(ctx,'Enter at least two valid A, T, G or C bases.',w/2,h/2,'#bec7d9',14,'center');return;}
  const n=seq.length, radius=1.52, pitch=params.pitch;
  const rise=.34*params.rise/3.4;
  const scale=Math.min(h*.78/(n*rise+1), w*.29/(radius*2))*camera.zoom;
  const cx=w*.48,cy=h*.51;
  const cam={...camera,yaw:camera.y+time*params.spin};
  const cols={A:'#68d5ca',T:'#e9bd77',G:'#b69cff',C:'#f49eaf'};
  let parts=[];
  for(let i=0;i<n;i++) {
    const t=i*TAU/pitch, z=(i-(n-1)/2)*rise;
    const ap=[radius*Math.cos(t),radius*Math.sin(t),z];
    const bp=[-ap[0],-ap[1],z];
    const a=project3(ap,cam,cx,cy,scale),b=project3(bp,cam,cx,cy,scale);
    parts.push({kind:'pair',a,b,base:seq[i],i,depth:(a.depth+b.depth)/2});
    if(i>0) {
      const prev=(i-1)*TAU/pitch,z0=(i-1-(n-1)/2)*rise;
      const p1=project3([radius*Math.cos(prev),radius*Math.sin(prev),z0],cam,cx,cy,scale);
      const p2=project3([-radius*Math.cos(prev),-radius*Math.sin(prev),z0],cam,cx,cy,scale);
      parts.push({kind:'strand',a:p1,b:a,which:0,depth:(p1.depth+a.depth)/2});
      parts.push({kind:'strand',a:p2,b:b,which:1,depth:(p2.depth+b.depth)/2});
    }
  }
  parts.sort((a,b)=>b.depth-a.depth);
  for(const part of parts) {
    const {a,b}=part;
    if(part.kind==='strand') {
      segment(ctx,a,b,part.which===0?'rgba(73,205,186,.86)':'rgba(162,134,236,.84)',5.2,4);
    } else {
      const mid={x:(a.x+b.x)/2,y:(a.y+b.y)/2};
      const ca=cols[part.base],cb=cols[complement(part.base)];
      segment(ctx,a,mid,ca,4.4,2);segment(ctx,mid,b,cb,4.4,2);
      dot(ctx,a.x,a.y,4.8*clamp(a.scale,.8,1.4),ca,7);
      dot(ctx,b.x,b.y,4.8*clamp(b.scale,.8,1.4),cb,7);
      dot(ctx,mid.x,mid.y,1.8,'#d3e0e8');
    }
  }
  text(ctx,'5′',w*.48-27,h*.095,'#8ee0d4',12);
  text(ctx,'3′',w*.48+17,h*.90,'#d0b6ff',12);
  drawAxis(ctx,w,h,'X','Z');
  ctx.save();rounded(ctx,w-171,18,154,74,10);ctx.fillStyle='rgba(14,24,38,.77)';ctx.fill();ctx.strokeStyle='rgba(108,131,169,.18)';ctx.stroke();ctx.restore();
  text(ctx,'BASE PAIRING',w-154,41,'#93a4b7',9);
  text(ctx,'A — T',w-154,63,cols.A,12);
  text(ctx,'G — C',w-91,63,cols.G,12);
}

function drawOrbit(ctx,cam,cx,cy,scale,r,color='rgba(166,183,210,.13)') {
  const points=[];for(let i=0;i<=120;i++) {const t=i/120*TAU;
    const p=project3([r*Math.cos(t),r*Math.sin(t),0],cam,cx,cy,scale);points.push([p.x,p.y]); }
  line(ctx,points,color,.9);
}

export function drawAstronomy(view,state,camera) {
  if(!view)return;
  const {ctx,w,h}=view;background(ctx,w,h,'astronomy');
  if(!state)return;
  const cx=w*.50,cy=h*.52,scale=Math.min(w*.235,h*.36)/1.54*camera.zoom;
  for(const r of [.387,.723,1,1.524]) drawOrbit(ctx,camera,cx,cy,scale,r);
  const sun=state.bodies[0];
  for(const body of state.bodies) {
    if(body.trail.length>1) {
      const pts=body.trail.map(p=>project3(p,camera,cx,cy,scale)).map(p=>[p.x,p.y]);
      line(ctx,pts,body.name==='Sun'?'rgba(255,207,128,.19)':colorAlpha(body.color,.65),body.name==='Sun'?.7:1.2);
    }
  }
  const sorted=state.bodies.map(b=>({...b, projected:project3(b.pos,camera,cx,cy,scale)})).sort((a,b)=>b.projected.depth-a.projected.depth);
  for(const b of sorted) {
    const p=b.projected;
    if(b.name==='Sun') {
      const glow=ctx.createRadialGradient(p.x,p.y,3,p.x,p.y,58);
      glow.addColorStop(0,'rgba(255,223,154,.42)');glow.addColorStop(.25,'rgba(255,176,79,.21)');glow.addColorStop(1,'rgba(255,153,77,0)');
      dot(ctx,p.x,p.y,58,glow);
      const disk=ctx.createRadialGradient(p.x-5,p.y-6,2,p.x,p.y,18);
      disk.addColorStop(0,'#fff6c2');disk.addColorStop(.6,'#ffc671');disk.addColorStop(1,'#ef974e');
      dot(ctx,p.x,p.y,17,disk,19);
    } else {
      dot(ctx,p.x,p.y,b.size,b.color,b.size*2);
      dot(ctx,p.x-1,p.y-1,Math.max(1,b.size*.36),'rgba(255,255,255,.52)');
    }
    text(ctx,b.name.toUpperCase(),p.x+(b.name==='Sun'?22:10),p.y-(b.name==='Sun'?20:9),b.name==='Sun'?'#ffcd8b':'#9eacc1',9);
  }
  drawAxis(ctx,w,h,'X / AU','Y / AU');
}

function colorAlpha(hex,alpha) {
  const r=parseInt(hex.slice(1,3),16),g=parseInt(hex.slice(3,5),16),b=parseInt(hex.slice(5,7),16);
  return `rgba(${r},${g},${b},${alpha})`;
}

export function drawQuantum(view,state,camera,time) {
  if(!view)return;
  const {ctx,w,h}=view;background(ctx,w,h,'quantum');
  if(!state)return;
  const cx=w*.49,cy=h*.52,R=Math.min(h*.34,w*.25)*camera.zoom;
  const proj=v=>project3(v,camera,cx,cy,R);
  const sphere=ctx.createRadialGradient(cx-R*.33,cy-R*.4,R*.05,cx,cy,R*1.12);
  sphere.addColorStop(0,'rgba(91,134,208,.15)');sphere.addColorStop(.6,'rgba(65,102,167,.10)');sphere.addColorStop(1,'rgba(41,75,129,.025)');
  dot(ctx,cx,cy,R,sphere);
  for(let lat=-3;lat<=3;lat++) {
    if(lat===-3||lat===3)continue;
    const z=lat/3;
    const ring=[];for(let j=0;j<=90;j++) {const a=j/90*TAU,p=proj([Math.sqrt(1-z*z)*Math.cos(a),Math.sqrt(1-z*z)*Math.sin(a),z]);ring.push([p.x,p.y]);}
    line(ctx,ring,'rgba(121,169,230,.20)',.85);
  }
  for(let lon=0;lon<8;lon++) {
    const a=lon/8*TAU,arc=[];
    for(let j=0;j<=96;j++) {const b=j/96*TAU,p=proj([Math.sin(b)*Math.cos(a),Math.sin(b)*Math.sin(a),Math.cos(b)]);arc.push([p.x,p.y]);}
    line(ctx,arc,'rgba(123,158,208,.14)',.85);
  }
  const rim=ctx.createRadialGradient(cx,cy,R*.95,cx,cy,R*1.1);
  rim.addColorStop(0,'rgba(79,144,233,0)');rim.addColorStop(.7,'rgba(111,170,255,.06)');rim.addColorStop(1,'rgba(111,170,255,0)');dot(ctx,cx,cy,R*1.1,rim);
  // Cartesian Bloch axes.
  for(const [v,label,color] of [ [[1.20,0,0],'X','#e99fad'], [[0,1.20,0],'Y','#7ad7c4'], [[0,0,1.20],'Z','#9faefb'] ]) {
    const plus=proj(v), minus=proj(v.map(x=>-x));
    segment(ctx,minus,plus,colorAlpha(color,.5),1.2);
    text(ctx,label,plus.x+(plus.x>cx?8:-8),plus.y+(plus.y>cy?14:-7),color,11,'center');
  }
  const vec=blochVector(state);
  const tip=proj(vec);
  segment(ctx,{x:cx,y:cy},tip,'rgba(141,189,255,.28)',11,15);
  segment(ctx,{x:cx,y:cy},tip,'#9bcdff',3.6,7);
  dot(ctx,tip.x,tip.y,7,'#a8d8ff',21);
  dot(ctx,cx,cy,4,'#d5ecff',7);
  text(ctx,'|ψ⟩',tip.x+13,tip.y-12,'#c9e7ff',14);
  const top=proj([0,0,1]),bottom=proj([0,0,-1]);
  text(ctx,'|0⟩',top.x+14,top.y-11,'#b4c8f5',11);
  text(ctx,'|1⟩',bottom.x+14,bottom.y+17,'#b4c8f5',11);
  // Small state-chip in canvas.
  const probs=qubitProbabilities(state);
  ctx.save();rounded(ctx,w-145,20,126,57,9);ctx.fillStyle='rgba(14,23,40,.75)';ctx.fill();ctx.strokeStyle='rgba(127,165,222,.15)';ctx.stroke();ctx.restore();
  text(ctx,'BORN PROBABILITIES',w-133,40,'#90a4c3',9);
  text(ctx,`0  ${(probs.zero*100).toFixed(1)}%`,w-133,61,'#a5d5ff',12);
  text(ctx,`1  ${(probs.one*100).toFixed(1)}%`,w-66,61,'#d8b4ff',12);
}

function chartBase(ctx,w,h) {
  ctx.clearRect(0,0,w,h);ctx.fillStyle='rgba(0,0,0,0)';ctx.fillRect(0,0,w,h);
}
function chartAxes(ctx,w,h,l=42,r=20,t=19,b=28) {
  ctx.save();ctx.strokeStyle='rgba(138,158,190,.11)';ctx.lineWidth=1;
  for(let i=0;i<4;i++) {const y=t+(h-t-b)*i/3;ctx.beginPath();ctx.moveTo(l,y);ctx.lineTo(w-r,y);ctx.stroke();}
  ctx.restore();return {x:l,y:t,w:w-l-r,h:h-t-b};
}
function lineChart(ctx,w,h,samples,series,timeUnit) {
  const box=chartAxes(ctx,w,h);
  if(samples.length<2){text(ctx,'Run the simulation to collect time-series data',w/2,h*.53,'#7f8ca6',12,'center');return;}
  const minT=samples[0].t, maxT=samples[samples.length-1].t;
  let minV=Infinity,maxV=-Infinity;
  for(const row of samples) for(const s of series) {minV=Math.min(minV,row[s.key]);maxV=Math.max(maxV,row[s.key]);}
  if(maxV-minV<.0001){maxV+=1;minV-=1;}
  const pad=(maxV-minV)*.09;minV-=pad;maxV+=pad;
  const sx=t=>box.x+(t-minT)/(maxT-minT||1)*box.w;
  const sy=v=>box.y+box.h-(v-minV)/(maxV-minV)*box.h;
  text(ctx,maxV.toFixed(1),box.x-10,box.y+2,'#74849c',9,'right');
  text(ctx,minV.toFixed(1),box.x-10,box.y+box.h+4,'#74849c',9,'right');
  text(ctx,`${minT.toFixed(1)} ${timeUnit}`,box.x,h-8,'#74849c',9);
  text(ctx,`${maxT.toFixed(1)} ${timeUnit}`,box.x+box.w,h-8,'#74849c',9,'right');
  for(const s of series) {
    const pts=samples.map(row=>[sx(row.t),sy(row[s.key])]);
    line(ctx,pts,s.color,2);
    const p=pts[pts.length-1];dot(ctx,p[0],p[1],3,s.color,7);
  }
}
function barChart(ctx,w,h,entries,maxValue) {
  const box=chartAxes(ctx,w,h,30,15,20,29);
  const max=Math.max(maxValue||0, ...entries.map(e=>e.value),1);
  const gap=Math.min(39,box.w/(entries.length*4));
  const barWidth=(box.w-gap*(entries.length+1))/entries.length;
  entries.forEach((e,i)=>{
    const x=box.x+gap+(barWidth+gap)*i,height=box.h*(e.value/max);
    ctx.save();rounded(ctx,x,box.y+box.h-height,barWidth,Math.max(height,2),4);ctx.fillStyle=e.color;ctx.fill();ctx.restore();
    text(ctx,e.label,x+barWidth/2,h-8,'#9aa9c0',11,'center');
    text(ctx,String(e.labelValue ?? Number(e.value.toFixed(2))),x+barWidth/2,box.y+box.h-height-8,'#c6d3e6',10,'center');
  });
}
export function drawChart(view,lab,params,state) {
  if(!view)return;
  const {ctx,w,h}=view;chartBase(ctx,w,h);
  if(lab==='physics') {
    lineChart(ctx,w,h,state?.samples||[],[
      {key:'a',color:'#b5a5ff'},{key:'b',color:'#50d6c7'}],'s');
  } else if(lab==='astronomy') {
    lineChart(ctx,w,h,state?.samples||[],[
      {key:'earth',color:'#86c7ff'},{key:'mars',color:'#f3a186'}],'d');
  } else if(lab==='dna') {
    const stats=dnaMetrics(params);
    barChart(ctx,w,h,[{label:'A',value:stats.A,color:'#63d3c4'},
      {label:'T',value:stats.T,color:'#edc181'},
      {label:'G',value:stats.G,color:'#b5a2ff'},
      {label:'C',value:stats.C,color:'#f0a0ae'}]);
  } else if(lab==='quantum') {
    const probs=qubitProbabilities(state);
    if(state.counts) {
      barChart(ctx,w,h,[{label:'|0⟩',value:state.counts.zero/state.counts.shots,color:'#8ecbff',labelValue:`${state.counts.zero} shots`},
        {label:'|1⟩',value:state.counts.one/state.counts.shots,color:'#bdabff',labelValue:`${state.counts.one} shots`}],1);
    } else {
      barChart(ctx,w,h,[{label:'P(0)',value:probs.zero,color:'#8ecbff',labelValue:`${(probs.zero*100).toFixed(1)}%`},
        {label:'P(1)',value:probs.one,color:'#bdabff',labelValue:`${(probs.one*100).toFixed(1)}%`}],1);
    }
  }
}
