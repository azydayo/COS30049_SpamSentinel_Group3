# Tuning

Macro-F1, tuned against default.

```
variant                                                default  tuned
experiment tested_on feature_set model                               
final      cresci    all         HistGradientBoosting    0.983  0.981
                                 LogisticRegression      0.966  0.966
                                 RandomForest            0.985  0.980
                     no_time     HistGradientBoosting    0.981  0.980
                                 LogisticRegression      0.943  0.943
                                 RandomForest            0.981  0.978
           fox8      all         HistGradientBoosting    0.982  0.982
                                 LogisticRegression      0.945  0.950
                                 RandomForest            0.985  0.985
                     no_time     HistGradientBoosting    0.974  0.974
                                 LogisticRegression      0.941  0.941
                                 RandomForest            0.967  0.969
           honeypot  all         HistGradientBoosting    0.939  0.940
                                 LogisticRegression      0.893  0.891
                                 RandomForest            0.931  0.919
                     no_time     HistGradientBoosting    0.934  0.934
                                 LogisticRegression      0.885  0.885
                                 RandomForest            0.930  0.919
lodo       cresci    all         HistGradientBoosting    0.483  0.474
                                 LogisticRegression      0.816  0.771
                                 RandomForest            0.525  0.517
                     no_time     HistGradientBoosting    0.502  0.493
                                 LogisticRegression      0.809  0.809
                                 RandomForest            0.531  0.530
           fox8      all         HistGradientBoosting    0.324  0.325
                                 LogisticRegression      0.885  0.874
                                 RandomForest            0.321  0.321
                     no_time     HistGradientBoosting    0.315  0.331
                                 LogisticRegression      0.662  0.583
                                 RandomForest            0.318  0.316
           honeypot  all         HistGradientBoosting    0.670  0.629
                                 LogisticRegression      0.579  0.613
                                 RandomForest            0.711  0.679
                     no_time     HistGradientBoosting    0.718  0.641
                                 LogisticRegression      0.592  0.642
                                 RandomForest            0.754  0.688
```

## Stability over 80% training samples (macro-F1)

```
                                     mean    std    min    max
tested_on feature_set model                                   
cresci    all         DecisionTree  0.624  0.177  0.443  0.826
                      RandomForest  0.522  0.005  0.517  0.530
          no_time     DecisionTree  0.597  0.140  0.450  0.816
                      RandomForest  0.529  0.003  0.524  0.530
fox8      all         DecisionTree  0.418  0.162  0.287  0.663
                      RandomForest  0.319  0.002  0.316  0.321
          no_time     DecisionTree  0.329  0.042  0.302  0.403
                      RandomForest  0.316  0.002  0.314  0.318
honeypot  all         DecisionTree  0.644  0.105  0.490  0.744
                      RandomForest  0.717  0.008  0.708  0.725
          no_time     DecisionTree  0.747  0.010  0.731  0.757
                      RandomForest  0.756  0.005  0.748  0.763
```
