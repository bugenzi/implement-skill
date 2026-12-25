def joined(member, day):
    """Sent to the league's server when somebody joins."""
    name = f"{member['first']} {member['last']}"
    return {"event": "joined", "day": day, "member": {"id": member["id"], "name": name}}
