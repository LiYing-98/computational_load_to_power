'use strict';
(() => {
  const get = id => document.getElementById(id);
  const source = JSON.parse(get("data").textContent);
  const names = ['C0','C1','C2N','C3B300','C3P300'];
  const scheme=get('scheme'), job=get('job');
  for(const r of source.prior) {
    job.add(new Option(r[0]+'　'+(r[1]==='SD'?'扩散':r[1])+' · '+r[2]+' 台',r[0]));
  }
  job.value='N10742981';
  function show() {
    const r=source[scheme.value].find(x=>x[0]===job.value);
    get('atlas').href='../figures/atlas/'+r[6]+'.png';
    get('atlas').textContent='查看曲线 '+r[6]+' ↗';
    get('meta').textContent=r[3]+'　/　'+r[2]*4+' 卡　/　允许历史 '+r[4]+' 次　/　与允许历史重合 '+r[5]+' 台代号';
    get('donors').textContent=r[7]?r[7].split('|').join('　'):'无可用历史';
    const tbody=get('rows');tbody.replaceChildren();
    for(let i=0;i<names.length;i++){
      const b=r[8+i],tr=tbody.insertRow();
      const branch=b[1]==='unknown'?'未知':b[0]+(b[1]==='fallback'?'（回退）':'');
      const metric=b.slice(5).map((x,k)=>x===null?'—':x.toFixed(k===3?5:3));
      for(const t of [names[i],branch,b[2],b[3],...metric])tr.insertCell().textContent=t;
      tr.className=b[1];
    }
    const a=r[8],b=r[9];
    if(b[1]==='direct'&&a[1]==='direct') {
      const gain=a[5]-b[5];
      get('hint').textContent='在这次作业上加入业务字段，刻钟 MAE '+(gain===0?'不变。':(gain>0?'减少 ':'增加 ')+Math.abs(gain).toFixed(3)+' W/节点。');
    } else if(b[1]==='fallback') get('hint').textContent='无直接同业务历史。回退输出不计入两者的原生配对增益。';
    else get('hint').textContent='没有符合这一条件的历史。不能用全样本参数补齐。';
  }
  scheme.onchange=show;job.onchange=show;show();
  const nav=[...document.querySelectorAll('nav a')];
  function mark(){
    const list=nav.filter(a=>document.querySelector(a.hash).getBoundingClientRect().top<150);
    const now=list.at(-1)||nav[0];for(const a of nav)a.classList.toggle('active',a===now);
  }
  addEventListener('scroll',mark,{passive:true});mark();
})();
