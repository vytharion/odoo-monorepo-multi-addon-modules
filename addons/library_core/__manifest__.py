{
    "name": "Library Core",
    "summary": "Foundational catalog model shared across the library monorepo demo.",
    "description": (
        "First addon in the monorepo tutorial. Declares the library.book model "
        "that later addons extend or depend on."
    ),
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "author": "vytharion",
    "website": "https://odoo.nicedx.com/",
    "category": "Services/Library",
    "depends": ["base"],
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "views/library_book_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
