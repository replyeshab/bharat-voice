// Put the five hackathon focus languages first. `script` and `focus` are display
// metadata; actual feature availability comes from the backend /languages API.
export const languageOptions = [
  { code: "gon", name: "Gondi", native: "गोंडी", script: "Devanagari baseline", focus: true },
  { code: "unr", name: "Mundari", native: "मुंडारी", script: "Devanagari baseline", focus: true },
  { code: "kha", name: "Khasi", native: "Ka Khasi", script: "Latin baseline", focus: true },
  { code: "grt", name: "Garo", native: "A·chik", script: "Latin baseline", focus: true },
  { code: "trp", name: "Kokborok", native: "Kokborok", script: "Latin / Bengali baseline", focus: true },
  { code: "en", name: "English", native: "English" },
  { code: "bn", name: "Bengali", native: "বাংলা" },
  { code: "hi", name: "Hindi", native: "हिन्दी" },
  { code: "as", name: "Assamese", native: "অসমীয়া" },
  { code: "or", name: "Odia", native: "ଓଡ଼ିଆ" },
  { code: "ta", name: "Tamil", native: "தமிழ்" },
  { code: "te", name: "Telugu", native: "తెలుగు" },
  { code: "brx", name: "Bodo", native: "बड़ो" },
  { code: "sat", name: "Santali", native: "ᱥᱟᱱᱛᱟᱲᱤ" },
  { code: "gu", name: "Gujarati", native: "ગુજરાતી" },
  { code: "kn", name: "Kannada", native: "ಕನ್ನಡ" },
  { code: "ml", name: "Malayalam", native: "മലയാളം" },
  { code: "mr", name: "Marathi", native: "मराठी" },
  { code: "pa", name: "Punjabi", native: "ਪੰਜਾਬੀ" },
  { code: "doi", name: "Dogri", native: "डोगरी" },
  { code: "kok", name: "Konkani", native: "कोंकणी" },
  { code: "ks", name: "Kashmiri", native: "कॉशुर" },
  { code: "mai", name: "Maithili", native: "मैथिली" },
  { code: "mni", name: "Manipuri", native: "ꯃꯤꯇꯩꯂꯣꯟ" },
  { code: "ne", name: "Nepali", native: "नेपाली" },
  { code: "sa", name: "Sanskrit", native: "संस्कृतम्" },
  { code: "sd", name: "Sindhi", native: "سنڌي" },
  { code: "ur", name: "Urdu", native: "اردو" },
];

export const TRIBAL_FOCUS_CODES = ["gon", "unr", "kha", "grt", "trp"] as const;
export const TRANSLATION_READY_CODES = [
  "en", "bn", "hi", "as", "or", "ta", "te", "brx", "sat",
  "gu", "kn", "ml", "mr", "pa", "doi", "kok", "ks", "mai", "mni", "ne", "sa", "sd", "ur",
] as const;

export function isTranslationReady(code: string): boolean {
  return (TRANSLATION_READY_CODES as readonly string[]).includes(code.split("-", 1)[0].toLowerCase());
}
