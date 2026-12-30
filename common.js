const $=i=>document.getElementById(i);
const rs=(v,d=0)=>(v<0?"−":"")+"₹"+Math.abs(v).toLocaleString("en-IN",{maximumFractionDigits:d,minimumFractionDigits:d});
const col=(v,t)=>`<span class="${v>0?"up":v<0?"down":""}">${v>0?"+":""}${t}</span>`,money=v=>col(v,rs(v,2));
const when=(t,o)=>new Date(t*1000).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",...o}),tm=t=>when(t,{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",hour12:false});
const esc=s=>String(s).replace(/[&<>"]/g,c=>`&#${c.charCodeAt(0)};`);
const table=(h,r,empty)=>r.length?`<table><tr>${h.map(x=>`<th class="${x[1]||""}">${x[0]}</th>`).join("")}</tr>${r.map(q=>`<tr>${q.map((c,i)=>`<td class="${h[i][1]||""}">${c}</td>`).join("")}</tr>`).join("")}</table>`:`<p class="mut">${empty}</p>`;
const key=n=>`<span class="key" style="background:var(--${n})"></span>`;
let LABELS={};
function chart(el,runs,step=5000){const W=Math.max(320,el.clientWidth-30),H=W>700?300:230,L=62,R=12,T=10,B=24,all=runs.flatMap(r=>r.curve),x0=all[0][0],x1=runs[0].curve.at(-1)[0],top=Math.ceil(Math.max(25000,...all.map(p=>p[1]))/step)*step;
const X=t=>L+(W-L-R)*(t-x0)/(x1-x0),Y=v=>T+(H-T-B)*(1-v/top);let g="";for(let v=0;v<=top;v+=top/5)g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--grid)"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${v>=1e5?"₹"+v/1e5+" lakh":"₹"+v/1000+"k"}</text>`;
const mo=t=>when(t,{month:"short",day:"numeric",year:"numeric"});
el.innerHTML=`<h2>${runs[0].title||runs[0].data+" candles"}</h2><div class="mut">${runs[0].span}</div><div class="mut" style="margin:6px 0">${runs.map(r=>key((r.name||r.config.name))+LABELS[(r.name||r.config.name)]).join(" &nbsp; ")}</div>
<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Account value over time; figures are in the table below">${g}<text x="${L}" y="${H-6}">${mo(x0)}</text><text x="${W-R}" y="${H-6}" text-anchor="end">${mo(x1)}</text>
${runs.map(r=>`<path d="M${r.curve.map(p=>X(p[0]).toFixed(1)+","+Y(p[1]).toFixed(1)).join("L")}" fill="none" stroke="var(--${(r.name||r.config.name)})" stroke-width="2" stroke-linejoin="round"/>`).join("")}<line class="c" y1="${T}" y2="${H-B}" stroke="var(--ink2)" visibility="hidden"/></svg><div class="mut tip">Hover or tap for values</div>`;
const svg=el.querySelector("svg"),c=el.querySelector(".c"),tip=el.querySelector(".tip");svg.onpointermove=e=>{const b=svg.getBoundingClientRect(),px=(e.clientX-b.left)*W/b.width,cv=runs[0].curve;let i=0;cv.forEach((p,j)=>{if(Math.abs(X(p[0])-px)<Math.abs(X(cv[i][0])-px))i=j});
c.setAttribute("x1",X(cv[i][0]));c.setAttribute("x2",X(cv[i][0]));c.setAttribute("visibility","visible");tip.innerHTML=mo(cv[i][0])+": "+runs.map(r=>key((r.name||r.config.name))+rs(r.curve[i][1])).join(" &nbsp; ")};svg.onpointerleave=()=>{c.setAttribute("visibility","hidden");tip.textContent="Hover or tap for values"}}
const updated=s=>s.updated?`. Updated ${tm(s.updated)} IST`:"";
// On the website the figures change every 10 minutes or so, so ask less often.
const every=ms=>/^(localhost|127\.0\.0\.1)$/.test(location.hostname)?ms:60000;
