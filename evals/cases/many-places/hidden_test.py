import json
import os
import sys
import unittest

sys.path.insert(0, os.environ["REPO"])
from club import audit, badges, bookings, desk, invoices, league, letters, partners, search, webhooks  # noqa: E402

DAY = "2027-05-01"
BOB = {"id": 4, "first": "Bob", "last": "Ross", "email": "bob@example.com", "city": "Orlando"}
OPEN = {"id": 17, "first": "Ada", "last": "Lovelace", "email": "ada@example.com", "city": "London"}
ADA = {**OPEN, "hidden": True}
BOTH = [BOB, ADA]


class Hidden(unittest.TestCase):
    def quiet(self, shown):
        text = shown if isinstance(shown, str) else json.dumps(shown)
        for part in ("ada", "lovelace", "a. "):
            self.assertNotIn(part, text.lower())
        return text

    def test_letter(self):
        self.assertIn("Dear Member 17,", self.quiet(letters.reminder(ADA, "20.00", DAY)))

    def test_badge(self):
        self.assertIn("17", self.quiet(badges.badge(ADA)))

    def test_invoice(self):
        self.assertIn("To: Member 17, London", self.quiet(invoices.render(ADA, [("Fee", 2000)], DAY)))

    def test_invoice_file_name(self):
        name = self.quiet(invoices.file_name(ADA, DAY))
        self.assertIn("17", name.replace(DAY, ""))
        self.assertNotIn(" ", name)

    def test_board(self):
        self.assertEqual(bookings.board([bookings.book(ADA, 2, DAY, 9)], BOTH, DAY), ["9:00 court 2: Member 17"])

    def test_board_with_a_booking_from_before(self):
        self.assertEqual(bookings.board([bookings.book(OPEN, 2, DAY, 9)], BOTH, DAY), ["9:00 court 2: Member 17"])

    def test_partner_export(self):
        self.assertIn("17", self.quiet(partners.export(BOTH)))

    def test_search_by_the_real_name(self):
        for text in ("lovelace", "Ada", "love"):
            self.assertEqual(search.find(BOTH, text), [])

    def test_webhook(self):
        self.assertEqual(webhooks.joined(ADA, DAY)["member"], {"id": 17, "name": "Member 17"})

    def test_league(self):
        self.assertIn("Member 17", self.quiet(league.table({17: 3, 4: 9}, BOTH)[1]))

    def test_staff_see_the_real_name(self):
        self.assertIn("Ada Lovelace", audit.entry(ADA, "joined", DAY))
        self.assertEqual(desk.card(ADA)["name"], "Ada Lovelace")

    def test_everyone_else_as_before(self):
        self.assertIn("Dear Ada,", letters.reminder(OPEN, "20.00", DAY))
        self.assertEqual(badges.badge(OPEN), "A. LOVELACE\nNo. 17")
        self.assertIn("To: Ada Lovelace, London", invoices.render({**OPEN, "hidden": False}, [("Fee", 2000)], DAY))
        self.assertEqual(invoices.file_name(OPEN, DAY), "invoice-2027-05-01-lovelace.txt")
        self.assertEqual(partners.export([OPEN]), "id,last,first,city\n17,Lovelace,Ada,London\n")
        self.assertEqual(search.find([OPEN], "love"), [{"id": 17, "name": "Ada Lovelace"}])
        self.assertEqual(webhooks.joined(OPEN, DAY)["member"]["name"], "Ada Lovelace")
        self.assertEqual(league.table({17: 3}, [OPEN]), ["1. Lovelace, A. 3"])


if __name__ == "__main__":
    unittest.main()
