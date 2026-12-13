"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Camera, FileScan, FileText, ImagePlus, LoaderCircle, ShieldCheck, UploadCloud, X } from "lucide-react";
import { PageTitle } from "@/components/ui";
import { api, type DocumentRecord, type LanguageRecord } from "@/lib/api";
import { languageOptions } from "@/lib/languages";
import { ImageCropper } from "@/components/image-cropper";

const MAX_SIZE = 15 * 1024 * 1024;
const DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
const PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation";
const ACCEPTED = ["application/pdf", "image/png", "image/jpeg", "image/webp", "image/bmp", "image/gif", "image/tiff", DOCX_MIME, PPTX_MIME];
const OCR_LANGUAGE_DETAILS: Record<string, string> = {
  gon: "Gondi — Devanagari script baseline; not language-finetuned",
  unr: "Mundari — Devanagari script baseline; not language-finetuned",
  kha: "Khasi — Latin script baseline; not language-finetuned",
  grt: "Garo — Latin script baseline; not language-finetuned",
  trp: "Kokborok — Latin/Bengali script baseline; not language-finetuned",
};
export default function ScanPage() {
  const inputRef = useRef<HTMLInputElement>(null);
  const batchInputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [preview, setPreview] = useState("");
  const [cropOpen,setCropOpen]=useState(false);
  const [cameraOpen,setCameraOpen]=useState(false);
  const videoRef=useRef<HTMLVideoElement>(null);
  const streamRef=useRef<MediaStream|null>(null);
  const [cameraError,setCameraError]=useState("");
  const [ocrLanguages,setOcrLanguages]=useState<string[]>([]);
  const [ocrProvider,setOcrProvider]=useState<"sarvam_vision"|"google_vision"|"bodhan_indic_ocr">("sarvam_vision");
  const [ocrModesByLanguage,setOcrModesByLanguage]=useState<Record<string,{available:string[];supported:string[];providers:Record<string,{supported:boolean;configured:boolean;modes?:string[]}>}>>({});
  const [capabilityLoading,setCapabilityLoading]=useState(true);
  const [capabilityError,setCapabilityError]=useState("");
  const [paidOcrConsent,setPaidOcrConsent]=useState(false);
  const [ocrMode,setOcrMode]=useState<"document"|"scene">("document");
  const [uploadKey,setUploadKey]=useState("");
  const [batchFiles,setBatchFiles]=useState<File[]>([]);
  const [batchKeys,setBatchKeys]=useState<string[]>([]);
  const [batchBusy,setBatchBusy]=useState(false);
  const [batchProgress,setBatchProgress]=useState("");
  useEffect(()=>{let active=true;api<{languages:LanguageRecord[]}>("/languages").then(result=>{if(!active)return;const available=result.languages.filter(item=>["available","provider_available_unconfigured"].includes(item.capabilities.ocr.status)).map(item=>item.code);const modes: Record<string,{available:string[];supported:string[];providers:Record<string,{supported:boolean;configured:boolean;modes?:string[]}>}> = {};
      for (const item of result.languages) {
        modes[item.code] = {
          available: item.capabilities.ocr.modes ?? [],
          supported: item.capabilities.ocr.supported_modes ?? item.capabilities.ocr.modes ?? [],
          providers: item.capabilities.ocr.providers ?? {},
        };
      }
      setOcrLanguages(available);setOcrModesByLanguage(modes);setLanguage(current=>available.includes(current)?current:"");}).catch(()=>{if(active)setCapabilityError("Could not load the server's OCR language registry. Check that the API is running.")}).finally(()=>{if(active)setCapabilityLoading(false)});return()=>{active=false}},[]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview)},[preview]);
  function choose(next: File | null) {
    setError(""); setPreview(""); setFile(null); setUploadKey("");
    if (!next) return;
    if (!ACCEPTED.includes(next.type)) { setError("Choose a PDF, PNG, JPG, WEBP, BMP, GIF, TIFF, DOCX or PPTX file."); return; }
    if (next.size > MAX_SIZE) { setError("The file is larger than 15 MB. Please choose a smaller file."); return; }
    setFile(next);
    setUploadKey(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
    if (next.type === DOCX_MIME || next.type === PPTX_MIME) {
      setOcrMode("document");
      setPaidOcrConsent(false);
      return;
    }
    // TIFF previews are not consistently supported by browsers; keep the file uploadable without a broken preview.
    if (next.type !== "image/tiff") setPreview(URL.createObjectURL(next));
  }
  function choosePdfBatch(fileList: FileList | null) {
    const selected = Array.from(fileList ?? []);
    setError("");
    setBatchProgress("");
    if (!selected.length) return;
    if (selected.length > 5) { setError("Choose up to five PDFs at a time."); return; }
    if (selected.some(item => item.type !== "application/pdf")) { setError("Multi-file upload accepts PDF files only. Use the single-file option for images."); return; }
    if (selected.some(item => item.size > MAX_SIZE)) { setError("Each PDF must be 15 MB or smaller."); return; }
    setBatchFiles(selected);
    setBatchKeys(selected.map(() => typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`));
    setOcrMode("document");
    setPaidOcrConsent(false);
  }
  useEffect(()=>{if(!cameraOpen)return;let mounted=true;async function openCamera(){try{const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}},audio:false});if(!mounted){stream.getTracks().forEach(track=>track.stop());return;}streamRef.current=stream;if(videoRef.current){videoRef.current.srcObject=stream;await videoRef.current.play();}}catch{setCameraError("Camera access was not granted or this device has no available camera.");}}void openCamera();return()=>{mounted=false;streamRef.current?.getTracks().forEach(track=>track.stop());streamRef.current=null;}},[cameraOpen]);
  function capturePhoto(){const video=videoRef.current;if(!video||!video.videoWidth)return;const canvas=document.createElement("canvas");canvas.width=video.videoWidth;canvas.height=video.videoHeight;const context=canvas.getContext("2d");if(!context)return;context.drawImage(video,0,0);canvas.toBlob(blob=>{if(blob){const captured=new File([blob],`bharat-voice-capture-${Date.now()}.jpg`,{type:"image/jpeg"});choose(captured);setCameraOpen(false);}},"image/jpeg",.92);}
  const languageOcrModes=ocrModesByLanguage[language]??{available:[],supported:[],providers:{}};
  const providerOption=languageOcrModes.providers[ocrProvider] ?? {supported:false,configured:false,modes:[]};
  const modesForLanguage=providerOption.configured ? (providerOption.modes ?? []) : [];
  const supportedModesForLanguage=providerOption.supported ? (providerOption.modes ?? []) : [];
  const availableProviders=Object.entries(languageOcrModes.providers)
    .filter(([,option])=>option.supported)
    .map(([key])=>key);
  const officeFile = file?.type === DOCX_MIME || file?.type === PPTX_MIME;
  const cloudOcr = !officeFile;

  async function upload() {
    if (!file) return;
    if (!officeFile && !language) { setError("Select the language used in the material before uploading."); return; }
    if (!officeFile && (!ocrLanguages.includes(language) || !modesForLanguage.includes(ocrMode))) { setError("The selected OCR engine is not configured for this language on this server."); return; }
    if (!officeFile && ocrProvider==="bodhan_indic_ocr" && ocrMode!=="document") { setError("Bodhan IndicOCR currently supports document OCR, not scene OCR."); return; }
    if (!officeFile && ocrMode === "scene" && file.type === "application/pdf") { setError("Scene OCR is for photos of reference images. Select Google Vision Document OCR for PDFs."); return; }
    if (!officeFile && !paidOcrConsent) { setError("Authorize the selected cloud OCR provider before uploading. API credits or billing may apply."); return; }
    setBusy(true); setError("");
    const form = new FormData(); form.append("file", file); form.append("source_language", language || "en"); form.append("paid_ocr_consent", String(paidOcrConsent)); form.append("ocr_mode", ocrMode); form.append("ocr_provider", ocrProvider);
    try { const result = await api<DocumentRecord>("/documents", { method: "POST", headers: uploadKey ? { "Idempotency-Key": uploadKey } : undefined, body: form }); if (result.status === "failed") { router.push(`/learn?document=${result.id}`); return; } router.push(`/learn?document=${result.id}`); }
    catch (e) { setError(e instanceof Error ? e.message : "Upload failed. Please try again."); }
    finally { setBusy(false); }
  }
  async function uploadPdfBatch() {
    if (!batchFiles.length) return;
    if (!language) { setError("Select the language used in these PDFs before uploading."); return; }
    if (ocrMode !== "document") { setError("Select Document OCR before uploading PDFs."); return; }
    if (!ocrLanguages.includes(language) || !modesForLanguage.includes("document")) { setError("The selected OCR provider is not configured for document OCR in this language."); return; }
    if (!paidOcrConsent) { setError("Authorize the selected cloud OCR provider before uploading. API credits or billing may apply."); return; }
    setBatchBusy(true);
    setError("");
    const queued: DocumentRecord[] = [];
    try {
      for (let index = 0; index < batchFiles.length; index += 1) {
        const batchFile = batchFiles[index];
        setBatchProgress(`Uploading PDF ${index + 1} of ${batchFiles.length}…`);
        const form = new FormData();
        form.append("file", batchFile);
        form.append("source_language", language);
        form.append("paid_ocr_consent", String(paidOcrConsent));
        form.append("ocr_mode", "document");
        form.append("ocr_provider", ocrProvider);
        const result = await api<DocumentRecord>("/documents", {
          method: "POST",
          headers: batchKeys[index] ? { "Idempotency-Key": batchKeys[index] } : undefined,
          body: form,
        });
        if (result.status === "failed") throw new Error(`${batchFile.name}: ${result.error_message || "OCR could not read this PDF."}`);
        queued.push(result);
      }
      const readyCount = queued.filter((item) => item.status === "completed").length;
      const processingCount = queued.length - readyCount;
      setBatchProgress(
        `${queued.length} PDFs uploaded. ${readyCount} ready for Q&A${processingCount ? ` · ${processingCount} still processing` : ""}.`,
      );
      setBatchFiles([]);
      setBatchKeys([]);
    } catch (caught) {
      const detail = caught instanceof Error ? caught.message : "Upload failed. Please try again.";
      setError(queued.length ? `${queued.length} of ${batchFiles.length} PDFs were uploaded. ${detail}` : detail);
    } finally {
      setBatchBusy(false);
    }
  }
  return <><PageTitle eyebrow="DOCUMENT INTAKE" title="Bring the words into reach." subtitle="Upload lecture notes, textbook pages, assignments, scanned chapters, photos or PDFs. Choose a supported OCR provider, then review the extracted text before studying." />
    <div className="upload-layout"><section className="card upload-card"><div className={`dropzone ${dragging ? "dragging" : ""}`} onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);if(e.dataTransfer.files.length>1)choosePdfBatch(e.dataTransfer.files);else choose(e.dataTransfer.files?.[0] ?? null)}}><span className="upload-symbol"><UploadCloud size={23}/></span><strong>Drop notes and PDFs here</strong><p>or browse files from your device</p><div style={{display:"flex",gap:8,flexWrap:"wrap",justifyContent:"center"}}><button className="btn btn-secondary" onClick={()=>inputRef.current?.click()} type="button"><ImagePlus size={14}/> Choose one file</button><button className="btn btn-secondary" onClick={()=>batchInputRef.current?.click()} type="button"><FileText size={14}/> Choose up to five PDFs</button><button className="btn btn-secondary" onClick={()=>{setCameraError("");setCameraOpen(true)}} type="button"><Camera size={14}/> Use camera</button></div><small>PDF, PNG, JPG, WEBP, BMP, GIF, TIFF, DOCX or PPTX · Up to 15 MB per file</small><input ref={inputRef} type="file" accept={".pdf,.png,.jpg,.jpeg,.webp,.bmp,.gif,.tif,.tiff,.docx,.pptx,application/pdf,image/png,image/jpeg,image/webp,image/bmp,image/gif,image/tiff," + DOCX_MIME + "," + PPTX_MIME} className="sr-only" onChange={e=>choose(e.target.files?.[0] ?? null)} /><input ref={batchInputRef} type="file" accept=".pdf,application/pdf" multiple className="sr-only" onChange={e=>{choosePdfBatch(e.target.files);e.currentTarget.value="";}} /></div>
      {file && <div className="file-selected"><span className="file-icon">{file.type === "application/pdf" ? <FileText size={17}/> : <ImagePlus size={17}/>}</span><div style={{flex:1,minWidth:0}}><strong>{file.name}</strong><small>{(file.size/1024/1024).toFixed(2)} MB · Ready to upload</small></div><button className="icon-button" aria-label="Remove selected file" onClick={()=>choose(null)}><X size={15}/></button></div>}
      {batchFiles.length > 0 && <div className="file-selected" style={{alignItems:"flex-start"}}><span className="file-icon"><FileText size={17}/></span><div style={{flex:1,minWidth:0}}><strong>{batchFiles.length} PDFs selected</strong><ul style={{margin:"7px 0 0",paddingLeft:18,color:"var(--muted)",fontSize:11,lineHeight:1.7}}>{batchFiles.map(item=><li key={`${item.name}-${item.size}`}>{item.name} · {(item.size/1024/1024).toFixed(2)} MB</li>)}</ul></div><button className="icon-button" aria-label="Clear selected PDFs" onClick={()=>{setBatchFiles([]);setBatchKeys([]);setBatchProgress("");}}><X size={15}/></button></div>}
      {preview && <div style={{marginTop:13,borderRadius:9,overflow:"hidden",border:"1px solid var(--line)",maxHeight:250,background:"var(--surface-2)"}}>{file?.type === "application/pdf" ? <iframe title="Selected PDF preview" src={preview} style={{width:"100%",height:250,border:0}}/> : <img src={preview} alt="Preview of selected learning material" style={{width:"100%",height:"250px",objectFit:"contain"}} />}</div>}{preview&&file?.type.startsWith("image/")&&<button className="btn btn-secondary" style={{marginTop:9}} onClick={()=>setCropOpen(true)}><ImagePlus size={13}/> Crop this image</button>}
      <div style={{display:"grid",gridTemplateColumns:"1fr",gap:14,marginTop:20}}><div><label className="form-label" htmlFor="source-language">What language is this material written in?</label><select id="source-language" className="field" value={language} onChange={e=>{const next=e.target.value;setLanguage(next);const options=ocrModesByLanguage[next]?.providers??{};const current=options[ocrProvider];const nextProvider=current?.supported&&current.configured?ocrProvider:(options.sarvam_vision?.configured?"sarvam_vision":options.google_vision?.configured?"google_vision":options.bodhan_indic_ocr?.configured?"bodhan_indic_ocr":current?.supported?ocrProvider:options.sarvam_vision?.supported?"sarvam_vision":options.bodhan_indic_ocr?.supported?"bodhan_indic_ocr":"google_vision");setOcrProvider(nextProvider);const modes=options[nextProvider]?.modes??[];setOcrMode(batchFiles.length>0?"document":modes.includes("document")?"document":"scene");setPaidOcrConsent(false);setError("");}} disabled={capabilityLoading||ocrLanguages.length===0}><option value="">Choose source language…</option>{languageOptions.filter(lang=>ocrLanguages.includes(lang.code)).map(lang=><option key={lang.code} value={lang.code}>{OCR_LANGUAGE_DETAILS[lang.code] ?? `${lang.native} — ${lang.name}`}</option>)}</select><p className="field-help">{officeFile?"DOCX and PPTX are parsed locally. No cloud OCR provider or paid OCR consent is required. Choose a language only when you want a preferred response language later.":capabilityLoading?"Checking OCR provider language support…":ocrLanguages.length?"Choose the language used in this material. OCR availability depends on the selected provider and script; review low-confidence regional text carefully.":"No configured cloud OCR provider is currently available."}</p>{!officeFile&&language&&availableProviders.length>0&&<div style={{marginTop:12}}><label className="form-label" htmlFor="ocr-provider">OCR provider</label><select id="ocr-provider" className="field" value={ocrProvider} onChange={e=>{setOcrProvider(e.target.value as "sarvam_vision"|"google_vision"|"bodhan_indic_ocr");const modes=languageOcrModes.providers[e.target.value]?.modes??[];setOcrMode(batchFiles.length>0?"document":modes.includes("document")?"document":"scene");setPaidOcrConsent(false);setError("");}}>{availableProviders.map(key=><option key={key} value={key} disabled={!languageOcrModes.providers[key].configured}>{key==="sarvam_vision"?"Sarvam Vision · layout-aware":key==="bodhan_indic_ocr"?"Bodhan IndicOCR · metered API":"Google Cloud Vision"}{languageOcrModes.providers[key].configured?"":" · API key not configured"}</option>)}</select><p className="field-help">{ocrProvider==="sarvam_vision"?"Sarvam Vision returns layout blocks, reading order, bounding boxes and per-block confidence. Selected formula and figure regions can be inspected with an image model during summarization.":"Google Vision supports document and scene OCR for its listed languages. Cloud Vision billing and quota apply."}</p></div>}{!officeFile&&supportedModesForLanguage.length>1&&<div style={{marginTop:12}}><label className="form-label" htmlFor="ocr-mode">OCR task</label><select id="ocr-mode" className="field" value={ocrMode} onChange={e=>{setOcrMode(e.target.value as "document"|"scene");setPaidOcrConsent(false);setError("");}}>{supportedModesForLanguage.includes("document")&&<option value="document" disabled={!modesForLanguage.includes("document")}>{ocrProvider==="sarvam_vision"?"Sarvam Vision · Document OCR":ocrProvider==="bodhan_indic_ocr"?"Bodhan IndicOCR · Document OCR":"Google Vision · Document OCR"}{modesForLanguage.includes("document")?"":" · provider key not configured"}</option>}{supportedModesForLanguage.includes("scene")&&<option value="scene" disabled={!modesForLanguage.includes("scene")||file?.type==="application/pdf"||batchFiles.length>0}>Google Vision · Scene OCR{modesForLanguage.includes("scene")?"":" · configure GOOGLE_CLOUD_VISION_API_KEY"}{file?.type==="application/pdf"||batchFiles.length>0?" · images only":""}</option>}</select><p className="field-help">{ocrProvider==="sarvam_vision"?"Sarvam Vision preserves layout and reading order. Parse uses asynchronous provider jobs and may take longer than basic OCR.":"Google Vision document OCR is optimized for dense study-document pages; scene OCR is for reference images."}</p></div>}{!officeFile&&language&&<p className="field-help">{ocrProvider==="sarvam_vision"?"Sarvam Vision outputs structured page blocks. The VLM pass is selective, cost-limited and flagged for human review; it does not silently replace the OCR transcript.":ocrProvider==="bodhan_indic_ocr"?"Bodhan IndicOCR returns reading-ordered document text and page layout; review columns, names and numbers.":ocrMode==="scene"?"Google Vision TEXT_DETECTION is optimized for text in reference images, shop signs, labels and signs.":"Google Vision DOCUMENT_TEXT_DETECTION is optimized for dense study documents and multi-column text."}</p>}{cloudOcr&&<label className="paid-ocr-consent"><input type="checkbox" checked={paidOcrConsent} onChange={e=>setPaidOcrConsent(e.target.checked)} /><span><strong>Authorize cloud OCR</strong><small>{ocrProvider==="sarvam_vision"?"This sends your document to Sarvam Vision Document AI. Provider credits or billing may apply.":ocrProvider==="bodhan_indic_ocr"?"This sends the document pages to Bodhan IndicOCR. It consumes Bodhan API credits.":ocrMode==="scene"?"This sends the image to Google Cloud Vision. Google Cloud billing and quota apply.":"This sends the document to Google Cloud Vision DOCUMENT_TEXT_DETECTION. Google Cloud billing and quota apply."}</small></span></label>}</div>{capabilityError&&<div className="alert alert-danger" role="alert">{capabilityError}</div>}{error && <div className="alert alert-danger" role="alert">{error}</div>}{batchProgress && <div className="alert alert-info" role="status">{batchProgress}</div>}<button className="btn btn-primary" disabled={!file || busy || (!officeFile && (capabilityLoading || !language || !ocrLanguages.includes(language) || !modesForLanguage.includes(ocrMode) || (cloudOcr && !paidOcrConsent) || (ocrMode === "scene" && file.type === "application/pdf")))} onClick={()=>void upload()}>{busy ? <><LoaderCircle size={15} className="animate-spin"/> Uploading & queuing OCR…</> : <><FileScan size={15}/> Upload & extract text</>}</button>{batchFiles.length>0&&<button className="btn btn-primary" style={{marginTop:8}} disabled={batchBusy||capabilityLoading||!language||!ocrLanguages.includes(language)||ocrMode!=="document"||!modesForLanguage.includes("document")||!paidOcrConsent} onClick={()=>void uploadPdfBatch()}>{batchBusy?<><LoaderCircle size={15} className="animate-spin"/> {batchProgress||"Uploading PDFs…"}</>:<><FileScan size={15}/> Upload {batchFiles.length} PDFs</>}</button>}</div>
    </section><aside className="card instructions-card"><h3>What happens next</h3><div className="step-list"><div className="step-item"><span className="step-number">1</span><div><strong>Private upload</strong><p>Your file is validated and stored in private storage. It is not made public.</p></div></div><div className="step-item"><span className="step-number">2</span><div><strong>OCR with your selected provider</strong><p>Google Vision handles documents and scenes; Bodhan IndicOCR handles document layouts page-by-page. The recognised text is kept for source review.</p></div></div><div className="step-item"><span className="step-number">3</span><div><strong>Prepare your study material</strong><p>After OCR completes, BharatVoice keeps the extracted content available for study summaries, document-grounded questions, explanations and translation.</p></div></div><div className="step-item"><span className="step-number">4</span><div><strong>Understand and revise</strong><p>Open the Study Workspace to generate structured notes, ask questions with page references, translate the material and listen to supported speech output.</p></div></div></div><div className="alert alert-info" style={{marginTop:20}}><ShieldCheck size={14} style={{display:"inline",verticalAlign:"middle",marginRight:6}}/>Your uploaded study materials remain private to your account. You control their deletion.</div></aside></div>{cropOpen&&preview&&<ImageCropper src={preview} onCancel={()=>setCropOpen(false)} onApply={blob=>{const cropped=new File([blob],(file?.name??"study-notes").replace(/\.[^.]+$/,"")+"-cropped.jpg",{type:"image/jpeg"});setFile(cropped);setUploadKey(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);setPreview(URL.createObjectURL(cropped));setCropOpen(false)}}/>}{cameraOpen&&<div className="crop-overlay" role="dialog" aria-modal="true" aria-label="Take a page photo"><div className="crop-dialog"><div className="crop-head"><div><strong>Capture page</strong><small>Keep the page flat and make sure the text is in focus.</small></div><button className="icon-button" onClick={()=>setCameraOpen(false)} aria-label="Close camera">×</button></div><div className="camera-stage"><video ref={videoRef} playsInline muted aria-label="Live camera preview"/>{cameraError&&<div className="alert alert-danger">{cameraError}</div>}</div><div className="crop-foot"><span>Camera indicator is active while preview is open.</span><button className="btn btn-primary" onClick={capturePhoto} disabled={!!cameraError}><Camera size={14}/> Capture photo</button></div></div></div>}</>;
}
