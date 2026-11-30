"use client";
import { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeftRight, Copy, Languages, LoaderCircle, ScanText, Sparkles, Square, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { api, apiBlob } from "@/lib/api";
import { languageOptions, isTranslationReady } from "@/lib/languages";
import { useAuth } from "@/components/auth-provider";
import { spellOutForSpeech } from "@/lib/speech";

function ReaderContent() {
  const { user } = useAuth();
  const params = useSearchParams();
  const documentId = params.get("document");
  const [document, setDocument] = useState<{id:string;filename:string;status:string;ocr_text:string|null;source_language:string;detected_language:string|null;language_confidence:number|null;error_message:string|null}|null>(null);
  const [sourceText,setSourceText]=useState("");
  const [target,setTarget]=useState("en");
  const [source,setSource]=useState("bn");
  useEffect(()=>{if(user?.preferred_language && user.preferred_language !== source)setTarget(user.preferred_language)},[user?.preferred_language,source]);
  const [translated,setTranslated]=useState("");
  const [summary,setSummary]=useState("");
  const [summaryMethod,setSummaryMethod]=useState("");
  const [summaryBusy,setSummaryBusy]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [speaking,setSpeaking]=useState(false);
  const [audioLoading,setAudioLoading]=useState(false);
  const [audioUrl,setAudioUrl]=useState("");
  const [audioKey,setAudioKey]=useState("");
  const audioRef=useRef<HTMLAudioElement|null>(null);
  const [playbackMode,setPlaybackMode]=useState<"natural"|"spell">("natural");
  const canTranslate = isTranslationReady(source) && isTranslationReady(target) && source !== target;

  useEffect(()=>{
    if(!documentId)return;
    let active=true;
    let terminal=false;
    const load=async()=>{
      if (terminal) return;
      try {
        const result=await api<typeof document>("/documents/" + documentId);
        if(active&&result){
          setDocument(result);
          if (result.ocr_text) setSourceText(current => current || result.ocr_text || "");
          const detectedSource = result.detected_language || result.source_language || "en";
          setSource(detectedSource);
          setTarget(current => current === detectedSource ? (detectedSource === "en" ? "bn" : "en") : current);
          if (result.status === "completed" || result.status === "failed") terminal = true;
        }
      } catch(e) {
        if(active)setError(e instanceof Error?e.message:"Could not load document");
      }
    };
    void load();
    const timer=window.setInterval(()=>{if(!terminal)void load()},4000);
    return()=>{active=false;window.clearInterval(timer)};
  },[documentId]);

  async function translate(){
    if(!sourceText.trim()){setError("Extract or paste newspaper text before translating.");return;}
    if(source === target){setError("Choose a different destination language from the original language.");return;}
    if(!canTranslate){setError("A validated translation route is not integrated for this language yet. OCR text is available for review; the five focus languages still require a dedicated translation model.");return;}
    setError("");setBusy(true);
    try {
      const result=await api<{translated_text:string}>("/ai/translate",{
        method:"POST",
        body:JSON.stringify({text:sourceText,source_language:source,target_language:target,document_id:documentId??undefined}),
      });
      setTranslated(result.translated_text);
      setAudioUrl("");setAudioKey("");setSpeaking(false);
      setSummary("");setSummaryMethod("");
    } catch(e) {
      setError(e instanceof Error?e.message:"Translation could not be completed");
    } finally {setBusy(false)}
  }

  async function summarize(){
    if(!sourceText.trim()){setError("Extract or paste the newspaper text before creating a news brief.");return;}
    setError("");setSummary("");setSummaryMethod("");setSummaryBusy(true);
    try{
      const result=await api<{summary:string;method:string;is_extractive:boolean}>("/ai/summarize",{
        method:"POST",
        body:JSON.stringify({text:sourceText,max_sentences:3,output_language:source}),
      });
      setSummary(result.summary);
      setSummaryMethod(result.method);
    }catch(e){
      setError(e instanceof Error?e.message:"The news brief could not be generated.");
    }finally{setSummaryBusy(false);}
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
      const blob=await apiBlob("/ai/text-to-speech",{
        method:"POST",
        body:JSON.stringify({text:text.slice(0,30000),language}),
      });
      const url=URL.createObjectURL(blob);
      setAudioKey(nextKey);
      setAudioUrl(url);
    }catch(e){
      setError(e instanceof Error?e.message:"Server text-to-speech could not generate audio.");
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
    <PageTitle eyebrow="READ & UNDERSTAND" title="Your translation reader." subtitle="Translate supported regional-language newspapers into English, or translate English text into a selected Indian language. Review OCR text before translating." action={<StatusPill tone="info">Two-way translation</StatusPill>} />
    {documentId && <div className="alert alert-info" style={{marginBottom:14}}>Document: {document?.filename ?? "Loading…"} · Status: {document?.status ?? "checking"}{document?.detected_language ? ` · Detected: ${document.detected_language}` : " · Confirm the source language manually"}</div>}
    {document?.status === "failed" && <div className="alert alert-danger" style={{marginBottom:14}}>{document.error_message ?? "OCR failed"}</div>}
    {error && <div className="alert alert-danger" role="alert" style={{marginBottom:14}}>{error}</div>}
    {source === target && <div className="alert alert-info" style={{marginBottom:14}}>Choose a different destination language. The source and destination must not be the same.</div>}
    {(!isTranslationReady(source) || !isTranslationReady(target)) && <div className="alert alert-info" style={{marginBottom:14}}>Gondi, Mundari, Khasi, Garo and Kokborok are the project's primary research languages. Their OCR script baselines can be tested, but a validated translation model is not integrated yet. Do not use automatic translation for these selections.</div>}
    <div className="card reader-toolbar">
      <div style={{flex:1,minWidth:150}}><label className="form-label" htmlFor="source-select">Original language</label><select id="source-select" className="field" value={source} onChange={e=>{setSource(e.target.value);setTranslated("");setSummary("");setError("");if(e.target.value===target)setTarget(e.target.value==="en"?"bn":"en");}}>{languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}{isTranslationReady(l.code)?"":" · research only"}</option>)}</select></div>
      <ArrowLeftRight size={17} color="var(--muted)" style={{marginTop:17}}/>
      <div style={{flex:1,minWidth:150}}><label className="form-label" htmlFor="target-select">Translate into</label><select id="target-select" className="field" value={target} onChange={e=>{setTarget(e.target.value);setTranslated("");setSummary("");setError("");}}>{languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}{isTranslationReady(l.code)?"":" · research only"}</option>)}</select></div>
      <button className="btn btn-primary" disabled={!sourceText.trim()||busy||!canTranslate} onClick={()=>void translate()} style={{alignSelf:"end"}}>{busy?<><LoaderCircle size={14} className="animate-spin"/> Working…</>:<><Languages size={14}/> Translate text</>}</button>
    </div>
    <div className="reader-columns">
      <section className="card reader-panel">
        <div className="reader-panel-head"><div><strong>Original text</strong><br/><small>Editable OCR output · Review before translating</small></div><StatusPill tone={sourceText?"success":"neutral"}>{sourceText?"Text ready":"Awaiting text"}</StatusPill></div>
        <textarea aria-label="Original newspaper text" className="reader-content field" style={{border:0,borderRadius:0,resize:"vertical",minHeight:300}} placeholder={documentId?"OCR text will appear here after processing…":"Paste extracted newspaper text here, or upload a newspaper from Scan."} value={sourceText} onChange={e=>{setSourceText(e.target.value);setSummary("");setSummaryMethod("");audioRef.current?.pause();setAudioUrl("");setAudioKey("");setSpeaking(false);}}/>
        <div className="reader-actions"><button className="reader-action" onClick={()=>copy(sourceText)} disabled={!sourceText}><Copy size={13}/> Copy text</button><button className="reader-action" onClick={()=>void summarize()} disabled={!sourceText||summaryBusy}><Sparkles size={13}/>{summaryBusy?"Building brief…":"Create news brief"}</button><button className="reader-action" onClick={()=>void speak(sourceText,source)} disabled={!sourceText||audioLoading}><Volume2 size={13}/>{audioLoading?"Preparing…":speaking?"Stop audio":playbackMode==="spell"?"Spell original":"Read original aloud"}</button><button className="reader-action" onClick={()=>setSourceText("")} disabled={!sourceText}><Square size={12}/> Clear</button></div>
      </section>
      <section className="card reader-panel">
        <div className="reader-panel-head"><div><strong>Translated text</strong><br/><small>{languageOptions.find(l=>l.code===target)?.native} · {languageOptions.find(l=>l.code===target)?.name}</small></div><StatusPill tone={translated?"success":"warning"}>{translated?"Translation ready":"Not translated"}</StatusPill></div>
        {translated?<div className="reader-content">{translated}</div>:<div className="reader-empty"><ScanText size={25}/><strong>Your translated story will appear here.</strong><p>Choose a supported source and target language to translate.</p></div>}
        <div style={{padding:"0 16px 12px"}}><label className="form-label" htmlFor="reader-playback-mode">Reading style</label><select id="reader-playback-mode" className="field" value={playbackMode} onChange={e=>{setPlaybackMode(e.target.value as "natural"|"spell");audioRef.current?.pause();if("speechSynthesis" in window)window.speechSynthesis.cancel();setSpeaking(false);}}><option value="natural">Read naturally</option><option value="spell">Spell out character by character</option></select><small className="field-help">{playbackMode==="spell"?"English letters are spoken by name. Other scripts are separated into visible character clusters; the installed voice determines how each sounds.":"Read the translated text as normal sentences."}</small></div><div className="reader-actions"><button className="reader-action" onClick={()=>copy(translated)} disabled={!translated}><Copy size={13}/> Copy translation</button><button className="reader-action" onClick={()=>void speak(translated,target)} disabled={!translated||audioLoading}><Volume2 size={13}/>{audioLoading?"Preparing…":speaking?"Stop audio":playbackMode==="spell"?"Spell text":"Read translation aloud"}</button></div>
      </section>
    </div>
    {audioUrl && <div className="card" style={{padding:14,marginTop:14}}>
      <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:8}}><Volume2 size={15}/><strong>Generated speech audio</strong><span className="field-help">Server voice · Sarvam Bulbul</span></div>
      <audio ref={audioRef} controls preload="auto" src={audioUrl} onPlay={()=>setSpeaking(true)} onPause={()=>setSpeaking(false)} onEnded={()=>setSpeaking(false)} onError={()=>{setSpeaking(false);setError("The generated audio could not be decoded by this browser. Try generating it again.");}} style={{width:"100%"}}>Your browser does not support audio playback.</audio>
    </div>}
    {translated && <div className="field-help" style={{marginTop:12}}>Machine translation can miss context, dialect and named entities. Review names, places and numbers against the source before sharing or acting on the information.</div>}
    {summary && <section className="card" style={{padding:18,marginTop:14}}><div className="section-head"><div><h2>News brief</h2><p>Key facts, people, places, numbers and what remains unclear. Check every detail against the original.</p></div><StatusPill tone={summaryMethod.startsWith("extractive")?"warning":"success"}>{summaryMethod.startsWith("extractive")?"Extractive fallback":"AI news analysis"}</StatusPill></div><div style={{fontSize:13,lineHeight:1.85,whiteSpace:"pre-wrap"}}>{summary}</div></section>}
  </>;
}

export default function ReaderPage() {
  return <Suspense fallback={<div className="auth-loading"><p>Opening your reader…</p></div>}><ReaderContent /></Suspense>;
}
