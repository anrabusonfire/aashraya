import {useEffect,useRef,useState,type CSSProperties} from 'react';
import {Link} from 'react-router-dom';
import {useMutation,useQuery,useQueryClient} from '@tanstack/react-query';
import {Bookmark,Check,FileText,Search,X,GraduationCap,Heart,Sprout,Briefcase,HandHeart,Store,Wrench,LifeBuoy,Accessibility} from 'lucide-react';
import {api} from '../api';
import {useMe} from '../hooks';
import {useI18n} from '../i18n';
import {SchemeCard,SourceAction,Status,TextSection} from '../components';
import type {Lang,Scheme,User} from '../types';
import {homeCopy} from './home-copy';
import './home.css';

const categoryCodes=['education','health','agriculture','employment','social_security','entrepreneurship','skill_development','disaster_relief','accessibility'];
const categoryIcons=[GraduationCap,Heart,Sprout,Briefcase,HandHeart,Store,Wrench,LifeBuoy,Accessibility];


function useHomeLanguage(){
  const {language,setLanguage}=useI18n();const me=useMe();const client=useQueryClient();
  useEffect(()=>{if(me.data)setLanguage(me.data.preferred_language)},[me.data?.preferred_language,setLanguage]);
  const preference=useMutation({mutationFn:(value:Lang)=>api<User>('profile/preferences/',{method:'PATCH',body:JSON.stringify({preferred_language:value})}),onSuccess:user=>{client.setQueryData(['me'],user);setLanguage(user.preferred_language)}});
  return {language,me,preference,change:(value:Lang)=>{if(me.data)preference.mutate(value);else setLanguage(value)}};
}

export function HomeHeader(){
  const {language,me,preference,change}=useHomeLanguage();const c=homeCopy[language];const {t}=useI18n();
  return <header className="home-header"><Link to="/" className="brand" aria-label="Aashraya — Home"><span className="brand-mark">आ</span><strong>Aashraya<span className="home-wordmark-dot">.</span></strong></Link><nav className="home-navigation" id="home-navigation" aria-label={t('Open menu')}><Link to="/#how-it-works">{c.how}</Link><Link to="/#about">{c.about}</Link><Link className="home-sign-in" to={me.data?'/discover':'/login'}>{me.data?c.discover:c.signIn}</Link></nav><div className="home-header-actions"><div className="language" aria-label={t('Language preference')}>{(['en','ne'] as const).map(value=><button key={value} aria-pressed={language===value} className={language===value?'active':''} disabled={me.isPending||preference.isPending} onClick={()=>change(value)}>{value==='en'?'EN':'नेपाली'}</button>)}</div><Link className="btn primary home-start" to="/signup">{c.start}</Link></div>{preference.isError&&<p className="home-language-error" role="alert">{t('Something went wrong. Please try again.')}</p>}</header>;
}

type PublishedCatalogue={count:number;results:Scheme[]};

function usePublished(language:Lang,category?:string){
  return useQuery({queryKey:['published-home',language,category||'all'],
    queryFn:({signal})=>api<PublishedCatalogue>('public/catalogue/?lang='+language+(category?'&category='+encodeURIComponent(category):''),{signal}),staleTime:60000});
}

function LiveCard({language,index,onPreview}:{language:Lang;index?:number;onPreview:(scheme:Scheme)=>void}){
  const c=homeCopy[language];const me=useMe();const query=usePublished(language,index===undefined?undefined:categoryCodes[index]);
  const scheme=query.data?.results[0];
  if(!scheme)return <article className="scheme-card home-live-empty" data-category={index===undefined?'others':categoryCodes[index]} role="status"><FileText size={28}/><h3>{query.isPending?c.loading:query.isError?c.loadError:c.awaitingPublication}</h3><p>{query.isError?c.retryHint:c.awaitingBody}</p></article>;
  return <SchemeCard scheme={scheme} onPreview={()=>onPreview(scheme)} bookmarkControl={me.data?undefined:<Link className="icon-btn save" to="/login" aria-label={c.signIn}><Bookmark size={18}/></Link>}/>;
}

function Paper({language,compact=false}:{language:Lang;compact?:boolean}){
  const c=homeCopy[language];const query=usePublished(language);const scheme=query.data?.results[0];
  const source=scheme?.sources.find(item=>item.is_primary_source);
  return <div className={'home-paper '+(compact?'is-compact':'')}><div className="home-paper-top"><FileText size={19}/><span>आश्रय / {c.sourceLabel}</span></div><span className="home-paper-caption">{c.sourceNote}</span><h3>{source?.document_title||(query.isPending?c.loading:query.isError?c.loadError:c.awaitingPublication)}</h3>{source?.evidence[0]?<blockquote>{source.evidence[0]}</blockquote>:<p>{query.isError?c.retryHint:c.awaitingBody}</p>}{scheme&&<SourceAction scheme={scheme}/>}</div>;
}

function ProductStage({stage,language,onPreview}:{stage:number;language:Lang;onPreview:(scheme:Scheme)=>void}){
  const c=homeCopy[language];const me=useMe();const {t}=useI18n();const query=usePublished(language);const scheme=query.data?.results[0];
  return <div className="home-product-window"><div className="home-window-bar"><span className="home-window-brand">आ <strong>Aashraya</strong></span><span>{c.published}</span><span>EN / ने</span></div><div className="home-product-content" key={stage+'-'+language}>
    {stage===0?<><h3>{c.profileHeading}</h3>{me.data&&<p>{t('Full name')}: <strong>{me.data.full_name}</strong></p>}<p>{c.profileBody}</p><Link className="btn primary" to={me.data?'/profile':'/signup'}>{me.data?t('My profile'):c.start}</Link></>:
    stage===1?<><div className="home-demo-search"><Search size={16}/><span>{t('Search schemes')}</span></div><h3>{c.published}</h3><LiveCard language={language} onPreview={onPreview}/></>:
    scheme?<><h3>{scheme.scheme_name}</h3><Status status={scheme.timing_status}/><p>{scheme.benefit||t('Not stated')}</p><TextSection title={t('Required documents')} items={scheme.required_documents}/><SourceAction scheme={scheme}/><button className="btn primary" onClick={()=>onPreview(scheme)}>{t('Open details')}</button></>:<LiveCard language={language} onPreview={onPreview}/>}
  </div><div className="home-window-foot"><span className="home-live-dot"/>{c.reviewNotice}</div></div>;
}

function HomeFooter(){const {language}=useI18n();const c=homeCopy[language];return <footer className="home-footer"><div className="home-footer-top"><Link className="brand" to="/"><span className="brand-mark">आ</span><strong>Aashraya.</strong></Link><p>{c.footerLine}</p><nav aria-label={c.about}><Link to="/#how-it-works">{c.how}</Link><Link to="/#about">{c.about}</Link><Link to="/contact">{c.contact}</Link><Link to="/privacy">{c.privacy}</Link><Link to="/terms">{c.terms}</Link></nav></div><div className="home-footer-bottom"><span>© {new Date().getFullYear()} Aashraya</span><span>{c.nonAffiliation}</span><span>English / नेपाली</span></div></footer>}

export function HomePage(){
  const {language,t}=useI18n();const me=useMe();const c=homeCopy[language];const root=useRef<HTMLDivElement>(null);const fragment=useRef<HTMLDivElement>(null);const modal=useRef<HTMLDialogElement>(null);
  const live=usePublished(language);const first=live.data?.results[0];
  const [stage,setStage]=useState(0);const [category,setCategory]=useState(0);const [previewScheme,setPreviewScheme]=useState<Scheme|null>(null);const [province,setProvince]=useState(2);const [previewLanguage,setPreviewLanguage]=useState<Lang>(language);
  useEffect(()=>setPreviewLanguage(language),[language]);
  useEffect(()=>{
    const page=root.current;if(!page)return;
    const reduce=matchMedia('(prefers-reduced-motion: reduce)');
    const reveal=new IntersectionObserver(entries=>{entries.forEach(entry=>{if(entry.isIntersecting){entry.target.classList.add('is-visible');reveal.unobserve(entry.target)}})},{threshold:.12});
    page.querySelectorAll('.home-reveal').forEach(element=>reveal.observe(element));
    const steps=new IntersectionObserver(entries=>{entries.forEach(entry=>{if(entry.isIntersecting)setStage(Number((entry.target as HTMLElement).dataset.step))})},{rootMargin:'-25% 0px -40% 0px',threshold:0});
    page.querySelectorAll('[data-step]').forEach(element=>steps.observe(element));
    let frame=0;
    const update=()=>{frame=0;if(reduce.matches)return;const area=fragment.current;if(area){const rect=area.getBoundingClientRect();const progress=Math.max(0,Math.min(1,(innerHeight*.85-rect.top)/(innerHeight*.8+rect.height*.3)));area.style.setProperty('--gather',String(progress))}page.style.setProperty('--hero-shift',String(Math.min(scrollY*.13,120))+'px')};
    const scroll=()=>{if(!frame)frame=requestAnimationFrame(update)};window.addEventListener('scroll',scroll,{passive:true});update();
    return()=>{reveal.disconnect();steps.disconnect();window.removeEventListener('scroll',scroll);cancelAnimationFrame(frame)};
  },[]);
  function showPreview(scheme:Scheme){setPreviewScheme(scheme);modal.current?.showModal()}
  return <div className="aashraya-home" ref={root}><a className="home-skip" href="#home-main">{language==='ne'?'मुख्य सामग्रीमा जानुहोस्':'Skip to content'}</a><HomeHeader/><main id="home-main">
    <section className="home-hero"><div className="home-hero-copy"><h1><span>{c.hero1}</span><span className="home-hero-accent">{c.hero2}</span></h1><p className="home-hero-intro">{c.intro}</p><div className="home-cta-row"><Link className="btn primary home-cta" to={me.data?'/discover':'/signup'}>{c.discover}</Link><a className="home-text-link" href="#how-it-works">{c.how}</a></div></div><div className="home-hero-visual"><div className="home-hero-orbit" aria-hidden="true"/><div className="home-hero-document"><Paper language={language} compact/></div><div className="home-hero-card"><LiveCard language={language} onPreview={showPreview}/></div></div></section>

    <section className="home-problem home-section" id="the-problem"><div className="home-section-heading home-reveal"><h2>{c.problem1}<br/><span>{c.problem2}</span></h2></div><div className="home-fragment-stage" ref={fragment} style={{'--gather':0} as CSSProperties}><div className="home-fragment-lines" aria-hidden="true"/><div className="home-gather-brand"><span className="brand-mark">आ</span><span>Aashraya</span><small>{c.organized}</small><div className="home-gather-results">{c.categories.slice(0,3).map(label=><span key={label}><i/>{label}<Check size={10}/></span>)}</div></div>{c.scattered.map((label,i)=><div key={i} className={'home-fragment home-fragment-'+i}><span>{i===4?'PDF':'NOTICE'}</span><FileText size={20}/><h3>{label}</h3><div aria-hidden="true"><i/><i/><i/></div></div>)}</div></section>

    <section className="home-how home-section" id="how-it-works"><div className="home-how-intro home-reveal"><h2>{language==='ne'?'सूचनाबाट सम्भावनासम्म।':'From information to possibility.'}</h2></div><div className="home-story-layout"><div className="home-story-copy">{c.steps.map((step,index)=><article className={'home-story-step '+(stage===index?'is-current':'')} id={'home-step-'+index} data-step={index} key={index}><h3>{step.title}</h3><p>{step.body}</p><div className="home-mobile-demo"><ProductStage stage={index} language={language} onPreview={showPreview}/></div></article>)}</div><div className="home-sticky-demo"><ProductStage stage={stage} language={language} onPreview={showPreview}/></div></div></section>

    <section className="home-categories home-section"><h2 className="home-reveal">{c.categoryHeading}<br/><span>{c.categoryHeading2}</span></h2><div className="home-category-layout"><div className="home-category-list" aria-label={language==='ne'?'योजनाका श्रेणी':'Scheme categories'}>{c.categories.map((name,index)=>{const Icon=categoryIcons[index];return <button key={name} aria-pressed={category===index} onClick={()=>setCategory(index)}><Icon size={23}/><span>{name}</span></button>})}</div><div className="home-category-showcase"><span className="home-preview-label">{c.published}</span><div key={category+'-'+language} className="home-category-card"><LiveCard language={language} index={category} onPreview={showPreview}/></div><p>{c.categoryIntro}</p></div></div></section>

    <section className="home-source home-section"><div className="home-section-heading home-reveal"><h2>{c.sourceTitle}</h2><p>{c.sourceIntro}</p></div><div className="home-source-comparison"><div className="home-source-original"><Paper language={language}/><span className="home-proof-caption">{c.sourceOriginal}</span></div><div className="home-source-structured"><span className="home-mini-kicker">AASHRAYA / {c.published}</span><h3>{first?.scheme_name||c.awaitingPublication}</h3><ul>{c.sourcePoints.map(point=><li key={point}><Check size={17}/>{point}</li>)}</ul><div className="home-source-excerpt"><FileText size={17}/><p>{c.sourceCaution}</p></div></div></div><div className="home-about" id="about"><h3>{c.aboutHeading}</h3><p>{c.aboutBody}</p></div></section>

    <section className="home-nepal home-section"><div className="home-nepal-copy home-reveal"><h2>{c.nepalTitle}<br/><span>{c.nepalTitle2}</span></h2><p>{c.nepalIntro}</p></div><div className="home-landscape"><svg viewBox="0 0 1000 320" role="img" aria-label={c.landscape}><defs><pattern id="home-contours" width="28" height="28" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="currentColor" opacity=".15"/></pattern></defs><rect width="1000" height="320" fill="url(#home-contours)"/><path className="home-ridge-back" d="M0 263 80 240 130 190 170 208 230 130 260 155 305 90 360 140 412 42 470 119 514 76 570 151 630 104 696 183 730 148 804 215 851 190 928 247 1000 270"/><path className="home-ridge-front" d="M0 300 140 264 230 230 312 251 386 185 430 207 500 160 580 220 649 208 720 250 790 232 910 286 1000 300"/><path className="home-ridge-trail" d="M70 292Q200 200 350 256T620 238T940 296"/>{c.provinces.map((name,index)=><circle key={name} className={province===index?'is-selected':''} cx={890-index*123} cy={[277,260,242,218,257,225,273][index]} r={province===index?8:4}/>)}</svg><div className="home-province-list" aria-label={t('Province')}>{c.provinces.map((name,index)=><button key={name} aria-pressed={province===index} onClick={()=>setProvince(index)}>{name}</button>)}</div><div className="home-region-caption" aria-live="polite"><span>{c.selectedProvince} <strong>{c.provinces[province]}</strong></span><span>{t('federal')} / {t('provincial')} / {t('local')}</span></div><p className="home-coverage-note">{c.pilot}</p></div><div className="home-language-story"><div><h3>{c.languageDemo}</h3><p>English <span>/</span> नेपाली</p><div className="language">{(['en','ne'] as const).map(value=><button key={value} aria-pressed={previewLanguage===value} className={previewLanguage===value?'active':''} onClick={()=>setPreviewLanguage(value)}>{value==='en'?'English':'नेपाली'}</button>)}</div></div><div className="home-language-card" key={previewLanguage}><LiveCard language={previewLanguage} onPreview={showPreview}/></div></div></section>

    <section className="home-faq home-section" id="faq"><div className="home-faq-intro home-reveal"><h2>{c.faqTitle}</h2></div><div className="home-faq-list">{c.faqs.map(([question,answer],i)=><details key={i}><summary><span>{question}</span><span className="home-faq-plus" aria-hidden="true">+</span></summary><p>{answer}</p></details>)}</div></section>
    <section className="home-closing"><span className="home-closing-seal" aria-hidden="true">आ</span><h2 className="home-reveal">{c.close1}<br/>{c.close2}</h2><Link className="btn home-cta" to="/signup">{c.closeButton}</Link><span className="home-closing-line" aria-hidden="true"/></section>
  </main><HomeFooter/><dialog className="home-sample-dialog" ref={modal} aria-labelledby="home-record-title"><div className="home-dialog-head"><span className="home-mini-kicker">{c.published}</span><button className="icon-btn" onClick={()=>modal.current?.close()} aria-label={t('Close preview')}><X size={21}/></button></div>{previewScheme&&<><h2 id="home-record-title">{previewScheme.scheme_name}</h2><Status status={previewScheme.timing_status}/><p>{previewScheme.description}</p><TextSection title={t('Benefit')} items={previewScheme.benefit?[previewScheme.benefit]:[]}/><TextSection title={t('Required documents')} items={previewScheme.required_documents}/><SourceAction scheme={previewScheme}/><p className="hint">{c.aboutBody}</p><Link className="btn primary" to={me.data?'/schemes/'+previewScheme.id:'/login'} onClick={()=>modal.current?.close()}>{t('Open details')}</Link></>}</dialog></div>;
}

export function HomeInfoPage({kind}:{kind:'privacy'|'terms'|'contact'}){
  const {language}=useI18n();const c=homeCopy[language];const content=c.legal[kind];return <div className="aashraya-home"><HomeHeader/><main className="home-info"><Link className="home-text-link" to="/">{c.backHome}</Link><h1>{content.title}</h1>{content.paragraphs.map(paragraph=><p key={paragraph}>{paragraph}</p>)}</main><HomeFooter/></div>;
}
