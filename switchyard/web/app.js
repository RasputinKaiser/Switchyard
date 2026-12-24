"use strict";
const $=id=>document.getElementById(id), arms=["left","right","hold"];
const ink={left:"#70d3b6",right:"#ffac90",hold:"#ffdf7f"},
 rails={left:"#10654f",right:"#9b351e",hold:"#775000"}, dash={left:"",right:"7 5",hold:"2 5"};
let current, timepoints=[], index=0, timer=null, page=0, selected=null, imported=false;
let timeMap=null, mediaUrl=null, bounds=null;
const mono=/^[0-9a-f]{64}$/, maxBytes=22*1024*1024;
const whole=n=>Number.isSafeInteger(n)&&n>=0, finite=n=>typeof n==="number"&&Number.isFinite(n);
function el(name,text,cl){const x=document.createElement(name); if(text!==undefined)x.textContent=text; if(cl)x.className=cl; return x;}
function svg(name,attrs,label){const x=document.createElementNS("http://www.w3.org/2000/svg",name); for(const [k,v] of Object.entries(attrs))x.setAttribute(k,String(v)); if(label)x.textContent=label; return x;}
function cap(s){return s[0].toUpperCase()+s.slice(1);}
function exactId(x){return typeof x==="string"&&mono.test(x);}
function verifyStructure(d){
 if(!d||d.schema!=="switchyard.bundle/v1"||d.replay?.schema!=="switchyard.audit/v1")throw Error("Choose a report bundle exported by the Switchyard CLI.");
 const r=d.replay;
 if(typeof r.scenario!=="string"||!exactId(r.source)||!exactId(r.initial_state)||!whole(r.branch_tick)||
 !["synthetic","simulator-scripted","simulator-policy"].includes(r.evidence)||!Array.isArray(r.scores)||r.scores.length>50||
 !Array.isArray(r.successful_branches)||!whole(r.prefix_frames))throw Error("The replay bundle is incomplete.");
 for(const arm of arms){
   const t=r.traces?.[arm];
   if(!t||!whole(t.post_contacts)||typeof t.completed!=="boolean"||!Array.isArray(t.frames)||t.frames.length<3||t.frames.length>10000)throw Error("An arm trace is missing.");
   let last=-1;
   for(const f of t.frames){
    if(!whole(f.tick)||f.tick<=last||!finite(f.x)||!finite(f.z)||Math.abs(f.x)>1e6||Math.abs(f.z)>1e6||
       !whole(f.contacts)||typeof f.action!=="string"||!exactId(f.view))throw Error("The replay trace contains invalid fields.");
    last=f.tick;
   }
 }
 for(const s of r.scores)if(typeof s.name!=="string"||!whole(s.baseline)||!whole(s.candidate)||!whole(s.total)||
   !s.total||s.baseline>s.total||s.candidate>s.total||!exactId(s.split)||!exactId(s.baseline_checkpoint)||!exactId(s.candidate_checkpoint))
   throw Error("The score ledger contains invalid fields.");
 if(d.atlas!==null){
  const a=d.atlas;
  if(a?.schema!=="switchyard.atlas/v1"||!exactId(a.baseline_checkpoint)||!exactId(a.candidate_checkpoint)||
     !Array.isArray(a.tensors)||a.tensors.length>100000)throw Error("The checkpoint table is invalid.");
  for(const t of a.tensors)if(typeof t.name!=="string"||typeof t.status!=="string")throw Error("A tensor row is invalid.");
 }
 return d;
}
function stop(){if(timer!==null)clearInterval(timer);timer=null;$("play").textContent="Play";$("play").setAttribute("aria-pressed","false");}
function alertStatus(message){$("app-status").hidden=!message;$("app-status").textContent=message||"";}
function metric(a,b){const m=el("div",undefined,"metric");m.append(el("span",a),el("strong",b));return m;}
function load(d){
 current=verifyStructure(d); timeMap=null; if(mediaUrl){URL.revokeObjectURL(mediaUrl);mediaUrl=null;$("evidence-video").removeAttribute("src");$("evidence-video").hidden=true;} stop(); index=0;page=0;selected=null;
 const r=d.replay;
 timepoints=[...new Set(arms.flatMap(a=>r.traces[a].frames.map(f=>f.tick)))].sort((a,b)=>a-b);
 if(r.evidence==="synthetic"&&!imported)index=timepoints.length-1;
 bounds={minx:Infinity,maxx:-Infinity,minz:Infinity,maxz:-Infinity};
 for(const arm of arms)for(const {x,z} of r.traces[arm].frames){
  bounds.minx=Math.min(bounds.minx,x);bounds.maxx=Math.max(bounds.maxx,x);
  bounds.minz=Math.min(bounds.minz,z);bounds.maxz=Math.max(bounds.maxz,z);
 }
 $("scenario").textContent=r.scenario;
 $("evidence-tag").textContent=r.evidence==="synthetic"?"SYNTHETIC DEMO":r.evidence==="simulator-scripted"?"SCRIPTED SIMULATION":"POLICY SIMULATION";
 $("scrub").max=String(timepoints.length-1);$("scrub").value="0";
 $("summary").replaceChildren(metric("Replay arms","3 / 3"),metric("Shared start frames",r.prefix_frames),metric("Reached goal without new contact",r.successful_branches.length+" / 2"),metric("Compared tensors",d.atlas?.tensors.length??"Not loaded"));
 $("filter").value="";$("only-changed").checked=false;$("sort").value="delta";
 renderSignalPlate();renderMotion();renderAtlas();renderWeightDistribution(d.atlas);renderScoring();renderProvenance();renderOutlook();
}
function lastAt(trace,tick){
 let lo=0,hi=trace.length;
 while(lo<hi){const mid=(lo+hi)>>>1;if(trace[mid].tick<=tick)lo=mid+1;else hi=mid;}
 return Math.max(0,lo-1);
}
function renderMotion(){
 const r=current.replay, now=timepoints[index], group=$("drawing");
 const chart=$("route"), compact=chart.clientWidth>0&&chart.clientWidth<490;
 const width=compact?420:760;
 chart.setAttribute("viewBox","0 0 "+width+" 340");
 $("plot-bg").setAttribute("width",String(width-20));
 syncVideo(now);
 $("scrub").value=String(index);$("scrub").setAttribute("aria-valuetext","Tick "+now);
 $("tick-label").textContent="T+"+String(now).padStart(2,"0");
 $("prev").disabled=index===0; $("next").disabled=index===timepoints.length-1;
 const visible=new Set([...document.querySelectorAll("input[data-arm]:checked")].map(x=>x.dataset.arm));
 const {minx,maxx,minz,maxz}=bounds;
 const scale=Math.min((width-130)/Math.max(1,maxx-minx),220/Math.max(1,maxz-minz));
 const pt=f=>[width/2+(f.x-(minx+maxx)/2)*scale,166+(f.z-(minz+maxz)/2)*scale];
 const path=seq=>seq.map((f,i)=>(i?"L":"M")+pt(f).map(x=>x.toFixed(2)).join(",")).join(" ");
 group.replaceChildren();
 const markers=[];
 const start=r.traces.left.frames[0], fork=r.traces.left.frames.find(x=>x.tick===r.branch_tick);
 for(const [f,label] of [[start,"START"],[fork,"SHARED FORK"]]){
   if(!f)continue;const [x,y]=pt(f);
   markers.push(svg("circle",{cx:x,cy:y,r:13,fill:"none",stroke:"#edf3eb","stroke-opacity":.4}),
    svg("text",{x:x+18,y:y+(label==="START"?14:-10),fill:"#d6e1e4","font-size":compact?14:11,
       "font-family":"monospace",stroke:"#10202a","stroke-width":3,"paint-order":"stroke"},label));
 }
 for(const arm of ["hold","right","left"]){
   if(!visible.has(arm))continue;
   const frames=r.traces[arm].frames, at=lastAt(frames,now), active=frames[at],[x,y]=pt(active);
   group.append(svg("path",{d:path(frames),fill:"none",stroke:ink[arm],"stroke-width":2,
      "stroke-opacity":.25,"stroke-dasharray":dash[arm]}),
     svg("path",{d:path(frames.slice(0,at+1)),fill:"none",stroke:ink[arm],"stroke-width":4,
      "stroke-linecap":"round","stroke-linejoin":"round","stroke-dasharray":dash[arm]}),
     svg("circle",{cx:x,cy:y,r:7,fill:ink[arm],stroke:"#0b1219","stroke-width":2}));
 }
 group.append(...markers);
 group.append(svg("text",{x:24,y:305,fill:"#9db3c0","font-size":10,"font-family":"monospace"},"XZ  /  POSITION IN METERS"));
 const railLong=534/Math.max(.01,maxz-minz), railWide=64/Math.max(.01,maxx-minx);
 for(const arm of arms){
  const plot=$("trace-"+arm), trace=r.traces[arm].frames, at=lastAt(trace,now), c=rails[arm];
  // Fixed axis scales shared across all tracks; horizontal and lateral axes use different scales.
  const pathPoint=f=>[340-(f.z-(minz+maxz)/2)*railLong,60+(f.x-(minx+maxx)/2)*railWide];
  const filmPath=seq=>seq.map((f,i)=>(i?"L":"M")+pathPoint(f).map(x=>x.toFixed(2)).join(",")).join(" ");
  const [x,y]=pathPoint(trace[at]), [sx,sy]=pathPoint(trace[0]);
  const [fx,fy]=pathPoint(fork||trace[0]);
  const result=r.traces[arm];
  $("trace-"+arm+"-note").textContent=arm==="hold"?"Control":result.completed?(result.post_contacts?"Contact":"Goal reached"):"No goal";
  const lines=[28,60,92].map(n=>"M16 "+n+"H664").join(" ");
  plot.replaceChildren(
   svg("path",{d:lines,stroke:"#6e6457","stroke-opacity":.25,fill:"none"}),
   svg("path",{d:"M"+sx+" 10V110",stroke:"#827364","stroke-opacity":.5,fill:"none"}),
   svg("path",{d:"M"+fx+" 10V110",stroke:"#827364","stroke-opacity":.56,fill:"none","stroke-dasharray":"3 5"}),
   svg("circle",{cx:sx,cy:sy,r:5,stroke:c,fill:"#fffcf0","stroke-width":2}),
   ...(visible.has(arm)?[
     svg("path",{d:filmPath(trace),fill:"none",stroke:c,"stroke-opacity":.35,"stroke-width":4,"stroke-dasharray":"3 6","vector-effect":"non-scaling-stroke"}),
     svg("path",{d:filmPath(trace.slice(0,at+1)),fill:"none",stroke:c,"stroke-width":3.5,"stroke-linecap":"round","stroke-linejoin":"round","stroke-dasharray":dash[arm],"vector-effect":"non-scaling-stroke"}),
     svg("circle",{cx:x,cy:y,r:10,fill:"#fff8e7",stroke:c,"stroke-width":4}),
     svg("circle",{cx:x,cy:y,r:3,fill:c})
   ]:[
     svg("text",{x:16,y:25,fill:c,"font-family":"monospace","font-size":17}, "PATH HIDDEN")
   ])
  );
 }
 const cards=[], descriptions=[];
 for(const arm of arms){
   const v=r.traces[arm], f=v.frames[lastAt(v.frames,now)];
   const card=el("div",undefined,"arm");card.style.setProperty("--accent",ink[arm]);
   const top=el("div",undefined,"arm-title");
   const state=arm==="hold"?"Stayed put":v.completed&&v.post_contacts===0?"Goal reached":v.completed?"Reached goal with contact":"Did not reach goal";
   top.append(el("strong",cap(arm)),el("small",state));
   card.append(top,el("p",v.post_contacts===0?"No new contact after the split":v.post_contacts+" contact ticks after the split"),el("p","At T+"+f.tick+": "+f.action+" · "+f.x.toFixed(2)+", "+f.z.toFixed(2)+" m"));
   cards.push(card);descriptions.push(el("li",cap(arm)+": last archived tick "+f.tick+", "+f.action+", observation "+f.view.slice(0,14)+"…"));
 }
 $("arms").replaceChildren(...cards);
 const list=el("ul");list.append(...descriptions);$("frame-data").replaceChildren(list);
}
function pretty(x){return finite(x)?x.toLocaleString("en-US",{maximumSignificantDigits:4}):"—";}
function renderWeightDistribution(a){
 const container=$("weight-distribution");
 container.hidden=!a;
 if(!a)return;
 const bins=[{label:"No change",n:0},{label:"<1%",n:0},{label:"1–5%",n:0},{label:"5–20%",n:0},{label:"20% +",n:0}];
 let excluded=0;
 for(const t of a.tensors){
  const n=t.relative_l2;
  if(!finite(n)||n<0){excluded++;continue;}
  bins[n===0?0:n<.01?1:n<.05?2:n<.2?3:4].n++;
 }
 const max=Math.max(1,...bins.map(b=>b.n)),g=$("weight-chart"),base=107;
 g.replaceChildren(svg("path",{d:"M19 107H581",stroke:"#80958a","stroke-width":1}));
 bins.forEach((v,i)=>{
  const x=65+i*117, h=78*v.n/max;
  if(h)g.append(svg("rect",{x:x-26,y:base-h,width:52,height:h,rx:3,fill:i===0?"#829b91":"#286454"}));
  g.append(svg("text",{x,y:base-h-6,"text-anchor":"middle","font-size":13,fill:"#1d3d35","font-family":"system-ui"},String(v.n)),
   svg("text",{x,y:130,"text-anchor":"middle","font-size":14,fill:"#1d3d35","font-family":"system-ui"},v.label));
 });
 const summary=bins.map(v=>v.label+": "+v.n).join("; ");
 g.setAttribute("aria-label","Distribution of relative change. "+summary);
 $("weight-distribution-caption").textContent=(a.tensors.length-excluded)+" comparable tensors. "+excluded+" excluded. Movement does not imply better behavior.";
}

function renderAtlas(){
 const a=current.atlas, q=$("filter").value.trim().toLowerCase(), order=$("sort").value, changed=$("only-changed").checked;
 const rows=(a?.tensors??[]).filter(t=>t.name.toLowerCase().includes(q)&&(!changed||t.status==="changed"));
 rows.sort((x,y)=>order==="name"?x.name.localeCompare(y.name):order==="cosine"?
     ((finite(x.cosine)?x.cosine:2)-(finite(y.cosine)?y.cosine:2)||x.name.localeCompare(y.name)):
     ((finite(y.relative_l2)?y.relative_l2:-1)-(finite(x.relative_l2)?x.relative_l2:-1)||x.name.localeCompare(y.name)));
 const per=30, count=Math.ceil(rows.length/per);page=Math.min(page,Math.max(0,count-1));
 $("atlas-count").textContent=rows.length+" / "+(a?.tensors.length??0)+" tensors";
 $("page-label").textContent=count?"Page "+(page+1)+" of "+count:"No pages";
 $("page-prev").disabled=page===0;$("page-next").disabled=page+1>=count;
 const v=rows.slice(page*per,page*per+per), top=v.reduce((m,t)=>Math.max(m,finite(t.relative_l2)?t.relative_l2:0),0)||1;
 const lines=v.map(t=>{
   const tr=el("tr");if(t.name===selected)tr.className="selected";
   const name=el("td"), btn=el("button",t.name,"tensor-button");btn.type="button";
   btn.setAttribute("aria-pressed",String(t.name===selected));
   btn.addEventListener("click",()=>{selected=t.name;for(const b of $("tensors").querySelectorAll("button")){const is=b===btn;b.setAttribute("aria-pressed",String(is));b.closest("tr").classList.toggle("selected",is);}tensorDetail(t);});
   name.append(btn);
   const delta=el("td",finite(t.relative_l2)?pretty(t.relative_l2*100)+"%":"—");
   if(finite(t.relative_l2)){const bar=el("span",undefined,"bar"), fill=el("span");bar.setAttribute("aria-hidden","true");fill.style.width=(100*Math.max(0,Math.min(1,t.relative_l2/top)))+"%";bar.append(fill);delta.append(bar);}
   tr.append(name,delta,el("td",pretty(t.cosine)),el("td",t.status));return tr;
 });
 if(!lines.length){const line=el("tr"),td=el("td",a?"No tensors match these filters.":"No checkpoint comparison was supplied.");td.colSpan=4;line.append(td);lines.push(line);}
 $("tensors").replaceChildren(...lines);tensorDetail(rows.find(t=>t.name===selected));
}
function tensorDetail(t){
 const p=$("tensor-detail");
 if(!t){p.textContent="Select a tensor to inspect its shape, dtype and absolute delta.";return;}
 p.replaceChildren(el("strong",t.name),el("span"," · Shape ["+(Array.isArray(t.shape)?t.shape.join(", "):"not available")+"] · "+
  (t.baseline_dtype??"—")+" → "+(t.candidate_dtype??"—")+" · "+pretty(t.changed)+" / "+pretty(t.parameters)+
  " changed · L2 "+pretty(t.l2)+" · max |Δ| "+pretty(t.max_abs_delta)));
}
function renderScoring(){
 const a=current.atlas, rows=current.replay.scores.map(s=>{
   const d=100*(s.candidate-s.baseline)/s.total;
   const link=a&&s.baseline_checkpoint===a.baseline_checkpoint&&s.candidate_checkpoint===a.candidate_checkpoint;
   const tone=d>0?"gain":d<0?"loss":"even";
   const row=el("article",undefined,"score score-"+tone), scale=el("div",undefined,"score-scale");
   scale.setAttribute("aria-hidden","true");
   const from=100*s.baseline/s.total,to=100*s.candidate/s.total;
   const space=el("span",undefined,"score-span");
   space.style.left=Math.min(from,to)+"%";space.style.width=Math.abs(from-to)+"%";
   const old=el("span",undefined,"score-old"),next=el("span",undefined,"score-new");
   old.style.left=from+"%";next.style.left=to+"%";scale.append(space,old,next);
   const count=el("p",s.baseline+" before, "+s.candidate+" after, out of "+s.total);
   row.append(el("h4",s.name),el("strong",(d>0?"+":"")+d.toFixed(2), "score-delta"),
    el("span","percentage points","score-unit"),scale,count,
    el("p",link?"Checkpoint hashes match the atlas.":"Not joined to these checkpoint bytes."));
   return row;
 });
 $("scores").replaceChildren(...(rows.length?rows:[el("p","No matched score rows.","foot")]));
}
function renderProvenance(){
 const r=current.replay,a=current.atlas;
 const pairs=[["Evidence class",r.evidence],["Replay source SHA-256",r.source],
 ["Initial state SHA-256",r.initial_state],["Observation match",imported?"Imported bundle; rerun CLI verification against the original receipt.":"CLI matched declared pre-fork ticks, positions, view fingerprints, actions and contact counts."],
 ["Held-out set",r.scores.length?"Each score names the same test set and case count for both runs.":"No held-out score rows supplied."],
 ["Baseline checkpoint",a?.baseline_checkpoint??"Not supplied"],["Candidate checkpoint",a?.candidate_checkpoint??"Not supplied"],
 ["Trust boundary","The tool validates receipt consistency. It does not authenticate the engine or prove that checkpoint edits caused behavior."]];
 $("provenance").replaceChildren(...pairs.flatMap(([k,v])=>[el("dt",k),el("dd",v,k.includes("SHA-256")||k.includes("checkpoint")?"fingerprint":undefined)]));
}
function renderOutlook(){
 const a=current.atlas,r=current.replay;
 const scores=r.scores.map(s=>({label:s.name,delta:100*(s.candidate-s.baseline)/s.total}));
 const gain=scores.filter(v=>v.delta>0).sort((a,b)=>b.delta-a.delta)[0];
 const loss=scores.filter(v=>v.delta<0).sort((a,b)=>a.delta-b.delta)[0];
 const linked=Boolean(a)&&r.scores.length>0&&r.scores.every(s=>s.baseline_checkpoint===a.baseline_checkpoint&&s.candidate_checkpoint===a.candidate_checkpoint);
 const cards=[
  ["What got better",gain?gain.label:"No gain reported",gain?"+"+gain.delta.toFixed(1)+" percentage points":"No positive score change shown","gain"],
  ["What slipped",loss?loss.label:"No regression reported",loss?loss.delta.toFixed(1)+" percentage points":"No negative score change shown","loss"],
  ["How much to trust it",imported?"Verify the source receipt":r.evidence==="synthetic"?"Synthetic example":"Declared observations match",
   imported?"A browser import is not independent verification":linked?"Scores match the checkpoint files":"Scores are not linked to checkpoint files","neutral"]
 ];
 $("outlook").replaceChildren(...cards.map(([label,title,value,tone])=>{
   const c=el("article",undefined,"outlook-card tone-"+tone);
   c.append(el("h3",label),el("strong",title),el("span",value));return c;
 }));
}
function showSection(moveFocus=false){
 const id=location.hash.slice(1);
 const chosen=scopes.includes(id)?id:"replay";
 document.body.dataset.workspace=chosen;
 for(const name of scopes)$(name).hidden=name!==chosen;
 for(const a of document.querySelectorAll(".mast nav [data-view]")){
  if(a.dataset.view===chosen)a.setAttribute("aria-current","page");
  else a.removeAttribute("aria-current");
 }
 if(chosen==="replay"){if(nativeData)renderNative();else renderMotion();}
 else stop();
 for(const link of document.querySelectorAll("[data-desk]")){if(link.dataset.desk===chosen)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current");}
 if(chosen==="atlas"&&nativeData)hideSyntheticAtlas(true);else hideSyntheticAtlas(false);
 if(chosen!=="replay")window.scrollTo({top:0,behavior:"instant"});
 if(moveFocus){
  const h=$(id==="main"?"scenario":chosen+"-title");
  h.tabIndex=-1;h.focus({preventScroll:true});
 }
}
window.addEventListener("hashchange",()=>{if(current)showSection(true);});
if(typeof ResizeObserver==="function"){
 const observer=new ResizeObserver(()=>{if(current&&!nativeData&&!$("replay").hidden)renderMotion();});
 observer.observe($("route"));
}
function move(n){index=Math.max(0,Math.min(n,timepoints.length-1));renderMotion();}
function play(){
 if(timer!==null){stop();return;}
 if(index>=timepoints.length-1)move(0);
 $("play").textContent="Pause";$("play").setAttribute("aria-pressed","true");
 timer=setInterval(()=>{move(index+1);if(index>=timepoints.length-1)stop();},450/Number($("speed").value));
}
$("play").addEventListener("click",play);
$("scrub").addEventListener("input",()=>{stop();move(Number($("scrub").value));});
$("prev").addEventListener("click",()=>{stop();move(index-1);});
$("next").addEventListener("click",()=>{stop();move(index+1);});
$("speed").addEventListener("change",()=>{if(timer!==null){stop();play();}});
for(const e of document.querySelectorAll("input[data-arm]"))e.addEventListener("change",renderMotion);
for(const id of ["sort","only-changed","filter"])$(id).addEventListener(id==="filter"?"input":"change",()=>{page=0;renderAtlas();});
$("page-prev").addEventListener("click",()=>{page--;renderAtlas();});
$("page-next").addEventListener("click",()=>{page++;renderAtlas();});
$("import-btn").addEventListener("click",()=>$("import-file").click());
$("import-file").addEventListener("change",async()=>{
 const file=$("import-file").files[0];if(!file)return;
 try{if(file.size>maxBytes)throw Error("A bundle must be at most 22 MiB.");
 alertStatus(routeImport(JSON.parse((await file.text()).trim())));
 }catch(err){alertStatus("Import rejected: "+err.message);}finally{$("import-file").value="";}
});
function syncVideo(tick){
 const v=$("evidence-video"), seconds=timeMap?.get(tick);
 if(!mediaUrl||!timeMap){$("video-status").textContent="Choose both a clip and a timing map.";return;}
 if(!finite(seconds)){$("video-status").textContent="No exact video timestamp for tick "+tick+".";return;}
 if(!finite(v.duration)){$("video-status").textContent="Waiting for clip duration.";return;}
 if(seconds>v.duration){$("video-status").textContent="This timestamp is outside the clip.";return;}
 if(Math.abs(v.currentTime-seconds)>.04)v.currentTime=seconds;
 $("video-status").textContent="Tick "+tick+" · "+seconds.toFixed(2)+" s in the local clip.";
}
$("video-file").addEventListener("change",()=>{
 const f=$("video-file").files[0],v=$("evidence-video");
 if(!f)return;
 if(!/\.(mp4|webm)$/i.test(f.name)){$("video-status").textContent="Use an MP4 or WebM file.";return;}
 if(mediaUrl)URL.revokeObjectURL(mediaUrl);
 mediaUrl=URL.createObjectURL(f);v.src=mediaUrl;v.hidden=false;
 syncVideo(timepoints[index]);
});
$("evidence-video").addEventListener("loadedmetadata",()=>syncVideo(timepoints[index]));
$("evidence-video").addEventListener("error",()=>{$("video-status").textContent="This browser could not read the local clip.";});
$("timing-file").addEventListener("change",async()=>{
 const f=$("timing-file").files[0];
 if(!f)return;
 try{
  if(f.size>1024*1024)throw Error("timing map exceeds 1 MiB");
  const d=JSON.parse(await f.text()),m=new Map();
  if(d.schema!=="switchyard.video/v1"||d.source!==current.replay.source||
     d.initial_state!==current.replay.initial_state||!Array.isArray(d.points))throw Error("timing map does not belong to this replay");
  const allowed=new Set(timepoints);let previous=-1,lastTick=-1;
  for(const p of d.points){
   if(!allowed.has(p.tick)||p.tick<=lastTick||!finite(p.seconds)||p.seconds<0||p.seconds<previous)
    throw Error("invalid, reversed, or duplicate timing point");
   m.set(p.tick,p.seconds);previous=p.seconds;lastTick=p.tick;
  }
  if(!m.size)throw Error("no timing points");
  timeMap=m;syncVideo(timepoints[index]);
 }catch(e){timeMap=null;$("video-status").textContent="Timing map rejected: "+e.message+".";}
 finally{$("timing-file").value="";}
});
/* Routing desk workflow. Reports stay offline and never execute imported commands. */
const demoBundle=JSON.parse($("bundle-data").textContent);
let nativeData=null,nativeIndex=0,nativePairIndex=0,reviewData=null,preflightData=null;
const scopes=["replay","review","train","atlas","evidence"];
const labels={early:"Early turn",late:"Late turn"};
function requireDesk(test,message){if(!test)throw Error(message);}
const smallText=(s,n=240)=>typeof s==="string"&&s.length>0&&s.length<=n;
const bounded=(x,max=1000000)=>finite(x)&&Math.abs(x)<=max;
function verifyNative(d){
 requireDesk(d?.schema==="switchyard.native-comparison/v1"&&d.comparison?.forkable===false&&d.comparison?.learned===false&&
    d.comparison?.plan_only===true&&Array.isArray(d.pairs)&&d.pairs.length>0&&d.pairs.length<=16,"Expected an independently matched, plan-only native comparison.");
 let keys=new Set();
 for(const p of d.pairs){
   requireDesk(smallText(p.id,80)&&!keys.has(p.id)&&smallText(p.title)&&Array.isArray(p.frames)&&p.frames.length>1&&p.frames.length<=200,"Invalid comparison layout or stages.");
   keys.add(p.id);
   for(const k of Object.keys(labels)){
    const s=p[k];requireDesk(typeof s?.passed==="boolean"&&whole(s.contact_ticks)&&bounded(s.goal_error_m)&&s.goal_error_m>=0&&(!s.passed||s.contact_ticks===0),"Invalid native outcome.");
    let prev=-1;
    for(const f of p.frames){
     const a=f[k];requireDesk(smallText(f.stage,80)&&a&&bounded(a.x)&&bounded(a.z)&&whole(a.contacts)&&a.contacts>=prev&&a.contacts<=s.contact_ticks,"Invalid native position or contact history.");
     prev=a.contacts;
     if(a.image!==undefined&&a.image!==null)requireDesk(typeof a.image==="string"&&a.image.length<=4000000&&/^data:image\/(png|jpeg);base64,[A-Za-z0-9+/]+={0,2}$/.test(a.image),"Unsupported embedded image.");
    }
    requireDesk(prev===s.contact_ticks,"The last native frame disagrees with the outcome.");
   }
 }
 return d;
}
function saveJSON(name,data){
 const blob=new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"});
 const url=URL.createObjectURL(blob), a=el("a");
 a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
const fmtMeters=m=>m.toFixed(3)+" m";
const niceStage=s=>s.replace(/[-_]/g," ").replace(/^./,c=>c.toUpperCase());
function nativePlot(p,arm,idx){
 const points=p.frames.map(f=>[f[arm].x,f[arm].z]);
 const spans=p.frames.flatMap(f=>Object.keys(labels).map(k=>[f[k].x,f[k].z]));
 const xs=spans.map(f=>f[0]),zs=spans.map(f=>f[1]);
 const cx=(Math.min(...xs)+Math.max(...xs))/2,cz=(Math.min(...zs)+Math.max(...zs))/2;
 const scale=Math.min(205/Math.max(.4,Math.max(...xs)-Math.min(...xs)),160/Math.max(.4,Math.max(...zs)-Math.min(...zs)));
 const pt=([x,z])=>[160+(x-cx)*scale,111+(z-cz)*scale];
 const path=list=>list.map((x,i)=>(i?"L":"M")+pt(x).map(v=>v.toFixed(2)).join(" ")).join(" ");
 const g=svg("svg",{viewBox:"0 0 320 225","aria-hidden":"true","class":"native-map"});
 for(let x=25;x<=295;x+=27)g.append(svg("path",{d:"M"+x+" 17V208",stroke:"#d4c9b2",fill:"none"}));
 for(let y=17;y<=206;y+=27)g.append(svg("path",{d:"M25 "+y+"H295",stroke:"#d4c9b2",fill:"none"}));
 const color=arm==="early"?"#23574b":"#9c3c29";
 g.append(svg("path",{d:path(points),stroke:color,"stroke-opacity":.35,"stroke-width":3,fill:"none","stroke-dasharray":"5 6"}),
  svg("path",{d:path(points.slice(0,idx+1)),stroke:color,"stroke-width":4,fill:"none","stroke-dasharray":arm==="late"?"8 5":""}));
 const [x,y]=pt(points[idx]);
 g.append(svg("circle",{cx:x,cy:y,r:8,fill:color,stroke:"#fff8e9","stroke-width":2}));
 return g;
}
function currentPair(){return nativeData.pairs[nativePairIndex];}
function firstDifference(p){
 if(!p)return -1;
 return p.frames.findIndex(f=>f.early.contacts!==f.late.contacts);
}
function renderNative(){
 const p=currentPair(),f=p.frames[nativeIndex], range=$("native-scrub");
 range.max=p.frames.length-1;range.value=nativeIndex;range.setAttribute("aria-valuetext",niceStage(f.stage));
 $("native-stage").textContent=niceStage(f.stage)+" · "+(nativeIndex+1)+" / "+p.frames.length;
 $("native-back").disabled=nativeIndex===0;$("native-next").disabled=nativeIndex===p.frames.length-1;
 $("native-difference").disabled=firstDifference(p)<0;
 const cards=[];
 for(const arm of Object.keys(labels)){
   const w=p[arm],v=f[arm], card=el("article",undefined,"native-card");
   card.dataset.route=arm;
   const head=el("div",undefined,"native-card-head"), result=el("span",w.passed?"Goal reached":"Did not clear","mini-status");
   result.dataset.state=w.passed?"pass":"fail";result.prepend(signalMark(result.dataset.state));
   head.append(el("h3",labels[arm]),result);
   const visual=el("figure",undefined,"native-image");
   if(v.image){const img=el("img");img.src=v.image;img.alt=labels[arm]+" camera still at "+niceStage(f.stage)+". "+v.contacts+" blocked movement ticks so far.";visual.append(img);visual.append(el("figcaption","Recorded camera still · "+niceStage(f.stage)));}
   else {visual.append(nativePlot(p,arm,nativeIndex),el("figcaption","Measured route · no camera still included for this stage"));}
   const counts=el("div",undefined,"native-counts");
   counts.append(metric("Blocked ticks so far",v.contacts),metric("Final gap",fmtMeters(w.goal_error_m)));
   card.append(head,visual,counts);cards.push(card);
 }
 $("native-traces").replaceChildren(...cards);renderContactTape(p,nativeIndex);
 const dl=el("dl",undefined,"provenance");
 for(const k of Object.keys(labels)){
  const a=f[k];dl.append(el("dt",labels[k]),el("dd","X "+fmtMeters(a.x)+", Z "+fmtMeters(a.z)+", "+a.contacts+" blocked ticks. "+(exactId(a.image_sha256)?"Image SHA-256: "+a.image_sha256:"No image digest attached.")));
 }
 if(exactId(p.audit_sha256))dl.append(el("dt","Independent audit digest"),el("dd",p.audit_sha256,"fingerprint"));
 $("native-raw").replaceChildren(dl);
}
function loadNative(d){
 const validated=verifyNative(d);
 nativeData=validated;nativeIndex=0;nativePairIndex=0;reviewData=null;stop();
 $("native-pair").replaceChildren(...d.pairs.map((p,i)=>{const o=el("option",p.title);o.value=String(i);return o;}));
 $("native-scope").textContent="Independently captured routes matched within tolerance. No restorable save or learned policy is included.";
 $("scenario").textContent="Native route comparisons";
 document.querySelector(".subline").textContent="Compare physical outcomes before asking a model to choose.";
 $("evidence-tag").textContent="SCRIPTED GAME CAPTURES";
 $("recorded-board").hidden=true;$("native-board").hidden=false;$("reset-demo").hidden=false;
 document.querySelector(".findings").hidden=true;
 renderSignalPlate();renderNative();renderDeskReview();renderNativeLedger();
 if(location.hash!=="#replay")location.hash="replay";else showSection();
}
function renderNativeLedger(){
 const p=currentPair();
 $("provenance").replaceChildren(...[
 ["Evidence type","Independent native game captures, staged scripted actions"],
 ["Start comparison","Matched within pose and depth tolerances. Not a byte-identical restore."],
 ["Replay media","Recorded stills at the named stages, not continuous video."],
 ["Rerun capability","Plan only. No executable save or unrestricted command was imported."],
 ["Checkpoint decision","No learned policy or checkpoint comparison in this bundle."],
 ["Selected native audit",exactId(p.audit_sha256)?p.audit_sha256:"No digest attached"]
 ].flatMap(([k,v])=>[el("dt",k),el("dd",v)]));
}
function setNative(i){nativeIndex=Math.min(currentPair().frames.length-1,Math.max(0,i));renderNative();}
$("native-pair").addEventListener("change",()=>{nativePairIndex=Number($("native-pair").value);setNative(0);renderSignalPlate();renderNativeLedger();});
$("native-scrub").addEventListener("input",()=>setNative(Number($("native-scrub").value)));
$("native-back").addEventListener("click",()=>setNative(nativeIndex-1));
$("native-next").addEventListener("click",()=>setNative(nativeIndex+1));
$("native-difference").addEventListener("click",()=>{setNative(firstDifference(currentPair()));$("native-scrub").focus({preventScroll:true});});
$("native-plan").addEventListener("click",()=>{
 const p=currentPair(),f=p.frames[nativeIndex];
 saveJSON("switchyard-rerun-plan.json",{schema:"switchyard.comparison-plan/v1",kind:"plan-only",layout:p.id,audit_sha256:p.audit_sha256??null,inspection_stage:f.stage,
   contrast:{early:p.early.lane_ticks??null,late:p.late.lane_ticks??null},restore_verified:false,processes_started:0,requirement:"Supply the original local harness and independently verified start state before any rerun."});
 alertStatus("Saved a plan. No game or training process was started.");
});
function safeChecks(s){
 requireDesk(Array.isArray(s)&&s.length<=40&&s.every(c=>smallText(c.label,120)&&["pass","fail","missing","warn","info"].includes(c.status)&&smallText(c.detail,480)),"Invalid checklist.");
 return s;
}
function ticket(title,detail,status=null){
 const q=el("article",undefined,"ticket"), l=el("div");
 l.append(el("h4",title),el("p",detail));
 if(status){const badge=el("span",({pass:"Pass",fail:"Failed",missing:"Missing",warn:"Check",info:"Info"})[status]||"Info","mini-status");badge.dataset.state=status;badge.prepend(signalMark(status==="pass"||status==="fail"?status:"check"));q.append(l,badge);}
 else q.append(l);
 return q;
}
function verifyReview(d){
 requireDesk(d?.schema==="switchyard.review/v1"&&["hold","needs_evidence","ready_for_review"].includes(d.decision)&&d.can_promote===false&&Array.isArray(d.results)&&d.results.length<=40&&d.results.every(m=>smallText(m.name,120)&&whole(m.baseline)&&whole(m.candidate)&&whole(m.total)&&m.total>0&&m.baseline<=m.total&&m.candidate<=m.total&&bounded(m.delta_pp,100)),"Invalid review file.");
 safeChecks(d.checks);return d;
}
function renderDeskReview(){
 const d=reviewData;
 $("review-state").textContent=({ready_for_review:"REVIEW",needs_evidence:"NEEDS EVIDENCE",hold:"HOLD"})[d?.decision]??"HOLD";
 const checks=d?d.checks:[{label:"Checkpoint evidence",detail:nativeData?"This is scripted evidence, not a comparison of learned weights.":"This is a synthetic example. It cannot justify promotion.",status:"missing"},{label:"Retention and safety",detail:"Import a matched review to check old skills and new regressions.",status:"missing"}];
 $("review-checks").replaceChildren(...checks.map(c=>ticket(c.label,c.detail,c.status)));
 const rows=d?.results??[];
 $("review-results").replaceChildren(...(rows.length?rows.map(m=>ticket(m.name,m.baseline+" → "+m.candidate+" of "+m.total+" · "+(m.delta_pp>0?"+":"")+m.delta_pp.toFixed(1)+" pp",m.status)):[ticket("No evaluation imported","The default checkpoint stays in place.")]));
}
$("save-review").addEventListener("click",()=>{
 const selection=$("review-choice").value;
 saveJSON("switchyard-decision.json",{schema:"switchyard.decision/v1",operator_choice:selection,can_promote:false,applied:false,review:reviewData??null,source_class:nativeData?"native-scripted":current.replay.evidence});
 alertStatus("Saved your decision record. No checkpoint was changed.");
});
const sampleRecipe={schema:"switchyard.pipeline/v1",architecture:"tiny four-state transition model",device:"cpu",seed:2026,dataset_sha256:"ab5e815cd38ca8b41807871f3d237a112704a5708689dc5d6f5fbadc66269c86",stages:["pretrain","posttrain","rl"].map(kind=>({kind,args:["-m","switchyard.train_demo"],seconds:10}))};
const stageNames={pretrain:"Pretraining",posttrain:"Post-training",rl:"Reinforcement learning"};
function verifyPreflight(d){
 requireDesk(d?.schema==="switchyard.preflight/v1"&&d.status==="preview"&&typeof d.ready==="boolean"&&smallText(d.device,30)&&smallText(d.architecture,120)&&exactId(d.recipe_sha256)&&d.processes_started===0&&
   Array.isArray(d.stages)&&d.stages.length===3&&d.stages.every((s,i)=>s.kind===Object.keys(stageNames)[i]&&whole(s.seconds)&&s.seconds>0&&s.seconds<=86400),"Invalid training preflight file.");
 safeChecks(d.checks);return d;
}
function renderDeskTrain(){
 const d=preflightData;
 $("train-state").textContent=d?(d.ready?"CHECKS PASSED":"BLOCKED"):"PREVIEW";
 $("train-stages").replaceChildren(...(d?.stages??sampleRecipe.stages).map(s=>ticket(stageNames[s.kind],s.seconds+" s limit · "+(d?.device??"cpu").toUpperCase())));
 $("train-checks").replaceChildren(...(d?d.checks.map(c=>ticket(c.label,c.detail,c.status)):[ticket("Local readiness not checked","Import a CLI preflight report to see device and disk evidence.","missing"),ticket("No process started","The report only reads local files and saves previews.","info")]));
 $("train-note").textContent=d?"Imported preflight for "+d.architecture+". Recheck local readiness at launch.":"Import the CLI’s preflight JSON to check hardware and disk. Run only recipes you trust.";
}
$("save-recipe").addEventListener("click",()=>{saveJSON("switchyard-cpu-example.json",sampleRecipe);alertStatus("Saved a bounded CPU example. No training was started.");});
function resetDesk(){
 nativeData=null;reviewData=null;preflightData=deskSession?.preflight??null;imported=false;
 $("recorded-board").hidden=false;$("native-board").hidden=true;$("reset-demo").hidden=true;document.querySelector(".findings").hidden=false;
 document.querySelector(".subline").textContent="Compare three decisions made from the same starting point.";
 load(demoBundle);renderDeskReview();renderDeskTrain();if(location.hash!=="#replay")location.hash="replay";else showSection();alertStatus("Example loaded.");
}
$("reset-demo").addEventListener("click",resetDesk);
function routeImport(d){
 if(d?.schema==="switchyard.native-comparison/v1"){loadNative(d);return "Native comparison loaded locally. Its original receipts remain the source of truth.";}
 if(d?.schema==="switchyard.review/v1"){reviewData=verifyReview(d);renderDeskReview();location.hash="review";return "Review opened. It cannot change a checkpoint.";}
 if(d?.schema==="switchyard.preflight/v1"){if(deskSession)throw Error("This local session already has a pinned recipe.");preflightData=verifyPreflight(d);renderDeskTrain();location.hash="train";return "Preflight opened. No training was started.";}
 const b=verifyStructure(d);resetDesk();imported=true;load(b);return "Local replay loaded. Verify the original receipt with the CLI.";
}

function hideSyntheticAtlas(hide){document.querySelector("#atlas .atlas-grid").hidden=hide;$("atlas-empty").hidden=!hide;}
function signalMark(kind){
 const g=svg("svg",{viewBox:"0 0 24 24","aria-hidden":"true",class:"signal-glyph"});
 const style={stroke:"currentColor","stroke-width":1.65,fill:"none","stroke-linecap":"round","stroke-linejoin":"round"};
 if(kind==="pass")g.append(svg("circle",{cx:12,cy:12,r:8.5,...style}),svg("path",{d:"m8.5 12 2.2 2.2 4.8-5",...style}));
 else if(kind==="fail")g.append(svg("path",{d:"M5 5h14v14H5zM9 9l6 6m0-6-6 6",...style}));
 else if(kind==="hold")g.append(svg("path",{d:"m12 3 9 9-9 9-9-9 9-9zM10 9v6m4-6v6",...style}));
 else g.append(svg("path",{d:"m12 3 9 9-9 9-9-9 9-9zM12 8v5m0 3h.01",...style}));
 return g;
}
function renderSignalPlate(){
 const active=nativeData?currentPair():null;
 const graph=$("signal-graph"), notes=$("signal-list");
 let rows;
 if(active){
  rows=Object.entries(labels).map(([key,label])=>({label,outcome:active[key].passed?"Clear":active[key].contact_ticks>0?"Blocked":"Short",kind:active[key].passed?"pass":"fail"}));
 }else{
  rows=[...arms].map(k=>{
   const r=current.replay.traces[k],good=r.completed&&r.post_contacts===0;
   return {label:cap(k),outcome:k==="hold"?"Control":good?"Clear":r.post_contacts>0?"Contact":"Short",kind:k==="hold"?"hold":good?"pass":"fail"};
  });
 }
 const plate=[];
 for(let x=12;x<=348;x+=21)plate.push(svg("path",{d:"M"+x+" 0V112",stroke:"#45685f","stroke-opacity":.31,fill:"none"}));
 const middle=56;
 plate.push(svg("path",{d:"M24 56H98",stroke:"#d8d0a6","stroke-width":8,"stroke-linecap":"round",fill:"none"}));
 plate.push(svg("path",{d:"M24 56H98",stroke:"#344a3f","stroke-width":2,"stroke-linecap":"round",fill:"none"}));
 for(let i=0;i<rows.length;i++){
  const row=rows[i],y=rows.length===2?[31,81][i]:[20,56,92][i];
  const tone={pass:"#99dfbd",fail:"#ffc1a3",hold:"#e9cd83"}[row.kind],curve="M98 "+middle+"C142 "+middle+" 146 "+y+" 182 "+y+"H311";
  plate.push(svg("path",{d:curve,stroke:tone,"stroke-width":6,"stroke-linecap":"round",fill:"none","stroke-opacity":.48}));
  plate.push(svg("path",{d:curve,stroke:tone,"stroke-width":2.2,"stroke-linecap":"round",fill:"none","stroke-dasharray":i===1?"6 4":i===2?"1 5":""}));
  const shape=signalMark(row.kind);
  shape.setAttribute("x","307");shape.setAttribute("y",String(y-14));shape.setAttribute("width","28");shape.setAttribute("height","28");shape.style.color=tone;
  plate.push(shape);
 }
 plate.push(svg("circle",{cx:98,cy:56,r:8,stroke:"#e2c884",fill:"#263e34","stroke-width":2}),svg("circle",{cx:98,cy:56,r:2.8,fill:"#e2c884"}));
 graph.replaceChildren(...plate);
 notes.replaceChildren(...rows.map(r=>{
   const n=el("div",undefined,"signal-entry");n.dataset.outcome=r.kind;
   n.append(signalMark(r.kind),el("span",r.label),el("b",r.outcome));return n;
 }));
 $("signal-caption").textContent=active?"Selected layout · scripted evidence":"Example run · synthetic evidence";
}

function renderContactTape(p,idx){
 const g=$("native-contact-chart"),width=620,x0=43,x1=598,y0=103,y1=19;
 const max=Math.max(1,...Object.keys(labels).map(k=>p[k].contact_ticks));
 const ceil=Math.ceil(max/4)*4;
 const x=i=>x0+(x1-x0)*i/(p.frames.length-1),y=n=>y0-(y0-y1)*n/ceil;
 const art=[];
 for(let i=0;i<=4;i++){
  const v=i*ceil/4, yy=y(v);
  art.push(svg("path",{d:"M"+x0+" "+yy+"H"+x1,stroke:"#b9c9bd",fill:"none"}));
  art.push(svg("text",{x:x0-8,y:yy+4,"text-anchor":"end",fill:"#344941","font-size":14,"font-family":"system-ui"},String(v)));
 }
 for(const [i,t] of [[0,"Start"],[p.frames.findIndex(f=>f.phase!=="prefix"),"Detour"],[p.frames.length-1,"End"]]){
  if(i<0)continue;
  art.push(svg("text",{x:x(i),y:128,"text-anchor":i===0?"start":i===p.frames.length-1?"end":"middle",fill:"#344941","font-size":15,"font-family":"system-ui"},t));
 }
 art.push(svg("path",{d:"M"+x(idx)+" "+y1+"V"+(y0+3),stroke:"#73582d","stroke-dasharray":"3 3",fill:"none"}));
 for(const k of Object.keys(labels)){
  const color=k==="early"?"#235747":"#8d3927",seq=p.frames.map(f=>f[k].contacts);
  const path=seq.map((a,i)=>i?"H"+x(i)+"V"+y(a):"M"+x(i)+" "+y(a)).join(" ");
  art.push(svg("path",{d:path,fill:"none",stroke:color,"stroke-width":3,"stroke-dasharray":k==="late"?"8 5":"","vector-effect":"non-scaling-stroke"}));
  const i=seq.findIndex(v=>v>0);
  if(i>=0)art.push(svg("path",{d:"M"+(x(i)-5)+" "+(y(seq[i])-5)+"l10 10m0 -10l-10 10",stroke:color,fill:"none","stroke-width":2}));
  art.push(svg("circle",{cx:x(idx),cy:y(seq[idx]),r:k==="early"?5:7,fill:k==="early"?color:"none",stroke:color,"stroke-width":2}));
 }
 g.replaceChildren(...art);
 g.setAttribute("aria-label",p.title+". Cumulative blocked movement ticks. Early "+p.early.contact_ticks+", late "+p.late.contact_ticks+".");
 const f=p.frames[idx];$("native-contact-caption").textContent="At "+niceStage(f.stage).toLowerCase()+": early "+f.early.contacts+" · late "+f.late.contacts+" blocked ticks. Stage spacing is not elapsed time.";
}
const deskSession=JSON.parse($("desk-session").textContent);
let stateTimer=null,localBusy=false;
const localNames={not_started:"Ready to start",starting:"Starting the pinned recipe",running:"Training",complete:"Run complete",failed:"Run failed; check local logs",stopped:"Run stopped",pending_read:"Updating local run receipt",unverified:"Unverified local run receipt"};
async function deskApi(path,data){
 const init={headers:{"X-Switchyard-Session":deskSession.token},cache:"no-store"};
 if(data!==undefined){init.method="POST";init.headers["Content-Type"]="application/json";init.body=JSON.stringify(data);}
 const r=await fetch(path,init);if(!r.ok)throw Error(r.status===409?"The runner declined the request. Check readiness and whether a run is already active.":"The local runner did not respond as expected.");
 return r.json();
}
function localStage(kind,status){
 const n=el("li",undefined,"stage-chip");n.dataset.state=status;
 n.append(el("span",({pretrain:"01",posttrain:"02",rl:"03"})[kind]),el("strong",stageNames[kind]),el("small",({complete:"Finished",running:"Running",failed:"Failed",stopped:"Stopped"})[status]??"Waiting"));return n;
}
async function refreshDesk(){
 if(!deskSession)return;
 try{
   const s=await deskApi("/api/state"),run=s.status==="running", can=preflightData.ready||preflightData.requires_live_guard&&preflightData.checks.every(c=>c.status==="pass"||c.id==="workload_guard"&&c.status==="missing");
   const msg=(localNames[s.status]??"Unknown state")+(s.stop_pending&&run?" · stop requested":"");
   if($("desk-live-status").textContent!==msg)$("desk-live-status").textContent=msg;
   $("desk-launch").disabled=!deskSession.armed||!can||!$("desk-confirm").checked||localBusy||s.status!=="not_started";
   $("desk-stop").disabled=!run||s.stop_pending||localBusy;
   if(["complete","failed","stopped"].includes(s.status))$("train-state").textContent=s.status.toUpperCase();
   else if(run)$("train-state").textContent="RUNNING";
   const stages=Object.keys(stageNames).map(k=>[k,s.stages.find(x=>x.kind===k)?.status??"waiting"]);
   const v=$("desk-run-stages");
   if(v.dataset.fingerprint!==JSON.stringify(stages)){
     const list=el("ol");list.append(...stages.map(([k,status])=>localStage(k,status)));v.replaceChildren(list);v.dataset.fingerprint=JSON.stringify(stages);
   }
 }catch(e){
   $("desk-live-status").textContent=e.message;$("desk-launch").disabled=true;$("desk-stop").disabled=true;
 }
}
function activateDesk(){
 if(!deskSession)return;
 preflightData=verifyPreflight(deskSession.preflight);renderDeskTrain();
 $("local-control").hidden=false;$("desk-confirm").disabled=!deskSession.armed;
 $("local-armed-note").textContent=deskSession.armed?"This local session is armed for the pinned recipe shown above.":"Preview only. Restart the desktop command with --arm to allow a reviewed run.";
 $("train-scope").textContent="This loopback session can run the pinned recipe after your confirmation.";
 $("train-note").textContent="The runtime rechecks limits and the GPU guard at launch. The browser cannot replace the recipe or its output path.";
 $("desk-confirm").addEventListener("change",refreshDesk);
 for(const [id,endpoint,body] of [["desk-launch","/api/launch",{recipe_sha256:deskSession.preflight.recipe_sha256}],["desk-stop","/api/stop",{}]]){
   $(id).addEventListener("click",async()=>{
     if(localBusy)return;localBusy=true;$("desk-launch").disabled=true;$("desk-stop").disabled=true;
     try{await deskApi(endpoint,body);alertStatus(endpoint.endsWith("launch")?"Local run requested. Watch the recorded stages below.":"Stop requested. Waiting for the runner to confirm.");}
     catch(err){alertStatus(err.message);}
     finally{localBusy=false;refreshDesk();}
   });
 }
 refreshDesk();stateTimer=setInterval(refreshDesk,950);window.addEventListener("pagehide",()=>clearInterval(stateTimer),{once:true});
}

try{load(demoBundle);renderDeskReview();renderDeskTrain();showSection();activateDesk();}catch(err){alertStatus("Report could not be loaded: "+err.message);}

for(const [id,which] of [["jump-start","start"],["jump-fork","fork"],["jump-result","end"]]) {
 $(id).addEventListener("click",()=>{
  if(!current)return; stop();
  index=which==="start"?0:which==="end"?timepoints.length-1:timepoints.indexOf(current.replay.branch_tick);
  if(index<0)index=0;
  renderMotion();
 });
}
