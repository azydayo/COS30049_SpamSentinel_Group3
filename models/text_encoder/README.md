---
base_model: cardiffnlp/twitter-roberta-base
library_name: transformers
pipeline_tag: text-classification
tags:
- spam-detection
---

# SpamSentinel text encoder: Cresci

`cardiffnlp/twitter-roberta-base`, fine-tuned to label a social media account as spam or genuine from its
text. It was built for the LLM extension of SpamSentinel (COS30049, Group 03). **It is not the project's
final model**, which is the logistic regression in `models/spamsentinel_final.joblib`.

- **Input:** the English bio and up to 20 recent English tweets, joined with `</s>`. See
  `spamsentinel_ml/text/prepare.py`.
- **Output:** two classes, where class 1 is spam.

## Training

| Setting | Value |
|---|---|
| Trained on | 6,436 accounts, with 716 more for validation |
| Epochs | up to 3; the best was epoch 2, by validation loss |
| Learning rate | 0.00002, batch size 16, 256 tokens at most |
| Training time | about 10 minutes |

## Results

Spam is the positive class, with a threshold of 0.5.

Held-out Cresci accounts (1,789): accuracy 0.955, macro-F1 0.949, TPR 0.980, TNR 0.906, ROC-AUC 0.985.

Unseen sources, from a separate run with the same settings (`run_text_lodo.py`):

| Tested on | Source seen in training? | Accounts | Accuracy | Macro-F1 | TPR | TNR | ROC-AUC |
|---|---|---|---|---|---|---|---|
| Honeypot | no | 12,000 | 0.678 | 0.677 | 0.713 | 0.642 | 0.780 |
| fox8 | no | 2,279 | 0.461 | 0.316 | 0.000 | 0.923 | 0.662 |

**Rewriting test.** On 194 held-out Cresci spam accounts whose tweets an LLM rewrote to sound human, TPR fell from 0.974 to 0.624. This encoder is much weaker against rewriting than QLoRA.

## Usage

```python
from transformers import AutoModelForSequenceClassification, AutoTokenizer

tok = AutoTokenizer.from_pretrained("models/text_encoder")
model = AutoModelForSequenceClassification.from_pretrained("models/text_encoder")
inputs = tok("Bio: Bio text </s> First tweet </s> Second tweet", return_tensors="pt", truncation=True, max_length=256)
print(model(**inputs).logits.softmax(-1)[0, 1].item())
```

## Licence and data

The base model's licence is not stated on the base model's page. Check it before any reuse. The training data comes from academic
datasets with their own terms, so this model is for research and coursework only. See
`dataset/LICENSE_DISCLAIMER.txt`.
