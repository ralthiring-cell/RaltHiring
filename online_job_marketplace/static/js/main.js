(() => {
  const csrf = () => {
    const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : document.querySelector('[name=csrfmiddlewaretoken]')?.value || '';
  };
  async function post(url, data = {}) {
    const body = new URLSearchParams(data);
    const response = await fetch(url, {method:'POST', headers:{'X-CSRFToken':csrf(),'X-Requested-With':'XMLHttpRequest','Content-Type':'application/x-www-form-urlencoded'}, body});
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(result.error || 'Request failed');
    return result;
  }
  function notify(message) { let el=document.querySelector('#toast'); if(!el){el=document.createElement('div');el.id='toast';el.className='notice';el.style.cssText='position:fixed;right:20px;bottom:20px;z-index:20;max-width:360px;box-shadow:0 8px 30px #0002';document.body.append(el);} el.textContent=message; el.hidden=false; setTimeout(()=>el.hidden=true,4000); }
  document.addEventListener('click', async e => {
    const btn=e.target.closest('button[data-api]'); if(!btn)return;
    const data={};
    if(btn.dataset.action==='publish') data.action='publish';
    if(btn.dataset.response) data.response=btn.dataset.response;
    if(btn.dataset.decision) data.decision=btn.dataset.decision;
    if(btn.dataset.moderation) data.action=btn.dataset.moderation;
    if(btn.dataset.field){data.field=btn.dataset.field;data.value=btn.dataset.value;}
    if(btn.dataset.job) data.job_id=btn.dataset.job;
    btn.disabled=true;
    try { const result=await post(btn.dataset.api,data); notify(result.url ? `Referral link: ${result.url}` : (result.error || 'Action completed')); if(result.url) { await navigator.clipboard?.writeText(result.url).catch(()=>{}); } else if(result.ok) setTimeout(()=>location.reload(),650); }
    catch(err){notify(err.message);} finally{btn.disabled=false;}
  });
  document.addEventListener('change', async e => {
    const el=e.target;
    try {
      if(el.matches('.stage-select') && el.value){await post(el.dataset.api,{stage:el.value});notify('Candidate stage updated');location.reload();}
      if(el.matches('[data-task]')){await post(el.dataset.api,{task:el.dataset.task,value:String(el.checked)});notify('Onboarding task saved');}
    } catch(err){notify(err.message);if(el.matches('[data-task]'))el.checked=!el.checked;}
  });
  const q=document.querySelector('#filter-q'), loc=document.querySelector('#filter-location'), type=document.querySelector('#filter-type');
  if(q && loc && type){
    let timer;
    async function filter(){const params=new URLSearchParams({q:q.value,location:loc.value,type:type.value});try{const r=await fetch(`/jobs/search/?${params}`);const data=await r.json();const root=document.querySelector('#job-results');root.replaceChildren();data.jobs.forEach(job=>{const card=document.createElement('article');card.className='job-card';const eyebrow=document.createElement('p');eyebrow.className='eyebrow';eyebrow.textContent=`${job.company} · ${job.location}`;const h=document.createElement('h3');const a=document.createElement('a');a.href=job.url;a.textContent=job.title;h.append(a);const p=document.createElement('p');p.textContent=`${job.type} · ₹${job.salary}`;card.append(eyebrow,h,p);root.append(card);});document.querySelector('#job-count').textContent=`${data.jobs.length} roles`;}catch(e){notify('Could not refresh jobs');}}
    [q,loc,type].forEach(el=>el.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(filter,180)}));
    document.querySelector('#filter-clear')?.addEventListener('click',()=>{q.value='';loc.value='';type.value='';filter();});
  }
  document.querySelectorAll('[data-demo-user]').forEach(btn=>btn.addEventListener('click',()=>{const username=document.querySelector('input[name=username]'),password=document.querySelector('input[name=password]');if(username&&password){username.value=btn.dataset.demoUser;password.value='DemoPass123!';username.form.requestSubmit();}}));
})();
