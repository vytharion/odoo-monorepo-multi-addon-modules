from odoo import api, fields, models


class LibraryBook(models.Model):
    _inherit = "library.book"

    loan_ids = fields.One2many(
        comodel_name="library.loan",
        inverse_name="book_id",
        string="Loans",
    )
    loan_count = fields.Integer(
        string="Loan Count",
        compute="_compute_loan_count",
        store=False,
    )
    active_loan_count = fields.Integer(
        string="Active Loans",
        compute="_compute_loan_count",
        store=False,
    )

    @api.depends("loan_ids", "loan_ids.state")
    def _compute_loan_count(self):
        for book in self:
            loans = book.loan_ids
            book.loan_count = len(loans)
            book.active_loan_count = len(loans.filtered(lambda loan: loan.state == "borrowed"))
