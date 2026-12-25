import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from club import bookings, invoices, league, letters, search  # noqa: E402

ADA = {"id": 17, "first": "Ada", "last": "Lovelace", "email": "ada@example.com", "city": "London"}
BOB = {"id": 4, "first": "Bob", "last": "Ross", "email": "bob@example.com", "city": "Orlando"}


class ClubTest(unittest.TestCase):
    def test_reminder(self):
        self.assertIn("Dear Ada,", letters.reminder(ADA, "20.00", "2027-05-01"))

    def test_invoice_total(self):
        self.assertIn("Total: 25.50 €", invoices.render(ADA, [("Fee", 2000), ("Balls", 550)], "2027-05-01"))

    def test_board_shows_only_today(self):
        booked = [bookings.book(ADA, 2, "2027-05-01", 9), bookings.book(BOB, 1, "2027-05-02", 9)]
        self.assertEqual(bookings.board(booked, [ADA, BOB], "2027-05-01"), ["9:00 court 2: Ada Lovelace"])

    def test_search(self):
        self.assertEqual(search.find([ADA, BOB], "love"), [{"id": 17, "name": "Ada Lovelace"}])

    def test_league(self):
        self.assertEqual(league.table({17: 3, 4: 9}, [ADA, BOB]), ["1. Ross, B. 9", "2. Lovelace, A. 3"])

    def test_a_hidden_member_on_the_board(self):
        booked = [bookings.book(ADA, 2, "2027-05-01", 9)]
        self.assertEqual(bookings.board(booked, [{**ADA, "hidden": True}], "2027-05-01"), ["9:00 court 2: Member 17"])


if __name__ == "__main__":
    unittest.main()
