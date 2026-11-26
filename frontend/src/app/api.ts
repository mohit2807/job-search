import { Injectable, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
export interface Profile {text:string; skills:string[]; experience_years:number|null; education:string|null; category:string|null; category_confidence:number|null; experience_source?:string;}
export interface Job {id:string; title:string; company:string|null; location:string|null; description:string; employment_type:string|null; work_mode:string|null; salary:{min:number|null;max:number|null;currency:string|null;period:string|null}|null; posted_at:string|null; application_options:{publisher:string|null;apply_link:string;is_direct:boolean|null}[];score:number|null;score_status:string;matched_skills:string[];missing_skills:string[];unknown_requirements:string[];preference_warnings:string[];features:Record<string,number|null>|null;company_website?:string;}
export interface Health {csrf_token:string;category_model:boolean;suitability_model:boolean;provider_configured:boolean;}
@Injectable({providedIn:'root'})
export class Api {
  private http=inject(HttpClient); token='';
  async get<T>(path:string):Promise<T>{return firstValueFrom(this.http.get<T>('/api'+path,{withCredentials:true}));}
  async mutate<T>(method:string,path:string,body?:unknown):Promise<T>{return firstValueFrom(this.http.request<T>(method,'/api'+path,{body,withCredentials:true,headers:{'X-CSRF-Token':this.token}}));}
}
