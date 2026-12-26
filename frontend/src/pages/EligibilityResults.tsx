import {useState,useCallback} from 'react';
import {useNavigate} from 'react-router-dom';
import {useMutation,useQuery} from '@tanstack/react-query';
import {RefreshCw,AlertCircle,HelpCircle,Check,Loader2,Mail,MapPin} from 'lucide-react';
import {api} from '../api';
import {useI18n} from '../i18n';
import {ErrorState,Loading,Heading,SaveButton,SourceAction,Status} from '../components';
import type {EligibilityResponse,EligibilityResult} from '../types';

export function EligibilityResultsPage(){
  const {t,language}=useI18n();const navigate=useNavigate();const [evaluating,setEvaluating]=useState(false);
  const query=useQuery({queryKey:['eligibility'],queryFn:({signal})=>api<EligibilityResponse>('eligibility/',{method:'POST',body:'{}',signal}),enabled:false});
  const evaluate=useMutation({mutationFn:()=>api<EligibilityResponse>('eligibility/',{method:'POST',body:'{}'}),onSuccess:()=>{query.refetch()}});
  function runEvaluation(){setEvaluating(true);evaluate.mutate();}
  const data=query.data;const pending=query.isPending||evaluating;
  return <div className="eligibility-page"><Heading title={t('Eligibility results')}>{t('Schemes you may qualify for based on your profile. Eligibility is not an official approval.')}</Heading>
    <div className="eligibility-actions"><button className="btn primary" disabled={pending||evaluate.isPending} onClick={runEvaluation}>{pending?t('Working…'):t('Evaluate my eligibility')}</button>{evaluate.isError&&<button className="btn" onClick={runEvaluation}><RefreshCw size={16}/>{t('Retry')}</button>}</div>
    {evaluate.isError&&<ErrorState retry={runEvaluation}/>}
    {pending&&!data&&<Loading/>}
    {data&&<><div className="eligibility-summary"><div className="summary-card potentially"><div className="summary-number">{data.summary.potentially_eligible}</div><div className="summary-label">{t('Potentially eligible')}</div></div><div className="summary-card more-info"><div className="summary-number">{data.summary.more_information_required}</div><div className="summary-label">{t('More information required')}</div></div><div className="summary-card not-eligible"><div className="summary-number">{data.summary.not_eligible}</div><div className="summary-label">{t('Not eligible')}</div></div><div className="summary-card cannot"><div className="summary-number">{data.summary.cannot_determine}</div><div className="summary-label">{t('Cannot determine')}</div></div></div><p className="eligibility-hint">{t('Eligibility is not an official approval. Confirm current requirements with the issuing authority.')}</p><div className="results-list">{data.results.map(r=><EligibilityResultCard key={r.scheme_id} result={r} language={language}/>)}</div></>}</div>;
}
function EligibilityResultCard({result,language}:{result:EligibilityResult;language:string}){
  const {t}=useI18n();const [expanded,setExpanded]=useState(false);
  const statusClass='status-'+(result.potential_status==='potentially_eligible'?'good':result.potential_status==='more_information_required'?'warning':result.potential_status==='not_eligible'?'bad':'neutral');
  return <article className="eligibility-card"><div className="card-head"><div className="scheme-info"><div className="scheme-name">{result.scheme_name}</div><div className="scheme-meta">{result.geography.map(x=>x.label).join(' · ')} · {t(result.timing_status)}</div></div><span className={statusClass}>{t(result.potential_status)}</span></div>
    <div className="card-body">{result.explanation_ne||result.explanation_en}<div className="card-details"><div className="detail-row"><span><MapPin size={14}/>{t('Coverage')}</span><span>{result.geography.map(x=>x.label).join(' · ')||t('Not stated')}</span></div>{result.benefit_amount&&<div className="detail-row"><span>{t('Benefit amount')}</span><span>{result.benefit_amount}</span></div>}{result.deterministic_pass.length&&<div className="detail-row"><span>{t('Matching conditions')}</span><span>{result.deterministic_pass.join(' · ')}</span></div>}{result.deterministic_fail.length&&<div className="detail-row fail"><span>{t('Unmet conditions')}</span><span>{result.deterministic_fail.join(' · ')}</span></div>}{result.missing_information.length&&<div className="detail-row missing"><span>{t('Missing information')}</span><span>{result.missing_information.join(' · ')}</span></div>}</div>
      {result.evidence.length&&<details><summary>{t('Original evidence')}</summary>{result.evidence.map((src,i)=><div className="evidence-item" key={i}><h4>{src.document_title}</h4>{src.evidence.map((e,j)=><blockquote key={j}>{e}</blockquote>)}</div>)}</details>}
      <div className="card-actions"><SaveButton scheme={{id:result.scheme_id,is_saved:false} as any} full/><a className="btn text" href={'/schemes/'+result.scheme_id}>{t('Open details')}</a></div></div></article>;
}
