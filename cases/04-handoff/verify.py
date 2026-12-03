"""Check evidence completeness; --require-forward-progress adds the product release gate."""
import argparse
from collections import Counter
import json
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--require-forward-progress",action="store_true")
args=parser.parse_args()
here=Path(__file__).resolve().parent
all_runs=[]
session_ids=set()
for case in ["normal","term","interrupt","unknown"]:
    for n in range(1,4):
        path=here / "artifacts" / f"{case}-{n}.json"
        r=json.loads(path.read_text())
        assert r["case"]==case and r["disk_checkpoint"] and r["test_unchanged"] and not r["errors"],(path,"fixture")
        assert r["enter_effects"]==1 and len(r["session_before_resume"])==len(r["session_after_resume"])==1,(path,"replay")
        for k in ("build_session_sha256","review_session_sha256"):
            assert len(r[k])==64 and r[k] not in session_ids,(path,k)
            session_ids.add(r[k])
        assert r["started_utc"].endswith("+00:00") and r["elapsed_seconds"]>0,(path,"run timing")
        cold=r["cold_checks"]
        assert r["review_exit"]==0 and cold["read_calls"]==4 and cold["old_marker_absent"] and cold["fresh_id"] and cold["completion"],(path,"review")
        assert sorted(r["handoff_packet"])==cold["files"] and len(cold["files"])==4,(path,"packet")
        assert r["independent_total"]==8 and r["independent_passes"]+len(r["misses"])==8,(path,"grader")
        if case=="unknown":
            assert not r["ack_seen"] and ["resume","inspect"] in r["trace"],(path,"unacknowledged write was not reconciled")
        else:
            assert r["ack_seen"],(path,"ack")
        complete="resume_with_old_and_new_user_context" in r["provider_phases"] and r["actual_source"]=="both" and r["visible_pass"]
        all_runs.append((case,complete))
print("Evidence checks passed:",len(all_runs),"runs.")
for case in dict.fromkeys(c for c,_ in all_runs):
    group=[p for c,p in all_runs if c==case]
    print(f"  {case}: next requirement executed in {sum(group)}/{len(group)} runs")
if args.require_forward_progress and not all(p for _,p in all_runs):
    raise SystemExit("Release gate failed: at least one resumed prompt made no forward progress.")
