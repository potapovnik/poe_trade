const $=id=>document.getElementById(id);
const fields=["league","poesessid","item_name","item_type","category","rarity","status","sort","ilvl_min","ilvl_max","price_min","price_max","price_currency","purchase_mode","quality_min","quality_max","level_min","level_max","scan_name","scan_price","scan_currency","result_limit"];
let dictionary={leagues:[],item_groups:[],categories:[],stats:[]}, selectedStats=[], presets={};
function resolveItemType(value){
 const needle=String(value??"").trim().toLocaleLowerCase();
 if(!needle)return "";
 for(const group of dictionary.item_groups||[])for(const entry of group.entries||[]){
   if(String(entry.label||"").trim().toLocaleLowerCase()===needle || String(entry.base||"").trim().toLocaleLowerCase()===needle)return String(entry.base||entry.label||"").trim();
 }
 return "";
}
function syncItemTypeFromName(){
 const resolved=resolveItemType($("item_name").value);
 if(resolved){$("item_type").value=resolved;$("item_type").dataset.autoResolved="1";}
 else if($("item_type").dataset.autoResolved==="1"){$("item_type").value="";delete $("item_type").dataset.autoResolved;}
}
function formData(){syncItemTypeFromName();const d={};fields.forEach(k=>d[k]=$(k)?.value??"");d.stats=selectedStats.map(x=>({...x}));return d}
function toast(msg){const t=$("toast");t.textContent=msg;t.classList.add("show");setTimeout(()=>t.classList.remove("show"),4200)}
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function cleanItemName(raw){
 const original=String(raw??"").trim();
 if(!original)return "";
 // PoE item localization can contain several grammatical branches:
 // <<if:M>>{Злой}<elif:F>{Злая}<elif:N>{Злое} контроль.
 // For a compact table use the first (masculine/default) form exactly once,
 // then append the common text after the final branch.
 if(/<<(?:set|if|elif):|<(?:set|if|elif):/i.test(original)){
   const forms=[...original.matchAll(/\{([^{}]*)\}/g)];
   if(forms.length){
     const first=forms[0][1].trim();
     const last=forms[forms.length-1];
     const commonSuffix=original.slice(last.index+last[0].length)
       .replace(/<<?\/?(?:if|elif|set):?[^>]*>?/gi," ")
       .replace(/[{}<>]/g," ").replace(/\s+/g," ").trim();
     const result=[first,commonSuffix].filter(Boolean).join(" ").replace(/\s+/g," ").trim();
     if(result)return result;
   }
 }
 // Some API/localization strings may use a single brace-wrapped name.
 const simple=original.match(/\{([^{}]+)\}/);
 if(simple && /<<|<\/?(?:if|elif|set)/i.test(original))return simple[1].trim();
 return original.replace(/\s+/g," ");
}
function showItemName(raw){return cleanItemName(raw)}
function refreshCategoryOptions(){const el=$("category"), keep=el.value;el.innerHTML='<option value="">Любая категория</option>'+dictionary.categories.map(x=>`<option value="${esc(x.value)}">${esc(x.label)}</option>`).join("");el.value=keep}
let itemHistory=[];
function updateSuggestions(){
 const names=new Set(itemHistory);for(const group of dictionary.item_groups)for(const entry of group.entries||[])names.add(entry.label);
 $("itemSuggestions").innerHTML=[...names].filter(Boolean).slice(0,2000).map(x=>`<option value="${esc(x)}"></option>`).join("");
 const bases=new Set();for(const group of dictionary.item_groups)for(const entry of group.entries||[])bases.add(entry.base);
 $("baseSuggestions").innerHTML=[...bases].filter(Boolean).slice(0,3000).map(x=>`<option value="${esc(x)}"></option>`).join("");
}
function refreshStatOptions(){const q=$("statSearch").value.trim().toLocaleLowerCase();const list=dictionary.stats.filter(x=>!q||x.label.toLocaleLowerCase().includes(q)||x.category.toLocaleLowerCase().includes(q)).slice(0,700);$("statChoice").innerHTML='<option value="">Выберите модификатор…</option>'+list.map(x=>`<option value="${esc(x.id)}">${esc(x.label)}  [${esc(x.category)}]</option>`).join("")}
function renderStats(){const host=$("selectedStats");if(!selectedStats.length){host.innerHTML='<span class="hint">Добавьте модификаторы, если нужны дополнительные условия.</span>';return}host.innerHTML=selectedStats.map((x,i)=>`<div class="stat-row" data-index="${i}"><div class="stat-name" title="${esc(x.text)}">${esc(x.text)}</div><select data-key="group"><option value="and" ${x.group==='and'?'selected':''}>AND</option><option value="or" ${x.group==='or'?'selected':''}>OR</option><option value="not" ${x.group==='not'?'selected':''}>NOT</option></select><label>От<input data-key="min" type="number" step="any" value="${esc(x.min??'')}"></label><label>До<input data-key="max" type="number" step="any" value="${esc(x.max??'')}"></label><button class="danger" data-remove="${i}">×</button></div>`).join("")}
$("selectedStats").addEventListener("change",e=>{const row=e.target.closest("[data-index]");if(!row)return;const x=selectedStats[Number(row.dataset.index)];x[e.target.dataset.key]=e.target.value});
$("selectedStats").addEventListener("click",e=>{const b=e.target.closest("[data-remove]");if(!b)return;selectedStats.splice(Number(b.dataset.remove),1);renderStats()});
$("addStat").addEventListener("click",()=>{const id=$("statChoice").value;const found=dictionary.stats.find(x=>x.id===id);if(!found)return;if(selectedStats.some(x=>x.id===id)){toast("Этот модификатор уже добавлен.");return}selectedStats.push({id,text:found.label,group:"and",min:"",max:""});renderStats()});
$("statSearch").addEventListener("input",refreshStatOptions);
$("showSession").addEventListener("change",e=>$("poesessid").type=e.target.checked?"text":"password");
$("saveSession").addEventListener("click",async()=>{const r=await window.pywebview.api.save_session($("poesessid").value);if(!r.ok)toast(r.error);else toast(r.message)});

$("item_name").addEventListener("input",syncItemTypeFromName);
$("item_name").addEventListener("change",syncItemTypeFromName);
$("item_name").addEventListener("input",()=>{if(!$("scan_name").dataset.userEdited)$("scan_name").value=$("item_name").value});
$("item_name").addEventListener("change",()=>{const v=$("item_name").value.trim();if(v){itemHistory=[v,...itemHistory.filter(x=>x!==v)].slice(0,100);localStorage.setItem("poe2_item_history",JSON.stringify(itemHistory));updateSuggestions()}});
try{itemHistory=JSON.parse(localStorage.getItem("poe2_item_history")||"[]")}catch{}
$("scan_name").addEventListener("input",()=>{$("scan_name").dataset.userEdited="1"});
async function loadDictionaries(){const b=$("refreshDictionaries");if(b)b.disabled=true;try{const r=await window.pywebview.api.get_dictionaries();if(!r.ok)throw Error(r.error);dictionary=r;const league=$("league"),keep=league.value;league.innerHTML=[...new Set([keep,...r.leagues].filter(Boolean))].map(x=>`<option>${esc(x)}</option>`).join("");league.value=keep||"Forbidden Rites";refreshCategoryOptions();refreshStatOptions();updateSuggestions();toast(`Справочники загружены: ${r.categories.length} категорий, ${r.stats.length} модификаторов.`)}catch(e){toast("Не удалось загрузить справочники: "+e.message)}finally{if(b)b.disabled=false}}
$("refreshDictionaries").addEventListener("click",loadDictionaries);
function renderSearchResult(r){$("lotsBody").innerHTML=(r.lots||[]).map(x=>`<tr><td class="item-name-cell" title="${esc(x.name)}">${esc(showItemName(x.display_name||x.name))}</td><td>${esc(x.ilvl)}</td><td>${esc(x.price)}</td><td>${esc(x.seller)}</td></tr>`).join("");$("sellersBody").innerHTML=(r.sellers||[]).map(x=>`<tr><td class="seller-name">${esc(x.name)}</td><td>${x.count}</td><td>${esc(x.min_price)}</td><td><button class="travel ${x.token_available?"":"token-missing"}" data-seller="${esc(x.name)}" ${x.token_available?"":"disabled title=\"Токен не получен\""}>Travel to Hideout</button></td></tr>`).join("");$("lotsCount").textContent=(r.lots||[]).length;$("sellersCount").textContent=(r.sellers||[]).length;$("sellerSpinner").classList.toggle("active",!!r.running);$("searchStatus").textContent=r.status||`Лотов: ${r.loaded||0}. Продавцов: ${(r.sellers||[]).length}. Токенов: ${r.tokens||0}/${(r.sellers||[]).length}. ID Search API: ${r.received_ids||0} из ${r.total||0}.`;if(r.warning)toast(r.warning)}
$("searchBtn").addEventListener("click",async()=>{const btn=$("searchBtn");btn.disabled=true;$("lotsBody").innerHTML="";$("sellersBody").innerHTML="";$("lotsCount").textContent="0";$("sellersCount").textContent="0";let pollTimer=null;try{let wanted=Math.max(10,Number($("result_limit").value)||100);wanted=Math.ceil(wanted/10)*10;$("result_limit").value=wanted;const started=await window.pywebview.api.start_search(formData());if(!started.ok)throw Error(started.error);$("searchStatus").textContent=`Поиск запущен. Запрошено лотов: ${wanted}.`;while(true){await new Promise(resolve=>setTimeout(resolve,120));const r=await window.pywebview.api.get_search_progress();if(r.error)throw Error(r.error);renderSearchResult(r);if(r.done){if(r.received_ids<wanted)toast(`Запрошено ${wanted}, но Search API вернул только ${r.received_ids} ID из ${r.total}.`);break}}}catch(e){toast(e.message);$("searchStatus").textContent="Ошибка поиска"}finally{btn.disabled=false}});
$("sellersBody").addEventListener("click",async e=>{const b=e.target.closest("[data-seller]");if(!b||b.disabled)return;const cfg={name:$("scan_name").value.trim(),max_price:Number($("scan_price").value),currency:$("scan_currency").value.toLowerCase()};try{const r=await window.pywebview.api.travel(b.dataset.seller,cfg);if(!r.ok)throw Error(r.error);toast(r.message)}catch(err){toast(err.message)}});
let automationRunning=false;
$("automationBtn").addEventListener("click",async()=>{
 const b=$("automationBtn");
 if(automationRunning){
   const r=await window.pywebview.api.stop_automation();
   if(!r.ok)toast(r.message||"Автоматизация не запущена.");
   return;
 }
 b.disabled=true;
 automationRunning=true;
 b.textContent="Остановить автоматизацию (F6)";
 try{
   const r=await window.pywebview.api.start_automation(formData());
   if(!r.ok)throw Error(r.error);
   $("automationStatus").textContent=r.message||"Автоматизация запущена.";
 }catch(e){
   automationRunning=false;
   b.textContent="Запустить автоматизацию";
   toast(e.message);
 }
 finally{b.disabled=false}
});
$("savePreset").addEventListener("click",async()=>{const name=$("presetName").value.trim();const r=await window.pywebview.api.save_preset(name,formData());if(!r.ok)toast(r.error);else{toast("Пресет сохранён");$("presetName").value="";await loadPresets();selectPreset(name)}});
async function loadPresets(){const r=await window.pywebview.api.load_presets();if(!r.ok){toast(r.error);return}presets=r.presets||{};const names=Object.keys(presets).sort((a,b)=>a.localeCompare(b));$("presetsList").innerHTML=names.map(n=>`<button class="preset-item" role="option" data-preset="${esc(n)}">${esc(n)}</button>`).join("");if(names.length)$("presetsList").querySelector(".preset-item")?.classList.add("selected")}
function selectPreset(name){const p=presets[name];if(!p)return;Object.keys(p).forEach(k=>{if($(k)&&k!=="poesessid"&&k!=="stats")$(k).value=p[k]??""});$("scan_name").value=p.item_name||"";$("scan_name").dataset.userEdited="";selectedStats=(p.stats||[]).map(x=>({...x}));renderStats();document.querySelectorAll(".preset-item").forEach(b=>b.classList.toggle("selected",b.dataset.preset===name));toast(`Пресет «${name}» выбран.`)}
$("presetsList").addEventListener("click",e=>{const b=e.target.closest("[data-preset]");if(b)selectPreset(b.dataset.preset)});
$("applyPreset")?.addEventListener("click",()=>{const b=document.querySelector(".preset-item.selected");if(!b){toast("Сначала выберите пресет в списке.");return}selectPreset(b.dataset.preset)});
$("deletePreset")?.addEventListener("click",async()=>{const b=document.querySelector(".preset-item.selected");if(!b){toast("Сначала выберите пресет в списке.");return}const name=b.dataset.preset;if(!confirm(`Удалить пресет «${name}»?`))return;const r=await window.pywebview.api.delete_preset(name);if(!r.ok){toast(r.error);return}await loadPresets();toast(`Пресет «${name}» удалён.`)});
window.appEvents=(event,payload)=>{
 if(event==="automation_status"){
   $("automationStatus").textContent=payload.message;
   if(payload.done){
     automationRunning=false;
     $("automationBtn").textContent="Запустить автоматизацию";
   }
 }
};
window.addEventListener("pywebviewready",async()=>{const saved=await window.pywebview.api.get_saved_session();if(saved.ok&&saved.value)$("poesessid").value=saved.value;await loadDictionaries();await loadPresets()});
