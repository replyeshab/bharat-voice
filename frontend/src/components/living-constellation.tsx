"use client";

/* eslint-disable @typescript-eslint/no-explicit-any -- Three.js is loaded as a browser global to keep the CPU-friendly bundle lean. */

import { useEffect, useRef } from "react";

type ThreeApi = any;

declare global {
  interface Window { THREE?: ThreeApi }
}

const THREE_CDN = "https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js";

export function LivingConstellation() {
  const hostRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let disposed = false;
    let frame = 0;
    let renderer: ThreeApi;
    let scene: ThreeApi;
    let camera: ThreeApi;
    let globe: ThreeApi;
    let halo: ThreeApi;
    let stars: ThreeApi;
    let resizeObserver: ResizeObserver | undefined;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const start = () => {
      if (disposed || !host || !window.THREE) return;
      const THREE = window.THREE;
      try {
        scene = new THREE.Scene();
        camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
        camera.position.z = 6.2;
        renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
        renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.7));
        renderer.setSize(host.clientWidth, host.clientHeight);
        renderer.setClearColor(0x000000, 0);
        host.appendChild(renderer.domElement);

        const core = new THREE.Mesh(
          new THREE.IcosahedronGeometry(1.18, 2),
          new THREE.MeshBasicMaterial({ color: 0xefa98e, wireframe: true, transparent: true, opacity: 0.32 })
        );
        globe = new THREE.Group();
        globe.add(core);
        scene.add(globe);

        const inner = new THREE.Mesh(
          new THREE.IcosahedronGeometry(0.98, 3),
          new THREE.MeshBasicMaterial({ color: 0x8c9fce, wireframe: true, transparent: true, opacity: 0.11 })
        );
        globe.add(inner);

        halo = new THREE.Group();
        [1.48, 1.72, 2.02].forEach((radius, index) => {
          const ring = new THREE.Mesh(
            new THREE.TorusGeometry(radius, index === 0 ? 0.008 : 0.004, 8, 140),
            new THREE.MeshBasicMaterial({ color: index === 1 ? 0xe8a58b : 0x9a9bd0, transparent: true, opacity: index === 0 ? 0.55 : 0.27 })
          );
          ring.rotation.x = 0.65 + index * 0.38;
          ring.rotation.y = index * 0.52;
          halo.add(ring);
        });
        scene.add(halo);

        const positions = new Float32Array(420 * 3);
        for (let i = 0; i < 420; i++) {
          const radius = 1.5 + Math.random() * 1.5;
          const theta = Math.random() * Math.PI * 2;
          const phi = Math.acos(2 * Math.random() - 1);
          positions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
          positions[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta);
          positions[i * 3 + 2] = radius * Math.cos(phi);
        }
        const starGeometry = new THREE.BufferGeometry();
        starGeometry.setAttribute("position", new THREE.BufferAttribute(positions, 3));
        stars = new THREE.Points(starGeometry, new THREE.PointsMaterial({ color: 0xf4c7ae, size: 0.025, transparent: true, opacity: 0.8, sizeAttenuation: true }));
        scene.add(stars);

        const resize = () => {
          if (!renderer || !camera || !host) return;
          const width = Math.max(1, host.clientWidth);
          const height = Math.max(1, host.clientHeight);
          camera.aspect = width / height;
          camera.updateProjectionMatrix();
          renderer.setSize(width, height);
        };
        resizeObserver = new ResizeObserver(resize);
        resizeObserver.observe(host);
        const animate = () => {
          if (disposed) return;
          frame = requestAnimationFrame(animate);
          if (!reduced) {
            globe.rotation.y += 0.0018;
            globe.rotation.x = Math.sin(Date.now() * 0.00022) * 0.12;
            halo.rotation.y -= 0.0012;
            halo.rotation.z += 0.0007;
            stars.rotation.y += 0.00025;
          }
          renderer.render(scene, camera);
        };
        animate();
      } catch {
        host.classList.add("living-constellation--fallback");
      }
    };

    if (window.THREE) start();
    else {
      const existing = document.querySelector<HTMLScriptElement>('script[data-bharatvoice-three="true"]');
      if (existing) {
        existing.addEventListener("load", start, { once: true });
      } else {
        const script = document.createElement("script");
        script.src = THREE_CDN;
        script.async = true;
        script.dataset.bharatvoiceThree = "true";
        script.onload = start;
        script.onerror = () => host.classList.add("living-constellation--fallback");
        document.head.appendChild(script);
      }
    }

    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      resizeObserver?.disconnect();
      if (scene) {
        scene.traverse((object: ThreeApi) => {
          object.geometry?.dispose?.();
          if (Array.isArray(object.material)) object.material.forEach((material: ThreeApi) => material.dispose?.());
          else object.material?.dispose?.();
        });
      }
      renderer?.dispose?.();
      if (renderer?.domElement?.parentNode === host) host.removeChild(renderer.domElement);
    };
  }, []);

  return <div ref={hostRef} className="living-constellation" aria-hidden="true" />;
}
