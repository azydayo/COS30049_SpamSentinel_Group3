# Text encoder across datasets

| Trained on | Tested on | Seen? | accuracy | tpr | tnr | f1_macro | roc_auc |
|---|---|---|---|---|---|---|---|
| cresci | cresci | True | 0.950 | 0.981 | 0.889 | 0.943 | 0.984 |
| cresci | honeypot | False | 0.678 | 0.713 | 0.642 | 0.677 | 0.780 |
| cresci | fox8 | False | 0.461 | 0.000 | 0.923 | 0.316 | 0.662 |
| honeypot | cresci | False | 0.626 | 0.492 | 0.889 | 0.626 | 0.808 |
| honeypot | honeypot | True | 0.859 | 0.838 | 0.879 | 0.858 | 0.920 |
| honeypot | fox8 | False | 0.643 | 0.453 | 0.833 | 0.629 | 0.780 |
| fox8 | cresci | False | 0.339 | 0.001 | 0.999 | 0.254 | 0.455 |
| fox8 | honeypot | False | 0.502 | 0.004 | 0.999 | 0.338 | 0.565 |
| fox8 | fox8 | True | 0.998 | 0.996 | 1.000 | 0.998 | 1.000 |
| honeypot+fox8 | cresci | False | 0.613 | 0.431 | 0.967 | 0.612 | 0.905 |
| honeypot+fox8 | honeypot | True | 0.861 | 0.833 | 0.889 | 0.861 | 0.929 |
| honeypot+fox8 | fox8 | True | 0.989 | 0.996 | 0.982 | 0.989 | 1.000 |
| cresci+fox8 | cresci | True | 0.950 | 0.979 | 0.894 | 0.944 | 0.984 |
| cresci+fox8 | honeypot | False | 0.648 | 0.607 | 0.690 | 0.648 | 0.746 |
| cresci+fox8 | fox8 | True | 0.969 | 0.996 | 0.943 | 0.969 | 1.000 |
| cresci+honeypot | cresci | True | 0.856 | 0.800 | 0.965 | 0.850 | 0.976 |
| cresci+honeypot | honeypot | True | 0.858 | 0.825 | 0.891 | 0.858 | 0.916 |
| cresci+honeypot | fox8 | False | 0.461 | 0.011 | 0.912 | 0.324 | 0.696 |
| cresci+honeypot+fox8 | cresci | True | 0.852 | 0.798 | 0.957 | 0.845 | 0.974 |
| cresci+honeypot+fox8 | honeypot | True | 0.853 | 0.840 | 0.866 | 0.853 | 0.917 |
| cresci+honeypot+fox8 | fox8 | True | 0.963 | 0.996 | 0.930 | 0.963 | 0.998 |
