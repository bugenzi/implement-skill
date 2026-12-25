from club.members import hides_name, public_name


def badge(member):
    """The text on the plastic card a member wears on the court."""
    if hides_name(member):
        return public_name(member)
    return f"{member['first'][0]}. {member['last'].upper()}\nNo. {member['id']}"
