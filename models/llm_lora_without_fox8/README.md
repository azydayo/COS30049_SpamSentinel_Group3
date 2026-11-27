---
base_model: Qwen/Qwen2.5-3B-Instruct
library_name: peft
license: other
license_name: qwen-research
pipeline_tag: text-generation
tags:
- base_model:adapter:Qwen/Qwen2.5-3B-Instruct
- lora
- spam-detection
---

# SpamSentinel QLoRA adapter: Cresci and Honeypot, text only

A LoRA adapter for `Qwen/Qwen2.5-3B-Instruct` that labels a social media account as spam or genuine.
It was built for the LLM extension of SpamSentinel (COS30049, Group 03). **It is not the project's
final model**, which is the logistic regression in `models/spamsentinel_final.joblib`. fox8 was left out to test ChatGPT-driven bots it had never seen.

- **Input:** bio and recent English tweets only.
- **Output:** a spam probability, from the model's preference for the spam label over the genuine label.
- **Size:** adapter weights only. The base model downloads on first use.

## Training

| Setting | Value |
|---|---|
| Trained on | 6,000 accounts from Cresci and Honeypot, training splits only |
| Method | 4-bit QLoRA (NF4) on one 8 GB GPU, 1 epoch |
| LoRA | r = 16, alpha = 32, dropout = 0.05 |
| Learning rate | 0.0002, batch size 2, 8 accumulation steps |
| Text limits | up to 10 tweets of 200 characters each, 512 tokens in total |
| Training time | about 4.8 hours |

## Results

Spam is the positive class, with a threshold of 0.5.

| Tested on | Source seen in training? | Accounts | Accuracy | Macro-F1 | TPR | TNR | ROC-AUC |
|---|---|---|---|---|---|---|---|
| Cresci | yes, held-out accounts | 1,789 | 0.936 | 0.928 | 0.965 | 0.880 | 0.977 |
| Honeypot | yes, held-out accounts | 2,000 | 0.793 | 0.791 | 0.879 | 0.707 | 0.905 |
| fox8 | no | 456 | 0.454 | 0.319 | 0.009 | 0.899 | 0.700 |

**Rewriting test.** On 194 held-out Cresci spam accounts whose tweets an LLM rewrote to sound human, TPR
moved from 0.974 to 0.923. The test rewrote at most 20 tweets per account and did not target this model.

## Limits

- Scoring takes about a second per account on a GPU.
- fox8's humans come from older benchmarks, so any fox8 score needs care.
- Text is filtered to English, and an account with no English text gets a marker instead.

## Usage

Run from the repository root, on an NVIDIA GPU:

```python
import sys
sys.path.insert(0, "ml")
from spamsentinel_ml.text.llm_classifier import LLMConfig, account_prompt, load_model, score

cfg = LLMConfig(use_numbers=False)
tok, model = load_model(cfg, adapter_path="models/llm_lora_without_fox8")
prompt = account_prompt({}, "Bio text", ["First tweet", "Second tweet"], cfg)
print(score(model, tok, [prompt], cfg)[0])
```

`account_prompt` takes the numeric features as its first argument, which matter only when `use_numbers` is true.

## Licence and data

The base model's licence is `qwen-research`, stated on the Qwen2.5-3B-Instruct model page. Check it before any reuse. The training data comes from academic
datasets with their own terms, so this model is for research and coursework only. See
`dataset/LICENSE_DISCLAIMER.txt`.
