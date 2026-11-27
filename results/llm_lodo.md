# QLoRA LLM across datasets

| Run | Trained on | Tested on | Seen? | accuracy | tpr | tnr | f1_macro | roc_auc |
|---|---|---|---|---|---|---|---|---|
| cresci_numbers | cresci | cresci | True | 0.981 | 0.986 | 0.970 | 0.979 | 0.996 |
| cresci_numbers | cresci | honeypot | False | 0.818 | 0.944 | 0.691 | 0.815 | 0.918 |
| cresci_numbers | cresci | fox8 | False | 0.456 | 0.000 | 0.912 | 0.313 | 0.460 |
| cresci_text | cresci | cresci | True | 0.930 | 0.976 | 0.840 | 0.920 | 0.978 |
| cresci_text | cresci | honeypot | False | 0.680 | 0.718 | 0.642 | 0.680 | 0.723 |
| cresci_text | cresci | fox8 | False | 0.465 | 0.000 | 0.930 | 0.317 | 0.456 |
| without_fox8 | cresci+honeypot | cresci | True | 0.936 | 0.965 | 0.880 | 0.928 | 0.977 |
| without_fox8 | cresci+honeypot | honeypot | True | 0.793 | 0.879 | 0.707 | 0.791 | 0.905 |
| without_fox8 | cresci+honeypot | fox8 | False | 0.454 | 0.009 | 0.899 | 0.319 | 0.700 |
| pooled_text | cresci+honeypot+fox8 | cresci | True | 0.932 | 0.954 | 0.891 | 0.924 | 0.977 |
| pooled_text | cresci+honeypot+fox8 | honeypot | True | 0.795 | 0.876 | 0.714 | 0.794 | 0.906 |
| pooled_text | cresci+honeypot+fox8 | fox8 | True | 0.969 | 0.991 | 0.947 | 0.969 | 0.998 |
