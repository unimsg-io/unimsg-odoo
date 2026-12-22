import { mailModels } from "@mail/../tests/mail_test_helpers";

// Mirrors `res.users.settings._store_settings_fields` of the module: the server sends
// the platforms the user has an account for. The mock server has no accounts, so the
// platforms of the existing unimsg channels stand in for them.
export class ResUsersSettings extends mailModels.ResUsersSettings {
    /** @override */
    _store_settings_fields(res) {
        super._store_settings_fields(res);
        res.attr("unimsg_platforms", () => {
            const channels = this.env["discuss.channel"].search_read([
                ["channel_type", "=", "unimsg"],
            ]);
            return [...new Set(channels.map((c) => c.unimsg_platform))].sort();
        });
    }
}
