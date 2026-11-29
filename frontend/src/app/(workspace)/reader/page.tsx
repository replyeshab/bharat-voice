"use client";
import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowLeftRight, Copy, Languages, LoaderCircle, ScanText, Square, Volume2 } from "lucide-react";
import { PageTitle, StatusPill } from "@/components/ui";
import { api } from "@/lib/api";
import { languageOptions, isTranslationReady } from "@/lib/languages";
import { useAuth } from "@/components/auth-provider";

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
  const [summary,setSummary]=useState("");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [speaking,setSpeaking]=useState(false);
  const canTranslate = isTranslationReady(source) && isTranslationReady(target);

  useEffect(()=>{
    if(!documentId)return;
    let active=true;
    const load=async()=>{
      try {
        const result=await api<typeof document>(`/documents/${documentId}`);
        if(active&&result){
          setDocument(result);
          setSourceText(result.ocr_text??"");
          setSource(result.source_language??"en");
        }
      } catch(e) {
        if(active)setError(e instanceof Error?e.message:"Could not load document");
      }
    };
    void load();
    const timer=window.setInterval(()=>{void load()},4000);
    return()=>{active=false;window.clearInterval(timer)};
  },[documentId]);

  async function translate(){
    if(!canTranslate){setError("A validated translation model is not integrated for this language yet. OCR text is available for review; translation is a research milestone.");return;}
    setError("");setBusy(true);
    try {
      const result=await api<{translated_text:string}>("/ai/translate",{
        method:"POST",
        body:JSON.stringify({text:sourceText,source_language:source,target_language:target,document_id:documentId??undefined}),
      });
      setTranslated(result.translated_text);
      const sum=await api<{summary:string}>("/ai/summarize",{
        method:"POST",body:JSON.stringify({text:result.translated_text,max_sentences:3}),
      });
      setSummary(sum.summary);
    } catch(e) {
      setError(e instanceof Error?e.message:"Translation could not be completed");
    } finally {setBusy(false)}
  }

  function speak(){
    if(!translated){setError("Translate some text before listening.");return;}
    if(!("speechSynthesis" in window)){setError("Speech synthesis is not available in this browser.");return;}
    if(speaking){window.speechSynthesis.cancel();setSpeaking(false);return;}
    const utterance=new SpeechSynthesisUtterance(translated);
    utterance.lang=target;
    const voice=window.speechSynthesis.getVoices().find(item=>item.lang.toLowerCase().startsWith(target.toLowerCase()));
    if(!voice){setError(`No installed speech voice was found for ${languageOptions.find(l=>l.code===target)?.name??target}.`);return;}
    utterance.voice=voice;
    utterance.onend=()=>setSpeaking(false);
    utterance.onerror=()=>setSpeaking(false);
    window.speechSynthesis.speak(utterance);
    setSpeaking(true);
  }

  function copy(text:string){void navigator.clipboard?.writeText(text).catch(()=>setError("Clipboard permission was not granted."));}

  return <>
    <PageTitle eyebrow="READ & UNDERSTAND" title="Your translation reader." subtitle="Review OCR text first. Experimental script OCR may need corrections before any downstream processing." action={<StatusPill tone="info">Tribal-language reader</StatusPill>} />
    {documentId && <div className="alert alert-info" style={{marginBottom:14}}>Document: {document?.filename ?? "Loading…"} · Status: {document?.status ?? "checking"}{document?.detected_language ? ` · Detected: ${document.detected_language}` : " · Confirm the source language manually"}</div>}
    {document?.status === "failed" && <div className="alert alert-danger" style={{marginBottom:14}}>{document.error_message ?? "OCR failed"}</div>}
    {error && <div className="alert alert-danger" role="alert" style={{marginBottom:14}}>{error}</div>}
    {!canTranslate && <div className="alert alert-info" style={{marginBottom:14}}>Gondi, Mundari, Khasi, Garo and Kokborok are the project's primary research languages. Their OCR script baselines can be tested, but a validated translation model is not integrated yet. Do not use automatic translation for these selections.</div>}
    <div className="card reader-toolbar">
      <div style={{flex:1,minWidth:150}}><label className="form-label" htmlFor="source-select">Original language</label><select id="source-select" className="field" value={source} onChange={e=>setSource(e.target.value)}>{languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}</option>)}</select></div>
      <ArrowLeftRight size={17} color="var(--muted)" style={{marginTop:17}}/>
      <div style={{flex:1,minWidth:150}}><label className="form-label" htmlFor="target-select">Translate into</label><select id="target-select" className="field" value={target} onChange={e=>setTarget(e.target.value)}>{languageOptions.map(l=><option key={l.code} value={l.code}>{l.native} — {l.name}{isTranslationReady(l.code)?"":" · research"}</option>)}</select></div>
      <button className="btn btn-primary" disabled={!sourceText.trim()||busy||!canTranslate} onClick={()=>void translate()} style={{alignSelf:"end"}}>{busy?<><LoaderCircle size={14} className="animate-spin"/> Working…</>:<><Languages size={14}/> Translate text</>}</button>
    </div>
    <div className="reader-columns">
      <section className="card reader-panel">
        <div className="reader-panel-head"><div><strong>Original text</strong><br/><small>Editable OCR output · Review before translating</small></div><StatusPill tone={sourceText?"success":"neutral"}>{sourceText?"Text ready":"Awaiting text"}</StatusPill></div>
        <textarea aria-label="Original newspaper text" className="reader-content field" style={{border:0,borderRadius:0,resize:"vertical",minHeight:300}} placeholder={documentId?"OCR text will appear here after processing…":"Paste extracted newspaper text here, or upload a newspaper from Scan."} value={sourceText} onChange={e=>setSourceText(e.target.value)}/>
        <div className="reader-actions"><button className="reader-action" onClick={()=>copy(sourceText)} disabled={!sourceText}><Copy size={13}/> Copy text</button><button className="reader-action" onClick={()=>setSourceText("")} disabled={!sourceText}><Square size={12}/> Clear</button></div>
      </section>
      <section className="card reader-panel">
        <div className="reader-panel-head"><div><strong>Translated text</strong><br/><small>{languageOptions.find(l=>l.code===target)?.native} · {languageOptions.find(l=>l.code===target)?.name}</small></div><StatusPill tone={translated?"success":"warning"}>{translated?"Translation ready":"Not translated"}</StatusPill></div>
        {translated?<div className="reader-content">{translated}</div>:<div className="reader-empty"><ScanText size={25}/><strong>Your translated story will appear here.</strong><p>Choose a supported source and target language to translate.</p></div>}
        <div className="reader-actions"><button className="reader-action" onClick={()=>copy(translated)} disabled={!translated}><Copy size={13}/> Copy translation</button><button className="reader-action" onClick={speak} disabled={!translated}><Volume2 size={13}/>{speaking?"Stop audio":"Listen"}</button></div>
      </section>
    </div>
    {translated && <div className="field-help" style={{marginTop:12}}>Machine translation can miss context, dialect and named entities. Review names, places and numbers against the source before sharing or acting on the information.</div>}
    {summary && <section className="card" style={{padding:18,marginTop:14}}><div className="section-head"><div><h2>News summary</h2><p>AI-generated summary; verify names, dates, numbers and claims against the original text.</p></div><StatusPill tone="info">Sarvam LLM</StatusPill></div><p style={{fontSize:12,lineHeight:1.8,margin:0}}>{summary}</p></section>}
  </>;
}

export default function ReaderPage() {
  return <Suspense fallback={<div className="auth-loading"><p>Opening your reader…</p></div>}><ReaderContent /></Suspense>;
}
