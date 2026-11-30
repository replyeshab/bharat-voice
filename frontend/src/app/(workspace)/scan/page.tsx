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
  const [capabilityLoading,setCapabilityLoading]=useState(true);
  const [capabilityError,setCapabilityError]=useState("");
  const [paidOcrConsent,setPaidOcrConsent]=useState(false);
  const [ocrMode,setOcrMode]=useState<"local"|"enhanced">("local");
  const [uploadKey,setUploadKey]=useState("");
  useEffect(()=>{let active=true;api<{languages:LanguageRecord[]}>("/languages").then(result=>{if(!active)return;const available=result.languages.filter(item=>item.capabilities.ocr.status==="available").map(item=>item.code);setOcrLanguages(available);setLanguage(current=>available.includes(current)?current:"");}).catch(()=>{if(active)setCapabilityError("Could not load the server's OCR language registry. Check that the API is running.")}).finally(()=>{if(active)setCapabilityLoading(false)});return()=>{active=false}},[]);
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
  async function upload() {
    if (!file) return;
    if (!language) { setError("Select the newspaper language before uploading so OCR uses the right script model."); return; }
    if (!ocrLanguages.includes(language)) { setError("OCR is not configured for the selected language on this server."); return; }
    if ((language === "sat" || ocrMode === "enhanced") && !paidOcrConsent) { setError("Confirm that enhanced OCR may use Sarvam Vision account credits before uploading."); return; }
    setBusy(true); setError("");
    const form = new FormData(); form.append("file", file); form.append("source_language", language); form.append("paid_ocr_consent", String(paidOcrConsent)); form.append("ocr_mode", language === "sat" ? "enhanced" : ocrMode);
    try { const result = await api<DocumentRecord>("/documents", { method: "POST", headers: uploadKey ? { "Idempotency-Key": uploadKey } : undefined, body: form }); if (result.status === "failed") { setError("OCR could not read this newspaper: " + (result.error_message || "Try a sharper scan or select the correct source language.")); return; } router.push(`/reader?document=${result.id}`); }
    catch (e) { setError(e instanceof Error ? e.message : "Upload failed. Please try again."); }
    finally { setBusy(false); }
  }
  return <><PageTitle eyebrow="DOCUMENT INTAKE" title="Bring the newspaper to you." subtitle="Upload a clipping or PDF. We’ll extract its text in the selected source language, then you can translate it into the language you prefer." />
    <div className="upload-layout"><section className="card upload-card"><div className={`dropzone ${dragging ? "dragging" : ""}`} onDragOver={e=>{e.preventDefault();setDragging(true)}} onDragLeave={()=>setDragging(false)} onDrop={e=>{e.preventDefault();setDragging(false);choose(e.dataTransfer.files?.[0] ?? null)}}><span className="upload-symbol"><UploadCloud size={23}/></span><strong>Drop your newspaper here</strong><p>or browse files from your device</p><div style={{display:"flex",gap:8,flexWrap:"wrap",justifyContent:"center"}}><button className="btn btn-secondary" onClick={()=>inputRef.current?.click()} type="button"><ImagePlus size={14}/> Choose a file</button><button className="btn btn-secondary" onClick={()=>{setCameraError("");setCameraOpen(true)}} type="button"><Camera size={14}/> Use camera</button></div><small>PDF, PNG, JPG or WEBP · Up to 15 MB</small><input ref={inputRef} type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp" className="sr-only" onChange={e=>choose(e.target.files?.[0] ?? null)} /></div>
      {file && <div className="file-selected"><span className="file-icon">{file.type === "application/pdf" ? <FileText size={17}/> : <ImagePlus size={17}/>}</span><div style={{flex:1,minWidth:0}}><strong>{file.name}</strong><small>{(file.size/1024/1024).toFixed(2)} MB · Ready to upload</small></div><button className="icon-button" aria-label="Remove selected file" onClick={()=>choose(null)}><X size={15}/></button></div>}
      {preview && <div style={{marginTop:13,borderRadius:9,overflow:"hidden",border:"1px solid var(--line)",maxHeight:250,background:"var(--surface-2)"}}>{file?.type === "application/pdf" ? <iframe title="Selected PDF preview" src={preview} style={{width:"100%",height:250,border:0}}/> : <img src={preview} alt="Preview of selected newspaper image" style={{width:"100%",height:"250px",objectFit:"contain"}} />}</div>}{preview&&file?.type.startsWith("image/")&&<button className="btn btn-secondary" style={{marginTop:9}} onClick={()=>setCropOpen(true)}><ImagePlus size={13}/> Crop this image</button>}
      <div style={{display:"grid",gridTemplateColumns:"1fr",gap:14,marginTop:20}}><div><label className="form-label" htmlFor="source-language">What language is the newspaper in?</label><select id="source-language" className="field" value={language} onChange={e=>{const next=e.target.value;setLanguage(next);setOcrMode(next==="sat"?"enhanced":"local");setPaidOcrConsent(false);setError("");}} disabled={capabilityLoading||ocrLanguages.length===0}><option value="">Choose source language…</option>{languageOptions.filter(lang=>ocrLanguages.includes(lang.code)).map(lang=><option key={lang.code} value={lang.code}>{OCR_LANGUAGE_DETAILS[lang.code] ?? `${lang.native} — ${lang.name}`}</option>)}</select><p className="field-help">{capabilityLoading?"Checking installed OCR language packs…":ocrLanguages.length?"Choose the actual newspaper language. The five focus-language entries use script-level baselines only and may require manual correction. Santali uses Sarvam Vision OCR.":"No supported OCR language pack is currently available on this server."}</p>{language && language !== "sat" && <div style={{marginTop:12}}><label className="form-label" htmlFor="ocr-mode">OCR engine</label><select id="ocr-mode" className="field" value={ocrMode} onChange={e=>{setOcrMode(e.target.value as "local"|"enhanced");setPaidOcrConsent(false);setError("");}}><option value="local">Local OCR · Tesseract</option><option value="enhanced">Enhanced OCR · Sarvam Vision</option></select><p className="field-help">{ocrMode==="enhanced"?"Cloud document parsing is designed to preserve headings, columns and reading order. It may consume paid Sarvam API credits.":"Free local OCR. Clear, high-resolution pages work best; dense newspaper columns may need manual correction."}</p></div>}{(language==="sat"||ocrMode==="enhanced") && <label className="paid-ocr-consent"><input type="checkbox" checked={paidOcrConsent} onChange={e=>setPaidOcrConsent(e.target.checked)} /><span><strong>Authorize enhanced OCR with Sarvam Vision</strong><small>Your document will be sent to Sarvam Document AI. This may consume paid API credits; check your Sarvam dashboard for the applicable rate before submitting.</small></span></label>}{language==="sat" && <label className="paid-ocr-consent"><input type="checkbox" checked={paidOcrConsent} onChange={e=>setPaidOcrConsent(e.target.checked)} /><span><strong>Use Sarvam Vision for Ol Chiki OCR</strong><small>This sends the page to Sarvam's paid Document AI service. Public pricing currently lists approximately ₹0.50 per page; actual account pricing may vary. Tick to authorize this upload.</small></span></label>}</div>{capabilityError&&<div className="alert alert-danger" role="alert">{capabilityError}</div>}{error && <div className="alert alert-danger" role="alert">{error}</div>}<button className="btn btn-primary" disabled={!file || busy || capabilityLoading || !language || !ocrLanguages.includes(language) || ((language === "sat" || ocrMode === "enhanced") && !paidOcrConsent)} onClick={()=>void upload()}>{busy ? <><LoaderCircle size={15} className="animate-spin"/> Uploading & queuing OCR…</> : <><FileScan size={15}/> Upload and extract text</>}</button></div>
    </section><aside className="card instructions-card"><h3>What happens next</h3><div className="step-list"><div className="step-item"><span className="step-number">1</span><div><strong>Private upload</strong><p>Your file is validated and stored in private storage. It is not made public.</p></div></div><div className="step-item"><span className="step-number">2</span><div><strong>Text extraction</strong><p>A background worker runs OCR using the trained language pack available on the server.</p></div></div><div className="step-item"><span className="step-number">3</span><div><strong>Review and translate</strong><p>Check extracted text, correct OCR mistakes and request a translation.</p></div></div><div className="step-item"><span className="step-number">4</span><div><strong>Listen or save</strong><p>Use available speech voices or keep the document in your private history.</p></div></div></div><div className="alert alert-info" style={{marginTop:20}}><ShieldCheck size={14} style={{display:"inline",verticalAlign:"middle",marginRight:6}}/>No uploaded document is used as a public news feed. You control its deletion.</div></aside></div>{cropOpen&&preview&&<ImageCropper src={preview} onCancel={()=>setCropOpen(false)} onApply={blob=>{const cropped=new File([blob],(file?.name??"newspaper").replace(/\.[^.]+$/,"")+"-cropped.jpg",{type:"image/jpeg"});setFile(cropped);setUploadKey(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2)}`);setPreview(URL.createObjectURL(cropped));setCropOpen(false)}}/>}{cameraOpen&&<div className="crop-overlay" role="dialog" aria-modal="true" aria-label="Take a newspaper photo"><div className="crop-dialog"><div className="crop-head"><div><strong>Capture newspaper</strong><small>Keep the page flat and make sure the text is in focus.</small></div><button className="icon-button" onClick={()=>setCameraOpen(false)} aria-label="Close camera">×</button></div><div className="camera-stage"><video ref={videoRef} playsInline muted aria-label="Live camera preview"/>{cameraError&&<div className="alert alert-danger">{cameraError}</div>}</div><div className="crop-foot"><span>Camera indicator is active while preview is open.</span><button className="btn btn-primary" onClick={capturePhoto} disabled={!!cameraError}><Camera size={14}/> Capture photo</button></div></div></div>}</>;
}
