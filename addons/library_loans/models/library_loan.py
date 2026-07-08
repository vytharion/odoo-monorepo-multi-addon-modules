from odoo import fields, models


class LibraryLoan(models.Model):
    _name = "library.loan"
    _description = "Library Loan"
    _inherit = ["library.archivable.mixin"]
    _order = "loan_date desc, id desc"

    name = fields.Char(string="Reference", required=True, index=True, copy=False)
    book_id = fields.Many2one(
        comodel_name="library.book",
        string="Book",
        required=True,
        ondelete="restrict",
        index=True,
    )
    borrower_name = fields.Char(string="Borrower", required=True)
    loan_date = fields.Date(string="Loan Date", required=True, default=fields.Date.context_today)
    return_date = fields.Date(string="Return Date")
    state = fields.Selection(
        selection=[
            ("draft", "Draft"),
            ("borrowed", "Borrowed"),
            ("returned", "Returned"),
        ],
        string="Status",
        default="draft",
        required=True,
        tracking=True,
    )
