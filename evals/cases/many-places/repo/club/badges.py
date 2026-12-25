def badge(member):
    """The text on the plastic card a member wears on the court."""
    return f"{member['first'][0]}. {member['last'].upper()}\nNo. {member['id']}"
