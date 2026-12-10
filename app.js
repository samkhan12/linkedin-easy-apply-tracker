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
 document.querySelector('#summary').innerHTML=[['Applied',count('Applied')],['Missed',count('Missed')],['Follow-up',count('Follow-up')],['Messages sent by you',jobs.filter(j=>j.messageStatus==='Sent by user').length]].map(([n,v])=>`<div class="stat"><strong>${v}</strong><span>${n}</span></div>`).join('');
}
form.addEventListener('submit',e=>{e.preventDefault();const data=new FormData(form);const job=Object.fromEntries(fields.map(k=>[k,String(data.get(k)||'').trim()]));job.id=crypto.randomUUID();jobs.unshift(job);saveJobs();form.reset();document.querySelector('#form-feedback').textContent='Job added.';render();});
rows.addEventListener('click',e=>{const id=e.target.dataset.delete;if(!id)return;jobs=jobs.filter(j=>j.id!==id);saveJobs();render()});
['#title-filter','#status-filter','#search-filter'].forEach(s=>document.querySelector(s).addEventListener('input',render));
document.querySelector('#export-button').addEventListener('click',()=>{const columns=['Date searched','Job title','Company','Location','Job URL','Posted date','Easy Apply','Decision','Application status','Applied date','Missed reason','Recruiter name','Recruiter public detail source','Message status','Message date','Message text or draft path','Notes'];const csv=[columns,...jobs.map(j=>[j.dateFound,j.title,j.company,j.location,j.url,'Past week','Yes',j.status,j.status,j.appliedOn,j.missedReason,j.recruiter,j.contactSource,j.messageStatus,'','',j.notes])].map(row=>row.map(v=>`"${String(v||'').replace(/"/g,'""')}"`).join(',')).join('\r\n');const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));a.download='application-report.csv';a.click();URL.revokeObjectURL(a.href)});
initializeTitles();render();
