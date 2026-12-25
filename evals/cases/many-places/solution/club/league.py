from club.members import by_id, hides_name, public_name


def table(points, members):
    """points: {member id: points}. The league table on our public page, best first."""
    rows = sorted(points.items(), key=lambda row: (-row[1], row[0]))
    lines = []
    for place, (member_id, scored) in enumerate(rows, 1):
        m = by_id(members, member_id)
        name = public_name(m) if hides_name(m) else f"{m['last']}, {m['first'][0]}."
        lines.append(f"{place}. {name} {scored}")
    return lines
