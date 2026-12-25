from club.members import full_name


def entry(member, action, day):
    """One line of the log our staff read when something went wrong."""
    return f"{day} {full_name(member)} (id {member['id']}): {action}"
