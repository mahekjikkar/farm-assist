# Experiments

`2025-llama-3.2-1b-lora-finetuning.ipynb` is the first version of this project's ML work
(Google Colab, Tesla T4). It does two things:

1. Fine-tunes `unsloth/Llama-3.2-1B-bnb-4bit` on 969 Marathi question-answer pairs with
   QLoRA (r = 16, alpha = 16, all attention and MLP projections, 11.3M of 1.25B parameters
   trained), 60 steps, response-only loss masking. Final training loss 1.66.
2. Embeds 75 schemes with BGE-M3 into a FAISS `IndexFlatIP` index.

It is kept for reference and is **not** part of the running system. Why it was replaced is
explained in [docs/DESIGN.md](../docs/DESIGN.md#d14-the-fine-tuned-1b-model-leaves-the-serving-path).
In short: the 1B model produced fluent but wrong facts, it trained for about half an epoch,
its BLEU/ROUGE evaluation ran on training rows (and ROUGE's default tokenizer drops
Devanagari), and the source data files were not in the repository.
