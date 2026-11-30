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
  const trimmed = text.trim();
  if (!trimmed) return "";

  if (language === "en") {
    const words: string[] = [];
    for (const character of trimmed) {
      if (/^[a-z]$/i.test(character)) {
        words.push(ENGLISH_LETTER_NAMES[character.toLowerCase()]);
      } else if (/^\\d$/.test(character)) {
        words.push(ENGLISH_DIGIT_NAMES[character]);
      } else if (/^\\s$/.test(character)) {
        words.push("pause");
      } else if (/[.,;:!?]/.test(character)) {
        words.push("pause");
      } else {
        words.push(character);
      }
    }
    return words.filter(Boolean).join(", ").replace(/(?:, pause){2,}/g, ", pause");
  }

  type SegmenterLike = new (
    locale: string,
    options: { granularity: "grapheme" }
  ) => { segment: (value: string) => Iterable<{ segment: string }> };
  const Segmenter = (Intl as unknown as { Segmenter?: SegmenterLike }).Segmenter;
  const clusters = Segmenter
    ? Array.from(new Segmenter(locale, { granularity: "grapheme" }).segment(trimmed), item => item.segment)
    : Array.from(trimmed);

  return clusters
    .map(cluster => /^\\s+$/.test(cluster) ? "pause" : cluster)
    .filter(Boolean)
    .join(", ")
    .replace(/(?:, pause){2,}/g, ", pause");
}
