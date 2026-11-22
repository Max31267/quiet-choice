'use strict';
const labels={free:'Свободно',occupied:'Занято',review:'На проверке',unavailable:'Недоступно',unknown:'Неизвестно'},types={plot:'Участок',niche:'Ниша'};
const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let places=[],selected=null,view='map';
async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const data=await r.json();if(!r.ok)throw Error(data.error||'Сервис временно недоступен. Повторите позже.');return data;}
function error(e){$('#error').textContent=e.message;$('#error').hidden=false;}
function badge(p){return `<span class="badge ${p.status}">${labels[p.status]}</span>`;}
function render(){const filtered=places.filter(p=>['sector','row','status','type'].every(k=>!$('#'+k).value||String(p[k])===$('#'+k).value));$('#count').textContent=`Показано мест: ${filtered.length} из ${places.length}`;
const button=p=>`<button class="place ${p.status}" data-id="${p.id}" aria-pressed="${selected?.id===p.id}" aria-label="Сектор ${esc(p.sector)}, ряд ${p.row}, место ${p.number}: ${labels[p.status]}"><strong>${p.number}</strong><small>${labels[p.status]}</small></button>`;
if(view==='list')$('#places').innerHTML=filtered.map(p=>`<button class="list-item" data-id="${p.id}" aria-pressed="${selected?.id===p.id}"><span>Сектор ${esc(p.sector)} · ряд ${p.row} · № ${p.number}<br><small>${types[p.type]}</small></span>${badge(p)}</button>`).join('');
else $('#places').innerHTML=[...new Set(filtered.map(p=>p.sector))].map(sector=>`<section class="sector-group"><h3 class="sector-title">Сектор ${esc(sector)}</h3>${[...new Set(filtered.filter(p=>p.sector===sector).map(p=>p.row))].map(row=>`<div class="place-row"><span class="row-label">Ряд ${row}</span>${places.filter(p=>p.sector===sector&&p.row===row).map(p=>filtered.includes(p)?button(p):'<span aria-hidden="true"></span>').join('')}</div>`).join('')}</section>`).join('');
if(!filtered.length)$('#places').innerHTML='<p class="muted">Мест с такими параметрами нет. Измените фильтры.</p>';
$('#places').querySelectorAll('[data-id]').forEach(b=>b.onclick=()=>openPlace(Number(b.dataset.id)));}
async function openPlace(id){try{selected=await api('/api/places/'+id);
$('#places').querySelectorAll('[data-id]').forEach(button=>{
  button.setAttribute('aria-pressed',String(Number(button.dataset.id)===selected.id));
});
const p=selected;$('#detail').innerHTML=`${badge(p)}<p class="eyebrow">СЕКТОР ${esc(p.sector)} / РЯД ${p.row}</p><h2>Место № ${p.number}</h2><dl class="facts"><div><dt>Тип</dt><dd>${types[p.type]}</dd></div><div><dt>Размеры, Д × Ш</dt><dd>${p.length_cm&&p.width_cm?`${p.length_cm} × ${p.width_cm} см`:'Не указаны'}</dd></div><div><dt>Сверка карточки</dt><dd>${esc(p.verified_at||'Не выполнена')}</dd></div><div><dt>Размеры подтверждены</dt><dd>${p.dimensions_verified?'Да, учебные данные':'Нет'}</dd></div></dl><h3>Соседние места</h3><div class="neighbors">${p.neighbors.map(n=>`<span class="${n.status}">№ ${n.number} · ${labels[n.status]}</span>`).join('')||'Нет опубликованных соседних карточек'}</div><p class="small">Без имён и сведений о захороненных.</p><h3>Предварительная проверка</h3><p class="small">Габариты в сантиметрах. Не заменяет очный замер.</p><div class="dimensions"><label>Длина, см<input id="length" type="number" min="1" max="1000" step="0.1" inputmode="decimal"></label><label>Ширина, см<input id="width" type="number" min="1" max="1000" step="0.1" inputmode="decimal"></label></div><button class="secondary" id="check">Сравнить размеры</button><p id="check-result" class="result" role="status" hidden></p>${['occupied','unavailable'].includes(p.status)?'<p class="result">Заявка недоступна: выберите другое место.</p>':`<form id="apply"><h3>Запросить проверку места</h3><p class="small">Контакт нужен только для ответа. На учебном стенде вводите вымышленные данные.</p><label>Контакт для ответа<input name="contact" required minlength="5" maxlength="120" placeholder="demo@example.test"></label><label>Канал ответа<select name="channel"><option value="email">Электронная почта</option><option value="phone">Телефон</option></select></label><label class="consent"><input type="checkbox" required><span>Это учебная заявка, она не закрепляет место. Введены вымышленные данные.</span></label><button class="primary" type="submit">Отправить учебную заявку</button><p class="small" id="apply-status" role="status"></p></form>`}`;
const checkResult=$('#check-result');
let checkVersion=0;
function clearCheck(){
  checkVersion+=1;
  checkResult.hidden=true;
  checkResult.textContent='';
}
$('#length').addEventListener('input',clearCheck);
$('#width').addEventListener('input',clearCheck);
$('#check').onclick=async()=>{
  clearCheck();
  const version=checkVersion;
  let message;
  try{
    const result=await api('/api/check',{place_id:p.id,...dimensions(true)});
    message=result.message;
  }catch(e){
    message=e.message;
  }
  if(version===checkVersion){
    checkResult.textContent=message;
    checkResult.hidden=false;
  }
};
if($('#apply'))$('#apply').onsubmit=async event=>{event.preventDefault();const form=event.currentTarget,submit=form.querySelector('button');try{const size=dimensions(false);submit.disabled=true;const r=await api('/api/applications',{place_id:p.id,contact:form.contact.value,channel:form.channel.value,...size});form.innerHTML=`<div class="success"><h3>Заявка сохранена</h3><strong>${esc(r.number)}</strong><p>Статус: Ожидает проверки</p><p>Ключ просмотра: <code>${esc(r.token)}</code></p><button class="secondary" type="button" id="save-receipt">Скачать номер и ключ</button><p>Сохраните ключ для просмотра статуса. Заявка не закрепляет место.</p></div>`;$('#save-receipt').onclick=()=>{const url=URL.createObjectURL(new Blob([`Тихий выбор — учебная заявка\nНомер: ${r.number}\nКлюч: ${r.token}\nСтатус: Ожидает проверки\nЗаявка не закрепляет место.`],{type:'text/plain;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=r.number+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};}catch(e){$('#apply-status').textContent=e.message;submit.disabled=false;}};
if(innerWidth<801)$('#detail').scrollIntoView({block:'start'});
}catch(e){error(e);}}
function dimensions(required){const l=$('#length'),w=$('#width');if(!l.value&&!w.value&&!required)return{};if(!l.value||!w.value||!l.checkValidity()||!w.checkValidity())throw Error('Укажите оба размера: от 1 до 1000 см.');return{length_cm:Number(l.value),width_cm:Number(w.value)};}
['sector','row','status','type'].forEach(k=>$('#'+k).onchange=render);$('#reset').onclick=()=>{['sector','row','status','type'].forEach(k=>$('#'+k).value='');render();};
for(const v of ['map','list'])$('#'+v+'-view').onclick=()=>{view=v;for(const x of ['map','list'])$('#'+x+'-view').setAttribute('aria-pressed',String(x===v));render();};
$('#track-form').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;try{const r=await api('/api/track',{number:f.number.value.trim(),token:f.token.value.trim()});$('#track-result').textContent=`${r.number}: ${r.status_label}. ${r.reason||''}${r.alternative?' Альтернатива: '+r.alternative:''} Заявка не закрепляет место.`;}catch(err){$('#track-result').textContent=err.message;}};
async function init(){try{places=await api('/api/places');for(const k of ['sector','row'])for(const value of [...new Set(places.map(p=>p[k]))]){const o=document.createElement('option');o.value=value;o.textContent=value;$('#'+k).append(o);}render();}catch(e){$('#count').textContent='Схема недоступна';error(new Error('Не удалось загрузить схему. Запустите start.cmd и откройте http://127.0.0.1:8765. Контакт оператора пока не настроен.'));}}init();
