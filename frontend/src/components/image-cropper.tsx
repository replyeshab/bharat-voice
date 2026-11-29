"use client";
import { useRef, useState } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { Crop, RotateCcw } from "lucide-react";

type Rect = { x: number; y: number; w: number; h: number };
export function ImageCropper({ src, onCancel, onApply }: { src: string; onCancel: () => void; onApply: (blob: Blob) => void }) {
  const frameRef = useRef<HTMLDivElement>(null);
  const imageRef = useRef<HTMLImageElement>(null);
  const startRef = useRef<{x:number;y:number}|null>(null);
  const [crop,setCrop] = useState<Rect|null>(null);
  const [busy,setBusy] = useState(false);
  function point(event: ReactPointerEvent<HTMLDivElement>) {
    const bounds = frameRef.current?.getBoundingClientRect();
    if (!bounds) return null;
    return { x: Math.max(0,Math.min(1,(event.clientX-bounds.left)/bounds.width)), y: Math.max(0,Math.min(1,(event.clientY-bounds.top)/bounds.height)) };
  }
  function start(event:ReactPointerEvent<HTMLDivElement>) {
    const p=point(event); if(!p)return;
    startRef.current=p; event.currentTarget.setPointerCapture(event.pointerId); setCrop({x:p.x,y:p.y,w:0,h:0});
  }
  function move(event:ReactPointerEvent<HTMLDivElement>) {
    if(!startRef.current)return; const p=point(event);if(!p)return;const a=startRef.current;
    setCrop({x:Math.min(a.x,p.x),y:Math.min(a.y,p.y),w:Math.abs(a.x-p.x),h:Math.abs(a.y-p.y)});
  }
  function end(){startRef.current=null;}
  async function apply(){
    const image=imageRef.current;
    if(!image||!crop||crop.w<.08||crop.h<.08)return;
    setBusy(true);
    try{
      const canvas=document.createElement("canvas");
      const sx=Math.round(crop.x*image.naturalWidth),sy=Math.round(crop.y*image.naturalHeight);
      canvas.width=Math.max(1,Math.round(crop.w*image.naturalWidth));canvas.height=Math.max(1,Math.round(crop.h*image.naturalHeight));
      const context=canvas.getContext("2d");if(!context)throw new Error("Could not prepare the crop");
      context.drawImage(image,sx,sy,canvas.width,canvas.height,0,0,canvas.width,canvas.height);
      const blob=await new Promise<Blob>((resolve,reject)=>canvas.toBlob(value=>value?resolve(value):reject(new Error("Could not export cropped image")),"image/jpeg",.92));
      onApply(blob);
    }catch(error){setBusy(false);console.error("Image crop failed", error)}
  }
  return <div className="crop-overlay" role="dialog" aria-modal="true" aria-label="Crop newspaper image"><div className="crop-dialog"><div className="crop-head"><div><strong>Crop newspaper</strong><small>Drag across the image to select the part you want to keep.</small></div><button className="icon-button" onClick={onCancel} aria-label="Close crop editor">×</button></div><div className="crop-stage"><div ref={frameRef} className="crop-frame" onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end}><img ref={imageRef} src={src} alt="Newspaper crop source" draggable={false}/>{crop&&crop.w>.01&&crop.h>.01&&<div className="crop-selection" style={{left:`${crop.x*100}%`,top:`${crop.y*100}%`,width:`${crop.w*100}%`,height:`${crop.h*100}%`}}/>}</div></div><div className="crop-foot"><span><Crop size={13}/> Crop stays on this device until you upload.</span><div><button className="btn btn-secondary" onClick={()=>setCrop(null)}><RotateCcw size={13}/> Reset</button><button className="btn btn-primary" disabled={!crop||crop.w<.08||crop.h<.08||busy} onClick={()=>void apply()}>{busy?"Applying…":"Apply crop"}</button></div></div></div></div>;
}
