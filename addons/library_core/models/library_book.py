from odoo import fields, models


class LibraryBook(models.Model):
    _name = "library.book"
    _description = "Library Book"
    _inherit = ["library.archivable.mixin"]
    _order = "name"

    name = fields.Char(string="Title", required=True, index=True)
    isbn = fields.Char(string="ISBN", index=True)
    author_name = fields.Char(string="Author")
    year_published = fields.Integer(string="Year Published")
