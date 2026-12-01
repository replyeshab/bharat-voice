"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeftRight, Copy, Languages, LoaderCircle, ScanText, Sparkles, Square, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { api, apiBlobResponse } from "@/lib/api";
import { languageOptions, isTranslationReady } from "@/lib/languages";
import { useAuth } from "@/components/auth-provider";
import { spellOutForSpeech } from "@/lib/speech";

type NewsStory = {
  id: string;
  headline: string;
  section: string;
  article_text: string;
  summary: string;
  narration: string;
  key_points: string[];
  people: string[];
  places: string[];
  dates_and_figures: string[];
  page_numbers: number[];
  source_quotes: string[];
};
type NewsAdvertisement = {
  id: string;
  ad_type: string;
  advertiser: string | null;
  product_or_service: string;
  offer: string | null;
  short_summary: string;
  ad_text: string;
  contact_details: { phone: string[]; email: string[]; website: string[]; address: string[] };
  evidence_quotes: string[];
  page_numbers: number[];
};
type LocalizedNews = {
  stories: { id: string; headline: string; summary: string; narration: string; key_points: string[] }[];
  advertisements: { id: string; short_summary: string }[];
  target_language: string;
};
type NewsDeskResult = {
  stories: NewsStory[];
  advertisements: NewsAdvertisement[];
  ad_count: number;
  ad_pages: number[];
  message: string;
  segments_reviewed?: number;
  candidate_stories_reviewed?: number;
  candidate_ads_reviewed?: number;
  localized?: LocalizedNews;
  source_language?: string;
  target_language?: string;
  cached?: boolean;
};

function ReaderContent() {
  const { user } = useAuth();
  const params = useSearchParams();
  const documentId = params.get("document");
  const [document, setDocument] = useState<{id:string;filename:string;status:string;ocr_text:string|null;source_language:string;detected_language:string|null;language_confidence:number|null;error_message:string|null}|null>(null);
  const [sourceText,setSourceText]=useState("");
  const [target,setTarget]=useState("en");
  const [source,setSource]=useState("bn");
  useEffect(()=>{if(user?.preferred_language)setTarget(user.preferred_language)},[user?.preferred_language]);
  const [translated,setTranslated]=useState("");
  const [newsDeskResult,setNewsDeskResult]=useState<NewsDeskResult|null>(null);
  const [newsDeskState,setNewsDeskState]=useState<"idle"|"loading"|"ready"|"failed">("idle");
  const [selectedStoryId,setSelectedStoryId]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [speaking,setSpeaking]=useState(false);
  const [audioLoading,setAudioLoading]=useState(false);
  const [audioUrl,setAudioUrl]=useState("");
  const [audioProvider,setAudioProvider]=useState("");
  const [audioKey,setAudioKey]=useState("");
  const audioRef=useRef<HTMLAudioElement|null>(null);
  const autoExtractionDocumentRef=useRef<string|null>(null);
  const autoExtractionStartedRef=useRef(false);
  const [adTranslations,setAdTranslations]=useState<Record<string,string>>({});
  const [adTranslationBusy,setAdTranslationBusy]=useState<Record<string,boolean>>({});
  const [playbackMode,setPlaybackMode]=useState<"natural"|"spell">("natural");
  const selectedStory = newsDeskResult?.stories.find(story=>story.id===selectedStoryId) ?? newsDeskResult?.stories[0] ?? null;
  const selectedStoryTranslation = selectedStory
    ? newsDeskResult?.localized?.stories.find(item=>item.id===selectedStory.id) ?? null
    : null;
  const briefLanguage = newsDeskResult?.localized?.target_language ?? target;
  const canTranslate = isTranslationReady(source) && isTranslationReady(target) && source !== target;

  useEffect(()=>{
    if(!documentId)return;
    if(autoExtractionDocumentRef.current!==documentId){
      autoExtractionDocumentRef.current=documentId;
      autoExtractionStartedRef.current=false;
      setDocument(null);
      setSourceText("");
      setNewsDeskResult(null);
      setNewsDeskState("idle");
      setSelectedStoryId("");
      setAdTranslations({});
      setTranslated("");
    }
    let active=true;
    let terminal=false;
    const load=async()=>{
      if(terminal)return;
      try{
        const result=await api<typeof document>("/documents/"+documentId);
        if(!active||!result)return;
        setDocument(result);
        if(result.ocr_text)setSourceText(current=>current||result.ocr_text||"");
        const detectedSource=result.detected_language||result.source_language||"en";
        setSource(detectedSource);
        if(result.status==="completed"||result.status==="failed"){
          terminal=true;
          if(result.status==="completed"&&!autoExtractionStartedRef.current){
            autoExtractionStartedRef.current=true;
            setNewsDeskState("loading");
            setError("");
            void api<NewsDeskResult>("/ai/extract-news",{
              method:"POST",
              body:JSON.stringify({document_id:documentId,force:false}),
            }).then(news=>{
              if(!active)return;
              setNewsDeskResult(news);
              setSelectedStoryId(news.stories[0]?.id??"");
              setNewsDeskState("ready");
            }).catch(e=>{
              if(!active)return;
              setNewsDeskState("failed");
              setError(e instanceof Error?e.message:"The AI editorial desk could not analyse this newspaper.");
            });
          }
        }
      }catch(e){
        if(active)setError(e instanceof Error?e.message:"Could not load document");
      }
    };
    void load();
    const timer=window.setInterval(()=>{if(!terminal)void load()},4000);
    return()=>{active=false;window.clearInterval(timer)};
  },[documentId]);

  async function findNewsStories(force=false){
    if(!documentId){setError("Upload a newspaper and open it in the Reader before running the AI News Desk.");return;}
    if(!document || document.status!=="completed"){setError("Wait until newspaper OCR is complete.");return;}
    setError("");setNewsDeskState("loading");
    try{
      const result=await api<NewsDeskResult>("/ai/extract-news",{
        method:"POST",
        body:JSON.stringify({document_id:documentId,force}),
      });
      setNewsDeskResult(result);
      setSelectedStoryId(result.stories[0]?.id??"");
      setTranslated("");
      setAudioUrl("");setAudioKey("");setSpeaking(false);
      setNewsDeskState("ready");
    }catch(e){
      setNewsDeskState("failed");
      setError(e instanceof Error?e.message:"The AI editorial desk could not separate the news stories.");
    }
  }

  async function translateAdvertisement(ad: NewsAdvertisement){
    if(!canTranslate){setError("Choose a supported translation language different from the newspaper's original language.");return;}
    setError("");
    setAdTranslationBusy(current=>({...current,[ad.id]:true}));
    try{
      const result=await api<{translated_text:string}>("/ai/translate",{
        method:"POST",
        body:JSON.stringify({
          text:ad.ad_text,
          source_language:source,
          target_language:target,
          document_id:documentId??undefined,
        }),
      });
      setAdTranslations(current=>({...current,[ad.id]:result.translated_text}));
    }catch(e){
      setError(e instanceof Error?e.message:"This advertisement could not be translated.");
    }finally{
      setAdTranslationBusy(current=>({...current,[ad.id]:false}));
    }
  }

  async function translate(){
    if(!selectedStory){setError("First run the AI News Desk to extract a story.");return;}
    if(source === target){setError("Choose a different destination language from the original language.");return;}
    if(!canTranslate){setError("A validated translation route is not integrated for this language yet.");return;}
    setError("");setBusy(true);
    try {
      const result=await api<{translated_text:string}>("/ai/translate",{
        method:"POST",
        body:JSON.stringify({text:selectedStory.article_text,source_language:source,target_language:target,document_id:documentId??undefined}),
      });
      setTranslated(result.translated_text);
      setAudioUrl("");setAudioKey("");setSpeaking(false);
    } catch(e) {
      setError(e instanceof Error?e.message:"Translation could not be completed");
    } finally {setBusy(false)}
  }

  async function speak(text: string, language: string){
    if(!text.trim()){setError("There is no text to read yet.");return;}
    setError("");

    if(speaking){
      audioRef.current?.pause();
      if("speechSynthesis" in window) window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }

    if(playbackMode==="spell"){
      setAudioUrl("");
      setAudioKey("");
      if(!("speechSynthesis" in window)){
        setError("Character-by-character playback is not available in this browser.");
        return;
      }
      const spokenText=spellOutForSpeech(text,language);
      const utterance=new SpeechSynthesisUtterance(spokenText);
      utterance.lang=language;
      utterance.rate=0.78;
      const voice=window.speechSynthesis.getVoices().find(item=>item.lang.toLowerCase().startsWith(language.toLowerCase()));
      if(!voice){
        setError(`No browser voice is installed for ${languageOptions.find(l=>l.code===language)?.name??language}. Natural reading uses the server voice; spelling mode requires a browser voice.`);
        return;
      }
      utterance.voice=voice;
      utterance.onend=()=>setSpeaking(false);
      utterance.onerror=()=>{setSpeaking(false);setError("The installed browser voice could not spell this script.");};
      window.speechSynthesis.cancel();
      window.speechSynthesis.speak(utterance);
      setSpeaking(true);
      return;
    }

    const nextKey=language+":"+text;
    if(audioUrl && audioKey===nextKey && audioRef.current){
      try{
        await audioRef.current.play();
        setSpeaking(true);
      }catch{
        setError("Audio is ready. Press Play in the audio player below.");
      }
      return;
    }

    setAudioLoading(true);
    setAudioUrl("");
    setAudioKey("");
    try{
      const audioResult=await apiBlobResponse("/ai/text-to-speech",{
        method:"POST",
        body:JSON.stringify({text:text.slice(0,30000),language}),
      });
      const url=URL.createObjectURL(audioResult.blob);
      setAudioProvider(audioResult.headers.get("X-Speech-Provider") || "Server speech provider");
      setAudioKey(nextKey);
      setAudioUrl(url);
    }catch(e){
      const shortLanguage=language.toLowerCase().split("-",1)[0];
      const browserVoice="speechSynthesis" in window
        ? window.speechSynthesis.getVoices().find(voice=>voice.lang.toLowerCase().startsWith(shortLanguage))
        : undefined;
      if(browserVoice){
        window.speechSynthesis.cancel();
        const utterance=new SpeechSynthesisUtterance(text);
        utterance.lang=language;
        utterance.voice=browserVoice;
        utterance.onstart=()=>setSpeaking(true);
        utterance.onend=()=>setSpeaking(false);
        utterance.onerror=()=>{setSpeaking(false);setError("The installed browser voice could not read this script.");};
        window.speechSynthesis.speak(utterance);
        setError("Server speech is unavailable; using the installed browser voice for this language.");
      }else{
        setError(e instanceof Error?e.message:"Server text-to-speech could not generate audio. No matching browser voice is installed.");
      }
    }finally{
      setAudioLoading(false);
    }
  }

  useEffect(()=>{
    if(!audioUrl || !audioRef.current) return;
    void audioRef.current.play().then(()=>setSpeaking(true)).catch(()=>{
      setNoticeForAudio();
    });
    function setNoticeForAudio(){
      setError("Your audio is ready. Press Play in the audio player to listen.");
    }
  },[audioUrl]);

  useEffect(()=>()=>{if(audioUrl)URL.revokeObjectURL(audioUrl)},[audioUrl]);

  function copy(text:string){void navigator.clipboard?.writeText(text).catch(()=>setError("Clipboard permission was not granted."));}

  return <>
    <PageTitle
      eyebrow="AI NEWS DESK"
      title="Your newspaper, understood."
      subtitle="After OCR, BharatVoice uses an LLM editorial desk to find the news, keep ads in a separate short directory, translate the brief into your preferred language and read the selected story aloud."
      action={<StatusPill tone="info">LLM editorial desk</StatusPill>}
    />
    {documentId && <div className="alert alert-info" style={{marginBottom:14}}>
      Newspaper: {document?.filename ?? "Loading…"} · OCR: {document?.status ?? "checking"} · Source language: {languageOptions.find(l=>l.code===source)?.name??source}
    </div>}
    {error && <div className="alert alert-danger" role="alert" style={{marginBottom:14}}>{error}</div>}
    {!documentId && <div className="alert alert-info" style={{marginBottom:14}}>Upload a newspaper from Scan, then open it here to run intelligent news extraction.</div>}

    <section className="card" style={{padding:18,marginBottom:16}}>
      <div className="section-head">
        <div>
          <h2 style={{margin:"0 0 6px"}}>The AI editorial desk</h2>
          <p style={{margin:0}}>It separates reported news from commercial ads. News gets a clear summary and narration; advertisements are counted and described briefly, with company and contact details where the OCR actually contains them. Weather, stock widgets and page furniture are omitted.</p>
        </div>
        <StatusPill tone={newsDeskState==="ready"?"success":newsDeskState==="failed"?"danger":"neutral"}>
          {newsDeskState==="loading"?"Analysing page":newsDeskState==="ready"?"Editorial pass complete":newsDeskState==="failed"?"Needs retry":"Not analysed"}
        </StatusPill>
      </div>
      <div style={{display:"flex",gap:10,alignItems:"center",flexWrap:"wrap",marginTop:14}}>
        <button className="btn btn-primary" onClick={()=>void findNewsStories(false)} disabled={!documentId||document?.status!=="completed"||newsDeskState==="loading"}>
          {newsDeskState==="loading"?<><LoaderCircle size={14} className="animate-spin"/> Finding the news…</>:<><Sparkles size={14}/> Analyse news & ads</>}
        </button>
        {newsDeskState==="ready" && <button className="btn btn-secondary" onClick={()=>void findNewsStories(true)}>Run editorial filter again</button>}
        {newsDeskResult?.cached && <StatusPill tone="success">Cached · no new model calls</StatusPill>}
      </div>
      <p className="field-help" style={{marginTop:10}}>
        The editorial pass starts automatically when OCR completes. It supports up to 24 text segments and can use up to 25 extraction/consolidation calls plus one preferred-language brief translation. Results are cached per upload. A rerun makes fresh calls. OCR or the LLM can still miss text or misclassify content, so source excerpts remain available.
      </p>
    </section>

    {newsDeskResult && newsDeskResult.stories.length===0 && <section className="card" style={{padding:18,marginBottom:16}}>
      <h2 style={{marginTop:0}}>No verifiable news stories found</h2>
      <p>{newsDeskResult.message}</p>
      <p className="field-help">Advertisements, when detected, are still listed separately below. A page may be mostly ads or have OCR that is too fragmented to support a reliable story.</p>
    </section>}

    {newsDeskResult && newsDeskResult.stories.length>0 && <>
      <div className="section-head" style={{marginBottom:12}}>
        <div>
          <h2 style={{margin:"0 0 4px"}}>News stories</h2>
          <p style={{margin:0}}>{newsDeskResult.stories.length} stories identified · {newsDeskResult.segments_reviewed??"—"} text segments reviewed · Brief language: {languageOptions.find(l=>l.code===newsDeskResult.target_language)?.name??newsDeskResult.target_language??source}</p>
        </div>
        <StatusPill tone="success">News and ads separated</StatusPill>
      </div>
      <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(230px,1fr))",gap:12,marginBottom:16}}>
        {newsDeskResult.stories.map((story,index)=>{
          const translatedStory=newsDeskResult.localized?.stories.find(item=>item.id===story.id);
          return <button
            key={story.id}
            type="button"
            onClick={()=>{setSelectedStoryId(story.id);setTranslated("");setAudioUrl("");setAudioKey("");setSpeaking(false);}}
            aria-pressed={selectedStory?.id===story.id}
            className="card"
            style={{padding:16,textAlign:"left",cursor:"pointer",border:selectedStory?.id===story.id?"1px solid var(--accent)":"1px solid var(--line)",background:selectedStory?.id===story.id?"var(--surface-2)":"var(--surface)"}}
          >
            <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:8,marginBottom:9}}>
              <StatusPill tone="info">{story.section}</StatusPill>
              <span className="field-help">Story {index+1}</span>
            </div>
            <strong style={{display:"block",fontSize:15,lineHeight:1.45}}>{translatedStory?.headline||story.headline}</strong>
            <p style={{fontSize:12,lineHeight:1.65,margin:"9px 0"}}>{translatedStory?.summary||story.summary}</p>
            <span className="field-help">Page {story.page_numbers.length?story.page_numbers.join(", "):"not identified"}</span>
          </button>;
        })}
      </div>

      {selectedStory && <section className="card" style={{padding:20,marginBottom:16}}>
        <div className="section-head">
          <div>
            <StatusPill tone="info">{selectedStory.section}</StatusPill>
            <h2 style={{fontSize:21,lineHeight:1.4,margin:"10px 0 4px"}}>{selectedStoryTranslation?.headline||selectedStory.headline}</h2>
            <p className="field-help">Pages {selectedStory.page_numbers.length?selectedStory.page_numbers.join(", "):"not identified"}</p>
          </div>
          <StatusPill tone="success">Selected story</StatusPill>
        </div>
        <p style={{fontSize:15,lineHeight:1.8}}>{selectedStoryTranslation?.summary||selectedStory.summary}</p>
        {(selectedStoryTranslation?.key_points??selectedStory.key_points).length>0 && <>
          <h3 style={{fontSize:13,marginBottom:8}}>What matters</h3>
          <ul style={{paddingLeft:20,marginTop:0,lineHeight:1.8}}>{(selectedStoryTranslation?.key_points??selectedStory.key_points).map((point,index)=><li key={index}>{point}</li>)}</ul>
        </>}
        {(selectedStory.people.length>0||selectedStory.places.length>0||selectedStory.dates_and_figures.length>0) && <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(170px,1fr))",gap:10,marginTop:14}}>
          {selectedStory.people.length>0 && <div><strong style={{fontSize:12}}>People / organisations</strong><p className="field-help">{selectedStory.people.join(" · ")}</p></div>}
          {selectedStory.places.length>0 && <div><strong style={{fontSize:12}}>Places</strong><p className="field-help">{selectedStory.places.join(" · ")}</p></div>}
          {selectedStory.dates_and_figures.length>0 && <div><strong style={{fontSize:12}}>Dates / figures</strong><p className="field-help">{selectedStory.dates_and_figures.join(" · ")}</p></div>}
        </div>}
        <div className="reader-actions" style={{marginTop:14}}>
          <button className="reader-action" onClick={()=>void speak(selectedStoryTranslation?.narration||selectedStory.narration,selectedStoryTranslation?briefLanguage:source)} disabled={audioLoading}><Volume2 size={13}/>{audioLoading?"Preparing…":speaking?"Stop audio":"Read news aloud"}</button>
          <button className="reader-action" onClick={()=>void speak(selectedStory.article_text,source)} disabled={audioLoading}><Volume2 size={13}/>Read full article</button>
          <button className="reader-action" onClick={()=>void translate()} disabled={busy||!canTranslate}><Languages size={13}/>{busy?"Translating…":"Translate this story"}</button>
          <button className="reader-action" onClick={()=>copy(selectedStory.article_text)}><Copy size={13}/>Copy clean article</button>
        </div>
        {translated && <section style={{marginTop:16,padding:14,borderRadius:12,background:"var(--surface-2)"}}>
          <div className="section-head"><strong>Translated story · {languageOptions.find(l=>l.code===target)?.name}</strong><button className="reader-action" onClick={()=>void speak(translated,target)}><Volume2 size={13}/>Read translation aloud</button></div>
          <div style={{whiteSpace:"pre-wrap",fontSize:13,lineHeight:1.8}}>{translated}</div>
        </section>}
        <details style={{marginTop:16}}>
          <summary style={{cursor:"pointer",fontWeight:600,fontSize:13}}>Read full clean article and source evidence</summary>
          <div style={{marginTop:12,whiteSpace:"pre-wrap",fontSize:13,lineHeight:1.8}}>{selectedStory.article_text}</div>
          <h3 style={{fontSize:12,marginTop:18}}>Matched excerpts from the original OCR</h3>
          {selectedStory.source_quotes.map((quote,index)=><blockquote key={index} style={{margin:"8px 0",padding:"10px 12px",borderLeft:"3px solid var(--accent)",background:"var(--surface-2)",fontSize:12,lineHeight:1.7}}>{quote}</blockquote>)}
        </details>
      </section>}
    </>}

    {newsDeskResult && <section className="card" style={{padding:18,marginBottom:16}}>
      <div className="section-head">
        <div>
          <h2 style={{margin:"0 0 4px"}}>Advertisements detected</h2>
          <p style={{margin:0}}>{newsDeskResult.ad_count??newsDeskResult.advertisements?.length??0} distinct ads · {newsDeskResult.ad_pages?.length??0} pages containing ads</p>
        </div>
        <StatusPill tone="info">Short directory</StatusPill>
      </div>
      {(newsDeskResult.advertisements??[]).length===0
        ? <p className="field-help" style={{marginTop:12}}>No advertisements with verifiable OCR excerpts were identified on this upload.</p>
        : <div style={{display:"grid",gap:12,marginTop:14}}>
          {newsDeskResult.advertisements.map((ad,index)=>{
            const localizedAd=newsDeskResult.localized?.advertisements.find(item=>item.id===ad.id);
            const translation=adTranslations[ad.id];
            const contacts=Object.entries(ad.contact_details??{}).filter(([,values])=>values.length>0);
            return <article key={ad.id} style={{padding:14,border:"1px solid var(--line)",borderRadius:12,background:"var(--surface)"}}>
              <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",gap:8,flexWrap:"wrap"}}>
                <StatusPill tone="neutral">{ad.ad_type.replaceAll("_"," ")}</StatusPill>
                <span className="field-help">Ad {index+1} · Page {ad.page_numbers.length?ad.page_numbers.join(", "):"not identified"}</span>
              </div>
              <h3 style={{fontSize:15,margin:"10px 0 5px"}}>{ad.advertiser||"Advertiser not identified in OCR"}</h3>
              <p style={{fontSize:13,lineHeight:1.7,margin:"0 0 8px"}}>{localizedAd?.short_summary||ad.short_summary}</p>
              {ad.product_or_service && <p className="field-help" style={{margin:"4px 0"}}>Product / service: {ad.product_or_service}</p>}
              {ad.offer && <p className="field-help" style={{margin:"4px 0"}}>Offer: {ad.offer}</p>}
              {contacts.length>0 && <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(170px,1fr))",gap:8,marginTop:9}}>
                {contacts.map(([kind,values])=><div key={kind}><strong style={{fontSize:11,textTransform:"capitalize"}}>{kind}</strong><p className="field-help">{values.join(" · ")}</p></div>)}
              </div>}
              <div className="reader-actions" style={{marginTop:10}}>
                <button className="reader-action" onClick={()=>void speak(localizedAd?.short_summary||ad.short_summary,localizedAd?briefLanguage:source)} disabled={audioLoading}><Volume2 size={13}/>Read short ad summary</button>
                <button className="reader-action" onClick={()=>void translateAdvertisement(ad)} disabled={!canTranslate||!!adTranslationBusy[ad.id]}><Languages size={13}/>{adTranslationBusy[ad.id]?"Translating…":translation?"Re-translate full ad":"Translate full ad"}</button>
              </div>
              {translation && <div style={{marginTop:12,padding:12,borderRadius:9,background:"var(--surface-2)"}}>
                <div className="section-head"><strong>Full advertisement · {languageOptions.find(l=>l.code===target)?.name??target}</strong><button className="reader-action" onClick={()=>void speak(translation,target)} disabled={audioLoading}><Volume2 size={13}/>Read translated ad</button></div>
                <p style={{whiteSpace:"pre-wrap",fontSize:13,lineHeight:1.8}}>{translation}</p>
              </div>}
              <details style={{marginTop:10}}>
                <summary style={{cursor:"pointer",fontSize:12,fontWeight:600}}>Inspect original ad text and OCR evidence</summary>
                <p style={{whiteSpace:"pre-wrap",fontSize:12,lineHeight:1.75}}>{ad.ad_text}</p>
                {ad.evidence_quotes.map((quote,quoteIndex)=><blockquote key={quoteIndex} style={{margin:"6px 0",padding:"8px 10px",borderLeft:"3px solid var(--accent)",background:"var(--surface-2)",fontSize:11}}>{quote}</blockquote>)}
              </details>
            </article>;
          })}
        </div>}
    </section>}

    <details className="card" style={{padding:16,marginBottom:16}}>
      <summary style={{cursor:"pointer",fontWeight:600}}>Show original OCR text (includes advertisements and page clutter)</summary>
      <p className="field-help">This is the raw recognition output. It is kept for transparency and correction, but BharatVoice does not use this entire text as the default narration.</p>
      <textarea aria-label="Original newspaper OCR text" className="field" style={{resize:"vertical",minHeight:220}} placeholder="Original OCR text will appear here after processing…" value={sourceText} onChange={e=>{setSourceText(e.target.value);setTranslated("");audioRef.current?.pause();setAudioUrl("");setAudioKey("");setSpeaking(false);}}/>
      <button className="reader-action" style={{marginTop:8}} onClick={()=>copy(sourceText)} disabled={!sourceText}><Copy size={13}/>Copy raw OCR text</button>
    </details>

    <section className="card" style={{padding:16}}>
      <div className="section-head">
        <div><strong>Language and reading controls</strong><p className="field-help">Choose the language printed in the newspaper and the language you want for translation.</p></div>
      </div>
      <div className="reader-toolbar" style={{marginTop:12}}>
        <div style={{flex:1,minWidth:150}}>
          <label className="form-label" htmlFor="source-select">Original language</label>
          <select id="source-select" className="field" value={source} onChange={e=>{setSource(e.target.value);setTranslated("");if(e.target.value===target)setTarget(e.target.value==="en"?"bn":"en");}}>
            {languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}{isTranslationReady(l.code)?"":" · research only"}</option>)}
          </select>
        </div>
        <ArrowLeftRight size={17} color="var(--muted)" style={{marginTop:17}}/>
        <div style={{flex:1,minWidth:150}}>
          <label className="form-label" htmlFor="target-select">Translate into</label>
          <select id="target-select" className="field" value={target} onChange={e=>{setTarget(e.target.value);setTranslated("");}}>
            {languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}{isTranslationReady(l.code)?"":" · research only"}</option>)}
          </select>
        </div>
      </div>
      <div style={{paddingTop:12}}>
        <label className="form-label" htmlFor="reader-playback-mode">Reading style</label>
        <select id="reader-playback-mode" className="field" value={playbackMode} onChange={e=>{setPlaybackMode(e.target.value as "natural"|"spell");audioRef.current?.pause();if("speechSynthesis" in window)window.speechSynthesis.cancel();setSpeaking(false);}}>
          <option value="natural">Read naturally</option>
          <option value="spell">Spell out character by character</option>
        </select>
        <small className="field-help">Natural reading uses server-generated speech. Spelling mode depends on a browser voice installed for the selected script.</small>
      </div>
    </section>

    {audioUrl && <div className="card" style={{padding:14,marginTop:14}}>
      <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:8}}><Volume2 size={15}/><strong>Generated speech audio</strong><span className="field-help">Server voice · {audioProvider || "configured provider"}</span></div>
      <audio ref={audioRef} controls preload="auto" src={audioUrl} onPlay={()=>setSpeaking(true)} onPause={()=>setSpeaking(false)} onEnded={()=>setSpeaking(false)} onError={()=>{setSpeaking(false);setError("The generated audio could not be decoded by this browser. Try generating it again.");}} style={{width:"100%"}}>Your browser does not support audio playback.</audio>
    </div>}
  </>;
}

export default function ReaderPage() {
  return <Suspense fallback={<div className="auth-loading"><p>Opening your reader…</p></div>}><ReaderContent /></Suspense>;
}
