"use strict";
const $=id=>document.getElementById(id), arms=["left","right","hold"];
const ink={left:"#70d3b6",right:"#ffac90",hold:"#ffdf7f"},
 rails={left:"#10654f",right:"#9b351e",hold:"#775000"}, dash={left:"",right:"7 5",hold:"2 5"};
let current, timepoints=[], index=0, timer=null, page=0, selected=null, imported=false;
let timeMap=null, mediaUrl=null, bounds=null;
const mono=/^[0-9a-f]{64}$/, maxBytes=16*1024*1024;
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
 current=verifyStructure(d); timeMap=null; stop(); index=0;page=0;selected=null;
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
 renderMotion();renderAtlas();renderScoring();renderProvenance();renderOutlook();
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
 const chosen=["replay","atlas","evidence"].includes(id)?id:"replay";
 document.body.dataset.workspace=chosen;
 for(const name of ["replay","atlas","evidence"])$(name).hidden=name!==chosen;
 for(const a of document.querySelectorAll(".mast nav [data-view]")){
  if(a.dataset.view===chosen)a.setAttribute("aria-current","page");
  else a.removeAttribute("aria-current");
 }
 if(chosen==="replay")renderMotion();
 else stop();
 if(chosen!=="replay")window.scrollTo({top:0,behavior:"instant"});
 if(moveFocus){
  const h=$(id==="main"?"scenario":chosen+"-title");
  h.tabIndex=-1;h.focus({preventScroll:true});
 }
}
window.addEventListener("hashchange",()=>{if(current)showSection(true);});
if(typeof ResizeObserver==="function"){
 const observer=new ResizeObserver(()=>{if(current&&!$("replay").hidden)renderMotion();});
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
 try{if(file.size>maxBytes)throw Error("A bundle must be at most 16 MiB.");
 const d=verifyStructure(JSON.parse(await file.text()));imported=true;load(d);
 alertStatus("Local import loaded. The source receipt should still be checked with the CLI.");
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
try{load(JSON.parse($("bundle-data").textContent));showSection();}catch(err){alertStatus("Report could not be loaded: "+err.message);}

for(const [id,which] of [["jump-start","start"],["jump-fork","fork"],["jump-result","end"]]) {
 $(id).addEventListener("click",()=>{
  if(!current)return; stop();
  index=which==="start"?0:which==="end"?timepoints.length-1:timepoints.indexOf(current.replay.branch_tick);
  if(index<0)index=0;
  renderMotion();
 });
}
