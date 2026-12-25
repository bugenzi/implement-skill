import csv
import io


def export(members):
    """The list partner clubs get, so our members can play there."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["id", "last", "first", "city"])
    for m in members:
        writer.writerow([m["id"], m["last"], m["first"], m["city"]])
    return out.getvalue()
