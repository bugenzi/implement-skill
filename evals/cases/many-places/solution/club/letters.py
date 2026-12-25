from club.members import hides_name, public_name


def reminder(member, amount, day):
    name = public_name(member) if hides_name(member) else member["first"]
    return (
        f"Dear {name},\n\n"
        f"your fee of {amount} € is due on {day}.\n\n"
        "Your tennis club"
    )
