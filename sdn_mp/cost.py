"""Link cost (owner: M5).

c_e = alpha*d_hat + beta*phi(u) + chi*l_hat + lambda*psi(r) + zeta*U
(study, section 14). Every weight comes from cfg["cost"].
"""
import math


def phi(u, c):
    kind = c["phi"]
    if kind == "phi1":
        return u
    if kind == "phi2":
        eps = c["phi2_eps"]
        return -math.log(1.0 - min(u, 1.0 - eps))
    if kind == "phi3":
        # exponent clamped: a counter glitch (huge u) raised OverflowError and the whole cycle
        # failed (after-run S3: 5x "math range error"). exp(50) is already "never use this link".
        return math.exp(min(50.0, c["phi3_k"] * max(0.0, u - c["phi3_u0"]))) - 1.0
    raise ValueError(f"unknown phi {kind}")


def psi(r, c):
    return r * r if c["psi"] == "square" else r


def link_cost(link, c, risk=0.0, util_override=None):
    u = link["util"] if util_override is None else util_override
    d_hat = link["delay_ms"] / c["delay_ref_ms"]
    l_hat = link.get("loss", 0.0) / c["loss_ref"]
    U = max(1.0 - link.get("q", 1.0), link.get("fb_u", 0.0))   # fb_u: B6 end-to-end feedback
    return (c["alpha_delay"] * d_hat + c["beta_congestion"] * phi(u, c)
            + c["chi_loss"] * l_hat + c["lambda_risk"] * psi(risk, c)
            + c["zeta_uncertainty"] * U)


def all_link_costs(state, cfg, link_risk=None):
    c = cfg["cost"]
    use_risk = cfg["features"]["risk_in_cost"]
    out = {}
    for lid, l in state["links"].items():
        r = (link_risk or {}).get(lid, 0.0) if use_risk else 0.0
        out[lid] = link_cost(l, c, r)
    return out


def path_cost(path_links, costs):
    return sum(costs[l] for l in path_links)
