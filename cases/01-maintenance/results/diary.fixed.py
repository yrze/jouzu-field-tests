"""Event projection for a fictional town's family diary."""


def project(history, incoming):
    visible = list(history)
    seen = {(x["person"], x["id"]) for x in visible}
    for event in incoming:
        key = (event["person"], event["id"])
        if key in seen:
            continue
        if event["kind"] == "back_to_school":
            if not any(
                prior["kind"] == "stayed_home"
                and prior["person"] == event["person"]
                and prior["chapter"] == event["chapter"]
                and prior["day"] < event["day"]
                for prior in visible
            ):
                continue
        visible.append(event)
        seen.add(key)
    return visible
