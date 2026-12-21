"""Steps 22-26a: RQ1 (prevalence) and RQ2 (persistence) on the 200 study repositories.

Usage:
    python rq1_rq2.py

Drift = drift events of the locked detector D1 kept by triage, cause code drift. Denominators are
internal claims (claims whose evidence is inside the repository); external claims are set apart.
Repository shares: Wilson 95% intervals. Per-type rates: 95% intervals from 1,000 bootstrap
resamples by repository (seed fixed). Precision-adjusted figures use the weighted precision of
D1 from the RQ3 hand check (step 31). Time to fix: Kaplan-Meier, open drift censored at HEAD;
log-rank tests; Mann-Whitney U with Cliff's delta on fixed events (Holm-adjusted).
"""
import math
import random
import sqlite3
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter
from lifelines.statistics import multivariate_logrank_test
from scipy.stats import chi2_contingency, mannwhitneyu

HERE = Path(__file__).parent
DB = HERE.parent.parent / "B - Collection" / "database" / "study.db"
PRECISION = {"point": 0.89, "low": 0.75, "high": 0.97}   # D1 weighted precision, RQ3 Results.md
TYPES = {1: "Install/build", 2: "Command usage", 3: "Code names", 4: "Paths", 5: "Versions",
         6: "Environment variables", 7: "Links (internal)"}
SEED = 20261219


def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def cliffs_delta(a, b):
    a, b = np.asarray(a), np.asarray(b)
    gt = sum((x > b).sum() for x in a)
    lt = sum((x < b).sum() for x in a)
    return (gt - lt) / (len(a) * len(b))


def magnitude(d):
    d = abs(d)
    return "negligible" if d < 0.147 else "small" if d < 0.33 else "medium" if d < 0.474 else "large"


def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, running = [0.0] * len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(ps) - rank) * ps[i]))
        adj[i] = running
    return adj


def pct(x):
    return f"{100 * x:.1f}%"


def main():
    db = sqlite3.connect(DB)
    repos = pd.read_sql("SELECT repo_id, name, language FROM repository WHERE sample_set='study'", db)
    claims = pd.read_sql("SELECT c.claim_id, c.repo_id, c.claim_type, c.scope FROM claim c "
                         "JOIN repository r USING(repo_id) WHERE r.sample_set='study'", db)
    ev = pd.read_sql("SELECT d.*, c.repo_id, c.claim_type FROM drift_event d JOIN claim c USING(claim_id) "
                     "JOIN repository r USING(repo_id) WHERE r.sample_set='study' AND d.detector='D1' "
                     "AND d.triage='kept' AND d.cause='code drift'", db)
    ev = ev.merge(repos[["repo_id", "language"]], on="repo_id")
    internal = claims[claims.scope == "internal"]
    N = len(repos)
    L = ["# RQ1 and RQ2 results (steps 22–26a)\n",
         f"Study set: {N} repositories ({', '.join(f'{k} {v}' for k, v in repos.language.value_counts().items())}). "
         f"Drift = events of the locked detector D1 kept after triage, cause code drift: {len(ev)} events on "
         f"{ev.claim_id.nunique()} claims in {ev.repo_id.nunique()} repositories. Denominator: "
         f"{len(internal):,} internal claims (external claims, {len(claims) - len(internal):,}, are set apart).\n"]

    # ---------------- RQ1 ----------------
    L.append("## RQ1. Prevalence\n")
    any_hist = set(ev.repo_id)
    at_head = set(ev[ev.censored == 1].repo_id)
    L.append("### Repositories with drift (step 22)\n")
    L.append("| | Repositories | Share (95% Wilson) | Precision-adjusted share |")
    L.append("|---|---|---|---|")
    per_repo_all = ev.groupby("repo_id").size()
    per_repo_open = ev[ev.censored == 1].groupby("repo_id").size()

    def adjusted(counts, p):
        return sum(1 - (1 - p) ** k for k in counts) / N

    for label, s, counts in (("At any point in history", any_hist, per_repo_all),
                             ("At the latest commit (still open)", at_head, per_repo_open)):
        lo, hi = wilson(len(s), N)
        a = [adjusted(counts, PRECISION[k]) for k in ("point", "low", "high")]
        L.append(f"| {label} | {len(s)} of {N} | {pct(len(s) / N)} ({pct(lo)}–{pct(hi)}) "
                 f"| {pct(a[0])} ({pct(a[1])}–{pct(a[2])}) |")
    L.append("\nThe adjusted share is the expected share of repositories with at least one true drift event, "
             f"if each event is true with probability equal to D1's weighted precision ({PRECISION['point']}; "
             f"range from its 95% interval {PRECISION['low']}–{PRECISION['high']}), events independent.\n")
    lang_rows = []
    for lang in sorted(repos.language.unique()):
        ids = set(repos[repos.language == lang].repo_id)
        k, n = len(ids & any_hist), len(ids)
        k2 = len(ids & at_head)
        lo, hi = wilson(k, n)
        lo2, hi2 = wilson(k2, n)
        lang_rows.append(f"| {lang} | {n} | {k} ({pct(k / n)}, {pct(lo)}–{pct(hi)}) | {k2} ({pct(k2 / n)}, {pct(lo2)}–{pct(hi2)}) |")
    L.append("| Language | Repositories | With drift in history | With drift at the latest commit |")
    L.append("|---|---|---|---|")
    L += lang_rows
    tab = [[len(set(repos[repos.language == l].repo_id) & any_hist),
            len(set(repos[repos.language == l].repo_id) - any_hist)] for l in sorted(repos.language.unique())]
    chi, p, dof, _ = chi2_contingency(tab)
    L.append(f"\nLanguage × drift in history: chi-square {chi:.2f}, df {dof}, p = {p:.3f}, "
             f"Cramér's V {math.sqrt(chi / N):.2f}.\n")

    per = ev.groupby("repo_id").size().sort_values(ascending=False)
    links = ev[ev.claim_type == 7].groupby("repo_id").size().sort_values(ascending=False)
    L.append(f"Concentration: a repository with drift has a median of {per.median():.0f} events; the five with the "
             f"most hold {pct(per.head(5).sum() / per.sum())} of all events (the largest {per.iloc[0]}), and three "
             f"repositories hold {pct(links.head(3).sum() / links.sum())} of the link events. Per-type rates are "
             "therefore given with intervals from resampling repositories.\n")
    L.append("### Drift by claim type (step 23)\n")
    drifted = set(ev.claim_id)
    rng = random.Random(SEED)
    rid = list(repos.repo_id)
    c_by_repo = {r: g for r, g in internal.groupby("repo_id")}
    boots = defaultdict(list)
    for _ in range(1000):
        draw = [rng.choice(rid) for _ in rid]
        parts = [c_by_repo[r] for r in draw if r in c_by_repo]
        sample = pd.concat(parts)
        for t in TYPES:
            s = sample[sample.claim_type == t]
            if len(s):
                boots[t].append(s.claim_id.isin(drifted).mean())
    L.append("| Claim type | Internal claims | Claims with drift | Rate (95% bootstrap) | Adjusted rate | Events | Still open | Repositories |")
    L.append("|---|---|---|---|---|---|---|---|")
    type_rows = []
    for t, name in TYPES.items():
        c = internal[internal.claim_type == t]
        k = c.claim_id.isin(drifted).sum()
        e = ev[ev.claim_type == t]
        b = sorted(boots[t])
        lo, hi = b[24], b[974]
        rate = k / len(c) if len(c) else 0
        type_rows.append(dict(type=t, name=name, claims=len(c), drifted=int(k), rate=rate, events=len(e),
                              open=int(e.censored.sum()), repos=e.repo_id.nunique()))
        L.append(f"| {name} | {len(c):,} | {k} | {pct(rate)} ({pct(lo)}–{pct(hi)}) | {pct(rate * PRECISION['point'])} "
                 f"| {len(e)} | {int(e.censored.sum())} | {e.repo_id.nunique()} |")
    k_all = internal.claim_id.isin(drifted).sum()
    L.append(f"| **All** | {len(internal):,} | {k_all} | {pct(k_all / len(internal))} | "
             f"{pct(k_all / len(internal) * PRECISION['point'])} | {len(ev)} | {int(ev.censored.sum())} | {ev.repo_id.nunique()} |")
    L.append("\nAdjusted rate = rate × D1's weighted precision. Precision was estimated over all types together; "
             "the hand check is too small for per-type precision.\n")

    ct = pd.crosstab(ev.drop_duplicates("claim_id").claim_type.map(TYPES),
                     ev.drop_duplicates("claim_id").language)
    chi, p, dof, exp = chi2_contingency(ct)
    n_ct = ct.values.sum()
    v = math.sqrt(chi / (n_ct * (min(ct.shape) - 1)))
    L.append("Drifted claims by claim type and language:\n")
    L.append("| Claim type | " + " | ".join(ct.columns) + " |")
    L.append("|---|" + "---|" * len(ct.columns))
    for t in ct.index:
        L.append(f"| {t} | " + " | ".join(str(x) for x in ct.loc[t]) + " |")
    small = (exp < 5).sum()
    L.append(f"\nChi-square of claim type by language: {chi:.2f}, df {dof}, p = {p:.4f}, Cramér's V {v:.2f} "
             f"({small} of {exp.size} expected counts below 5).")
    rate_ct = pd.crosstab(internal.claim_type.map(TYPES), internal.repo_id.map(dict(zip(repos.repo_id, repos.language))))
    L.append("\nDrift rate by claim type and language (claims with drift / internal claims):\n")
    L.append("| Claim type | " + " | ".join(rate_ct.columns) + " |")
    L.append("|---|" + "---|" * len(rate_ct.columns))
    for t in rate_ct.index:
        cells = []
        for lang in rate_ct.columns:
            n = rate_ct.loc[t, lang]
            k = ct.loc[t, lang] if t in ct.index and lang in ct.columns else 0
            cells.append(f"{k}/{n} ({pct(k / n)})" if n else "–")
        L.append(f"| {t} | " + " | ".join(cells) + " |")
    L.append("")

    # ---------------- RQ2 ----------------
    L.append("## RQ2. Persistence\n")
    fixed = ev[ev.censored == 0]
    L.append(f"{len(ev)} events: {len(fixed)} fixed, {int(ev.censored.sum())} still open at the latest commit (censored). "
             f"No minimum duration is applied: every event the detector kept counts, however short.\n")
    L.append("How fixed events ended:\n")
    for k, n in fixed.fix_kind.value_counts().items():
        L.append(f"- {k}: {n} ({pct(n / len(fixed))})")
    L.append("")

    km = KaplanMeierFitter()
    L.append("### Time to fix, Kaplan–Meier (steps 25–26)\n")
    L.append("| Group | Events | Open | Median days (95% CI) | Median commits | Still open after 30 days | after 365 days |")
    L.append("|---|---|---|---|---|---|---|")

    def km_row(name, d):
        km.fit(d.days_open, event_observed=1 - d.censored)
        med = km.median_survival_time_
        try:
            from lifelines.utils import median_survival_times
            ci = median_survival_times(km.confidence_interval_)
            lo, hi = ci.iloc[0, 0], ci.iloc[0, 1]
            ci_s = f"({lo:.1f}–{hi:.1f})".replace("inf", "∞")
        except Exception:
            ci_s = ""
        s30, s365 = km.predict(30), km.predict(365)
        kc = KaplanMeierFitter().fit(d.commits_open, event_observed=1 - d.censored)
        medc = kc.median_survival_time_
        f = lambda x: "not reached" if math.isinf(x) else f"{x:.1f}"
        L.append(f"| {name} | {len(d)} | {int(d.censored.sum())} | {f(med)} {ci_s} | {f(medc)} | {pct(s30)} | {pct(s365)} |")

    km_row("All", ev)
    for t, name in TYPES.items():
        d = ev[ev.claim_type == t]
        if len(d):
            km_row(name, d)
    for lang in sorted(ev.language.unique()):
        km_row(lang, ev[ev.language == lang])
    lr_t = multivariate_logrank_test(ev.days_open, ev.claim_type, 1 - ev.censored)
    lr_l = multivariate_logrank_test(ev.days_open, ev.language, 1 - ev.censored)
    L.append(f"\nLog-rank test across claim types: chi-square {lr_t.test_statistic:.2f}, df {len(TYPES) - 1 if ev.claim_type.nunique() == 7 else ev.claim_type.nunique() - 1}, p = {lr_t.p_value:.4f}.")
    L.append(f"Log-rank test across languages: chi-square {lr_l.test_statistic:.2f}, df {ev.language.nunique() - 1}, p = {lr_l.p_value:.4f}.\n")

    L.append("### Effect sizes on fixed events (step 26a)\n")
    L.append("Mann–Whitney U on days to fix, Cliff's delta (positive: first group takes longer), Holm-adjusted p.\n")
    for label, col, names in (("Claim types", "claim_type", TYPES), ("Languages", "language", None)):
        groups = sorted(fixed[col].unique())
        pairs, res = list(combinations(groups, 2)), []
        for a, b in pairs:
            x, y = fixed[fixed[col] == a].days_open, fixed[fixed[col] == b].days_open
            if len(x) < 5 or len(y) < 5:
                continue
            u, p = mannwhitneyu(x, y, alternative="two-sided")
            res.append((a, b, len(x), len(y), u, p, cliffs_delta(x, y)))
        adj = holm([r[5] for r in res])
        L.append(f"**{label}** (pairs with at least 5 fixed events in each group):\n")
        L.append("| Pair | n | U | p (Holm) | Cliff's delta |")
        L.append("|---|---|---|---|---|")
        for (a, b, na, nb, u, p, d), pa in zip(res, adj):
            nm = (lambda z: names[z]) if names else (lambda z: z)
            L.append(f"| {nm(a)} vs {nm(b)} | {na} / {nb} | {u:.0f} | {pa:.3f} | {d:+.2f} ({magnitude(d)}) |")
        L.append("")

    # figures
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    KaplanMeierFitter().fit(ev.days_open, 1 - ev.censored, label="All drift events").plot_survival_function(ax=axes[0])
    axes[0].set_xscale("symlog", linthresh=1)
    axes[0].set_xlabel("Days since the breaking commit (log scale)")
    axes[0].set_ylabel("Share still unfixed")
    axes[0].set_title("All drift events")
    for t, name in TYPES.items():
        d = ev[ev.claim_type == t]
        if len(d) >= 10:
            KaplanMeierFitter().fit(d.days_open, 1 - d.censored, label=f"{name} (n={len(d)})").plot_survival_function(ax=axes[1], ci_show=False)
    axes[1].set_xscale("symlog", linthresh=1)
    axes[1].set_xlabel("Days since the breaking commit (log scale)")
    axes[1].set_title("By claim type (types with at least 10 events)")
    for ax in axes:
        ax.set_xlim(left=0)
        ax.set_ylim(0, 1.02)
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(HERE / "Figure - Time to fix (Kaplan-Meier).png", dpi=200)

    pd.DataFrame(type_rows).to_csv(HERE / "rq1_by_type.csv", index=False)
    ev[["event_id", "claim_id", "repo_id", "language", "claim_type", "breaking_commit", "fixing_commit",
        "censored", "fix_kind", "days_open", "commits_open"]].to_csv(HERE / "rq2_events.csv", index=False)
    (HERE / "RQ1 RQ2 Results.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
