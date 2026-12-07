"""Generate candidate multilingual retrieval pairs from BharatVoice document chunks.

Input JSONL: {"source_id":"...", "chunk_id":"...", "language":"bn", "text":"..."}
Output JSONL: source_id, chunk_id, language, query, positive.
Questions are weakly supervised and require review before training.
"""
import argparse
import json
import os
from pathlib import Path

from groq import Groq


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--model", default="llama-3.3-70b-versatile")
    parser.add_argument("--questions-per-chunk", type=int, default=3)
    args = parser.parse_args()

    key = os.getenv("GROQ_API_KEY")
    if not key:
        raise SystemExit("Set GROQ_API_KEY in the environment; do not commit secrets.")
    client = Groq(api_key=key)
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)

    with open(args.input, encoding="utf-8") as src, target.open("w", encoding="utf-8") as dst:
        for line_no, line in enumerate(src, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            passage = str(item.get("text", "")).strip()
            language = str(item.get("language", "unknown"))
            if len(passage) < 120:
                continue
            prompt = (
                f"The passage language is {language}. Generate up to "
                f"{args.questions_per_chunk} factual questions in that same language. "
                "Each question must be answerable only from the passage. Return JSON only "
                "with key questions and an array of strings. Do not translate or invent facts.\n"
                f"PASSAGE:\n{passage[:12000]}"
            )
            result = client.chat.completions.create(
                model=args.model,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[{"role": "user", "content": prompt}],
            )
            data = json.loads(result.choices[0].message.content or "{}")
            for question in data.get("questions", [])[: args.questions_per_chunk]:
                if isinstance(question, str) and len(question.strip()) >= 8:
                    dst.write(json.dumps({
                        "source_id": str(item.get("source_id", "unknown")),
                        "chunk_id": str(item.get("chunk_id", line_no)),
                        "language": language,
                        "query": question.strip(),
                        "positive": passage,
                    }, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
