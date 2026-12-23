// All lengths are in scene units. Projection and mesh generation are independent of the DOM.
const {sin,cos,sqrt,PI,exp}=Math, tau=PI*2;
export const labs=[
 ['Strings','Harmonic',1,9,3,'A fixed string has nodes at both ends. Increase n and count the stationary points.','y = A sin(nπx/L) cos(nωt)'],
 ['Quantum well','State',1,7,2,'An infinite well confines a particle. The bright curve shows probability density. Count the internal zeros.','L |ψ|² = 2 sin²(nπx/L)'],
 ['Black hole','Mass (solar)',1,30,10,'Change the mass of a non-rotating black hole. The ring marks the horizon. The surrounding disk is illustrative.','rₛ = 2GM/c²'],
 ['Wormhole','Throat radius',1,8,3,'Trace the two sheets through a minimum radius. This idealised spatial slice omits time and matter.','r = b cosh(z/b)'],
 ['Geometry','Twists',1,7,1,'Follow an edge of the twisted strip. Odd half-turns join both edges into one continuous boundary.','θ = k u / 2'],
 ['Chaos','Rayleigh ρ',10,45,28,'Two paths start 0.001 apart in x. Compare their separation with ρ at 15 and 28. Time is in model units.','ẋ = 10(y−x)   ẏ = x(ρ−z)−y   ż = xy−8z/3'],
 ['Core','Layers',1,6,4,'Rotate the shells and inspect the spiral. This is a visual control surface for JARVIS.','Hologram · visual model']
];
export const hues=['#64e7ff','#b6a0ff','#ffb676','#59f2cc','#ff91ce','#81acff','#72e9ff'];
export function lorenz(rho,start=1,steps=4000){
 let p=[start,1,1],out=[p];
 const f=([x,y,z])=>[10*(y-x),x*(rho-z)-y,x*y-8*z/3];
 const advance=(a,k)=>p.map((v,i)=>v+a[i]*k);
 for(let i=0;i<steps;i++){
  const a=f(p),b=f(advance(a,.005)),c=f(advance(b,.005)),d=f(advance(c,.01));
  p=p.map((v,j)=>v+.01*(a[j]+2*b[j]+2*c[j]+d[j])/6);out.push(p);
 }
 return out;
}
let cached,paths;
export function tracks(rho){
 if(cached!==rho){paths=[lorenz(rho),lorenz(rho,1.001)];cached=rho}
 return paths;
}
export function metric(id,n,t){
 if(id===5){let [a,b]=tracks(n),i=Math.floor(t*100)%4001;return 't = '+(i/100).toFixed(2)+'    Δ = '+Math.hypot(...a[i].map((v,j)=>v-b[i][j])).toPrecision(3)}
 return [(n-1)+' internal nodes','E / E₁ = '+n*n,(2.95325*n).toFixed(2)+' km horizon radius','Minimum radius  '+n,(n%2?'1 boundary component':'2 boundary components'),'',n+' shells'][id];
}
export function project(yaw,pitch,orthographic=false){
 let c=cos(yaw),s=sin(yaw),a=cos(pitch),b=sin(pitch);
 return (x,y,z)=>{let d=z*c-x*s,h=d*a+y*b,k=orthographic?1:4.7/(4.7-h);return [(x*c+z*s)*k,(y*a-d*b)*k,h]};
}
export function model(ctx,id,n,t,x,y,r,yaw,pitch,mini=false){
 const C=hues[id],P=project(yaw,pitch),N=mini?48:116;
 ctx.save();ctx.translate(x,y);ctx.globalCompositeOperation='lighter';
 function line(fn,color=C,alpha=.4,width=1,count=N){
  ctx.beginPath();ctx.strokeStyle=color;ctx.globalAlpha=alpha;ctx.lineWidth=width;
  for(let i=0;i<=count;i++){let [u,v]=P(...fn(i/count));ctx.lineTo(u*r,v*r)}ctx.stroke()
 }
 function dot(p,size,alpha=1,color=C){
  let [u,v]=P(...p);ctx.fillStyle=color;ctx.globalAlpha=alpha;ctx.fillRect(u*r,v*r,size,size)
 }
 function glow(radius,color,alpha){
  const g=ctx.createRadialGradient(0,0,0,0,0,r*radius);g.addColorStop(0,color);g.addColorStop(1,color+'00');
  ctx.fillStyle=g;ctx.globalAlpha=alpha;ctx.fillRect(-r*radius,-r*radius,2*r*radius,2*r*radius)
 }
 glow(1.4,C,.09);
 if(id===0||id===1){
  for(let i=-12;i<=12;i++){
   const a=i/12;
   line(u=>{let f=sin(n*PI*u);return [2.4*u-1.2,id===0?.63*f*cos(n*t*1.6+a*.75):.4-.88*f*f,a*.54]},i>0?C:'#739aff',i===0?.95:.25,i===0?2:1)
  }
  line(u=>[2.4*u-1.2,id===1?.4:0,0],'#ffffff',.45);
  for(let j=0;j<=n;j++)dot([2.4*j/n-1.2,id===1?.4:0,0],4)
 }else if(id===2){
  let h=.055+n*.013;
  for(let i=0;i<42;i++){
   let d=h+.05+1.07*(i/42)**1.55;
   line(u=>[d*cos(tau*u),.025*sin(6*tau*u+t+i*.32),d*sin(tau*u)],i<6?'#fff4cb':'#ff853e',.46-i*.009)
  }
  for(let i=0;i<700;i++){let a=i*9.34+t*(1+i%7*.25),d=h+.09+((i*37)%151)/142;dot([d*cos(a),.04*cos(3*a),d*sin(a)],1.4,.6)}
  ctx.globalCompositeOperation='source-over';ctx.globalAlpha=1;ctx.fillStyle='#03030b';ctx.beginPath();ctx.arc(0,0,r*h,0,tau);ctx.fill();ctx.strokeStyle='#fff2c4';ctx.lineWidth=2;ctx.shadowColor=C;ctx.shadowBlur=12;ctx.stroke()
 }else if(id===3){
  let b=n/10,L=Math.acosh(1.22/b);
  function surface(u,v){let d=b*Math.cosh(v);return [d*cos(u),b*v,d*sin(u)]}
  for(let i=-16;i<=16;i++)line(u=>surface(tau*u,L*i/16),i<0?C:'#608aff',.35);
  for(let i=0;i<36;i++)line(u=>surface(i*tau/36,(u*2-1)*L),C,.24,1,40)
 }else if(id===4){
  for(let j=-15;j<=15;j++)line(u=>{let v=j*.022,d=.84+v*cos(n*PI*u);return [d*cos(tau*u),v*sin(n*PI*u),d*sin(tau*u)]},j<0?C:'#9574ff',Math.abs(j)===15?.95:.33);
 }else if(id===5){
  tracks(n).forEach((path,k)=>{
   let end=Math.floor(t*100)%path.length;
   let point=i=>[path[i][0]/22,(26-path[i][2])/22,path[i][1]/26];
   let col=k?'#ff8bb2':C;
   line(u=>point(Math.floor(u*4000)),col,.18,1,mini?650:2400);
   let count=Math.min(820,end);
   line(u=>point(end-count+Math.floor(u*count)),col,.87,1.35,count||1);dot(point(end),5,1,col);
  })
 }else{
  for(let j=0;j<n;j++){
   let R=1-j*.135,S=project(t*(.13+j*.034)*(j%2?1:-1),.36*j,true),col=j%2?'#966bff':C;
   let sphere=(a,b)=>S(R*cos(a)*cos(b),R*sin(b),R*sin(a)*cos(b));
   for(let i=-6;i<=6;i++)line(u=>sphere(u*tau,i*.225),col,i===0?.58:.16);
   for(let i=0;i<12;i++)line(u=>sphere(i*tau/12,(u-.5)*PI),col,.17,1,38)
  }
  for(let i=0;i<3;i++)line(u=>[1.14*cos(u*tau),.24*sin(u*tau+i*2+t*.24),1.14*sin(u*tau)],i===1?'#b192ff':C,.75,1.3);
  line(u=>[.35*sin(10*PI*u+t)*sin(PI*u),.75*(u-.5),.35*cos(10*PI*u+t)*sin(PI*u)],'#ffffff',.8,1.4,160);
  for(let i=0;i<520;i++){let d=.7+.62*(i%41)/41,a=t*(.09+i%6*.12)+i*7,b=i*3.1;dot([d*cos(a)*cos(b),d*sin(b),d*sin(a)*cos(b)],i%9?1:2,.68)}
  glow(.56,'#415dff',.55);glow(.27,C,.93);glow(.13,'#ffffff',1)
 }
 ctx.restore();
}
export function backdrop(c,w,h){
 c.fillStyle='#040611';c.fillRect(0,0,w,h);
 for(let [x,y,color] of [[.36,.47,'#251060'],[.64,.5,'#064057']]){
  let g=c.createRadialGradient(w*x,h*y,0,w*x,h*y,h*.63);
  g.addColorStop(0,color+'99');g.addColorStop(1,color+'00');c.fillStyle=g;c.fillRect(0,0,w,h)
 }
 let seed=572;const random=()=>((seed=seed*16807%2147483647)/2147483647);
 for(let i=0;i<1600;i++){
  let d=random()**6*1.6+.35;c.fillStyle=i%5?'#b7dcff':'#bca3ff';c.globalAlpha=random()*.6;
  c.fillRect(w*random(),h*random(),d,d)
 }
 c.globalAlpha=1
}
export function atlas(c,w,h,t,v){
 const {yaw,pitch,scale,dx,dy,selected}=v;
 let narrow=w<680, W=Math.min(w*.35,h*.6)*scale,H=Math.min(h*.28,w*.54)*scale,
 X=w/2+dx,Y=h*.493+dy,size=Math.min(W,H)*.84,nodes=[];
 const point=a=>[X+W*cos(a),Y+H*sin(a)*cos(pitch),sin(a)*sin(pitch)];
 c.save();
 for(let i=0;i<3;i++){
  c.beginPath();c.ellipse(X,Y,W*(1+i*.04),H*cos(pitch)*(1+i*.04),0,0,tau);
  c.strokeStyle=i?'#669aaa20':'#659dcc66';c.setLineDash(i?[2,8]:[]);c.stroke()
 }
 c.setLineDash([]);
 for(let i=0;i<7;i++){
  let [x,y,z]=i===6?[X,Y,0]:point(i*PI/3+yaw-PI/2);
  let r=i===6?size*.392:size*(.235+.04*z);
  const node={x,y,r,id:i};nodes.push(node);
  model(c,i,labs[i][4],t,x,y,r,i===6?t*.09:.32+.24*sin(t*.22+i),i===2?.28:.5,true);
  if(i===selected){c.strokeStyle=hues[i];c.beginPath();c.arc(x,y,1.47*r,0,tau);c.stroke()}
  c.font=(narrow?'12':'14')+'px sans-serif';c.textAlign='center';c.fillStyle=i===selected?hues[i]:'#ebf1ff';
  c.fillText(i===6?'J A R V I S':labs[i][0],x,y+r*1.45+15)
 }
 c.restore();return nodes
}
