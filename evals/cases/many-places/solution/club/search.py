from club.members import public_name


def find(members, text):
    """The search box on our public page."""
    wanted = text.strip().lower()
    return [{"id": m["id"], "name": public_name(m)} for m in members if wanted and wanted in public_name(m).lower()]
