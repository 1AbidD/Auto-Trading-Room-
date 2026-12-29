"""
ml_pipeline
=============
Pipeline training offline: pull data historis -> feature engineering
(identik dengan live) -> labeling (Triple Barrier) -> training XGBoost
dengan Purged Walk-Forward CV -> export ONNX.
"""