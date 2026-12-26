import {useEffect,useLayoutEffect,useRef,useState} from 'react';
import {Link,NavLink,Navigate,Outlet,Route,Routes,useLocation,useNavigate} from 'react-router-dom';
import {useMutation,useQueryClient} from '@tanstack/react-query';
import {LogOut} from 'lucide-react';
import {api,ApiError} from './api';
import {useMe} from './hooks';
import {useI18n} from './i18n';
import {ErrorState,Loading} from './components';
import {AuthPage} from './pages/Auth';
import {CataloguePage} from './pages/Catalogue';
import {ProfilePage} from './pages/Profile';
import {DetailsPage} from './pages/Details';
import {HomePage,HomeInfoPage} from './pages/Home';
import {EligibilityResultsPage} from './pages/EligibilityResults';
import type {User,Lang} from './types';

function Shell(){
  const {t,language,setLanguage}=useI18n();const me=useMe();const client=useQueryClient();const navigate=useNavigate();const [error,setError]=useState(false);
  useEffect(()=>{if(me.data)setLanguage(me.data.preferred_language)},[me.data?.preferred_language]);
  const preference=useMutation({mutationFn:(value:Lang)=>api<User>('profile/preferences/',{method:'PATCH',body:JSON.stringify({preferred_language:value})}),onSuccess:user=>{client.setQueryData(['me'],user);setLanguage(user.preferred_language)},onError:()=>setError(true)});
  const signout=useMutation({mutationFn:()=>api('auth/logout/',{method:'POST',body:'{}'}),onSuccess:()=>{client.clear();navigate('/login',{replace:true})},onError:()=>setError(true)});
  const user=me.data;
  return <><header className="top"><div className="top-inner"><Link className="brand" to="/"><span className="brand-mark">आ</span><span><strong>Aashraya</strong><small>आश्रय · {t('Independent welfare discovery')}</small></span></Link>{user&&<nav className="nav" aria-label={t('Open menu')}><NavLink to="/discover">{t('Discover & explore')}</NavLink><NavLink to="/saved">{t('Saved schemes')} <span className="save-count">{user.saved_count}</span></NavLink><NavLink to="/profile">{t('My profile')}</NavLink><NavLink to="/eligibility-results">{t('Eligibility results')}</NavLink></nav>}<div className="top-end"><div className="language" aria-label={t('Language preference')}>{(['en','ne'] as const).map(value=><button key={value} disabled={preference.isPending||me.isPending} aria-pressed={value===language} className={value===language?'active':''} onClick={()=>{setError(false);if(user)preference.mutate(value);else setLanguage(value)}}>{value==='en'?'EN':'नेपाली'}</button>)}</div>{user&&<button className="icon-btn" aria-label={t('Sign out')} disabled={signout.isPending} onClick={()=>signout.mutate()}><LogOut size={18}/></button>}</div></div></header>{error&&<div className="shell"><ErrorState retry={()=>setError(false)}/></div>}<main className={user?'shell':'auth-shell'}><Outlet/></main><footer className="footer"><span>{t('Independent discovery service. Confirm current requirements with the issuing authority.')}</span><span>{t('Not an application or approval service.')}</span></footer></>;
}
function Protected({onboarding=false}:{onboarding?:boolean}){
  const me=useMe();const location=useLocation();
  if(me.isPending)return <Loading/>;
  if(me.isError){if(me.error instanceof ApiError&&[401,403].includes(me.error.status))return <Navigate to={'/login?next='+encodeURIComponent(location.pathname+location.search)} replace/>;return <ErrorState retry={()=>me.refetch()}/>}
  if(!onboarding&&!me.data.onboarding_completed)return <Navigate to="/onboarding" replace/>;
  return <Outlet/>;
}
function ScrollPositions(){const location=useLocation();const positions=useRef(new Map<string,number>());useLayoutEffect(()=>{const key=location.pathname+location.search+location.hash;if(location.hash){requestAnimationFrame(()=>document.getElementById(location.hash.slice(1))?.scrollIntoView({behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'}))}else window.scrollTo(0,positions.current.get(key)??0);return()=>{positions.current.set(key,window.scrollY)}},[location.pathname,location.search,location.hash]);return null}
export default function App(){return <><ScrollPositions/><Routes><Route path="/" element={<HomePage/>}/><Route path="/privacy" element={<HomeInfoPage kind="privacy"/>}/><Route path="/terms" element={<HomeInfoPage kind="terms"/>}/><Route path="/contact" element={<HomeInfoPage kind="contact"/>}/><Route element={<Shell/>}><Route path="/login" element={<AuthPage/>}/><Route path="/signup" element={<AuthPage signup/>}/><Route element={<Protected onboarding/>}><Route path="/onboarding" element={<ProfilePage onboarding/>}/></Route><Route element={<Protected/>}><Route path="/discover" element={<CataloguePage/>}/><Route path="/saved" element={<CataloguePage saved/>}/><Route path="/profile" element={<ProfilePage/>}/><Route path="/eligibility-results" element={<EligibilityResultsPage/>}/><Route path="/schemes/:id" element={<DetailsPage/>}/></Route><Route path="*" element={<Navigate to="/discover" replace/>}/></Route></Routes></>}
