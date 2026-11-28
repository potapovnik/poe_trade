const $=id=>document.getElementById(id);
document.querySelectorAll(".preset-actions button").forEach(button=>{
 const currentWidth=button.getBoundingClientRect().width;
 button.style.width=`${Math.ceil(currentWidth*1.2)}px`;
 button.style.flex="0 0 auto";
});
const fields=["league","poesessid","item_name","item_type","category","rarity","status","sort","ilvl_min","ilvl_max","price_min","price_max","price_currency","purchase_mode","quality_min","quality_max","level_min","level_max","scan_name","scan_price","scan_currency","result_limit","req_lvl_min","req_lvl_max","req_str_min","req_str_max","req_dex_min","req_dex_max","req_int_min","req_int_max","map_tier_min","map_tier_max","map_packsize_min","map_packsize_max","map_magic_monsters_min","map_magic_monsters_max","map_iir_min","map_iir_max","map_rare_monsters_min","map_rare_monsters_max","map_revives_min","map_revives_max","map_bonus_min","map_bonus_max","map_gold_min","map_gold_max","map_experience_min","map_experience_max","ultimatum_hint","gem_level_min","gem_level_max","gem_sockets_min","gem_sockets_max","area_level_min","area_level_max","stack_size_min","stack_size_max","sanctum_gold_min","sanctum_gold_max","unidentified_tier_min","unidentified_tier_max","identified","fractured_item","corrupted","sanctified","twice_corrupted","mutated","veiled","desecrated","crafted","foreseeing","mirrored"];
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
 // First handle localized grammatical branches (if/elif with brace forms).
 if(/<<(?:if|elif):|<(?:if|elif):/i.test(original)){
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
 // GGG localization strings can contain marker-only tags such as <<setMS>><<setM>><<setS>>.
 // These are grammar metadata, not part of the item name. Strip them and keep the readable text.
 const stripped=original
   .replace(/<<[^>]*>>/g," ")
   .replace(/<[^>]*>/g," ")
   .replace(/[{}]/g," ")
   .replace(/\s+/g," ").trim();
 return stripped || original;
}
function showItemName(raw){return cleanItemName(raw)}
const CURRENCY_LABELS_RU={chaos:"Сфера хаоса",exalted:"Сфера возвышения",divine:"Божественная сфера",regal:"Сфера царей",annul:"Сфера отмены"};
const RARITY_LABELS_RU={normal:"Обычный",magic:"Волшебный",rare:"Редкий",unique:"Уникальный"};
function showPrice(value){
 return String(value??"").replace(/\b(chaos|exalted|divine|regal|annul)\b/gi,code=>CURRENCY_LABELS_RU[code.toLowerCase()]||code);
}
function refreshCategoryOptions(){const el=$("category"), keep=el.value;el.innerHTML='<option value="">Любая категория</option>'+dictionary.categories.map(x=>`<option value="${esc(x.value)}">${esc(x.label)}</option>`).join("");el.value=keep}
let itemHistory=[];
function updateSuggestions(){
 const names=new Set(itemHistory);for(const group of dictionary.item_groups)for(const entry of group.entries||[])names.add(entry.label);
 $("itemSuggestions").innerHTML=[...names].filter(Boolean).slice(0,500).map(x=>`<option value="${esc(x)}"></option>`).join("");
 const bases=new Set();for(const group of dictionary.item_groups)for(const entry of group.entries||[])bases.add(entry.base);
 $("baseSuggestions").innerHTML=[...bases].filter(Boolean).slice(0,800).map(x=>`<option value="${esc(x)}"></option>`).join("");
}
let matchingStats=[], activeStatOption=-1, selectedStatId="";
function statOptionText(stat){return `${stat.label} — ${stat.category||""}`}
function normalizeStatSearch(value){
 return String(value||"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLocaleLowerCase().trim();
}
function refreshStatOptions(){
 const q=normalizeStatSearch($("statSearch").value);
 const popup=$("statSuggestions");
 const isFocused=document.activeElement===$("statSearch");
 const stats=Array.isArray(dictionary.stats)?dictionary.stats:[];
 matchingStats=stats.filter(x=>{
   const label=normalizeStatSearch(x.label);
   const category=normalizeStatSearch(x.category);
   return !q||label.includes(q)||category.includes(q);
 }).slice(0,40);
 activeStatOption=-1;
 selectedStatId="";
 $("statSearch").setAttribute("aria-expanded",String(isFocused));
 popup.innerHTML=matchingStats.length?matchingStats.map((x,i)=>`<button type="button" class="stat-suggestion" role="option" aria-selected="false" data-stat-index="${i}"><span>${esc(x.label)}</span><small>${esc(x.category||"")}</small></button>`).join(""):`<div class="stat-no-results">${stats.length?"Совпадений в справочнике нет":"Справочник модификаторов ещё не загружен"}</div>`;
 popup.hidden=!isFocused;
}

// Numeric search controls: clamp entered values to 0..5,000,000. Keep the lot limit's own minimum/step.
const NUMERIC_FILTER_MAX = 5000000;
document.querySelectorAll('input[type="number"]').forEach(input=>{
  if(input.id==='result_limit') return;
  input.min='0'; input.max=String(NUMERIC_FILTER_MAX);
  input.addEventListener('input',()=>{
    if(input.value==='') return;
    const n=Number(input.value);
    if(Number.isFinite(n)){ if(n<0) input.value='0'; else if(n>NUMERIC_FILTER_MAX) input.value=String(NUMERIC_FILTER_MAX); }
  });
  input.addEventListener('blur',()=>{ if(input.value==='') input.value='0'; });
});

document.addEventListener("input",e=>{const input=e.target;if(!(input instanceof HTMLInputElement)||input.type!=="number"||input.id==="result_limit")return;const raw=input.value;if(raw==="")return;const n=Number(raw);if(Number.isFinite(n)){if(n<0)input.value="0";else if(n>NUMERIC_FILTER_MAX)input.value=String(NUMERIC_FILTER_MAX);}});

function renderStats(){const host=$("selectedStats");if(!selectedStats.length){host.innerHTML='<span class="hint">Добавьте модификаторы, если нужны дополнительные условия.</span>';return}host.innerHTML=selectedStats.map((x,i)=>`<div class="stat-row" data-index="${i}"><div class="stat-name" title="${esc(x.text)}">${esc(x.text)}</div><select data-key="group" aria-label="Группа модификатора"><option value="and" ${x.group==='and'?'selected':''}>И</option><option value="or" ${x.group==='or'?'selected':''}>ИЛИ</option><option value="not" ${x.group==='not'?'selected':''}>НЕ</option></select><label>От<input data-key="min" aria-label="Минимальное значение" type="number" min="0" max="5000000" step="any" value="${esc(x.min??'')}"></label><label>До<input data-key="max" aria-label="Максимальное значение" type="number" min="0" max="5000000" step="any" value="${esc(x.max??'')}"></label><button class="danger" data-remove="${i}" aria-label="Удалить модификатор">×</button></div>`).join("")}
$("selectedStats").addEventListener("change",e=>{const row=e.target.closest("[data-index]");if(!row)return;const x=selectedStats[Number(row.dataset.index)];x[e.target.dataset.key]=e.target.value});
$("selectedStats").addEventListener("click",e=>{const b=e.target.closest("[data-remove]");if(!b)return;selectedStats.splice(Number(b.dataset.remove),1);renderStats()});
function addSelectedStat(){
 const found=dictionary.stats.find(x=>x.id===selectedStatId);
 if(!found){toast("Выберите модификатор из подсказок.");return}
 if(selectedStats.some(x=>x.id===found.id)){toast("Этот модификатор уже добавлен.");return}
 selectedStats.push({id:found.id,text:found.label,group:"and",min:"",max:""});
 $("statSearch").value="";
 $("statSuggestions").hidden=true;
 $("statSearch").setAttribute("aria-expanded","false");
 selectedStatId="";
 refreshStatOptions();
 renderStats();
}
function chooseStatSuggestion(index){
 const found=matchingStats[index];
 if(!found)return;
 selectedStatId=found.id;
 $("statSearch").value=statOptionText(found);
 $("statSuggestions").hidden=true;
 $("statSearch").setAttribute("aria-expanded","false");
}
$("addStat").addEventListener("click",addSelectedStat);
$("statSuggestions").addEventListener("pointerdown",e=>{const option=e.target.closest("[data-stat-index]");if(option){e.preventDefault();chooseStatSuggestion(Number(option.dataset.statIndex))}});
$("statSearch").addEventListener("keydown",e=>{
 if(e.key==="ArrowDown"||e.key==="ArrowUp"){
   if($("statSuggestions").hidden||!matchingStats.length)return;
   e.preventDefault();
   const step=e.key==="ArrowDown"?1:-1;
   activeStatOption=activeStatOption<0?(step>0?0:matchingStats.length-1):(activeStatOption+step+matchingStats.length)%matchingStats.length;
   $("statSuggestions").querySelectorAll("[data-stat-index]").forEach((el,i)=>{const active=i===activeStatOption;el.classList.toggle("active",active);el.setAttribute("aria-selected",String(active))});
 }else if(e.key==="Enter"){
   e.preventDefault();
   if(selectedStatId){addSelectedStat();return}
   if(matchingStats.length)chooseStatSuggestion(activeStatOption>=0?activeStatOption:0);
 }else if(e.key==="Escape"){
   $("statSuggestions").hidden=true;
   $("statSearch").setAttribute("aria-expanded","false");
 }
});
$("statSearch").addEventListener("input",refreshStatOptions);
$("statSearch").addEventListener("focus",refreshStatOptions);
$("statSearch").addEventListener("blur",()=>setTimeout(()=>{
 if(!document.activeElement.closest?.(".stat-suggestions")){
   $("statSuggestions").hidden=true;
   $("statSearch").setAttribute("aria-expanded","false");
 }
},180));
$("showSession").addEventListener("change",e=>$("poesessid").type=e.target.checked?"text":"password");
$("saveSession").addEventListener("click",async()=>{const r=await window.pywebview.api.save_session($("poesessid").value);if(!r.ok)toast(r.error);else toast(r.message)});
$("loginPoE").addEventListener("click",async()=>{const b=$("loginPoE");b.disabled=true;b.textContent="Открываю авторизацию…";try{const r=await window.pywebview.api.open_poe_login();if(!r.ok)toast(r.error||"Не удалось открыть окно входа");else toast("Войдите на официальном сайте PoE в открывшемся окне. После входа сессия сохранится автоматически.")}catch(e){toast("Ошибка авторизации: "+e.message)}finally{b.disabled=false;b.textContent="Авторизация"}});

$("item_name").addEventListener("input",syncItemTypeFromName);
$("item_name").addEventListener("change",syncItemTypeFromName);
$("item_name").addEventListener("input",()=>{if(!$("scan_name").dataset.userEdited)$("scan_name").value=$("item_name").value});
$("item_name").addEventListener("change",()=>{const v=$("item_name").value.trim();if(v){itemHistory=[v,...itemHistory.filter(x=>x!==v)].slice(0,100);localStorage.setItem("poe2_item_history",JSON.stringify(itemHistory));updateSuggestions()}});
try{itemHistory=JSON.parse(localStorage.getItem("poe2_item_history")||"[]")}catch{}
$("scan_name").addEventListener("input",()=>{$("scan_name").dataset.userEdited="1"});
async function refreshLicense(){try{const r=await window.pywebview.api.get_license_info();$("deviceFingerprint").value=r.fingerprint||"";const st=$("licenseStatus");st.textContent=r.licensed?"Активирована":"Не активирована · функции поиска заблокированы";st.classList.toggle("active",!!r.licensed);if(r.message&&r.licensed)st.title=r.message;}catch(e){$("licenseStatus").textContent="Не удалось проверить лицензию"}}
$("licenseRefresh").addEventListener("click",refreshLicense);
$("copyFingerprint").addEventListener("click",async()=>{const r=await window.pywebview.api.copy_text($("deviceFingerprint").value);if(r.ok)toast("ID устройства скопирован.");else toast(r.error||"Не удалось скопировать.")});
$("activateLicense").addEventListener("click",async()=>{
 const btn=$("activateLicense");const key=$("licenseKey").value.trim();if(!key){toast("Введите лицензионный ключ");return}
 btn.disabled=true;const old=btn.textContent;btn.textContent="Проверка…";
 const started=performance.now();try{
  if(window.pywebview?.api?.debug_log)await window.pywebview.api.debug_log("license activation requested; key omitted");
  const r=await window.pywebview.api.activate_license(key);
  if(!r.ok)throw Error(r.error||"Активация не удалась");
  toast(r.message);$("licenseKey").value="";await refreshLicense();
  if(window.pywebview?.api?.debug_log)await window.pywebview.api.debug_log(`license activation completed in ${(performance.now()-started).toFixed(0)}ms; success`);
 }catch(e){toast(e.message||String(e));if(window.pywebview?.api?.debug_log)await window.pywebview.api.debug_log(`license activation failed after ${(performance.now()-started).toFixed(0)}ms: ${String(e.message||e).slice(0,250)}`)}
 finally{btn.disabled=false;btn.textContent=old}
});
async function loadDictionaries(){const b=$("refreshDictionaries");if(b)b.disabled=true;try{const r=await window.pywebview.api.get_dictionaries();if(!r.ok)throw Error(r.error);dictionary=r;const league=$("league"),keep=league.value;league.innerHTML=[...new Set([keep,...r.leagues].filter(Boolean))].map(x=>`<option>${esc(x)}</option>`).join("");league.value=keep||"Forbidden Rites";refreshCategoryOptions();refreshStatOptions();updateSuggestions();toast(`Справочники загружены: ${r.categories.length} категорий, ${r.stats.length} модификаторов.`)}catch(e){toast("Не удалось загрузить справочники: "+e.message)}finally{if(b)b.disabled=false}}
$("refreshDictionaries").addEventListener("click",loadDictionaries);
function clearSearchFilters(){
 const panel=$("search-panel")||document.querySelector(".search-panel");
 if(panel)panel.querySelectorAll("input,select").forEach(el=>{
   if(["league","poesessid","result_limit"].includes(el.id))return;
   if(el.tagName==="SELECT")el.selectedIndex=0;else el.value="";
   if(el.id==="item_type")delete el.dataset.autoResolved;
 });
 selectedStats=[];renderStats();
 const scanName=$("scan_name");if(scanName)delete scanName.dataset.userEdited;
 // Clear automation's target text too; keep its default price/currency for convenience.
 if($("scan_name"))$("scan_name").value="";
 if($("scan_price"))$("scan_price").value="10";
 if($("scan_currency"))$("scan_currency").selectedIndex=0;
 if($("statSearch"))$("statSearch").value="";
 refreshStatOptions();
 if($("lotsBody"))$("lotsBody").innerHTML="";
 if($("sellersBody"))$("sellersBody").innerHTML="";
 if($("lotsCount"))$("lotsCount").textContent="0";
 if($("sellersCount"))$("sellersCount").textContent="0";
 if($("searchStatus"))$("searchStatus").textContent="Фильтры очищены. Готов к поиску.";
}
$("clearFilters").addEventListener("click",clearSearchFilters);
function normalizeDetailText(value){
 const text=String(value??"").trim().replace(/[\[\]]/g,"").replace(/\s+/g," ");
 if(!text)return "";
 // API compact strings often encode a localized modifier and its value in brackets.
 // Convert "Русское название [значение]" to "Русское название: значение".
 const raw=String(value??"").trim().replace(/\s+/g," ");
 const bracketMatch=raw.match(/^(.+?)\s*\[([^\]]+)\]\s*$/);
 if(bracketMatch)return `${bracketMatch[1].trim()}: ${bracketMatch[2].trim()}`;
 // Remove stray brackets and add a colon after a leading localized label when the value follows.
 return text.replace(/^([А-Яа-яЁё][А-Яа-яЁё\s%+-]{1,80})\s+(?=(?:\+|-)?\d)/u,"$1: ");
}
function formatDetailList(list){return Array.isArray(list)?list.filter(Boolean).map(v=>`<li>${esc(normalizeDetailText(v))}</li>`).join(""):""}
function showItemDetails(lot){
 const d=lot.item_details||{};
 const sections=[
  ["Описание",d.description?[d.description]:[]],
  ["Свойства",d.properties||[]],
  ["Требования",d.requirements||[]],
  ["Встроенные свойства",d.implicit_mods||[]],
  ["Дополнительные свойства",d.explicit_mods||[]],
  ["Зачарования",d.enchantments||[]],
  ["Свойства мастера",d.crafted_mods||[]],
  ["Расколотые свойства",d.fractured_mods||[]]
 ];
 const visible=sections.filter(([title,items])=>items&&items.length);
 const body=visible.map(([title,items])=>`<section class="item-detail-section"><h3>${esc(title)}</h3><ul>${formatDetailList(items)}</ul></section>`).join("");
 const flags=[d.corrupted?"Осквернён":"",d.mirrored?"Отзеркален":""].filter(Boolean).join(" · ");
 $("itemModalTitle").textContent=showItemName(lot.display_name||lot.name)||"Предмет";
 const rarity=d.rarity?RARITY_LABELS_RU[String(d.rarity).toLowerCase()]||d.rarity:"";
 $("itemModalMeta").textContent=[d.base_type,d.type_line,rarity?`Редкость: ${rarity}`:"",lot.ilvl?`Уровень предмета: ${lot.ilvl}`:"",lot.price?`Цена: ${showPrice(lot.price)}`:"",flags].filter(Boolean).join(" · ").replace(/[\[\]]/g,"");
 $("itemModalContent").innerHTML=body||`<p class="muted">Дополнительные характеристики в ответе API отсутствуют.</p>`;
 $("itemModal").classList.add("open");
}
function closeItemModal(){ $("itemModal").classList.remove("open"); }
$("itemModalClose").addEventListener("click",closeItemModal);
$("itemModal").addEventListener("click",e=>{if(e.target===$("itemModal"))closeItemModal()});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeItemModal()});
function renderSearchResult(r){window.currentLots=r.lots||[];$("lotsBody").innerHTML=(r.lots||[]).map((x,i)=>`<tr><td class="item-name-cell" title="${esc(x.name)}"><span>${esc(showItemName(x.display_name||x.name))}</span><button class="item-info" data-lot="${i}" title="Характеристики предмета" aria-label="Характеристики предмета">ⓘ</button></td><td>${esc(x.ilvl)}</td><td>${esc(showPrice(x.price))}</td><td>${esc(x.seller)}</td></tr>`).join("");$("sellersBody").innerHTML=(r.sellers||[]).map(x=>`<tr><td class="seller-name">${esc(x.name)}</td><td>${x.count}</td><td>${esc(showPrice(x.min_price))}</td><td><button class="travel ${x.token_available?"":"token-missing"}" data-seller="${esc(x.name)}" ${x.token_available?"":"disabled title=\"Токен не получен\""}>Перейти в убежище</button></td></tr>`).join("");$("lotsCount").textContent=(r.lots||[]).length;$("sellersCount").textContent=(r.sellers||[]).length;$("sellerSpinner").classList.toggle("active",!!r.running);$("searchStatus").textContent=r.status||`Лотов: ${r.loaded||0}. Продавцов: ${(r.sellers||[]).length}. Токенов: ${r.tokens||0}/${(r.sellers||[]).length}. ID поискового API: ${r.received_ids||0} из ${r.total||0}.`;if(r.warning)toast(r.warning)}
$("lotsBody").addEventListener("click",e=>{const b=e.target.closest("[data-lot]");if(!b)return;const lot=window.currentLots?.[Number(b.dataset.lot)];if(lot)showItemDetails(lot)});
$("searchBtn").addEventListener("click",async()=>{const btn=$("searchBtn");btn.disabled=true;$("lotsBody").innerHTML="";$("sellersBody").innerHTML="";$("lotsCount").textContent="0";$("sellersCount").textContent="0";try{const api=window.pywebview?.api;if(!api)throw Error("Python API WebView ещё не готов. Закрой и заново открой приложение.");let wanted=Math.max(10,Number($("result_limit").value)||100);wanted=Math.ceil(wanted/10)*10;$("result_limit").value=wanted;const data=formData();if(typeof api.start_search==="function"&&typeof api.get_search_progress==="function"){const started=await api.start_search(data);if(!started.ok)throw Error(started.error);$("searchStatus").textContent=`Поиск запущен. Запрошено лотов: ${wanted}.`;while(true){await new Promise(resolve=>setTimeout(resolve,120));const r=await api.get_search_progress();if(r.error)throw Error(r.error);renderSearchResult(r);if(r.done){if(r.received_ids<wanted)toast(`Запрошено ${wanted}, но Search API вернул только ${r.received_ids} ID из ${r.total}.`);break}}}else if(typeof api.search==="function"){console.warn("[API compatibility] start_search missing; using synchronous api.search fallback",Object.keys(api));$("searchStatus").textContent="Поиск выполняется (резервный режим)…";const r=await api.search(data);if(!r.ok)throw Error(r.error||"Search API returned an error");renderSearchResult(r);}else{const methods=Object.keys(api||{}).join(", ");throw Error(`Метод поиска недоступен. API методы: ${methods||"не определены"}`)}}catch(e){console.error("[Search error]",e);toast(e.message||String(e));$("searchStatus").textContent="Ошибка поиска"}finally{btn.disabled=false}});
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
 if(event==="session_captured"){
   toast("Авторизация завершена: POESESSID сохранён.");
 }
 if(event==="automation_status"){
   $("automationStatus").textContent=payload.message;
   if(payload.done){
     automationRunning=false;
     $("automationBtn").textContent="Запустить автоматизацию";
   }
 }
};
window.addEventListener("pywebviewready",async()=>{
 const mark=async(m)=>{console.log("[STARTUP] "+m);try{await window.pywebview.api.debug_log("UI startup: "+m)}catch(e){console.error("[STARTUP LOG ERROR]",e)}};
 await mark("pywebviewready event received");
 const refreshButton=$("refreshDictionaries");
 const licenseRefreshButton=$("licenseRefresh");
 if(refreshButton&&licenseRefreshButton){
  const refreshStyle=getComputedStyle(refreshButton),licenseStyle=getComputedStyle(licenseRefreshButton);
  const links=[...document.querySelectorAll('link[rel="stylesheet"]')].map(link=>link.href).join(",");
  await mark(`UI diagnostic revision=${location.hash}; CSS=${links}; refresh=${refreshStyle.color}/${refreshStyle.fontSize}/${refreshStyle.width}x${refreshStyle.height}; update=${licenseStyle.fontSize}/${licenseStyle.width}x${licenseStyle.height}`);
 }
 else await mark("UI diagnostic failed: refresh button missing");
 try{await mark("refreshLicense begin");await refreshLicense();await mark("refreshLicense done")}catch(e){await mark("refreshLicense FAILED: "+(e?.stack||e));toast("Ошибка лицензии: "+e.message)}
 try{await mark("get_saved_session begin");const saved=await window.pywebview.api.get_saved_session();await mark("get_saved_session done");if(saved.ok&&saved.value){$("poesessid").value=saved.value;await mark("session populated (value hidden)")}}catch(e){await mark("get_saved_session FAILED: "+(e?.stack||e))}
 try{await mark("loadDictionaries begin");await loadDictionaries();await mark("loadDictionaries done")}catch(e){await mark("loadDictionaries FAILED: "+(e?.stack||e))}
 try{await mark("loadPresets begin");await loadPresets();await mark("loadPresets done")}catch(e){await mark("loadPresets FAILED: "+(e?.stack||e))}
 await mark("startup sequence completed");
});
