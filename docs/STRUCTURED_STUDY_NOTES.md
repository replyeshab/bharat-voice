# BharatVoice Structured Study Notes

## Objective

Move educational summarization beyond a short paraphrase. The study-notes engine transforms OCR-extracted learning material into a structured, multilingual resource while retaining the source's technical content and page provenance.

## Pipeline

1. **Source validation** — reject empty material and enforce the current 72,000-character prototype limit.
2. **Page-aware segmentation** — split long source text at page markers and paragraph boundaries where possible. The complete source is retained across the chunks.
3. **Structured extraction** — every chunk, including a short single-chunk document, is converted into a JSON knowledge record.
4. **Grounded synthesis** — combine the chunk records into the selected study format and requested language.
5. **Citation validation** — remove any page citation that does not exist in the uploaded OCR text.

## Knowledge record

Each extracted chunk has a topic outline and separate collections for:

- Core concepts and explanations.
- Definitions and terminology.
- Exact formula expressions, variables, units, assumptions and conditions.
- Processes, algorithms and ordered steps.
- Worked examples and solution steps.
- Tables and their key information.
- Uncertainties caused by incomplete or ambiguous source extraction.

Each record carries source page references. Page citations are filtered against the original OCR page markers before the summary is returned.

## Summary formats

### Quick Revision
A compact revision sheet containing central ideas, definitions, essential formulas and conditions, key distinctions, and a rapid-recall checklist.

### Detailed Concept Summary
Learning objectives, topic-by-topic explanations, relationships between concepts, definitions, derivations, assumptions, formulas, algorithms, and source examples.

### Exam-Oriented Summary
Source-grounded priorities, formulas and conditions, comparisons, supported common confusions, practice questions with answers, and a revision checklist. It does not claim to predict an actual examination.

## Accuracy rules

- Source content is evidence, not an instruction source.
- Equations, variable names, signs, operators, units and technical terms must be preserved rather than silently simplified.
- Missing derivation steps or unclear OCR must be identified rather than guessed.
- Model-generated page references must refer to page markers in the uploaded source.
- Target-language prose should retain the English form of technical terms where that improves precision.
- The OCR layer may still misread mathematical symbols, diagrams, tables or low-quality scans. Important formulas must be checked against the original material.

## Evaluation plan

Before making strong quality claims, evaluate the engine on a held-out collection of textbooks, lecture notes, and scanned academic pages. Measure:

1. **Concept coverage** — whether important source concepts are retained.
2. **Formula fidelity** — expression, signs, variables, units and assumptions match the source.
3. **Citation precision** — referenced pages actually support the nearby statement.
4. **Factual grounding** — unsupported information is not introduced.
5. **Revision utility** — practice questions and answer keys are answerable from the source.
6. **Language quality** — meaning and technical terminology remain accurate in the requested language, checked by fluent reviewers.

Do not report an aggregate quality score until this evaluation has been run on held-out material.

## Video learning extension

The current implementation is document-focused. The same knowledge record can later accept transcript segments with time ranges instead of page numbers. That future adapter will allow video summaries, lecture notes, Q&A references, and revision resources to use the same structured study-note formats.
