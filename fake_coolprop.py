"""A toy stand-in for CoolProp.PropsSI, used ONLY to test the plumbing of coolprop_pro offline.

It is a made-up fluid (constant cp, Clausius-Clapeyron saturation). Its numbers are not physical
and must never be used for engineering results.
"""
import math
import sys
import types

CP_, R_, L_ = 500.0, 90.0, 2.0e5
TREF, PREF, TC, PC, TT = 300.0, 1.0e6, 380.0, 4.0e6, 150.0


def tsat(p):
    return 1.0 / (1.0 / TREF - (R_ / L_) * math.log(p / PREF))


def psat(t):
    return PREF * math.exp((L_ / R_) * (1.0 / TREF - 1.0 / t))


def _s_liq(t):
    return CP_ * math.log(t / TREF)


def _s_satv(p):
    ts = tsat(p)
    return _s_liq(ts) + L_ / ts


def _resolve(inp):
    keys = set(inp)
    if keys == {"T", "Q"}:
        t, q = inp["T"], inp["Q"]; p = psat(t)
    elif keys == {"P", "Q"}:
        p, q = inp["P"], inp["Q"]; t = tsat(p)
    elif keys == {"T", "P"}:
        t, p = inp["T"], inp["P"]; q = 1.0 if t > tsat(p) else 0.0
        return _single_phase(t, p, q)
    elif keys == {"P", "H"}:
        p, h = inp["P"], inp["H"]; ts = tsat(p); hl = CP_ * ts
        if h <= hl:
            return _single_phase(h / CP_, p, 0.0)
        if h >= hl + L_:
            return _single_phase((h - L_) / CP_, p, 1.0)
        t, q = ts, (h - hl) / L_
    elif keys == {"P", "S"}:
        p, s = inp["P"], inp["S"]; ts = tsat(p); ssv = _s_satv(p)
        if s >= ssv:
            return _single_phase(ts * math.exp((s - ssv) / CP_), p, 1.0)
        if s <= _s_liq(ts):
            return _single_phase(TREF * math.exp(s / CP_), p, 0.0)
        t, q = ts, (s - _s_liq(ts)) / (L_ / ts)
    else:
        raise ValueError(f"unsupported inputs {keys}")
    return {"T": t, "P": p, "Q": q, "H": CP_ * t + q * L_, "S": _s_liq(t) + q * L_ / t}


def _single_phase(t, p, vapour):
    ts = tsat(p)
    if vapour:
        return {"T": t, "P": p, "Q": -1.0, "H": CP_ * t + L_, "S": _s_satv(p) + CP_ * math.log(t / ts), "vap": True}
    return {"T": t, "P": p, "Q": -1.0, "H": CP_ * t, "S": _s_liq(t), "vap": False}


_CONST = {"Tcrit": TC, "pcrit": PC, "Ttriple": TT, "molar_mass": 0.1, "GWP100": 1300.0}


def props_si(out, *args):
    if len(args) == 1:
        if out not in _CONST:
            raise ValueError(out)
        return _CONST[out]
    n1, v1, n2, v2, _fluid = args
    st = _resolve({n1: v1, n2: v2})
    if out in ("T", "P", "H", "S"):
        return st[out]
    if out == "Q":
        return st["Q"]
    if out == "D":
        q = st["Q"]
        if q < 0:
            return p_over_rt(st) if st.get("vap") else 1000.0
        return 1000.0 if q == 0 else p_over_rt(st)
    if out == "C":
        return CP_
    raise ValueError(out)


def p_over_rt(st):
    return st["P"] / (R_ * st["T"])


def install(monkeypatch):
    pkg, mod = types.ModuleType("CoolProp"), types.ModuleType("CoolProp.CoolProp")
    mod.PropsSI = props_si
    pkg.CoolProp = mod
    monkeypatch.setitem(sys.modules, "CoolProp", pkg)
    monkeypatch.setitem(sys.modules, "CoolProp.CoolProp", mod)
