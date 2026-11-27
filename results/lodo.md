# Cross-dataset results (Random Forest)

## Content tier

| experiment | trained_on | tested_on | feature_set | accuracy | tpr | tnr | f1_macro | roc_auc |
|---|---|---|---|---|---|---|---|---|
| within | cresci | cresci | all | 0.988 | 0.986 | 0.993 | 0.987 | 0.996 |
| within | cresci | cresci | fs4 | 0.988 | 0.987 | 0.990 | 0.987 | 0.995 |
| within | cresci | cresci | no_time | 0.987 | 0.982 | 0.995 | 0.985 | 0.995 |
| transfer | cresci | fox8 | all | 0.484 | 0.000 | 0.968 | 0.326 | 0.412 |
| transfer | cresci | fox8 | fs4 | 0.483 | 0.000 | 0.967 | 0.326 | 0.283 |
| transfer | cresci | fox8 | no_time | 0.472 | 0.001 | 0.944 | 0.321 | 0.359 |
| transfer | cresci | honeypot | all | 0.725 | 0.864 | 0.575 | 0.717 | 0.821 |
| transfer | cresci | honeypot | fs4 | 0.731 | 0.873 | 0.578 | 0.723 | 0.738 |
| transfer | cresci | honeypot | no_time | 0.740 | 0.857 | 0.613 | 0.734 | 0.841 |
| lodo | fox8+honeypot | cresci | all | 0.532 | 0.307 | 0.972 | 0.525 | 0.923 |
| lodo | fox8+honeypot | cresci | fs4 | 0.346 | 0.017 | 0.990 | 0.270 | 0.824 |
| lodo | fox8+honeypot | cresci | no_time | 0.537 | 0.323 | 0.953 | 0.531 | 0.855 |
| within | fox8 | fox8 | all | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| within | fox8 | fox8 | fs4 | 0.989 | 0.978 | 1.000 | 0.989 | 0.999 |
| within | fox8 | fox8 | no_time | 0.991 | 0.982 | 1.000 | 0.991 | 1.000 |
| transfer | fox8 | cresci | all | 0.339 | 0.000 | 1.000 | 0.253 | 0.868 |
| transfer | fox8 | cresci | fs4 | 0.341 | 0.007 | 0.993 | 0.259 | 0.815 |
| transfer | fox8 | cresci | no_time | 0.338 | 0.000 | 0.999 | 0.253 | 0.815 |
| transfer | fox8 | honeypot | all | 0.484 | 0.005 | 0.998 | 0.330 | 0.683 |
| transfer | fox8 | honeypot | fs4 | 0.547 | 0.392 | 0.714 | 0.538 | 0.619 |
| transfer | fox8 | honeypot | no_time | 0.483 | 0.003 | 0.999 | 0.328 | 0.663 |
| lodo | cresci+honeypot | fox8 | all | 0.462 | 0.006 | 0.917 | 0.321 | 0.533 |
| lodo | cresci+honeypot | fox8 | fs4 | 0.484 | 0.000 | 0.969 | 0.326 | 0.324 |
| lodo | cresci+honeypot | fox8 | no_time | 0.458 | 0.005 | 0.910 | 0.318 | 0.572 |
| within | honeypot | honeypot | all | 0.937 | 0.943 | 0.930 | 0.937 | 0.980 |
| within | honeypot | honeypot | fs4 | 0.906 | 0.912 | 0.898 | 0.905 | 0.961 |
| within | honeypot | honeypot | no_time | 0.935 | 0.944 | 0.926 | 0.935 | 0.979 |
| transfer | honeypot | cresci | all | 0.513 | 0.325 | 0.880 | 0.510 | 0.806 |
| transfer | honeypot | cresci | fs4 | 0.464 | 0.307 | 0.769 | 0.462 | 0.672 |
| transfer | honeypot | cresci | no_time | 0.523 | 0.318 | 0.922 | 0.518 | 0.787 |
| transfer | honeypot | fox8 | all | 0.454 | 0.264 | 0.644 | 0.434 | 0.557 |
| transfer | honeypot | fox8 | fs4 | 0.550 | 0.331 | 0.770 | 0.527 | 0.686 |
| transfer | honeypot | fox8 | no_time | 0.411 | 0.035 | 0.787 | 0.314 | 0.535 |
| lodo | cresci+fox8 | honeypot | all | 0.716 | 0.816 | 0.608 | 0.711 | 0.800 |
| lodo | cresci+fox8 | honeypot | fs4 | 0.533 | 0.244 | 0.844 | 0.493 | 0.716 |
| lodo | cresci+fox8 | honeypot | no_time | 0.759 | 0.857 | 0.653 | 0.754 | 0.852 |

## Profile tier, leave one dataset out

| tested_on | spam_relevant | bots | humans | accuracy | tpr | tnr | f1_macro | roc_auc |
|---|---|---|---|---|---|---|---|---|
| botometer-feedback-2019 | False | 136 | 95 | 0.584 | 0.522 | 0.674 | 0.584 | 0.659 |
| botwiki-2019 | False | 695 | 0 | 0.473 | 0.473 | 0.000 | 0.321 | nan |
| celebrity-2019 | False | 0 | 5829 | 0.921 | 0.000 | 0.921 | 0.479 | nan |
| cresci | True | 5911 | 3028 | 0.687 | 0.611 | 0.837 | 0.683 | 0.833 |
| cresci-2017-profile | False | 4980 | 0 | 0.906 | 0.906 | 0.000 | 0.475 | nan |
| cresci-rtbust-2019 | False | 353 | 340 | 0.579 | 0.275 | 0.894 | 0.537 | 0.669 |
| cresci-stock-2018 | True | 7102 | 6169 | 0.554 | 0.456 | 0.667 | 0.552 | 0.609 |
| fox8 | True | 1140 | 1134 | 0.506 | 0.150 | 0.863 | 0.434 | 0.684 |
| gilani-2017 | False | 1063 | 1003 | 0.497 | 0.096 | 0.922 | 0.402 | 0.562 |
| honeypot | True | 20667 | 19220 | 0.773 | 0.737 | 0.811 | 0.773 | 0.824 |
| midterm-2018 | False | 42446 | 7781 | 0.625 | 0.582 | 0.862 | 0.570 | 0.869 |
| political-bots-2019 | False | 62 | 0 | 0.210 | 0.210 | 0.000 | 0.173 | nan |
| pronbots-2019 | True | 17882 | 0 | 0.414 | 0.414 | 0.000 | 0.293 | nan |
| vendor-purchased-2019 | False | 1070 | 0 | 0.666 | 0.666 | 0.000 | 0.400 | nan |
| verified-2019 | False | 0 | 1928 | 0.959 | 0.000 | 0.959 | 0.490 | nan |
