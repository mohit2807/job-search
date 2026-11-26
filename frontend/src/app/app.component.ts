import { Component, inject, signal, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { A11yModule } from '@angular/cdk/a11y';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Api, Job, Profile, Health } from './api';
@Component({selector:'app-root',standalone:true,imports:[CommonModule,FormsModule,A11yModule,MatButtonModule,MatProgressBarModule],templateUrl:'./app.component.html'})
export class AppComponent implements OnInit {
  api=inject(Api); health=signal<Health|null>(null); profile=signal<Profile|null>(null); jobs=signal<Job[]>([]); saved=signal<Job[]>([]); selected=signal<Job|null>(null);
  tab=signal('discover'); busy=signal(false); error=signal(''); notice=signal(''); nextPage=signal<number|string|null>(null); skillsText='';
  prefs={role:'',location:'',work_mode:'',employment_type:'',salary_min:null as number|null,currency:'USD',salary_period:'YEAR'};
  async ngOnInit(){await this.perform(async()=>{const h=await this.api.get<Health>('/health');this.health.set(h);this.api.token=h.csrf_token;const p=await this.api.get<Profile|null>('/profile');this.profile.set(p);this.skillsText=p?.skills.join(', ')||'';this.saved.set(await this.api.get<Job[]>('/saved'));});}
  async perform(fn:()=>Promise<void>){this.busy.set(true);this.error.set('');this.notice.set('');try{await fn();}catch(e:any){this.error.set(e.error?.error||'Cannot connect to the API. Check that the Flask backend is running.');}finally{this.busy.set(false);}}
  async upload(event:Event){const input=event.target as HTMLInputElement;const file=input.files?.[0];if(!file)return;if(file.size>10*1024*1024){this.error.set('PDF must be under 10 MB.');return;}await this.perform(async()=>{const form=new FormData();form.append('resume',file);const p=await this.api.mutate<Profile>('POST','/resume',form);this.profile.set(p);this.skillsText=p.skills.join(', ');this.notice.set('Resume extracted. Review and save your profile before searching.');});input.value='';}
  async persist(){const p=this.profile();if(!p)return;this.profile.set(await this.api.mutate<Profile>('PUT','/profile',{...p,skills:this.skillsText.split(',').map(s=>s.trim()).filter(Boolean)}));}
  saveProfile(){return this.perform(async()=>{await this.persist();this.notice.set('Profile saved.');});}
  search(page:number|string=1){return this.perform(async()=>{await this.persist();const result=await this.api.mutate<{jobs:Job[];next_page:number|string|null}>('POST','/jobs/search',{preferences:this.prefs,page});const old=page===1?[]:this.jobs();this.jobs.set([...new Map([...old,...result.jobs].map(j=>[j.id,j])).values()]);this.nextPage.set(result.next_page);this.tab.set('discover');if(!result.jobs.length)this.notice.set('No jobs returned for this page. Try another role or location.');});}
  newProfile(){this.profile.set({text:'',skills:[],education:null,experience_years:null,category:null,category_confidence:null});this.skillsText='';}
  isSaved(j:Job){return this.saved().some(s=>s.id===j.id);}
  toggleSave(j:Job){return this.perform(async()=>{if(this.isSaved(j)){await this.api.mutate('DELETE','/saved',{id:j.id});this.saved.update(list=>list.filter(s=>s.id!==j.id));this.notice.set('Removed from saved opportunities.');}else{await this.api.mutate('POST','/saved',j);this.saved.update(list=>[j,...list]);this.notice.set('Added to saved opportunities.');}});}
  clear(){return this.perform(async()=>{await this.api.mutate('DELETE','/profile');this.profile.set(null);this.saved.set([]);this.jobs.set([]);this.selected.set(null);});}
  safeLink(url:string){try{const u=new URL(url);return ['http:','https:'].includes(u.protocol)?u.href:null;}catch{return null;}}
}
