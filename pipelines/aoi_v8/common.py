"""照合スクリプトに共通の引数の読み方。algo=v8（line_aoi、既定）または algo=v81（tip_aoi）と、パラメータ key=value。"""
import line_aoi
import tip_aoi

ALGOS = dict(v8=(line_aoi, dict(line_aoi.PARAMS, w_poke=1.0)), v81=(tip_aoi, dict(tip_aoi.PARAMS)))


def parse(argv, extra=()):
    """返り値：(検出のモジュール, パラメータ, algo の名前, extra に挙げた名前の値)。"""
    kv = dict(a.split("=", 1) for a in argv)
    name = kv.pop("algo", "v8")
    mod, p = ALGOS[name]
    p = dict(p)
    ex = {k: kv.pop(k) for k in extra if k in kv}
    for k, v in kv.items():
        p[k] = (v.lower() in ("1", "true")) if isinstance(p[k], bool) else type(p[k])(v)
    return mod, p, name, ex
