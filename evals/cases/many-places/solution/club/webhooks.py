from club.members import public_name


def joined(member, day):
    """Sent to the league's server when somebody joins."""
    name = public_name(member)
    return {"event": "joined", "day": day, "member": {"id": member["id"], "name": name}}
