# PRISMO stress test

## Random Forest compared with the paper

| Dataset | Features (Full -> FS4) | Accuracy Full | Accuracy FS4 | TPR FS4 | TNR FS4 | Build ms Full | Build ms FS4 |
|---|---|---|---|---|---|---|---|
| PRISMO paper | 62 -> 19 | 0.8816 | 0.8826 | 0.7240 | 0.9620 | 1240 | 620 |
| cresci | 64 -> 11 | 0.9902 | 0.9904 | 0.9898 | 0.9913 | 2367 | 971 |
| honeypot | 48 -> 13 | 0.9249 | 0.9264 | 0.9404 | 0.9124 | 3284 | 1306 |
| pooled | 48 -> 13 | 0.9531 | 0.9524 | 0.9591 | 0.9437 | 3993 | 2275 |

## FS4 stability across seeds

| Dataset | Mean Jaccard | Kept in every seed |
|---|---|---|
| cresci | 0.162 | none |
| honeypot | 0.351 | frac_tweets_with_spam_word, n_tweets_collected, followees_count, follower_followee_ratio |
| pooled | 0.386 | frac_tweets_with_spam_word, n_tweets_collected, followees_count, account_age_days |
