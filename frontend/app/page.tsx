"use client";
import {useEffect,useState,useRef,FormEvent} from "react";
import labels from "./labels.json";
import {parseFrames, type WebSource} from "./stream";
import Image from "next/image";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
type Tone="formal"|"balanced"|"friendly";
type Model={id:string;name?:string;context?:number;free?:boolean;pricing?:Record<string,string>};
type Provider={id:string;status:string;models?:Model[];setup_key?:string|null;issue?:string};
type Msg={role:string;content:string;provider?:string;model?:string;elapsed_seconds?:number|null;complete?:boolean;truncated?:boolean;sources?:WebSource[]};
type Conv={id:string;title:string};
type Job={id:string;messages:Msg[];started:number;controller:AbortController;cancelled?:boolean};
const API=process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8001";
const serviceNames:Record<string,string>={ollama:"Ollama",openrouter:"OpenRouter",openai:"OpenAI",anthropic:"Anthropic",gemini:"Google Gemini",sakana:"Sakana AI"};
const serviceName=(id:string)=>serviceNames[id]||id;
function httpsLink(value:unknown){
 if(typeof value!=="string")return undefined;
 try{const url=new URL(value);return url.protocol==="https:"?url.href:undefined;}catch{return undefined;}
}
async function api(path:string,init?:RequestInit){
 const r=await fetch(API+path,init); if(!r.ok) throw Error("Request failed ("+r.status+")"); return r;
}
function monotonicMilliseconds(){return performance.now();}
export default function Home(){
 const [lang,setLang]=useState<"en"|"ja">("en");
 const [answerLang,setAnswerLang]=useState<"auto"|"en"|"ja">("auto");
 const t=labels[lang];
 const statusText=(s:string)=>(t.statuses as Record<string,string>)[s]||s;
 useEffect(()=>{document.documentElement.lang=lang;},[lang]);
 const [providers,setProviders]=useState<Provider[]>([]);
 const [provider,setProvider]=useState("ollama"),[model,setModel]=useState("gpt-oss:latest");
 const [convs,setConvs]=useState<Conv[]>([]),[cid,setCid]=useState<string|null>(null);
 const [messages,setMessages]=useState<Msg[]>([]),[draft,setDraft]=useState("");
 const [tone,setTone]=useState<Tone>("balanced");
 const [webConfigured,setWebConfigured]=useState(false);
 const [webSearch,setWebSearch]=useState(false);
 const [mode,setMode]=useState("standard"),[busy,setBusy]=useState(false),[error,setError]=useState("");
 const [view,setView]=useState("chat"),[items,setItems]=useState<Record<string,unknown>[]>([]);
 const [query,setQuery]=useState("");
 const [menuOpen,setMenuOpen]=useState(false);
 const [settingsOpen,setSettingsOpen]=useState(false);
 const [leftCollapsed,setLeftCollapsed]=useState(false);
 const [rightCollapsed,setRightCollapsed]=useState(false);
 useEffect(()=>{
  const historyQuery=window.matchMedia("(max-width:760px)");
  const settingsQuery=window.matchMedia("(max-width:1100px)");
  const update=()=>{setMenuOpen(false);setSettingsOpen(false);};
  update();
  historyQuery.addEventListener("change",update);
  settingsQuery.addEventListener("change",update);
  return ()=>{historyQuery.removeEventListener("change",update);settingsQuery.removeEventListener("change",update);};
 },[]);
 useEffect(()=>{
  if(!menuOpen&&!settingsOpen)return;
  const closeOnEscape=(event:KeyboardEvent)=>{
   if(event.key==="Escape"){setMenuOpen(false);setSettingsOpen(false);}
  };
  window.addEventListener("keydown",closeOnEscape);
  return ()=>window.removeEventListener("keydown",closeOnEscape);
 },[menuOpen,settingsOpen]);
 const [providersLoaded,setProvidersLoaded]=useState(false);
 const [checking,setChecking]=useState(false);
 const [checkFailed,setCheckFailed]=useState(false);
 const [checkedAt,setCheckedAt]=useState<Date|null>(null);
 const [deletingId,setDeletingId]=useState<string|null>(null);
 const end=useRef<HTMLDivElement>(null);
 const composerInput=useRef<HTMLTextAreaElement>(null);
 const jobs=useRef(new Map<string,Job>());
 const [runningIds,setRunningIds]=useState<string[]>([]);
 const active=useRef<string|null>(null);
 const navigation=useRef(0);
 const historyVersion=useRef(0);
 const failures=useRef(new Set<string>());
 const [loading,setLoading]=useState(false);
 const [elapsed,setElapsed]=useState(0);
 const selected=providers.find(p=>p.id===provider);
 const [localCatalog,setLocalCatalog]=useState<string[]>([]);
 const [pulling,setPulling]=useState(false);
 useEffect(()=>{
  let stopped=false;
  let retry:number|undefined;
  async function loadCatalog(){
   try{
    const data=await (await api("/ollama/catalog",{cache:"no-store"})).json();
    if(!stopped)setLocalCatalog(data.models||[]);
   }catch{if(!stopped)retry=window.setTimeout(()=>void loadCatalog(),5000);}
  }
  void loadCatalog();
  return ()=>{stopped=true;if(retry!==undefined)window.clearTimeout(retry);};
 },[]);
 const installedModels=selected?.models||[];
 const localInstalled=installedModels.some(m=>m.id===model);
 const needsDownload=provider==="ollama"&&!localInstalled&&localCatalog.includes(model);
 const serviceReady=!!selected&&(selected.status==="Connected"||selected.status==="Configured");
 const modelReady=!!model&&(provider==="ollama"?localInstalled:
  (provider==="openrouter"&&model==="openrouter/free")||installedModels.some(m=>m.id===model));
 const chatReady=providersLoaded&&serviceReady&&modelReady;
 const guidance:{title:string;detail:string}[]=[];
 const say=(ja:string,en:string)=>lang==="ja"?ja:en;
 if(!providersLoaded){
  if(checkFailed)guidance.push({title:say("Wisdom AI に接続できません","Wisdom AI is unreachable"),detail:say("Wisdom AI の起動ウィンドウを確認し、サーバーを起動してから接続を再確認してください。","Check the Wisdom AI launcher window, start the server, then check the connection again.")});
 }else if(!selected){
  guidance.push({title:say("AI接続先を選んでください","Choose an AI service"),detail:say("AI＆回答設定から Ollama または利用するクラウドサービスを選択してください。","Open AI and answer settings and select Ollama or a cloud service.")});
 }else{
  if(selected.issue==="missing_key"||selected.status==="Not Configured"){
   const key=selected.setup_key||"API_KEY";
   guidance.push({title:say(serviceName(provider)+" の API キーが必要です",serviceName(provider)+" needs an API key"),
    detail:say("公開版フォルダの .env.example を .env にコピーし、"+key+" に自分の API キーを設定してください。保存後、Wisdom AI を再起動して接続を再確認します。キーは共有しないでください。",
     "Copy .env.example to .env in the app folder and set "+key+" to your own API key. Restart Wisdom AI and check the connection. Keep your key private.")});
  }else if(!serviceReady){
   const issue=selected.issue;
   const detail=provider==="ollama"?say("Ollama を起動してください。接続先を変更した場合は .env の OLLAMA_BASE_URL も確認し、再起動後に接続を再確認してください。","Start Ollama. If you changed its address, check OLLAMA_BASE_URL in .env, restart, then check the connection."):
    issue==="auth"?say("API キーの有効性と利用権限を確認してください。"+(selected.setup_key||"")+" を修正した場合は Wisdom AI を再起動してください。","Check your API key and permissions. Restart Wisdom AI after changing "+(selected.setup_key||"the key")+"."):
    issue==="rate_limit"?say("利用上限やリクエスト頻度を確認し、時間をおいて再確認してください。","Check your service quota and rate limits, then try again later."):
    say("サービスの稼働状況、ネット接続、API キーと利用権限を確認してから再確認してください。","Check service availability, your network, API key and permissions, then check again.");
   guidance.push({title:say(serviceName(provider)+" に接続できません","Cannot connect to "+serviceName(provider)),detail});
  }
  if(serviceReady&&!modelReady){
   guidance.push({title:say("AIモデルを準備してください","Select an AI model"),
    detail:provider==="ollama"?say("AI＆回答設定で導入済みモデルを選択してください。未導入の場合はモデルを選んでダウンロードします。","In AI and answer settings, select an installed model or download one."):
     say("AI＆回答設定の AIモデルから利用するモデルを選択してください。候補がない場合はサービスの利用権限を確認して接続を再確認してください。","Select a model under AI and answer settings. If none are listed, check your account access and refresh the connection.")});
  }
 }
 const modelOptions:Model[]=provider==="ollama"
  ?[...installedModels,...localCatalog.filter(id=>!installedModels.some(m=>m.id===id)).map(id=>({id}))].sort((a,b)=>a.id.localeCompare(b.id,"en",{sensitivity:"base",numeric:true}))
  :provider==="openrouter"&&!installedModels.some(m=>m.id==="openrouter/free")
   ?[{id:"openrouter/free"},...installedModels]:installedModels;
 async function downloadModel(){
  if(!needsDownload||pulling)return;
  setPulling(true);setError("");
  try{
   const data=await (await api("/ollama/pull",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({model})})).json();
   setProviders(rows=>rows.map(p=>p.id==="ollama"?{...p,status:"Connected",models:data.models}:p));
  }catch{setError(lang==="ja"?"モデルのダウンロードに失敗しました。Ollamaの接続と空き容量を確認してください。":"Download failed. Check Ollama connectivity and disk space.");}
  finally{setPulling(false);}
 }

 async function refresh(){
  const version=++historyVersion.current;
  const rows:Conv[]=await (await api("/conversations")).json();
  if(version===historyVersion.current)setConvs(rows);
 }
 useEffect(()=>{
  let stopped=false;
  let retry:number|undefined;
  async function check(){
   try{
    const s=await (await api("/web-search/status",{cache:"no-store"})).json();
    if(stopped)return;
    setWebConfigured(s.configured===true);
    if(s.configured===true)return;
   }catch{if(stopped)return;setWebConfigured(false);}
   retry=window.setTimeout(()=>void check(),5000);
  }
  void check();
  return ()=>{stopped=true;if(retry!==undefined)window.clearTimeout(retry);};
 },[]);
 useEffect(()=>{
  void (async()=>{try{
   const prefs=await (await api("/settings")).json();
   if(prefs.tone==="formal"||prefs.tone==="balanced"||prefs.tone==="friendly")setTone(prefs.tone);
   if(prefs.language==="ja"||prefs.language==="en")setLang(prefs.language);
   else if(navigator.language.toLowerCase().startsWith("ja"))setLang("ja");
   if(prefs.answer_language==="en"||prefs.answer_language==="ja")setAnswerLang(prefs.answer_language);
   if(prefs.provider)setProvider(prefs.provider);
   if(prefs.model)setModel(prefs.model); else if(prefs.provider==="openrouter")setModel("openrouter/free"); else if(!prefs.provider||prefs.provider==="ollama")setModel("gpt-oss:latest"); else setModel("");
   void refresh().catch(()=>{});
   const rows:Provider[]=await (await api("/providers")).json();
   setProviders(rows);setProvidersLoaded(true);
   if(!prefs.model&&(!prefs.provider||prefs.provider==="ollama")){
    const first=rows.find(p=>p.id==="ollama")?.models?.[0]?.id;
    if(first)setModel(first);
   }
  }catch{setCheckFailed(true);}})();
 },[]);
 useEffect(()=>{end.current?.scrollIntoView({behavior:"smooth",block:"end"});},[messages,busy]);
 useEffect(()=>{
  if(!busy)return;
  const timer=window.setInterval(()=>{
   const job=active.current?jobs.current.get(active.current):undefined;
   if(job)setElapsed((monotonicMilliseconds()-job.started)/1000);
  },100);
  return ()=>window.clearInterval(timer);
 },[busy]);
 const answerCount=messages.filter(m=>m.role==="assistant"&&m.complete!==false&&m.content.trim()).length;
 function save(v:Record<string,string>){void api("/settings",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(v)}).catch(()=>setError(t.errorGeneric));}
 function chooseProvider(p:string){const next=p==="openrouter"?"openrouter/free":p==="ollama"?(providers.find(row=>row.id==="ollama")?.models?.[0]?.id||"gpt-oss:latest"):"";setProvider(p);setModel(next);save({provider:p,model:next});}
 function openSettings(){
  if(window.matchMedia("(max-width:1100px)").matches)setSettingsOpen(true);
  else setRightCollapsed(false);
 }
 function fresh(){
  navigation.current++;active.current=null;setLoading(false);
  setCid(null);setMessages([]);setDraft("");setBusy(false);setElapsed(0);setView("chat");setError("");
 }
 async function open(id:string){
  const ticket=++navigation.current;
  const job=jobs.current.get(id);
  active.current=id;setCid(id);setView("chat");setError("");setDraft("");
  setLoading(!job);setBusy(!!job);setElapsed(0);
  setMessages(job?job.messages:[]);
  if(job)return;
  try{
   const data:Msg[]=await (await api("/conversations/"+encodeURIComponent(id))).json();
   if(navigation.current===ticket&&active.current===id){setMessages(data);if(failures.current.delete(id))setError(t.errorGeneric);}
  }catch{if(navigation.current===ticket)setError(t.errorGeneric);}finally{if(navigation.current===ticket)setLoading(false);}
 }
 async function remove(id:string,title:string){
  const job=jobs.current.get(id);
  const confirmation=job
   ?(lang==="ja"?"回答の作成を停止して「"+title+"」を削除しますか？元に戻せません。":"Stop generating and delete “"+title+"”? This cannot be undone.")
   :t.confirmNamed.replace("{title}",title);
  if(deletingId||!window.confirm(confirmation))return;
  setDeletingId(id);setError("");
  if(job){job.cancelled=true;job.controller.abort();}
  try{
   await api("/conversations/"+encodeURIComponent(id),{method:"DELETE"});
   historyVersion.current++;
   setConvs(rows=>rows.filter(row=>row.id!==id));
   if(cid===id)fresh();
  }catch{setError(t.deleteError);}finally{setDeletingId(null);}
 }
 async function checkConnections(){
  setChecking(true);setCheckFailed(false);
  try{
   const rows:Provider[]=await (await api("/providers")).json();
   setProviders(rows);setProvidersLoaded(true);setCheckedAt(new Date());
   if(!model&&provider==="ollama"){
    const first=rows.find(p=>p.id==="ollama")?.models?.[0]?.id;
    if(first){setModel(first);save({model:first});}
   }
  }catch{setCheckFailed(true);setProvidersLoaded(false);}finally{setChecking(false);}
 }
 async function navigate(v:string){navigation.current++;active.current=null;setLoading(false);setBusy(false);setView(v);setError("");setItems([]);if(v==="usage"||v==="knowledge"){try{setItems(await (await api("/"+v)).json());}catch{setError(t.errorGeneric);}}}
 function send(e:FormEvent){e.preventDefault();void sendContent(draft);}
 async function sendContent(value:string,continuation=false){
  const content=value.trim();if(!content||busy||loading||deletingId!==null||!chatReady)return;
  if(continuation&&(!cid||!messages.at(-1)?.truncated))return;
  const key=cid||"pending-"+crypto.randomUUID();
  if(jobs.current.has(key))return;
  navigation.current++;
  const nextMessages=continuation
   ?messages.map((m,i)=>i===messages.length-1?{...m,complete:false,truncated:false}:m)
   :[...messages,{role:"user",content},{role:"assistant",content:"",provider,model,complete:false}];
  const job:Job={id:key,started:monotonicMilliseconds(),messages:nextMessages,controller:new AbortController()};
  jobs.current.set(key,job);setRunningIds([...jobs.current.keys()]);active.current=key;
  setError("");if(!continuation)setDraft("");setBusy(true);setElapsed(0);setMessages(job.messages);
  const publish=()=>{if(active.current===job.id){setMessages([...job.messages]);}};
  try{
   const r=await api("/chat",{method:"POST",signal:job.controller.signal,headers:{"Content-Type":"application/json"},body:JSON.stringify({conversation_id:cid,content,provider,model,mode,tone,answer_language:answerLang,web_search:continuation?false:webSearch,continue_response:continuation})});
   const reader=r.body!.getReader(), decoder=new TextDecoder();let buffer="";let completed=false;
   while(true){
    const {value,done}=await reader.read();if(done)break;
    buffer+=decoder.decode(value,{stream:true});
    const parsed=parseFrames(buffer);buffer=parsed.remainder;
    for(const data of parsed.events){
     if(data.conversation_id&&data.conversation_id!==job.id){
      const wasActive=active.current===job.id;
      jobs.current.delete(job.id);job.id=data.conversation_id;jobs.current.set(job.id,job);setRunningIds([...jobs.current.keys()]);
      if(wasActive){active.current=job.id;setCid(job.id);}
      void refresh().catch(()=>{});
     }
     if(data.error)throw Error(data.error);
     if(data.sources){job.messages=job.messages.map((m,i)=>i===job.messages.length-1?{...m,sources:data.sources}:m);publish();}
     if(data.text){
      const last=job.messages.length-1;
      job.messages=job.messages.map((m,i)=>i===last?{...m,content:m.content+data.text}:m);publish();
     }
     if(data.done){
      completed=true;const seconds=data.elapsed_seconds??(monotonicMilliseconds()-job.started)/1000;
      const last=job.messages.length-1;
      job.messages=job.messages.map((m,i)=>i===last?{...m,complete:true,truncated:data.truncated,elapsed_seconds:seconds}:m);publish();
     }
    }
   }
   if(!completed)throw Error("Incomplete response");
  }catch(err){
   if(job.cancelled)return;
   failures.current.add(job.id);
   if(active.current===job.id){
    failures.current.delete(job.id);
    setError(err instanceof Error&&err.message==="output_limit"?t.outputLimitEmpty:t.errorGeneric);
    job.messages=continuation?messages:job.messages.filter((m,i)=>!(i===job.messages.length-1&&m.role==="assistant"&&m.complete===false));publish();
   }
  }finally{
   if(jobs.current.get(job.id)===job)jobs.current.delete(job.id);
   setRunningIds([...jobs.current.keys()]);
   if(active.current===job.id)setBusy(false);
   if(!job.cancelled)void refresh().catch(()=>{});
  }
 }
  async function find(){try{setItems(await (await api("/knowledge?q="+encodeURIComponent(query))).json());}catch{setError(t.errorGeneric);}}
 const nav=[["chat",t.chat],["usage",t.usage],["settings",t.settings],["knowledge",t.knowledge]];


 return <div className="app-shell">
  <header className="topbar">
   <div className="brand"><Image className="brand-icon" src="/wisdom-mark.png" width={40} height={40} alt="" priority/><div className="brand-wordmark"><strong>WISDOM AI</strong><small>{t.brandLine}</small></div></div>
   <div className="topbar-summary">{t.philosophy}</div>
   <div className="header-actions">
    <div className="switch-group"><span>{t.language}</span><div className="segments">
     {(["en","ja"] as const).map(l=><button key={l} aria-pressed={lang===l} className={lang===l?"chosen":""} onClick={()=>{setLang(l);save({language:l});}}>{l.toUpperCase()}</button>)}
    </div></div>
    <div className="switch-group"><span>{t.answer}</span><div className="segments">
     {(["auto","en","ja"] as const).map(l=><button key={l} aria-label={l==="auto"?t.auto:l.toUpperCase()} aria-pressed={answerLang===l} className={answerLang===l?"chosen":""} onClick={()=>{setAnswerLang(l);save({answer_language:l});}}>{l==="auto"?t.autoLanguage:l.toUpperCase()}</button>)}
    </div></div>
    <button className="new top-new" onClick={fresh}>＋ {t.newChat}</button>
    </div>
  </header>
  <div className={`workspace${leftCollapsed?" left-collapsed":""}${rightCollapsed?" right-collapsed":""}`}>
   <button className="pane-edge-tab history-edge-tab" hidden={menuOpen||settingsOpen} aria-controls="history-pane" aria-expanded={false}
    onClick={()=>{if(window.matchMedia("(max-width:760px)").matches)setMenuOpen(true);else setLeftCollapsed(false);}}>
    <span aria-hidden="true">＋</span><span>{t.expandHistory}</span>
   </button>
   <button className="pane-edge-tab settings-edge-tab" hidden={menuOpen||settingsOpen} aria-controls="answer-settings-pane" aria-expanded={false}
    onClick={()=>{if(window.matchMedia("(max-width:1100px)").matches)setSettingsOpen(true);else setRightCollapsed(false);}}>
    <span aria-hidden="true">＋</span><span>{lang==="ja"?t.expandSettings.split(/(AI)/).map((part,i)=>part==="AI"?<span key={i} className="horizontal-ai">{part}</span>:part):t.expandSettings}</span>
   </button>
   {menuOpen&&<button className="scrim" aria-label={t.closeMenu} onClick={()=>setMenuOpen(false)}/>}
   <aside id="history-pane" className={menuOpen?"sidebar is-open":"sidebar"} aria-label={t.history}>
    <div className="side-heading">
     <div className="side-title">{t.history}</div>
     <button className="pane-collapse left-collapse" aria-label={t.collapseHistory} title={t.collapseHistory} aria-expanded={true} aria-controls="history-pane" onClick={()=>setLeftCollapsed(true)}>{t.collapsePane}</button>
     <button className="sidebar-mobile-close" aria-label={t.collapseHistory} onClick={()=>setMenuOpen(false)}>{t.closePane}</button>
    </div>
    <button className="side-new" onClick={()=>{fresh();setMenuOpen(false);}}>＋ &nbsp; {t.newChat}</button>
    <div className="history">{convs.length===0&&<p>{t.noHistory}</p>}{convs.map(c=>
     <div className={cid===c.id&&view==="chat"?"history-row selected":"history-row"} key={c.id}>
      <button className="history-open" disabled={deletingId!==null} aria-current={cid===c.id&&view==="chat"?"page":undefined} onClick={()=>{void open(c.id);setMenuOpen(false);}}><i/><span>{c.title}</span>{runningIds.includes(c.id)&&<span className="pulse-dots" aria-label={t.thinking}>•••</span>}</button>
      <button className="history-trash" disabled={deletingId!==null} aria-label={t.deleteNamed.replace("{title}",c.title)} title={t.deleteNamed.replace("{title}",c.title)} onClick={()=>void remove(c.id,c.title)}>
       <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13M10 10v7m4-7v7"/></svg>
      </button>
     </div>)}</div>
    <div className="side-foot"><span>{t.footer}</span></div>
   </aside>
   <main>
    {error&&<div role="alert" className="error">{error}</div>}
    {view==="chat"?<section className="chat">
     {messages.length===0?<div className="welcome">
      <div className="eyebrow">{t.welcomeLabel}</div><h1>{t.title}</h1>
     </div>:
     <div className="thread"><div className="answer-count">{t.answerCount.replace("{count}",String(answerCount))}</div>{messages.map((m,i)=>m.role==="user"?
      <div className="user-row" key={i}><div className="user-bubble">{m.content}</div></div>:
      <article key={i} className="answer-card"><div className="answer-meta"><span className="avatar"><WisdomMark/></span><strong>Wisdom AI</strong><small>{m.provider} {m.model&&"· "+m.model}</small>
       {busy&&i===messages.length-1?<span className="generation-time" role="status">{t.thinking} · {t.elapsed.replace("{seconds}",elapsed.toFixed(1))}<i className="pulse-dots" aria-hidden="true">•••</i></span>:typeof m.elapsed_seconds==="number"&&<span className="generation-time">{t.responseTime.replace("{seconds}",m.elapsed_seconds.toFixed(1))}</span>}
      {m.content&&<CopyButton className="copy-top" content={m.content} lang={lang} label={t.copy}/>}</div>
       <div className="content"><Markdown remarkPlugins={[remarkGfm]}>{m.content||""}</Markdown></div>
       {m.truncated&&<div className="output-warning" role="status"><p>{t.outputTruncated}</p>
        {i===messages.length-1&&<button type="button" disabled={busy||loading||!chatReady} onClick={()=>void sendContent(t.continueDraft,true)}>{lang==="ja"?"続きを依頼":"Continue answer"}</button>}
       </div>}
       {!!m.sources?.length&&<div className="web-sources"><strong>{t.webSources}</strong><ol>{m.sources.map(s=><li key={s.id}>
        {httpsLink(s.url)?<a href={httpsLink(s.url)} target="_blank" rel="noreferrer">{s.title||s.url}</a>:s.title}
        <small> · {new Date(s.retrieved_at).toLocaleString(lang)}</small>
       </li>)}</ol></div>}
       {m.content&&<CopyButton className="copy" content={m.content} lang={lang} label={t.copy}/>}
       
      </article>)}<div ref={end}/></div>}
     {!!guidance.length&&<div className="connection-guide" role="status">
       <strong>{say("チャット開始前の設定","Before starting a chat")}</strong>
       <ul>{guidance.map(item=><li key={item.title}><b>{item.title}</b><p>{item.detail}</p></li>)}</ul>
       <div className="guide-actions">
        <button type="button" onClick={openSettings}>{say("AI＆回答設定を開く","Open AI and answer settings")}</button>
        <button type="button" disabled={checking} onClick={()=>void checkConnections()}>{checking?say("確認中…","Checking…"):say("接続を再確認","Check connection")}</button>
       </div>
       {checkFailed&&<p>{say("接続確認に失敗しました。Wisdom AI の起動状態を確認してください。","Connection check failed. Check that Wisdom AI is running.")}</p>}
      </div>}
     <form onSubmit={send} className="composer">
      <textarea ref={composerInput} onKeyDown={e=>{if(e.key==="Enter"&&(e.ctrlKey||e.metaKey)&&!e.nativeEvent.isComposing){e.preventDefault();if(!busy&&!loading&&chatReady&&draft.trim())void sendContent(draft);}}} aria-label={t.composerLabel} value={draft} maxLength={12000} onChange={e=>setDraft(e.target.value)} placeholder={t.placeholder} rows={3}/>
      <div className="composer-bottom">
       <small className="send-hint">{lang==="ja"?"Ctrl / ⌘ + Enter で送信":"Ctrl / ⌘ + Enter to send"}</small>
       <button className="send" disabled={busy||loading||!chatReady||!draft.trim()}>{busy?t.thinking:t.send} ↗</button>
      </div>

     </form>
     <footer className="disclaimer">{t.disclaimer}</footer>
     {messages.length===0&&<div className="suggest">{[t.s1,t.s2,t.s3,t.s4,t.s5,t.s6].map((x,i)=><button key={x} onClick={()=>{setDraft(x);composerInput.current?.focus();}}><span aria-hidden="true">{["✳","◌","〰","◇","◎","↗"][i]}</span>{x}</button>)}</div>}

    </section>:<section className="panel">
     <div className="eyebrow">WISDOM AI</div><h1>{nav.find(n=>n[0]===view)?.[1]}</h1>
     {view==="settings"?<><p>{t.config}</p><button disabled={checking} onClick={()=>void checkConnections()}>{checking?t.checking:t.refresh}</button>
      <p role="status" aria-live="polite">{checkFailed?t.checkFailed:checking?t.checking:checkedAt?t.checkedAt.replace("{time}",checkedAt.toLocaleTimeString(lang)): ""}</p>{providers.map(p=><article key={p.id}>{serviceName(p.id)} · {statusText(p.status)}</article>)}</>:<>
     {view==="knowledge"&&<form onSubmit={e=>{e.preventDefault();void find();}}><input aria-label={t.search} value={query} onChange={e=>setQuery(e.target.value)} placeholder={t.search}/><button>{t.search}</button></form>}
     {items.length===0&&<p>{view==="knowledge"&&query?t.noResults:t.empty}</p>}
     {items.map((x,i)=><article key={i}><strong>{String(view==="knowledge"?(x.title as Record<string,string>)?.[lang]||x.id:serviceName(String(x.provider))+" / "+x.model)}</strong>
      {view==="knowledge"?<>
       <p>{String((x.summary as Record<string,string>)?.[lang]||"")}</p>
       {x.source_reference&&<p><strong>{x.source_type==="classical_primary"?t.classicalSource:t.source}</strong> · {String(x.author||"")} · {String(x.source_reference)}</p>}
       {(x.interpretation as Record<string,string>)?.[lang]&&<p><strong>{t.interpretation}</strong> · {(x.interpretation as Record<string,string>)[lang]}</p>}
       {(x.application as Record<string,string>)?.[lang]&&<p><strong>{t.application}</strong> · {(x.application as Record<string,string>)[lang]}</p>}
       {(x.evidence_notes as Record<string,string>)?.[lang]&&<p><strong>{t.evidence}</strong> · {(x.evidence_notes as Record<string,string>)[lang]}</p>}
       {(x.limitations as Record<string,string>)?.[lang]&&<p>{t.limitations} · {(x.limitations as Record<string,string>)[lang]}</p>}
       {x.publication_title&&<p>{t.source} · {httpsLink(x.source_url)?<a href={httpsLink(x.source_url)} target="_blank" rel="noreferrer">{String(x.source_name||x.publication_title)}</a>:String(x.publication_title)}</p>}
      </>:<p>{t.duration} {Number(x.elapsed).toFixed(1)} s · {t.cost} {x.cost==null?"—":"USD "+String(x.cost)} · {t.tokens} ({t.inputTokens}: {String(x.input??"—")} / {t.outputTokens}: {String(x.output??"—")})</p>}
     </article>)}</>}
    </section>}
    {view!=="chat"&&<footer className="disclaimer">{t.disclaimer}</footer>}
   </main>
   {settingsOpen&&<button className="settings-scrim" aria-label={t.closeMenu} onClick={()=>setSettingsOpen(false)}/>}
   <aside id="answer-settings-pane" className={settingsOpen?"settings-pane is-open":"settings-pane"} aria-label={t.responseSettings}>
    <section className="answer-settings">
     <div className="settings-heading"><h2>{t.responseSettings}</h2>
      <button className="pane-collapse right-collapse" aria-label={t.collapseSettings} title={t.collapseSettings} aria-expanded={true} aria-controls="answer-settings-pane" onClick={()=>setRightCollapsed(true)}>{t.collapsePane}</button>
      <button className="settings-close" onClick={()=>setSettingsOpen(false)} aria-label={t.collapseSettings}>{t.closePane}</button></div>
     <div className="controls">
      <label>{t.provider}<select disabled={busy} value={provider} onChange={e=>chooseProvider(e.target.value)}>{providers.map(p=><option key={p.id} value={p.id}>{serviceName(p.id)} · {statusText(p.status)}</option>)}</select></label>
      <label>{t.model}<select disabled={busy||pulling} value={model} onChange={e=>{setModel(e.target.value);save({model:e.target.value});}}><option value="">—</option>{modelOptions.map(m=><option key={m.id} value={m.id}>{m.name||m.id}{m.free?" · "+t.free:provider==="ollama"&&!installedModels.some(x=>x.id===m.id)?(lang==="ja"?" · 未導入":" · Not installed"):""}</option>)}</select></label>
      <label>{t.mode}<select disabled={busy} value={mode} onChange={e=>setMode(e.target.value)}><option value="standard">{t.standard}</option><option value="deep">{t.deep}</option></select></label>
      <label>{t.tone}<select disabled={busy} value={tone} onChange={e=>{const v=e.target.value as Tone;setTone(v);save({tone:v});}}><option value="formal">{t.toneFormal}</option><option value="balanced">{t.toneBalanced}</option><option value="friendly">{t.toneFriendly}</option></select></label>
     </div>
     {needsDownload&&<div className="model-download">
      <p>{lang==="ja"?"未導入のローカルモデルです。ダウンロードには容量と時間が必要です。":"This local model needs to be downloaded. It requires disk space and time."}</p>
      <button type="button" disabled={pulling||selected?.status!=="Connected"} onClick={()=>void downloadModel()}>{pulling?(lang==="ja"?"ダウンロード中…":"Downloading…"):(lang==="ja"?"モデルをダウンロード":"Download model")}</button>
     </div>}
     <label className="web-option"><input type="checkbox" checked={webSearch} disabled={!webConfigured||busy} onChange={e=>setWebSearch(e.target.checked)}/>{t.webSearch}</label>
     <p className="web-note">{webConfigured?t.webPrivacy:t.webSetup}</p>
    </section>
    <nav className="settings-navigation" aria-label={t.responseSettings}>
     {nav.filter(([v])=>v!=="chat"&&v!=="knowledge").map(([v,label])=><button className={view===v?"active":""} key={v} onClick={()=>{void navigate(v);setSettingsOpen(false);}}>{label}</button>)}
    </nav>
   </aside>
  </div>
 </div>;
}
function CopyButton({content,lang,label,className}:{content:string;lang:"en"|"ja";label:string;className:string}){
 const [state,setState]=useState<"idle"|"copied"|"failed">("idle");
 useEffect(()=>{
  if(state==="idle")return;
  const timer=window.setTimeout(()=>setState("idle"),3500);
  return ()=>window.clearTimeout(timer);
 },[state]);
 async function copy(){
  try{await navigator.clipboard.writeText(content);setState("copied");}
  catch{setState("failed");}
 }
 return <button type="button" className={className} onClick={()=>void copy()} aria-live="polite">{state==="copied"?(lang==="ja"?"コピーしました":"Copied"):state==="failed"?(lang==="ja"?"コピーできませんでした":"Copy failed"):label}</button>;
}
function WisdomMark(){
 return <svg className="wisdom-mark" viewBox="0 0 48 48" aria-hidden="true">
  <circle cx="24" cy="24" r="18" fill="none"/>
  <path d="M24 3v42M3 24h42M9 9l30 30M9 39L39 9" fill="none"/>
  <circle cx="24" cy="24" r="3" className="mark-center"/>
 </svg>;
}
