import { fields, models } from "@web/../tests/web_test_helpers";

export class UnimsgMessage extends models.ServerModel {
    _name = "unimsg.message";

    platform = fields.Char();
}
