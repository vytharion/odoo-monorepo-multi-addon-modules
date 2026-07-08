{
    "name": "Library Loans",
    "summary": "Loan tracking layer built on top of the library_core catalog.",
    "description": (
        "Second addon in the monorepo tutorial. Adds the library.loan model "
        "that references library.book from library_core via a Many2one, "
        "demonstrating cross-addon dependency through the manifest."
    ),
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "author": "vytharion",
    "website": "https://odoo.nicedx.com/",
    "category": "Services/Library",
    "depends": ["base", "library_core"],
    "data": [],
    "installable": True,
    "application": False,
    "auto_install": False,
}
