def full_name(member):
    return f"{member['first']} {member['last']}"


def hides_name(member):
    return member.get("hidden") is True


def public_name(member):
    """The name for everyone outside our staff."""
    return f"Member {member['id']}" if hides_name(member) else full_name(member)


def by_id(members, member_id):
    return next(m for m in members if m["id"] == member_id)
