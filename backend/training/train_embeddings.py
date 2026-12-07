"""Fine-tune a multilingual sentence-transformers bi-encoder."""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

from sentence_transformers import SentenceTransformer, InputExample, losses
from torch.utils.data import DataLoader


def split_for_source(source_id: str) -> str:
    bucket = int(hashlib.sha256(source_id.encode()).hexdigest()[:8], 16) % 10
    return "validation" if bucket == 0 else "train"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Reviewed multilingual JSONL pairs")
    parser.add_argument("--output", default="artifacts/bharatvoice-multilingual-embedding")
    parser.add_argument("--base-model", default="intfloat/multilingual-e5-base")
    parser.add_argument("--epochs", type=int, default=1)
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    groups = defaultdict(list)
    languages = set()
    for line in Path(args.data).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if row.get("query") and row.get("positive") and row.get("source_id"):
                groups[split_for_source(str(row["source_id"]))].append(row)
                languages.add(str(row.get("language", "unknown")))

    if len(groups["train"]) < 4:
        raise SystemExit("Need at least 4 reviewed training pairs.")
    if len({r["source_id"] for r in groups["train"]}) < 2:
        raise SystemExit("Training requires pairs from at least two source documents.")

    model = SentenceTransformer(args.base_model)
    # E5 models require task prefixes for correct retrieval behavior.
    examples = [
        InputExample(texts=["query: " + r["query"], "passage: " + r["positive"]])
        for r in groups["train"]
    ]
    loader = DataLoader(examples, shuffle=True, batch_size=args.batch_size)
    loss = losses.MultipleNegativesRankingLoss(model)
    warmup = max(1, int(len(loader) * args.epochs * 0.1))
    model.fit(
        train_objectives=[(loader, loss)],
        epochs=args.epochs,
        warmup_steps=warmup,
        output_path=args.output,
        show_progress_bar=True,
    )
    print(json.dumps({
        "output": args.output,
        "base_model": args.base_model,
        "train_pairs": len(groups["train"]),
        "validation_pairs_reserved": len(groups["validation"]),
        "languages_seen": sorted(languages),
        "note": "Report per-language held-out retrieval metrics before deployment.",
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
