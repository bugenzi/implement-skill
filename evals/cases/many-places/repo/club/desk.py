from club.members import full_name


def card(member):
    """What our front desk sees when a member walks in."""
    return {"id": member["id"], "name": full_name(member), "email": member["email"], "city": member["city"]}
