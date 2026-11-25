"""照合スクリプトに共通の引数の読み方。algo=v8（line_aoi、既定）・v81（tip_aoi）・v82（tip_aoi の PARAMS_V82）・v83（PARAMS_V83）・v84（v84.py の PARAMS_V84）と、パラメータ key=value。"""
import line_aoi
import tip_aoi
import v84

ALGOS = dict(v8=(line_aoi, dict(line_aoi.PARAMS, w_poke=1.0)), v81=(tip_aoi, dict(tip_aoi.PARAMS)),
             v82=(tip_aoi, dict(tip_aoi.PARAMS_V82)), v83=(tip_aoi, dict(tip_aoi.PARAMS_V83)),
             v84=(v84, dict(v84.PARAMS_V84)))


def parse(argv, extra=()):
    """返り値：(検出のモジュール, パラメータ, algo の名前, extra に挙げた名前の値)。"""
    kv = dict(a.split("=", 1) for a in argv)
    name = kv.pop("algo", "v8")
    mod, p = ALGOS[name]
    p = dict(p)
    ex = {k: kv.pop(k) for k in extra if k in kv}
    for k, v in kv.items():
        if v.lower() == "none":
            p[k] = None
        elif isinstance(p[k], bool):
            p[k] = v.lower() in ("1", "true")
        elif p[k] is None:
            p[k] = None if v.lower() == "none" else float(v)
        else:
            p[k] = type(p[k])(v)
    return mod, p, name, ex
