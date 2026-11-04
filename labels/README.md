# Hand labels (gold set)

Label files (`*.jsonl`) and the gold-set selection (`gold_set.json`) are gitignored by
default so they are not committed by accident; once the 30 runs are labeled and the
judges pass, un-ignore `gold_set.json` and the label file to freeze the gold set.
See `scripts/label.py` for the workflow.
