{
    "name": "Library Loans",
    "summary": "Loan tracking layer built on top of the library_core catalog.",
    "description": (
        "Second addon in the monorepo tutorial. Adds the library.loan model "
        "that references library.book from library_core via a Many2one, and "
        "extends library.book with loan-count fields through _inherit, "
        "demonstrating cross-addon model inheritance."
    ),
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "author": "vytharion",
    "website": "https://odoo.nicedx.com/",
    "category": "Services/Library",
    "depends": ["base", "library_core"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/library_loan_views.xml",
        "views/library_book_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
