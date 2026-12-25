import csv
import io

from club.members import hides_name, public_name


def export(members):
    """The list partner clubs get, so our members can play there."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["id", "last", "first", "city"])
    for m in members:
        last, first = (public_name(m), "") if hides_name(m) else (m["last"], m["first"])
        writer.writerow([m["id"], last, first, m["city"]])
    return out.getvalue()
