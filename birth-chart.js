// Store birth details only when explicitly selected on submission.
function makeBirthChart(React){
 const h=React.createElement;
 const point=(angle,r)=>[160-r*Math.cos(angle*Math.PI/180),160+r*Math.sin(angle*Math.PI/180)];
 const button=(label,fn,cls='bc-link',disabled=false)=>h('button',{type:'button',className:cls,onClick:fn,disabled},label);
 const row=(key,value)=>h('div',{className:'bc-row',key},h('span',null,key),h('strong',null,value));
 const group=(title,rows,open=false)=>h('details',{className:'panel',open,key:title},h('summary',null,title),...rows);
 function openPoint(name){const el=document.getElementById('bc-point-'+name);if(el){let p=el.parentElement;while(p){if(p.tagName==='DETAILS')p.open=true;p=p.parentElement;}el.open=true;el.scrollIntoView({block:'center',behavior:'smooth'});}}
 function wheel(n){
   const parts=[];
   const text=([x,y],s,size=13,color='#f2d89c',name=null)=>parts.push(h('text',{x,y,fill:color,fontSize:size,textAnchor:'middle',dy:4,...(name?{role:'button',tabIndex:0,'aria-label':name,style:{cursor:'pointer'},onClick:()=>openPoint(name),onKeyDown:e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openPoint(name)}}}: {})},s));
   const line=([x1,y1],[x2,y2],stroke='#ebca8750')=>parts.push(h('line',{x1,y1,x2,y2,stroke}));
   for(const r of [151,125,81,62])parts.push(h('circle',{cx:160,cy:160,r,fill:'none',stroke:'#d6ba7955'}));
   for(let i=0;i<12;i++){
     const a=i*30-n.asc;
     line(point(a,125),point(a,151));
     text(point(a+15,138),String.fromCodePoint(0x2648+i)+'\uFE0E',17);
     const cusp=n.houses_lon?n.houses_lon[i]-n.asc:i*30;
     const next=n.houses_lon?n.houses_lon[(i+1)%12]-n.asc:(i+1)*30;
     line(point(cusp,62),point(cusp,125));
     text(point(cusp+((next-cusp+360)%360)/2,71),i+1,10);
   }
   const pos=name=>n.points[name].lon-n.asc;
   for(const [a,kind,b] of n.aspects){
     if(n.points[a]&&n.points[b])line(point(pos(a),61),point(pos(b),61),
       ['трин','секстиль'].includes(kind)?'#8bc5b990':'#e9957880');
   }
   const labels=[];
   Object.keys(n.points).forEach((name,i)=>{
     const angle=pos(name);
     const [x,y]=point(angle,82);
     parts.push(h('circle',{cx:x,cy:y,r:2,fill:'#ffe4a8'}));
     for(let j=0;j<36;j++){
       const xy=point(angle+(j%2?1:-1)*Math.floor((j+1)/2)*5, j%2?113:95);
       if(labels.every(([a,b])=>Math.hypot(a-xy[0],b-xy[1])>15)){
         labels.push(xy);line([x,y],xy);text(xy,({'Солнце':'☉','Северный узел':'☊','Южный узел':'☋','Луна':'☽','Меркурий':'☿','Венера':'♀','Марс':'♂','Юпитер':'♃','Сатурн':'♄','Уран':'♅','Нептун':'♆','Плутон':'♇','Парс Фортуны':'⊗','Лилит':'⚸','Вертекс':'Vx','Хирон':'⚷','Селена':'☾'}[name]||name.slice(0,2)),15,'#fff5d8',name);break;
       }
     }
   });
   return h('svg',{viewBox:'0 0 320 320',role:'img','aria-label':'Натальный круг. Положения приведены ниже.'},...parts);
 }
 function openExplanation(name){const el=document.getElementById('bc-explain-'+name);if(el){let p=el.parentElement;while(p){if(p.tagName==='DETAILS')p.open=true;p=p.parentElement;}el.open=true;el.scrollIntoView({block:'center',behavior:'smooth'});}}
 function graph(d){
   const coords={'Голова':[160,29],'Аджна':[160,89],'Горло':[160,149],'Джи':[160,215],'Эго':[239,247],
     'Селезёнка':[54,301],'Солнечное сплетение':[266,301],'Сакрал':[160,310],'Корень':[160,382]};
   const parts=[];
   const links=[[0,1],[1,2],[2,3],[2,4],[2,5],[2,6],[2,7],[3,4],[3,5],[3,7],[4,5],[4,6],[5,7],[5,8],[6,7],[6,8],[7,8]];
   const names=Object.keys(coords);
   for(const [i,j] of links){
     const a=names[i],b=names[j];
     const [x1,y1]=coords[a],[x2,y2]=coords[b];
     const on=d.channels.some(c=>c.includes(a)&&c.includes(b));
     const bend={'2-7':'C70 180 70 282','2-6':'Q305 172','4-5':'Q150 260'}[i+'-'+j]||'L';
     parts.push(h('path',{d:'M'+x1+' '+y1+' '+bend+' '+x2+' '+y2,fill:'none',stroke:on?'#e7c37a':'#476052',strokeWidth:on?4:1.6,...(on?{role:'button',tabIndex:0,'aria-label':a+' — '+b,style:{cursor:'pointer'},onClick:()=>{const c=d.channels.find(c=>c.includes(a)&&c.includes(b));if(c)openExplanation(c[0]+'–'+c[1]);},onKeyDown:e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();const c=d.channels.find(c=>c.includes(a)&&c.includes(b));if(c)openExplanation(c[0]+'–'+c[1]);}}}: {})}));
   }
   for(const [i,[name,[x,y]]] of Object.entries(coords).entries()){
     const on=d.defined.includes(name);
     parts.push(h('g',{transform:'translate('+x+' '+y+')',role:'button',tabIndex:0,'aria-label':name,style:{cursor:'pointer'},onClick:()=>openExplanation(name),onKeyDown:e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();openExplanation(name)}}},
       h('rect',{x:-43,y:-20,width:86,height:40,rx:13,stroke:on?'#fff1c3':'#768f79',fill:on?'#e2bf7f':'#193526'}),
       h('text',{textAnchor:'middle',fill:on?'#1e2c22':'#f3e8cd',fontSize:12,fontWeight:600},
       ...(i===6?['Солнечное','сплетение']:[name]).map((s,k)=>h('tspan',{x:0,y:i===6?k*14-3:4},s)))));
   }
   return h('svg',{viewBox:'0 0 320 412',role:'img','aria-label':'Схема связей между девятью центрами'},...parts);
 }

 const arcseconds=v=>{const t=Math.round(Math.abs(Number(v))*3600);return Math.floor(t/3600)+'°'+String(Math.floor(t/60)%60).padStart(2,'0')+'′'+String(t%60).padStart(2,'0')+'″'};
 const themes={'Солнце':'самовыражение и индивидуальность','Луна':'эмоциональные потребности и безопасность','Меркурий':'мышление и коммуникация','Венера':'близость и ценности','Марс':'инициатива и границы','Юпитер':'развитие и мировоззрение','Сатурн':'ответственность и дисциплина','Уран':'свобода и перемены','Нептун':'воображение и идеалы','Плутон':'власть и трансформация','Северный узел':'направление развития','Южный узел':'привычные реакции','Парс Фортуны':'символическое благополучие','Лилит':'скрытые желания и личные границы','Хирон':'уязвимость и осмысление опыта','Вертекс':'символически значимые встречи','Селена':'символические идеалы, этические ориентиры и поддержка'};
 const areas=['самовосприятие','ресурсы','общение','семья','творчество','работа и повседневность','партнёрство','доверие и общие ресурсы','мировоззрение','карьера','сообщества','внутренний мир'];
 const styles=['инициативу','устойчивость','любознательность','заботу','выразительность','практичность','равновесие','глубину','исследование','структуру','независимость','воображение'];
 function planetDetail(k,v,n){
 const theme=themes[k]||'символическое значение точки',sign=v.sign.split(' ')[0],style=styles['Овен Телец Близнецы Рак Лев Дева Весы Скорпион Стрелец Козерог Водолей Рыбы'.split(' ').indexOf(sign)]||'индивидуальный подход',area=areas[v.house-1]||'жизненный опыт';
 const related=n.aspects.filter(([a,t,b])=>a===k||b===k);
 const sections=[
 ['Значение положения','В астрологической традиции '+k+' связывают с темой «'+theme+'». Знак '+sign+' символически подчёркивает '+style+', а дом '+v.house+' относится к сфере «'+area+'». Это сочетание служит метафорой для размышления, а не научной оценкой личности.'],
 ['Ресурсы и самореализация','Исследуй, как тема «'+theme+'» проявляется в сфере «'+area+'». Вспомни ситуацию, где удалось проявить '+style+'. Какие конкретные навыки и обстоятельства помогли добиться результата?'],
 ['Сложности и баланс','Один и тот же подход может помогать в одних обстоятельствах и мешать в других. Проверь, когда привычные реакции становятся слишком автоматическими. '+(v.retro?'Ретроградность символически связывают с пересмотром привычек; она не означает неизбежных трудностей.':'Прямое движение не гарантирует успеха.')],
 ['Отношения','Подумай, как тема «'+theme+'» отражается в общении с близкими. Какие потребности ты выражаешь открыто? Какие ожидания стоит обсудить, вместо того чтобы предполагать, что другой человек их понимает?'],
 ['Аспекты',related.length?related.map(([a,t,b,o])=>t+' с '+(a===k?b:a)+' (орбис '+arcseconds(o)+')').join('; '):'Основные аспекты в выбранных орбисах не найдены.'],
 ['Практика самоанализа','Что совпадает с твоим опытом, а что нет? Какое небольшое действие в сфере «'+area+'» можно попробовать на этой неделе? Оцени результат по реальным событиям, а не по прогнозу.']];
 return h('details',{key:k,id:'bc-point-'+k,style:{padding:'8px 0',borderBottom:'1px solid #d6ba7930'}},h('summary',null,row(k,v.sign+(v.retro?' ℞':'')+' · '+v.house+' дом')),v.method==='uniform_7_julian_years'?h('small',null,'Условная Белая Луна: равномерный цикл 7 юлианских лет. Эпоха JD '+v.epoch_jd+', начальная долгота '+v.epoch_longitude+'°. Не астрономическое тело; значения других программ могут отличаться.'):null,...sections.map(([title,body])=>h('section',{key:title,style:{padding:'4px 8px',lineHeight:1.6}},h('h4',{style:{color:'#e7c37a'}},title),h('p',null,body))));
 }

 const explain=(key,value,body)=>h('details',{key,id:'bc-explain-'+key,style:{padding:'8px 0',borderBottom:'1px solid #d6ba7930'}},h('summary',null,row(key,value)),h('div',{style:{padding:'8px',lineHeight:1.6}},h('h4',null,'Символическая интерпретация'),h('p',null,body),h('h4',null,'Практика самоанализа'),h('p',null,'Сравни описание со своим реальным опытом. Вспомни пример, когда эта тема была важна, и пример, когда она не проявлялась. Какие решения ты можешь принять на основе фактов и собственных ценностей?')));
 const centerThemes={'Голова':'вопросы, вдохновение и давление найти ответы','Аджна':'концепции, убеждения и отношение к неопределённости','Горло':'выражение мыслей и коммуникация','Джи':'идентичность, направление и чувство принадлежности','Эго':'воля, обещания и самооценка','Селезёнка':'интуиция и ощущение безопасности','Солнечное сплетение':'эмоции и эмоциональные реакции','Сакрал':'вовлечённость и ощущение энергии','Корень':'давление, темп и отношение к стрессу'};
 const aspectThemes={'соединение':'объединение символических тем','секстиль':'возможность сотрудничества двух тем','квадрат':'напряжение между различными потребностями','трин':'согласованность и лёгкость взаимодействия','квинконс':'необходимость адаптации разных подходов','оппозиция':'поиск баланса между противоположными темами'};
 function natal(n){
   return [h('div',{className:'panel'},wheel(n),row('Солнце',n.points['Солнце'].sign),row('Луна',n.points['Луна'].sign),row('Асцендент',n.angles.ASC)),
     group('Планеты и узлы',[...Object.entries(n.points).map(([k,v])=>planetDetail(k,v,n)),...Object.entries(n.unavailable||{}).map(([k,v])=>explain(k,'Нет расчёта',v))],true),
     group('Углы и дома',[...Object.entries(n.angles).map(([k,v])=>row(k,v)),...n.houses.map((v,i)=>explain('Дом '+(i+1),v,'В астрологической традиции этот дом связан со сферой «'+areas[i]+'». Знак на его границе символически описывает подход к этой сфере. Рассмотри реальные обстоятельства, привычки и доступные ресурсы; положение дома не предсказывает события.'))]),
     group('Основные аспекты',n.aspects.map(([a,t,b,orb])=>explain(a+' · '+b,t+' '+arcseconds(orb),'В астрологической традиции '+t+' означает '+(aspectThemes[t]||'связь тем')+'. Здесь сопоставляются '+(themes[a]||a)+' и '+(themes[b]||b)+'. Орбис показывает отклонение от точного угла, а не вероятность события. Подумай, как эти темы сочетаются в конкретных ситуациях.'))),
     h('small',null,'Тропический зодиак · '+(n.house_system==='placidus'?'Плацидус':'равные дома от ASC')+' · истинные лунные узлы. ℞ обозначает ретроградность. Для аспектов указан орбис.')];
 }
 function design(d){
   return [h('div',{className:'panel'},h('h3',null,d.type+' · '+d.profile),graph(d),h('small',null,'Золотом отмечены определённые центры и их связи.'),
     explain('Стратегия',d.strategy,'В Human Design стратегия служит символическим способом осмысления инициативы и реакции на обстоятельства. Не откладывай важные решения только из-за этой трактовки.'),explain('Авторитет',d.authority,'Авторитет описывает условный способ принятия решений в этой системе. Сопоставляй его с фактами, собственными потребностями и последствиями выбора.'),explain('Определённость',d.definition,'Определённость отражает количество отдельных связанных групп центров в рассчитанной схеме, а не степень самостоятельности человека.'),d.signature?row('Подпись',d.signature):null,d.not_self?row('Тема ложного Я',d.not_self):null,d.incarnation_cross_gates?row('Ворота инкарнационного креста',d.incarnation_cross_gates.join(' / ')):null),
     group('Каналы · '+d.channels.length,d.channels.length?d.channels.map(([a,b,x,y])=>explain(a+'–'+b,x+' — '+y,'В Human Design канал соединяет темы центров: '+centerThemes[x]+' и '+centerThemes[y]+'. Оба его ворот активированы в расчёте. Рассмотри, как эти темы взаимодействуют в твоём опыте, не воспринимая канал как доказательство способности.')):[h('p',null,'Нет полностью активированных каналов')],true),
     group('Центры и активные ворота',Object.entries(d.centers).map(([k,v])=>explain(k,(d.defined.includes(k)?'Определён':v.length?'Не определён':'Открыт')+(v.length?' · '+v.join(', '):''),'В Human Design этот центр символически связывают с темами: '+centerThemes[k]+'. '+(d.defined.includes(k)?'Определённость трактуется как относительная устойчивость этой темы.':'Неопределённость трактуется как изменчивость опыта в разных обстоятельствах.')+' Это не измерение физиологии или психологическая диагностика.'))),
     ...(d.activation_details?[group('Цвет, тон и база',[
       h('small',null,'Ворота · линия · цвет · тон · база. Личность / Дизайн.'),
       ...d.activation_details.map(({body,personality,design})=>row(body,[personality,design].map(a=>[a.gate,a.line,a.color,a.tone,a.base].join('.')).join(' / ')))
     ])]:[]),
     group('Ворота и линии',[row('Планета','Личность / Дизайн'),...d.activations.map(([k,a,b])=>row(k,a.join('.')+' / '+b.join('.')))]),
     h('small',null,'Личность рассчитана на момент рождения. Дизайн — на момент, когда Солнце находилось на 88° раньше. Использованы истинные узлы.')];
 }
 const arcana=['Маг','Верховная Жрица','Императрица','Император','Иерофант','Влюблённые','Колесница','Справедливость','Отшельник','Колесо Фортуны','Сила','Повешенный','Смерть','Умеренность','Дьявол','Башня','Звезда','Луна','Солнце','Суд','Мир','Шут'];
 const arcName=n=>n+' · '+arcana[n-1];
 function matrixView(m){
   const parts=[];
   const xy=(i,r)=>[170-r*Math.cos(i*Math.PI/4),170-r*Math.sin(i*Math.PI/4)];
   const line=(a,b,color='#d5bc803f')=>parts.push(h('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:color,strokeWidth:1.3}));
   const dot=([x,y],v,r,fill='#244835',ink='#fff6dc')=>parts.push(h('g',null,
     h('circle',{cx:x,cy:y,r,fill,stroke:'#e8c683aa'}),
     h('text',{x,y,dy:4,fill:ink,textAnchor:'middle',fontSize:r>12?14:11,fontWeight:600},v)));
   for(let i=0;i<8;i++){
     line(xy(i,134),xy(i+1,134));
     line(xy(i,134),xy(i+2,134),'#d5bc80ac');
     line(xy(i,134),[170,170]);
     const [x,y]=xy(i,159);
     parts.push(h('text',{x,y,dy:4,fill:'#c2cdbd',fontSize:11,textAnchor:'middle'},i*10));
   }
   line(xy(6,84),xy(4,84),'#ecbb8b');
   m.rays.forEach((ray,i)=>ray.forEach((n,j)=>dot(xy(i,[134,106,84,53][j]),n,j?10:15,j?'#244835':'#405e40')));
   dot([170,170],m.center,20,'#ebc988','#2a291c');
   dot([191,233],m.lines['Отношения'][1],10,'#824941');
   dot([212,212],m.lines['Отношения'][2],10,'#755538');
   dot([233,191],m.lines['Деньги'][1],10,'#426553');
   const lines=o=>Object.entries(o).map(([k,v])=>row(k,Array.isArray(v)?v.join(' · '):String(v)));
   const names=['День','Мужская линия сверху','Месяц','Женская линия сверху','Год','Мужская линия снизу','Основание','Женская линия снизу'];
   return [h('div',{className:'panel'},h('h3',null,'Матрица судьбы'),
     h('svg',{viewBox:'0 0 340 340',role:'img','aria-label':'Матрица судьбы. Центр — '+m.center},...parts),
     row('Центральный аркан',arcName(m.center)),h('small',null,'По краю указан возраст. Внутри — номера арканов. Числа больше 22 сводятся суммой цифр на каждом шаге.')),
     group('Линии матрицы',lines(m.lines),true),
     group('Предназначения',Object.entries(m.purpose).map(([name,n])=>row(name,arcName(n)))),
     group('Лучи от края к центру',m.rays.map((ray,i)=>row(names[i],ray.join(' · ')))),
     group('Названия арканов',[h('small',null,'Названия символические. Например, тринадцатый аркан не предсказывает смерть.'),...arcana.map((name,i)=>row(String(i+1),name))]),
     group('Символические ряды',[h('small',null,'Физика · энергия · эмоции. Эти числа не оценивают здоровье.'),...lines(m.rows)]),
     group('Возрастные периоды',Array.from({length:8},(_,i)=>h('details',{key:i},h('summary',null,i*10+'–'+(i*10+9)+' лет'),
       ...m.ages.slice(i*10,i*10+10).map((v,j)=>row('Возраст '+(10*i+j),arcName(v))))))];
 }
 const blank={matrix:false,remember:false,day:'',clock:'',query:'',city:null,list:[],manual:false,lat:'',lon:'',zone:'',fold:'',error:'',busy:false};
 return class BirthChart extends React.Component{
   constructor(props){super(props);this.state={...blank,edit:!props.chart,hd:false,matrix:!!props.chart&&!props.chart.natal}}
   edit(recalculate=false){
     const d=this.props.birth;
     const saved=d?{remember:true,day:d.day,clock:d.clock,manual:!d.city,query:d.city?.name||'',
       lat:String(d.lat),lon:String(d.lon),zone:d.zone,fold:String(d.fold??''),
       city:d.city?{...d.city,lat:d.lat,lon:d.lon,zone:d.zone}:null}:{};
     this.setState({...blank,...saved,edit:!recalculate,confirm:false},recalculate?()=>this.submit():undefined);
   }
   async forget(){
     this.setState({busy:true,error:''});
     try{
       await this.props.request('birth-chart/forget');
       this.props.save({birth:null});
       this.setState({...blank,confirm:false});
     }catch(e){this.setState({error:e.message,busy:false})}
   }
   async search(){
     const query=this.state.query.trim();
     if(query.length<2||this.state.busy)return;
     this.setState({busy:true,error:''});
     try{
       const r=await this.props.request('birth-cities',{query});
       if(this.state.query.trim()===query)this.setState({list:r.cities,error:r.cities.length?'':'Город не найден. Попробуй другое написание или введи координаты.'});
     }catch(e){this.setState({error:e.message})}finally{this.setState({busy:false})}
   }
   async matrixOnly(){
     if(this.state.busy||!this.state.day)return;
     this.setState({busy:true,error:''});
     try{
       const r=await this.props.request('birth-chart/matrix',{day:this.state.day});
       this.props.save({chart:r.chart});
       this.setState({...blank,edit:false,matrix:true,hd:false,confirm:false});
       window.scrollTo(0,0);
     }catch(e){this.setState({error:e.message,busy:false})}
   }
   async submit(remove=false){
     const s=this.state;
     if(s.busy)return;
     const place=s.manual?{lat:Number(s.lat),lon:Number(s.lon),zone:s.zone.trim()}:s.city;
     if(!remove&&(!s.day||!s.clock||!place||!place.zone||(s.manual&&(!s.lat.trim()||!s.lon.trim()||!(Math.abs(place.lat)<90&&Math.abs(place.lon)<=180))))){
       this.setState({error:'Укажи дату, точное время и место рождения.'});return;
     }
     this.setState({busy:true,error:''});
     try{
       const r=await this.props.request(remove?'birth-chart/delete':'birth-chart',remove?{}:{
         remember:this.props.memory&&s.remember,city_id:place.id,city_name:place.name,day:s.day,clock:s.clock,lat:place.lat,lon:place.lon,zone:place.zone,fold:s.fold===''?null:Number(s.fold)});
       this.props.save({chart:r.chart,birth:r.birth||null});
       this.setState({...blank,edit:remove,confirm:false,hd:false});
       window.scrollTo(0,0);
     }catch(e){this.setState({error:e.message,busy:false})}
   }
   render(){
     const s=this.state,c=this.props.chart,d=this.props.birth;
     const field=(label,key,type='text',placeholder='')=>h('label',null,label,h('input',{type,value:s[key],placeholder,
       disabled:s.busy,autoComplete:'off',onChange:e=>this.setState({[key]:e.target.value,error:'',fold:'',...(key==='query'?{city:null,list:[]}:{})})}));
     const error=s.error?h('p',{role:'alert'},s.error):null;
     if(!s.edit&&c)return h('section',{className:'content bc'},
       c.natal?h('div',{className:'bc-tabs three'},button('Натальная карта',()=>this.setState({hd:false,matrix:false}),!s.matrix&&!s.hd?'active':''),button('Бодиграф',()=>this.setState({hd:true,matrix:false}),!s.matrix&&s.hd?'active':''),button('Матрица',()=>this.setState({matrix:true}),s.matrix?'active':'')):null,
       ...((s.matrix||!c.natal)?(c.matrix?matrixView(c.matrix):[h('div',{className:'panel bc-fields'},h('h3',null,'Матрица судьбы'),
         h('small',null,'Укажи ту же дату рождения, что и для карт. Сохраним только расчёт.'),
         field('Дата рождения','day','date'),button('Рассчитать матрицу',()=>this.matrixOnly(),'primary',s.busy||!s.day))]):s.hd?design(c.hd):natal(c.natal)),
       h('small',null,'Для самопознания. Интерпретации не имеют научного подтверждения.'),
       button('Обсудить с Кришем',this.props.chat,'primary'),
       d?h('div',{className:'panel'},h('h3',null,'Данные рождения'),
         row('Дата',d.day.split('-').reverse().join('.')),row('Время',d.clock),
         row(d.city?'Город':'Координаты',d.city?d.city.name+' · '+d.city.country:d.lat+', '+d.lon),
         row('Часовой пояс',d.zone),
         this.props.enabled&&this.props.memory?button(s.busy?'Подожди…':'Пересчитать по сохранённым данным',()=>this.edit(true),'bc-link',s.busy):null,
         s.confirm==='forget'?h('div',null,'Удалить данные рождения и оставить карты?',button('Да, удалить данные',()=>this.forget(),'bc-link',s.busy),button('Отмена',()=>this.setState({confirm:false}))):button('Забыть данные рождения',()=>this.setState({confirm:'forget'}))):null,
       this.props.enabled?button(d?'Изменить данные и пересчитать карты':c.natal?'Пересчитать карты':'Изменить дату или добавить карты',()=>this.edit(),'bc-link',s.busy):h('small',null,'Для пересчёта включи режим на главной странице.'),
       s.confirm===true?h('div',{className:'panel'},d?'Удалить все карты и данные рождения?':'Удалить все расчёты из профиля?',button('Удалить все расчёты',()=>this.submit(true),'bc-link',s.busy),button('Отмена',()=>this.setState({confirm:false}))):button('Удалить карты',()=>this.setState({confirm:true})),error);
     return h('section',{className:'content bc'},h('div',{className:'panel bc-fields'},h('h3',null,'Данные рождения'),
       h('small',null,'Укажи местное время рождения. Даже несколько минут могут изменить асцендент или линию профиля.'),
       field('Дата рождения','day','date'),
       !c||!c.natal?button('Рассчитать только матрицу',()=>this.matrixOnly(),'secondary',s.busy||!s.day):null,
       !c||!c.natal?h('small',null,'Для матрицы сохраняется только расчёт. Для всех трёх карт заполни поля ниже.'):null,
       field('Время рождения','clock','time'),
       ...(s.manual?[field('Широта','lat','number','55.75'),field('Долгота','lon','number','37.62'),field('Часовой пояс IANA','zone','text','Europe/Moscow')]:
       [field('Город рождения','query','text','Например, Москва'),
        s.city?h('strong',null,s.city.name+' · '+s.city.country+' · '+s.city.zone):button(s.busy?'Подожди…':'Найти город',()=>this.search(),'secondary',s.busy||s.query.trim().length<2),
        ...s.list.map(v=>button(v.name+' · '+v.country+' · '+v.zone+' ('+v.lat.toFixed(2)+', '+v.lon.toFixed(2)+')',()=>this.setState({city:v,list:[],error:'',fold:''}),'bc-choice'))]),
       button(s.manual?'Выбрать город':'Ввести координаты вручную',()=>this.setState({manual:!s.manual,error:'',fold:''}),'bc-link',s.busy),
       h('small',null,'Города от 15 000 жителей · ',h('a',{href:'https://www.geonames.org/',target:'_blank',rel:'noopener noreferrer'},'GeoNames'),' · ',h('a',{href:'https://creativecommons.org/licenses/by/4.0/',target:'_blank',rel:'noopener noreferrer'},'CC BY 4.0'))),
       error,
       (s.error.includes('дважды')||s.fold!=='')?h('label',null,'Время при переводе часов',h('select',{value:s.fold,onChange:e=>this.setState({fold:e.target.value,error:''})},h('option',{value:''},'Выбери вариант'),h('option',{value:'0'},'Первый раз'),h('option',{value:'1'},'Второй раз'))):null,
       this.props.memory?h('label',{className:'bc-remember'},
         h('input',{type:'checkbox',checked:s.remember,disabled:s.busy,onChange:e=>this.setState({remember:e.target.checked})}),
         h('span',null,'Запомнить дату, время и место рождения',
           h('small',null,'Криш сможет учитывать возраст и поздравить тебя в день рождения. Дата, время и город передаются сервису диалога в чате и новых звонках, даже когда режим карт выключен.'))):null,
       d&&!s.remember?h('small',null,'При сохранении прежние данные рождения будут удалены.'):null,
       h('small',null,'Расчёт бесплатный. Карты сохраняются в профиле и передаются сервису диалога при включённом режиме. Данные рождения и карты можно удалить.'),
       button(s.busy?'Подожди…':c?'Пересчитать все карты':'Рассчитать и сохранить',()=>this.submit(),'primary',s.busy),
       c?button('Вернуться к картам',()=>this.setState({...blank,edit:false,matrix:!c.natal}),'bc-link',s.busy):null);
   }
 };
}
