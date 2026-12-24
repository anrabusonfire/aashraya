import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from './api';
import {useI18n} from './i18n';
import type {User,Reference} from './types';
export function useMe(){return useQuery({queryKey:['me'],queryFn:({signal})=>api<User>('auth/me/',{signal}),retry:false});}
export function useReference(){const {language}=useI18n();return useQuery({queryKey:['reference',language],queryFn:()=>api<Reference>('reference/?lang='+language),staleTime:Infinity});}
export function useBookmark(){const client=useQueryClient();return useMutation({mutationFn:({id,saved}:{id:string;saved:boolean})=>api('bookmarks/'+id+'/',{method:saved?'DELETE':'PUT',body:'{}'}),onSuccess:()=>{client.invalidateQueries({queryKey:['schemes']});client.invalidateQueries({queryKey:['scheme']});client.invalidateQueries({queryKey:['me']});}});}
