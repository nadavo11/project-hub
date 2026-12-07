import {createOverlap} from './overlap.js';
const $ = id => document.getElementById(id);
const legacy = ['xbd', 'crasar', 'aero'];
const ids = [...legacy,'zackenberg','noaa','fdot','irma','disasterview','rescuenet','michael','a7'];
const names = {xbd:'xBD / xView2', crasar:'CRASAR-U-DROIDs', aero:'3DAeroRelief',zackenberg:'Zackenberg',noaa:'NOAA emergency response imagery',fdot:'FDOT historical aerial imagery',irma:'Hurricane Irma',disasterview:'DisasterView'};
const official = {xbd:'https://xview2.org/dataset', crasar:'https://huggingface.co/datasets/CRASAR/CRASAR-U-DROIDs', aero:'https://github.com/BinaLab/3DAeroRelief'};
const labels = {xbd:'Paired imagery',crasar:'Geospatial layers',aero:'3D point clouds',zackenberg:'Arctic survey',noaa:'Response imagery',fdot:'Historical aerials',irma:'Hurricane response',disasterview:'Disaster imagery'};
const question = {xbd:'Which annotated buildings remain after the event?',crasar:'Which observations cover the same ground?',aero:'How is damage represented in three dimensions?',zackenberg:'Can flight observations be linked to terrain and camera metadata?',noaa:'Which response images overlap the surveyed area?',fdot:'Is historical aerial coverage available for the same location?',irma:'What imagery and flight metadata can be accessed?',disasterview:'Which observations are available for localization research?'};
Object.assign(names,{rescuenet:'RescueNet',michael:'Mexico Beach · Hurricane Michael maps',a7:'A-7 highway landslide'});
Object.assign(labels,{rescuenet:'Post-hurricane UAV imagery',michael:'Historical and response imagery',a7:'Landslide response surveys'});
Object.assign(question,{rescuenet:'Which labeled buildings and roads can be recognized on historical maps?',michael:'Where do the documented historical and response map footprints overlap?',a7:'Can the drone video and maps be compared at the same stretch of highway?'});
const readinessFields={sequence:'Image sequence',intrinsics:'Camera intrinsics',poses:'Camera poses',geometry:'3D geometry',groundTruth:'Independent ground truth',preMap:'Pre-event map',postMap:'Post-event map',damage:'Damage labels',georef:'Georeferencing',movingDrone:'MovingDrone compatibility'};
const readiness={}, readinessErrors={};
const sections = {
  explorer:['02','Scene inspection','Dataset Explorer','Choose a record and inspect its native imagery, geometry and annotations.'],
  comparison:['03','Observed change','Disaster Comparison','Compare scene annotations within a dataset. Apparent change is not a measurement of localization error.'],
  geometry:['04','Spatial evidence','Geometry Explorer','Inspect geometry in its native frame. Image footprints, elevation rasters and surface samples are different kinds of evidence.']
};
const metrics = {
  destroyedFraction:['Destroyed building share',n=>`${(100*n).toLocaleString(undefined,{maximumFractionDigits:2})}%`],
  damagedFootprintPct:['Damaged footprint (% of chip)',n=>`${n.toLocaleString(undefined,{maximumFractionDigits:2})}%`],
  stableFootprintPct:['No-damage footprint (% of chip)',n=>`${n.toLocaleString(undefined,{maximumFractionDigits:2})}%`],
  buildingCount:['Annotated building count',n=>n.toLocaleString()],
  adjustmentCount:['Alignment adjustment count',n=>n.toLocaleString()],
  pointCount:['Source point count',n=>n.toLocaleString()],
  pointDensity:['Point density',n=>`${n.toLocaleString()} pts/m²`],
  frameCount:['Frame count',n=>n.toLocaleString()],
  altitudeRangeM:['Altitude range',n=>`${n.toLocaleString()} m`]
};
const initialFilters = {query:'',dataset:'',event:'',region:'',type:'',severity:'',sort:'manifest',saved:false};
const docs = {}, failures = {}, disclosures = new Map(), last = {}, filters = {...initialFilters};
const temporalDocs = new Map();
let temporalKey, temporalList, temporalError = false, temporalApi, temporalReady;
const unavailable = new Set(['mtgl40-5','leaving-the-city']);
let evidence, evidenceError = false, limit = 24, route, mountedKey = '', generation = 0, cleanup, rankMetric = {}, ascending=false, threshold=false, binFilter={}, galleryScroll=0;
let saved;
try { saved = new Set(JSON.parse(localStorage.getItem('disaster-atlas:bookmarks') || '[]')); } catch { saved = new Set(); }
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const url = value => { if(typeof value !== 'string' || !value.trim())return '';try{const u=new URL(value,location.href);return ['https:','http:'].includes(u.protocol)?u.href:'';}catch{return '';} };
const text = value => ['string','number'].includes(typeof value) ? String(value) : '';
const list = value => Array.isArray(value)?value.map(text).filter(Boolean):[];
const key = (id,s) => JSON.stringify([id,s.id]);
const roles = {train:'Train', val:'Validation'};
let browseSplit='both';
try{const stored=sessionStorage.getItem('disaster-atlas:split');if(Object.hasOwn(roles,stored))browseSplit=stored;}catch{/* Storage is optional. */}
$('browse-split').value=browseSplit;
const scopeLabel = () => browseSplit==='both'?'Train + local development + Validation':browseSplit==='train'?'Train + local development':'Validation';
const roleLabel = s => /unpartitioned|unsplit|development.only|local.dev|no official split/i.test([s.nativeSplit,s.split,s.splitPolicy].join(' '))?'Local development':roles[s.browseSplit];
const badge = s => `<span class="role-badge role-${s.browseSplit}">${roleLabel(s)}</span>`;
const scenes = id => (docs[id]?.scenes||[]).filter(s=>browseSplit==='both'||s.browseSplit===browseSplit);
const title = s => text(s.title) || String(s.id);
const datasetName = id => id==='xbd'&&docs[id]?.title==='xBD'?names.xbd:text(docs[id]?.title) || names[id];
const options = (items,current) => items.map(([v,l])=>`<option value="${esc(v)}"${v===current?' selected':''}>${esc(l)}</option>`).join('');
const button = (label,attr='') => `<button type="button" class="shell-btn" ${attr}>${label}</button>`;
const href = (page,id,s,intent='') => `#${[page,id,s?.id,intent].filter(v=>v!==undefined&&v!==null&&v!=='').map(encodeURIComponent).join('/')}`;
const distinct = a => [...new Set(a.filter(Boolean))].sort((a,b)=>a.localeCompare(b));
const all = () => ids.flatMap(id=>scenes(id).map(s=>({id,s})));
const fmt = n => n.toLocaleString();
const summary = (label,body,memory) => `<details class="shell-details" data-memory="${esc(memory)}"${disclosures.get(memory)?' open':''}><summary>${esc(label)}</summary>${body}</details>`;
const remember = root => root.querySelectorAll('details[data-memory]').forEach(d=>disclosures.set(d.dataset.memory,d.open));
const guide = pairs => `<dl class="guide">${pairs.filter(p=>p[1]).map(([q,a])=>`<dt>${esc(q)}</dt><dd>${esc(a)}</dd>`).join('')}</dl>`;
const empty = (heading,msg,extra='') => `<div class="empty"><strong>${esc(heading)}</strong>${esc(msg)}${extra}</div>`;
const statusMessage = id => failures[id]?'The browse inventory could not be read.':docs[id]?`No eligible ${scopeLabel()} scenes in this dataset.`:'Loading eligible scenes…';
const stat = (s,m) => {const v=s.stats?.[m];return typeof v==='number'&&Number.isFinite(v)&&v>=0&&(m!=='destroyedFraction'||v<=1)?v:null;};
const metaLine = s => [text(s.event),text(s.region)].filter(Boolean).join(' · ') || 'Event and region not recorded';
const retry = id => failures[id] ? button('Retry manifest',`data-retry="${id}"`) : '';
const releaseUrl = value => {const link=url(value);return link&&!/(?:^|[/_.-])(?:test|holdout)(?:[/_.?#-]|$)/i.test(link)?link:'';};
const overlap=createOverlap($('overlap-root'),{esc,href,title,datasetName,roleLabel});
function readinessLinks(id){
  const r=readiness[id], links=[...new Set(list(r?.sources).map(releaseUrl).filter(Boolean))];
  return links.length?`<div class="source-links">${links.map((link,i)=>{
    const u=new URL(link), leaf=u.pathname.split('/').filter(Boolean).at(-1)||'home';
    const label=/request[-_/]access/i.test(u.pathname)?'Request access':`${u.hostname.replace(/^www\./,'')} / ${leaf.slice(0,45)}${leaf.length>45?'…':''}`;
    return `<a href="${esc(link)}" title="${esc(link)}" target="_blank" rel="noopener noreferrer">${i+1}. ${esc(label)} ↗</a>`;
  }).join('')}</div>`:'';
}
function access(id){
  const r=readiness[id], blocker=text(r?.blocker)||text(docs[id]?.blocker);
  const restricted=docs[id]?.scenes?.length===0;
  return blocker?`<div class="access-note"><strong>${restricted?'Access blocker':'Access & evidence limits'}</strong><p>${esc(blocker)}</p>${restricted?readinessLinks(id):''}${draft(id)}</div>`:'';
}
function draft(id){
  return readiness[id]?.accessRequest?`<details data-memory="request-${id}"${disclosures.get(`request-${id}`)?' open':''}><summary>Access request draft</summary><p class="request-draft">${esc(readiness[id].accessRequest)}</p></details>`:'';
}
function readinessEntry(id,k){
  const v=readiness[id]?.items?.[k];
  return Array.isArray(v)&&text(v[0])?[text(v[0]),text(v[1])]:[readinessErrors[id]?'Audit unavailable':readiness[id]?'Not documented':'Loading…','No readiness evidence supplied for this field.'];
}
function readinessPanel(id,context){
  const rows=Object.entries(readinessFields).map(([key,label])=>{const [state,detail]=readinessEntry(id,key);return `<div><dt>${esc(label)}</dt><dd><strong>${esc(state)}</strong> ${esc(detail)}</dd></div>`;}).join('');
  return summary('Readiness, evidence & primary sources',`${readinessErrors[id]?button('Retry readiness audit',`data-retry-readiness="${id}"`):''}<dl class="readiness-list">${rows}</dl>${readinessLinks(id)}${readiness[id]?.blocker||docs[id]?.blocker?'':draft(id)}`,`ready-${context}-${id}`);
}
const note = (id,s) => list(s.modalities).length ? list(s.modalities).join(' · ') : '';
const picture = (s,lazy=true) => `<span class="missing-preview">${url(s?.thumbnail)?'Preview unavailable':'No preview supplied'}</span>${url(s?.thumbnail)?`<img src="${esc(url(s.thumbnail))}" alt="${esc(title(s))} · scene preview" decoding="async" ${lazy?'loading="lazy"':''}>`:''}`;
document.addEventListener('error',e=>{if(e.target.matches?.('.cover img,.index-cover img'))e.target.remove();},true);
document.addEventListener('toggle',e=>{if(e.target.matches?.('details[data-memory]')&&e.target.isConnected)disclosures.set(e.target.dataset.memory,e.target.open);},true);

function references(){
  const items=evidence?.reference;
  $('reference-datasets').innerHTML=Array.isArray(items)&&items.length?items.map((r,i)=>{
    const links=list(r.sources).map(releaseUrl).filter(Boolean).map(v=>`<a href="${esc(v)}" target="_blank" rel="noopener noreferrer">${esc(new URL(v).hostname.replace(/^www\./,''))} ↗</a>`).join(''), mem=`ref-${r.id}`;
    const off=unavailable.has(r.id), split=`<a href="/splits/${esc(r.id)}.txt">Split policy text ↗</a>`;
    return `<article class="dataset-card${off?' is-unavailable':''}"><div class="dataset-body"><div class="dataset-code">${esc(r.kind)} · reference entry 0${i+1}</div><h2>${esc(r.name)}</h2>${off?'<p class="unavailable-flag" role="note"><strong>Unavailable — no accessible imagery</strong></p>':''}<p class="dataset-copy">${esc(r.purpose)}</p>${off?'':`<div class="card-actions"><a class="shell-btn" href="/splits/${esc(r.id)}.txt">Split policy ↗</a></div>`}</div>
      <details class="dataset-details" data-memory="${mem}"${disclosures.get(mem)?' open':''}><summary>Dataset notes &amp; source</summary>${guide([['Strength',r.strength],['Limitation',r.limitation],['Train / validation / test',r.split]])}<div class="source-links">${links}${off?split:''}</div></details></article>`;
  }).join(''):evidenceError?empty('Reference datasets unavailable','The evidence file could not be read.'):'';
}
function cards(){
  remember($('dataset-cards'));
  $('dataset-cards').innerHTML=ids.map((id,i)=>{
    const m=docs[id], ss=scenes(id), cover=ss.find(s=>url(s.thumbnail)), selected=cover||ss[0], brief=evidence?.datasets?.[id];
    const source=m?.source, sourceName=text(source?.title)||text(source?.name)||(!url(text(source))?text(source):'');
    const bucket=k=>{const counts=new Map();for(const s of ss){const value=text(s[k]);if(value)counts.set(value,(counts.get(value)||0)+1);}return [...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0])).map(([name,count])=>`${name} (${fmt(count)})`);};
    const regions=bucket('region'), events=bucket('event'), modalities=distinct(ss.flatMap(s=>list(s.modalities)));
    const description=text(brief?.purpose)||text(m?.description)||question[id], mem=`intro-${id}`;
    const blocked=m?.scenes?.length===0&&Boolean(readiness[id]?.blocker||m?.blocker);
    let inventory=`${fmt(ss.length)} ${ss.length===1?'scene':'scenes'}`;
    if(ss.length && id==='zackenberg'){
      const dates=new Set(ss.flatMap(s=>(s.epochs??[]).map(e=>e.date)).filter(Boolean));
      inventory=`${fmt(ss.length)} river ${ss.length===1?'reach':'reaches'} · ${fmt(dates.size)} survey dates · ${fmt(ss.reduce((n,s)=>n+(s.rawFrames?.length??0),0))} UAV stills`;
    }else if(ss.length && id==='noaa'){
      inventory+=` · ${fmt(ss.reduce((n,s)=>n+(s.stats?.originalFrames??0),0))} original crewed-aircraft stills`;
    }else if(ss.length && id==='disasterview'){
      inventory+=` · ${fmt(ss.reduce((n,s)=>n+(s.frames?.length??0),0))} video keyframes`;
    }else if(ss.length && id==='rescuenet'){
      inventory+=` · ${fmt(ss.reduce((n,s)=>n+(s.frames?.length??0),0))} original UAV stills with masks`;
    }else if(ss.length && id==='a7'){
      const epochs=ss.flatMap(s=>s.epochs??[]);
      inventory+=` · ${epochs.filter(e=>e.video).length} video dates · ${epochs.filter(e=>e.ortho).length} UAV orthophotos`;
    }
    const coverContents=`${selected?picture(cover,false):`<span class="missing-preview">${blocked?'Imagery unavailable · see access blocker':esc(statusMessage(id))}</span>`}<span class="cover-tag">Collection / 0${i+1}${selected?badge(selected):''}</span>`;
    return `<article class="dataset-card" data-dataset="${id}">${selected?`<a class="cover" href="${href('explorer',id,selected)}" aria-label="Inspect ${esc(datasetName(id))}, ${roleLabel(selected)} scene">${coverContents}</a>`:`<div class="cover">${coverContents}</div>`}
      <div class="dataset-body"><div class="dataset-code">${esc(labels[id])} · ${m?inventory:failures[id]?'unavailable':'loading'}</div><h2>${esc(datasetName(id))}</h2>
      <p class="dataset-copy">${esc(description)}</p><div class="card-actions"><a class="shell-btn primary-btn" href="${href('explorer',id,selected)}">${ss.length?'Inspect scenes':'View collection'} <span aria-hidden="true">↗</span></a>${retry(id)}</div></div>
      ${access(id)}${readinessPanel(id,'gallery')}
      <details class="dataset-details" data-memory="${mem}"${disclosures.get(mem)?' open':''}><summary>Dataset notes &amp; source</summary>
      ${guide([['Research question',question[id]],['Browse protocol',text(m?.browseProtocol)],['Eligible modalities & annotations',modalities.join(' · ')||'Not recorded in current scene records.'],['Eligible regions (scene counts)',regions.slice(0,12).join(', ')+(regions.length>12?` · ${fmt(regions.length)} total`:'')||'Not reported in current scene records.'],['Eligible events (scene counts)',events.slice(0,8).join(', ')+(events.length>8?` · ${fmt(events.length)} total`:'')||'Not reported in current scene records.'],['Strength',text(brief?.strength)],['Limitation',text(brief?.limitation)],['Attribution',text(m?.credit)||sourceName],['License',text(m?.license)]])}
      <div class="source-links">${[['Dataset source',releaseUrl(source?.url)||(/^https?:\/\//i.test(text(source))&&releaseUrl(source))||official[id]],['Distribution',m?.distribution],['Paper',m?.paper]].filter(([,v])=>releaseUrl(v)).map(([l,v])=>`<a href="${esc(releaseUrl(v))}" target="_blank" rel="noopener noreferrer">${l} ↗</a>`).join('')}</div></details></article>`;
  }).join('');
}
function temporalCards(){
  const box=$('temporal-cards'), n=temporalList?.length||0;
  $('temporal-note').textContent=temporalError?'Temporal listing unavailable.':temporalList?`${n} installed ${n===1?'collection':'collections'}`:'Loading…';
  if(temporalError){box.innerHTML=empty('Temporal collections unavailable','The /api/temporal listing could not be read.',button('Retry','data-retry-temporal'));return;}
  if(temporalList&&!n){box.innerHTML=empty('No temporal collections installed','Importers write data/temporal/&lt;id&gt;/manifest.json.');return;}
  box.innerHTML=(temporalList||[]).map(c=>{
    const d=temporalDocs.get(c.id), ss=d?.scenes?.filter(temporalEligible), sc=ss?.find(s=>s.frames?.length), f=sc?.frames?.[0], cover=sc&&f?`/data/temporal/${c.id}/${f.url}`:'';
    const dates=sc?sc.frames.map(x=>x.date||'unknown'):[];
    return `<article class="dataset-card"><a class="cover" href="#temporal/${encodeURIComponent(c.id)}${sc?'/'+encodeURIComponent(sc.id):''}" aria-label="Open ${esc(c.title)} in the temporal viewer">${cover?`<img src="${esc(cover)}" alt="${esc(sc.title||sc.id)} · frame ${esc(f.date||f.id)}" decoding="async" loading="lazy">`:`<span class="missing-preview">${ss?'No eligible preview':'No verified preview'}</span>`}<span class="cover-tag">Temporal${sc?` · ${dates.length>3?`${dates.length} frames · ${esc(dates[0])} → ${esc(dates.at(-1))}`:esc(dates.join(' → '))}`:''}</span></a>
      <div class="dataset-body"><div class="dataset-code">Acquisition dates · ${ss?`${fmt(ss.length)} eligible ${ss.length===1?'scene':'scenes'}`:'Inventory pending'}</div><h2>${esc(c.title)}</h2><p class="dataset-copy">${esc(c.description)}</p><div class="card-actions"><a class="shell-btn primary-btn" href="#temporal/${encodeURIComponent(c.id)}">${ss?.length?'Open temporal viewer':'View collection'} <span aria-hidden="true">↗</span></a></div></div></article>`;
  }).join('');
}
const temporalEligible=s=>Object.hasOwn(roles,s?.split)&&(browseSplit==='both'||s.split===browseSplit);
async function loadTemporal(){
  temporalError=false;
  try{
    temporalList=await json('/api/temporal');if(!Array.isArray(temporalList))throw Error('Invalid listing');
    temporalCards();
    await Promise.all(temporalList.map(async c=>{try{temporalDocs.set(c.id,await json(`/api/temporal/${c.id}`));}catch{/* The card falls back to no cover. */}}));
  }catch{temporalError=true;temporalList=undefined;}
  if(route?.page==='gallery')temporalCards();
}
const bookmarkSvg='<svg viewBox="0 0 16 20" aria-hidden="true"><path d="M3 2h10v15l-5-3-5 3z" stroke-width="1.5" stroke-linejoin="round"/></svg>';
function savedButton(id,s){
  const k=key(id,s), active=saved.has(k), label=`${active?'Remove bookmark for':'Bookmark'} ${roleLabel(s)} scene: ${title(s)}`;
  return `<button type="button" class="shell-btn save-icon" data-bookmark="${esc(k)}" aria-label="${esc(label)}" title="${esc(label)}" aria-pressed="${active}">${bookmarkSvg}</button>`;
}
function galleryControls(){
  const focused=document.activeElement, keepFocus=$('gallery-controls').contains(focused)?focused.dataset.filter:null, start=keepFocus==='query'?focused.selectionStart:null;
  const scoped=all().filter(x=>!filters.dataset||x.id===filters.dataset);
  const select=(label,field,choices)=>`<label>${label}<select data-filter="${field}">${options(choices,filters[field])}</select></label>`;
  $('gallery-controls').innerHTML=`<div class="filter-bar"><label>Search scenes<input type="search" data-filter="query" value="${esc(filters.query)}" placeholder="Scene, event, region or ID"></label>
    ${select('Dataset','dataset',[['','All datasets'],...ids.map(id=>[id,datasetName(id)])])}
    ${[['Event','event'],['Region','region'],['Disaster type','type']].map(([label,f])=>{const values=distinct(scoped.map(({s})=>text(f==='type'?s.disasterType:s[f])));return values.length?select(label,f,[['',`All ${f==='type'?'types':f+'s'}`],...values.map(v=>[v,v])]):'';}).join('')}
    ${select('Destroyed share','severity',[['','Any / unknown'],['high','At least 50%'],['low','Below 50%'],['unknown','Not measured']])}
    ${select('Order','sort',[['manifest','Manifest order'],['title','Scene title A–Z']])}
    ${button('Bookmarks',`data-saved-filter aria-pressed="${filters.saved}"`)}${button('Reset','data-reset')}</div>`;
  if(keepFocus){const control=$('gallery-controls').querySelector(`[data-filter="${keepFocus}"]`);control?.focus({preventScroll:true});if(keepFocus==='query'&&start!==null)control?.setSelectionRange(start,start);}
}
function index(){
  const q=filters.query.trim().toLowerCase();
  const records=all().filter(({id,s})=>{const f=stat(s,'destroyedFraction');return (!filters.dataset||filters.dataset===id)&&(!filters.event||filters.event===text(s.event))&&(!filters.region||filters.region===text(s.region))&&(!filters.type||filters.type===text(s.disasterType))&&(!filters.severity||(filters.severity==='unknown'?f===null:f!==null&&(filters.severity==='high'?f>=.5:f<.5)))&&(!filters.saved||saved.has(key(id,s)))&&(!q||[s.id,title(s),s.region,s.event,s.disasterType,datasetName(id),roleLabel(s),...list(s.tags).filter(t=>!/^(train|val|valid|validation|test|holdout)$/i.test(t))].some(v=>text(v).toLowerCase().includes(q)));});
  if(filters.sort==='title')records.sort((a,b)=>title(a.s).localeCompare(title(b.s),undefined,{numeric:true}));
  $('index-count').textContent=`${fmt(Math.min(records.length,limit))} of ${fmt(records.length)} matching scenes`;
  $('scene-index').innerHTML=records.length?records.slice(0,limit).map(({id,s})=>`<article class="index-card"><a class="index-cover" aria-label="Inspect ${roleLabel(s)} scene: ${esc(title(s))}" href="${href('explorer',id,s)}">${picture(s)}${badge(s)}</a><div class="index-body"><div class="index-top"><span class="dataset-code">${esc(datasetName(id))}</span>${savedButton(id,s)}</div><h3><a href="${href('explorer',id,s)}">${esc(title(s))}</a></h3><p class="scene-meta">${esc(metaLine(s))}</p></div></article>`).join(''):empty('No matching scenes',filters.saved?'No bookmarked scenes match this scope.':all().length?'Try a different search or reset the filters.':`No ${scopeLabel()} scenes to show. Check collection availability above.`);
  $('more-scenes').innerHTML=records.length>limit?button(`Show ${Math.min(24,records.length-limit)} more scenes`,'data-more'):'';
}
function relevance(){
  remember($('research-briefs'));remember($('matrix'));remember($('readiness-matrix'));
  $('research-briefs').innerHTML=ids.map((id,i)=>{
    const brief=evidence?.datasets?.[id], links=list(brief?.sources).map(releaseUrl).filter(Boolean), s=scenes(id)[0];
    return `<article class="brief"><div class="overline">0${i+1} / ${esc(labels[id])}</div><h2>${esc(datasetName(id))}</h2><p>${esc(question[id])}</p><p>${s?`<a href="${href('explorer',id,s)}">Inspect ${roleLabel(s)} evidence ↗</a>`:esc(statusMessage(id))}</p>${access(id)}
      ${brief?summary('Strength, limits & sources',guide([['Strength',text(brief?.strength)],['Limitation',text(brief?.limitation)]])+`<div class="source-links">${links.map(link=>`<a href="${esc(link)}" target="_blank" rel="noopener noreferrer">${esc(new URL(link).hostname)} ↗</a>`).join('')}</div>`,`research-${id}`):readinessPanel(id,'relevance')}</article>`;
  }).join('');
  $('readiness-matrix').innerHTML=`<div class="table-wrap" tabindex="0" role="region" aria-label="MovingDrone readiness, scroll across datasets"><table class="shell-table readiness-matrix"><thead><tr><th scope="col">Evidence</th>${ids.map(id=>`<th scope="col">${esc(datasetName(id))}</th>`).join('')}</tr></thead><tbody>${Object.entries(readinessFields).map(([k,label])=>`<tr><th scope="row">${esc(label)}</th>${ids.map(id=>{const [status,detail]=readinessEntry(id,k),mem=`cap-${id}-${k}`;return `<td><details data-memory="${mem}"${disclosures.get(mem)?' open':''}><summary>${esc(status)}</summary><small>${esc(detail)}</small></details></td>`;}).join('')}</tr>`).join('')}</tbody></table></div>`;
  if(!evidence?.rows?.length){$('matrix').innerHTML=empty(evidenceError?'Evidence audit unavailable':evidence?'No audit rows supplied':'Loading evidence audit…','Capabilities are not inferred from dataset names.',evidenceError?button('Retry audit','data-retry-evidence'):'');return;}
  $('matrix').innerHTML=`<div class="table-wrap" tabindex="0" role="region" aria-label="Dataset comparison matrix, scroll horizontally on small screens"><table class="shell-table matrix-table"><thead><tr><th scope="col">Evidence</th>${legacy.map(id=>`<th scope="col">${esc(datasetName(id))}</th>`).join('')}</tr></thead><tbody>${evidence.rows.map((row,i)=>`<tr><th scope="row">${esc(row.label)}</th>${legacy.map(id=>{const [state,detail]=Array.isArray(row[id])?row[id]:['Not audited','No evidence supplied.'];const cls=/partial/i.test(state)?'partial':/^available$/i.test(state)?'available':/^derived$/i.test(state)?'derived':'unavailable',mem=`matrix-${i}-${id}`;return `<td><details data-memory="${mem}"${disclosures.get(mem)?' open':''}><summary class="evidence-status ${cls}" aria-label="${esc(`${datasetName(id)}: ${row.label}, ${state}. Show evidence.`)}">${esc(state)}</summary><small>${esc(detail)}</small></details></td>`;}).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function parse(){
  let parts;try{parts=location.hash.slice(1).split('/').map(decodeURIComponent);}catch{parts=[];}
  const [page,id,scene,intent]=parts;
  if(page==='temporal')return {page,id:id||'',scene,intent:''};
  return {page:Object.hasOwn(sections,page)||['gallery','relevance','overlap'].includes(page)?page:'gallery',id:ids.includes(id)?id:'',scene,intent:['stable','change','alignment','geometry'].includes(intent)?intent:''};
}
function selected(){
  const prev=last[route.page], id=route.id||prev?.id||(route.page==='geometry'?'aero':'xbd'), ss=scenes(id);
  const sceneId=route.scene??(!route.id&&prev?.id===id&&ss.some(r=>String(r.id)===prev.scene)?prev.scene:undefined);
  const s=sceneId!==undefined?ss.find(r=>String(r.id)===sceneId):ss[0];
  return {id,s,missing:sceneId!==undefined&&docs[id]&&!s};
}
function dispose(){
  generation++;
  if(cleanup){const prev=cleanup;cleanup=null;try{Promise.resolve(prev()).catch(console.warn);}catch(err){console.warn(err);}}
  $('viewer').replaceChildren();mountedKey='';
}
async function mount(id,s,intent){
  const k=JSON.stringify([route.page,id,s?.id??null,intent]);
  if(k===mountedKey)return;
  dispose(); mountedKey=k;const gen=generation, holder=document.createElement('div'),loading=document.createElement('div');
  holder.className='viewer-host';holder.dataset.section=route.page;holder.dataset.intent=intent;
  loading.className='load-note viewer-load';loading.setAttribute('role','status');loading.textContent='Opening scene viewer…';
  $('viewer').replaceChildren(loading,holder);
  try {
    const mod=await import(`/${id}.js`);if(gen!==generation)return;
    const release=await mod.mount(holder,s);
    if(gen!==generation){if(typeof release==='function')await release();return;}
    cleanup=typeof release==='function'?release:null;loading.remove();
  }catch(err){
    if(gen!==generation)return;
    $('viewer').innerHTML=empty('Scene viewer unavailable',`The ${datasetName(id)} viewer could not open this record. ${err.message||''}`,button('Retry scene','data-retry-view'));
  }
}
function coveragePlot(id,selectedScene){
  const ss=scenes(id), records=ss.filter(s=>stat(s,'destroyedFraction')!==null&&stat(s,'stableFootprintPct')!==null);
  if(!records.length)return '';
  const ymax=Math.max(5,Math.ceil(Math.max(...records.map(s=>stat(s,'stableFootprintPct')))/5)*5);
  const px=v=>42+v*3.72, py=v=>115-92*v/ymax;
  const points=records.map(s=>{
    const x=100*stat(s,'destroyedFraction'),y=stat(s,'stableFootprintPct'),selected=s===selectedScene;
    const caption=`${roles[s.browseSplit]} · ${title(s)}: ${x.toFixed(2)}% destroyed buildings, ${y.toFixed(2)}% no-damage footprint coverage`;
    return `<a href="${href('comparison',id,s,'stable')}" aria-label="${esc(caption)}"><title>${esc(caption)}</title><circle class="plot-hit" cx="${px(x)}" cy="${py(y)}" r="9"/><circle class="plot-dot role-${s.browseSplit}${selected?' is-current':''}" cx="${px(x)}" cy="${py(y)}" r="${selected?4.5:3.5}"/></a>`;
  }).join('');
  const plot=`<svg class="coverage-plot" viewBox="0 0 450 151" role="group" aria-label="Scene scatter plot of destroyed building share versus no-damage footprint coverage">
    <text x="14" y="12">No-damage footprint (% of chip)</text>${[0,ymax/2,ymax].map(n=>`<line x1="42" x2="414" y1="${py(n)}" y2="${py(n)}"/><text x="34" y="${py(n)+3}" text-anchor="end">${n}</text>`).join('')}
    ${[0,25,50,75,100].map(n=>`<text x="${px(n)}" y="130" text-anchor="middle">${n}</text>`).join('')}<text x="228" y="147" text-anchor="middle">Destroyed buildings (% of classified buildings)</text>${points}</svg>`;
  const legend=[...new Set(records.map(s=>s.browseSplit))].map(browseSplit=>badge({browseSplit})).join('');
  return summary('No-damage footprint vs. destroyed building share',`${plot}<div class="plot-legend">Scene split ${legend}</div><p class="note">${records.length} of ${ss.length} eligible scenes have both measures. Select a point to inspect its source pair. Vertical position measures annotated no-damage footprint coverage of the whole chip, not visually stable area. Unlabeled space is not assumed intact; scene associations do not establish causation.</p>`, 'coverage-plot');
}
function analysis(id,s){
  remember($('mode-tools'));
  const page=route.page;remember($('coverage'));$('coverage').innerHTML=page==='comparison'&&id==='xbd'?coveragePlot(id,s):'';if(page==='explorer'){$('mode-tools').replaceChildren();return;}
  const ss=scenes(id), comp=page==='comparison', candidates=comp?['destroyedFraction','damagedFootprintPct','stableFootprintPct','buildingCount','pointCount','frameCount']:['pointCount','buildingCount','adjustmentCount','pointDensity','altitudeRangeM','frameCount'];
  const available=candidates.filter(m=>ss.some(s=>stat(s,m)!==null)), rk=`${page}-${id}`, metric=available.includes(rankMetric[rk])?rankMetric[rk]:available[0];
  const band=r=>Math.min(3,Math.floor(4*stat(r,'destroyedFraction'))), activeBand=binFilter[rk];
  const measured=metric?ss.filter(s=>stat(s,metric)!==null):[], records=measured.filter(s=>metric!=='destroyedFraction'||((!threshold||stat(s,metric)>=.5)&&(activeBand==null||band(s)===activeBand))).sort((a,b)=>(stat(b,metric)-stat(a,metric))*(ascending?-1:1));
  const label=metric?metrics[metric][0]:'', change=metric==='destroyedFraction';
  const scope=change?(id==='xbd'?'Destroyed buildings / classified post-event buildings.':id==='crasar'?'Destroyed building share from the scene’s UAV annotations.':'Reported destroyed building fraction.'):metric?.endsWith('FootprintPct')?'Labeled footprint pixels / all source chip pixels. Cross-group conflicts are excluded; unlabeled area is not stable area.':metric==='pointDensity'&&id==='aero'?'Source vertices / projected convex-hull area in approximate local m². Holes are included; this is not surveyed ground sampling density.':comp?'Inventory measures describe scene coverage, not observed change.':'Counts and ranges describe the native geometry; they are not accuracy measures.';
  const story=(scene,intent,label)=>scene?`<a class="shell-btn" href="${href(page,id,scene,intent)}">${label} ${badge(scene)} ↗</a>`:'';
  const ranked=ss.filter(s=>stat(s,'destroyedFraction')!==null).sort((a,b)=>stat(a,'destroyedFraction')-stat(b,'destroyedFraction'));
  let stories='';
  if(comp&&ranked.length){stories=story(ranked[0],'stable','Least destroyed share')+(ranked.length>1?story(ranked.at(-1),'change','Most destroyed share'):'');}
  else if(s&&legacy.includes(id)){stories=page==='geometry'?story(s,'geometry','Inspect native geometry'):id==='crasar'?story(s,'alignment','Inspect source alignment'):id==='aero'?story(s,'geometry','Inspect post-event structure'):story(s,'change','Inspect visible change');}
  if(id==='crasar'){
    const has=(s,mod)=>list(s.modalities).includes(mod), multimodal=ss.find(s=>has(s,'SATELLITE')&&has(s,'UAS')), dsm=ss.find(s=>has(s,'DSM')), without=ss.find(s=>list(s.modalities).length&&!has(s,'DSM'));
    stories=comp?stories+story(multimodal,'alignment','Satellite and UAV coverage'):story(dsm,'geometry','Inspect a DSM')+story(without,'alignment','Compare an area without a DSM');
  }
  const hist=comp&&change&&measured.length?`<div class="histogram"><div class="hist-label">Destroyed share <span>· ${scopeLabel()} · ${measured.length}/${ss.length} scenes measured</span></div><div class="hist-bins">${['0–<25%','25–<50%','50–<75%','75–100%'].map((l,i)=>{const n=measured.filter(r=>band(r)===i).length;return `<button type="button" class="bin" data-bin="${i}" aria-label="${l} destroyed: ${n} ${scopeLabel()} scenes. Filter ranked scenes." aria-pressed="${activeBand===i}"${n?'':' disabled'}><i style="width:${100*n/measured.length}%"></i><span>${l}</span><strong>${n}</strong></button>`;}).join('')}</div></div>`:'';
  $('mode-tools').innerHTML=`<div class="analysis-box"><h2>${comp?'Stable World vs Changed World':'Geometry inventory'}</h2><p class="note">${esc(comp?'Select a scene by its recorded evidence. A damage class is not a stability label.':question[id])}</p><div class="story-links">${stories}</div>${hist}
    ${summary('Cross-scene ranking & filters',`${available.length?`<div class="analysis-controls"><label>Rank within ${esc(datasetName(id))}<select id="rank-metric">${options(available.map(m=>[m,metrics[m][0]]),metric)}</select></label>
      ${button(ascending?'Lowest first ↑':'Highest first ↓','data-order')}${change?button('At least 50% destroyed',`data-threshold aria-pressed="${threshold}"`):''}</div>
      <p class="note">${esc(scope)} Measured: ${fmt(measured.length)} / ${fmt(ss.length)} scenes. Showing ${Math.min(12,records.length)} of ${fmt(records.length)} qualifying records; ties retain manifest order.</p>
      <ol class="rank-list">${records.slice(0,12).map((r,i)=>`<li><a class="rank-link" href="${href(page,id,r)}"${r===s?' aria-current="true"':''}><span class="rank-no">${i+1}</span><span class="rank-name">${esc(title(r))}</span>${badge(r)}<strong>${esc(metrics[metric][1](stat(r,metric)))}</strong></a></li>`).join('')}</ol>`:'<p class="note">No eligible numeric measurements for this scope. Missing values are not ranked.</p>'}`,`rank-${page}`)}</div>`;
}
function inspect(){
  const {page}=route,{id,s,missing}=selected(),ss=scenes(id),[num,kicker,heading,intro]=sections[page];
  $('inspect-kicker').innerHTML=`${num} <i></i> ${kicker}`;$('inspect-title').textContent=heading;$('inspect-intro').textContent=intro;
  $('pick-dataset').innerHTML=options(ids.map(id=>[id,datasetName(id)]),id);
  $('pick-scene').innerHTML=options([...(s?[]:[['',missing?'Scene not found':'No scene selected']]),...ss.map(s=>[String(s.id),`${roleLabel(s)} · ${title(s)}`])],s?String(s.id):'');
  $('pick-scene').disabled=!ss.length;
  $('view-save').hidden=!s;
  if(s){const active=saved.has(key(id,s));$('view-save').textContent=active?'Bookmarked ✓':'Bookmark scene';$('view-save').setAttribute('aria-label',`${active?'Remove bookmark for':'Bookmark'} ${roleLabel(s)} scene: ${title(s)}`);$('view-save').setAttribute('aria-pressed',String(active));last[page]={id,scene:String(s.id)};}
  $('selected-context').innerHTML=s?`${badge(s)}<code>${esc(s.id)}</code><span>${esc(metaLine(s))}</span>${note(id,s)?`<span>${esc(note(id,s))}</span>`:''}<span>Protocol: ${esc(docs[id].browseProtocol)}</span>`:'';
  analysis(id,s);
  $('scene-guide').innerHTML=s?guide([['What am I seeing?',`${title(s)} · ${metaLine(s)}.`],['Browse assignment',`${roleLabel(s)} under ${docs[id].browseProtocol}.`],['Source release split (not the browse assignment)',text(s.nativeSplit)||text(s.split)],['Where did it come from?',`Record ${s.id} in ${datasetName(id)}. Consult the viewer for artifact-specific metadata.`],['Why does it matter?',question[id]],['What could go wrong?',text(evidence?.datasets?.[id]?.limitation)||'Registration, incomplete coverage and absent labels can change the interpretation. Inspect source metadata before comparing.'],['Record qualification',text(s.quality)]])+(url(s.detail)?`<div class="source-links"><a href="${esc(url(s.detail))}" target="_blank" rel="noopener">Source scene record ↗</a></div>`:''):'<p class="note">Select an eligible scene to inspect its record.</p>';
  $('collection-access').innerHTML=access(id);$('collection-readiness').innerHTML=readinessPanel(id,'inspection');
  if(!s){
    if(!missing&&id==='irma'&&docs[id]&&!docs[id].scenes.length){mount(id,null,'metadata');return;}
    dispose();$('viewer').innerHTML=empty(missing?'Scene not found':'No scene to inspect',missing?`This link is unavailable in ${scopeLabel()}. Choose an eligible scene or change the browse split.`:statusMessage(id),retry(id));return;
  }
  mount(id,s,route.intent||(page==='comparison'?'change':page==='geometry'?'geometry':'default'));
}
function render(navigation=false){
  const previous=route;route=parse();const {page}=route;
  $('gallery').hidden=page!=='gallery';$('relevance').hidden=page!=='relevance';$('temporal').hidden=page!=='temporal';$('overlap').hidden=page!=='overlap';$('inspection').hidden=!sections[page];
  document.querySelectorAll('#navigation a').forEach(a=>{if(a.dataset.page===page)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
  if(sections[page])inspect();else{if(mountedKey)dispose();if(page==='gallery'){cards();temporalCards();references();galleryControls();index();}else if(page==='temporal')openTemporal();else if(page==='overlap')overlap(all(),scopeLabel(),ids.filter(id=>!docs[id]).map(datasetName));else relevance();}
  document.title=`${sections[page]?.[2]||({gallery:'Dataset Gallery',temporal:'Temporal Imagery',overlap:'Geographic Overlap'}[page]||'Localization Relevance')} · Dataset Explorer`;
  if(navigation&&previous?.page!==page){window.scrollTo(0,page==='gallery'?galleryScroll:0);$('workspace').focus({preventScroll:true});}
}
async function openTemporal(){
  const wanted=route;
  if(!temporalReady)temporalReady=import('/temporal.js').then(m=>m.mount($('temporal-root'),{
    filter:temporalEligible,
    go:(c,s)=>{location.hash=['temporal',c,s].filter(Boolean).map(encodeURIComponent).join('/').replace(/^/,'#');}
  })).then(api=>temporalApi=api).catch(err=>{temporalReady=null;$('temporal-root').innerHTML=empty('Temporal viewer unavailable',esc(err.message||''));});
  await temporalReady;
  const k=[wanted.id,wanted.scene,browseSplit].join('|');
  if(temporalApi&&route===wanted&&k!==temporalKey){temporalKey=k;temporalApi.update(wanted.id,wanted.scene);}
}
function inventory(){
  $('inventory-status').textContent=`${Object.keys(docs).length} / ${ids.length} manifests · ${fmt(all().length)} eligible scenes`;
}
async function loadReadiness(id){
  delete readinessErrors[id];
  try{const r=await json(`/readiness/${id}.json`);if(!r.items||typeof r.items!=='object')throw Error('Invalid readiness record');readiness[id]=r;}
  catch{readinessErrors[id]=true;}
  render();
}
async function json(path){
  const res=await fetch(path,{cache:'no-cache'});if(!res.ok)throw Error(`HTTP ${res.status}`);return res.json();
}
async function load(id){
  delete failures[id];
  try{
    const m=await json(`/api/browse/${id}`);
    if(m.id!==id||typeof m.browseProtocol!=='string'||!m.browseProtocol.trim()||!Array.isArray(m.scenes))throw Error('Invalid browse inventory');
    const heldOut=v=>/^(test|hold|holdout|held[-_ ]?out)(?:$|[-_ ])/i.test(text(v));
    const eligible=m.scenes.filter(s=>s&&text(s.id)&&Object.hasOwn(roles,s.browseSplit)&&!heldOut(s.nativeSplit)&&!heldOut(s.split)).map(({releaseHeaders,...s})=>s);
    docs[id]={...m,scenes:eligible};
  }catch{delete docs[id];failures[id]=true;}
  inventory();render();
}
async function audit(){
  evidenceError=false;
  try{
    const e=await json('/evidence.json');if(!Array.isArray(e.rows))throw Error('Invalid audit');
    // The matrix describes release capabilities, not individual source scenes.
    for(const row of e.rows)for(const id of ids){
      if(Array.isArray(row[id]))row[id][1]=text(row[id][1]).replace(/(?:^|(?<=\. ))(?:The ingested |Ingested |In the ingested )[^.]*\.\s*/gi,'');
    }
    evidence=e;
  }catch{evidenceError=true;}
  render();
}
function toggleSaved(k){
  if(saved.has(k))saved.delete(k);else saved.add(k);
  try{localStorage.setItem('disaster-atlas:bookmarks',JSON.stringify([...saved]));}catch{/* Retain bookmarks in memory when storage is disabled. */}
}
document.addEventListener('input',e=>{if(e.target.dataset.filter==='query'){filters.query=e.target.value;limit=24;index();}});
document.addEventListener('change',e=>{
  const el=e.target, field=el.dataset.filter;
  if(el.id==='browse-split'){
    if(el.value!=='both'&&!Object.hasOwn(roles,el.value))return;
    browseSplit=el.value;try{sessionStorage.setItem('disaster-atlas:split',browseSplit);}catch{/* Storage is optional. */}
    filters.event=filters.region=filters.type='';limit=24;
    for(const id of ['dataset-cards','temporal-cards','scene-index','gallery-controls','more-scenes','research-briefs','pick-scene','selected-context','scene-guide','mode-tools','coverage','overlap-root']){remember($(id));$(id).replaceChildren();}
    if(route.page!=='temporal'&&temporalApi){
      temporalApi.destroy();
      const old=$('temporal-root');old.replaceWith(old.cloneNode(false));
      temporalApi=temporalReady=temporalKey=undefined;
    }
    inventory();render();return;
  }
  if(field&&field!=='query'){filters[field]=el.value;limit=24;if(field==='dataset'){filters.event=filters.region=filters.type='';galleryControls();}index();return;}
  if(el.id==='pick-dataset')location.hash=href(route.page,el.value,scenes(el.value)[0]);
  if(el.id==='pick-scene'){const {id}=selected();location.hash=href(route.page,id,{id:el.value});}
  if(el.id==='rank-metric'){const {id,s}=selected();rankMetric[`${route.page}-${id}`]=el.value;analysis(id,s);$('rank-metric')?.focus();}
});
document.addEventListener('click',e=>{
  if(route.page==='gallery'&&e.target.closest('a[href^="#"]'))galleryScroll=window.scrollY;
  const b=e.target.closest('button');if(!b)return;
  if(b.hasAttribute('data-bookmark')){const k=b.dataset.bookmark;toggleSaved(k);index();[...document.querySelectorAll('[data-bookmark]')].find(el=>el.dataset.bookmark===k)?.focus({preventScroll:true});}
  else if(b.id==='view-save'){const {id,s}=selected();if(s){toggleSaved(key(id,s));inspect();}}
  else if(b.hasAttribute('data-more')){limit+=24;index();}
  else if(b.hasAttribute('data-reset')){Object.assign(filters,initialFilters);limit=24;galleryControls();index();}
  else if(b.hasAttribute('data-saved-filter')){filters.saved=!filters.saved;limit=24;b.setAttribute('aria-pressed',String(filters.saved));index();}
  else if(b.hasAttribute('data-order')||b.hasAttribute('data-threshold')){const attr=b.hasAttribute('data-order')?'data-order':'data-threshold';if(attr==='data-order')ascending=!ascending;else threshold=!threshold;const {id,s}=selected();analysis(id,s);document.querySelector(`[${attr}]`)?.focus();}
  else if(b.hasAttribute('data-bin')){const {id,s}=selected(),rk=`${route.page}-${id}`,bin=Number(b.dataset.bin);binFilter[rk]=binFilter[rk]===bin?null:bin;threshold=false;$('mode-tools').querySelector('details').open=true;analysis(id,s);document.querySelector(`[data-bin="${bin}"]`)?.focus();}
  else if(b.dataset.retry)load(b.dataset.retry);
  else if(b.dataset.retryReadiness)loadReadiness(b.dataset.retryReadiness);
  else if(b.hasAttribute('data-retry-evidence'))audit();
  else if(b.hasAttribute('data-retry-temporal'))loadTemporal();
  else if(b.hasAttribute('data-retry-view')){dispose();inspect();}
});
window.addEventListener('hashchange',()=>render(true));
render();ids.forEach(id=>{load(id);loadReadiness(id);});audit();loadTemporal();
