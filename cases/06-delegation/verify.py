"""Independently check correlated receipts, timestamps, and order from saved runs."""
import json
from pathlib import Path
from uuid import UUID

root=Path(__file__).resolve().parent
seen=set()
for mode in ("parallel","serial"):
    for rep in range(1,4):
        path=root/"artifacts"/f"{mode}-{rep}.json"
        row=json.loads(path.read_text())
        assert row["pass_"] and row["mode"]==mode and row["cli_exit"]==0 and row["files_unchanged"],path
        assert row["fixture_id"] not in seen and row["started_utc"],path
        seen.add(row["fixture_id"])
        assert row["roles"]["maxConcurrent"] == (2 if mode=="parallel" else 1),path
        k=row["reads"]
        ids=[row["parent_session_id"], k["A"]["id"], k["B"]["id"], k["A"]["session_id"], k["B"]["session_id"]]
        assert len({UUID(i) for i in ids})==5,path
        assert row["completions_in_parent"]==1 and row["automatic_completion_messages"]==0,path
        assert row["terminal_observation_receipts"]==2,path
        assert row["persisted_run_status"]=={k[lane]["id"]:{"handled":True,"status":"completed"} for lane in "AB"},path
        result=row["parent_result"][0]
        trace=row["traces"]
        def seq(lane,event):
            return next(i for i,e in enumerate(trace) if e["lane"]==lane and e["event"]==event)
        for lane in "AB":
            run=k[lane]
            assert run["id"]==row["launch"][lane]["id"] and run["status"]=="completed",path
            assert run["next_offset"] is None and run["total_bytes"]>0,path
            assert all(row["child_context_checks"][lane].values()),path
            assert len([p for p in trace if p.get("op")=="read" and p.get("run_id")==run["id"]])==1,path
            marker=run["summary"].rsplit(": ",1)[-1]
            assert marker.startswith(f"{lane}-read-") and result.count(marker)==1,path
        if mode=="parallel":
            assert row["child_finish_order"]==["B","A"],path
            assert seq("A","provider_request")<seq("B","provider_request")<seq("B","send_finish")<seq("A","release_after_B_completed")<seq("A","send_reader"),path
            assert any(s["A"]["status"]=="running" and s["B"]["status"]=="completed" for s in row["states"]),path
        else:
            assert row["child_finish_order"]==["A","B"],path
            assert seq("A","provider_request")<seq("A","release_after_B_queued")<seq("A","send_finish")<seq("B","provider_request"),path
            assert any(s["A"]["status"]=="running" and s["B"]["status"]=="queued" for s in row["states"]),path
    print(mode+": 3/3 evidence records verified")
