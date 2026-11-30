"use client";
import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Camera, FileScan, FileText, ImagePlus, LoaderCircle, ShieldCheck, UploadCloud, X } from "lucide-react";
import { PageTitle } from "@/components/ui";
import { api, type DocumentRecord, type LanguageRecord } from "@/lib/api";
import { languageOptions } from "@/lib/languages";
import { ImageCropper } from "@/components/image-cropper";

const MAX_SIZE = 15 * 1024 * 1024;
const ACCEPTED = ["application/pdf", "image/png", "image/jpeg", "image/webp"];
const OCR_LANGUAGE_DETAILS: Record<string, string> = {
  gon: "Gondi — Devanagari script baseline; not language-finetuned",
  unr: "Mundari — Devanagari script baseline; not language-finetuned",
  kha: "Khasi — Latin script baseline; not language-finetuned",
  grt: "Garo — Latin script baseline; not language-finetuned",
  trp: "Kokborok — Latin/Bengali script baseline; not language-finetuned",
};
export default function ScanPage() {
  const inputRef = useRef<HTMLInputElement>(null);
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
  const [ocrModesByLanguage,setOcrModesByLanguage]=useState<Record<string,{available:string[];supported:string[]}>>({});
  const [capabilityLoading,setCapabilityLoading]=useState(true);
  const [capabilityError,setCapabilityError]=useState("");
  const [paidOcrConsent,setPaidOcrConsent]=useState(false);
  const [ocrMode,setOcrMode]=useState<"local"|"enhanced"|"scene">("local");
  const [uploadKey,setUploadKey]=useState("");
  useEffect(()=>{let active=true;api<{languages:LanguageRecord[]}>("/languages").then(result=>{if(!active)return;const available=result.languages.filter(item=>item.capabilities.ocr.status==="available").map(item=>item.code);const modes=Object.fromEntries(result.languages.map(item=>[item.code,{available:item.capabilities.ocr.modes??[],supported:item.capabilities.ocr.supported_modes??item.capabilities.ocr.modes??[]} ]));setOcrLanguages(available);setOcrModesByLanguage(modes);setLanguage(current=>available.includes(current)?current:"");}).catch(()=>{if(active)setCapabilityError("Could not load the server's OCR language registry. Check that the API is running.")}).finally(()=>{if(active)setCapabilityLoading(false)});return()=>{active=false}},[]);
  useEffect(()=>()=>{if(preview)URL.revokeObjectURL(preview)},[preview]);
  function choose(next: File | null) {
    setError(""); setPreview(""); setFile(null); setUploadKey("");
    if (!next) return;
    if (!ACCEPTED.includes(next.type)) { setError("Choose a PDF, PNG, JPG or WEBP file."); return; }
    if (next.size > MAX_SIZE) { setError("The file is larger than 15 MB. Please choose a smaller file."); return; }
    setFile(next);
    setUploadKey(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);
    setPreview(URL.createObjectURL(next));
  }
  useEffect(()=>{if(!cameraOpen)return;let mounted=true;async function openCamera(){try{const stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}},audio:false});if(!mounted){stream.getTracks().forEach(track=>track.stop());return;}streamRef.current=stream;if(videoRef.current){videoRef.current.srcObject=stream;await videoRef.current.play();}}catch{setCameraError("Camera access was not granted or this device has no available camera.");}}void openCamera();return()=>{mounted=false;streamRef.current?.getTracks().forEach(track=>track.stop());streamRef.current=null;}},[cameraOpen]);
  function capturePhoto(){const video=videoRef.current;if(!video||!video.videoWidth)return;const canvas=document.createElement("canvas");canvas.width=video.videoWidth;canvas.height=video.videoHeight;const context=canvas.getContext("2d");if(!context)return;context.drawImage(video,0,0);canvas.toBlob(blob=>{if(blob){const captured=new File([blob],`bharat-voice-capture-${Date.now()}.jpg`,{type:"image/jpeg"});choose(captured);setCameraOpen(false);}},"image/jpeg",.92);}
  const languageOcrModes=ocrModesByLanguage[language]??{available:[],supported:[]};
  const modesForLanguage=languageOcrModes.available;
  const supportedModesForLanguage=languageOcrModes.supported;
  const cloudOcr=ocrMode!=="local";

  async function upload() {
    if (!file) return;
    if (!language) { setError("Select the newspaper language before uploading so OCR uses the right script model."); return; }
    if (!ocrLanguages.includes(language) || !modesForLanguage.includes(ocrMode)) { setError("The selected OCR engine is not configured for this language on this server."); return; }
    if (ocrMode === "scene" && file.type === "application/pdf") { setError("Scene-text OCR is for photos of posters and signboards. Choose Enhanced Document OCR for PDFs."); return; }
    if (cloudOcr && !paidOcrConsent) { setError("Authorize cloud OCR before uploading. The provider may consume paid API credits."); return; }
    setBusy(true); setError("");
    const form = new FormData(); form.append("file", file); form.append("source_language", language); form.append("paid_ocr_consent", String(paidOcrConsent)); form.append("ocr_mode", ocrMode);
    try { const result = await api<DocumentRecord>("/documents", { method: "POST", headers: uploadKey ? { "Idempotency-Key": uploadKey } : undefined, body: form }); if (result.status === "failed") { setError("OCR could not read this newspaper: " + (result.error_message || "Try a sharper scan or select the correct source language.")); return; } router.push(`/reader?document=${result.id}`); }
    catch (e) { setError(e instanceof Error ? e.message : "Upload failed. Please try again."); }
    finally { setBusy(false); }
  }
  return <><PageTitle eyebrow="DOCUMENT INTAKE" title="Bring the words into reach." subtitle="Upload a newspaper, poster, signboard or photo. Choose document OCR for dense pages or scene OCR for text in the world, then review and translate the extracted text." />
    <div className="upload-layout"><section className="card upload-card"><div className={`dropzone ${dragging ? "dragging" : ""}`} onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);choose(e.dataTransfer.files?.[0] ?? null)}}><span className="upload-symbol"><UploadCloud size={23}/></span><strong>Drop your newspaper here</strong><p>or browse files from your device</p><div style={{display:"flex",gap:8,flexWrap:"wrap",justifyContent:"center"}}><button className="btn btn-secondary" onClick={()=>inputRef.current?.click()} type="button"><ImagePlus size={14}/> Choose a file</button><button className="btn btn-secondary" onClick={()=>{setCameraError("");setCameraOpen(true)}} type="button"><Camera size={14}/> Use camera</button></div><small>PDF, PNG, JPG or WEBP · Up to 15 MB</small><input ref={inputRef} type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp" className="sr-only" onChange={e=>choose(e.target.files?.[0] ?? null)} /></div>
      {file && <div className="file-selected"><span className="file-icon">{file.type === "application/pdf" ? <FileText size={17}/> : <ImagePlus size={17}/>}</span><div style={{flex:1,minWidth:0}}><strong>{file.name}</strong><small>{(file.size/1024/1024).toFixed(2)} MB · Ready to upload</small></div><button className="icon-button" aria-label="Remove selected file" onClick={()=>choose(null)}><X size={15}/></button></div>}
      {preview && <div style={{marginTop:13,borderRadius:9,overflow:"hidden",border:"1px solid var(--line)",maxHeight:250,background:"var(--surface-2)"}}>{file?.type === "application/pdf" ? <iframe title="Selected PDF preview" src={preview} style={{width:"100%",height:250,border:0}}/> : <img src={preview} alt="Preview of selected newspaper image" style={{width:"100%",height:"250px",objectFit:"contain"}} />}</div>}{preview&&file?.type.startsWith("image/")&&<button className="btn btn-secondary" style={{marginTop:9}} onClick={()=>setCropOpen(true)}><ImagePlus size={13}/> Crop this image</button>}
      <div style={{display:"grid",gridTemplateColumns:"1fr",gap:14,marginTop:20}}><div><label className="form-label" htmlFor="source-language">What language is the text in?</label><select id="source-language" className="field" value={language} onChange={e=>{const next=e.target.value;setLanguage(next);const modes=ocrModesByLanguage[next]?.available??[];setOcrMode(next==="sat"&&modes.includes("enhanced")?"enhanced":modes.includes("local")?"local":modes[0]==="scene"?"scene":modes[0]==="enhanced"?"enhanced":"local");setPaidOcrConsent(false);setError("");}} disabled={capabilityLoading||ocrLanguages.length===0}><option value="">Choose source language…</option>{languageOptions.filter(lang=>ocrLanguages.includes(lang.code)).map(lang=><option key={lang.code} value={lang.code}>{OCR_LANGUAGE_DETAILS[lang.code] ?? `${lang.native} — ${lang.name}`}</option>)}</select><p className="field-help">{capabilityLoading?"Checking installed OCR language packs…":ocrLanguages.length?"Choose the language printed in the image. Gondi, Mundari, Khasi, Garo and Kokborok are still script-level OCR baselines and need manual correction.":"No supported OCR language pack is currently available on this server."}</p>{supportedModesForLanguage.length>1&&<div style={{marginTop:12}}><label className="form-label" htmlFor="ocr-mode">OCR task</label><select id="ocr-mode" className="field" value={ocrMode} onChange={e=>{setOcrMode(e.target.value as "local"|"enhanced"|"scene");setPaidOcrConsent(false);setError("");}}>{supportedModesForLanguage.includes("local")&&<option value="local" disabled={!modesForLanguage.includes("local")}>Local document OCR · Tesseract{modesForLanguage.includes("local")?"":" · unavailable"}</option>}{supportedModesForLanguage.includes("enhanced")&&<option value="enhanced" disabled={!modesForLanguage.includes("enhanced")}>Enhanced document OCR · Sarvam Vision{modesForLanguage.includes("enhanced")?"":" · configure SARVAM_API_KEY"}</option>}{supportedModesForLanguage.includes("scene")&&<option value="scene" disabled={!modesForLanguage.includes("scene")||file?.type==="application/pdf"}>Scene text · Google Vision{modesForLanguage.includes("scene")?"":" · configure GOOGLE_CLOUD_VISION_API_KEY"}{file?.type==="application/pdf"?" · images only":""}</option>}</select><p className="field-help">Engines marked unavailable need their backend provider key or local language pack. Scene OCR is for photos; document OCR is for newspaper PDFs.</p></div>}{language&&<p className="field-help">{ocrMode==="scene"?"For signboards, posters, shop fronts and labels in photos. Google Cloud Vision detects sparse scene text.":ocrMode==="enhanced"?"For newspapers, printed pages, multi-column layouts and PDFs. Sarvam Vision Parse preserves document reading order.":"Free local OCR. Good scans work best; check extracted names, dates and numbers."}</p>}{cloudOcr&&<label className="paid-ocr-consent"><input type="checkbox" checked={paidOcrConsent} onChange={e=>setPaidOcrConsent(e.target.checked)} /><span><strong>Authorize cloud OCR</strong><small>{ocrMode==="scene"?"This sends the image to Google Cloud Vision TEXT_DETECTION. Google Cloud billing and quota apply.":"This sends the document to Sarvam Vision Parse. Sarvam Document AI is a paid per-page service; check your account rate and credits before submitting."}</small></span></label>}</div>{capabilityError&&<div className="alert alert-danger" role="alert">{capabilityError}</div>}{error && <div className="alert alert-danger" role="alert">{error}</div>}<button className="btn btn-primary" disabled={!file || busy || capabilityLoading || !language || !ocrLanguages.includes(language) || !modesForLanguage.includes(ocrMode) || (cloudOcr && !paidOcrConsent) || (ocrMode === "scene" && file.type === "application/pdf")} onClick={()=>void upload()}>{busy ? <><LoaderCircle size={15} className="animate-spin"/> Uploading & queuing OCR…</> : <><FileScan size={15}/> Upload and extract text</>}</button></div>
    </section><aside className="card instructions-card"><h3>What happens next</h3><div className="step-list"><div className="step-item"><span className="step-number">1</span><div><strong>Private upload</strong><p>Your file is validated and stored in private storage. It is not made public.</p></div></div><div className="step-item"><span className="step-number">2</span><div><strong>Text extraction</strong><p>A background worker runs OCR using the trained language pack available on the server.</p></div></div><div className="step-item"><span className="step-number">3</span><div><strong>Review and translate</strong><p>Check extracted text, correct OCR mistakes and request a translation.</p></div></div><div className="step-item"><span className="step-number">4</span><div><strong>Listen or save</strong><p>Use available speech voices or keep the document in your private history.</p></div></div></div><div className="alert alert-info" style={{marginTop:20}}><ShieldCheck size={14} style={{display:"inline",verticalAlign:"middle",marginRight:6}}/>No uploaded document is used as a public news feed. You control its deletion.</div></aside></div>{cropOpen&&preview&&<ImageCropper src={preview} onCancel={()=>setCropOpen(false)} onApply={blob=>{const cropped=new File([blob],(file?.name??"newspaper").replace(/\.[^.]+$/,"")+"-cropped.jpg",{type:"image/jpeg"});setFile(cropped);setUploadKey(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);setPreview(URL.createObjectURL(cropped));setCropOpen(false)}}/>}{cameraOpen&&<div className="crop-overlay" role="dialog" aria-modal="true" aria-label="Take a newspaper photo"><div className="crop-dialog"><div className="crop-head"><div><strong>Capture newspaper</strong><small>Keep the page flat and make sure the text is in focus.</small></div><button className="icon-button" onClick={()=>setCameraOpen(false)} aria-label="Close camera">×</button></div><div className="camera-stage"><video ref={videoRef} playsInline muted aria-label="Live camera preview"/>{cameraError&&<div className="alert alert-danger">{cameraError}</div>}</div><div className="crop-foot"><span>Camera indicator is active while preview is open.</span><button className="btn btn-primary" onClick={capturePhoto} disabled={!!cameraError}><Camera size={14}/> Capture photo</button></div></div></div>}</>;
}
