"""Optional administrative observation-state channel, released vendor unchanged."""
import pandas as pd
from .timebins import floor_timestamp, process_with_saint_jude

def attach_observation_state(timeline: pd.DataFrame, events_df: pd.DataFrame, bin_minutes: int) -> pd.DataFrame:
    """Add descriptive research channels; never infer closure or clinical safety.

    Preserve native score, use only observed bins, and mark gaps as unknown.
    Initial four observed bins are a fixed per-case reference. A current
    four-observed-bin window must be contiguous; otherwise withhold status.
    """
    out=timeline.copy()
    events=events_df.copy()
    events["bin_start"]=events["timestamp"].apply(lambda s:floor_timestamp(s,bin_minutes))
    observed=set(zip(events["case_id"],events["bin_start"]))
    out["observed_bin"]=[(r.case_id,r.bin_start) in observed for r in out.itertuples()]
    out["trajectory_state"]="insufficient_history"
    out["joint_change_score"]=float("nan")
    out["closure_state"]="unknown"
    out["observation_gap_bins"]=0
    for _,g in out.groupby("case_id",sort=False):
        past=[]; gaps=0
        for idx,r in g.iterrows():
            if not r["observed_bin"]:
                gaps+=1
                out.loc[idx,"trajectory_state"]="unknown_gap"
                out.loc[idx,"observation_gap_bins"]=gaps
                continue
            out.loc[idx,"observation_gap_bins"]=gaps
            gaps=0
            past.append((r["bin_start"],float(r["effort_points"]),float(r["uncertainty_points"])))
            if len(past)<8: continue
            early,late=past[:4],past[-4:]
            def contiguous(xs):
                return all((b[0]-a[0]).total_seconds()==60*bin_minutes for a,b in zip(xs,xs[1:]))
            if not contiguous(early) or not contiguous(late):
                out.loc[idx,"trajectory_state"]="unknown_gap"
                continue
            score=min(sum(x[1] for x in early)/4-sum(x[1] for x in late)/4,
                      sum(x[2] for x in late)/4-sum(x[2] for x in early)/4)
            out.loc[idx,"joint_change_score"]=score
            out.loc[idx,"trajectory_state"]="joint_change" if score>=3 else "no_joint_change"
    return out


def qualify_workflow_closure(required, observed, resolution, closure):
    """Explicit fictional administrative obligation state; no medical inference.

    Required/observed are finite integer checkpoint indices supplied by an
    authorized caller. Unknown metadata never becomes a positive closure.
    """
    if type(required) not in (list,tuple) or type(observed) not in (list,tuple):
        return "unknown"
    if not required or any(type(x) is not int or x<0 for x in (*required,*observed)):
        return "unknown"
    if len(set(required))!=len(required) or len(set(observed))!=len(observed):
        return "unknown"
    if not set(required).issubset(observed):
        return "incomplete"
    if type(resolution) is not int or type(closure) is not int or resolution<0 or closure<0:
        return "unknown"
    return "qualified" if resolution<=closure else "incomplete"


def process_with_temporal_evidence(core, events, config):
    """Preserve released core timeline values and attach observation-state fields."""
    timeline, packets = process_with_saint_jude(core, events, config)
    return attach_observation_state(timeline, events, config.bin_minutes), packets
