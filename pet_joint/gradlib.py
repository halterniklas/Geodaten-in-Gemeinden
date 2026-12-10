"""Distance-into-patch (gradient) features on a scale grid, shared by build_joint.py and gradient_tests.py."""
import numpy as np
from scipy.ndimage import distance_transform_edt, uniform_filter


def gradient_features(F, res):
    cls = F["cls"]
    water, tree = cls == 3, cls == 4
    green = np.isin(cls, [2, 4, 6]) | water
    sealed = np.isin(cls, [1, 5])
    rail = cls == 5
    sealedish = np.isin(cls, [1, 5, 9]).astype(np.float32)
    g = {}
    g["d_into_water"] = np.where(water, distance_transform_edt(water) * res, 0)
    g["d_into_sealed"] = np.where(sealed, distance_transform_edt(~green) * res, 0)
    g["d_into_rail"] = np.where(rail, distance_transform_edt(rail) * res, 0)
    g["d_into_canopy"] = np.where(tree, F["d_in"], 0)
    for r in (200, 500):
        k = max(1, int(round(r / res)) | 1)
        g[f"f_sealed_{r}"] = uniform_filter(sealedish, k)
        g[f"f_green_{r}"] = uniform_filter((green & ~water).astype(np.float32), k)
    return {k: v.astype(np.float32) for k, v in g.items()}
