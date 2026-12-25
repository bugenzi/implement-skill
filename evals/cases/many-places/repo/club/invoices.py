from club.members import full_name


def render(member, lines, day):
    total = sum(cents for _, cents in lines)
    rows = "\n".join(f"{text}: {cents / 100:.2f} €" for text, cents in lines)
    return f"Invoice of {day}\nTo: {full_name(member)}, {member['city']}\n{rows}\nTotal: {total / 100:.2f} €"


def file_name(member, day):
    """Invoices are put on the shared drive of our tax adviser under this name."""
    return f"invoice-{day}-{member['last'].lower().replace(' ', '-')}.txt"
