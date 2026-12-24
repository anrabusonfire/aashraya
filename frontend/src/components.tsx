import {useEffect,useRef,useState,type ReactNode} from 'react';
import {Link,useLocation} from 'react-router-dom';
import {useQuery} from '@tanstack/react-query';
import {ArrowUpRight,Bookmark,Check,MapPin,X,ArrowRight,FileText} from 'lucide-react';
import {api,safeSource} from './api';
import {useI18n} from './i18n';
import {useBookmark} from './hooks';
import type {Scheme} from './types';

export function ErrorState({retry}:{retry?:()=>void}){const {t}=useI18n();return <div className="empty error" role="alert"><p>{t('Something went wrong. Please try again.')}</p>{retry&&<button className="btn" onClick={retry}>{t('Retry')}</button>}</div>}
export function Loading(){const {t}=useI18n();return <div role="status" aria-label={t('Loading…')} className="skeletons">{[1,2,3].map(x=><div className="skeleton" key={x}><span/><span/><span/></div>)}</div>}
export function Heading({title,children}:{title:string;children?:ReactNode}){return <div className="page-intro"><h1>{title}</h1>{children&&<p>{children}</p>}</div>}
export function Status({status}:{status:string}){const {t}=useI18n();return <span className={'status '+status}>{t(status)}</span>}
export function SaveButton({scheme,full=false}:{scheme:Scheme;full?:boolean}){
  const {t}=useI18n();const mutation=useBookmark();const [notice,setNotice]=useState('');
  const label=t(scheme.is_saved?'Remove from saved':'Save scheme');
  return <><button className={full?'btn '+(scheme.is_saved?'':'primary'):'icon-btn save '+(scheme.is_saved?'is-saved':'')} aria-label={label} aria-pressed={scheme.is_saved} disabled={mutation.isPending} onClick={()=>mutation.mutate({id:scheme.id,saved:scheme.is_saved},{onSuccess:()=>setNotice(t(scheme.is_saved?'Scheme removed from saved':'Scheme saved')),onError:()=>setNotice(t('Something went wrong. Please try again.'))})}><Bookmark size={18} fill={scheme.is_saved?'currentColor':'none'}/>{full&&label}</button><span className="sr" role="status">{notice}</span>{mutation.isError&&<small role="alert">{t('Something went wrong. Please try again.')}</small>}</>;
}
export function SourceAction({scheme}:{scheme:Scheme}){
  const {t}=useI18n();const source=scheme.sources.find(x=>x.is_primary_source);
  const url=source&&source.source_status==='available'?(safeSource(source.source_page_url)||safeSource(source.direct_document_url)):undefined;
  return url?<a className="btn" href={url} target="_blank" rel="noopener noreferrer">{t('View at source')}<ArrowUpRight size={16}/></a>:<span className="source-unavailable"><FileText size={16}/>{t('Original source unavailable')}</span>;
}
export function SchemeCard({scheme,onPreview,bookmarkControl,selected=false}:{scheme:Scheme;selected?:boolean;onPreview:(id:string,trigger:HTMLElement)=>void;bookmarkControl?:ReactNode}){
  const {t}=useI18n();return <article className={"scheme-card"+(selected?" is-selected":"")} data-category={scheme.categories[0]?.code||'others'}><div className="card-top"><span className="category">{scheme.categories.map(c=>c.label).join(' · ')}</span>{bookmarkControl??<SaveButton scheme={scheme}/>}</div><button className="card-title" onClick={event=>onPreview(scheme.id,event.currentTarget)}>{scheme.scheme_name}</button><div className="card-authority">{scheme.issuing_authority||t('Not stated')}</div><p className="card-summary">{scheme.description}</p><div className="card-benefit">{scheme.benefit||t('Not stated')}{scheme.amount.type==='loan'&&<span className="loan-note">{t('loan')}</span>}</div>{scheme.recommendation_reasons.length>0&&<div className="match"><Check size={13}/>{scheme.recommendation_reasons.map(t).join(' · ')}</div>}<div className="card-foot"><span><MapPin size={14}/>{scheme.geography.map(x=>x.label).join(' · ')||t('Unknown coverage')}</span><Status status={scheme.timing_status}/></div></article>;
}
export function TextSection({title,items,ordered=false}:{title:string;items:string[];ordered?:boolean}){if(!items.length)return null;const Tag=ordered?'ol':'ul';return <section className="detail-section"><h2>{title}</h2><Tag>{items.map((text,i)=><li key={i}>{text}</li>)}</Tag></section>}
export function Preview({id,onClose,trigger}:{id:string;onClose:()=>void;trigger:HTMLElement|null}){
  const {t,language}=useI18n();const location=useLocation();const ref=useRef<HTMLElement>(null);const close=useRef<HTMLButtonElement>(null);const [mobile,setMobile]=useState(()=>matchMedia('(max-width: 760px)').matches);
  const query=useQuery({queryKey:['scheme',id,language],queryFn:({signal})=>api<Scheme>('schemes/'+id+'/?lang='+language,{signal})});
  useEffect(()=>{const media=matchMedia('(max-width: 760px)');const update=()=>setMobile(media.matches);media.addEventListener('change',update);return()=>media.removeEventListener('change',update)},[]);
  useEffect(()=>{
    close.current?.focus({preventScroll:true});const previous=document.body.style.overflow;if(mobile)document.body.style.overflow='hidden';
    function keyboard(event:KeyboardEvent){if(event.key==='Escape')onClose();if(event.key==='Tab'&&mobile){const nodes=ref.current?.querySelectorAll<HTMLElement>('a[href],button:not([disabled])');if(!nodes?.length)return;const first=nodes[0],last=nodes[nodes.length-1];if(!ref.current?.contains(document.activeElement)){event.preventDefault();(event.shiftKey?last:first).focus()}else if(event.shiftKey&&document.activeElement===first){event.preventDefault();last.focus()}else if(!event.shiftKey&&document.activeElement===last){event.preventDefault();first.focus()}}}
    document.addEventListener('keydown',keyboard);return()=>{document.body.style.overflow=previous;document.removeEventListener('keydown',keyboard);trigger?.focus({preventScroll:true})};
  },[id,mobile,onClose,trigger]);
  const s=query.data;return <>{mobile&&<div className="overlay" onClick={onClose}/>}<aside ref={ref} className="preview" role={mobile?'dialog':'complementary'} aria-modal={mobile||undefined} aria-label={t('Quick preview')}><div className="preview-head"><span>{t('Quick preview')}</span><button ref={close} className="icon-btn" onClick={onClose} aria-label={t('Close preview')}><X size={19}/></button></div>{query.isPending?<Loading/>:query.isError?<ErrorState retry={()=>query.refetch()}/>:s&&<><div className="preview-body"><div className="category">{s.categories.map(c=>c.label).join(' · ')}</div><h2>{s.scheme_name}</h2><p className="muted">{s.issuing_authority}</p><Status status={s.timing_status}/><p>{s.description}</p><h3>{t('Benefit')}</h3><p>{s.benefit||t('Not stated')}</p><h3>{t('Coverage')}</h3><p>{s.geography.map(x=>x.label).join(' · ')||t('Unknown coverage')}</p><h3>{t('Application deadline')}</h3><p>{s.date_originals.deadline||s.dates.application_deadline||t('Not stated')}{!s.date_originals.deadline&&s.dates.application_deadline?' (A.D.)':''}</p><TextSection title={t('Required documents')} items={s.required_documents.slice(0,3)}/><SaveButton scheme={s} full/></div><div className="preview-actions"><Link className="btn primary" to={'/schemes/'+id} state={{back:location.pathname+location.search}}>{t('Open details')}<ArrowRight size={16}/></Link><SourceAction scheme={s}/></div></>}</aside></>;
}
