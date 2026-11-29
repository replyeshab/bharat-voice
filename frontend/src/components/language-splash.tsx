"use client";

import { useEffect, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { AudioLines } from "lucide-react";

const greetings = ["नमस्ते", "নমস্কার", "নমস্কাৰ", "ନମସ୍କାର", "வணக்கம்", "నమస్కారం", "ᱡᱚᱦᱟᱨ"];

export function LanguageSplash({ autoDismiss = false }: { autoDismiss?: boolean }) {
  const [index, setIndex] = useState(0);
  const [visible, setVisible] = useState(true);

  useEffect(() => {
    const cycle = window.setInterval(() => setIndex((current) => (current + 1) % greetings.length), 390);
    const finish = autoDismiss ? window.setTimeout(() => { setVisible(false); window.clearInterval(cycle); }, 2450) : undefined;
    return () => {
      window.clearInterval(cycle);
      if (finish) window.clearTimeout(finish);
    };
  }, [autoDismiss]);

  return (
    <AnimatePresence>
      {visible && (
        <motion.div
          className="language-splash"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0, y: -10, transition: { duration: 0.48, ease: "easeInOut" } }}
          aria-label="Loading Bharat Voice"
          role="status"
        >
          <div className="splash-brand"><span><AudioLines size={22} /></span> bharat<span>voice</span></div>
          <div className="splash-word-wrap">
            <AnimatePresence mode="wait">
              <motion.div
                key={greetings[index]}
                className="splash-word"
                initial={{ opacity: 0, y: 18, filter: "blur(8px)" }}
                animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
                exit={{ opacity: 0, y: -14, filter: "blur(8px)" }}
                transition={{ duration: 0.28 }}
              >{greetings[index]}</motion.div>
            </AnimatePresence>
          </div>
          <p>A thousand ways to say hello.<br />One place to feel understood.</p>
          <div className="splash-progress"><span /></div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
