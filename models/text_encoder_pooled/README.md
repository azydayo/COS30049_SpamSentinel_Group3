---
base_model: cardiffnlp/twitter-roberta-base
library_name: transformers
pipeline_tag: text-classification
tags:
- spam-detection
---

# SpamSentinel text encoder: all three sources

`cardiffnlp/twitter-roberta-base`, fine-tuned to label a social media account as spam or genuine from its
text. It was built for the LLM extension of SpamSentinel (COS30049, Group 03). **It is not the project's
final model**, which is the logistic regression in `models/spamsentinel_final.joblib`.

- **Input:** the English bio and up to 20 recent English tweets, joined with `</s>`. See
  `spamsentinel_ml/text/prepare.py`.
- **Output:** two classes, where class 1 is spam.

## Training

| Setting | Value |
|---|---|
| Trained on | 17,077 accounts, with 1,898 more for validation |
| Epochs | up to 3; the best was epoch 1, by validation loss |
| Learning rate | 0.00002, batch size 16, 256 tokens at most |
| Training time | about 16 minutes |

## Results

Spam is the positive class, with a threshold of 0.5.

| Tested on | Source seen in training? | Accounts | Accuracy | Macro-F1 | TPR | TNR | ROC-AUC |
|---|---|---|---|---|---|---|---|
| Cresci | yes, held-out accounts | 1,789 | 0.852 | 0.845 | 0.798 | 0.957 | 0.974 |
| Honeypot | yes, held-out accounts | 2,000 | 0.853 | 0.853 | 0.840 | 0.866 | 0.917 |
| fox8 | yes, held-out accounts | 456 | 0.963 | 0.963 | 0.996 | 0.930 | 0.998 |

Every source was used in training, so these scores don't show how it handles a new source, and fox8's humans come from older benchmarks.

## Usage

```python
from transformers import AutoModelForSequenceClassification, AutoTokenizer

tok = AutoTokenizer.from_pretrained("models/text_encoder_pooled")
model = AutoModelForSequenceClassification.from_pretrained("models/text_encoder_pooled")
inputs = tok("Bio: Bio text </s> First tweet </s> Second tweet", return_tensors="pt", truncation=True, max_length=256)
print(model(**inputs).logits.softmax(-1)[0, 1].item())
```

## Licence and data

The base model's licence is not stated on the base model's page. Check it before any reuse. The training data comes from academic
datasets with their own terms, so this model is for research and coursework only. See
`dataset/LICENSE_DISCLAIMER.txt`.
