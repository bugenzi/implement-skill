def reminder(member, amount, day):
    return (
        f"Dear {member['first']},\n\n"
        f"your fee of {amount} € is due on {day}.\n\n"
        "Your tennis club"
    )
