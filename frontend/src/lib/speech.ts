const ENGLISH_LETTER_NAMES: Record<string, string> = {
  a: "ay", b: "bee", c: "see", d: "dee", e: "ee", f: "ef", g: "jee",
  h: "aitch", i: "eye", j: "jay", k: "kay", l: "el", m: "em", n: "en",
  o: "oh", p: "pee", q: "cue", r: "ar", s: "ess", t: "tee", u: "you",
  v: "vee", w: "double you", x: "ex", y: "why", z: "zee",
};

const ENGLISH_DIGIT_NAMES: Record<string, string> = {
  "0": "zero", "1": "one", "2": "two", "3": "three", "4": "four",
  "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine",
};

/**
 * Convert text into a spoken spelling sequence.
 * English letters/digits are replaced by their spoken names. For other scripts,
 * grapheme clusters are separated so combining marks stay attached to letters.
 */
export function spellOutForSpeech(text: string, locale: string): string {
  const language = locale.toLowerCase().split("-")[0];
  const words = text.trim().split(/\\s+/).filter(Boolean);
  if (!words.length) return "";

  if (language === "en") {
    return words
      .map(word => Array.from(word)
        .map(character => {
          if (/^[a-z]$/i.test(character)) {
            return ENGLISH_LETTER_NAMES[character.toLowerCase()];
          }
          if (/^\\d$/.test(character)) return ENGLISH_DIGIT_NAMES[character];
          if (/[.,;:!?]/.test(character)) return "";
          return character;
        })
        .filter(Boolean)
        .join(", "))
      .filter(Boolean)
      .join(". ");
  }

  type SegmenterLike = new (
    locale: string,
    options: { granularity: "grapheme" }
  ) => { segment: (value: string) => Iterable<{ segment: string }> };
  const Segmenter = (Intl as unknown as { Segmenter?: SegmenterLike }).Segmenter;
  return words
    .map(word => {
      const clusters = Segmenter
        ? Array.from(new Segmenter(locale, { granularity: "grapheme" }).segment(word), item => item.segment)
        : Array.from(word);
      return clusters.join(", ");
    })
    .filter(Boolean)
    .join(". ");
}
