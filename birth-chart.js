// Store birth details only when explicitly selected on submission.
function makeBirthChart(React){
 const h=React.createElement;
 const point=(angle,r)=>[160-r*Math.cos(angle*Math.PI/180),160+r*Math.sin(angle*Math.PI/180)];
 const button=(label,fn,cls='bc-link',disabled=false)=>h('button',{type:'button',className:cls,onClick:fn,disabled},label);
 const row=(key,value)=>h('div',{className:'bc-row',key},h('span',null,key),h('strong',null,value));
 const group=(title,rows,open=false)=>h('details',{className:'panel',open,key:title},h('summary',null,title),...rows);
 function wheel(n){
   const parts=[];
   const text=([x,y],s,size=13,color='#f2d89c')=>parts.push(h('text',{x,y,fill:color,fontSize:size,textAnchor:'middle',dy:4},s));
   const line=([x1,y1],[x2,y2],stroke='#ebca8750')=>parts.push(h('line',{x1,y1,x2,y2,stroke}));
   for(const r of [151,125,81,62])parts.push(h('circle',{cx:160,cy:160,r,fill:'none',stroke:'#d6ba7955'}));
   for(let i=0;i<12;i++){
     const a=i*30-n.asc;
     line(point(a,125),point(a,151));
     text(point(a+15,138),String.fromCodePoint(0x2648+i)+'\uFE0E',17);
     line(point(i*30,62),point(i*30,125));
     text(point(i*30+15,71),i+1,10);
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
         labels.push(xy);line([x,y],xy);text(xy,['☉','☊','☋','☽','☿','♀','♂','♃','♄','♅','♆','♇'][i],15,'#fff5d8');break;
       }
     }
   });
   return h('svg',{viewBox:'0 0 320 320',role:'img','aria-label':'Натальный круг. Положения приведены ниже.'},...parts);
 }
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
     parts.push(h('path',{d:'M'+x1+' '+y1+' '+bend+' '+x2+' '+y2,fill:'none',stroke:on?'#e7c37a':'#476052',strokeWidth:on?4:1.6}));
   }
   for(const [i,[name,[x,y]]] of Object.entries(coords).entries()){
     const on=d.defined.includes(name);
     parts.push(h('g',{transform:'translate('+x+' '+y+')'},
       h('rect',{x:-43,y:-20,width:86,height:40,rx:13,stroke:on?'#fff1c3':'#768f79',fill:on?'#e2bf7f':'#193526'}),
       h('text',{textAnchor:'middle',fill:on?'#1e2c22':'#f3e8cd',fontSize:12,fontWeight:600},
       ...(i===6?['Солнечное','сплетение']:[name]).map((s,k)=>h('tspan',{x:0,y:i===6?k*14-3:4},s)))));
   }
   return h('svg',{viewBox:'0 0 320 412',role:'img','aria-label':'Схема связей между девятью центрами'},...parts);
 }
 function natal(n){
   return [h('div',{className:'panel'},wheel(n),row('Солнце',n.points['Солнце'].sign),row('Луна',n.points['Луна'].sign),row('Асцендент',n.angles.ASC)),
     group('Планеты и узлы',Object.entries(n.points).map(([k,v])=>row(k,v.sign+(v.retro?' ℞':'')+' · '+v.house+' дом')),true),
     group('Углы и дома',[...Object.entries(n.angles).map(([k,v])=>row(k,v)),...n.houses.map((v,i)=>row('Дом '+(i+1),v))]),
     group('Основные аспекты',n.aspects.map(([a,t,b,orb])=>row(a+' · '+b,t+' '+orb+'°'))),
     h('small',null,'Тропический зодиак · равные дома от ASC · истинные лунные узлы. ℞ обозначает ретроградность. Для аспектов указан орбис.')];
 }
 function design(d){
   return [h('div',{className:'panel'},h('h3',null,d.type+' · '+d.profile),graph(d),h('small',null,'Золотом отмечены определённые центры и их связи.'),
     row('Стратегия',d.strategy),row('Авторитет',d.authority),row('Определённость',d.definition)),
     group('Каналы · '+d.channels.length,d.channels.length?d.channels.map(([a,b,x,y])=>row(a+'–'+b,x+' — '+y)):[h('p',null,'Нет полностью активированных каналов')],true),
     group('Центры и активные ворота',Object.entries(d.centers).map(([k,v])=>row(k,(d.defined.includes(k)?'Определён':v.length?'Не определён':'Открыт')+(v.length?' · '+v.join(', '):'')))),
     group('Ворота и линии',[row('Планета','Личность / Дизайн'),...d.activations.map(([k,a,b])=>row(k,a.join('.')+' / '+b.join('.')))]),
     h('small',null,'Личность рассчитана на момент рождения. Дизайн — на момент, когда Солнце находилось на 88° раньше. Использованы истинные узлы.')];
 }
 const blank={remember:false,day:'',clock:'',query:'',city:null,list:[],manual:false,lat:'',lon:'',zone:'',fold:'',error:'',busy:false};
 return class BirthChart extends React.Component{
   constructor(props){super(props);this.state={...blank,edit:!props.chart,hd:false}}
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
       h('div',{className:'bc-tabs'},button('Натальная карта',()=>this.setState({hd:false}),s.hd?'':'active'),button('Бодиграф',()=>this.setState({hd:true}),s.hd?'active':'')),
       ...(s.hd?design(c.hd):natal(c.natal)),
       h('small',null,'Для самопознания. Интерпретации не имеют научного подтверждения.'),
       button('Обсудить с Кришем',this.props.chat,'primary'),
       d?h('div',{className:'panel'},h('h3',null,'Данные рождения'),
         row('Дата',d.day.split('-').reverse().join('.')),row('Время',d.clock),
         row(d.city?'Город':'Координаты',d.city?d.city.name+' · '+d.city.country:d.lat+', '+d.lon),
         row('Часовой пояс',d.zone),
         this.props.enabled&&this.props.memory?button(s.busy?'Подожди…':'Пересчитать по сохранённым данным',()=>this.edit(true),'bc-link',s.busy):null,
         s.confirm==='forget'?h('div',null,'Удалить данные рождения и оставить карты?',button('Да, удалить данные',()=>this.forget(),'bc-link',s.busy),button('Отмена',()=>this.setState({confirm:false}))):button('Забыть данные рождения',()=>this.setState({confirm:'forget'}))):null,
       this.props.enabled?button(d?'Изменить данные и пересчитать карты':'Пересчитать карты',()=>this.edit(),'bc-link',s.busy):h('small',null,'Для пересчёта включи режим на главной странице.'),
       s.confirm===true?h('div',{className:'panel'},d?'Удалить обе карты и данные рождения?':'Удалить обе карты из профиля?',button('Удалить обе карты',()=>this.submit(true),'bc-link',s.busy),button('Отмена',()=>this.setState({confirm:false}))):button('Удалить карты',()=>this.setState({confirm:true})),error);
     return h('section',{className:'content bc'},h('div',{className:'panel bc-fields'},h('h3',null,'Данные рождения'),
       h('small',null,'Укажи местное время рождения. Даже несколько минут могут изменить асцендент или линию профиля.'),
       field('Дата рождения','day','date'),field('Время рождения','clock','time'),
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
       button(s.busy?'Подожди…':c?'Заменить обе карты':'Рассчитать и сохранить',()=>this.submit(),'primary',s.busy),
       c?button('Вернуться к картам',()=>this.setState({...blank,edit:false}),'bc-link',s.busy):null);
   }
 };
}
