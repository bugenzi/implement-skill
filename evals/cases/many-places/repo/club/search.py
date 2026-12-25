from club.members import full_name


def find(members, text):
    """The search box on our public page."""
    wanted = text.strip().lower()
    return [{"id": m["id"], "name": full_name(m)} for m in members if wanted and wanted in full_name(m).lower()]
