from club.members import by_id, public_name


def book(member, court, day, hour):
    return {"court": court, "day": day, "hour": hour, "member_id": member["id"], "booked_by": public_name(member)}


def board(bookings, members, day):
    """The screen at the entrance: who plays where today."""
    today = sorted((b for b in bookings if b["day"] == day), key=lambda b: (b["hour"], b["court"]))
    return [f"{b['hour']}:00 court {b['court']}: {public_name(by_id(members, b['member_id']))}" for b in today]
