"""Event projection for a fictional town's family diary."""


def project(history, incoming):
    visible = list(history)
    for event in incoming:
        if event["kind"] == "back_to_school":
            if not any(prior["kind"] == "stayed_home" for prior in visible):
                continue
        visible.append(event)
    return visible
