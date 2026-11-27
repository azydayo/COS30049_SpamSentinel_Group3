# Final model: LogisticRegression

38 features, 18974 training accounts.

## The rule applied

```
                         heldout_worst  lodo_mean  lodo_worst  meets_target
candidate                                                                  
LogisticRegression               0.882      0.671       0.593          True
LogisticRegressionTuned          0.883      0.636       0.572          True
RandomForest                     0.923      0.536       0.314          True
HistGradientBoosting             0.925      0.522       0.320          True
LogisticPlusBoosting             0.918      0.514       0.332          True
```

## Winner's scores

```
experiment tested_on  accuracy   tpr   tnr  f1_macro  ci_low  ci_high  roc_auc
   heldout    cresci     0.946 0.950 0.937     0.940   0.928    0.951    0.981
   heldout      fox8     0.932 0.969 0.895     0.932   0.908    0.954    0.966
   heldout  honeypot     0.882 0.899 0.865     0.882   0.875    0.889    0.947
      lodo    cresci     0.783 0.736 0.875     0.775   0.766    0.783    0.865
      lodo      fox8     0.667 0.420 0.913     0.645   0.626    0.664    0.876
      lodo  honeypot     0.647 0.977 0.293     0.593   0.588    0.598    0.891
```

## Review band on held-out accounts

```
          band_low  band_high  share_in_band  n_in_band  accuracy_in_band  accuracy_outside_band  errors_caught_by_band  errors_total
cresci        0.35       0.65          0.055       99.0             0.616                  0.965                   38.0          97.0
fox8          0.35       0.65          0.081       37.0             0.649                  0.957                   13.0          31.0
honeypot      0.35       0.65          0.087      692.0             0.575                  0.911                  294.0         940.0
```
