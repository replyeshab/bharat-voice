# Language technology and dataset register

This register is an integration shortlist, not a declaration that Bharat Voice owns, has downloaded, or is authorised to redistribute any of the resources below. Dataset, model-weight, code, API, and per-record source terms must be reviewed separately before commercial or public deployment.

| Resource | What it can contribute | Languages / relevance | Licensing and provenance notes | Integration status |
|---|---|---|---|---|
| [AI4Bharat IndicTrans2](https://github.com/AI4Bharat/IndicTrans2) | Machine translation models, tokenizer/inference code, BPCC training resources and IN22 evaluation sets | 22 scheduled Indic languages; includes Bodo and Santali/Ol Chiki | Repository documents artifact-specific licenses: model checkpoints MIT, some benchmark/seed assets CC-BY-4.0, some packaged mined corpora CC0. Do not infer that every upstream source text is public domain. | BHASHINI inference adapter configured by environment; local IndicTrans2 inference not bundled |
| [BHASHINI / ULCA](https://bhashini-developer-portal.bhashini.co.in/docs/get-started/authentication) | Server-side translation, text-language detection, ASR, TTS and multi-task inference pipelines | Provider catalog is broader than this starter's validated language matrix | Requires a developer account, approved inference key and selected service IDs. Credentials must remain server-side. Check provider model and language-pair availability before enabling a capability. | Translation and text language detection adapters implemented; ASR/TTS pipeline adapters not yet wired |
| [AdiVaani](https://adivaani.tribal.gov.in/about-us) / [AdiKosh](https://adikosh-adivaani.tribal.gov.in/) | Community-informed translation and language resources; validated contributions, speech and text corpora, model research | Official portal currently documents 13 tribal languages; examples include Gondi, Mundari, Santali, Garo and Kokborok | Native-speaker contributions are validated with communities, State Tribal Research Institutes and language experts. This is a strong potential research/partnership route. No public API or redistribution permission is assumed here. | Ecosystem reference only; no AdiVaani integration or copied corpus |
| [CIIL Bhasha Sanchika](https://sanchika.ciil.org/) / [SPPEL](https://www.ciil.org/) | Digital archival resources: text, image, audio and video; endangered-language documentation and language materials | Endangered mother tongues documented through CIIL and partner institutions | Review item-level metadata, contributor rights, consent, licences and reuse conditions. A public archive is not a blanket licence for bulk model training. | Research lead only; no data downloaded or ingested |
| [Mozilla Common Voice](https://commonvoice.github.io/common-voice-docs/en/datasets/) | Speech recordings and validated transcripts for ASR evaluation or training where the required language release exists | Language availability varies by release; verify each locale and release | Dataset docs state Common Voice language datasets are CC0. Since Common Voice 23.0, dataset downloads are distributed through Mozilla Data Collective. Respect speaker privacy conditions and dataset-version terms. | Not downloaded; locale coverage and release quality must be checked |
| [Samanantar](https://huggingface.co/datasets/ai4bharat/samanantar) | English–Indic parallel text useful for research and translation evaluation | Assamese, Bengali, Gujarati, Hindi, Kannada, Malayalam, Marathi, Odia, Punjabi, Tamil and Telugu | The Hugging Face dataset card lists CC-BY-NC-4.0, while IndicTrans2's BPCC artifact table lists a CC0 licence for packaged “existing mined corpora (NLLB & Samanantar)”. Resolve subset/version/source-lineage and attribution obligations before reuse; do not assume commercial permission. | Not downloaded; rights reconciliation required |

## Capability registry policy

For every language and direction, maintain separate evidence and release gates for:

- OCR: script, font/print quality, layout, newspaper columns, blur/noise, page orientation and per-script CER/WER.
- Text language identification: language code, script code, confidence calibration, mixed-language performance and abstention threshold.
- Translation: source-target direction, domain (news), named entities, numerals, quotes, dialect variation, human review and benchmark score.
- ASR: dialect, speaker diversity, noise conditions, WER/CER, and consent/provenance for audio.
- TTS: language/script/voice coverage, intelligibility, pronunciation, consent and whether generated audio is permitted for the intended use.

Use statuses such as `not_configured`, `provider_model_listed`, `configured_unvalidated`, `pilot_human_review`, `production_validated`, and `unavailable`. The current API returns only a coarse configuration state; it is not a quality certification.

## Minimum review checklist before importing a corpus

1. Identify the original creator/collector, source URL, date/version, language/script/dialect and collection methodology.
2. Verify licence at the exact artifact and record level; record attribution and non-commercial/share-alike obligations.
3. Confirm informed consent and permitted purpose for human speech, personal data, community knowledge, folklore and sensitive cultural materials.
4. Check community governance, access restrictions, opt-out/deletion procedures and terms for derivative models.
5. Run duplicate, contamination, PII, offensive-content and data-quality audits before training or evaluation.
6. Keep provenance and licence metadata with every imported shard and model release.
