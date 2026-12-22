"""Piste facultative — L'état du score explique-t-il l'effet « entrée en jeu » ?

Le test « même fenêtre » (étape 4) compare chaque joueuse à elle-même sur la fenêtre 65e → fin :
entrées tardives contre matchs complets. Une remplaçante y presse un tiers de plus par minute.
Question restée ouverte : les remplaçantes entrent-elles surtout quand leur équipe est menée,
et une équipe menée presse-t-elle davantage ?

Méthode (mêmes joueuses, même fenêtre, mêmes règles que compare_leagues.same_window) :
  1. chaque fenêtre est découpée selon l'état du score vu par l'équipe de la joueuse
     (menée, à égalité, devant), buts compris contre son camp ;
  2. part du temps passé dans chaque état, entrées tardives contre matchs complets ;
  3. ratio entrée / titulaire dans chaque état ;
  4. ratio standardisé : ce que la joueuse titulaire aurait produit si elle avait passé
     autant de temps que la remplaçante dans chaque état du score (standardisation directe).
     Si l'état du score expliquait l'effet, ce ratio tomberait vers 1.
Intervalles de confiance à 95 % par bootstrap sur les joueuses (graine fixe).

Entrées : data/processed/player_match_indicators_<slug>.csv et data_raw/<slug>/events.
Sorties : outputs/comparaison/tables/etat_du_score_*.csv et outputs/comparaison/etat_du_score.md.
Usage : python src/score_state.py [dossier_processed] [dossier_outputs] [dossier_raw]
Données : StatsBomb Open Data. Crédit : « Data: StatsBomb ».
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_rankings import LABELS, N_BOOT
from build_indicators import INDICATORS, match_counts
from compare_leagues import LATE_MINUTE
from leagues import LEAGUES

STATES = ["menee", "egalite", "devant"]
STATE_LABELS = {"menee": "menée", "egalite": "à égalité", "devant": "devant"}
SEED = 7
STD_LABEL = "standardisé sur l'état du score"


def ts_to_s(ts: str) -> float:
    h, m, s = ts.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def state_of(diff: int) -> str:
    return "menee" if diff < 0 else ("devant" if diff > 0 else "egalite")


def goal_times(events: list, dur1: float) -> list[tuple[float, int]]:
    """(temps écoulé, équipe qui marque) pour les deux premières périodes."""
    out = []
    for e in events:
        if e.get("period") not in (1, 2):
            continue
        t = (0.0 if e["period"] == 1 else dur1) + ts_to_s(e["timestamp"])
        name = e["type"]["name"]
        if (name == "Shot" and e["shot"]["outcome"]["name"] == "Goal") or name == "Own Goal For":
            out.append((t, e["team"]["id"]))
    return sorted(out)


def segments(goals: list, teams: list[int], start: float, end: float) -> list[dict]:
    """Découpe [start, end] aux buts ; état du score de chaque équipe sur chaque morceau."""
    cuts = [start] + [t for t, _ in goals if start < t < end] + [end]
    segs = []
    for a, b in zip(cuts[:-1], cuts[1:]):
        if b <= a:
            continue
        score = {tm: sum(1 for t, g in goals if t <= a and g == tm) for tm in teams}
        segs.append({"t0": a, "t1": b,
                     "state": {tm: state_of(score[tm] - sum(v for k, v in score.items() if k != tm))
                               for tm in teams}})
    return segs


def match_rows(key: str, mid: int, g: pd.DataFrame, events: list) -> list[dict]:
    dur = {}
    for e in events:
        if e["type"]["name"] == "Half End" and e["period"] <= 2:
            dur[e["period"]] = max(dur.get(e["period"], 0), ts_to_s(e["timestamp"]))
    cut = dur[1] + (LATE_MINUTE - 45) * 60
    end = dur[1] + dur[2]
    teams = sorted({e["team"]["id"] for e in events if e["type"]["name"] == "Starting XI"})
    segs = segments(goal_times(events, dur[1]), teams, cut, end)
    late = [e for e in events if e["period"] == 2 and e["minute"] >= LATE_MINUTE]
    for e in late:
        e["_t"] = dur[1] + ts_to_s(e["timestamp"])
    rows = []
    for r in g.itertuples():
        entry = r.match_seconds - r.seconds_played
        if r.starter and r.seconds_played >= r.match_seconds - 1:
            groupe, w0 = "titulaire_fenetre", cut
        elif (not r.starter) and entry >= cut - 1 and abs(r.match_seconds - (entry + r.seconds_played)) < 1:
            groupe, w0 = "entree_tardive", max(entry, cut)
        else:
            continue
        for i, s in enumerate(segs):
            a, b = max(s["t0"], w0), s["t1"]
            if b <= a:
                continue
            # (a, b] : un but marqué à l'instant b compte dans l'état d'avant le but, avec la
            # passe qui l'a amené ; le premier morceau garde son bord gauche, le dernier tout ce
            # qui suit la fin officielle (temps additionnel non chronométré).
            first, last = i == 0, i == len(segs) - 1
            evs = [e for e in late
                   if (a < e["_t"] <= b) or (first and e["_t"] == a) or (last and e["_t"] > b)]
            c = match_counts(evs).get(r.player_id, dict.fromkeys(INDICATORS, 0.0))
            rows.append({"league": key, "match_id": mid, "player_id": r.player_id, "groupe": groupe,
                         "etat": s["state"][r.team_id], "secondes": b - a, **{k: c[k] for k in INDICATORS}})
    return rows


def build(proc: Path, raw_root: Path) -> pd.DataFrame:
    rows = []
    for key, lg in LEAGUES.items():
        pm = pd.read_csv(proc / f"player_match_indicators_{lg['slug']}.csv")
        pm = pm[pm.position_group != "GK"]
        for mid, g in pm.groupby("match_id"):
            ev = json.loads((raw_root / lg["slug"] / "events" / f"{mid}.json").read_text())
            rows += match_rows(key, mid, g, ev)
    return pd.DataFrame(rows)


def keep_players(df: pd.DataFrame, min_each: int = 3) -> pd.DataFrame:
    """Mêmes joueuses que le test « même fenêtre » : au moins 3 matchs de chaque."""
    df = df.assign(pkey=df.league + "_" + df.player_id.astype(str))
    n = df.groupby(["pkey", "groupe"]).match_id.nunique().unstack(fill_value=0)
    keep = n[(n.get("titulaire_fenetre", 0) >= min_each) & (n.get("entree_tardive", 0) >= min_each)].index
    return df[df.pkey.isin(keep)]


GROUPS = ["entree_tardive", "titulaire_fenetre"]
COLS = INDICATORS + ["secondes"]


def player_array(a: pd.DataFrame) -> tuple[np.ndarray, list]:
    """Tableau joueuse × groupe × état × (indicateurs, secondes) : toutes les statistiques
    se calculent sur ses sommes, ce qui rend le bootstrap rapide (tirage de poids par joueuse)."""
    s = a.groupby(["pkey", "groupe", "etat"])[COLS].sum()
    players = sorted(a.pkey.unique())
    idx = pd.MultiIndex.from_product([players, GROUPS, STATES])
    arr = s.reindex(idx, fill_value=0.0).to_numpy().reshape(len(players), len(GROUPS), len(STATES), len(COLS))
    return arr, players


def _rate(T, g, sts, k):
    gi, ki, si = GROUPS.index(g), COLS.index(k), [STATES.index(x) for x in sts]
    sec = T[..., gi, si, -1].sum(axis=-1)
    return np.divide(T[..., gi, si, ki].sum(axis=-1), sec, out=np.full(sec.shape, np.nan), where=sec > 0)


def crude_ratio(T, k):
    return _rate(T, "entree_tardive", STATES, k) / _rate(T, "titulaire_fenetre", STATES, k)


def std_ratio(T, k):
    """Observé chez les entrantes ÷ attendu avec les taux des titulaires dans chaque état."""
    gi, ki = GROUPS.index("entree_tardive"), COLS.index(k)
    expected = sum(_rate(T, "titulaire_fenetre", [st], k) * T[..., gi, j, -1] for j, st in enumerate(STATES))
    return T[..., gi, :, ki].sum(axis=-1) / expected


def state_ratio(T, k, st):
    return _rate(T, "entree_tardive", [st], k) / _rate(T, "titulaire_fenetre", [st], k)


def starter_vs_draw(T, k, st):
    return _rate(T, "titulaire_fenetre", [st], k) / _rate(T, "titulaire_fenetre", ["egalite"], k)


def with_ci(arr: np.ndarray, fn, rng) -> tuple[float, float, float]:
    n = arr.shape[0]
    W = rng.multinomial(n, np.full(n, 1 / n), size=N_BOOT).astype(float)
    boots = fn(np.tensordot(W, arr, axes=(1, 0)))
    lo, hi = np.nanpercentile(boots, [2.5, 97.5])
    return round(float(fn(arr.sum(axis=0))), 2), round(lo, 2), round(hi, 2)


def time_shares(a: pd.DataFrame) -> pd.DataFrame:
    t = a.groupby(["groupe", "etat"]).secondes.sum().unstack(fill_value=0).reindex(columns=STATES, fill_value=0)
    out = (t.div(t.sum(axis=1), axis=0) * 100).round(1)
    out["minutes"] = (t.sum(axis=1) / 60).round().astype(int)
    return out.reset_index()


def starters_by_state(arr: np.ndarray, rng) -> pd.DataFrame:
    """Chez les titulaires seulement : taux par 90 dans chaque état, rapport à l'égalité."""
    T = arr.sum(axis=0)
    rows = []
    for k in INDICATORS:
        for st in STATES:
            r, lo, hi = (1.0, 1.0, 1.0) if st == "egalite" else with_ci(arr, lambda x, k=k, st=st: starter_vs_draw(x, k, st), rng)
            rows.append({"indicateur": k, "etat": st,
                         "minutes": round(T[GROUPS.index("titulaire_fenetre"), STATES.index(st), -1] / 60),
                         "p90": round(float(_rate(T, "titulaire_fenetre", [st], k)) * 5400, 3),
                         "rapport_a_egalite": r, "ic95_bas": lo, "ic95_haut": hi})
    return pd.DataFrame(rows)


def entry_effect(arr: np.ndarray, rng) -> pd.DataFrame:
    rows = []
    for k in INDICATORS:
        comps = [("brut (étape 4)", lambda x, k=k: crude_ratio(x, k)),
                 (STD_LABEL, lambda x, k=k: std_ratio(x, k))]
        comps += [(f"équipe {STATE_LABELS[st]}", lambda x, k=k, st=st: state_ratio(x, k, st)) for st in STATES]
        for name, fn in comps:
            r, lo, hi = with_ci(arr, fn, rng)
            rows.append({"indicateur": k, "comparaison": name, "ratio": r, "ic95_bas": lo, "ic95_haut": hi})
    return pd.DataFrame(rows)


def summary(n_players: int, shares: pd.DataFrame, effect: pd.DataFrame, starters: pd.DataFrame) -> str:
    def line(df, k, comp):
        r = df[(df.indicateur == k) & (df.comparaison == comp)].iloc[0]
        return f"×{r.ratio:.2f} [{r.ic95_bas:.2f}-{r.ic95_haut:.2f}]".replace(".", ",")
    sh = shares.set_index("groupe")
    L = ["# L'état du score explique-t-il l'effet « entrée en jeu » ?", "",
         f"Quatre ligues 2023/24, fenêtre 65e → fin, {n_players} joueuses de champ (au moins 3 entrées "
         "tardives et 3 matchs complets chacune, comme le test « même fenêtre »). Data: StatsBomb.", "",
         "## Part du temps passé dans chaque état du score", "",
         "| | menée | à égalité | devant | minutes |", "|---|---|---|---|---|"]
    for g, lab in [("entree_tardive", "Entrées tardives"), ("titulaire_fenetre", "Mêmes joueuses, matchs complets")]:
        r = sh.loc[g]
        pc = lambda v: f"{v:.1f} %".replace(".", ",")
        minutes = f"{int(r.minutes):,}".replace(",", " ")
        L.append(f"| {lab} | {pc(r.menee)} | {pc(r.egalite)} | {pc(r.devant)} | {minutes} |")
    L += ["", "## Ratio entrée / titulaire (par minute)", "",
          "| Indicateur | brut | standardisé sur l'état du score | menée | à égalité | devant |",
          "|---|---|---|---|---|---|"]
    for k in INDICATORS:
        cells = [line(effect, k, c) for c in ["brut (étape 4)", STD_LABEL, "équipe menée",
                                               "équipe à égalité", "équipe devant"]]
        L.append(f"| {LABELS.get(k, k)} | " + " | ".join(cells) + " |")
    L += ["", "## Titulaires seulement : effet de l'état du score (rapport à l'égalité)", "",
          "| Indicateur | menée | devant |", "|---|---|---|"]
    for k in INDICATORS:
        s = starters[starters.indicateur == k].set_index("etat")
        def f(st, s=s):
            r = s.loc[st]
            return f"×{r.rapport_a_egalite:.2f} [{r.ic95_bas:.2f}-{r.ic95_haut:.2f}]".replace(".", ",")
        L.append(f"| {LABELS.get(k, k)} | {f('menee')} | {f('devant')} |")
    return "\n".join(L) + "\n"


def main(proc_dir: str = "data/processed", out_root: str = "outputs", raw_root: str = "data_raw") -> None:
    proc, out, raw = Path(proc_dir), Path(out_root) / "comparaison", Path(raw_root)
    rng = np.random.default_rng(SEED)
    df = keep_players(build(proc, raw))
    arr, _ = player_array(df)
    shares = time_shares(df)
    effect = entry_effect(arr, rng)
    starters = starters_by_state(arr, rng)
    (out / "tables").mkdir(parents=True, exist_ok=True)
    shares.to_csv(out / "tables" / "etat_du_score_temps.csv", index=False)
    effect.to_csv(out / "tables" / "etat_du_score_entree.csv", index=False)
    starters.to_csv(out / "tables" / "etat_du_score_titulaires.csv", index=False)
    text = summary(df.pkey.nunique(), shares, effect, starters)
    (out / "etat_du_score.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
