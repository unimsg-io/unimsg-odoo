import { fields, models } from "@web/../tests/web_test_helpers";

export class UnimsgTemplate extends models.ServerModel {
    _name = "unimsg.template";

    model_id = fields.Many2one({
        relation: "ir.model",
        default: () => this.env["ir.model"].search([["model", "=", "res.partner"]])[0],
    });
}
