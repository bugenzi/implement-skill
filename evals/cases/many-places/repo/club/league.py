from club.members import by_id


def table(points, members):
    """points: {member id: points}. The league table on our public page, best first."""
    rows = sorted(points.items(), key=lambda row: (-row[1], row[0]))
    lines = []
    for place, (member_id, scored) in enumerate(rows, 1):
        m = by_id(members, member_id)
        lines.append(f"{place}. {m['last']}, {m['first'][0]}. {scored}")
    return lines
