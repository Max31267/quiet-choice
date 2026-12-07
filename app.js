'use strict';
const labels={free:'Свободно',occupied:'Занято',review:'На проверке',unavailable:'Недоступно',unknown:'Неизвестно'},types={plot:'Участок',niche:'Ниша'};
const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let places=[],selected=null,view='map';
async function api(path,body){const r=await fetch(path,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});const data=await r.json();if(!r.ok)throw Error(data.error||'Сервис временно недоступен. Повторите позже.');return data;}
function error(e){$('#error').textContent=e.message;$('#error').hidden=false;}
function badge(p){return `<span class="badge ${p.status}">${labels[p.status]}</span>`;}
// Survey-style coordinates for the fictional site. Within each row, each pair
// marks the centre of one place in numerical order.
const sectorPlans = {
  'А': [
    [[213,210],[258,203],[309,191],[354,183],[401,169],[450,161]],
    [[232,255],[277,247],[324,236],[374,225],[420,216],[469,204]],
    [[245,304],[295,290],[344,282],[394,269],[443,262],[484,249]],
    [[263,354],[309,343],[358,333],[410,322],[458,310],[500,299]],
  ],
  'Б': [
    [[633,151],[678,164],[726,178],[772,193],[821,203],[866,219]],
    [[613,199],[660,213],[709,225],[754,240],[802,254],[850,267]],
    [[602,245],[647,259],[697,274],[746,287],[790,299],[835,313]],
    [[584,293],[632,308],[679,320],[725,335],[769,347],[817,362]],
  ],
};
const parcelShapes = [
  'polygon(9% 3%,90% 0%,100% 91%,3% 100%)',
  'polygon(0% 6%,99% 0%,95% 100%,5% 93%)',
  'polygon(6% 0%,100% 9%,97% 98%,0% 100%)',
  'polygon(8% 2%,94% 0%,100% 100%,0% 91%)',
];

function mapPoint(place) {
  const row = sectorPlans[place.sector]?.[place.row - 1];
  const col = place.number - (place.row - 1) * 6 - 1;
  const point = row?.[col];
  if (!point) return null;
  const [x, y] = point;
  const [ax, ay] = row[Math.max(0, col - 1)];
  const [bx, by] = row[Math.min(row.length - 1, col + 1)];
  const niche = place.type === 'niche';
  return {
    x, y, angle: Math.atan2(by - ay, bx - ax) * 180 / Math.PI,
    width: niche ? 30 + place.number % 3 * 2 : 35 + place.number % 4 * 3,
    height: niche ? 21 : 29 + place.number % 3 * 3,
    shape: (place.number + place.row) % parcelShapes.length,
  };
}

function mapLandscape() {
  const perimeter = 'M105 150 L182 103 L429 68 L582 66 L896 117 L991 176 L986 366 L909 456 L798 518 L606 539 L464 518 L285 516 L205 481 L151 405 L104 294 L87 207Z';
  const mainWalk = 'M522 568 L519 508 Q522 478 539 451 Q562 415 551 375 L496 152 Q478 94 496 69';
  const sideWalks = 'M152 159 L182 214 L226 405 Q247 455 290 470 L504 450 M571 98 L909 185 L923 222 L869 423 L819 458 L574 441';
  return `<svg class="plan-landscape" viewBox="0 0 1080 600" aria-hidden="true">
    <defs>
      <pattern id="cemetery-wood" width="17" height="19" patternUnits="userSpaceOnUse">
        <path d="M4 5h2m-1-1v2m6 7h2m-1-1v2" stroke="#9eac96" stroke-width=".8" opacity=".54"/>
      </pattern>
      <path id="memorial-road" d="M-25 561 Q223 535 403 555 Q541 569 750 560 L1100 526"/>
      <path id="outer-road" d="M-15 436 Q27 399 48 349 L46 258 Q42 187 89 116 L142 77 L402 35 L598 34 L932 79 L1055 144 L1100 227"/>
      <path id="service-road" d="M934 552 L987 491 L1017 397 L1074 350 L1100 347"/>
    </defs>
    <path d="M0 0h1080v600H0z" fill="#eeefeb"/>
    <path d="M0 0 H311 L171 38 L76 86 L0 187Z M831 0 H1080 V119 L964 70Z M0 474 L97 422 L169 499 L0 531Z" fill="#dbe4d4"/>
    <g fill="#e6e5df" stroke="#d3d4ce" stroke-width="1">
      <path d="M4 259 L35 246 L40 332 L4 363Z M64 95 L149 53 L220 42 L217 25 L105 34 L25 79Z M958 427 L990 381 L1016 384 L992 461 L967 483Z M1007 486 L1037 428 L1080 430 V504 L1051 514Z"/>
      <path d="M2 588 L175 561 L182 600 H0Z M208 568 L350 571 L349 600 H202Z M709 580 L865 561 L871 600 H712Z M903 558 L1055 545 L1080 563 V600 H910Z"/>
    </g>
    <g fill="none" stroke="#d3d5ce" stroke-width="1">
      <path d="M39 285 L1 302 M40 313 L1 331 M122 44 L131 66 M163 34 L170 54 M966 438 L1000 451 M1003 413 L974 404 M1020 472 L1078 464 M35 582 L39 600 M84 574 L87 600 M132 568 L138 600 M250 570 L250 600 M304 570 L301 600 M756 573 L760 600 M813 568 L816 599 M967 553 L970 600 M1015 550 L1020 600"/>
    </g>
    <g fill="none" stroke-linejoin="round">
      <use href="#outer-road" stroke="#cdd1cb" stroke-width="17"/><use href="#outer-road" stroke="#fdfdfa" stroke-width="14"/>
      <use href="#service-road" stroke="#cdd1cb" stroke-width="15"/><use href="#service-road" stroke="#fdfdfa" stroke-width="12"/>
      <use href="#memorial-road" stroke="#c4c9c4" stroke-width="30"/><use href="#memorial-road" stroke="#fcfcfa" stroke-width="26"/>
      <use href="#memorial-road" stroke="#d9ddd7" stroke-width="1" stroke-dasharray="10 9"/>
    </g>
    <g fill="#d2d3cd" stroke="#b8bdb6" stroke-width="1">
      <path d="M6 277 L25 271 L31 288 L10 295Z M10 314 L29 310 L33 327 L13 334Z M51 583 L68 580 L70 595 L53 598Z M100 576 L121 572 L124 592 L104 596Z M225 581 H245 V594 H225Z M321 578 H343 V597 H321Z M774 583 L795 579 L799 595 H777Z M921 566 L944 563 L947 579 L923 584Z M1040 474 L1065 471 V490 L1044 494Z M1037 445 L1054 438 L1063 451 L1044 459Z M149 42 L164 36 L171 49 L154 55Z"/>
    </g>
    <path d="${perimeter}" fill="#e6ebe2" stroke="#8f9e8e" stroke-width="1.5"/>
    <g fill="url(#cemetery-wood)" stroke="#c0cbb9" stroke-width=".9">
      <path d="M102 154 L178 112 L411 76 L480 73 L479 104 L202 152 L149 181 L164 263 L203 407 L246 468 L309 501 L284 510 L210 475 L153 397 L109 287 L91 205Z"/>
      <path d="M517 70 L586 73 L893 123 L983 178 L979 355 L904 452 L801 511 L626 530 L596 506 L785 483 L855 441 L923 366 L955 198 L884 153 L619 111 L532 104Z"/>
      <path d="M258 411 L328 397 L402 400 L497 373 L512 427 L421 452 L318 456 L279 442Z M599 369 L683 390 L738 404 L828 404 L808 449 L735 466 L646 457 L611 436Z"/>
    </g>
    <g fill="#f3f4ed" stroke="#a9b5a6" stroke-width="1.1">
      <path d="M170 181 L471 134 L527 316 L254 388 L226 380 L190 270Z"/>
      <path d="M611 126 L900 209 L834 395 L568 315 L581 240Z"/>
    </g>
    <g fill="none" stroke-linecap="round" stroke-linejoin="round">
      <path d="${mainWalk}" stroke="#c8cec5" stroke-width="24"/><path d="${mainWalk}" stroke="#fbfcf9" stroke-width="21"/>
      <path d="${sideWalks}" stroke="#cdd3c9" stroke-width="9"/><path d="${sideWalks}" stroke="#fafbf8" stroke-width="7"/>
      <path d="M192 238 L287 221 L384 201 L469 182 M212 284 L305 267 L398 246 L478 225 M229 335 L322 314 L413 293 L494 274 M597 171 L686 197 L791 225 L895 256 M587 220 L679 246 L780 275 L880 302 M571 266 L663 292 L765 320 L863 348" stroke="#e1e4dc" stroke-width="6"/>
      <path d="M256 402 L367 383 L513 357 M563 345 L682 384 L819 421 M557 436 L605 481" stroke="#bfc9bb" stroke-width="1.2" stroke-dasharray="4 3"/>
    </g>
    <path d="M557 485 H639 V523 H557Z" fill="#e2e4df" stroke="#b5beb5"/>
    <path d="M565 486v11m11-11v11m11-11v11m11-11v11m11-11v11m11-11v11m11-11v11m-66 15v11m11-11v11m11-11v11m11-11v11m11-11v11m11-11v11m11-11v11" fill="none" stroke="#fff" stroke-width="1"/>
    <path d="M650 475 L689 473 L695 504 L655 509Z" fill="#c6c8c0" stroke="#969e94"/>
    <path d="M497 534 L510 533 M529 533 L544 533" stroke="#78877a" stroke-width="2.5"/>
    <g class="plan-labels">
      <text x="284" y="146" transform="rotate(-11 284 146)" class="plan-sector-name">СЕКТОР А</text>
      <text x="709" y="139" transform="rotate(16 709 139)" class="plan-sector-name">СЕКТОР Б</text>
      <text x="535" y="276" transform="rotate(76 535 276)" text-anchor="middle">Центральная аллея</text>
      <text x="566" y="508">Парковка</text><text x="706" y="493">Администрация</text>
      <text x="538" y="543">Главный вход</text>
      <text><textPath href="#memorial-road" startOffset="20%">Мемориальный проезд</textPath></text>
      <text><textPath href="#outer-road" startOffset="42%">Лесная улица</textPath></text>
      <text x="185" y="462" transform="rotate(-8 185 462)">Лесополоса</text>
      <text x="1032" y="31" text-anchor="middle">С</text>
      <path d="M1032 38 l-6 18 6-4 6 4z" fill="#405149"/>
    </g>
  </svg>`;
}

function renderMap(filtered) {
  const listed = new Set(filtered.map(place => place.id));
  const plots = places.map(place => {
    const point = mapPoint(place);
    if (!point) return '';
    const position = ' data-point="'+point.x+','+point.y+','+point.angle+','+point.width+','+point.height+','+point.shape+'"';
    if (!listed.has(place.id)) return '<span class="plan-plot plan-dimmed"'+position+' aria-hidden="true"></span>';
    return '<button class="place plan-plot '+place.status+'"'+position+' data-id="'+place.id+
      '" aria-pressed="'+(selected?.id===place.id)+'" aria-label="Сектор '+esc(place.sector)+', ряд '+place.row+', место '+place.number+', '+labels[place.status]+
      '" title="'+labels[place.status]+' · ряд '+place.row+' · место '+place.number+'">'+place.number+'</button>';
  }).join('');
  const unplaced = filtered.filter(place => !mapPoint(place)).length;
  return '<div class="plan-map">'+mapLandscape()+plots+'</div>'+
    (unplaced ? '<p class="plan-message">Мест без координат на схеме: '+unplaced+'. <button type="button" class="text-button" data-open-place-list>Показать список</button></p>' : '')+
    (!filtered.length ? '<p class="plan-message">Подходящих мест нет. Измените фильтры.</p>' : '');
}

function render(){const filtered=places.filter(p=>['sector','row','status','type'].every(k=>!$('#'+k).value||String(p[k])===$('#'+k).value));$('#count').textContent=`Показано мест: ${filtered.length} из ${places.length}`;
if(view==='list')$('#places').innerHTML=filtered.map(p=>`<button class="list-item" data-id="${p.id}" aria-pressed="${selected?.id===p.id}"><span>Сектор ${esc(p.sector)} · ряд ${p.row} · № ${p.number}<br><small>${types[p.type]}</small></span>${badge(p)}</button>`).join('');
else $('#places').innerHTML=renderMap(filtered);
$('#places').classList.toggle('is-plan',view==='map');
const listShortcut = $('#places [data-open-place-list]');
if (listShortcut) listShortcut.onclick = () => {
  $('#list-view').click();
  $('#list-view').focus();
};
for (const plot of $('#places').querySelectorAll('[data-point]')) {
  const [x,y,angle,width,height,shape] = plot.dataset.point.split(',').map(Number);
  plot.style.left = (x/10.8)+'%';
  plot.style.top = (y/6)+'%';
  plot.style.setProperty('--angle',angle+'deg');
  plot.style.width = (width/10.8)+'%';
  plot.style.height = (height/6)+'%';
  plot.style.setProperty('--footprint',parcelShapes[shape]);
}
if(view==='list'&&!filtered.length)$('#places').innerHTML='<p class="muted">Мест с такими параметрами нет. Измените фильтры.</p>';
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
