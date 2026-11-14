"""Experimental partial-synthesis inference with explicit out-of-range abstention."""
import numpy as np


def infer(model, vector, cap):
    if type(cap) is not int or cap<=0:raise ValueError('Positive integer cap required')
    x=np.asarray(vector,dtype=float);low=np.asarray(model['low'],dtype=float);high=np.asarray(model['high'],dtype=float)
    if x.shape!=(8,) or low.shape!=(8,) or high.shape!=(8,):raise ValueError('Expected eight count features and bounds')
    if not np.isfinite(x).all() or not np.isfinite(low).all() or not np.isfinite(high).all() or (x<0).any() or (low<0).any() or (high<low).any():raise ValueError('Invalid features or bounds')
    outside=np.flatnonzero((x<low)|(x>high)).tolist()
    if outside:
        return dict(status='requires_measurement',predicted_cells=None,estimated_within_budget=None,cap=cap,outside_feature_indices=outside,
                    certified=False,reason='Outside observed training feature ranges; no fallback budget verdict.')
    positive=float(model['positive'].predict([x])[0]);correction=float(model['residual'].predict([x])[0])
    if not np.isfinite([positive,correction]).all():raise ValueError('Nonfinite model output')
    prediction=max(0,max(0,positive)+correction)
    return dict(status='estimate_only',predicted_cells=prediction,estimated_within_budget=bool(prediction<=cap),cap=cap,outside_feature_indices=[],
                certified=False,reason='Inside coordinate ranges; this is not calibrated joint-distribution support or verified hardware feasibility.')
