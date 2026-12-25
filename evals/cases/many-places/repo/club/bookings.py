from club.members import full_name


def book(member, court, day, hour):
    return {"court": court, "day": day, "hour": hour, "member_id": member["id"], "booked_by": full_name(member)}


def board(bookings, members, day):
    """The screen at the entrance: who plays where today."""
    today = sorted((b for b in bookings if b["day"] == day), key=lambda b: (b["hour"], b["court"]))
    return [f"{b['hour']}:00 court {b['court']}: {b['booked_by']}" for b in today]
