export class ApiError extends Error { constructor(public status:number,public data:unknown){super('Request failed')} }
export async function api<T>(path:string,options:RequestInit={}):Promise<T>{
  const headers=new Headers(options.headers);
  if(options.method && !['GET','HEAD'].includes(options.method)){
    const csrf=await fetch('/api/v1/auth/csrf/',{credentials:'same-origin'});
    if(!csrf.ok)throw new ApiError(csrf.status,null);
    const {csrf_token}=await csrf.json();headers.set('X-CSRFToken',csrf_token);headers.set('Content-Type','application/json');
  }
  const response=await fetch('/api/v1/'+path,{...options,headers,credentials:'same-origin'});
  if(!response.ok)throw new ApiError(response.status,await response.json().catch(()=>null));
  return response.status===204?undefined as T:response.json();
}
export function safeSource(url:string|null):string|undefined {
  if(!url)return undefined;try{const value=new URL(url);if(['http:','https:'].includes(value.protocol)&&!value.username&&!value.password)return value.href;}catch{/* unavailable */}return undefined;
}
