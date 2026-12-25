def full_name(member):
    return f"{member['first']} {member['last']}"


def by_id(members, member_id):
    return next(m for m in members if m["id"] == member_id)
