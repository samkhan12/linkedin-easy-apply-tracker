const TITLES = ['QA Lead', 'QA Manager', 'Functional Lead', 'Senior QA', 'Senior QA Lead'];
const STORAGE_KEY = 'easy-apply-job-tracker-v1';
const fields = ['title','company','location','url','dateFound','status','appliedOn','recruiter','contactSource','messageStatus','missedReason','notes'];
let jobs = loadJobs();
const form = document.querySelector('#job-form');
const rows = document.querySelector('#job-rows');

function loadJobs(){try{return JSON.parse(localStorage.getItem(STORAGE_KEY)||'[]')}catch{return []}}
function saveJobs(){localStorage.setItem(STORAGE_KEY,JSON.stringify(jobs))}
function escapeHtml(value=''){return String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function initializeTitles(){
 const data=document.querySelector('#target-titles'), filter=document.querySelector('#title-filter');
 TITLES.forEach(t=>{const o=document.createElement('option');o.value=t;data.append(o);const f=document.createElement('option');f.value=t;f.textContent=t;filter.append(f)});
}
function render(){
 const title=document.querySelector('#title-filter').value,status=document.querySelector('#status-filter').value,q=document.querySelector('#search-filter').value.toLowerCase();
 const visible=jobs.filter(j=>(!title||j.title===title)&&(!status||j.status===status)&&(!q||[j.title,j.company,j.location,j.notes].join(' ').toLowerCase().includes(q)));
 rows.innerHTML=visible.map(j=>`<tr><td>${j.url?`<a href="${escapeHtml(j.url)}" target="_blank" rel="noreferrer">${escapeHtml(j.title)}</a>`:escapeHtml(j.title)}<br><span class="muted">${escapeHtml(j.location)}</span></td><td>${escapeHtml(j.company)}</td><td><span class="pill">${escapeHtml(j.status)}</span>${j.status==='Missed'&&j.missedReason?`<br><span class="muted">${escapeHtml(j.missedReason)}</span>`:''}</td><td>${escapeHtml(j.appliedOn)}</td><td>${escapeHtml(j.messageStatus)}${j.recruiter?`<br><span class="muted">${escapeHtml(j.recruiter)}</span>`:''}</td><td><button class="small-button" data-delete="${escapeHtml(j.id)}">Delete</button></td></tr>`).join('');
 document.querySelector('#empty-state').hidden=visible.length>0;
 document.querySelector('#row-count').textContent=`${visible.length} shown · ${jobs.length} total`;
 const count=s=>jobs.filter(j=>j.status===s).length;
 document.querySelector('#summary').innerHTML=[['Applied',count('Applied')],['Missed',count('Missed')],['Follow-up',count('Follow-up')],['Messages sent',jobs.filter(j=>j.messageStatus==='Sent by user'||j.messageStatus==='Sent by bot').length]].map(([n,v])=>`<div class="stat"><strong>${v}</strong><span>${n}</span></div>`).join('');
}
form.addEventListener('submit',e=>{e.preventDefault();const data=new FormData(form);const job=Object.fromEntries(fields.map(k=>[k,String(data.get(k)||'').trim()]));job.id=crypto.randomUUID();jobs.unshift(job);saveJobs();form.reset();document.querySelector('#form-feedback').textContent='Job added.';render();});
rows.addEventListener('click',e=>{const id=e.target.dataset.delete;if(!id)return;jobs=jobs.filter(j=>j.id!==id);saveJobs();render()});
['#title-filter','#status-filter','#search-filter'].forEach(s=>document.querySelector(s).addEventListener('input',render));
document.querySelector('#export-button').addEventListener('click',()=>{const columns=['Date searched','Job title','Company','Location','Job URL','Posted date','Easy Apply','Decision','Application status','Applied date','Missed reason','Recruiter name','Recruiter public detail source','Message status','Message date','Message text or draft path','Notes'];const csv=[columns,...jobs.map(j=>[j.dateFound,j.title,j.company,j.location,j.url,'Past week','Yes',j.status,j.status,j.appliedOn,j.missedReason,j.recruiter,j.contactSource,j.messageStatus,'','',j.notes])].map(row=>row.map(v=>`"${String(v||'').replace(/"/g,'""')}"`).join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));a.download='application-report.csv';a.click();URL.revokeObjectURL(a.href)});
function parseCsv(t){const out=[];let row=[],f='',q=false;for(let i=0;i<t.length;i++){const c=t[i];if(q){if(c==='"'&&t[i+1]==='"'){f+='"';i++}else if(c==='"')q=false;else f+=c}else if(c==='"')q=true;else if(c===','){row.push(f);f=''}else if(c==='\n'||c==='\r'){if(c==='\r'&&t[i+1]==='\n')i++;row.push(f);f='';if(row.some(x=>x))out.push(row);row=[]}else f+=c}if(f||row.length){row.push(f);out.push(row)}return out}
document.querySelector('#import-button').addEventListener('click',()=>document.querySelector('#import-file').click());
document.querySelector('#import-file').addEventListener('change',async e=>{const file=e.target.files[0];if(!file)return;const [head,...data]=parseCsv(await file.text());const ix=n=>head.indexOf(n);let added=0;
 data.forEach(r=>{const g=n=>(r[ix(n)]||'').trim();const url=g('Job URL');if(url&&jobs.some(j=>j.url===url&&j.status===(g('Application status')==='Applied'?'Applied':j.status)))return;
  const st=g('Application status'),status=st==='Applied'?'Applied':(g('Decision')==='Missed'?'Missed':'To review');
  jobs.unshift({id:crypto.randomUUID(),title:g('Job title'),company:g('Company'),location:g('Location'),url,dateFound:g('Date searched'),status,appliedOn:g('Applied date'),recruiter:g('Recruiter name'),contactSource:g('Recruiter public detail source'),messageStatus:g('Message status'),missedReason:g('Missed reason'),notes:g('Notes')});added++});
 saveJobs();render();document.querySelector('#form-feedback').textContent=`Imported ${added} rows.`;e.target.value=''});
initializeTitles();render();
