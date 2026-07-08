from odoo import fields, models


class LibraryArchivableMixin(models.AbstractModel):
    _name = "library.archivable.mixin"
    _description = "Reusable archive / unarchive helpers for library records"

    active = fields.Boolean(default=True, index=True)
    archive_reason = fields.Char(string="Archive Reason")

    def action_archive(self):
        return self.write({"active": False})

    def action_unarchive(self):
        return self.write({"active": True, "archive_reason": False})
